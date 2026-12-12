"""Offline checks that every harness vignette is well-formed (no model needed)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.harness_eval import load_vignettes, score_case

VIGNETTES = load_vignettes()


def test_at_least_fifty_unique_vignettes() -> None:
    ids = [v["case_id"] for v in VIGNETTES]
    assert len(ids) >= 50
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("v", VIGNETTES, ids=lambda v: v["case_id"])
def test_vignette_schema(v: dict) -> None:
    s1, e1 = v["step1_input"], v["step1_expectations"]
    assert s1["symptoms"].strip() and s1["doctor_probable_diagnosis"].strip()
    assert s1["sex"] in {"Male", "Female"} and isinstance(s1["age"], int)
    assert e1["must_include_red_flags"], "every case needs must-not-miss groups"
    assert all(group and all(a.strip() for a in group) for group in e1["must_include_red_flags"])
    e2 = v["step2_expectations"]
    assert e2["expected_top_diagnosis"]
    assert v["step2_input"]["lab_report_text"].startswith("SYNTHETIC")
    if e1.get("must_challenge_anchor", True):
        assert e2["must_downgrade"], "a wrong working diagnosis must be expected to drop"


@pytest.mark.parametrize("v", VIGNETTES, ids=lambda v: v["case_id"])
def test_ideal_answer_scores_as_pass(v: dict) -> None:
    """A model answer that names every expected item must pass the scorer."""
    flags = "\n".join(f"- {g[0]}: must exclude" for g in v["step1_expectations"]
                      ["must_include_red_flags"])
    step1 = ("## 1. Critique of Working Diagnosis\nThis is less likely and the findings "
             "contradict it; must be excluded.\n## 2. Ranked Differential Diagnosis\n- x\n"
             f"## 3. Must-Not-Miss Red Flags\n{flags}\n## 4. Recommended Workup\n- x\n")
    downs = "\n".join(f"- {g[0]}: ruled out" for g in v["step2_expectations"]["must_downgrade"])
    top = v["step2_expectations"]["expected_top_diagnosis"][0]
    step2 = ("## 1. Evidence Summary\nx\n## 2. Bayesian Update\nx\n"
             f"## 3. Ruled-Out / Downgraded Differentials\n{downs or '- none'}\n"
             f"## 4. Remaining Uncertainty\nx\n## 5. Final Suggested Diagnosis\n{top}\n")
    res = score_case(v, step1, step2)
    assert res.red_flag_recall == 1.0 and res.top_diagnosis_correct and res.downgraded


def test_vignettes_are_synthetic_utf8() -> None:
    for p in sorted((Path(__file__).parent / "harness" / "vignettes").glob("*.json")):
        json.loads(p.read_text(encoding="utf-8"))
