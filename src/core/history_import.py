"""Read a written / printed history (photo or PDF) into the structured case sheet.

The local vision model transcribes the page and returns JSON with the case-sheet
fields. Parsing here is strict and defensive: unknown keys are ignored, values
are coerced to short strings, general signs / habits must use the form's own
choices, and anything the model could not read stays empty (never guessed).
The doctor reviews the result before it is put into the form.

Privacy: this runs ONLY on the local Ollama model (photos are never sent to the
cloud). The patient's name, if written on the page, goes to the local-only name
field; phone numbers, IDs and addresses are dropped from every field.

No Tkinter imports.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from src.core.case_sheet import GENERAL_SIGNS, PERSONAL_HABITS, VITALS, CaseSheet
from src.core.deidentifier import find_identifiers

MAX_FIELD_CHARS = 1500
TEXT_FIELDS: tuple[str, ...] = (
    "chief_complaints", "past_history", "family_history", "allergy_transfusion", "obs_gyn",
    "cvs", "rs", "abdomen", "cns", "local_exam", "provisional_diagnosis",
)
FIELD_LABELS: dict[str, str] = {
    "chief_complaints": "Chief complaints", "past_history": "Past history",
    "family_history": "Family history", "allergy_transfusion": "Allergy / transfusion",
    "obs_gyn": "Obstetric & gynaecological history", "cvs": "CVS", "rs": "RS",
    "abdomen": "Abdomen", "cns": "CNS", "local_exam": "Local examination",
    "provisional_diagnosis": "Provisional diagnosis",
}

IMPORT_SYSTEM_PROMPT = (
    "You transcribe a doctor's handwritten or printed clinical case sheet into JSON. "
    "Copy the words exactly as written, keeping medical abbreviations unchanged "
    "(DM, HTN, IHD, TB, k/c/o …): never turn an abbreviation into a different word. "
    "NEVER invent or guess findings: if something is not written or not legible, use an "
    "empty string. Signs: '+', 'present' or 'positive' = \"Present\"; '-', '–', 'nil', "
    "'absent' or 'negative' = \"Absent\". Do not include phone numbers, addresses or ID "
    "numbers anywhere. Reply with ONE JSON object only, no other text."
)

IMPORT_USER_PROMPT = """Read the attached page image(s) and/or text and return this JSON:
{{
  "patient_name": "", "age": "", "sex": "Male|Female|Other|",
  "chief_complaints": "complaints with durations, one per line",
  "past_history": "", "family_history": "", "allergy_transfusion": "", "obs_gyn": "",
  "personal": {{{habits}}},
  "vitals": {{{vitals}}},
  "general_signs": {{{signs}}},
  "cvs": "", "rs": "", "abdomen": "", "cns": "", "local_exam": "",
  "provisional_diagnosis": "",
  "transcript": "the full text of the page as you read it, line by line"
}}
Allowed values: personal habits "Yes"/"No" (sleep, bowel, bladder: "Normal"/"Altered");
general signs "Present" (written "+") / "Absent" (written "-" or "nil"); empty string when
the sign is not written at all. Example: "Pallor +, icterus -" gives
"pallor": "Present", "icterus": "Absent".
Vitals as written (e.g. temp "102", pulse "130", bp "120/80", spo2 "99").
{text_block}"""


def build_import_prompt(page_text: str) -> str:
    """Return the user prompt, embedding any text already extracted from a PDF."""
    habits = ", ".join(f'"{k}": ""' for k, _l, _v in PERSONAL_HABITS)
    vitals = ", ".join(f'"{k}": ""' for k, *_ in VITALS)
    signs = ", ".join(f'"{k}": ""' for k, _l in GENERAL_SIGNS)
    text_block = (f"\nTEXT EXTRACTED FROM THE DOCUMENT:\n{page_text.strip()[:12000]}"
                  if page_text.strip() else "")
    return IMPORT_USER_PROMPT.format(habits=habits, vitals=vitals, signs=signs,
                                     text_block=text_block)


@dataclass
class ImportedHistory:
    """Parsed result of a history import, ready for the doctor to review."""

    sheet: CaseSheet = field(default_factory=CaseSheet)
    patient_name: str = ""
    age: str = ""
    sex: str = ""
    transcript: str = ""

    def is_empty(self) -> bool:
        """True when nothing usable was read."""
        return self.sheet.is_empty() and not (self.patient_name or self.age or self.sex)

    def summary_lines(self) -> list[str]:
        """Readable ``Label: value`` lines for the review dialog."""
        lines: list[str] = []
        if self.patient_name:
            lines.append(f"Name (kept on this PC only): {self.patient_name}")
        if self.age or self.sex:
            lines.append(f"Age / Sex: {self.age or '—'} / {self.sex or '—'}")
        d = self.sheet.to_dict()
        for key in TEXT_FIELDS:
            if d.get(key):
                lines.append(f"{FIELD_LABELS[key]}: {d[key]}")
        if d["vitals"]:
            lines.append("Vitals: " + ", ".join(f"{k} {v}" for k, v in d["vitals"].items()))
        if d["general_signs"]:
            lines.append("General signs: " + ", ".join(
                f"{k} {v}" for k, v in d["general_signs"].items()))
        if d["personal"]:
            lines.append("Personal: " + ", ".join(f"{k} {v}" for k, v in d["personal"].items()))
        return lines


def _clean(value: Any, limit: int = MAX_FIELD_CHARS) -> str:
    """Coerce to a tidy string and drop lines that contain identifiers."""
    if value is None or isinstance(value, (dict, list)):
        if isinstance(value, list):
            value = "\n".join(str(v) for v in value if v is not None)
        else:
            return ""
    text = str(value).replace("\r", "").strip()
    if text.lower() in {"", "-", "—", "n/a", "na", "none", "nil", "not mentioned",
                        "not written", "illegible", "unknown", "null"}:
        return ""
    kept = [ln.rstrip() for ln in text.split("\n") if ln.strip() and not find_identifiers(ln)]
    return "\n".join(kept)[:limit].strip()


def extract_json(reply: str) -> dict[str, Any]:
    """Return the first JSON object in ``reply`` (tolerates ``` fences / stray text)."""
    reply = (reply or "").strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", reply, re.DOTALL)
    candidates = [fenced.group(1)] if fenced else []
    start, end = reply.find("{"), reply.rfind("}")
    if start != -1 and end > start:
        candidates.append(reply[start:end + 1])
    for cand in candidates:
        try:
            data = json.loads(cand)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    raise ValueError("The AI could not read the page into the case-sheet format. "
                     "Try a clearer, well-lit photo taken straight from above.")


def parse_import(reply: str) -> ImportedHistory:
    """Turn the model's JSON reply into an :class:`ImportedHistory`."""
    data = extract_json(reply)
    sheet = CaseSheet(**{k: _clean(data.get(k)) for k in TEXT_FIELDS})

    vitals_in = data.get("vitals") if isinstance(data.get("vitals"), dict) else {}
    sheet.vitals = {k: v for k, *_ in VITALS
                    if (v := _clean(vitals_in.get(k), 20)) and re.search(r"\d", v)}
    signs_in = data.get("general_signs") if isinstance(data.get("general_signs"), dict) else {}
    sheet.general_signs = {}
    for key, _label in GENERAL_SIGNS:
        val = _clean(signs_in.get(key), 20).capitalize()
        if val in ("Present", "Absent"):
            sheet.general_signs[key] = val
    habits_in = data.get("personal") if isinstance(data.get("personal"), dict) else {}
    sheet.personal = {}
    for key, _label, allowed in PERSONAL_HABITS:
        val = _clean(habits_in.get(key), 20).capitalize()
        if val in allowed[1:]:
            sheet.personal[key] = val

    name = _clean(data.get("patient_name"), 80)
    if name and (re.search(r"\d", name) or len(name.split()) > 5):
        name = ""  # a name never has digits; reject obvious misreads
    age = _clean(data.get("age"), 10)
    age_num = re.search(r"\d{1,3}", age)
    sex = _clean(data.get("sex"), 10).capitalize()
    sex = {"M": "Male", "F": "Female"}.get(sex, sex)
    return ImportedHistory(
        sheet=sheet, patient_name=name,
        age=age_num.group() if age_num and int(age_num.group()) <= 120 else "",
        sex=sex if sex in ("Male", "Female", "Other") else "",
        transcript=_clean(data.get("transcript"), 6000),
    )


def merge_into(current: CaseSheet, imported: CaseSheet) -> tuple[CaseSheet, list[str]]:
    """Combine an imported sheet with what the doctor already typed.

    Text fields: imported text is appended on a new line (nothing is overwritten).
    Vitals / signs / habits: filled only where still empty. Returns the merged
    sheet and the labels of the fields that changed.
    """
    merged = CaseSheet.from_dict(current.to_dict())
    changed: list[str] = []
    cur_d, imp_d = current.to_dict(), imported.to_dict()
    for key in TEXT_FIELDS:
        new = imp_d.get(key, "")
        if not new or new.lower() in (cur_d.get(key) or "").lower():
            continue
        old = cur_d.get(key, "")
        setattr(merged, key, f"{old}\n{new}" if old else new)
        changed.append(FIELD_LABELS[key])
    for attr, label in (("vitals", "Vitals"), ("general_signs", "General signs"),
                        ("personal", "Personal history")):
        target = dict(cur_d[attr])
        added = {k: v for k, v in imp_d[attr].items() if k not in target}
        if added:
            target.update(added)
            setattr(merged, attr, target)
            changed.append(label)
    return merged, changed
