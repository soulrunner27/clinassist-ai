---
description: Full quality gate for ClinAssist AI — tests, PHI/secret guard, lint, optional live harness and exe rebuild, then a PASS/FAIL report.
argument-hint: "[quick | full]  (quick = tests + hooks only; full adds live harness + exe build)"
---

Run the ClinAssist AI verification gate (adapted from the ECC `verification-loop` skill) and
report the results. Use the project venv; never the Microsoft Store `python` stub. Run on
Windows PowerShell from the project root. Mode: `$ARGUMENTS` (default `quick`).

## Phases

1. **Tests (CRITICAL)** — `.\.venv\Scripts\python.exe -m pytest -q`
   Every test must pass. If anything fails, stop, diagnose and fix before continuing.
2. **PHI / secrets / lint guard (CRITICAL)** — `.\.venv\Scripts\python.exe scripts\check_hooks.py`
   All four checks must print `[OK]`. A PHI hit in a test file is only acceptable for clearly
   synthetic data marked `phi-ok`; never silence the guard for real-looking data.
3. **Clinical safety grep (CRITICAL)** — confirm, with Grep over `src/`:
   - no `print(` of case data and no logging of symptom/diagnosis text (logs use case ids only);
   - every cloud call still goes through `deidentify_or_raise` and the doctor-confirmation gate;
   - UI files (`src/ui/*.py`) import no `sqlite3`, `requests`, `pymupdf`/`fitz` or `ctypes`.
4. **Live clinical harness (full mode only, HIGH)** — only if Ollama is running:
   `.\.venv\Scripts\python.exe tests\harness_eval.py` (takes ~6 min; run in background).
   Read `data/harness_report.md`; for any FAIL read the raw output in
   `tests/harness/results/` before deciding whether it is a model miss or a scoring artefact.
5. **Build (full mode only)** — run `build.bat` by its full path in the background; confirm
   `dist\ClinicalAIAssistant\ClinicalAIAssistant.exe` has a fresh timestamp.

## Report

```
VERIFICATION REPORT — ClinAssist AI
Tests:        PASS/FAIL (passed/total)
PHI guard:    PASS/FAIL
Lint:         PASS/FAIL
Safety grep:  PASS/FAIL (issues)
Harness:      x/5 PASS | NOT RUN (reason)
Build:        PASS/FAIL | NOT RUN
Overall:      READY / NOT READY
Issues to fix: …
```

Use only synthetic vignettes. Never paste or create real patient data.
