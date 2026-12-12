# Module 08: Windows Packaging (PyInstaller .exe) & Final Verification

## Read First
- `docs/DEPLOYMENT.md`
- `docs/SAFETY_SECURITY.md`

## Objectives
1. Create `build_windows.spec` and `build.bat` using PyInstaller:
   - Properly bundles `customtkinter` theme/data assets, `fitz` (PyMuPDF), and `sqlite3`.
   - Builds a windowed (`--noconsole`) standalone Windows 10/11 executable (`ClinicalAIAssistant.exe`) into `dist/`.
2. Create `README.md` tailored for a doctor on Windows 10/11:
   - Step-by-step zero-cost setup: installing Ollama, pulling `medgemma2:e4b` (or `medgemma2:26b`), running from source (`python src/main.py`), and building/launching `dist/ClinicalAIAssistant.exe`.
   - Clear instructions for switching to the optional free Google AI Studio fallback and how de-identification protects patient privacy.
   - Clinical safety reminder.
3. Run final verification:
   - Execute full `pytest -v` test suite.
   - Run `scripts/check_hooks.py` to confirm no secrets, no database files, and no syntax/lint issues exist.
   - If running on Windows with PyInstaller installed, run `build.bat` and confirm the executable builds cleanly.

## Verification & Completion
- Mark Module 08 `[x]` in `ROADMAP.md`.
- Print a concise final summary listing all created files, test results, and the exact command to launch the app.