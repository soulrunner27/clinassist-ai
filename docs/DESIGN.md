# UI/UX & System Design Specification (`DESIGN.md`)

## 1. Design Philosophy
A calm, distraction-free Windows 10/11 clinical workspace built with **CustomTkinter**. The interface separates **Step 1 (Initial Clinical Assessment)** and **Step 2 (Lab Reports & Final Synthesis)** while keeping local AI and database status transparent at all times.

---

## 2. Aesthetic & Visual Design System

### Color Palette (`ThemeConfig`)
Supports **Dark Mode (Default)** and **Light Mode** via an explicit color dictionary:

| Token | Dark Mode (Default) | Light Mode | Usage |
| :--- | :--- | :--- | :--- |
| `bg_primary` | `#121212` | `#F8FAFC` | Main window background |
| `bg_sidebar` | `#181825` | `#F1F5F9` | Left navigation sidebar |
| `bg_card` | `#1E1E2E` | `#FFFFFF` | Elevated cards, input panels, output containers |
| `bg_surface_alt` | `#252536` | `#E2E8F0` | Hover states, secondary panels |
| `border` | `#2E2E42` | `#CBD5E1` | Subtle `1px` borders (`border_width=1`) |
| `accent` | `#14B8A6` (Teal) | `#0D9488` | Primary actions, active nav indicator (Clinical calm) |
| `accent_hover` | `#0D9488` | `#0F766E` | Button hover state |
| `text_primary` | `#F1F5F9` | `#0F172A` | Primary body & headings |
| `text_muted` | `#94A3B8` | `#64748B` | Captions, placeholders, timestamps |
| `status_ok` | `#22C55E` | `#16A34A` | Ollama Ready / DB Connected |
| `status_warn` | `#F59E0B` | `#D97706` | Red-flag / Caution alerts |
| `status_err` | `#EF4444` | `#DC2626` | Service offline / Error |

### Typography (Windows Native)
- **Font Family:** `Segoe UI Variable` (fallback: `Segoe UI`)
- **Title:** `20px` Bold
- **Section Header:** `15px` Semi-Bold
- **Body:** `13px` Regular
- **Caption / Status Badge:** `11px` Regular

### Spacing & Geometry (8px Grid)
- **Card Padding:** `padx=16, pady=12`
- **Corner Radius:** `10px` for cards/frames; `8px` for buttons and inputs
- **Borders:** `border_width=1` on cards for crisp depth without visual clutter

---

## 3. Layout Architecture

### Window Configuration
- **Initial Resolution:** `1150 x 750`
- **Minimum Size:** `minsize(900, 600)`
- **Responsiveness:** `grid_rowconfigure` and `grid_columnconfigure` with proper weights so the right workspace expands smoothly on resize.
- **Zero Deprecated Hacks:** Pure CustomTkinter widgets and standard Python libraries (`threading`, `queue`, `os`). No fragile `ctypes` Windows API hacks.

### Navigation Sidebar (Left — Fixed `220px`)
1. **Header:** App Title (e.g., *ClinAssist AI*) + subtle subtitle (*Local Clinical DSS*).
2. **Navigation Buttons** (with active-state Teal highlight):
   - `New Case` (Two-Step Diagnostic Workspace)
   - `Case History` (Searchable SQLite Library)
   - `Settings` (Model selection: `medgemma2:e4b` / `26b`, DB path)
3. **Theme Toggle:** Dark / Light mode switch.
4. **Bottom Status Badges:**
   - `● Ollama: Ready` (or `Offline`)
   - `● DB: Connected`

### Main Workspace (Right — Dynamic `CTkFrame` Views)

#### View A: Diagnostic Workspace (Two-Step Flow)
- **Step 1 Card (Initial Assessment):**
  - Patient Demographics (Age, Sex — *no name/PHI required*)
  - Symptoms & Clinical Exam Findings (`CTkTextbox`)
  - Doctor's Probable Diagnosis (`CTkEntry`)
  - Action Button: `Generate Differential (Step 1)`
- **Step 1 AI Output Panel:**
  - Streamed structured output: *Critique of Working Diagnosis*, *Ranked Differentials*, *Must-Not-Miss Red Flags*, *Suggested Workup*.
  - Utility buttons: `Copy`, `Export Summary`.
- **Step 2 Card (Lab Reports & Refinement):**
  - File Selection Zone (drag-and-drop style button + attached file list for PDFs/Images processed by PyMuPDF).
  - Doctor's Deeper Diagnosis / Follow-up Notes (`CTkTextbox`).
  - Action Button: `Synthesize Final Diagnosis (Step 2)`
- **Step 2 AI Output Panel:**
  - Streamed Bayesian update: *Updated Ranking*, *Ruled-Out Differentials*, *Evidence from Labs*, *Final Suggested Diagnosis*.

#### View B: Case History (`CTkScrollableFrame`)
- Search bar + filter by date/status (Step 1 Complete / Finalized).
- Clean list of saved SQLite cases; clicking any case reloads its full Step 1 & Step 2 thread.

---

## 4. Non-Blocking UI & Threading Pattern
Heavy tasks (PyMuPDF parsing, Ollama streaming, SQLite queries) **never** run on the Tkinter main thread:
1. UI spawns a daemon `threading.Thread` targeting a backend controller method.
2. Backend pushes typed events `("chunk", text)`, `("done", payload)`, or `("error", msg)` into a `queue.Queue`.
3. UI polls the queue every `50ms` using `self.after(50, self._poll_queue)` to update widgets safely.

---

## 5. Planned UI Class Structure
- `ThemeConfig`: Color dictionaries, font tuples, spacing constants.
- `App(ctk.CTk)`: Root window, grid setup, view router, queue poller.
- `SidebarFrame(ctk.CTkFrame)`: Navigation, theme toggle, status badges.
- `WorkspaceView(ctk.CTkScrollableFrame)`: Step 1 & Step 2 cards + output streams.
- `HistoryView(ctk.CTkFrame)`: Searchable SQLite case table.
- `SettingsView(ctk.CTkFrame)`: Local model & storage configuration.