"""Structured "History and Clinical Examination" case sheet (sections 1–10).

Mirrors the paper case sheet used in Indian hospitals: chief complaints, past,
family, personal, allergy and obstetric history, general examination with
vitals, systemic and local examination, and provisional diagnosis.

Nothing is compulsory. Empty sections are simply left out of the AI prompt.
Doctor / patient names are deliberately NOT part of the sheet (data minimisation).
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field, fields
from typing import Any

# --------------------------------------------------------------------- catalogs
# (key, label, unit, (low, high) typical adult range or None)
VITALS: tuple[tuple[str, str, str, tuple[float, float] | None], ...] = (
    ("temp", "Temp", "°F", (97.0, 99.5)),
    ("pulse", "Pulse", "/min", (60, 100)),
    ("bp", "B.P.", "mm Hg", None),  # "120/80" — parsed separately
    ("rr", "R.R.", "/min", (12, 20)),
    ("spo2", "SpO₂", "%", (95, 100)),
    ("rbs", "RBS", "mg/dL", (70, 140)),
    ("weight", "Weight", "kg", None),
)
BP_SYSTOLIC = (90, 140)
BP_DIASTOLIC = (60, 90)

GENERAL_SIGNS: tuple[tuple[str, str], ...] = (
    ("pallor", "Pallor"), ("icterus", "Icterus"), ("cyanosis", "Cyanosis"),
    ("clubbing", "Clubbing"), ("oedema", "Oedema"), ("lymph_nodes", "L.N."),
    ("jvp", "JVP raised"), ("skin_rash", "Skin / Rash"),
)
SIGN_VALUES: tuple[str, ...] = ("—", "Absent", "Present")

PERSONAL_HABITS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("tobacco", "Tobacco", ("—", "No", "Yes")),
    ("smoking", "Smoking", ("—", "No", "Yes")),
    ("alcohol", "Alcohol", ("—", "No", "Yes")),
    ("sleep", "Sleep", ("—", "Normal", "Altered")),
    ("bowel", "Bowel", ("—", "Normal", "Altered")),
    ("bladder", "Bladder", ("—", "Normal", "Altered")),
)

SYSTEMS: tuple[tuple[str, str], ...] = (
    ("cvs", "C.V.S."), ("rs", "R.S."), ("abdomen", "A.S. (P/A)"), ("cns", "C.N.S."),
)
SYSTEM_NORMALS: dict[str, str] = {
    "cvs": "S1 S2 heard, no murmur",
    "rs": "Bilateral air entry equal, clear, no added sounds",
    "abdomen": "Soft, non-tender, no organomegaly, bowel sounds present",
    "cns": "Conscious, oriented, no focal neurological deficit",
}

# One-click typing savers
COMMON_COMPLAINTS: tuple[str, ...] = (
    "Fever", "Fever with chills & rigors", "Cough", "Breathlessness", "Chest pain",
    "Headache", "Vomiting", "Loose stools", "Abdominal pain", "Body ache", "Weakness",
    "Giddiness", "Burning micturition", "Sore throat", "Palpitations", "Swelling of feet",
)
DURATIONS: tuple[str, ...] = (
    "since yesterday", "× 1 day", "× 2 days", "× 3 days", "× 5 days", "× 1 week",
    "× 2 weeks", "× 1 month",
)
COMORBIDITIES: tuple[str, ...] = (
    "HTN", "DM", "IHD", "Asthma / COPD", "Hypothyroidism", "CKD", "TB (past)",
    "Epilepsy", "No known comorbidities",
)

_TEXT_FIELDS: tuple[str, ...] = (
    "chief_complaints", "past_history", "family_history", "allergy_transfusion", "obs_gyn",
    "cvs", "rs", "abdomen", "cns", "local_exam", "exam_notes", "provisional_diagnosis",
)

# Fields whose phrases are learned for autocomplete
PHRASE_FIELDS: tuple[str, ...] = (
    "chief_complaints", "past_history", "family_history", "allergy_transfusion", "obs_gyn",
    "cvs", "rs", "abdomen", "cns", "local_exam", "provisional_diagnosis",
)


# --------------------------------------------------------------------- helpers
def parse_number(text: str) -> float | None:
    """Parse a doctor-typed number: ``"11,200"``, ``"1.5 lakh"``, ``"102'"`` → float."""
    if text is None:
        return None
    s = str(text).strip().lower().replace(",", "")
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    value = float(m.group())
    if "lakh" in s or "lac" in s:
        value *= 100_000
    return value


def parse_bp(text: str) -> tuple[float, float] | None:
    """Parse ``"120/80"`` (or ``"120 80"``) into ``(systolic, diastolic)``."""
    m = re.search(r"(\d{2,3})\s*[/\\\s-]\s*(\d{2,3})", str(text or ""))
    return (float(m.group(1)), float(m.group(2))) if m else None


def _flag(value: float, rng: tuple[float, float]) -> str:
    low, high = rng
    if value < low:
        return "Low"
    if value > high:
        return "High"
    return ""


def vital_flag(key: str, raw: str) -> str:
    """Return ``"High"``, ``"Low"`` or ``""`` for a vital sign entry."""
    if not str(raw or "").strip():
        return ""
    if key == "bp":
        bp = parse_bp(raw)
        if not bp:
            return ""
        sys_f, dia_f = _flag(bp[0], BP_SYSTOLIC), _flag(bp[1], BP_DIASTOLIC)
        return "High" if "High" in (sys_f, dia_f) else ("Low" if "Low" in (sys_f, dia_f) else "")
    spec = next((v for v in VITALS if v[0] == key), None)
    value = parse_number(raw)
    if spec is None or spec[3] is None or value is None:
        return ""
    if key == "temp" and value < 45:  # entered in °C
        value = value * 9 / 5 + 32
    return _flag(value, spec[3])


# --------------------------------------------------------------------- model
@dataclass
class CaseSheet:
    """History and clinical examination for one patient encounter."""

    chief_complaints: str = ""
    past_history: str = ""
    family_history: str = ""
    personal: dict[str, str] = field(default_factory=dict)
    allergy_transfusion: str = ""
    obs_gyn: str = ""
    vitals: dict[str, str] = field(default_factory=dict)
    general_signs: dict[str, str] = field(default_factory=dict)
    cvs: str = ""
    rs: str = ""
    abdomen: str = ""
    cns: str = ""
    local_exam: str = ""
    exam_notes: str = ""  # free-text examination (legacy / harness input)
    provisional_diagnosis: str = ""

    # ---------------------------------------------------------- serialisation
    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict with empty values removed."""
        d = asdict(self)
        d["personal"] = {k: v for k, v in self.personal.items() if v and v != "—"}
        d["vitals"] = {k: str(v).strip() for k, v in self.vitals.items()
                       if str(v).strip() and str(v).strip() != "—"}
        d["general_signs"] = {k: v for k, v in self.general_signs.items() if v and v != "—"}
        return {k: (v.strip() if isinstance(v, str) else v) for k, v in d.items()}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> CaseSheet:
        """Build from a dict, ignoring unknown keys and wrong types."""
        data = data or {}
        known = {f.name for f in fields(cls)}
        clean: dict[str, Any] = {}
        for k, v in data.items():
            if k not in known:
                continue
            if k in ("personal", "vitals", "general_signs"):
                clean[k] = {str(a): str(b) for a, b in (v or {}).items()} if isinstance(
                    v, dict) else {}
            else:
                clean[k] = "" if v is None else str(v)
        return cls(**clean)

    # ---------------------------------------------------------- queries
    def is_empty(self) -> bool:
        """True if the doctor entered nothing at all."""
        d = self.to_dict()
        return not any(d[k] for k in _TEXT_FIELDS) and not (
            d["personal"] or d["vitals"] or d["general_signs"])

    def vital_flags(self) -> dict[str, str]:
        """Return ``{vital_key: "High"|"Low"}`` for abnormal vitals."""
        flags = {k: vital_flag(k, v) for k, v in self.vitals.items()}
        return {k: f for k, f in flags.items() if f}

    def phrases(self) -> dict[str, str]:
        """Return the free-text fields used to learn autocomplete phrases."""
        d = self.to_dict()
        return {k: d[k] for k in PHRASE_FIELDS if d.get(k)}

    # ---------------------------------------------------------- rendering
    def history_text(self) -> str:
        """Sections 1–6 as compact text (stored in ``step1_records.symptoms``)."""
        d = self.to_dict()
        parts = []
        if d["chief_complaints"]:
            parts.append(f"Chief complaints: {d['chief_complaints']}")
        if d["past_history"]:
            parts.append(f"Past history: {d['past_history']}")
        if d["family_history"]:
            parts.append(f"Family history: {d['family_history']}")
        if d["personal"]:
            habits = ", ".join(f"{label}: {d['personal'][k]}"
                               for k, label, _ in PERSONAL_HABITS if k in d["personal"])
            parts.append(f"Personal history: {habits}")
        if d["allergy_transfusion"]:
            parts.append(f"Drug allergy / blood transfusion: {d['allergy_transfusion']}")
        if d["obs_gyn"]:
            parts.append(f"Obstetric & gynaecological history: {d['obs_gyn']}")
        return "\n".join(parts)

    def vitals_text(self) -> str:
        """Vitals line with abnormal values flagged, e.g. ``Pulse 130 /min [HIGH]``."""
        d = self.to_dict()["vitals"]
        items = []
        for key, label, unit, _ in VITALS:
            if key in d:
                flag = vital_flag(key, d[key])
                items.append(f"{label} {d[key]} {unit}" + (f" [{flag.upper()}]" if flag else ""))
        if d.get("o2") and d["o2"] != "—":
            items.append(d["o2"])
        if d.get("avpu") and d["avpu"] != "—":
            items.append(f"Consciousness (AVPU): {d['avpu']}"
                         + ("" if d["avpu"] == "Alert" else " [ABNORMAL]"))
        return ", ".join(items)

    def early_warning_text(self) -> str:
        """Auto-calculated NEWS2 / qSOFA line, or ``""`` if vitals are absent."""
        from src.core.scores import early_warning_text  # local import: scores uses this module

        return early_warning_text(self.to_dict()["vitals"])

    def exam_text(self) -> str:
        """Sections 7–9 as compact text (stored in ``step1_records.exam_findings``)."""
        d = self.to_dict()
        parts = []
        if d["vitals"]:
            parts.append(f"Vitals: {self.vitals_text()}")
            ews = self.early_warning_text()
            if ews:
                parts.append(f"Early warning scores (auto-calculated): {ews}")
        if d["general_signs"]:
            present = [lbl for k, lbl in GENERAL_SIGNS if d["general_signs"].get(k) == "Present"]
            absent = [lbl for k, lbl in GENERAL_SIGNS if d["general_signs"].get(k) == "Absent"]
            g = []
            if present:
                g.append("PRESENT: " + ", ".join(present))
            if absent:
                g.append("absent: " + ", ".join(absent))
            parts.append("General examination — " + "; ".join(g))
        for key, label in SYSTEMS:
            if d[key]:
                parts.append(f"{label}: {d[key]}")
        if d["local_exam"]:
            parts.append(f"Local examination: {d['local_exam']}")
        if d["exam_notes"]:
            parts.append(f"Examination notes: {d['exam_notes']}")
        return "\n".join(parts)

    def to_prompt_text(self) -> str:
        """Full case sheet for the AI prompt; only filled sections appear."""
        hist, exam = self.history_text(), self.exam_text()
        blocks = []
        if hist:
            blocks.append("HISTORY:\n" + hist)
        if exam:
            blocks.append("EXAMINATION:\n" + exam)
        return "\n\n".join(blocks) or "No history or examination recorded."

    @classmethod
    def from_legacy(cls, symptoms: str, exam_findings: str, probable_diagnosis: str) -> CaseSheet:
        """Wrap the original free-text Step 1 fields as a case sheet."""
        return cls(chief_complaints=symptoms or "", exam_notes=exam_findings or "",
                   provisional_diagnosis=probable_diagnosis or "")
