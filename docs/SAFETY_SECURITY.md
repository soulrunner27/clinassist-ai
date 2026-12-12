# Clinical Safety, Privacy & Security (`SAFETY_SECURITY.md`)

## 1. Clinical Safety & Intended Use
- **Decision Support Only:** This application is a **Clinical Decision Support (CDS) assistant** for a licensed physician. It does **not** replace clinical judgment, physical examination, or formal diagnostic guidelines.
- **Persistent UI Disclaimer:** Every AI output card must display a subtle reminder: *"AI-assisted differential for clinician review only. Verify all findings and red flags independently."*
- **Anti-Anchoring Safeguard:** Step 1 system prompts must explicitly instruct the model to challenge the doctor's initial probable diagnosis, list contradicting evidence, and surface "must-not-miss" life-threatening differentials.
- **Uncertainty Transparency:** Instruct the model to state when lab data is insufficient or conflicting rather than fabricating a confident final diagnosis.

---

## 2. Patient Privacy & Data Protection
- **100% Local-First Architecture:** Using **Ollama + MedGemma 2** ensures all clinical notes, lab PDFs, and SQLite records remain strictly on your local Windows machine with zero external network transmission.
- **Data Minimization:** Do **not** store patient names, phone numbers, addresses, or government IDs in the app. Use an anonymous `Case ID` (e.g., `CASE-2026-0042`), `Age`, and `Sex` only.
- **Cloud Fallback Rule (If Ever Enabled):** If you ever switch to a free cloud API (e.g., Google AI Studio), the app **must** run an automated de-identification scrubber and require explicit doctor confirmation that no patient-identifying information is present before sending.

---

## 3. Local Application Security
- **Windows Account & Disk Security:** Rely on Windows BitLocker (device encryption) and a password-protected Windows user account to protect `%LOCALAPPDATA%\ClinAssistAI\cases.db` at rest.
- **SQLite Safety:** Always use parameterized SQL queries (`cursor.execute("SELECT * FROM cases WHERE id = ?", (case_id,))`) to prevent SQL injection.
- **File Upload Validation:** Before passing a file to PyMuPDF, verify:
  - Allowed extensions only (`.pdf`, `.png`, `.jpg`, `.jpeg`).
  - Maximum file size limit (e.g., `25 MB`) to prevent memory exhaustion.
- **Localhost Binding:** Ensure Ollama only listens on `127.0.0.1:11434` (default) so other devices on the clinic Wi-Fi cannot access your local AI endpoint.