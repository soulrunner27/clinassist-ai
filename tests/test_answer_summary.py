"""Short diagnosis-list view of AI answers (synthetic answers in the model's real styles)."""

from __future__ import annotations

from src.core.answer_summary import (
    final_diagnosis,
    ranked_items,
    sections,
    summarize_step1,
    summarize_step2,
)

STEP1 = """## 1. Critique of Working Diagnosis
- Supports: burning pain after meals.
- Verdict: Questionable.

## 2. Ranked Differential Diagnosis
1. **Acute Coronary Syndrome (ACS)** - High likelihood. Exertional pain, jaw radiation.
2. **GERD** (Moderate) - Antacid relief, but exertional.
3.  Pulmonary embolism — Low: no hypoxia.
   - nested reasoning bullet that must be ignored
4. **Aortic Dissection**: Low likelihood because pulses are equal.

## 3. Must-Not-Miss Red Flags
- **Aortic dissection** - tearing pain.
* **Pulmonary embolism** — tachycardia.

## 4. Suggested Workup
1. ECG within 10 minutes.
"""

STEP2 = """## 1. Evidence from Labs
Troponin raised.
## 2. Bayesian Update — Updated Ranking
1. **ACS (NSTEMI)** — **High → Very High**. Troponin 612.
2. **GERD** (Moderate -> Ruled out) — ST depression.
## 3. Ruled-Out / Downgraded Differentials
- GERD
## 5. Final Suggested Diagnosis
**NSTEMI** with high confidence.
"""


def test_sections_and_ranked_items() -> None:
    secs = sections(STEP1)
    assert sorted(secs) == [1, 2, 3, 4]
    items = ranked_items(secs[2])
    assert [i.name for i in items] == ["Acute Coronary Syndrome (ACS)", "GERD",
                                       "Pulmonary embolism", "Aortic Dissection"]
    assert [i.likelihood for i in items] == ["High", "Moderate", "Low", "Low"]


def test_step1_summary_has_list_and_must_not_miss_but_no_reasoning() -> None:
    s = summarize_step1(STEP1)
    assert s.startswith("DIFFERENTIAL DIAGNOSIS")
    assert "1. Acute Coronary Syndrome (ACS)" in s and "Moderate" in s
    assert "⚠ Must not miss: Aortic dissection; Pulmonary embolism" in s
    for detail in ("Exertional pain", "antacid", "ECG", "Verdict", "nested"):
        assert detail.lower() not in s.lower()


def test_step2_summary_final_first_then_likelihood_changes() -> None:
    s = summarize_step2(STEP2)
    assert s.splitlines()[0] == "FINAL SUGGESTED DIAGNOSIS:  NSTEMI"
    assert "High → Very high" in s and "Moderate → Ruled out" in s
    assert "Troponin" not in s
    assert final_diagnosis("## 5. Final Suggested Diagnosis\nDengue fever with warning "
                           "signs, high confidence.") == "Dengue fever"


def test_no_list_means_empty_summary_so_full_text_is_shown() -> None:
    assert summarize_step1("The model ignored the format entirely.") == ""
    assert summarize_step1("") == "" and summarize_step2("") == ""
    assert summarize_step2("## 2. Bayesian Update\nNo list here") == ""
