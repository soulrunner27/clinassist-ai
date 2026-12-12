# Module 02: Local SQLite Database & Stateful Case Repository

## Read First
- `docs/CODING_STANDARDS.md`
- `docs/SAFETY_SECURITY.md`
- `docs/TESTING.md`

## Objectives
1. Implement `src/db/database.py`:
   - SQLite connection manager storing the database locally at `data/clinical_cases.db`.
   - Safe schema initialization on startup with foreign keys enabled.
   - Schema must support the full two-step stateful clinical thread:
     - `cases`: `id`, `case_code` (anonymous identifier, e.g., `CASE-2026-0001`), `age`, `sex`, `status` (`step1_pending`, `step1_done`, `step2_done`), `created_at`, `updated_at`.
     - `step1_records`: `id`, `case_id`, `symptoms`, `exam_findings`, `probable_diagnosis`, `ai_differential_response`, `model_used`, `created_at`.
     - `step2_records`: `id`, `case_id`, `deeper_diagnosis_notes`, `attached_files_json`, `extracted_lab_text`, `ai_final_response`, `model_used`, `created_at`.
2. Implement `src/db/case_repository.py`:
   - CRUD methods: `create_case`, `save_step1`, `save_step2`, `get_full_case` (returns combined Step 1 + Step 2 thread), `search_cases(query, status_filter)` for the History/Library UI, `delete_case`, and `check_connection()` (returns `True/False` for the sidebar "DB: Connected" badge).
3. Write `tests/test_db.py` using an in-memory or temporary SQLite database covering creation, Step 1 -> Step 2 state updates, search/filter, and deletion.

## Verification & Auto-Advance
- Run `pytest tests/test_db.py`.
- Mark Module 02 `[x]` in `ROADMAP.md` and immediately proceed to `prompts/module_03.md`.