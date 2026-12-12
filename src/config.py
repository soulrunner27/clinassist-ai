"""Application configuration: paths, AI backend selection, and persisted settings.

Settings are stored as JSON in ``data/settings.json`` (running from source) or
``%LOCALAPPDATA%\\ClinAssistAI\\settings.json`` (packaged ``.exe``). The file may
contain the optional Google AI Studio API key, so it is git-ignored and never
committed.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

logger = logging.getLogger(__name__)

APP_NAME = "ClinAssist AI"
APP_SUBTITLE = "Local Clinical DSS"
APP_DIR_NAME = "ClinAssistAI"

# --- AI backends -----------------------------------------------------------
BACKEND_OLLAMA = "ollama"
BACKEND_CLOUD = "google_ai_studio"
SUPPORTED_BACKENDS: tuple[str, ...] = (BACKEND_OLLAMA, BACKEND_CLOUD)

DEFAULT_OLLAMA_URL = "http://localhost:11434"
OLLAMA_MODELS: tuple[str, ...] = ("medgemma2:e4b", "medgemma2:26b")
CLOUD_MODELS: tuple[str, ...] = ("gemini-3.8-flash", "gemma-4-31b")
THEMES: tuple[str, ...] = ("Dark", "Light")

# --- Attachment limits (docs/SAFETY_SECURITY.md) ----------------------------
ALLOWED_ATTACHMENT_EXTENSIONS: tuple[str, ...] = (".pdf", ".png", ".jpg", ".jpeg")
MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024

CLINICAL_DISCLAIMER = (
    "AI-assisted differential for clinician review only. "
    "Verify all findings and red flags independently."
)


class ConfigError(ValueError):
    """Raised when a configuration value is invalid."""


def project_root() -> Path:
    """Return the repository root when running from source."""
    return Path(__file__).resolve().parent.parent


def is_frozen() -> bool:
    """Return True when running as a PyInstaller-built executable."""
    return bool(getattr(sys, "frozen", False))


def default_data_dir() -> Path:
    """Return the writable local data directory.

    From source this is ``<project>/data``. When packaged it is
    ``%LOCALAPPDATA%\\ClinAssistAI`` because ``Program Files`` is read-only.
    """
    if is_frozen():
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / APP_DIR_NAME
    return project_root() / "data"


def default_settings_path() -> Path:
    """Return the default ``settings.json`` location."""
    return default_data_dir() / "settings.json"


def default_db_path() -> Path:
    """Return the default SQLite database location."""
    return default_data_dir() / "clinical_cases.db"


@dataclass
class AppConfig:
    """User-editable application settings.

    Attributes:
        ai_backend: ``"ollama"`` (default, offline) or ``"google_ai_studio"``.
        ollama_url: Base URL of the local Ollama daemon.
        ollama_model: Local MedGemma 2 model tag.
        cloud_model: Google AI Studio model id for the optional fallback.
        cloud_api_key: Free-tier AI Studio key (stored locally only).
        theme: ``"Dark"`` or ``"Light"``.
        db_path: Custom SQLite path; empty string means the default location.
        request_timeout_s: Read timeout for AI requests, in seconds.
    """

    ai_backend: str = BACKEND_OLLAMA
    ollama_url: str = DEFAULT_OLLAMA_URL
    ollama_model: str = OLLAMA_MODELS[0]
    cloud_model: str = CLOUD_MODELS[0]
    cloud_api_key: str = ""
    theme: str = "Dark"
    db_path: str = ""
    request_timeout_s: int = 600

    def validate(self) -> None:
        """Validate all fields.

        Raises:
            ConfigError: If any field holds an unsupported value.
        """
        if self.ai_backend not in SUPPORTED_BACKENDS:
            raise ConfigError(f"Unsupported AI backend: {self.ai_backend!r}")
        if not self.ollama_url.startswith(("http://", "https://")):
            raise ConfigError("Ollama URL must start with http:// or https://")
        if not self.ollama_model.strip():
            raise ConfigError("Ollama model must not be empty")
        if self.cloud_model not in CLOUD_MODELS:
            raise ConfigError(f"Unsupported cloud model: {self.cloud_model!r}")
        if self.theme not in THEMES:
            raise ConfigError(f"Unsupported theme: {self.theme!r}")
        if not isinstance(self.request_timeout_s, int) or self.request_timeout_s <= 0:
            raise ConfigError("request_timeout_s must be a positive integer")
        if self.ai_backend == BACKEND_CLOUD and not self.cloud_api_key.strip():
            raise ConfigError("Cloud fallback selected but no Google AI Studio API key is set")

    def resolved_db_path(self) -> Path:
        """Return the effective SQLite database path."""
        return Path(self.db_path) if self.db_path.strip() else default_db_path()

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-serialisable dict of the settings."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> AppConfig:
        """Build a config from a dict, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})  # type: ignore[arg-type]


class ConfigManager:
    """Loads and saves :class:`AppConfig` to a local JSON file."""

    def __init__(self, path: Path | None = None) -> None:
        """Create a manager for ``path`` (defaults to :func:`default_settings_path`)."""
        self.path = Path(path) if path else default_settings_path()

    def load(self) -> AppConfig:
        """Load settings, creating a default file if none exists.

        A corrupt or invalid file falls back to defaults (and is not overwritten)
        so the app always starts.
        """
        if not self.path.exists():
            config = AppConfig()
            self.save(config)
            return config
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ConfigError("settings.json must contain a JSON object")
            config = AppConfig.from_dict(raw)
            # Allow a saved cloud backend without a key to load, but fall back to local.
            if config.ai_backend == BACKEND_CLOUD and not config.cloud_api_key.strip():
                config.ai_backend = BACKEND_OLLAMA
            config.validate()
            return config
        except (OSError, json.JSONDecodeError, ConfigError, TypeError) as exc:
            logger.warning("Settings file unreadable (%s); using defaults.", type(exc).__name__)
            return AppConfig()

    def save(self, config: AppConfig) -> None:
        """Validate and persist ``config`` atomically.

        Raises:
            ConfigError: If the config is invalid.
        """
        config.validate()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(config.to_dict(), indent=2), encoding="utf-8")
        os.replace(tmp, self.path)
