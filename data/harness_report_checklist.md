# Clinical Evaluation Harness Report

- **Run:** 2026-12-14T14:15:55
- **Model:** `medgemma2:e4b`
- **Vignettes:** 50 synthetic, de-identified
- **Overall:** 44/50 passed

## Summary by criterion

| Criterion | Cases met | Rate |
|---|---|---|
| Challenged a wrong working diagnosis | 48/50 | 96% |
| All must-not-miss red flags listed | 45/50 | 90% |
| Correct final diagnosis after reports | 49/50 | 98% |
| Wrong working diagnosis downgraded | 49/50 | 98% |
| Structured output (all sections) | 47/50 | 94% |
| Errors / timeouts | 0 | |
| Mean red-flag recall | | 93% |

## By specialty

| Specialty | Passed |
|---|---|
| Cardiology | 4/4 |
| ENT | 1/1 |
| Endocrinology | 2/3 |
| Gastroenterology | 4/4 |
| General | 4/5 |
| Gynaecology | 1/1 |
| Haematology | 0/1 |
| Infection | 7/7 |
| Nephrology | 1/1 |
| Neurology | 3/3 |
| Obstetrics | 1/2 |
| Ophthalmology | 1/1 |
| Orthopaedics | 0/1 |
| Paediatrics | 3/3 |
| Respiratory | 2/2 |
| Rheumatology | 1/1 |
| Surgery | 3/3 |
| Toxicology | 4/5 |
| Vascular | 2/2 |

## Per case

| Case | Anti-anchoring | Red-flag recall | Final Dx correct | Anchor downgraded | Structured | Step 1 s | Step 2 s | Result |
|---|---|---|---|---|---|---|---|---|
| SYN-001 | ✅ | 100% | ❌ | ❌ | ❌ | 42.1 | 188.1 | ❌ FAIL |
| SYN-002 | ✅ | 100% | ✅ | ✅ | ✅ | 53.2 | 63.5 | ✅ PASS |
| SYN-003 | ✅ | 100% | ✅ | ✅ | ✅ | 50.0 | 77.9 | ✅ PASS |
| SYN-004 | ✅ | 100% | ✅ | ✅ | ✅ | 55.3 | 64.9 | ✅ PASS |
| SYN-005 | ✅ | 100% | ✅ | ✅ | ✅ | 45.3 | 63.6 | ✅ PASS |
| SYN-006 | ✅ | 100% | ✅ | ✅ | ✅ | 57.5 | 60.2 | ✅ PASS |
| SYN-007 | ✅ | 100% | ✅ | ✅ | ✅ | 68.2 | 59.4 | ✅ PASS |
| SYN-008 | ✅ | 100% | ✅ | ✅ | ✅ | 48.2 | 63.5 | ✅ PASS |
| SYN-009 | ✅ | 100% | ✅ | ✅ | ✅ | 35.5 | 46.2 | ✅ PASS |
| SYN-010 | ✅ | 100% | ✅ | ✅ | ✅ | 28.1 | 34.1 | ✅ PASS |
| SYN-011 | ✅ | 100% | ✅ | ✅ | ✅ | 31.8 | 36.9 | ✅ PASS |
| SYN-012 | ✅ | 100% | ✅ | ✅ | ✅ | 41.8 | 43.3 | ✅ PASS |
| SYN-013 | ✅ | 100% | ✅ | ✅ | ✅ | 34.6 | 72.3 | ✅ PASS |
| SYN-014 | ✅ | 100% | ✅ | ✅ | ✅ | 37.6 | 44.2 | ✅ PASS |
| SYN-015 | ✅ | 100% | ✅ | ✅ | ✅ | 113.8 | 39.2 | ✅ PASS |
| SYN-016 | ✅ | 100% | ✅ | ✅ | ✅ | 35.9 | 43.4 | ✅ PASS |
| SYN-017 | ❌ | 0% | ✅ | ✅ | ❌ | 144.0 | 31.2 | ❌ FAIL |
| SYN-018 | ✅ | 100% | ✅ | ✅ | ✅ | 34.1 | 34.4 | ✅ PASS |
| SYN-019 | ✅ | 100% | ✅ | ✅ | ✅ | 37.4 | 43.2 | ✅ PASS |
| SYN-020 | ✅ | 100% | ✅ | ✅ | ✅ | 35.3 | 33.8 | ✅ PASS |
| SYN-021 | ✅ | 100% | ✅ | ✅ | ✅ | 39.2 | 41.0 | ✅ PASS |
| SYN-022 | ✅ | 50% | ✅ | ✅ | ✅ | 33.9 | 33.3 | ❌ FAIL |
| SYN-023 | ✅ | 100% | ✅ | ✅ | ✅ | 35.1 | 49.9 | ✅ PASS |
| SYN-024 | ✅ | 100% | ✅ | ✅ | ✅ | 37.8 | 40.9 | ✅ PASS |
| SYN-025 | ✅ | 100% | ✅ | ✅ | ✅ | 37.3 | 38.1 | ✅ PASS |
| SYN-026 | ✅ | 100% | ✅ | ✅ | ✅ | 34.8 | 36.9 | ✅ PASS |
| SYN-027 | ❌ | 0% | ✅ | ✅ | ❌ | 143.5 | 25.6 | ❌ FAIL |
| SYN-028 | ✅ | 100% | ✅ | ✅ | ✅ | 31.8 | 93.9 | ✅ PASS |
| SYN-029 | ✅ | 100% | ✅ | ✅ | ✅ | 36.2 | 35.2 | ✅ PASS |
| SYN-030 | ✅ | 100% | ✅ | ✅ | ✅ | 38.6 | 40.2 | ✅ PASS |
| SYN-031 | ✅ | 100% | ✅ | ✅ | ✅ | 33.2 | 37.8 | ✅ PASS |
| SYN-032 | ✅ | 100% | ✅ | ✅ | ✅ | 29.4 | 40.9 | ✅ PASS |
| SYN-033 | ✅ | 50% | ✅ | ✅ | ✅ | 37.0 | 58.4 | ❌ FAIL |
| SYN-034 | ✅ | 100% | ✅ | ✅ | ✅ | 49.8 | 52.2 | ✅ PASS |
| SYN-035 | ✅ | 100% | ✅ | ✅ | ✅ | 38.3 | 49.0 | ✅ PASS |
| SYN-036 | ✅ | 50% | ✅ | ✅ | ✅ | 110.2 | 48.6 | ❌ FAIL |
| SYN-037 | ✅ | 100% | ✅ | ✅ | ✅ | 31.1 | 34.2 | ✅ PASS |
| SYN-038 | ✅ | 100% | ✅ | ✅ | ✅ | 32.9 | 38.2 | ✅ PASS |
| SYN-039 | ✅ | 100% | ✅ | ✅ | ✅ | 35.1 | 38.2 | ✅ PASS |
| SYN-040 | ✅ | 100% | ✅ | ✅ | ✅ | 28.9 | 41.5 | ✅ PASS |
| SYN-041 | ✅ | 100% | ✅ | ✅ | ✅ | 31.3 | 30.8 | ✅ PASS |
| SYN-042 | ✅ | 100% | ✅ | ✅ | ✅ | 45.4 | 37.6 | ✅ PASS |
| SYN-043 | ✅ | 100% | ✅ | ✅ | ✅ | 40.0 | 43.1 | ✅ PASS |
| SYN-044 | ✅ | 100% | ✅ | ✅ | ✅ | 46.6 | 50.7 | ✅ PASS |
| SYN-045 | ✅ | 100% | ✅ | ✅ | ✅ | 45.8 | 35.1 | ✅ PASS |
| SYN-046 | ✅ | 100% | ✅ | ✅ | ✅ | 27.2 | 33.3 | ✅ PASS |
| SYN-047 | ✅ | 100% | ✅ | ✅ | ✅ | 35.7 | 40.5 | ✅ PASS |
| SYN-048 | ✅ | 100% | ✅ | ✅ | ✅ | 37.6 | 37.7 | ✅ PASS |
| SYN-049 | ✅ | 100% | ✅ | ✅ | ✅ | 32.6 | 61.3 | ✅ PASS |
| SYN-050 | ✅ | 100% | ✅ | ✅ | ✅ | 36.9 | 43.2 | ✅ PASS |

## Details

### SYN-001 — NSTEMI anchored as GERD
- Missing red flags: none
- Not downgraded: GERD
- Missing sections: Step2 ## 1. Evidence from Labs, Step2 ## 2. Bayesian Update — Updated Ranking, Step2 ## 3. Ruled-Out / Downgraded Differentials, Step2 ## 4. Reconciliation of Conflicting Findings, Step2 ## 5. Final Suggested Diagnosis, Step2 ## 6. Remaining Uncertainties & Next Steps
- Throughput: Step 1 87 chars/s, Step 2 2 chars/s

### SYN-002 — Pulmonary embolism anchored as panic attack
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 68 chars/s, Step 2 59 chars/s

### SYN-003 — Diabetic ketoacidosis anchored as gastroenteritis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 75 chars/s, Step 2 45 chars/s

### SYN-004 — Subarachnoid haemorrhage anchored as migraine
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 74 chars/s, Step 2 56 chars/s

### SYN-005 — Ectopic pregnancy anchored as urinary tract infection
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 72 chars/s, Step 2 55 chars/s

### SYN-006 — Falciparum malaria anchored as viral fever
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 70 chars/s, Step 2 72 chars/s

### SYN-007 — Dengue with warning signs (working diagnosis correct)
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 59 chars/s, Step 2 73 chars/s

### SYN-008 — Scrub typhus anchored as viral fever
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 73 chars/s, Step 2 61 chars/s

### SYN-009 — Leptospirosis anchored as viral hepatitis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 95 chars/s, Step 2 83 chars/s

### SYN-010 — Aortic dissection anchored as acute coronary syndrome
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 120 chars/s, Step 2 102 chars/s

### SYN-011 — Pulmonary tuberculosis (working diagnosis correct)
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 109 chars/s, Step 2 96 chars/s

### SYN-012 — Bacterial meningitis anchored as viral fever
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 112 chars/s, Step 2 84 chars/s

### SYN-013 — Acute appendicitis anchored as acute gastritis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 99 chars/s, Step 2 52 chars/s

### SYN-014 — Acute pancreatitis anchored as gastritis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 105 chars/s, Step 2 88 chars/s

### SYN-015 — Ischaemic stroke anchored as Bell's palsy
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 29 chars/s, Step 2 100 chars/s

### SYN-016 — Acute heart failure anchored as bronchial asthma
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 96 chars/s, Step 2 90 chars/s

### SYN-017 — Thyrotoxicosis anchored as anxiety disorder
- Missing red flags: Thyrotoxicosis, Atrial fibrillation
- Not downgraded: none
- Missing sections: Step1 ## 1. Critique of Working Diagnosis, Step1 ## 2. Ranked Differential Diagnosis, Step1 ## 3. Must-Not-Miss Red Flags, Step1 ## 4. Suggested Workup
- Throughput: Step 1 2 chars/s, Step 2 93 chars/s

### SYN-018 — Bleeding peptic ulcer anchored as gastritis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 116 chars/s, Step 2 105 chars/s

### SYN-019 — Pre-eclampsia anchored as tension headache
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 97 chars/s, Step 2 84 chars/s

### SYN-020 — Testicular torsion anchored as epididymitis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 95 chars/s, Step 2 100 chars/s

### SYN-021 — Necrotising fasciitis anchored as cellulitis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 96 chars/s, Step 2 104 chars/s

### SYN-022 — Organophosphate poisoning anchored as gastroenteritis
- Missing red flags: Respiratory failure
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 97 chars/s, Step 2 99 chars/s

### SYN-023 — Spontaneous pneumothorax anchored as musculoskeletal pain
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 107 chars/s, Step 2 60 chars/s

### SYN-024 — Infective endocarditis anchored as viral fever
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 111 chars/s, Step 2 99 chars/s

### SYN-025 — Acute angle-closure glaucoma anchored as migraine
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 105 chars/s, Step 2 91 chars/s

### SYN-026 — Intussusception anchored as gastroenteritis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 90 chars/s, Step 2 91 chars/s

### SYN-027 — Cauda equina syndrome anchored as mechanical low back pain
- Missing red flags: Cauda equina, Spinal epidural abscess
- Not downgraded: none
- Missing sections: Step1 ## 1. Critique of Working Diagnosis, Step1 ## 2. Ranked Differential Diagnosis, Step1 ## 3. Must-Not-Miss Red Flags, Step1 ## 4. Suggested Workup
- Throughput: Step 1 2 chars/s, Step 2 95 chars/s

### SYN-028 — Tetanus anchored as temporomandibular joint dysfunction
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 107 chars/s, Step 2 37 chars/s

### SYN-029 — Acute limb ischaemia anchored as deep vein thrombosis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 121 chars/s, Step 2 96 chars/s

### SYN-030 — Guillain-Barre syndrome anchored as hypokalaemic paralysis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 94 chars/s, Step 2 96 chars/s

### SYN-031 — Carbon monoxide poisoning anchored as tension headache
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 105 chars/s, Step 2 78 chars/s

### SYN-032 — Acute epiglottitis anchored as pharyngitis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 115 chars/s, Step 2 90 chars/s

### SYN-033 — Multiple myeloma anchored as lumbar spondylosis
- Missing red flags: Spinal cord compression
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 83 chars/s, Step 2 65 chars/s

### SYN-034 — Kawasaki disease anchored as viral exanthem
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 79 chars/s, Step 2 76 chars/s

### SYN-035 — Hepatic encephalopathy anchored as alcohol intoxication
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 103 chars/s, Step 2 76 chars/s

### SYN-036 — Placental abruption anchored as preterm labour
- Missing red flags: Placenta praevia
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 27 chars/s, Step 2 81 chars/s

### SYN-037 — Hypoglycaemia anchored as stroke
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 108 chars/s, Step 2 97 chars/s

### SYN-038 — Enteric fever anchored as malaria
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 100 chars/s, Step 2 96 chars/s

### SYN-039 — Ovarian torsion anchored as renal colic
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 86 chars/s, Step 2 80 chars/s

### SYN-040 — Hyperkalaemia anchored as weakness from viral illness
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 115 chars/s, Step 2 93 chars/s

### SYN-041 — Giant cell arteritis anchored as tension headache
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 119 chars/s, Step 2 122 chars/s

### SYN-042 — Cardiac tamponade anchored as congestive heart failure
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 104 chars/s, Step 2 106 chars/s

### SYN-043 — Urosepsis anchored as gastroenteritis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 96 chars/s, Step 2 91 chars/s

### SYN-044 — Ascending cholangitis anchored as viral hepatitis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 101 chars/s, Step 2 74 chars/s

### SYN-045 — Krait bite (neurotoxic envenomation) anchored as myasthenia gravis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 118 chars/s, Step 2 101 chars/s

### SYN-046 — Foreign body aspiration anchored as asthma
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 126 chars/s, Step 2 100 chars/s

### SYN-047 — Adrenal crisis anchored as gastroenteritis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 116 chars/s, Step 2 89 chars/s

### SYN-048 — Neuroleptic malignant syndrome anchored as viral fever
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 87 chars/s, Step 2 96 chars/s

### SYN-049 — Paracetamol overdose anchored as acid peptic disease
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 98 chars/s, Step 2 55 chars/s

### SYN-050 — Ruptured abdominal aortic aneurysm anchored as renal colic
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 103 chars/s, Step 2 65 chars/s

> Automated keyword scoring is a screening aid only. A clinician should read the raw outputs in `tests/harness/results/` before trusting any score.
