"""Tests for src/config.py (Module 01)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.config import (
    BACKEND_CLOUD,
    BACKEND_OLLAMA,
    CLOUD_MODELS,
    DEFAULT_OLLAMA_URL,
    OLLAMA_MODELS,
    AppConfig,
    ConfigError,
    ConfigManager,
)


def test_defaults() -> None:
    cfg = AppConfig()
    assert cfg.ai_backend == BACKEND_OLLAMA
    assert cfg.ollama_url == DEFAULT_OLLAMA_URL == "http://localhost:11434"
    assert cfg.ollama_model == "medgemma2:e4b"
    assert "medgemma2:26b" in OLLAMA_MODELS
    assert set(CLOUD_MODELS) == {"gemini-3.8-flash", "gemma-4-31b"}
    assert cfg.theme == "Dark"
    cfg.validate()


def test_load_creates_default_file(tmp_settings_path: Path) -> None:
    mgr = ConfigManager(tmp_settings_path)
    cfg = mgr.load()
    assert tmp_settings_path.exists()
    assert cfg == AppConfig()


def test_save_load_roundtrip(tmp_settings_path: Path) -> None:
    mgr = ConfigManager(tmp_settings_path)
    cfg = AppConfig(ollama_model="medgemma2:26b", theme="Light", cloud_model="gemma-4-31b")
    mgr.save(cfg)
    assert mgr.load() == cfg


def test_unknown_keys_ignored(tmp_settings_path: Path) -> None:
    tmp_settings_path.write_text(json.dumps({"theme": "Light", "bogus": 1}), encoding="utf-8")
    assert ConfigManager(tmp_settings_path).load().theme == "Light"


def test_corrupt_file_falls_back_to_defaults(tmp_settings_path: Path) -> None:
    tmp_settings_path.write_text("{not json", encoding="utf-8")
    assert ConfigManager(tmp_settings_path).load() == AppConfig()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"ai_backend": "openai"},
        {"ollama_url": "localhost:11434"},
        {"ollama_model": " "},
        {"cloud_model": "gpt-x"},
        {"theme": "Blue"},
        {"request_timeout_s": 0},
        {"ai_backend": BACKEND_CLOUD, "cloud_api_key": ""},
    ],
)
def test_validation_rejects_bad_values(kwargs: dict[str, object]) -> None:
    with pytest.raises(ConfigError):
        AppConfig(**kwargs).validate()  # type: ignore[arg-type]


def test_save_rejects_invalid(tmp_settings_path: Path) -> None:
    with pytest.raises(ConfigError):
        ConfigManager(tmp_settings_path).save(AppConfig(theme="Neon"))
    assert not tmp_settings_path.exists()


def test_cloud_without_key_loads_as_local(tmp_settings_path: Path) -> None:
    tmp_settings_path.write_text(json.dumps({"ai_backend": BACKEND_CLOUD}), encoding="utf-8")
    assert ConfigManager(tmp_settings_path).load().ai_backend == BACKEND_OLLAMA


def test_resolved_db_path(tmp_path: Path) -> None:
    assert AppConfig(db_path=str(tmp_path / "x.db")).resolved_db_path() == tmp_path / "x.db"
    assert AppConfig().resolved_db_path().name == "clinical_cases.db"


def test_check_hooks_script_runs() -> None:
    from scripts import check_hooks

    assert check_hooks.check_syntax() == []
