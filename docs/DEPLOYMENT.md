# Windows Packaging & Deployment Guide (`DEPLOYMENT.md`)

## 1. Deployment Target
- **OS:** Windows 10 (64-bit) and Windows 11 (64-bit)
- **Cost:** ₹0 (100% local execution via PyInstaller + Ollama)
- **Distribution Format:** Standalone Windows folder or single `.exe` (`ClinAssistAI.exe`)

---

## 2. Prerequisites on the Target Windows PC
1. **Ollama for Windows:** Installed from `ollama.com` (runs automatically in the system tray).
2. **MedGemma 2 Model Pulled:**
   - For 16 GB RAM PCs: `ollama pull medgemma2:e4b`
   - For 24–32 GB RAM/VRAM PCs: `ollama pull medgemma2:26b`
3. **Storage:** At least 10–20 GB free disk space for the model weights and local SQLite database.

---

## 3. Packaging with PyInstaller
Use a clean virtual environment so the `.exe` stays small and free of unrelated packages:

```bash
# 1. Create and activate clean venv
python -m venv .venv_build
.venv_build\Scripts\activate

# 2. Install only runtime dependencies
pip install customtkinter pymupdf requests pyinstaller

# 3. Build Windows executable (no console window)
pyinstaller --noconfirm --onedir --windowed ^
  --name "ClinAssistAI" ^
  --collect-all customtkinter ^
  src/main.py
```

> **Tip:** Prefer `--onedir` over `--onefile` for CustomTkinter apps—it launches significantly faster on Windows and triggers fewer false positives from Windows Defender.

---

## 4. Local Data & Backup Strategy
- **Database Location:** Store `cases.db` in `%LOCALAPPDATA%\ClinAssistAI\cases.db` (never inside `Program Files`, where Windows blocks write access).
- **Backups:** Add a simple "Backup Database" button in Settings that copies `cases.db` to a user-chosen folder or encrypted USB drive.
- **Updates:** When releasing a new version, replace the app folder while keeping `%LOCALAPPDATA%\ClinAssistAI\cases.db` untouched. Use SQLite schema versioning (`PRAGMA user_version`) for safe migrations.