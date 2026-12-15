"""Manually entered investigations: lab parameters, imaging and other reports.

Patients often bring reports on a mobile phone, so the doctor can type the key
values instead of attaching a file. Everything here is optional.

Reference ranges are *typical adult* ranges used only to flag values as
High/Low for the doctor and the model; individual laboratories differ, and the
prompt says so.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from src.core.case_sheet import parse_number

QUALITATIVE = "qual"
QUAL_VALUES: tuple[str, ...] = ("", "Negative", "Positive")


@dataclass(frozen=True)
class LabParam:
    """One laboratory parameter with a typical adult reference range."""

    key: str
    name: str
    unit: str
    low: float | None = None
    high: float | None = None
    low_f: float | None = None  # female-specific range, if different
    high_f: float | None = None

    @property
    def qualitative(self) -> bool:
        """True for Positive/Negative style tests."""
        return self.unit == QUALITATIVE

    def range_for(self, sex: str) -> tuple[float | None, float | None]:
        """Return ``(low, high)`` for ``sex`` (``"Female"`` uses the female range if set)."""
        if sex == "Female" and (self.low_f is not None or self.high_f is not None):
            return self.low_f, self.high_f
        return self.low, self.high

    def ref_text(self, sex: str = "") -> str:
        """Human-readable reference range."""
        if self.qualitative:
            return "Negative"
        low, high = self.range_for(sex)
        if low is not None and high is not None:
            return f"{low:g}–{high:g}"
        if high is not None:
            return f"< {high:g}"
        if low is not None:
            return f"> {low:g}"
        return ""


P = LabParam
LAB_PANELS: dict[str, tuple[LabParam, ...]] = {
    "CBC": (
        P("hb", "Hemoglobin (Hb)", "g/dL", 13.0, 17.0, 12.0, 15.5),
        P("wbc", "WBC / TLC", "/µL", 4000, 11000),
        P("rbc", "RBC count", "million/µL", 4.5, 5.9, 4.0, 5.2),
        P("platelets", "Platelets", "/µL", 150000, 410000),
        P("neutrophils", "Neutrophils", "%", 40, 75),
        P("lymphocytes", "Lymphocytes", "%", 20, 45),
        P("eosinophils", "Eosinophils", "%", 1, 6),
        P("monocytes", "Monocytes", "%", 2, 10),
        P("basophils", "Basophils", "%", 0, 2),
        P("pcv", "PCV / Hematocrit", "%", 40, 50, 36, 46),
        P("mcv", "MCV", "fL", 80, 100),
        P("mch", "MCH", "pg", 27, 32),
        P("mchc", "MCHC", "g/dL", 32, 36),
        P("rdw", "RDW-CV", "%", 11.5, 14.5),
    ),
    "Fever panel": (
        P("dengue_ns1", "Dengue NS1 antigen", QUALITATIVE),
        P("dengue_igm", "Dengue IgM", QUALITATIVE),
        P("malaria", "Malaria parasite (smear / rapid test)", QUALITATIVE),
        P("widal", "Widal (significant titre)", QUALITATIVE),
        P("typhidot", "Typhidot IgM", QUALITATIVE),
        P("lepto", "Leptospira IgM", QUALITATIVE),
        P("scrub", "Scrub typhus IgM", QUALITATIVE),
    ),
    "LFT": (
        P("tbil", "Total bilirubin", "mg/dL", 0.2, 1.2),
        P("dbil", "Direct bilirubin", "mg/dL", 0.0, 0.3),
        P("ast", "SGOT / AST", "U/L", 0, 40),
        P("alt", "SGPT / ALT", "U/L", 0, 41),
        P("alp", "Alkaline phosphatase", "U/L", 40, 129),
        P("albumin", "Albumin", "g/dL", 3.5, 5.2),
        P("tprotein", "Total protein", "g/dL", 6.0, 8.3),
    ),
    "RFT / KFT": (
        P("urea", "Blood urea", "mg/dL", 15, 45),
        P("creatinine", "Serum creatinine", "mg/dL", 0.7, 1.3, 0.5, 1.1),
        P("uric_acid", "Uric acid", "mg/dL", 3.5, 7.2, 2.6, 6.0),
    ),
    "Electrolytes": (
        P("na", "Sodium (Na)", "mmol/L", 135, 145),
        P("k", "Potassium (K)", "mmol/L", 3.5, 5.1),
        P("cl", "Chloride (Cl)", "mmol/L", 98, 107),
        P("ca", "Calcium", "mg/dL", 8.5, 10.5),
    ),
    "Blood sugar": (
        P("rbs", "Random blood sugar", "mg/dL", 70, 140),
        P("fbs", "Fasting blood sugar", "mg/dL", 70, 100),
        P("ppbs", "Post-prandial sugar", "mg/dL", 70, 140),
        P("hba1c", "HbA1c", "%", 4.0, 5.6),
    ),
    "Cardiac": (
        P("trop_i", "Troponin I (hs)", "ng/L", None, 26),
        P("ckmb", "CK-MB", "U/L", None, 25),
        P("ntprobnp", "NT-proBNP", "pg/mL", None, 125),
    ),
    "Inflammatory": (
        P("crp", "CRP", "mg/L", None, 5),
        P("esr", "ESR", "mm/hr", None, 20),
        P("pct", "Procalcitonin", "ng/mL", None, 0.5),
        P("ddimer", "D-dimer", "mg/L FEU", None, 0.5),
    ),
    "Urine routine": (
        P("u_pus", "Pus cells", "/hpf", 0, 5),
        P("u_rbc", "RBCs", "/hpf", 0, 2),
        P("u_albumin", "Albumin / protein", QUALITATIVE),
        P("u_sugar", "Sugar", QUALITATIVE),
        P("u_ketones", "Ketones", QUALITATIVE),
        P("u_nitrite", "Nitrite", QUALITATIVE),
    ),
    "Lipid profile": (
        P("tc", "Total cholesterol", "mg/dL", None, 200),
        P("tg", "Triglycerides", "mg/dL", None, 150),
        P("hdl", "HDL", "mg/dL", 40, None),
        P("ldl", "LDL", "mg/dL", None, 100),
    ),
    "Thyroid": (
        P("tsh", "TSH", "mIU/L", 0.4, 4.5),
        P("ft4", "Free T4", "ng/dL", 0.8, 1.8),
        P("ft3", "Free T3", "pg/mL", 2.3, 4.2),
    ),
    "ABG": (
        P("ph", "pH", "", 7.35, 7.45),
        P("pco2", "pCO₂", "mmHg", 35, 45),
        P("po2", "pO₂", "mmHg", 80, 100),
        P("hco3", "HCO₃⁻", "mmol/L", 22, 28),
        P("lactate", "Lactate", "mmol/L", 0.5, 2.2),
    ),
    "Coagulation": (
        P("pt", "PT", "s", 11, 13.5),
        P("inr", "INR", "", 0.8, 1.2),
        P("aptt", "aPTT", "s", 25, 35),
    ),
}
del P

IMAGING_MODALITIES: dict[str, tuple[str, ...]] = {
    "X-Ray": ("Chest PA", "Chest AP", "Abdomen erect", "KUB", "Cervical spine", "Lumbar spine",
              "PNS / Skull", "Knee", "Hip / Pelvis", "Other"),
    "USG": ("Whole abdomen", "Abdomen & pelvis", "KUB", "Pelvis (TAS/TVS)", "Obstetric",
            "Thyroid / Neck", "Scrotal", "Venous Doppler", "Arterial Doppler", "Other"),
    "CT Scan": ("Brain (plain)", "Brain (contrast)", "HRCT chest", "CT pulmonary angiogram",
                "Abdomen & pelvis", "KUB", "Spine", "Other"),
    "MRI": ("Brain", "Cervical spine", "Lumbar spine", "Knee", "Shoulder", "MRCP / Abdomen",
            "Pelvis", "Other"),
    "ECG / Echo / Other": ("ECG", "2D Echo", "TMT", "Holter", "PFT / Spirometry",
                           "Endoscopy", "Colonoscopy", "Other"),
}

FINDING_CHIPS: dict[str, tuple[str, ...]] = {
    "X-Ray": ("Normal study", "Consolidation", "Pleural effusion", "Cardiomegaly",
              "Hilar prominence", "Air-fluid levels", "Fracture", "Pneumothorax"),
    "USG": ("Normal study", "Fatty liver", "Hepatomegaly", "Splenomegaly", "Gall stones",
            "Renal calculus", "Hydronephrosis", "Free fluid", "Thickened bowel wall"),
    "CT Scan": ("Normal study", "Infarct", "Haemorrhage", "Mass lesion", "Ground-glass opacities",
                "Filling defect", "Calculus", "Collection / abscess"),
    "MRI": ("Normal study", "Disc bulge / herniation", "Cord compression", "Infarct",
            "Demyelination", "Ligament tear", "Mass lesion"),
    "ECG / Echo / Other": ("Normal sinus rhythm", "Sinus tachycardia", "ST elevation",
                           "ST depression", "T-wave inversion", "Atrial fibrillation",
                           "LVEF reduced", "RWMA", "Normal study"),
}


def find_param(panel: str, key: str) -> LabParam | None:
    """Look up a catalog parameter."""
    return next((p for p in LAB_PANELS.get(panel, ()) if p.key == key), None)


def lab_flag(param: LabParam | None, value: str, sex: str = "") -> str:
    """Return ``"High"``, ``"Low"``, ``"Positive"`` or ``""`` for an entered value."""
    value = str(value or "").strip()
    if not value or param is None:
        return ""
    if param.qualitative:
        lowered = value.lower()
        return "Positive" if lowered.startswith(("pos", "+", "reactive", "detected")) else ""
    low, high = param.range_for(sex)
    span = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)\s*(/hpf)?\s*", value)
    if span:  # a range such as "3-8 /hpf": flag on the end that is out of range
        lo_v, hi_v = float(span.group(1)), float(span.group(2))
        if high is not None and hi_v > high:
            return "High"
        if low is not None and lo_v < low:
            return "Low"
        return ""
    number = parse_number(value)
    if number is None:
        return ""
    if low is not None and number < low:
        return "Low"
    if high is not None and number > high:
        return "High"
    return ""


@dataclass
class LabResult:
    """One entered lab value (catalog or custom)."""

    panel: str
    key: str
    name: str
    value: str
    unit: str = ""
    ref: str = ""
    flag: str = ""


@dataclass
class ImagingReport:
    """An imaging / other report typed in by the doctor."""

    modality: str
    studies: list[str] = field(default_factory=list)
    findings: str = ""
    impression: str = ""

    def is_empty(self) -> bool:
        """True if nothing was entered."""
        return not (self.studies or self.findings.strip() or self.impression.strip())


@dataclass
class Investigations:
    """All manually entered Step 2 investigations."""

    labs: list[LabResult] = field(default_factory=list)
    imaging: list[ImagingReport] = field(default_factory=list)

    @classmethod
    def build(
        cls,
        lab_values: dict[str, dict[str, str]],
        custom_labs: list[dict[str, str]],
        imaging: dict[str, dict[str, Any]],
        sex: str = "",
    ) -> Investigations:
        """Create from raw form values, computing reference ranges and flags.

        Args:
            lab_values: ``{panel: {param_key: value}}`` from the catalog grid.
            custom_labs: ``[{"name", "value", "unit"}]`` free rows.
            imaging: ``{modality: {"studies": [...], "findings": str, "impression": str}}``.
            sex: Patient sex for sex-specific ranges.
        """
        labs: list[LabResult] = []
        for panel, values in lab_values.items():
            for key, value in values.items():
                param = find_param(panel, key)
                if param is None or not str(value).strip():
                    continue
                labs.append(LabResult(panel, key, param.name, str(value).strip(),
                                      "" if param.qualitative else param.unit,
                                      param.ref_text(sex), lab_flag(param, value, sex)))
        for row in custom_labs:
            name, value = str(row.get("name", "")).strip(), str(row.get("value", "")).strip()
            if name and value:
                labs.append(LabResult("Other", "custom", name, value,
                                      str(row.get("unit", "")).strip()))
        reports = []
        for modality, data in imaging.items():
            rep = ImagingReport(modality, list(data.get("studies") or []),
                                str(data.get("findings") or "").strip(),
                                str(data.get("impression") or "").strip())
            if not rep.is_empty():
                reports.append(rep)
        return cls(labs, reports)

    def is_empty(self) -> bool:
        """True if nothing was entered."""
        return not self.labs and not self.imaging

    def to_dict(self) -> dict[str, Any]:
        """JSON-safe representation for SQLite."""
        return {"labs": [asdict(r) for r in self.labs],
                "imaging": [asdict(r) for r in self.imaging]}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Investigations:
        """Rebuild from :meth:`to_dict` output (tolerant of bad data)."""
        data = data or {}
        labs = []
        for r in data.get("labs") or []:
            try:
                labs.append(LabResult(**{k: str(v) for k, v in r.items()
                                         if k in LabResult.__dataclass_fields__}))
            except TypeError:
                continue
        imaging = []
        for r in data.get("imaging") or []:
            try:
                imaging.append(ImagingReport(str(r.get("modality", "")),
                                             [str(s) for s in r.get("studies") or []],
                                             str(r.get("findings", "")),
                                             str(r.get("impression", ""))))
            except (TypeError, AttributeError):
                continue
        return cls(labs, imaging)

    def lab_values(self) -> dict[str, dict[str, str]]:
        """Catalog values as ``{panel: {key: value}}`` (for reloading the form)."""
        out: dict[str, dict[str, str]] = {}
        for r in self.labs:
            if r.key != "custom":
                out.setdefault(r.panel, {})[r.key] = r.value
        return out

    def custom_labs(self) -> list[dict[str, str]]:
        """Custom rows as ``[{"name", "value", "unit"}]``."""
        return [{"name": r.name, "value": r.value, "unit": r.unit}
                for r in self.labs if r.key == "custom"]

    def to_prompt_text(self) -> str:
        """Readable block for the AI prompt, abnormal values flagged."""
        lines: list[str] = []
        if self.labs:
            lines.append("LAB VALUES (typed by the doctor or read from the attached reports — "
                         "the latest value of each test; see SERIAL LAB VALUES below for "
                         "dates; reference = typical adult range, local lab ranges may "
                         "differ):")
            panel = None
            for r in self.labs:
                if r.panel != panel:
                    panel = r.panel
                    lines.append(f"[{panel}]")
                ref = f" (ref {r.ref})" if r.ref else ""
                flag = f" [{r.flag.upper()}]" if r.flag else ""
                unit = f" {r.unit}" if r.unit else ""
                lines.append(f"- {r.name}: {r.value}{unit}{ref}{flag}")
        for rep in self.imaging:
            head = rep.modality + (f" — {', '.join(rep.studies)}" if rep.studies else "")
            lines.append(f"{head}:")
            if rep.findings:
                lines.append(f"  Findings: {rep.findings}")
            if rep.impression:
                lines.append(f"  Impression: {rep.impression}")
        return "\n".join(lines)

    def phrases(self) -> dict[str, str]:
        """Free-text fields for the autocomplete phrase library."""
        out: dict[str, str] = {}
        for rep in self.imaging:
            if rep.findings:
                out[f"findings:{rep.modality}"] = rep.findings
            if rep.impression:
                out["impression"] = (out.get("impression", "") + "\n" + rep.impression).strip()
        return out
