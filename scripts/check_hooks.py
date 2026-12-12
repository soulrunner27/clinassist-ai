"""Lightweight repository validation hook (docs/HOOKS.md).

Checks:
  * phi-pattern-guard: phone numbers, Aadhaar/SSN-like IDs and emails in source/tests.
  * secrets: Google API keys or hard-coded ``api_key = "..."`` values.
  * no-large-binaries: ``.db``/``.sqlite3``/``.exe``/``.pdf`` files outside ignored dirs.
  * syntax: every ``.py`` file compiles.
  * lint (optional): runs ``ruff check`` if ruff is installed.

Lines containing the marker ``phi-ok`` are skipped by the PHI guard, as are files
whose first 8 lines contain ``phi-guard: synthetic-fixtures``. Use these only for
clearly fabricated test fixtures (e.g. de-identifier tests). Secrets are always checked.

Usage: ``python scripts/check_hooks.py [--no-lint]``. Exit code 0 = clean.
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import shutil
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {
    ".git", ".venv", "venv", ".venv_build", "__pycache__", ".pytest_cache",
    ".ruff_cache", "build", "dist", "data", "results",
    "Output",  # installer\Output (gitignored build output)
}
TEXT_SUFFIXES = {".py", ".json", ".md", ".txt", ".toml", ".yaml", ".yml", ".spec", ".bat", ".cfg"}
SCAN_DIRS = ("src", "tests", "scripts")
BINARY_SUFFIXES = {".db", ".sqlite3", ".exe", ".pdf"}
PHI_MARKER = "phi-ok"
FILE_MARKER = "phi-guard: synthetic-fixtures"

PHI_PATTERNS: dict[str, re.Pattern[str]] = {
    "phone": re.compile(
        r"(?<![\w.])(?:\+?\d{1,3}[\s-]?)?(?:\(\d{3}\)\s?|\d{3}[\s.-])\d{3}[\s.-]\d{4}(?!\d)"
    ),
    "in_mobile": re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)"),
    "aadhaar": re.compile(r"(?<!\d)\d{4}\s\d{4}\s\d{4}(?!\d)"),
    "ssn": re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)"),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
}
SECRET_PATTERNS: dict[str, re.Pattern[str]] = {
    "google_api_key": re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    "hardcoded_key": re.compile(r"api_key\s*=\s*[\"'][A-Za-z0-9_\-]{20,}[\"']"),
}


def iter_files(base: Path, suffixes: set[str] | None = None) -> Iterable[Path]:
    """Yield files under ``base`` skipping ignored directories."""
    for path in base.rglob("*"):
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts[:-1]):
            continue
        if path.is_file() and (suffixes is None or path.suffix.lower() in suffixes):
            yield path


def check_phi_and_secrets() -> list[str]:
    """Return violations of the PHI and secret patterns."""
    problems: list[str] = []
    for d in SCAN_DIRS:
        base = ROOT / d
        if not base.exists():
            continue
        for path in iter_files(base, TEXT_SUFFIXES):
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except (UnicodeDecodeError, OSError):
                continue
            rel = path.relative_to(ROOT)
            synthetic_file = any(FILE_MARKER in ln for ln in lines[:8])
            for no, line in enumerate(lines, 1):
                for name, pat in SECRET_PATTERNS.items():
                    if pat.search(line):
                        problems.append(f"{rel}:{no}: possible secret ({name})")
                if synthetic_file or PHI_MARKER in line or path.name == "check_hooks.py":
                    continue
                for name, pat in PHI_PATTERNS.items():
                    if pat.search(line):
                        problems.append(f"{rel}:{no}: possible PHI ({name})")
    return problems


def check_binaries() -> list[str]:
    """Return database/executable/PDF files that must not be committed."""
    return [
        f"{p.relative_to(ROOT)}: binary/clinical data file must not be committed"
        for p in iter_files(ROOT, BINARY_SUFFIXES)
    ]


def check_syntax() -> list[str]:
    """Return Python files that fail to compile."""
    problems: list[str] = []
    for path in iter_files(ROOT, {".py"}):
        try:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        except SyntaxError as exc:
            problems.append(f"{path.relative_to(ROOT)}:{exc.lineno}: syntax error: {exc.msg}")
    return problems


def check_lint() -> list[str]:
    """Run ruff if available; return a single failure entry on lint errors."""
    if importlib.util.find_spec("ruff") is not None:
        cmd = [sys.executable, "-m", "ruff"]
    elif shutil.which("ruff") is not None:
        cmd = ["ruff"]
    else:
        print("  (ruff not installed - lint skipped)")
        return []
    proc = subprocess.run(
        [*cmd, "check", "src", "tests", "scripts"], cwd=ROOT, capture_output=True, text=True
    )
    if proc.returncode != 0:
        return [f"ruff: lint errors\n{proc.stdout.strip()}"]
    return []


def main(argv: list[str] | None = None) -> int:
    """Run all checks and return a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-lint", action="store_true", help="skip ruff")
    args = parser.parse_args(argv)

    checks = [
        ("PHI / secrets guard", check_phi_and_secrets),
        ("No large binaries / DB files", check_binaries),
        ("Python syntax", check_syntax),
    ]
    if not args.no_lint:
        checks.append(("Lint (ruff)", check_lint))

    failed = False
    for name, fn in checks:
        problems = fn()
        print(f"[{'FAIL' if problems else 'OK'}] {name}")
        for p in problems:
            print(f"    {p}")
        failed = failed or bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
