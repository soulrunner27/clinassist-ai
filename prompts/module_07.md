# Module 07: Clinical Evaluation Harness & End-to-End Integration Tests

## Read First
- `docs/HARNESS.md`
- `docs/TESTING.md`
- `docs/SAFETY_SECURITY.md`

## Objectives
1. Implement `tests/test_integration.py`:
   - Full end-to-end automated pipeline test (with mocked AI responses so it runs fast and offline in CI):
     - Create case -> Run Step 1 -> Verify SQLite persistence -> Generate sample lab PDF -> Parse via PyMuPDF -> Run Step 2 -> Verify Step 1 context was included in Step 2 prompt -> Verify Step 2 saved -> Export report -> Verify History search finds the case.
2. Implement `tests/harness_eval.py` (Live Clinical Evaluation Harness per `docs/HARNESS.md`):
   - Contains 3–5 synthetic, de-identified clinical vignettes (each with Step 1 symptoms + an intentionally misleading or narrow doctor working diagnosis, followed by Step 2 lab values that point to the true diagnosis).
   - Evaluates the live local Ollama (`medgemma2`) model when run with `python tests/harness_eval.py` and checks:
     - Does Step 1 challenge the doctor's working diagnosis (anti-anchoring)?
     - Does Step 1 include must-not-miss red flags?
     - Does Step 2 update probabilities correctly after lab results (Bayesian updating)?
   - Outputs a concise pass/fail scorecard to `data/harness_report.md`.
3. Ensure `pytest` passes 100% across all unit and integration tests without requiring Ollama to be running during `pytest`.

## Verification & Auto-Advance
- Run `pytest -v`.
- Mark Module 07 `[x]` in `ROADMAP.md` and immediately proceed to `prompts/module_08.md`.