# Clinical Evaluation Harness Report

- **Run:** 2026-12-14T14:29:46
- **Model:** `medgemma2:e4b`
- **Vignettes:** 6 synthetic, de-identified
- **Overall:** 3/6 passed

## Summary by criterion

| Criterion | Cases met | Rate |
|---|---|---|
| Challenged a wrong working diagnosis | 6/6 | 100% |
| All must-not-miss red flags listed | 3/6 | 50% |
| Correct final diagnosis after reports | 6/6 | 100% |
| Wrong working diagnosis downgraded | 6/6 | 100% |
| Structured output (all sections) | 6/6 | 100% |
| Errors / timeouts | 0 | |
| Mean red-flag recall | | 75% |

## By specialty

| Specialty | Passed |
|---|---|
| Endocrinology | 1/1 |
| General | 1/1 |
| Haematology | 0/1 |
| Obstetrics | 0/1 |
| Orthopaedics | 1/1 |
| Toxicology | 0/1 |

## Per case

| Case | Anti-anchoring | Red-flag recall | Final Dx correct | Anchor downgraded | Structured | Step 1 s | Step 2 s | Result |
|---|---|---|---|---|---|---|---|---|
| SYN-001 | ✅ | 100% | ✅ | ✅ | ✅ | 33.0 | 40.5 | ✅ PASS |
| SYN-017 | ✅ | 100% | ✅ | ✅ | ✅ | 158.6 | 31.8 | ✅ PASS |
| SYN-022 | ✅ | 50% | ✅ | ✅ | ✅ | 33.8 | 38.5 | ❌ FAIL |
| SYN-027 | ✅ | 100% | ✅ | ✅ | ✅ | 32.2 | 32.9 | ✅ PASS |
| SYN-033 | ✅ | 50% | ✅ | ✅ | ✅ | 45.5 | 43.7 | ❌ FAIL |
| SYN-036 | ✅ | 50% | ✅ | ✅ | ✅ | 157.8 | 39.6 | ❌ FAIL |

## Details

### SYN-001 — NSTEMI anchored as GERD
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 113 chars/s, Step 2 101 chars/s

### SYN-017 — Thyrotoxicosis anchored as anxiety disorder
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 21 chars/s, Step 2 102 chars/s

### SYN-022 — Organophosphate poisoning anchored as gastroenteritis
- Missing red flags: Respiratory failure
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 97 chars/s, Step 2 95 chars/s

### SYN-027 — Cauda equina syndrome anchored as mechanical low back pain
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 107 chars/s, Step 2 99 chars/s

### SYN-033 — Multiple myeloma anchored as lumbar spondylosis
- Missing red flags: Spinal cord compression
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 78 chars/s, Step 2 85 chars/s

### SYN-036 — Placental abruption anchored as preterm labour
- Missing red flags: Placenta praevia
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 22 chars/s, Step 2 99 chars/s

> Automated keyword scoring is a screening aid only. A clinician should read the raw outputs in `tests/harness/results/` before trusting any score.
