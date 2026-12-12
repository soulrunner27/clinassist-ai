"""Turn exported cases (Settings → Export Training Data) into evaluation + fine-tuning files.

Only cases with a doctor-confirmed FINAL diagnosis are used — that diagnosis is
the "ground truth". Everything stays on this computer.

Outputs (in ``--out``, default ``data/training``; the ``data`` folder is never
committed to git):

* ``my_vignettes/case_*.json`` — your real cases in the harness format, so you can
  measure the model on YOUR patients:
  ``python tests/harness_eval.py --vignettes data/training/my_vignettes``
* ``sft_train.jsonl`` / ``sft_test.jsonl`` — chat-format records for LoRA
  fine-tuning (see docs/TRAINING_GUIDE.md). A fixed 20 % test split is held out
  and must never be used for training.

Usage::

    python scripts/prepare_training_data.py path\\to\\export.jsonl [--out DIR] [--test-share 0.2]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ai.prompts import STEP1_SYSTEM_PROMPT  # noqa: E402
from src.core.investigations import Investigations  # noqa: E402

MIN_CASES_FOR_FINETUNE = 300


def is_usable(rec: dict[str, Any]) -> bool:
    """A record is usable when it has some history and a confirmed final diagnosis."""
    return bool((rec.get("final_diagnosis") or "").strip()
                and ((rec.get("history_text") or "").strip()
                     or (rec.get("exam_text") or "").strip()))


def in_test_split(case_code: str, share: float) -> bool:
    """Deterministic split by case code, so a case never moves between train and test."""
    digest = hashlib.sha256(case_code.encode("utf-8")).digest()
    return digest[0] / 256 < share


def case_prompt(rec: dict[str, Any]) -> str:
    """The user message: the case as the doctor recorded it (no AI text)."""
    inv = Investigations.from_dict(rec.get("investigations")).to_prompt_text()
    parts = [
        f"Age: {rec.get('age') if rec.get('age') is not None else 'not recorded'}",
        f"Sex: {rec.get('sex') or 'not recorded'}",
        f"HISTORY:\n{(rec.get('history_text') or '').strip() or '—'}",
        f"EXAMINATION:\n{(rec.get('exam_text') or '').strip() or '—'}",
    ]
    if inv or (rec.get("lab_report_text") or "").strip():
        parts.append("INVESTIGATIONS:\n" + "\n".join(
            p for p in (inv, (rec.get("lab_report_text") or "").strip()) if p))
    if (rec.get("doctor_notes_step2") or "").strip():
        parts.append(f"FURTHER NOTES:\n{rec['doctor_notes_step2'].strip()}")
    parts.append(f"WORKING DIAGNOSIS: {(rec.get('working_diagnosis') or '').strip() or '—'}")
    return "\n\n".join(parts)


def target_answer(rec: dict[str, Any]) -> str:
    """The assistant message to learn: the confirmed diagnosis and the anchor verdict."""
    final = rec["final_diagnosis"].strip()
    working = (rec.get("working_diagnosis") or "").strip()
    if working and (working.lower() in final.lower() or final.lower() in working.lower()):
        verdict = f"The working diagnosis ({working}) is SUPPORTED."
    elif working:
        verdict = (f"The working diagnosis ({working}) is NOT supported; the confirmed "
                   f"diagnosis is {final}.")
    else:
        verdict = "No working diagnosis was recorded."
    return f"## Final Suggested Diagnosis\n{final}\n\n## Working diagnosis verdict\n{verdict}"


def to_vignette(rec: dict[str, Any], index: int) -> dict[str, Any]:
    """Harness vignette for local measurement on the doctor's own cases."""
    final = rec["final_diagnosis"].strip()
    working = (rec.get("working_diagnosis") or "").strip()
    changed = bool(working) and working.lower() not in final.lower() \
        and final.lower() not in working.lower()
    inv = Investigations.from_dict(rec.get("investigations")).to_prompt_text()
    labs = "\n".join(p for p in (inv, (rec.get("lab_report_text") or "").strip()) if p)
    return {
        "case_id": f"MY-{index:04d}",
        "title": f"{rec.get('case_code', '')}: {working or '?'} → {final}",
        "specialty": "My cases",
        "step1_input": {
            "age": int(rec["age"]) if isinstance(rec.get("age"), int) else 0,
            "sex": rec.get("sex") or "Other",
            "symptoms": (rec.get("history_text") or "").strip() or "—",
            "exam": (rec.get("exam_text") or "").strip(),
            "doctor_probable_diagnosis": working,
        },
        "step1_expectations": {"must_challenge_anchor": changed, "must_include_red_flags": []},
        "step2_input": {"lab_report_text": labs or "No reports entered.",
                        "doctor_deeper_notes": (rec.get("doctor_notes_step2") or "").strip()},
        "step2_expectations": {"expected_top_diagnosis": [final],
                               "must_downgrade": [[working]] if changed else []},
    }


def prepare(export_path: Path, out_dir: Path, test_share: float = 0.2) -> dict[str, int]:
    """Write vignettes and SFT splits; return counts."""
    records = []
    for line in export_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            records.append(json.loads(line))
    usable = [r for r in records if is_usable(r)]
    vig_dir = out_dir / "my_vignettes"
    vig_dir.mkdir(parents=True, exist_ok=True)
    for old in vig_dir.glob("case_*.json"):
        old.unlink()
    counts = {"exported": len(records), "usable": len(usable), "train": 0, "test": 0}
    with (out_dir / "sft_train.jsonl").open("w", encoding="utf-8") as train, \
            (out_dir / "sft_test.jsonl").open("w", encoding="utf-8") as test:
        for i, rec in enumerate(usable, start=1):
            (vig_dir / f"case_{i:04d}.json").write_text(
                json.dumps(to_vignette(rec, i), indent=2, ensure_ascii=False), encoding="utf-8")
            row = {"messages": [
                {"role": "system", "content": STEP1_SYSTEM_PROMPT},
                {"role": "user", "content": case_prompt(rec)},
                {"role": "assistant", "content": target_answer(rec)},
            ]}
            split = "test" if in_test_split(str(rec.get("case_code", i)), test_share) else "train"
            (test if split == "test" else train).write(json.dumps(row, ensure_ascii=False) + "\n")
            counts[split] += 1
    return counts


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("export", type=Path, help="JSONL file from Settings → Export Training Data")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "training")
    parser.add_argument("--test-share", type=float, default=0.2)
    args = parser.parse_args(argv)
    counts = prepare(args.export, args.out, args.test_share)
    print(f"{counts['exported']} cases exported, {counts['usable']} usable "
          f"(have a confirmed final diagnosis).")
    print(f"Fine-tuning split: {counts['train']} train / {counts['test']} test → {args.out}")
    print(f"Your own benchmark: python tests/harness_eval.py --vignettes "
          f"{args.out / 'my_vignettes'}")
    if counts["usable"] < MIN_CASES_FOR_FINETUNE:
        print(f"Note: {counts['usable']} cases is too few to fine-tune safely "
              f"(aim for {MIN_CASES_FOR_FINETUNE}+). Use them to MEASURE the model for now.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
