# ClinAssist AI — Offline Clinical Decision Support for Windows 10/11

A free (₹0), offline-first desktop assistant that helps a doctor **narrow a differential
diagnosis** in two steps:

1. **Step 1 – Initial assessment.** Enter age, sex, symptoms, examination findings and your
   probable (working) diagnosis. The AI **challenges your working diagnosis** (anti-anchoring),
   lists supporting *and* contradicting evidence, ranks the differentials, highlights
   **must-not-miss red flags** and suggests targeted workup.
2. **Step 2 – Labs & refinement.** Attach lab/test reports (PDF or image) and add deeper notes.
   The AI reloads Step 1 from the local database and performs a **Bayesian update**: which
   diagnoses became more likely, which were ruled out, and a refined final suggestion with its
   remaining uncertainties.

> ⚠ **Clinical safety reminder.** This is a decision-support tool for a licensed physician. It
> is **not** an autonomous diagnostic authority and **it can be wrong**. Always verify findings
> and red flags independently. You retain final diagnostic authority and responsibility.

Everything runs on your PC by default: the AI model (MedGemma 2 via Ollama), the case database
(SQLite) and the report parser (PyMuPDF). No patient data leaves the computer unless you
deliberately switch on the optional cloud fallback described below.

---

## Install in 3 clicks (for doctors)

1. Open the **[Releases page](../../releases/latest)** and download `ClinAssistAI-Setup-<version>.exe`.
2. Double-click it. If Windows shows *"Windows protected your PC"*, click **More info → Run anyway**
   (the installer is not yet code-signed). Read the short safety note and click **Next**.
3. A setup window installs the offline AI engine (Ollama) and downloads the medical model
   (about 8 GB, 10–60 minutes, internet needed only this once). Keep it open; it closes by itself.

That's all: open **ClinAssist AI** from the desktop. No administrator password, no settings.
If the download was interrupted, click **Start → ClinAssist AI – Repair AI setup**; it resumes.
Needs Windows 10/11 64-bit, 16 GB RAM recommended, 12 GB free disk.

### New in v1.4
- **Reports fill the lab form:** attach report PDFs or photos in Step 2 and every value
  (whole CBC, smear, CRP, LFT, RFT, urine, thyroid, sugar …) is read and filled in, just
  as if you had typed it. PDFs are read instantly; photos and scanned PDFs are read by
  the offline AI (about 1 minute each), so check those values carefully. Values you typed
  are never overwritten — if a report says something different you get a warning. A
  positive result (e.g. a malaria smear) is never hidden by a later negative one.
- **Compare reports tab:** every value side by side, one column per report date, with
  ▲ high / ▼ low / ● positive marks and ↑ ↓ trends. The AI also gets these date-wise values.
- **Fill history from photo / PDF** now has its own button at the top of Step 1.
- **Cut-off answers are redone:** if the offline AI's answer stops part-way, the app
  regenerates it automatically instead of showing a half answer.
- **Privacy note:** report file names (which often contain the patient's name) are no
  longer sent to the AI. If you use the optional cloud fallback, the *text* the offline AI
  read from a report photo is now included in the de-identified preview you confirm
  before anything is sent; the photo itself is still never uploaded.

### New in v1.3
- **Diagnosis list first:** each AI answer box now shows only the ranked differential
  (diagnosis and likelihood), plus one "⚠ Must not miss" line. Click **Full analysis**
  in the box's header to read the critique, evidence for and against, red flags and
  suggested tests. Copy and Export always include the full analysis.
- **Can't-miss checklist:** Step 1 now gives the AI a list of standard dangerous
  diagnoses for the presenting complaint (chest pain, headache, abdominal pain,
  pregnancy, bites and poisoning, and more), so they are not forgotten. Negated
  findings ("no chest pain") do not trigger it.
- **No more blank answers:** if the AI occasionally returns an empty answer, the app
  retries automatically; if it is empty again you get a clear message instead of a
  blank box.

### New in v1.2
- **Symptom library (about 430 symptoms and 110 examination signs, all systems):** type
  `h/o f` and pick from fever, frontal headache, fearfulness, foul-smelling sputum … (the
  body system is shown next to each). Two words narrow it down: `chest p` → chest pain.
  Your own past phrases are always listed first. Examination boxes suggest signs
  (`bilateral basal c` → bilateral basal crepitations).
- **Fill the history from a photo or PDF:** History tab → **📷 Fill from photo / PDF…**.
  The offline AI reads the page (about 1 minute), shows what it read, and on your OK adds
  it to the form without erasing anything you typed. Photos are never sent to the cloud.
  Always check the fields: handwriting can be misread.
- **Patient name** above age, for finding cases in History. It is saved only on this
  computer and is removed from everything the AI sees, from cloud requests, from
  autocomplete and from the training export (even when typed inside the notes or printed
  on a lab report).

### Time-savers and feedback (v1.1)
- **One tab for the essentials:** complaints + vitals + automatic NEWS2/qSOFA on the first
  tab; history and examination are optional tabs. Step 2 and the final-diagnosis box
  appear only after Step 1, so the page stays short.
- **Type less:** autocomplete from your past entries, one-click complaint and duration
  buttons, shorthand expansion (`c/o`, `h/o`, `k/c/o`, `sob`, `cp`, `n/v`, `b/l`, `abd`,
  `htn`, `x3d` → "× 3 days" …), and **Win + H** voice typing built into Windows.
- **Shortcuts:** `Ctrl+Enter` runs the next AI step, `Ctrl+N` starts a new case.
- **Feedback:** progress stepper (Case sheet → AI differential → Investigations → AI final
  analysis → Final diagnosis), a live progress bar with timer, pop-up notifications,
  hover tooltips, a red clinical alert for high NEWS2 / positive qSOFA, a list of abnormal
  lab values, a banner when the AI engine is not running, and a warning before an unsaved
  case is cleared.
- **Study mode:** History → **Review** opens the whole case (history, both AI answers,
  reports, final diagnosis) on one page; ← → moves between cases; **Learning cases only**
  shows cases where your final diagnosis differed from the first impression.
- **Better model over time:** see [docs/TRAINING_GUIDE.md](docs/TRAINING_GUIDE.md) and
  `scripts/prepare_training_data.py` to measure the model on your own confirmed cases
  and prepare fine-tuning data.

---

## 1. Manual / developer setup (≈ 20–40 minutes, mostly downloads)

### 1.1 Check your PC
| PC memory | Model to use |
|---|---|
| 16 GB RAM | `medgemma2:e4b` (default) |
| 24–32 GB RAM or a GPU with that much VRAM | `medgemma2:26b` (more accurate, slower) |

You also need 10–20 GB of free disk space.

### 1.2 Install Ollama (free)
1. Download **Ollama for Windows** from <https://ollama.com/download> and run the installer.
2. Ollama starts automatically and sits in the system tray (bottom-right, near the clock).

### 1.3 Download the MedGemma 2 model
Open **Start → Terminal** (or *Windows PowerShell*) and run **one** of:

```powershell
ollama pull medgemma2:e4b
```

```powershell
ollama pull medgemma2:26b
```

Wait until it says `success`. You only do this once.

### 1.4 Configure Ollama for this app (privacy + speed)
Run these once in a terminal, then quit Ollama from the tray icon and start it again:

```powershell
setx OLLAMA_HOST "127.0.0.1:11434"
```

```powershell
setx OLLAMA_NO_CLOUD "1"
```

```powershell
setx OLLAMA_KEEP_ALIVE "30m"
```

- `OLLAMA_HOST=127.0.0.1:11434` — only this PC can reach the model; other devices on the clinic
  Wi-Fi cannot. Never set it to `0.0.0.0`.
- `OLLAMA_NO_CLOUD=1` — turns off Ollama's own optional cloud features so inference stays local.
- `OLLAMA_KEEP_ALIVE=30m` — keeps the model loaded between Step 1 and Step 2 (avoids a ~15 s
  reload each time).

On an NVIDIA GPU with 8 GB VRAM (e.g. RTX 4060 laptop), `medgemma2:e4b` runs fully on the GPU at
roughly 50 tokens/s: about 25–40 s per step, including a short silent "thinking" phase before
the answer appears.

---

## 2. Running the app

### Option A — the packaged program (recommended)
If you (or a colleague) built the app (see §5), open:

```
dist\ClinicalAIAssistant\ClinicalAIAssistant.exe
```

Tip: right-click the `.exe` → **Send to → Desktop (create shortcut)**.
Copy the **whole** `ClinicalAIAssistant` folder if you move it — the `.exe` needs the files next
to it.

### Option B — from source
1. Install **Python 3.11 or newer** from <https://www.python.org/downloads/windows/>
   (tick *“Add python.exe to PATH”*).
2. In a terminal inside this folder:

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

```powershell
.\.venv\Scripts\python.exe src\main.py
```

### Check everything is ready

```powershell
.\.venv\Scripts\python.exe tests\harness\check_environment.py
```

The sidebar also shows live badges: **● Ollama: Ready** and **● DB: Connected**. If it says
*Offline*, start Ollama from the Start menu. If it says *Model missing*, run the `ollama pull`
command shown in Settings.

---

## 3. Using it

1. **Workspace → Step 1.** Enter age, sex, symptoms/history, exam findings and your working
   diagnosis. Never enter the patient's name, phone number or hospital ID — they are not needed.
   Click **Run Step 1 Differential**. The answer streams in and the case is saved automatically
   with an anonymous code such as `CASE-2026-0001`.
2. **Step 2.** Click **Add Lab Reports…** (PDF, PNG, JPG; max 25 MB each). Text PDFs are read
   directly; scanned PDFs and photos are passed to the model as images. Add your deeper notes
   (ECG, imaging, response to treatment) and click **Run Step 2 Final Analysis**.
3. **Stop** halts a long answer (nothing partial is saved). **Copy Output** copies the text;
   **Export Case Report** saves the whole two-step reasoning as a Markdown/text file.
4. **History / Library** lets you search by case code, diagnosis or symptoms, filter by status,
   reopen a case in the workspace or delete it permanently.
5. **Settings**: choose the model, test the connection and back up the database.

---

## 4. Optional free cloud fallback (Google AI Studio) and patient privacy

Use this only if your PC cannot run MedGemma 2 locally.

1. Create a free API key at <https://aistudio.google.com/apikey>.
2. In **Settings**, choose **Free Cloud API (Google AI Studio)**, pick `gemini-3.8-flash` or
   `gemma-4-31b`, paste the key and click **Save Settings**. The key is stored only on this PC
   (in the settings file) and is sent to Google in a request header, never in a web address.

**How your patients are protected in cloud mode**
- Before *every* cloud request the app runs a **local de-identifier** that removes labelled
  names (`Name:`, `Patient Name:`, `Mr./Mrs./Dr.` …), phone numbers, e-mail addresses,
  UHID/MRN/IP/lab IDs, Aadhaar/ABHA/PAN/passport-style numbers, dates of birth and addresses,
  while keeping age, sex, symptoms, exam findings, lab values, ranges, units and diagnoses.
- It then re-scans the result. If anything identifying still looks present, **sending is
  blocked**.
- You are shown the exact de-identified text with a redaction summary and must click
  **“I confirm: no identifiers — send”**. Nothing is sent without that click.
- **Images (scans, photos of reports) are never sent to the cloud**, because they cannot be
  automatically de-identified. Only extracted text is used.
- Automatic redaction is a safety net, not a guarantee — an unlabelled name typed in free
  text can slip through. Read the preview before confirming.

Switch back to **Local Ollama (100 % Offline)** at any time.

---

## 5. Building the Windows program yourself

Double-click **`build.bat`** (or run `.\build.bat` in a terminal). It:
1. creates a clean build environment (`.venv_build`),
2. installs the free dependencies,
3. runs the full automated test suite (the build stops if any test fails),
4. builds `dist\ClinicalAIAssistant\ClinicalAIAssistant.exe` with PyInstaller.

If Windows SmartScreen warns about an unknown publisher the first time, choose
**More info → Run anyway** (the program is unsigned because signing certificates cost money).

---

## 6. Your data, backups and updates

| What | Where |
|---|---|
| Cases (packaged app) | `%LOCALAPPDATA%\ClinAssistAI\clinical_cases.db` |
| Settings (packaged app) | `%LOCALAPPDATA%\ClinAssistAI\settings.json` |
| Cases / settings (from source) | `data\` inside this folder |
| Technical log (no patient data) | `logs\app.log` next to the database |

- Protect the PC with a Windows password and **BitLocker / Device encryption**.
- **Settings → Backup Database…** copies the database to a folder you choose (e.g. an
  encrypted USB drive).
- To update the app, replace the `ClinicalAIAssistant` folder; your cases in `%LOCALAPPDATA%`
  are untouched and the database upgrades itself safely.

---

## 7. For developers

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

```powershell
.\.venv\Scripts\python.exe scripts\check_hooks.py
```

```powershell
.\.venv\Scripts\python.exe tests\harness_eval.py
```

- `pytest` runs 110+ unit, integration and UI smoke tests offline (Ollama is mocked).
- `scripts/check_hooks.py` checks for PHI patterns, secrets, committed databases/PDFs/EXEs,
  syntax and lint. `.pre-commit-config.yaml` wires it into Git hooks.
- `tests/harness_eval.py` runs five synthetic vignettes (each with a deliberately misleading
  working diagnosis) through the live model and writes a scorecard to `data/harness_report.md`.

Layout: `src/config.py` · `src/db/` (SQLite) · `src/docs_parser/` (PyMuPDF) · `src/ai/`
(prompts, Ollama, cloud fallback, engine) · `src/core/` (de-identifier, worker threads,
controller) · `src/ui/` (CustomTkinter views) · `tests/`. Project rules are in `CLAUDE.md` and
`docs/`.
