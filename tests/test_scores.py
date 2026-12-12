"""NEWS2 (RCP) and qSOFA (Sepsis-3) — patient-safety tests: every band boundary is checked."""

from __future__ import annotations

import pytest

from src.core.case_sheet import CaseSheet
from src.core.scores import early_warning_text, news2, qsofa, temp_celsius

NORMAL = {"rr": "16", "spo2": "98", "o2": "Room air", "bp": "120/80", "pulse": "72",
          "avpu": "Alert", "temp": "37.0"}


def points(param: str, key: str, value: str) -> int:
    return news2(NORMAL | {key: value}).components[param]


@pytest.mark.parametrize(("value", "expected"), [
    ("8", 3), ("9", 1), ("11", 1), ("12", 0), ("20", 0), ("21", 2), ("24", 2), ("25", 3)])
def test_resp_rate_bands(value: str, expected: int) -> None:
    assert points("Resp. rate", "rr", value) == expected


@pytest.mark.parametrize(("value", "expected"), [
    ("91", 3), ("92", 2), ("93", 2), ("94", 1), ("95", 1), ("96", 0), ("100", 0)])
def test_spo2_scale1_bands(value: str, expected: int) -> None:
    assert points("SpO₂", "spo2", value) == expected


@pytest.mark.parametrize(("value", "expected"), [
    ("90/60", 3), ("91/60", 2), ("100/60", 2), ("101/60", 1), ("110/70", 1), ("111/70", 0),
    ("219/100", 0), ("220/110", 3)])
def test_systolic_bands(value: str, expected: int) -> None:
    assert points("Systolic BP", "bp", value) == expected


@pytest.mark.parametrize(("value", "expected"), [
    ("40", 3), ("41", 1), ("50", 1), ("51", 0), ("90", 0), ("91", 1), ("110", 1), ("111", 2),
    ("130", 2), ("131", 3)])
def test_pulse_bands(value: str, expected: int) -> None:
    assert points("Pulse", "pulse", value) == expected


@pytest.mark.parametrize(("value", "expected"), [
    ("35.0", 3), ("35.1", 1), ("36.0", 1), ("36.1", 0), ("38.0", 0), ("38.1", 1), ("39.0", 1),
    ("39.1", 2), ("102", 1), ("103", 2), ("98.6", 0), ("95", 3)])  # °F converted
def test_temperature_bands(value: str, expected: int) -> None:
    assert points("Temperature", "temp", value) == expected


def test_oxygen_and_consciousness() -> None:
    assert points("Air/oxygen", "o2", "On oxygen") == 2
    for state in ("New confusion", "Voice", "Pain", "Unresponsive"):
        assert points("Consciousness", "avpu", state) == 3
    assert points("Consciousness", "avpu", "Alert") == 0


def test_risk_bands_and_worked_example() -> None:
    normal = news2(NORMAL)
    assert normal.total == 0 and normal.complete and normal.risk == "Low"
    # ECC healthcare-cdss-patterns example: 13 → High
    ex = news2({"rr": "24", "spo2": "93", "o2": "On oxygen", "temp": "38.5", "bp": "100/60",
                "pulse": "110", "avpu": "Voice"})
    assert ex.total == 13 and ex.risk == "High" and "Emergency" in ex.response
    assert news2(NORMAL | {"pulse": "131"}).risk == "Low-medium"  # single red parameter
    assert news2(NORMAL | {"rr": "22", "spo2": "93", "temp": "38.5"}).risk == "Medium"  # 5
    assert news2(NORMAL | {"rr": "22", "spo2": "93", "pulse": "115"}).risk == "Medium"  # 6


def test_missing_data_is_a_lower_bound_not_reassurance() -> None:
    res = news2({"pulse": "130", "temp": "102"})
    assert not res.complete and res.total == 3  # pulse 2 + temp 38.9 °C 1
    assert set(res.missing) == {"Resp. rate", "SpO₂", "Air/oxygen", "Systolic BP",
                                "Consciousness"}
    assert res.summary().startswith("NEWS2 ≥ 3 (incomplete")
    assert news2({}).summary() == "NEWS2 not calculable (no vitals)"
    assert news2({"pulse": "abc"}).missing  # unparseable = missing, never 0 points


def test_qsofa() -> None:
    assert qsofa(NORMAL).score == 0
    pos = qsofa({"rr": "24", "bp": "96/60", "avpu": "New confusion"})
    assert pos.score == 3 and pos.positive and "POSITIVE" in pos.summary()
    part = qsofa({"rr": "24"})
    assert part.score == 1 and part.missing == ["BP", "mentation"]
    assert part.summary().startswith("qSOFA ≥ 1/3")
    assert qsofa({}).summary() == "qSOFA not calculable"


def test_scores_reach_the_prompt() -> None:
    sheet = CaseSheet(vitals={"temp": "102", "pulse": "130", "bp": "120/80", "spo2": "99",
                              "rr": "24", "avpu": "Alert", "o2": "Room air"})
    text = sheet.to_prompt_text()
    assert "Consciousness (AVPU): Alert" in text and "Room air" in text
    assert "Early warning scores (auto-calculated): NEWS2 5 — Medium risk" in text  # 1+2+2
    assert "qSOFA 1/3 (RR ≥ 22)" in text
    assert early_warning_text({}) == ""
    assert temp_celsius("102") == 38.9 and temp_celsius("x") is None
