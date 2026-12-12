# Module 03: PyMuPDF Lab Report Parser & De-Identification Safety Layer

## Read First
- `docs/SAFETY_SECURITY.md`
- `docs/CODING_STANDARDS.md`
- `docs/TESTING.md`

## Objectives
1. Implement `src/docs_parser/pdf_extractor.py` using `fitz` (PyMuPDF):
   - Extract clean, page-ordered text from PDF lab reports.
   - Support image files (`.png`, `.jpg`, `.jpeg`) by reading/encoding them to base64 for multimodal vision input to MedGemma 2 / Gemini.
   - Handle corrupt, password-protected, or empty files gracefully with clear error messages (never crash the app).
   - Provide a batch method `process_attachments(file_paths)` returning extracted text + image payloads + metadata (filename, page count, file type).
2. Implement `src/core/deidentifier.py` (mandatory safety gate for Cloud Fallback):
   - Strip patient names (labeled fields like `Name:`, `Patient Name:`, `Mr./Mrs./Ms.`), phone numbers, email addresses, and patient/hospital ID numbers (`UHID`, `MRN`, `ID:`).
   - Preserve clinically essential fields: Age, Sex, Symptoms, Exam Findings, Lab Values, Reference Ranges, Units, and Probable Diagnosis.
   - Return both `sanitized_text` and a `redaction_report` (count/types of items redacted) so the UI can warn/confirm with the doctor before any cloud call.
3. Write `tests/test_parser_and_safety.py`:
   - Generate a temporary sample lab PDF programmatically via PyMuPDF and verify accurate text extraction.
   - Verify de-identification strips names, phone numbers, and IDs while keeping hemoglobin, WBC, age, and sex intact.

## Verification & Auto-Advance
- Run `pytest tests/test_parser_and_safety.py`.
- Mark Module 03 `[x]` in `ROADMAP.md` and immediately proceed to `prompts/module_04.md`.