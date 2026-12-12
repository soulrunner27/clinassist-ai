---
description: Clinical-safety + PHI + silent-failure review of ClinAssist AI using the installed ECC healthcare-reviewer, silent-failure-hunter and python-reviewer checklists.
argument-hint: "[path or module, e.g. src/core/case_sheet.py — default: all of src/]"
---

Review `$ARGUMENTS` (default: everything under `src/`) for this offline clinical decision-support
app. Apply these installed checklists in order:

1. `.claude/agents/healthcare-reviewer.md` — patient safety and PHI. Project specifics:
   - reference ranges, vital-sign flags and clinical scores (e.g. NEWS2) must match the
     published specification; a missed abnormal value is worse than a false alarm;
   - the anti-anchoring prompt rules and the disclaimer footer must survive every change;
   - the cloud path must de-identify, block images and require doctor confirmation;
   - logs and exports must carry no names, phones, IDs or addresses.
2. `.claude/agents/silent-failure-hunter.md` — swallowed exceptions, fallbacks that hide
   failures (especially around Ollama, SQLite, PDF parsing and the worker queue).
3. `.claude/agents/python-reviewer.md` — typing, PEP 8, threading safety (UI updates only on
   the Tk thread via the event queue).

Also follow `docs/SAFETY_SECURITY.md` and `docs/CODING_STANDARDS.md`; where an ECC checklist
item does not apply to a single-user offline desktop app (RLS, web routes, CORS), say so in one
line instead of flagging it.

Output, per finding: `[PATIENT SAFETY | PHI | SILENT FAILURE | CODE] file:line — issue — impact — fix`,
then a verdict: SAFE / NEEDS FIXES / BLOCK. Do not edit code unless asked; offer the fixes.
