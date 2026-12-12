"""Shared pytest fixtures. No test here requires a running Ollama daemon."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.config import AppConfig  # noqa: E402


@pytest.fixture()
def tmp_settings_path(tmp_path: Path) -> Path:
    """Return a temporary settings.json path."""
    return tmp_path / "settings.json"


@pytest.fixture()
def tmp_db_path(tmp_path: Path) -> Path:
    """Return a temporary SQLite database path."""
    return tmp_path / "test_cases.db"


@pytest.fixture()
def default_config(tmp_db_path: Path) -> AppConfig:
    """Return a default config pointed at a temporary database."""
    return AppConfig(db_path=str(tmp_db_path))


def make_lab_pdf(path: Path, pages: list[str]) -> Path:
    """Create a synthetic multi-page lab report PDF with PyMuPDF."""
    import pymupdf

    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(50, 50, 550, 800), text, fontsize=11)
    doc.save(str(path))
    doc.close()
    return path


@pytest.fixture()
def lab_pdf_factory(tmp_path: Path):
    """Return a factory ``(name, pages) -> Path`` that writes synthetic lab PDFs."""

    def _factory(name: str, pages: list[str]) -> Path:
        return make_lab_pdf(tmp_path / name, pages)

    return _factory


@pytest.fixture(autouse=True)
def no_blocking_dialogs(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never let a modal messagebox block the test run (answers 'yes' / OK)."""
    from tkinter import messagebox

    for name in ("showinfo", "showwarning", "showerror"):
        monkeypatch.setattr(messagebox, name, lambda *a, **k: "ok")
    for name in ("askyesno", "askokcancel"):
        monkeypatch.setattr(messagebox, name, lambda *a, **k: True)
