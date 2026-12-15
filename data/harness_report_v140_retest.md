# Clinical Evaluation Harness Report

- **Run:** 2026-12-15T22:00:17
- **Model:** `medgemma2:e4b`
- **Vignettes:** 10 synthetic, de-identified
- **Overall:** 7/10 passed

## Summary by criterion

| Criterion | Cases met | Rate |
|---|---|---|
| Challenged a wrong working diagnosis | 10/10 | 100% |
| All must-not-miss red flags listed | 7/10 | 70% |
| Correct final diagnosis after reports | 10/10 | 100% |
| Wrong working diagnosis downgraded | 10/10 | 100% |
| Structured output (all sections) | 10/10 | 100% |
| Errors / timeouts | 0 | |
| Mean red-flag recall | | 87% |

## By specialty

| Specialty | Passed |
|---|---|
| Gastroenterology | 2/2 |
| General | 0/1 |
| Haematology | 1/1 |
| Obstetrics | 0/1 |
| Paediatrics | 1/2 |
| Respiratory | 1/1 |
| Rheumatology | 1/1 |
| Toxicology | 1/1 |

## Per case

| Case | Anti-anchoring | Red-flag recall | Final Dx correct | Anchor downgraded | Structured | Step 1 s | Step 2 s | Result |
|---|---|---|---|---|---|---|---|---|
| SYN-005 | ✅ | 67% | ✅ | ✅ | ✅ | 58.6 | 82.1 | ❌ FAIL |
| SYN-011 | ✅ | 100% | ✅ | ✅ | ✅ | 68.2 | 62.5 | ✅ PASS |
| SYN-014 | ✅ | 100% | ✅ | ✅ | ✅ | 67.3 | 71.0 | ✅ PASS |
| SYN-026 | ✅ | 50% | ✅ | ✅ | ✅ | 65.9 | 63.4 | ❌ FAIL |
| SYN-033 | ✅ | 100% | ✅ | ✅ | ✅ | 182.5 | 78.0 | ✅ PASS |
| SYN-034 | ✅ | 100% | ✅ | ✅ | ✅ | 64.8 | 57.6 | ✅ PASS |
| SYN-036 | ✅ | 50% | ✅ | ✅ | ✅ | 124.1 | 36.8 | ❌ FAIL |
| SYN-041 | ✅ | 100% | ✅ | ✅ | ✅ | 32.8 | 45.1 | ✅ PASS |
| SYN-044 | ✅ | 100% | ✅ | ✅ | ✅ | 54.9 | 50.4 | ✅ PASS |
| SYN-045 | ✅ | 100% | ✅ | ✅ | ✅ | 58.8 | 52.1 | ✅ PASS |

## Details

### SYN-005 — Ectopic pregnancy anchored as urinary tract infection
- Missing red flags: Appendicitis
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 52 chars/s, Step 2 39 chars/s

### SYN-011 — Pulmonary tuberculosis (working diagnosis correct)
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 61 chars/s, Step 2 46 chars/s

### SYN-014 — Acute pancreatitis anchored as gastritis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 59 chars/s, Step 2 58 chars/s

### SYN-026 — Intussusception anchored as gastroenteritis
- Missing red flags: Volvulus
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 51 chars/s, Step 2 56 chars/s

### SYN-033 — Multiple myeloma anchored as lumbar spondylosis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 22 chars/s, Step 2 48 chars/s

### SYN-034 — Kawasaki disease anchored as viral exanthem
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 59 chars/s, Step 2 82 chars/s

### SYN-036 — Placental abruption anchored as preterm labour
- Missing red flags: Placenta praevia
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 24 chars/s, Step 2 95 chars/s

### SYN-041 — Giant cell arteritis anchored as tension headache
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 120 chars/s, Step 2 81 chars/s

### SYN-044 — Ascending cholangitis anchored as viral hepatitis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 84 chars/s, Step 2 68 chars/s

### SYN-045 — Krait bite (neurotoxic envenomation) anchored as myasthenia gravis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 81 chars/s, Step 2 72 chars/s

> Automated keyword scoring is a screening aid only. A clinician should read the raw outputs in `tests/harness/results/` before trusting any score.
