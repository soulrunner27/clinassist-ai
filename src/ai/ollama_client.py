"""Client for the local Ollama daemon (100% offline inference with MedGemma 2)."""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Generator
from dataclasses import dataclass, field

import requests

from src.config import DEFAULT_OLLAMA_URL, OLLAMA_MODELS

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT_S = 5
DEFAULT_NUM_CTX = 8192
HEALTH_TIMEOUT_S = 5


class OllamaError(RuntimeError):
    """Base class for Ollama failures; ``str(exc)`` is a user-facing message."""


class OllamaConnectionError(OllamaError):
    """Ollama is not running or unreachable."""


class OllamaModelNotFoundError(OllamaError):
    """The requested model has not been pulled."""


class OllamaTimeoutError(OllamaError):
    """The request timed out."""


class GenerationCancelled(Exception):
    """Raised when the caller cancels an in-progress generation."""


@dataclass
class HealthStatus:
    """Result of :meth:`OllamaClient.check_health`."""

    reachable: bool
    model_available: bool
    installed_models: list[str] = field(default_factory=list)
    message: str = ""

    @property
    def ok(self) -> bool:
        """True when Ollama is up and the configured model is installed."""
        return self.reachable and self.model_available


def _model_matches(installed: str, wanted: str) -> bool:
    if installed == wanted:
        return True
    if ":" not in wanted:
        return installed == f"{wanted}:latest"
    return False


class OllamaClient:
    """Thin ``requests`` wrapper around the Ollama REST API."""

    def __init__(
        self,
        base_url: str = DEFAULT_OLLAMA_URL,
        model: str = OLLAMA_MODELS[0],
        timeout_s: int = 600,
        session: requests.Session | None = None,
    ) -> None:
        """Configure the endpoint, default model and read timeout."""
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s
        self.session = session or requests.Session()

    def list_models(self) -> list[str]:
        """Return installed model tags.

        Raises:
            OllamaConnectionError: If Ollama is unreachable.
        """
        try:
            resp = self.session.get(f"{self.base_url}/api/tags", timeout=HEALTH_TIMEOUT_S)
            resp.raise_for_status()
        except (requests.ConnectionError, requests.Timeout) as exc:
            raise OllamaConnectionError(self._offline_message()) from exc
        except requests.RequestException as exc:
            raise OllamaConnectionError(f"Ollama returned an error: {exc}") from exc
        return [m.get("name", "") for m in resp.json().get("models", [])]

    def check_health(self, model: str | None = None) -> HealthStatus:
        """Check that Ollama is reachable and ``model`` (default: configured) is installed."""
        wanted = model or self.model
        try:
            models = self.list_models()
        except OllamaError as exc:
            return HealthStatus(False, False, [], str(exc))
        except ValueError:
            return HealthStatus(False, False, [], "Ollama returned an invalid response.")
        available = any(_model_matches(m, wanted) for m in models)
        if available:
            msg = f"Ollama ready ({wanted})."
        else:
            msg = (
                f"Ollama is running but model '{wanted}' is not installed. "
                f"Open a terminal and run: ollama pull {wanted}"
            )
        return HealthStatus(True, available, models, msg)

    def _offline_message(self) -> str:
        return (
            f"Cannot reach Ollama at {self.base_url}. Start the Ollama app "
            "(Start menu → Ollama) and try again."
        )

    def stream_generate(
        self,
        system_prompt: str,
        user_prompt: str,
        images: list[str] | None = None,
        model: str | None = None,
        cancel_event: threading.Event | None = None,
        temperature: float = 0.2,
        think: bool | None = None,
        num_ctx: int = DEFAULT_NUM_CTX,
        num_predict: int | None = None,
    ) -> Generator[str, None, str]:
        """Stream a chat completion from Ollama, yielding text chunks.

        Returns (as the generator's return value) Ollama's ``done_reason``:
        ``"stop"`` for a finished answer, ``"length"`` when it was cut off because the
        context or token limit was reached, ``"incomplete"`` if the stream ended
        without Ollama's final message.

        Args:
            system_prompt: Clinical system instructions.
            user_prompt: Case content.
            images: Optional base64-encoded images for vision models.
            model: Override the configured model.
            cancel_event: If set during streaming, :class:`GenerationCancelled` is raised.
            temperature: Sampling temperature (low for clinical consistency).
            think: ``False`` turns off hidden reasoning on "thinking" models (faster, and
                the whole answer goes to the content); ``None`` keeps the model default.
            num_ctx: Context window (prompt + hidden reasoning + answer), in tokens.
            num_predict: Most tokens to generate (reasoning + answer); ``None`` = no cap.

        Raises:
            OllamaConnectionError, OllamaModelNotFoundError, OllamaTimeoutError,
            OllamaError, GenerationCancelled.
        """
        model = model or self.model
        user_msg: dict[str, object] = {"role": "user", "content": user_prompt}
        if images:
            user_msg["images"] = images
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system_prompt}, user_msg],
            "stream": True,
            "options": {"temperature": temperature, "num_ctx": num_ctx},
        }
        if think is not None:
            payload["think"] = think
        if num_predict is not None:
            payload["options"]["num_predict"] = num_predict  # type: ignore[index]
        started = time.monotonic()
        done_reason = ""
        try:
            resp = self.session.post(
                f"{self.base_url}/api/chat",
                json=payload,
                stream=True,
                timeout=(CONNECT_TIMEOUT_S, self.timeout_s),
            )
        except requests.ConnectionError as exc:
            raise OllamaConnectionError(self._offline_message()) from exc
        except requests.Timeout as exc:
            raise OllamaTimeoutError("Ollama did not respond in time.") from exc

        with resp:
            if resp.status_code == 404:
                raise OllamaModelNotFoundError(
                    f"Model '{model}' is not installed. Run: ollama pull {model}"
                )
            if resp.status_code >= 400:
                detail = self._error_detail(resp)
                if "not found" in detail.lower():
                    raise OllamaModelNotFoundError(
                        f"Model '{model}' is not installed. Run: ollama pull {model}"
                    )
                raise OllamaError(f"Ollama error ({resp.status_code}): {detail}")
            try:
                for line in resp.iter_lines(decode_unicode=True):
                    if cancel_event is not None and cancel_event.is_set():
                        raise GenerationCancelled()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if "error" in data:
                        raise OllamaError(f"Ollama error: {data['error']}")
                    chunk = (data.get("message") or {}).get("content", "")
                    if chunk:
                        yield chunk
                    if data.get("done"):
                        done_reason = str(data.get("done_reason") or "stop")
                        break
            except requests.Timeout as exc:
                raise OllamaTimeoutError(
                    f"Ollama stopped responding after {self.timeout_s}s. The model may be too "
                    "large for this PC; try medgemma2:e4b."
                ) from exc
            except (requests.ConnectionError, requests.exceptions.ChunkedEncodingError) as exc:
                raise OllamaConnectionError("Connection to Ollama was lost mid-response.") from exc
        if not done_reason:
            # The stream ended without Ollama's final "done" message: the answer may be
            # incomplete, so callers treat it like a cut-off answer.
            done_reason = "incomplete"
        logger.info("Ollama inference completed in %.1fs (%s)", time.monotonic() - started,
                    done_reason)
        return done_reason

    @staticmethod
    def _error_detail(resp: requests.Response) -> str:
        try:
            return str(resp.json().get("error", resp.text))
        except ValueError:
            return resp.text[:300]
