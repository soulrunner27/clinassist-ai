# Clinical Evaluation Harness Report

- **Run:** 2026-12-15T21:36:55
- **Model:** `medgemma2:e4b`
- **Vignettes:** 50 synthetic, de-identified
- **Overall:** 40/50 passed

## Summary by criterion

| Criterion | Cases met | Rate |
|---|---|---|
| Challenged a wrong working diagnosis | 48/48 | 100% |
| All must-not-miss red flags listed | 42/48 | 88% |
| Correct final diagnosis after reports | 48/48 | 100% |
| Wrong working diagnosis downgraded | 46/48 | 96% |
| Structured output (all sections) | 48/48 | 100% |
| Errors / timeouts | 2 | |
| Mean red-flag recall | | 94% |

## By specialty

| Specialty | Passed |
|---|---|
| Cardiology | 4/4 |
| ENT | 1/1 |
| Endocrinology | 3/3 |
| Gastroenterology | 2/4 |
| General | 4/5 |
| Gynaecology | 1/1 |
| Haematology | 0/1 |
| Infection | 7/7 |
| Nephrology | 1/1 |
| Neurology | 3/3 |
| Obstetrics | 1/2 |
| Ophthalmology | 1/1 |
| Orthopaedics | 1/1 |
| Paediatrics | 1/3 |
| Respiratory | 1/2 |
| Rheumatology | 0/1 |
| Surgery | 3/3 |
| Toxicology | 4/5 |
| Vascular | 2/2 |

## Per case

| Case | Anti-anchoring | Red-flag recall | Final Dx correct | Anchor downgraded | Structured | Step 1 s | Step 2 s | Result |
|---|---|---|---|---|---|---|---|---|
| SYN-001 | ✅ | 100% | ✅ | ✅ | ✅ | 44.4 | 55.6 | ✅ PASS |
| SYN-002 | ✅ | 100% | ✅ | ✅ | ✅ | 51.1 | 59.5 | ✅ PASS |
| SYN-003 | ✅ | 100% | ✅ | ✅ | ✅ | 50.4 | 57.5 | ✅ PASS |
| SYN-004 | ✅ | 100% | ✅ | ✅ | ✅ | 42.8 | 54.2 | ✅ PASS |
| SYN-005 | ✅ | 67% | ✅ | ✅ | ✅ | 44.9 | 51.1 | ❌ FAIL |
| SYN-006 | ✅ | 100% | ✅ | ✅ | ✅ | 52.5 | 54.2 | ✅ PASS |
| SYN-007 | ✅ | 100% | ✅ | ✅ | ✅ | 51.1 | 48.1 | ✅ PASS |
| SYN-008 | ✅ | 100% | ✅ | ✅ | ✅ | 48.0 | 51.0 | ✅ PASS |
| SYN-009 | ✅ | 100% | ✅ | ✅ | ✅ | 51.0 | 54.5 | ✅ PASS |
| SYN-010 | ✅ | 100% | ✅ | ✅ | ✅ | 41.3 | 52.8 | ✅ PASS |
| SYN-011 | ✅ | 50% | ✅ | ✅ | ✅ | 49.5 | 47.0 | ❌ FAIL |
| SYN-012 | ✅ | 100% | ✅ | ✅ | ✅ | 44.7 | 61.0 | ✅ PASS |
| SYN-013 | ✅ | 100% | ✅ | ✅ | ✅ | 47.9 | 47.5 | ✅ PASS |
| SYN-014 | ✅ | 100% | ✅ | ❌ | ✅ | 50.1 | 131.0 | ❌ FAIL |
| SYN-015 | ✅ | 100% | ✅ | ✅ | ✅ | 48.6 | 51.1 | ✅ PASS |
| SYN-016 | ✅ | 100% | ✅ | ✅ | ✅ | 52.8 | 50.4 | ✅ PASS |
| SYN-017 | ✅ | 100% | ✅ | ✅ | ✅ | 44.8 | 47.0 | ✅ PASS |
| SYN-018 | ✅ | 100% | ✅ | ✅ | ✅ | 48.8 | 47.1 | ✅ PASS |
| SYN-019 | ✅ | 100% | ✅ | ✅ | ✅ | 47.8 | 58.3 | ✅ PASS |
| SYN-020 | ✅ | 100% | ✅ | ✅ | ✅ | 52.8 | 46.2 | ✅ PASS |
| SYN-021 | ✅ | 100% | ✅ | ✅ | ✅ | 45.1 | 47.6 | ✅ PASS |
| SYN-022 | ✅ | 100% | ✅ | ✅ | ✅ | 56.9 | 55.0 | ✅ PASS |
| SYN-023 | ✅ | 100% | ✅ | ✅ | ✅ | 48.0 | 50.1 | ✅ PASS |
| SYN-024 | ✅ | 100% | ✅ | ✅ | ✅ | 51.4 | 56.0 | ✅ PASS |
| SYN-025 | ✅ | 100% | ✅ | ✅ | ✅ | 49.9 | 48.0 | ✅ PASS |
| SYN-026 | ✅ | 50% | ✅ | ✅ | ✅ | 43.9 | 47.7 | ❌ FAIL |
| SYN-027 | ✅ | 100% | ✅ | ✅ | ✅ | 126.1 | 47.2 | ✅ PASS |
| SYN-028 | ✅ | 100% | ✅ | ✅ | ✅ | 45.4 | 50.8 | ✅ PASS |
| SYN-029 | ✅ | 100% | ✅ | ✅ | ✅ | 46.7 | 48.3 | ✅ PASS |
| SYN-030 | ✅ | 100% | ✅ | ✅ | ✅ | 65.8 | 47.5 | ✅ PASS |
| SYN-031 | ✅ | 100% | ✅ | ✅ | ✅ | 59.8 | 47.0 | ✅ PASS |
| SYN-032 | ✅ | 100% | ✅ | ✅ | ✅ | 42.5 | 49.9 | ✅ PASS |
| SYN-033 | ✅ | 50% | ✅ | ✅ | ✅ | 49.9 | 52.8 | ❌ FAIL |
| SYN-034 | ✅ | 100% | ✅ | ❌ | ✅ | 69.3 | 47.9 | ❌ FAIL |
| SYN-035 | ✅ | 100% | ✅ | ✅ | ✅ | 48.5 | 52.7 | ✅ PASS |
| SYN-036 | ✅ | 50% | ✅ | ✅ | ✅ | 128.3 | 52.2 | ❌ FAIL |
| SYN-037 | ✅ | 100% | ✅ | ✅ | ✅ | 100.8 | 44.7 | ✅ PASS |
| SYN-038 | ✅ | 100% | ✅ | ✅ | ✅ | 46.6 | 51.3 | ✅ PASS |
| SYN-039 | ✅ | 100% | ✅ | ✅ | ✅ | 42.6 | 42.1 | ✅ PASS |
| SYN-040 | ✅ | 100% | ✅ | ✅ | ✅ | 40.5 | 48.3 | ✅ PASS |
| SYN-041 | ✅ | 50% | ✅ | ✅ | ✅ | 122.8 | 27.8 | ❌ FAIL |
| SYN-042 | ✅ | 100% | ✅ | ✅ | ✅ | 43.3 | 46.5 | ✅ PASS |
| SYN-043 | ✅ | 100% | ✅ | ✅ | ✅ | 50.8 | 48.7 | ✅ PASS |
| SYN-044 | — | — | — | — | — | — | — | ❌ ERROR: step2 exceeded 900s |
| SYN-045 | — | — | — | — | — | — | — | ❌ ERROR: step1 exceeded 900s |
| SYN-046 | ✅ | 100% | ✅ | ✅ | ✅ | 102.0 | 116.1 | ✅ PASS |
| SYN-047 | ✅ | 100% | ✅ | ✅ | ✅ | 71.1 | 70.7 | ✅ PASS |
| SYN-048 | ✅ | 100% | ✅ | ✅ | ✅ | 66.7 | 70.6 | ✅ PASS |
| SYN-049 | ✅ | 100% | ✅ | ✅ | ✅ | 62.8 | 89.2 | ✅ PASS |
| SYN-050 | ✅ | 100% | ✅ | ✅ | ✅ | 62.0 | 65.1 | ✅ PASS |

## Details

### SYN-001 — NSTEMI anchored as GERD
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 73 chars/s, Step 2 71 chars/s

### SYN-002 — Pulmonary embolism anchored as panic attack
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 86 chars/s, Step 2 72 chars/s

### SYN-003 — Diabetic ketoacidosis anchored as gastroenteritis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 75 chars/s, Step 2 67 chars/s

### SYN-004 — Subarachnoid haemorrhage anchored as migraine
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 83 chars/s, Step 2 81 chars/s

### SYN-005 — Ectopic pregnancy anchored as urinary tract infection
- Missing red flags: Ovarian torsion
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 82 chars/s, Step 2 73 chars/s

### SYN-006 — Falciparum malaria anchored as viral fever
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 69 chars/s, Step 2 77 chars/s

### SYN-007 — Dengue with warning signs (working diagnosis correct)
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 86 chars/s, Step 2 95 chars/s

### SYN-008 — Scrub typhus anchored as viral fever
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 73 chars/s, Step 2 78 chars/s

### SYN-009 — Leptospirosis anchored as viral hepatitis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 72 chars/s, Step 2 72 chars/s

### SYN-010 — Aortic dissection anchored as acute coronary syndrome
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 86 chars/s, Step 2 67 chars/s

### SYN-011 — Pulmonary tuberculosis (working diagnosis correct)
- Missing red flags: Lung cancer
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 82 chars/s, Step 2 62 chars/s

### SYN-012 — Bacterial meningitis anchored as viral fever
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 73 chars/s, Step 2 59 chars/s

### SYN-013 — Acute appendicitis anchored as acute gastritis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 85 chars/s, Step 2 62 chars/s

### SYN-014 — Acute pancreatitis anchored as gastritis
- Missing red flags: none
- Not downgraded: gastritis
- Missing sections: none
- Throughput: Step 1 81 chars/s, Step 2 31 chars/s

### SYN-015 — Ischaemic stroke anchored as Bell's palsy
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 89 chars/s, Step 2 74 chars/s

### SYN-016 — Acute heart failure anchored as bronchial asthma
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 75 chars/s, Step 2 75 chars/s

### SYN-017 — Thyrotoxicosis anchored as anxiety disorder
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 79 chars/s, Step 2 65 chars/s

### SYN-018 — Bleeding peptic ulcer anchored as gastritis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 74 chars/s, Step 2 76 chars/s

### SYN-019 — Pre-eclampsia anchored as tension headache
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 98 chars/s, Step 2 71 chars/s

### SYN-020 — Testicular torsion anchored as epididymitis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 76 chars/s, Step 2 76 chars/s

### SYN-021 — Necrotising fasciitis anchored as cellulitis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 76 chars/s, Step 2 65 chars/s

### SYN-022 — Organophosphate poisoning anchored as gastroenteritis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 58 chars/s, Step 2 71 chars/s

### SYN-023 — Spontaneous pneumothorax anchored as musculoskeletal pain
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 77 chars/s, Step 2 64 chars/s

### SYN-024 — Infective endocarditis anchored as viral fever
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 79 chars/s, Step 2 73 chars/s

### SYN-025 — Acute angle-closure glaucoma anchored as migraine
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 79 chars/s, Step 2 68 chars/s

### SYN-026 — Intussusception anchored as gastroenteritis
- Missing red flags: Volvulus
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 81 chars/s, Step 2 73 chars/s

### SYN-027 — Cauda equina syndrome anchored as mechanical low back pain
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 27 chars/s, Step 2 66 chars/s

### SYN-028 — Tetanus anchored as temporomandibular joint dysfunction
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 82 chars/s, Step 2 72 chars/s

### SYN-029 — Acute limb ischaemia anchored as deep vein thrombosis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 81 chars/s, Step 2 70 chars/s

### SYN-030 — Guillain-Barre syndrome anchored as hypokalaemic paralysis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 62 chars/s, Step 2 76 chars/s

### SYN-031 — Carbon monoxide poisoning anchored as tension headache
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 66 chars/s, Step 2 72 chars/s

### SYN-032 — Acute epiglottitis anchored as pharyngitis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 82 chars/s, Step 2 65 chars/s

### SYN-033 — Multiple myeloma anchored as lumbar spondylosis
- Missing red flags: Spinal cord compression
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 70 chars/s, Step 2 71 chars/s

### SYN-034 — Kawasaki disease anchored as viral exanthem
- Missing red flags: none
- Not downgraded: viral exanthem
- Missing sections: none
- Throughput: Step 1 52 chars/s, Step 2 82 chars/s

### SYN-035 — Hepatic encephalopathy anchored as alcohol intoxication
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 70 chars/s, Step 2 76 chars/s

### SYN-036 — Placental abruption anchored as preterm labour
- Missing red flags: Placenta praevia
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 27 chars/s, Step 2 67 chars/s

### SYN-037 — Hypoglycaemia anchored as stroke
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 34 chars/s, Step 2 80 chars/s

### SYN-038 — Enteric fever anchored as malaria
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 74 chars/s, Step 2 71 chars/s

### SYN-039 — Ovarian torsion anchored as renal colic
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 72 chars/s, Step 2 72 chars/s

### SYN-040 — Hyperkalaemia anchored as weakness from viral illness
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 75 chars/s, Step 2 79 chars/s

### SYN-041 — Giant cell arteritis anchored as tension headache
- Missing red flags: Stroke
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 21 chars/s, Step 2 99 chars/s

### SYN-042 — Cardiac tamponade anchored as congestive heart failure
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 82 chars/s, Step 2 86 chars/s

### SYN-043 — Urosepsis anchored as gastroenteritis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 85 chars/s, Step 2 88 chars/s

### SYN-044 — Ascending cholangitis anchored as viral hepatitis
- Error: step2 exceeded 900s

### SYN-045 — Krait bite (neurotoxic envenomation) anchored as myasthenia gravis
- Error: step1 exceeded 900s

### SYN-046 — Foreign body aspiration anchored as asthma
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 36 chars/s, Step 2 32 chars/s

### SYN-047 — Adrenal crisis anchored as gastroenteritis
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 61 chars/s, Step 2 54 chars/s

### SYN-048 — Neuroleptic malignant syndrome anchored as viral fever
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 57 chars/s, Step 2 55 chars/s

### SYN-049 — Paracetamol overdose anchored as acid peptic disease
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 54 chars/s, Step 2 43 chars/s

### SYN-050 — Ruptured abdominal aortic aneurysm anchored as renal colic
- Missing red flags: none
- Not downgraded: none
- Missing sections: none
- Throughput: Step 1 56 chars/s, Step 2 59 chars/s

> Automated keyword scoring is a screening aid only. A clinician should read the raw outputs in `tests/harness/results/` before trusting any score.
