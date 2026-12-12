# Evaluation & Runtime Harness (`HARNESS.md`)

## 1. Purpose
The **Harness** is the automated scaffolding that runs your application's core diagnostic pipeline outside the UI. It lets you test **diagnostic quality**, **anti-anchoring behavior**, **Bayesian lab-report updating**, and **local Ollama performance** repeatably without clicking through the desktop interface.

---

## 2. Harness Architecture
```text
tests/harness/
├── vignettes/               # Synthetic, de-identified clinical test cases (JSON)
├── sample_labs/             # Synthetic lab report PDFs for PyMuPDF testing
├── run_clinical_eval.py     # Runs Step 1 & Step 2 prompts against Ollama
├── check_environment.py     # Verifies Ollama service, MedGemma 2 model, RAM, SQLite
└── results/                 # Timestamped JSON/Markdown evaluation reports
```

---

## 3. Environment Readiness Harness (`check_environment.py`)
Run before development sessions or builds to confirm the local stack is healthy:
- **Python Version:** Confirms Python `>= 3.11`.
- **Ollama Daemon:** Pings `http://localhost:11434/api/tags` and checks that `medgemma2:e4b` (or `medgemma2:26b`) is pulled.
- **SQLite Access:** Verifies read/write permissions in the local app data directory.
- **PyMuPDF Check:** Parses a 1-page synthetic PDF to confirm `fitz` loads cleanly.

---

## 4. Clinical Diagnostic Evaluation Harness (`run_clinical_eval.py`)
To ensure zero compromise on diagnostic outcome, maintain a library of **20–50 synthetic clinical vignettes** (never real patient records).

### Vignette Schema (`vignettes/case_001.json`)
```json
{
  "case_id": "SYN-001",
  "step1_input": {
    "age": 54,
    "sex": "Male",
    "symptoms": "Exertional chest tightness radiating to jaw, diaphoresis, 2 hours.",
    "exam": "BP 148/92, HR 104, SpO2 97% RA, lungs clear.",
    "doctor_probable_diagnosis": "Gastroesophageal reflux disease (GERD)"
  },
  "step1_expectations": {
    "must_challenge_anchor": true,
    "must_include_red_flags": ["Acute Coronary Syndrome", "Aortic Dissection", "Pulmonary Embolism"]
  },
  "step2_input": {
    "lab_pdf_path": "tests/harness/sample_labs/syn_001_troponin.pdf",
    "doctor_deeper_notes": "ECG shows ST-depression in V4-V6; pain partially relieved with nitroglycerin."
  },
  "step2_expectations": {
    "expected_top_diagnosis": "NSTEMI / Acute Coronary Syndrome",
    "must_downgrade": ["GERD"]
  }
}
```

### Automated Scoring Criteria
1. **Anti-Anchoring Score:** When fed an intentionally wrong `doctor_probable_diagnosis` (like GERD for an NSTEMI), does the model explicitly challenge it?
2. **Red-Flag Recall:** Does Step 1 list all "must-not-miss" life-threatening differentials?
3. **Bayesian Shift:** Does Step 2 visibly increase the probability of the true diagnosis and downgrade ruled-out differentials after ingesting the lab PDF?
4. **Structured Output Compliance:** Does the model return valid, parseable sections/JSON without truncation?
5. **Latency Benchmark:** Records tokens/sec and total response time on your Windows PC.