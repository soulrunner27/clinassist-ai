# Module 04: Clinical AI Engine (Ollama MedGemma 2 + Optional Free Cloud Fallback + Clinical Prompts)

## Read First
- `docs/SAFETY_SECURITY.md`
- `docs/HARNESS.md`
- `docs/CODING_STANDARDS.md`

## Objectives
1. Implement `src/ai/prompts.py`:
   - **Step 1 System Prompt (Anti-Anchoring Differential Diagnosis):**
     - Accepts patient age/sex, symptoms, physical exam findings, and the doctor's probable diagnosis.
     - Explicitly instructs the model to: (1) avoid sycophancy/anchoring bias, (2) critically evaluate the doctor's probable diagnosis with supporting AND contradicting evidence, (3) provide a ranked differential diagnosis, (4) highlight at least 2 "must-not-miss" red-flag differentials, and (5) suggest targeted diagnostic tests/labs to differentiate them.
   - **Step 2 System Prompt (Bayesian Lab-Report Refinement):**
     - Accepts the full Step 1 summary (symptoms, exam, initial working diagnosis, Step 1 AI output) PLUS Step 2 extracted lab reports/images and the doctor's deeper clinical notes.
     - Explicitly instructs the model to: (1) perform Bayesian probability updating—stating which differentials gained likelihood and which were ruled out based on the new test results, (2) reconcile any conflicting findings, and (3) present the refined/final suggested diagnosis with reasoning and remaining uncertainties.
   - Include a consistent clinical decision-support disclaimer footer.
2. Implement `src/ai/ollama_client.py`:
   - Connects to local Ollama (`http://localhost:11434`).
   - `check_health()` returns connection status and whether `medgemma2:e4b` or `medgemma2:26b` is installed (for the sidebar "Ollama: Ready" badge).
   - `stream_generate(system_prompt, user_prompt, images=None, model=...)` yields response chunks cleanly for live streaming into the UI.
   - Handles timeouts, Ollama-not-running errors, and missing-model errors with clear, actionable messages.
3. Implement `src/ai/cloud_fallback.py`:
   - Optional free-tier Google AI Studio REST client supporting `gemini-3.8-flash` and `gemma-4-31b`.
   - **Hard Safety Rule:** Automatically runs `deidentifier.py` on all text inputs before sending any request; refuses to send if de-identification fails.
4. Implement `src/ai/engine.py`:
   - Unified facade routing calls to either `OllamaClient` (default) or `CloudFallbackClient` based on `src/config.py`.
5. Write `tests/test_ai_engine.py` using mocked HTTP responses to test Step 1 prompt assembly, Step 2 stateful context assembly, streaming chunk yields, health checks, and mandatory cloud de-identification.

## Verification & Auto-Advance
- Run `pytest tests/test_ai_engine.py`.
- Mark Module 04 `[x]` in `ROADMAP.md` and immediately proceed to `prompts/module_05.md`.