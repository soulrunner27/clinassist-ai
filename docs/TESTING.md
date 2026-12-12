# Software Testing Strategy (`TESTING.md`)

## 1. Testing Philosophy
Every layer of the application is tested independently using **pytest** (free, open-source). Because this is a clinical decision support tool, testing covers both **software reliability** and **clinical prompt integrity**.

---

## 2. Test Pyramid

| Layer | Tool | What It Tests | Runs Live Ollama? |
| :--- | :--- | :--- | :--- |
| **Unit Tests** | `pytest` | SQLite CRUD, PyMuPDF text extraction, prompt builders, input validation, de-identification regex | No (fast, <2s) |
| **Integration Tests** | `pytest` + `unittest.mock` | Step 1 → SQLite → Step 2 state continuity, mocked Ollama streaming responses, error recovery when Ollama is offline | No (mocked HTTP) |
| **UI Smoke Tests** | `pytest` | Instantiating `App`, switching views, toggling Dark/Light theme, verifying queue polling without crashes | No |
| **Clinical Harness Tests** | `run_clinical_eval.py` | End-to-end diagnostic quality on synthetic vignettes (anti-anchoring, red flags, Bayesian update) | Yes (manual/nightly) |

---

## 3. Critical Test Scenarios

### A. Backend & Data Integrity
- **SQLite Persistence:** Creating a case in Step 1, closing the DB, reopening, and appending Step 2 lab notes preserves the full thread.
- **PDF Parsing (`PyMuPDF`):** Handles multi-page lab PDFs, empty/corrupted PDFs, and password-protected PDFs gracefully without crashing the UI.
- **Ollama Offline Handling:** If Ollama is not running on `localhost:11434`, the app displays a clear user-friendly message instead of freezing or throwing an unhandled traceback.

### B. Clinical Reasoning Safeguards
- **Anti-Anchoring Check:** Prompt builder always injects the anti-anchoring system instruction when `doctor_probable_diagnosis` is provided.
- **Context Continuity:** Step 2 prompt payload always includes Step 1 symptoms, Step 1 working diagnosis, Step 1 AI differential, extracted lab text, and Step 2 doctor notes.

---

## 4. Running Tests in VS Code
```bash
# Run all fast unit and integration tests
pytest tests/unit tests/integration -v

# Run with coverage report
pytest --cov=src tests/unit
```