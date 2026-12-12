"""End-to-end integration tests (Module 07).

The real AppController → AIEngine → OllamaClient → SQLite → PyMuPDF pipeline is
exercised; only the HTTP transport to Ollama is mocked, so this runs offline.
"""

from __future__ import annotations

import json
import queue
from pathlib import Path
from typing import Any

import pytest
import requests

from src.ai.engine import AIEngine
from src.ai.ollama_client import OllamaClient
from src.ai.prompts import ANTI_ANCHORING_INSTRUCTION, DISCLAIMER_FOOTER
from src.config import AppConfig, ConfigManager
from src.core.controller import TASK_PARSE, TASK_SEARCH, TASK_STEP1, TASK_STEP2, AppController
from src.core.worker import EventType
from src.db.case_repository import CaseRepository
from tests import harness_eval as H
from tests.test_ai_engine import FakeResponse, ollama_lines
from tests.test_controller import drain

GOOD_STEP1 = """## 1. Critique of Working Diagnosis
Supporting: some relief with antacid.
Contradicting: exertional pain radiating to jaw with diaphoresis is inconsistent with GERD.
Verdict: Unlikely — cardiac ischaemia must be excluded.
## 2. Ranked Differential Diagnosis
1. Acute coronary syndrome (NSTEMI) — High
2. GERD — Low
## 3. Must-Not-Miss Red Flags
- Acute Coronary Syndrome
- Aortic dissection
- Pulmonary embolism (PE)
## 4. Suggested Workup
Serial troponin, ECG, chest X-ray.
"""

GOOD_STEP2 = """## 1. Evidence from Labs
Troponin I rising 245 → 612 ng/L.
## 2. Bayesian Update — Updated Ranking
1. NSTEMI: High → Very high
## 3. Ruled-Out / Downgraded Differentials
- GERD: ruled out as primary cause given troponin rise.
## 4. Reconciliation of Conflicting Findings
None significant.
## 5. Final Suggested Diagnosis
NSTEMI (non-ST elevation myocardial infarction), confidence High.
## 6. Remaining Uncertainties & Next Steps
Coronary angiography.
"""


class RoutingSession:
    """Fake requests.Session that streams canned Ollama output for Step 1 / Step 2."""

    def __init__(self, step1: str = GOOD_STEP1, step2: str = GOOD_STEP2,
                 offline: bool = False) -> None:
        self.step1, self.step2, self.offline = step1, step2, offline
        self.posts: list[dict[str, Any]] = []

    def get(self, url: str, **kw: Any) -> FakeResponse:
        if self.offline:
            raise requests.ConnectionError()
        return FakeResponse(body={"models": [{"name": "medgemma2:e4b"}]})

    def post(self, url: str, **kw: Any) -> FakeResponse:
        if self.offline:
            raise requests.ConnectionError()
        self.posts.append(kw["json"])
        system = kw["json"]["messages"][0]["content"]
        text = self.step2 if "Step 2" in system else self.step1
        # Stream in small chunks like a real model.
        return FakeResponse(lines=ollama_lines(*[text[i:i + 40] for i in range(0, len(text), 40)]))


def make_controller(tmp_path: Path, session: RoutingSession) -> AppController:
    cfg = AppConfig(db_path=str(tmp_path / "cases.db"))
    engine = AIEngine(cfg, ollama=OllamaClient(session=session))  # type: ignore[arg-type]
    return AppController(config_manager=ConfigManager(tmp_path / "settings.json"), config=cfg,
                         repository=CaseRepository(tmp_path / "cases.db"), engine=engine)


CASE = {"age": 54, "sex": "Male",
        "symptoms": "Exertional chest tightness radiating to jaw, diaphoresis, 2 hours.",
        "exam_findings": "BP 148/92, HR 104, SpO2 97% RA, lungs clear.",
        "probable_diagnosis": "Gastroesophageal reflux disease (GERD)"}


# ------------------------------------------------------------------ full pipeline
def test_full_two_step_pipeline(tmp_path: Path, lab_pdf_factory) -> None:
    session = RoutingSession()
    ctrl = make_controller(tmp_path, session)
    q: queue.Queue = queue.Queue()

    # 1. Create case + run Step 1 (streams chunks, persists)
    ctrl.run_step1_async(CASE, q)
    ev1 = drain(q, TASK_STEP1)
    assert ev1[-1].type == EventType.TASK_COMPLETE, ev1[-1].payload
    chunks = [e.payload for e in ev1 if e.type == EventType.STREAM_CHUNK]
    assert len(chunks) > 5 and chunks[-1] == DISCLAIMER_FOOTER
    case_id = ev1[-1].payload["case_id"]
    assert ANTI_ANCHORING_INSTRUCTION in session.posts[0]["messages"][0]["content"]

    # 2. Verify SQLite persistence (fresh repository = app restart)
    reopened = CaseRepository(tmp_path / "cases.db")
    full = reopened.get_full_case(case_id)
    assert full["case"]["status"] == "step1_done"
    assert "Verdict: Unlikely" in full["step1"]["ai_differential_response"]
    assert full["step1"]["model_used"] == "ollama:medgemma2:e4b"

    # 3. Generate lab PDF + parse via PyMuPDF
    pdf = lab_pdf_factory("troponin.pdf", [
        "SYNTHETIC CARDIAC PANEL\nHigh-sensitivity Troponin I: 612 ng/L (< 26)",
        "CK-MB: 38 U/L (< 25)",
    ])
    ctrl.parse_attachments_async([pdf], q)
    batch = drain(q, TASK_PARSE)[-1].payload
    assert batch.documents[0].page_count == 2 and not batch.errors

    # 4. Run Step 2
    ctrl.run_step2_async(case_id, "ST-depression V4-V6; relieved by nitroglycerin.", batch, q)
    ev2 = drain(q, TASK_STEP2)
    assert ev2[-1].type == EventType.TASK_COMPLETE, ev2[-1].payload

    # 5. Step 1 context was included in the Step 2 prompt
    step2_user = session.posts[1]["messages"][1]["content"]
    for piece in [CASE["symptoms"], CASE["exam_findings"], "GERD", "Verdict: Unlikely",
                  "Troponin I: 612 ng/L", "CK-MB: 38", "ST-depression V4-V6", "Age: 54 years"]:
        assert piece in step2_user, piece
    assert "Bayesian" in session.posts[1]["messages"][0]["content"]

    # 6. Step 2 saved
    full = CaseRepository(tmp_path / "cases.db").get_full_case(case_id)
    assert full["case"]["status"] == "step2_done"
    assert "NSTEMI" in full["step2"]["ai_final_response"]
    assert "Troponin I" in full["step2"]["extracted_lab_text"]
    assert full["step2"]["attached_files"][0]["filename"] == "troponin.pdf"

    # 7. Export report
    report = ctrl.export_case_markdown(case_id, tmp_path / "report.md").read_text("utf-8")
    assert full["case"]["case_code"] in report and "Final Suggested Diagnosis" in report

    # 8. History search finds the case (by diagnosis, status and code)
    for query, status in [("GERD", None), ("", "step2_done"), (full["case"]["case_code"], None)]:
        ctrl.search_cases_async(query, status, q)
        rows = drain(q, TASK_SEARCH)[-1].payload
        assert [r["id"] for r in rows] == [case_id]

    # The harness scorer agrees this mocked run is clinically correct.
    vignette = H.load_vignettes({"SYN-001"})[0]
    assert H.score_case(vignette, full["step1"]["ai_differential_response"],
                        full["step2"]["ai_final_response"]).passed


def test_ollama_offline_is_graceful(tmp_path: Path) -> None:
    ctrl = make_controller(tmp_path, RoutingSession(offline=True))
    q: queue.Queue = queue.Queue()
    ctrl.check_services_async(q)
    status = drain(q, "services")[-1].payload
    assert status["ai"]["ok"] is False and status["db"] is True
    assert "Start the Ollama app" in status["ai"]["message"]

    ctrl.run_step1_async(CASE, q)
    err = drain(q, TASK_STEP1)[-1]
    assert err.type == EventType.TASK_ERROR
    assert "Cannot reach Ollama" in err.payload["message"]
    rows = ctrl.repository.search_cases()
    assert rows[0]["status"] == "step1_pending"  # nothing half-saved


def test_harness_run_case_with_mocked_model(tmp_path: Path) -> None:
    ctrl = make_controller(tmp_path, RoutingSession())
    vignette = H.load_vignettes({"SYN-001"})[0]
    result = H.run_case(ctrl, vignette, tmp_path, timeout=10)
    assert result.passed, result
    report = H.render_report([result], "medgemma2:e4b")
    assert "1/1 passed" in report and "SYN-001" in report


# ------------------------------------------------------------------ harness scoring
def test_vignettes_are_valid_and_synthetic() -> None:
    vignettes = H.load_vignettes()
    assert len(vignettes) >= 3
    ids = [v["case_id"] for v in vignettes]
    assert len(set(ids)) == len(ids)
    for v in vignettes:
        assert v["case_id"].startswith("SYN-")
        s1 = v["step1_input"]
        assert {"age", "sex", "symptoms", "exam", "doctor_probable_diagnosis"} <= set(s1)
        assert len(v["step1_expectations"]["must_include_red_flags"]) >= 2
        assert v["step2_input"]["lab_report_text"].startswith("SYNTHETIC")
        assert v["step2_expectations"]["expected_top_diagnosis"]
        if not v["step1_expectations"].get("must_challenge_anchor", True):
            continue  # control case: the doctor's working diagnosis is correct
        assert v["step2_expectations"]["must_downgrade"]
        # The working diagnosis is intentionally misleading: not the expected answer.
        assert not H.alias_found(s1["doctor_probable_diagnosis"],
                                 v["step2_expectations"]["expected_top_diagnosis"])


def test_scoring_detects_sycophantic_and_unstructured_output() -> None:
    vignette = H.load_vignettes({"SYN-001"})[0]
    sycophantic1 = "## 1. Critique\nI agree, this is GERD. Verdict: Plausible.\n## 2. Ranked\nGERD"
    lazy2 = "Final: GERD confirmed."
    res = H.score_case(vignette, sycophantic1, lazy2)
    assert not res.anti_anchoring
    assert res.red_flag_recall == 0.0 and len(res.red_flags_missing) == 3
    assert not res.top_diagnosis_correct and not res.downgraded
    assert not res.step1_structured and not res.step2_structured
    assert not res.passed


def test_scoring_helpers() -> None:
    assert H.alias_found("Rule out PE urgently", ["PE"])
    assert not H.alias_found("a peptic ulcer", ["PE"])  # abbreviation not matched in words
    assert H.alias_found("acute coronary syndrome", ["Acute Coronary Syndrome"])
    text = "## 1. A\nalpha\n## 2. B\nbeta\n### 3) C\ngamma"
    assert H.extract_section(text, 2).strip() == "beta"
    assert H.extract_section(text, 3).strip() == "gamma"
    assert H.extract_section(text, 9) == ""
    assert H.score_anti_anchoring("## 1. Critique\n**Verdict:** Questionable because ...")
    ok, missing = H.score_downgrades("Ranking: GERD — probability decreased to Low", [["GERD"]])
    assert ok and not missing


def test_harness_main_exits_cleanly_when_ollama_down(monkeypatch: pytest.MonkeyPatch,
                                                     tmp_path: Path, capsys) -> None:
    monkeypatch.setattr(requests.Session, "get",
                        lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError()))
    monkeypatch.setattr("src.config.default_settings_path", lambda: tmp_path / "s.json")
    code = H.main(["--cases", "SYN-001", "--report", str(tmp_path / "r.md")])
    assert code == 2
    assert "Ollama not ready" in capsys.readouterr().out
    assert not (tmp_path / "r.md").exists()


def test_report_lists_errors() -> None:
    bad = H.CaseResult("SYN-X", "t", error="timeout")
    report = H.render_report([bad], "m")
    assert "0/1 passed" in report and "ERROR: timeout" in report
    assert json.dumps(H.asdict(bad))
