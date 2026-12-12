# Module 01: Project Scaffolding, Dependencies, Config & Hooks

## Read First
- `docs/CODING_STANDARDS.md`
- `docs/HOOKS.md`
- `docs/AGENT_USAGE.md`

## Objectives
1. Create the clean modular directory structure:
   - `src/` (`__init__.py`, `main.py`, `config.py`)
   - `src/db/`, `src/docs_parser/`, `src/ai/`, `src/core/`, `src/ui/` (each with `__init__.py`)
   - `tests/` (`__init__.py`, `conftest.py`)
   - `data/` (for local SQLite DB, gitignored)
2. Create `requirements.txt` using ONLY free, open-source Python packages:
   - `customtkinter`
   - `pymupdf`
   - `requests`
   - `pytest`
   - `pyinstaller`
3. Implement `src/config.py`:
   - Dataclass or settings manager persisted to a local JSON file (`data/settings.json`).
   - Default AI backend: `"ollama"` at `"http://localhost:11434"`, default model `"medgemma2:e4b"`, selectable option `"medgemma2:26b"`.
   - Optional fallback backend: `"google_ai_studio"` with model options `"gemini-3.8-flash"` and `"gemma-4-31b"`, API key stored locally (never committed to Git).
   - Default UI theme: `"Dark"`.
4. Implement Git/validation hooks described in `docs/HOOKS.md` (e.g., `.gitignore` excluding `data/*.db`, `data/settings.json`, `.env`, `dist/`, `build/`, and a lightweight validation script in `scripts/check_hooks.py`).
5. Write `tests/test_config.py` verifying default config creation, save/load, and validation.

## Verification & Auto-Advance
- Run `pytest tests/test_config.py`.
- Mark Module 01 `[x]` in `ROADMAP.md` and immediately proceed to `prompts/module_02.md`.