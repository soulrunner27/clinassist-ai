# Coding Standards & Project Architecture (`CODING_STANDARDS.md`)

## 1. Modular Folder Structure
Keep UI, business logic, AI integration, and database code strictly separated:

```text
clinassist-ai/
├── docs/                    # Project documentation (.md files)
├── src/
│   ├── main.py              # Entry point
│   ├── config.py            # Paths, default Ollama URL, model names
│   ├── ui/                  # CustomTkinter views & theme (NO business logic)
│   │   ├── theme.py         # ThemeConfig (Dark/Light palettes, fonts)
│   │   ├── app.py           # Main App window & queue poller
│   │   ├── sidebar.py       # SidebarFrame
│   │   ├── workspace.py     # Step 1 & Step 2 diagnostic views
│   │   └── history.py       # Searchable SQLite case history
│   ├── core/                # Backend services (NO Tkinter imports)
│   │   ├── ollama_client.py # Local Ollama API streaming & health check
│   │   ├── pdf_parser.py    # PyMuPDF lab report text extraction
│   │   ├── prompts.py       # Step 1 (anti-anchoring) & Step 2 (Bayesian) prompts
│   │   └── controller.py    # Orchestrates threads, DB saves, and AI calls
│   └── db/                  # Local storage
│       ├── database.py      # SQLite connection & schema migrations
│       └── repository.py    # CRUD operations for Cases & Lab Reports
├── tests/                   # pytest unit, integration, and harness tests
├── requirements.txt
└── .gitignore
```

---

## 2. Python Coding Standards
- **Python Version:** 3.11+
- **Style & Linting:** Follow PEP 8, enforced automatically via `ruff`.
- **Type Hints:** Required on all function signatures and return types (e.g., `def extract_pdf_text(path: Path) -> str:`).
- **Docstrings:** Short Google-style docstrings for every public class and function.
- **Path Handling:** Always use `pathlib.Path` instead of raw string concatenation for Windows file paths.

---

## 3. Threading & Error Handling Rules
1. **Never Block the UI:** Any call to `ollama_client.py`, `pdf_parser.py`, or heavy `repository.py` queries must run inside a background `threading.Thread(daemon=True)`.
2. **Thread-Safe UI Updates:** Never call `.configure()` or `.insert()` on a CustomTkinter widget from a worker thread. Always push messages to `queue.Queue` and consume them in `App._poll_queue()` via `self.after()`.
3. **Graceful Exceptions:** Catch specific exceptions (`requests.ConnectionError`, `fitz.FileDataError`, `sqlite3.Error`) and return structured error messages to the UI.
4. **PHI-Free Logging:** Log technical events (e.g., `"Step 1 inference completed in 4.2s"`), **never** log patient symptoms, lab text, or diagnoses to log files.