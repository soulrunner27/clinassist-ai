"""Bedside early-warning scores computed from the case-sheet vitals.

* NEWS2 — Royal College of Physicians National Early Warning Score 2 (SpO2 scale 1).
* qSOFA — Sepsis-3 quick SOFA (RR ≥ 22, SBP ≤ 100, altered mentation).

Patient-safety rule (ECC healthcare-cdss-patterns): a missing parameter must never
produce a falsely reassuring score. With missing data the result is reported as a
LOWER BOUND ("≥ n, incomplete") together with the missing parameters.

Pure functions, no side effects. These scores support, never replace, clinical judgement.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.core.case_sheet import parse_bp, parse_number

AVPU_VALUES: tuple[str, ...] = ("—", "Alert", "New confusion", "Voice", "Pain", "Unresponsive")
O2_VALUES: tuple[str, ...] = ("—", "Room air", "On oxygen")

NEWS2_PARAMS: tuple[str, ...] = ("Resp. rate", "SpO₂", "Air/oxygen", "Systolic BP", "Pulse",
                                 "Consciousness", "Temperature")


def _band(value: float, bands: tuple[tuple[float, int], ...], top: int) -> int:
    """Return the points of the first band whose upper limit ``value`` does not exceed."""
    for upper, points in bands:
        if value <= upper:
            return points
    return top


def temp_celsius(raw: str) -> float | None:
    """Parse a temperature; values above 45 are taken as °F and converted to °C."""
    value = parse_number(raw)
    if value is None:
        return None
    return round((value - 32) * 5 / 9, 1) if value > 45 else value


@dataclass
class News2Result:
    """NEWS2 total, per-parameter points and escalation band."""

    total: int
    components: dict[str, int] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        """True when all seven parameters were available."""
        return not self.missing

    @property
    def red_flag(self) -> bool:
        """True when any single parameter scores 3."""
        return any(p == 3 for p in self.components.values())

    @property
    def risk(self) -> str:
        """RCP clinical-risk band: Low, Low-medium, Medium or High."""
        if self.total >= 7:
            return "High"
        if self.total >= 5:
            return "Medium"
        if self.red_flag:
            return "Low-medium"
        return "Low"

    @property
    def response(self) -> str:
        """RCP-recommended clinical response for the band."""
        return {
            "High": "Emergency assessment by a clinical team with critical-care skills; "
                    "continuous monitoring",
            "Medium": "Urgent review by a clinician competent in acute illness; at least "
                      "hourly observations",
            "Low-medium": "Urgent clinician review (single parameter scoring 3)",
            "Low": "Routine monitoring; clinical assessment if score is 1–4",
        }[self.risk]

    def summary(self) -> str:
        """One-line summary, e.g. ``NEWS2 7 — High risk`` or ``NEWS2 ≥ 4 (incomplete …)``."""
        if not self.components:
            return "NEWS2 not calculable (no vitals)"
        if self.complete:
            return f"NEWS2 {self.total} — {self.risk} risk"
        return (f"NEWS2 ≥ {self.total} (incomplete — missing: {', '.join(self.missing)}); "
                f"{self.risk} risk or higher")


def news2(vitals: dict[str, str]) -> News2Result:
    """Compute NEWS2 (SpO2 scale 1) from case-sheet vitals.

    Keys used: ``rr``, ``spo2``, ``o2`` ("Room air"/"On oxygen"), ``bp`` ("120/80"),
    ``pulse``, ``avpu`` (see :data:`AVPU_VALUES`) and ``temp`` (°F or °C).
    """
    comps: dict[str, int] = {}
    missing: list[str] = []

    rr = parse_number(vitals.get("rr", ""))
    if rr is None:
        missing.append("Resp. rate")
    else:  # ≤8:3 | 9–11:1 | 12–20:0 | 21–24:2 | ≥25:3
        comps["Resp. rate"] = _band(rr, ((8, 3), (11, 1), (20, 0), (24, 2)), 3)

    spo2 = parse_number(vitals.get("spo2", ""))
    if spo2 is None:
        missing.append("SpO₂")
    else:  # ≤91:3 | 92–93:2 | 94–95:1 | ≥96:0
        comps["SpO₂"] = _band(spo2, ((91, 3), (93, 2), (95, 1)), 0)

    o2 = vitals.get("o2", "")
    if o2 not in O2_VALUES[1:]:
        missing.append("Air/oxygen")
    else:
        comps["Air/oxygen"] = 2 if o2 == "On oxygen" else 0

    bp = parse_bp(vitals.get("bp", ""))
    if bp is None:
        missing.append("Systolic BP")
    else:  # ≤90:3 | 91–100:2 | 101–110:1 | 111–219:0 | ≥220:3
        comps["Systolic BP"] = _band(bp[0], ((90, 3), (100, 2), (110, 1), (219, 0)), 3)

    pulse = parse_number(vitals.get("pulse", ""))
    if pulse is None:
        missing.append("Pulse")
    else:  # ≤40:3 | 41–50:1 | 51–90:0 | 91–110:1 | 111–130:2 | ≥131:3
        comps["Pulse"] = _band(pulse, ((40, 3), (50, 1), (90, 0), (110, 1), (130, 2)), 3)

    avpu = vitals.get("avpu", "")
    if avpu not in AVPU_VALUES[1:]:
        missing.append("Consciousness")
    else:
        comps["Consciousness"] = 0 if avpu == "Alert" else 3

    temp = temp_celsius(vitals.get("temp", ""))
    if temp is None:
        missing.append("Temperature")
    else:  # ≤35.0:3 | 35.1–36.0:1 | 36.1–38.0:0 | 38.1–39.0:1 | ≥39.1:2
        comps["Temperature"] = _band(temp, ((35.0, 3), (36.0, 1), (38.0, 0), (39.0, 1)), 2)

    return News2Result(sum(comps.values()), comps, missing)


@dataclass
class QsofaResult:
    """qSOFA criteria met (0–3) and which inputs were missing."""

    score: int
    criteria: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    @property
    def positive(self) -> bool:
        """qSOFA ≥ 2: higher risk of poor outcome if infection is suspected."""
        return self.score >= 2

    def summary(self) -> str:
        """One-line summary for the doctor and the prompt."""
        if len(self.missing) == 3:
            return "qSOFA not calculable"
        met = f" ({', '.join(self.criteria)})" if self.criteria else ""
        text = f"qSOFA {self.score}/3{met}"
        if self.missing:
            text = f"qSOFA ≥ {self.score}/3{met} (missing: {', '.join(self.missing)})"
        if self.positive:
            text += " — POSITIVE: high risk if infection suspected"
        return text


def qsofa(vitals: dict[str, str]) -> QsofaResult:
    """Compute qSOFA from case-sheet vitals (RR ≥ 22, SBP ≤ 100, altered mentation)."""
    criteria: list[str] = []
    missing: list[str] = []
    rr = parse_number(vitals.get("rr", ""))
    if rr is None:
        missing.append("RR")
    elif rr >= 22:
        criteria.append("RR ≥ 22")
    bp = parse_bp(vitals.get("bp", ""))
    if bp is None:
        missing.append("BP")
    elif bp[0] <= 100:
        criteria.append("SBP ≤ 100")
    avpu = vitals.get("avpu", "")
    if avpu not in AVPU_VALUES[1:]:
        missing.append("mentation")
    elif avpu != "Alert":
        criteria.append("altered mentation")
    return QsofaResult(len(criteria), criteria, missing)


def early_warning_text(vitals: dict[str, str]) -> str:
    """Prompt/display line, or ``""`` when no relevant vitals were entered."""
    n, q = news2(vitals), qsofa(vitals)
    if not n.components:
        return ""
    parts = [n.summary()]
    if len(q.missing) < 3:
        parts.append(q.summary())
    return "; ".join(parts)
