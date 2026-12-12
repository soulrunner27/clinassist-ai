# CLAUDE.md — Clinical Diagnostic Assistant (Windows 10/11)

## Project Overview
A zero-cost (₹0), offline-first Windows 10/11 desktop clinical decision-support application for a doctor.
- **Step 1:** Doctor enters patient symptoms, exam findings, and their probable (working) diagnosis. The AI critiques the working diagnosis to prevent anchoring bias, lists contradicting evidence, highlights must-not-miss red-flag differentials, and returns a structured differential diagnosis.
- **Step 2:** Doctor attaches lab/test reports (PDFs or images) and enters deeper clinical notes/diagnosis. The AI pulls Step 1 context from SQLite, performs Bayesian updating on the differentials, and suggests a refined/final diagnosis.
- **Disclaimer:** This tool assists the doctor in narrowing differential diagnoses. It is NOT an autonomous diagnostic authority and can make mistakes.

## Locked Zero-Cost Tech Stack (Do Not Substitute Paid Tools)
- **OS:** Windows 10 / Windows 11
- **Language:** Python 3.11+
- **UI:** CustomTkinter (pure CustomTkinter + standard library `threading`, `queue`, `os`; ZERO fragile Windows `ctypes` hacks)
- **Primary AI Engine (100% Local/Offline):** Ollama (`http://localhost:11434`) running `medgemma2:e4b` (default, 16 GB RAM) or `medgemma2:26b` (24–32 GB RAM/VRAM)
- **Optional Fallback AI Engine (Free Cloud Tier):** Google AI Studio free tier (`Gemini 3.8 Flash` or `Gemma 4 31B`) — MUST pass through the local de-identifier before any network call
- **Document Parsing:** PyMuPDF (`fitz`) for lab report PDFs and images
- **Database:** Built-in Python `sqlite3` (stateful case threads)
- **Packaging:** PyInstaller (standalone Windows `.exe`)

## Mandatory Reference Documents
Before writing code in any module, obey the rules in:
- `docs/AGENT_USAGE.md` — AI coding workflow and boundaries
- `docs/CODING_STANDARDS.md` — Python style, typing, modularity, docstrings
- `docs/DESIGN.md` — CustomTkinter theme, layout, typography, spacing, threading
- `docs/SAFETY_SECURITY.md` — De-identification, anti-anchoring, clinical disclaimers, local data safety
- `docs/TESTING.md` — Unit and integration testing standards
- `docs/HARNESS.md` — Clinical evaluation harness for Step 1 & Step 2 accuracy
- `docs/HOOKS.md` — Pre-commit / runtime validation hooks
- `docs/DEPLOYMENT.md` — PyInstaller Windows `.exe` packaging

## Installed Claude Code Add-ons (`.claude/`, selected from ECC v2.2.3, MIT — see `.claude/ECC-LICENSE.txt`)
- Skills: `healthcare-cdss-patterns` (scores/alerts must match published specs; missing data never silently passes), `healthcare-phi-compliance`, `python-testing`, `healthcare-eval-harness` (gate releases on the clinical harness), `healthcare-emr-patterns` (fast, safe clinical data entry), `eval-harness` (pass@k tracking for prompt changes), `python-patterns`, `security-review`, `accessibility` (keyboard/contrast/target-size rules; apply the generic parts to CustomTkinter), `generating-python-installer` (Inno Setup packaging).
- Release: `build_installer.bat <version>` → `installer\Output\ClinAssistAI-Setup-<version>.exe` (per-user install; runs `installer\setup_ai.ps1` to install Ollama + model automatically).
- Agents: `healthcare-reviewer`, `silent-failure-hunter`, `python-reviewer`.
- Commands: `/verify [quick|full]` (tests + PHI guard + lint, optional live harness + exe build) and `/clinical-review [path]`.
- Run `/verify` before declaring any change done; run `/clinical-review` after touching clinical logic (`src/core/case_sheet.py`, `investigations.py`, `scores.py`, `src/ai/prompts.py`).

## AUTONOMOUS MODULE EXECUTION PROTOCOL (CRITICAL)
1. Read `ROADMAP.md` and identify the FIRST module marked `[ ]` (Not Started) or `[~]` (In Progress).
2. Read the corresponding `prompts/module_XX.md` file completely, along with every `docs/*.md` file it references.
3. Mark that module `[~]` in `ROADMAP.md`.
4. Implement all code and tests required by that module.
5. Run `pytest` and all module-specific verification checks. Fix any failures before moving on.
6. Update `ROADMAP.md` to mark the module `[x]` (Complete) with a brief summary of created files and test results.
7. **AUTO-ADVANCE:** Immediately begin the next `[ ]` module in `ROADMAP.md` WITHOUT stopping, summarizing prematurely, or asking the user for permission.
8. Only stop if: (a) all 8 modules are `[x]`, OR (b) an external system requirement is missing (e.g., Python is not installed) and cannot be resolved automatically.