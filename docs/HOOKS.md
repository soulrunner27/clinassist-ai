# Git & Application Lifecycle Hooks (`HOOKS.md`)

## 1. Overview
This project uses two types of hooks:
1. **Git Hooks (Development Time):** Automated checks that run before you commit code to prevent bugs, formatting drift, or accidental patient data (PHI) leaks.
2. **Application Lifecycle Hooks (Runtime):** Clean callback points inside the Python app so UI updates, logging, and safety checks stay decoupled from core logic.

---

## 2. Git Hooks (via `pre-commit`)
Install the free `pre-commit` framework (`pip install pre-commit && pre-commit install`) with the following checks:

| Hook | Trigger | Purpose |
| :--- | :--- | :--- |
| `ruff` (lint & format) | `pre-commit` | Enforces PEP 8, removes unused imports, and formats Python code automatically. |
| `phi-pattern-guard` | `pre-commit` | Custom regex script that blocks commits containing phone numbers, Aadhaar/SSN-like patterns, emails, or real patient names in test files. |
| `no-large-binaries` | `pre-commit` | Prevents accidentally committing `.db` SQLite files, `.exe` builds, or real lab PDFs to Git. |
| `pytest-fast` | `pre-push` | Runs fast unit tests (excluding live Ollama inference) before pushing code. |

### Recommended `.gitignore` Guardrails
Always ignore local clinical data and build artifacts:
```gitignore
*.db
*.sqlite3
*.pdf
dist/
build/
__pycache__/
.env
logs/
```

---

## 3. Application Runtime Hooks
To keep the CustomTkinter UI responsive and modular, backend modules expose lightweight event hooks (callbacks pushed to a thread-safe `queue.Queue`):

| Hook Name | Fired When | Connected Actions |
| :--- | :--- | :--- |
| `on_app_startup` | Window initializes | Check Ollama availability, initialize SQLite schema, update sidebar status badges. |
| `before_ai_request` | User clicks "Analyze" (Step 1 or 2) | Validate non-empty inputs, run optional de-identification check, lock submit button, show spinner. |
| `on_ai_stream_chunk` | Ollama streams each token | Push text chunk to UI queue so `MainWorkspaceFrame` updates smoothly via `self.after()`. |
| `after_ai_response` | Inference completes or errors | Persist response to SQLite, re-enable submit button, display clinical disclaimer banner. |
| `on_pdf_ingested` | User attaches lab PDF/image | Validate file size/type, extract text via PyMuPDF in worker thread, preview snippet in UI. |
| `on_app_shutdown` | User closes window | Cancel active worker threads cleanly, close SQLite connection. |