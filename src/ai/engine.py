"""Unified AI facade routing to local Ollama (default) or the de-identified cloud fallback."""

from __future__ import annotations

import logging
import threading
from collections.abc import Generator, Iterator
from typing import Any

from src.ai.cloud_fallback import CloudFallbackClient
from src.ai.ollama_client import HealthStatus, OllamaClient, OllamaError
from src.ai.prompts import (
    DISCLAIMER_FOOTER,
    Step1Input,
    build_step1_prompts,
    build_step2_prompts,
)
from src.config import BACKEND_CLOUD, AppConfig
from src.core.deidentifier import DeidentificationResult, deidentify
from src.core.worker import STREAM_RESTART

logger = logging.getLogger(__name__)

TRUNCATED_NOTE = (
    "\n\n**[⚠ This answer was cut off before the end — it may be missing sections, "
    "including the final diagnosis. Remove unneeded attachments or run the step again.]**"
)
CUT_OFF_REASONS = ("length", "incomplete")
# Room for the model's hidden reasoning plus the answer, on top of the prompt.
ANSWER_TOKEN_RESERVE = 6144
CHARS_PER_TOKEN = 3.0  # conservative for clinical text with numbers and abbreviations
TOKENS_PER_IMAGE = 300
# Cap on reasoning + answer. A normal Step 1/2 uses about 2,000 tokens; a runaway
# reasoning loop is cut here (about a minute) and the answer is redone without it.
MAX_ANSWER_TOKENS = 5120


def context_size(system_prompt: str, user_prompt: str, image_count: int = 0) -> int:
    """Return an Ollama context window big enough for this prompt plus the answer.

    Uses 8192 tokens for ordinary cases and 16384 / 32768 only for long reports, so
    the model is not reloaded with a bigger (slower, more memory) window every time.
    """
    need = ((len(system_prompt) + len(user_prompt)) / CHARS_PER_TOKEN
            + image_count * TOKENS_PER_IMAGE + ANSWER_TOKEN_RESERVE)
    for size in (8192, 16384):
        if need <= size:
            return size
    return 32768

CLOUD_IMAGES_WITHHELD_NOTE = (
    "\n\n[{n} report image(s) were withheld from the cloud request for privacy; "
    "only de-identified text was sent.]"
)


class AIEngine:
    """Builds clinical prompts and streams responses from the configured backend."""

    def __init__(
        self,
        config: AppConfig,
        ollama: OllamaClient | None = None,
        cloud: CloudFallbackClient | None = None,
    ) -> None:
        """Create clients from ``config`` (injectable for tests)."""
        self.config = config
        self.ollama = ollama or OllamaClient(
            config.ollama_url, config.ollama_model, config.request_timeout_s
        )
        self.cloud = cloud or CloudFallbackClient(
            config.cloud_api_key, config.cloud_model, config.request_timeout_s
        )

    # ------------------------------------------------------------- properties
    @property
    def uses_cloud(self) -> bool:
        """True if the cloud fallback backend is selected."""
        return self.config.ai_backend == BACKEND_CLOUD

    @property
    def model_name(self) -> str:
        """Human-readable ``backend:model`` label stored with each record."""
        if self.uses_cloud:
            return f"google_ai_studio:{self.config.cloud_model}"
        return f"ollama:{self.config.ollama_model}"

    def health(self) -> HealthStatus:
        """Return backend readiness for the sidebar badge."""
        if self.uses_cloud:
            ok = self.cloud.is_configured()
            msg = "Cloud fallback configured." if ok else "Cloud API key missing (Settings)."
            return HealthStatus(ok, ok, [self.config.cloud_model], msg)
        return self.ollama.check_health(self.config.ollama_model)

    # --------------------------------------------------------- cloud preview
    @staticmethod
    def preview_deidentification(*texts: str) -> DeidentificationResult:
        """Return what would be sent to the cloud, for the doctor to review and confirm."""
        return deidentify("\n\n".join(t for t in texts if t))

    # -------------------------------------------------------------- streaming
    def _stream(
        self,
        system_prompt: str,
        user_prompt: str,
        images: list[str] | None,
        cancel_event: threading.Event | None,
        cloud_confirmed: bool,
    ) -> Iterator[str]:
        if self.uses_cloud:
            if images:
                user_prompt += CLOUD_IMAGES_WITHHELD_NOTE.format(n=len(images))
            yield from self.cloud.stream_generate(
                system_prompt, user_prompt, images=None,
                doctor_confirmed=cloud_confirmed, cancel_event=cancel_event,
            )
        else:
            got_text, reason = yield from self._stream_local(
                system_prompt, user_prompt, images, cancel_event, think=None)
            if not got_text or reason in CUT_OFF_REASONS:
                # The model's hidden reasoning occasionally runs on and fills the context,
                # leaving the answer empty or cut off mid-way (a cut-off Step 2 once hid a
                # positive malaria smear). Redo it once with reasoning off.
                logger.warning("Local answer %s; regenerating without thinking",
                               "cut off" if got_text else "empty")
                if got_text:
                    yield STREAM_RESTART
                got_text, reason = yield from self._stream_local(
                    system_prompt, user_prompt, images, cancel_event, think=False)
            if not got_text:
                raise OllamaError(
                    "The AI returned an empty answer twice. Please run the step again; "
                    "if it keeps happening, restart Ollama."
                )
            if reason in CUT_OFF_REASONS:
                yield TRUNCATED_NOTE
        yield DISCLAIMER_FOOTER

    def _stream_local(
        self,
        system_prompt: str,
        user_prompt: str,
        images: list[str] | None,
        cancel_event: threading.Event | None,
        think: bool | None,
    ) -> Generator[str, None, tuple[bool, str]]:
        """Stream from Ollama; return ``(any non-blank text, done_reason)``."""
        got_text = False
        stream = self.ollama.stream_generate(
            system_prompt, user_prompt, images=images or None,
            model=self.config.ollama_model, cancel_event=cancel_event, think=think,
            num_ctx=context_size(system_prompt, user_prompt, len(images or [])),
            num_predict=MAX_ANSWER_TOKENS,
        )
        while True:
            try:
                chunk = next(stream)
            except StopIteration as stop:
                return got_text, str(stop.value or "")
            got_text = got_text or bool(chunk.strip())
            yield chunk

    def stream_step1(
        self,
        data: Step1Input,
        cancel_event: threading.Event | None = None,
        cloud_confirmed: bool = False,
    ) -> Iterator[str]:
        """Stream the Step 1 anti-anchoring differential (ends with the disclaimer)."""
        system_prompt, user_prompt = build_step1_prompts(data)
        yield from self._stream(system_prompt, user_prompt, None, cancel_event, cloud_confirmed)

    def read_history_page(
        self,
        page_text: str,
        images: list[str] | None,
        cancel_event: threading.Event | None = None,
    ) -> str:
        """Transcribe a written history (photo / PDF) into case-sheet JSON.

        Always uses the LOCAL Ollama model: photos of case sheets are never sent to
        the cloud, whatever backend is selected for Step 1 / Step 2.
        """
        from src.core.history_import import IMPORT_SYSTEM_PROMPT, build_import_prompt

        parts = list(self.ollama.stream_generate(
            IMPORT_SYSTEM_PROMPT, build_import_prompt(page_text), images=images or None,
            model=self.config.ollama_model, cancel_event=cancel_event, temperature=0.0,
            think=False,  # transcription needs no reasoning; thinking left content empty
        ))
        return "".join(parts)

    def read_lab_report(
        self,
        images: list[str],
        page_text: str = "",
        cancel_event: threading.Event | None = None,
    ) -> str:
        """Transcribe a photographed / scanned lab report into "Test : value unit" lines.

        Always uses the LOCAL Ollama model: report photos are never sent to the cloud,
        whatever backend is selected for Step 1 / Step 2.
        """
        from src.core.report_reader import TRANSCRIBE_SYSTEM_PROMPT, build_transcribe_prompt

        user = build_transcribe_prompt(page_text)
        parts = list(self.ollama.stream_generate(
            TRANSCRIBE_SYSTEM_PROMPT, user, images=images or None,
            model=self.config.ollama_model, cancel_event=cancel_event, temperature=0.0,
            think=False, num_ctx=context_size(TRANSCRIBE_SYSTEM_PROMPT, user, len(images)),
        ))
        return "".join(parts)

    def stream_step2(
        self,
        step1_context: dict[str, Any],
        extracted_lab_text: str,
        deeper_notes: str,
        images: list[str] | None = None,
        cancel_event: threading.Event | None = None,
        cloud_confirmed: bool = False,
    ) -> Iterator[str]:
        """Stream the Step 2 Bayesian refinement (ends with the disclaimer)."""
        sent_images = 0 if self.uses_cloud else len(images or [])
        system_prompt, user_prompt = build_step2_prompts(
            step1_context, extracted_lab_text, deeper_notes, image_count=sent_images
        )
        yield from self._stream(system_prompt, user_prompt, images, cancel_event, cloud_confirmed)
