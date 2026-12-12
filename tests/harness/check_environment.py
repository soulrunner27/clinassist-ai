"""Environment readiness check (docs/HARNESS.md §3).

Verifies Python >= 3.11, the Ollama daemon and MedGemma 2 model, SQLite
read/write in the local data directory, and that PyMuPDF parses a synthetic PDF.

Usage: ``python tests/harness/check_environment.py``. Exit code 0 = ready.
"""

from __future__ import annotations

import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def check_python() -> tuple[bool, str]:
    """Python must be 3.11 or newer."""
    ok = sys.version_info >= (3, 11)
    return ok, f"Python {sys.version.split()[0]}" + ("" if ok else " (need >= 3.11)")


def check_ollama() -> tuple[bool, str]:
    """Ollama must be reachable with the configured model pulled."""
    from src.ai.ollama_client import OllamaClient
    from src.config import ConfigManager

    cfg = ConfigManager().load()
    health = OllamaClient(cfg.ollama_url, cfg.ollama_model).check_health()
    others = [m for m in health.installed_models if m.startswith("medgemma")]
    extra = f" (installed medgemma: {', '.join(others)})" if others else ""
    return health.ok, health.message + extra


def check_sqlite() -> tuple[bool, str]:
    """The local data directory must allow SQLite read/write."""
    from src.config import default_data_dir

    data = default_data_dir()
    try:
        data.mkdir(parents=True, exist_ok=True)
        probe = data / ".rw_probe.db"
        conn = sqlite3.connect(str(probe))
        conn.execute("CREATE TABLE IF NOT EXISTS t (x INTEGER)")
        conn.execute("INSERT INTO t VALUES (1)")
        conn.commit()
        conn.close()
        probe.unlink(missing_ok=True)
        return True, f"SQLite {sqlite3.sqlite_version} read/write OK in {data}"
    except (OSError, sqlite3.Error) as exc:
        return False, f"SQLite cannot write to {data}: {exc}"


def check_pymupdf() -> tuple[bool, str]:
    """PyMuPDF must create and parse a 1-page synthetic PDF."""
    try:
        import pymupdf

        from src.docs_parser.pdf_extractor import PDFExtractor

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "probe.pdf"
            doc = pymupdf.open()
            doc.new_page().insert_text((72, 72), "Hemoglobin: 13.5 g/dL")
            doc.save(str(path))
            doc.close()
            text = PDFExtractor().extract_pdf(path).text
        ok = "Hemoglobin" in text
        return ok, f"PyMuPDF {pymupdf.VersionBind} " + ("parses PDFs" if ok else "parse failed")
    except Exception as exc:  # noqa: BLE001
        return False, f"PyMuPDF error: {exc}"


def main() -> int:
    """Run all checks and print a summary."""
    checks = [("Python", check_python), ("Ollama + MedGemma 2", check_ollama),
              ("SQLite", check_sqlite), ("PyMuPDF", check_pymupdf)]
    all_ok = True
    for name, fn in checks:
        ok, msg = fn()
        all_ok = all_ok and ok
        print(f"[{'OK' if ok else 'FAIL'}] {name}: {msg}")
    print("Environment ready." if all_ok else "Environment NOT ready — see FAIL lines above.")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
