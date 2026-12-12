# AI Coding Agent Usage Guide (`AGENT_USAGE.md`)

## 1. Purpose
As a doctor building your first Windows AI application, you will likely use AI coding assistants (e.g., Gemini, VS Code Copilot, Cursor, or Cline). This guide defines **strict rules** so AI agents write clean, maintainable code without breaking your architecture or compromising patient privacy.

---

## 2. Golden Rules for Working with Coding Agents
1. **NEVER Paste Real Patient Data:** Never paste real patient names, lab PDFs, phone numbers, or case histories into any coding agent chat. Always use synthetic cases from `tests/harness/vignettes/`.
2. **One Module per Prompt:** Ask the agent to build or edit **one file or class at a time** (e.g., "Implement `db/repository.py`") rather than rewriting the entire app in one shot.
3. **Preserve Separation of Concerns:** Explicitly remind the agent: *"Do not put Ollama HTTP calls, SQLite queries, or PyMuPDF parsing inside CustomTkinter UI classes."*
4. **No Paid Dependencies:** Instruct the agent to only use free, open-source Python packages (`customtkinter`, `pymupdf`, `requests`/`ollama`, `sqlite3`, `pytest`, `pyinstaller`).

---

## 3. Standard Context Block to Share with Agents
When starting a new coding session, point the agent to these docs first:
- `docs/DESIGN.md` — for UI colors, fonts, layout, and threading rules.
- `docs/CODING_STANDARDS.md` — for folder structure, naming, and type hints.
- `docs/SAFETY_SECURITY.md` — for PHI protection and anti-anchoring prompt rules.

---

## 4. Recommended Prompt Templates

### Building a New Feature
> "Read `docs/CODING_STANDARDS.md` and `docs/DESIGN.md`. Implement the Step 2 Lab Report attachment panel in `ui/step2_panel.py`. It must call `core/pdf_parser.py` in a background thread and send results back via `queue.Queue`. Do not use `ctypes` or block the Tkinter mainloop."

### Debugging an Error
> "Here is the exact traceback from VS Code: `[paste traceback]`. Explain the root cause in plain English, then propose the minimal fix in `[filename]` without altering unrelated code."

### Reviewing AI-Generated Code
Before accepting any agent-written code, verify:
- [ ] Does it run cleanly in VS Code without new external paid libraries?
- [ ] Are all heavy tasks (`ollama`, `fitz`, `sqlite3` bulk ops) off the main UI thread?
- [ ] Are clinical prompts intact (anti-anchoring in Step 1, Bayesian update in Step 2)?
- [ ] Are unit tests added or updated in `tests/`?