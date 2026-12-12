"""Optional free-tier Google AI Studio fallback (``gemini-3.8-flash`` / ``gemma-4-31b``).

HARD SAFETY RULES (docs/SAFETY_SECURITY.md):
  1. Every text input is passed through :mod:`src.core.deidentifier` first; if the
     result cannot be verified clean, the request is refused.
  2. The doctor must explicitly confirm (``doctor_confirmed=True``) after reviewing
     the redaction report.
  3. Images are never sent: they cannot be automatically de-identified.
  4. The API key travels in a header, never in the URL.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Iterator

import requests

from src.ai.ollama_client import GenerationCancelled
from src.config import CLOUD_MODELS
from src.core.deidentifier import DeidentificationError, deidentify_or_raise

logger = logging.getLogger(__name__)

API_BASE = "https://generativelanguage.googleapis.com/v1beta"
CONNECT_TIMEOUT_S = 10

# App model names → AI Studio model ids. Edit here if Google renames a model.
CLOUD_MODEL_API_IDS: dict[str, str] = {m: m for m in CLOUD_MODELS}


class CloudError(RuntimeError):
    """Cloud request failed; ``str(exc)`` is a user-facing message."""


class CloudSafetyError(CloudError):
    """Request refused by the privacy gate (not de-identified / not confirmed / images)."""


class CloudFallbackClient:
    """Streaming REST client for Google AI Studio with a mandatory de-identification gate."""

    def __init__(
        self,
        api_key: str,
        model: str = CLOUD_MODELS[0],
        timeout_s: int = 300,
        session: requests.Session | None = None,
    ) -> None:
        """Configure the API key (stored locally only), model and timeout."""
        self.api_key = api_key
        self.model = model
        self.timeout_s = timeout_s
        self.session = session or requests.Session()

    def is_configured(self) -> bool:
        """True if an API key is set."""
        return bool(self.api_key.strip())

    @staticmethod
    def sanitize(text: str) -> str:
        """Return de-identified ``text`` or raise :class:`CloudSafetyError`."""
        try:
            return deidentify_or_raise(text).sanitized_text
        except DeidentificationError as exc:
            raise CloudSafetyError(str(exc)) from exc

    def build_payload(self, system_prompt: str, user_prompt: str) -> dict[str, object]:
        """Return the request body with the user prompt de-identified.

        Gemma models do not accept ``systemInstruction``, so for them the system
        prompt is prepended to the user turn.
        """
        clean_user = self.sanitize(user_prompt)
        clean_system = self.sanitize(system_prompt)
        body: dict[str, object] = {"generationConfig": {"temperature": 0.2}}
        if self.model.startswith("gemma"):
            body["contents"] = [
                {"role": "user", "parts": [{"text": f"{clean_system}\n\n{clean_user}"}]}
            ]
        else:
            body["systemInstruction"] = {"parts": [{"text": clean_system}]}
            body["contents"] = [{"role": "user", "parts": [{"text": clean_user}]}]
        return body

    def stream_generate(
        self,
        system_prompt: str,
        user_prompt: str,
        images: list[str] | None = None,
        doctor_confirmed: bool = False,
        cancel_event: threading.Event | None = None,
    ) -> Iterator[str]:
        """Stream a de-identified completion from Google AI Studio.

        Raises:
            CloudSafetyError: Not confirmed, images present, or de-identification failed.
            CloudError: Network / API errors.
            GenerationCancelled: If ``cancel_event`` is set mid-stream.
        """
        if not self.is_configured():
            raise CloudError("No Google AI Studio API key configured (Settings).")
        if not doctor_confirmed:
            raise CloudSafetyError(
                "Cloud request blocked: the doctor has not confirmed the de-identified text."
            )
        if images:
            raise CloudSafetyError(
                "Cloud request blocked: images cannot be automatically de-identified."
            )
        body = self.build_payload(system_prompt, user_prompt)  # de-identification gate
        api_model = CLOUD_MODEL_API_IDS.get(self.model, self.model)
        url = f"{API_BASE}/models/{api_model}:streamGenerateContent?alt=sse"
        started = time.monotonic()
        try:
            resp = self.session.post(
                url,
                json=body,
                headers={"x-goog-api-key": self.api_key, "Content-Type": "application/json"},
                stream=True,
                timeout=(CONNECT_TIMEOUT_S, self.timeout_s),
            )
        except requests.ConnectionError as exc:
            raise CloudError("No internet connection to Google AI Studio.") from exc
        except requests.Timeout as exc:
            raise CloudError("Google AI Studio did not respond in time.") from exc

        with resp:
            if resp.status_code in (401, 403):
                raise CloudError("Google AI Studio rejected the API key.")
            if resp.status_code == 429:
                raise CloudError("Free-tier rate limit reached. Wait a minute or use local mode.")
            if resp.status_code >= 400:
                raise CloudError(f"Google AI Studio error ({resp.status_code}).")
            try:
                for line in resp.iter_lines(decode_unicode=True):
                    if cancel_event is not None and cancel_event.is_set():
                        raise GenerationCancelled()
                    if not line or not line.startswith("data:"):
                        continue
                    try:
                        data = json.loads(line[5:].strip())
                    except json.JSONDecodeError:
                        continue
                    for cand in data.get("candidates", []):
                        for part in (cand.get("content") or {}).get("parts", []):
                            if part.get("text"):
                                yield part["text"]
            except (requests.ConnectionError, requests.Timeout,
                    requests.exceptions.ChunkedEncodingError) as exc:
                raise CloudError("Connection to Google AI Studio was lost.") from exc
        logger.info("Cloud inference completed in %.1fs", time.monotonic() - started)
