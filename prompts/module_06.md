# Module 06: CustomTkinter Desktop UI & Design System (Windows 10/11)

## Read First
- `docs/DESIGN.md`
- `docs/SAFETY_SECURITY.md`
- `docs/CODING_STANDARDS.md`

## Objectives
Build the complete, modular, non-blocking CustomTkinter UI strictly following the design system:

1. `src/ui/theme.py` (`ThemeConfig`):
   - Dark Mode (default) and Light Mode color dictionaries.
   - Dark Mode: Deep slate/charcoal backgrounds (`#121212` / `#1E1E2E`), elevated cards (`#181825` / `#252536`), single refined accent (`#14B8A6` Teal or `#6366F1` Indigo).
   - Typography: `Segoe UI Variable` (fallback `Segoe UI`): Title 20px Bold, Section Header 15px Semi-Bold, Body 13px Regular, Caption/Status 11px.
   - Spacing/Geometry: 8px grid, `padx=16, pady=12`, `corner_radius=10` (cards/frames), `corner_radius=8` (buttons/inputs), `border_width=1`.
2. `src/ui/sidebar.py` (`SidebarFrame`):
   - Fixed width `220px`.
   - App title/logo header, navigation buttons (`Workspace`, `History / Library`, `Settings`) with active-state highlighting.
   - Dark/Light mode toggle switch.
   - Bottom live status badges (`Ollama: Ready` / `Offline` and `DB: Connected`).
3. `src/ui/workspace.py` (`MainWorkspaceFrame`):
   - Persistent top clinical disclaimer banner ("AI Clinical Decision Support — Doctor retains final diagnostic authority").
   - Two-step tabbed or stacked workflow inside `CTkScrollableFrame`:
     - **Step 1 Card:** Age, Sex, Symptoms textbox, Exam Findings textbox, Doctor's Probable Diagnosis input, "Run Step 1 Differential" button, and "New Case" button.
     - **Step 2 Card:** File selection zone / attached document list panel (add/remove PDF or image lab reports parsed via PyMuPDF), Deeper Diagnosis / Clinical Notes textbox, and "Run Step 2 Final Analysis" button.
   - **Structured Output Stream Panel:** Displays streaming AI responses cleanly with loading/status indicator, "Copy Output" button, and "Export Case Report" button.
4. `src/ui/history_view.py` (`HistoryFrame`):
   - Search bar and status filter (`All`, `Step 1 Done`, `Finalized`).
   - `CTkScrollableFrame` listing saved SQLite cases with date, case code, initial probable diagnosis, and "Open in Workspace" / "Delete" buttons.
5. `src/ui/settings_view.py` (`SettingsFrame`):
   - Toggle between **Local Ollama (100% Offline)** (`medgemma2:e4b` / `medgemma2:26b`) and **Free Cloud API (Google AI Studio)** (`gemini-3.8-flash` / `gemma-4-31b`) with a clear privacy warning that cloud mode auto-redacts patient identifiers.
   - "Test Connection" button and "Save Settings" button.
6. `src/ui/app.py` (`App`) & `src/main.py`:
   - Initial resolution `1150x750`, `minsize(900, 600)`, responsive `grid_rowconfigure`/`grid_columnconfigure`.
   - Uses `self.after(50, self._poll_queue)` to process background thread events smoothly.
   - **ZERO** Windows `ctypes` hacks.

## Verification & Auto-Advance
- Verify all UI modules import cleanly and write `tests/test_ui_smoke.py` (testing ThemeConfig, controller wiring, and non-GUI logic; plus optional headless instantiation guard).
- Run `pytest`.
- Mark Module 06 `[x]` in `ROADMAP.md` and immediately proceed to `prompts/module_07.md`.