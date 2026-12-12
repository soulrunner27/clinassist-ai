# Module 05: Non-Blocking Threading Controller & Backend Facade

## Read First
- `docs/DESIGN.md` (Section 3: Threading Rules)
- `docs/CODING_STANDARDS.md`
- `docs/TESTING.md`

## Objectives
1. Implement `src/core/worker.py`:
   - Standard-library `threading.Thread` + `queue.Queue` task runner with event message types: `STREAM_CHUNK`, `STATUS_UPDATE`, `TASK_COMPLETE`, `TASK_ERROR`.
   - Supports cancellation flags so the doctor can stop a long generation safely.
2. Implement `src/core/controller.py` (`AppController`):
   - Clean boundary between CustomTkinter UI and all backend services (`CaseRepository`, `PDFExtractor`, `AIEngine`, `Config`).
   - Methods:
     - `check_services_async(queue)` -> checks Ollama + SQLite status for sidebar badges.
     - `run_step1_async(case_data, queue)` -> creates/updates SQLite case, streams Step 1 differential diagnosis, saves final Step 1 output to SQLite.
     - `parse_attachments_async(file_paths, queue)` -> runs PyMuPDF extraction off the main thread.
     - `run_step2_async(case_id, deeper_notes, attachments, queue)` -> loads Step 1 thread from SQLite, streams Step 2 Bayesian refinement, saves final Step 2 output to SQLite.
     - `export_case_markdown(case_id, output_path)` -> exports the full two-step clinical reasoning report to a local `.md` or `.txt` file.
3. Write `tests/test_controller.py` verifying non-blocking execution, queue event ordering, and end-to-end Step 1 -> Step 2 persistence with a mocked AI engine.

## Verification & Auto-Advance
- Run `pytest tests/test_controller.py`.
- Mark Module 05 `[x]` in `ROADMAP.md` and immediately proceed to `prompts/module_06.md`.