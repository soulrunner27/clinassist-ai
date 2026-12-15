"""Tests for prompts, Ollama client, cloud fallback and engine (Module 04).

phi-guard: synthetic-fixtures — identifiers below are fabricated. All HTTP is mocked.
"""

from __future__ import annotations

import json
import threading
from typing import Any

import pytest
import requests

from src.ai.cloud_fallback import CloudError, CloudFallbackClient, CloudSafetyError
from src.ai.engine import TRUNCATED_NOTE, AIEngine, context_size
from src.ai.ollama_client import (
    GenerationCancelled,
    OllamaClient,
    OllamaConnectionError,
    OllamaError,
    OllamaModelNotFoundError,
    OllamaTimeoutError,
)
from src.ai.prompts import (
    ANTI_ANCHORING_INSTRUCTION,
    DISCLAIMER_FOOTER,
    STEP1_SECTIONS,
    STEP1_SYSTEM_PROMPT,
    STEP2_SECTIONS,
    Step1Input,
    build_step1_prompts,
    build_step2_prompts,
)
from src.config import BACKEND_CLOUD, AppConfig
from src.core.worker import STREAM_RESTART


# ---------------------------------------------------------------- fakes
class FakeResponse:
    def __init__(self, status: int = 200, lines: list[str] | None = None,
                 body: Any = None, raise_mid: Exception | None = None) -> None:
        self.status_code = status
        self._lines = lines or []
        self._body = body
        self._raise_mid = raise_mid
        self.text = json.dumps(body) if body is not None else ""

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *a: object) -> None:
        return None

    def iter_lines(self, decode_unicode: bool = False):
        for i, line in enumerate(self._lines):
            if self._raise_mid is not None and i == 1:
                raise self._raise_mid
            yield line

    def json(self) -> Any:
        if self._body is None:
            raise ValueError("no json")
        return self._body

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


class FakeSession:
    def __init__(self, get: Any = None, post: Any = None) -> None:
        self._get, self._post = get, post
        self.posts: list[dict[str, Any]] = []

    def get(self, url: str, **kw: Any) -> FakeResponse:
        if isinstance(self._get, Exception):
            raise self._get
        return self._get

    def post(self, url: str, **kw: Any) -> FakeResponse:
        self.posts.append({"url": url, **kw})
        if isinstance(self._post, Exception):
            raise self._post
        return self._post


def ollama_lines(*chunks: str) -> list[str]:
    lines = [json.dumps({"message": {"content": c}, "done": False}) for c in chunks]
    lines.append(json.dumps({"message": {"content": ""}, "done": True}))
    return lines


STEP1 = Step1Input(
    age=54, sex="Male",
    symptoms="Exertional chest tightness radiating to jaw, diaphoresis, 2 hours.",
    exam_findings="BP 148/92, HR 104, SpO2 97% RA, lungs clear.",
    probable_diagnosis="Gastroesophageal reflux disease (GERD)",
)
STEP1_CTX = {
    "age": 54, "sex": "Male", "symptoms": STEP1.symptoms, "exam_findings": STEP1.exam_findings,
    "probable_diagnosis": STEP1.probable_diagnosis,
    "ai_differential_response": "1. Acute coronary syndrome\n2. GERD",
}


# ---------------------------------------------------------------- prompts
def test_step1_prompt_has_anti_anchoring_and_sections() -> None:
    system, user = build_step1_prompts(STEP1)
    assert ANTI_ANCHORING_INSTRUCTION in system
    assert "sycophantic" in system and "CONTRADICTS" in system
    assert "THREE TO SIX" in system
    assert "ALWAYS include the doctor's" in system and "A false alarm is safer" in system
    for s in STEP1_SECTIONS:
        assert s in system
    assert "GERD" in user and "challenge this critically" in user
    assert ANTI_ANCHORING_INSTRUCTION in user
    assert "Age: 54 years" in user and "Sex: Male" in user


def test_step1_prompt_without_working_dx_still_safe() -> None:
    system, user = build_step1_prompts(Step1Input(30, "Female", "Headache"))
    assert system == STEP1_SYSTEM_PROMPT
    assert "none provided" in user


def test_step1_requires_symptoms() -> None:
    with pytest.raises(ValueError):
        build_step1_prompts(Step1Input(30, "Female", "  "))


def test_step2_prompt_contains_full_step1_context() -> None:
    system, user = build_step2_prompts(
        STEP1_CTX, "Troponin I: 2.4 ng/mL (< 0.04)", "ST depression V4-V6", image_count=2
    )
    for s in STEP2_SECTIONS:
        assert s in system
    assert "PRIOR" in system and "INCREASED" in system and "RULED OUT" in system
    assert "insufficient" in system
    for piece in [STEP1.symptoms, STEP1.exam_findings, "GERD", "Acute coronary syndrome",
                  "Troponin I: 2.4", "ST depression V4-V6", "ATTACHED REPORT IMAGES: 2"]:
        assert piece in user
    assert user.index("STEP 1 CONTEXT") < user.index("STEP 2 NEW EVIDENCE")


def test_step2_validation_and_truncation() -> None:
    with pytest.raises(ValueError):
        build_step2_prompts({}, "lab", "notes")
    with pytest.raises(ValueError):
        build_step2_prompts(STEP1_CTX, "", "  ")
    _, user = build_step2_prompts(STEP1_CTX, "x" * 500, "", max_lab_chars=100)
    assert "truncated: 400 characters omitted" in user


# ---------------------------------------------------------------- ollama
def test_health_ready_and_missing_model() -> None:
    tags = FakeResponse(body={"models": [{"name": "medgemma2:e4b"}, {"name": "llama3:latest"}]})
    client = OllamaClient(session=FakeSession(get=tags))  # type: ignore[arg-type]
    h = client.check_health()
    assert h.ok and h.reachable and "medgemma2:e4b" in h.installed_models
    missing = client.check_health("medgemma2:26b")
    assert missing.reachable and not missing.model_available
    assert "ollama pull medgemma2:26b" in missing.message
    assert client.check_health("llama3").model_available


def test_health_offline() -> None:
    client = OllamaClient(session=FakeSession(get=requests.ConnectionError()))  # type: ignore[arg-type]
    h = client.check_health()
    assert not h.ok and not h.reachable and "Start the Ollama app" in h.message


def test_stream_yields_chunks_and_sends_payload() -> None:
    sess = FakeSession(post=FakeResponse(lines=["", *ollama_lines("## 1. ", "Critique", "...")]))
    client = OllamaClient(session=sess)  # type: ignore[arg-type]
    out = list(client.stream_generate("SYS", "USER", images=["aW1n"], model="medgemma2:26b"))
    assert out == ["## 1. ", "Critique", "..."]
    sent = sess.posts[0]
    assert sent["url"].endswith("/api/chat")
    assert sent["json"]["model"] == "medgemma2:26b"
    assert sent["json"]["messages"][0] == {"role": "system", "content": "SYS"}
    assert sent["json"]["messages"][1]["images"] == ["aW1n"]
    assert sent["json"]["stream"] is True


@pytest.mark.parametrize(
    "post,exc",
    [
        (requests.ConnectionError(), OllamaConnectionError),
        (requests.Timeout(), OllamaTimeoutError),
        (FakeResponse(404, body={"error": "model not found"}), OllamaModelNotFoundError),
        (FakeResponse(500, body={"error": "model 'x' not found, try pulling it"}),
         OllamaModelNotFoundError),
        (FakeResponse(500, body={"error": "out of memory"}), OllamaError),
        (FakeResponse(lines=[json.dumps({"error": "boom"})]), OllamaError),
        (FakeResponse(lines=ollama_lines("a", "b"), raise_mid=requests.Timeout()),
         OllamaTimeoutError),
        (FakeResponse(lines=ollama_lines("a", "b"), raise_mid=requests.ConnectionError()),
         OllamaConnectionError),
    ],
)
def test_stream_errors_are_user_friendly(post: Any, exc: type[Exception]) -> None:
    client = OllamaClient(session=FakeSession(post=post))  # type: ignore[arg-type]
    with pytest.raises(exc) as info:
        list(client.stream_generate("s", "u"))
    assert str(info.value)


def test_stream_cancellation() -> None:
    client = OllamaClient(session=FakeSession(post=FakeResponse(lines=ollama_lines("a", "b"))))  # type: ignore[arg-type]
    ev = threading.Event()
    gen = client.stream_generate("s", "u", cancel_event=ev)
    assert next(gen) == "a"
    ev.set()
    with pytest.raises(GenerationCancelled):
        next(gen)


# ---------------------------------------------------------------- cloud
def sse(*texts: str) -> list[str]:
    return [
        "data: " + json.dumps({"candidates": [{"content": {"parts": [{"text": t}]}}]})
        for t in texts
    ]


PHI_PROMPT = "Patient Name: Rahul Verma  Age: 40\nMobile: 9876543210\nHb 9.1 g/dL"


def test_cloud_deidentifies_before_sending() -> None:
    sess = FakeSession(post=FakeResponse(lines=sse("ok ", "done")))
    client = CloudFallbackClient("k" * 39, "gemini-3.8-flash", session=sess)  # type: ignore[arg-type]
    out = list(client.stream_generate("SYS", PHI_PROMPT, doctor_confirmed=True))
    assert out == ["ok ", "done"]
    sent = json.dumps(sess.posts[0]["json"])
    assert "Rahul" not in sent and "Verma" not in sent and "9876543210" not in sent
    assert "Hb 9.1 g/dL" in sent and "Age: 40" in sent
    assert "systemInstruction" in sess.posts[0]["json"]
    assert "key=" not in sess.posts[0]["url"]
    assert sess.posts[0]["headers"]["x-goog-api-key"] == "k" * 39
    assert ":streamGenerateContent" in sess.posts[0]["url"]


def test_cloud_gemma_inlines_system_prompt() -> None:
    sess = FakeSession(post=FakeResponse(lines=sse("x")))
    client = CloudFallbackClient("key", "gemma-4-31b", session=sess)  # type: ignore[arg-type]
    list(client.stream_generate("SYS RULES", "case", doctor_confirmed=True))
    body = sess.posts[0]["json"]
    assert "systemInstruction" not in body
    assert body["contents"][0]["parts"][0]["text"].startswith("SYS RULES")


def test_cloud_refuses_without_confirmation_images_or_key() -> None:
    sess = FakeSession(post=FakeResponse(lines=sse("x")))
    client = CloudFallbackClient("key", session=sess)  # type: ignore[arg-type]
    with pytest.raises(CloudSafetyError):
        list(client.stream_generate("s", "u", doctor_confirmed=False))
    with pytest.raises(CloudSafetyError):
        list(client.stream_generate("s", "u", images=["aW1n"], doctor_confirmed=True))
    with pytest.raises(CloudError):
        list(CloudFallbackClient("").stream_generate("s", "u", doctor_confirmed=True))
    assert sess.posts == []


def test_cloud_refuses_when_deidentification_unverified(monkeypatch: pytest.MonkeyPatch) -> None:
    import src.core.deidentifier as d

    monkeypatch.setattr(d, "find_identifiers", lambda _t: ["name"])
    sess = FakeSession(post=FakeResponse(lines=sse("x")))
    client = CloudFallbackClient("key", session=sess)  # type: ignore[arg-type]
    with pytest.raises(CloudSafetyError):
        list(client.stream_generate("s", "u", doctor_confirmed=True))
    assert sess.posts == []


@pytest.mark.parametrize("status", [401, 429, 500])
def test_cloud_http_errors(status: int) -> None:
    client = CloudFallbackClient("key", session=FakeSession(post=FakeResponse(status)))  # type: ignore[arg-type]
    with pytest.raises(CloudError):
        list(client.stream_generate("s", "u", doctor_confirmed=True))


# ---------------------------------------------------------------- engine
def test_engine_routes_to_ollama_and_appends_disclaimer() -> None:
    sess = FakeSession(post=FakeResponse(lines=ollama_lines("A", "B")))
    cfg = AppConfig(ollama_model="medgemma2:26b")
    engine = AIEngine(cfg, ollama=OllamaClient(session=sess))  # type: ignore[arg-type]
    out = list(engine.stream_step1(STEP1))
    assert out[:2] == ["A", "B"] and out[-1] == DISCLAIMER_FOOTER
    assert sess.posts[0]["json"]["model"] == "medgemma2:26b"
    assert ANTI_ANCHORING_INSTRUCTION in sess.posts[0]["json"]["messages"][0]["content"]
    assert engine.model_name == "ollama:medgemma2:26b"


class SequenceSession(FakeSession):
    """Returns a different fake response for each POST."""

    def __init__(self, responses: list[FakeResponse]) -> None:
        super().__init__()
        self._responses = responses

    def post(self, url: str, **kw: Any) -> FakeResponse:
        self.posts.append({"url": url, **kw})
        return self._responses[len(self.posts) - 1]


def test_engine_retries_empty_answer_without_thinking() -> None:
    sess = SequenceSession([FakeResponse(lines=ollama_lines("  ", "\n")),
                            FakeResponse(lines=ollama_lines("## 1. Critique"))])
    engine = AIEngine(AppConfig(), ollama=OllamaClient(session=sess))  # type: ignore[arg-type]
    out = "".join(engine.stream_step1(STEP1))
    assert "## 1. Critique" in out and out.endswith(DISCLAIMER_FOOTER)
    assert "think" not in sess.posts[0]["json"] and sess.posts[1]["json"]["think"] is False


def test_engine_empty_answer_twice_is_an_error_not_a_blank() -> None:
    sess = SequenceSession([FakeResponse(lines=ollama_lines("")),
                            FakeResponse(lines=ollama_lines(""))])
    engine = AIEngine(AppConfig(), ollama=OllamaClient(session=sess))  # type: ignore[arg-type]
    with pytest.raises(OllamaError, match="empty answer"):
        list(engine.stream_step1(STEP1))


def cut_off_lines(*chunks: str) -> list[str]:
    lines = [json.dumps({"message": {"content": c}, "done": False}) for c in chunks]
    lines.append(json.dumps({"message": {"content": ""}, "done": True, "done_reason": "length"}))
    return lines


def test_engine_regenerates_a_cut_off_answer() -> None:
    sess = SequenceSession([FakeResponse(lines=cut_off_lines("## 1. Evidence", " Hb 14.8")),
                            FakeResponse(lines=ollama_lines("## 1. Evidence: P. vivax seen"))])
    engine = AIEngine(AppConfig(), ollama=OllamaClient(session=sess))  # type: ignore[arg-type]
    out = list(engine.stream_step2(STEP1_CTX, "Smear: P. vivax seen", ""))
    restart = out.index(STREAM_RESTART)
    assert out[restart + 1:] == ["## 1. Evidence: P. vivax seen", DISCLAIMER_FOOTER]
    assert sess.posts[1]["json"]["think"] is False


def test_engine_warns_when_still_cut_off() -> None:
    sess = SequenceSession([FakeResponse(lines=cut_off_lines("A")),
                            FakeResponse(lines=cut_off_lines("B"))])
    engine = AIEngine(AppConfig(), ollama=OllamaClient(session=sess))  # type: ignore[arg-type]
    out = list(engine.stream_step1(STEP1))
    assert TRUNCATED_NOTE in out and out[-1] == DISCLAIMER_FOOTER


def test_stream_ending_without_done_is_treated_as_cut_off() -> None:
    no_done = [json.dumps({"message": {"content": "## 1. Evidence"}, "done": False})]
    sess = SequenceSession([FakeResponse(lines=no_done),
                            FakeResponse(lines=ollama_lines("## 1. Evidence complete"))])
    engine = AIEngine(AppConfig(), ollama=OllamaClient(session=sess))  # type: ignore[arg-type]
    out = list(engine.stream_step1(STEP1))
    assert STREAM_RESTART in out and out[-2] == "## 1. Evidence complete"


def test_context_size_grows_with_long_reports() -> None:
    assert context_size("s" * 3000, "u" * 2000) == 8192
    assert context_size("s" * 3000, "u" * 14000) == 16384
    assert context_size("s", "u" * 80000) == 32768
    sess = FakeSession(post=FakeResponse(lines=ollama_lines("X")))
    engine = AIEngine(AppConfig(), ollama=OllamaClient(session=sess))  # type: ignore[arg-type]
    list(engine.stream_step2(STEP1_CTX, "Hb 9.1\n" * 3000, ""))
    assert sess.posts[0]["json"]["options"]["num_ctx"] > 8192


def test_engine_step2_ollama_sends_images() -> None:
    sess = FakeSession(post=FakeResponse(lines=ollama_lines("X")))
    engine = AIEngine(AppConfig(), ollama=OllamaClient(session=sess))  # type: ignore[arg-type]
    list(engine.stream_step2(STEP1_CTX, "Troponin 2.4", "notes", images=["aW1n"]))
    user = sess.posts[0]["json"]["messages"][1]
    assert user["images"] == ["aW1n"] and "Troponin 2.4" in user["content"]


def test_engine_cloud_withholds_images_and_deidentifies() -> None:
    sess = FakeSession(post=FakeResponse(lines=sse("Y")))
    cfg = AppConfig(ai_backend=BACKEND_CLOUD, cloud_api_key="key")
    engine = AIEngine(cfg, cloud=CloudFallbackClient("key", session=sess))  # type: ignore[arg-type]
    out = list(engine.stream_step2(
        STEP1_CTX, "Name: Rahul Verma\nTroponin 2.4", "notes", images=["aW1n"],
        cloud_confirmed=True,
    ))
    assert out == ["Y", DISCLAIMER_FOOTER]
    sent = json.dumps(sess.posts[0]["json"])
    assert "Rahul" not in sent and "aW1n" not in sent and "withheld" in sent
    assert "ATTACHED REPORT IMAGES" not in sent
    assert engine.model_name == "google_ai_studio:gemini-3.8-flash"
    assert engine.health().ok


def test_engine_health_and_preview() -> None:
    tags = FakeResponse(body={"models": [{"name": "medgemma2:e4b"}]})
    engine = AIEngine(AppConfig(), ollama=OllamaClient(session=FakeSession(get=tags)))  # type: ignore[arg-type]
    assert engine.health().ok
    preview = engine.preview_deidentification(PHI_PROMPT, "", "more text")
    assert "Rahul" not in preview.sanitized_text
    assert preview.redaction_report.total >= 2
    assert not AIEngine(AppConfig(ai_backend=BACKEND_CLOUD, cloud_api_key="")).health().ok
