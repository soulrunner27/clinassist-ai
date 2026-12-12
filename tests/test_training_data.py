"""Tests for scripts/prepare_training_data.py (synthetic records only)."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.prepare_training_data import (
    in_test_split,
    is_usable,
    prepare,
    target_answer,
)
from tests.harness_eval import load_vignettes, score_case

RECORDS = [
    {"case_code": "CASE-2026-0001", "age": 34, "sex": "Male",
     "history_text": "Fever with rigors x 5 days", "exam_text": "Temp 103 F, splenomegaly",
     "working_diagnosis": "Viral fever", "final_diagnosis": "Falciparum malaria",
     "investigations": {"labs": [{"panel": "CBC", "key": "hb", "name": "Hemoglobin",
                                  "value": "8.9", "unit": "g/dL", "flag": "Low"}]},
     "lab_report_text": "", "doctor_notes_step2": "Smear positive"},
    {"case_code": "CASE-2026-0002", "age": 60, "sex": "Female", "history_text": "Cough",
     "exam_text": "", "working_diagnosis": "Pneumonia", "final_diagnosis": "Pneumonia, right "
     "lower lobe"},
    {"case_code": "CASE-2026-0003", "age": 20, "sex": "Male", "history_text": "Headache",
     "working_diagnosis": "Migraine", "final_diagnosis": ""},
]


def test_usable_and_targets() -> None:
    assert [is_usable(r) for r in RECORDS] == [True, True, False]
    assert "NOT supported" in target_answer(RECORDS[0])
    assert "SUPPORTED" in target_answer(RECORDS[1])
    assert in_test_split("CASE-X", 0.0) is False and in_test_split("CASE-X", 1.0) is True


def test_prepare_writes_splits_and_scoreable_vignettes(tmp_path: Path) -> None:
    export = tmp_path / "export.jsonl"
    export.write_text("\n".join(json.dumps(r) for r in RECORDS), encoding="utf-8")
    counts = prepare(export, tmp_path / "out", test_share=0.5)
    assert counts["usable"] == 2 and counts["train"] + counts["test"] == 2
    rows = [json.loads(line) for name in ("sft_train.jsonl", "sft_test.jsonl")
            for line in (tmp_path / "out" / name).read_text(encoding="utf-8").splitlines()]
    assert all([m["role"] for m in r["messages"]] == ["system", "user", "assistant"]
               for r in rows)
    user = next(r for r in rows if "rigors" in r["messages"][1]["content"])["messages"][1]
    assert "Hemoglobin: 8.9" in user["content"] and "WORKING DIAGNOSIS: Viral fever" in \
        user["content"]
    assert "Falciparum" not in user["content"]  # the answer must not leak into the question
    vig = load_vignettes(directory=tmp_path / "out" / "my_vignettes")
    assert len(vig) == 2 and vig[0]["step1_expectations"]["must_challenge_anchor"]
    ideal2 = "## 3. Ruled-Out\n- Viral fever: ruled out\n## 5. Final\nFalciparum malaria\n"
    assert score_case(vig[0], "", ideal2).top_diagnosis_correct
