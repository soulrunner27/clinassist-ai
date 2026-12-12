"""Structured case sheet, manual investigations, phrase autocomplete and DB v2 (synthetic data)."""

from __future__ import annotations

import json
import queue
import sqlite3
from pathlib import Path

import pytest

from src.ai.prompts import Step1Input, build_step1_prompts, combine_evidence
from src.core.case_sheet import CaseSheet, parse_bp, parse_number, vital_flag
from src.core.controller import AppController
from src.core.investigations import Investigations, find_param, lab_flag
from src.core.phrase_index import PhraseIndex, current_fragment, split_phrases
from src.core.worker import EventType, WorkerEvent
from src.db.case_repository import CaseRepository
from src.db.database import _MIGRATIONS, SCHEMA_VERSION, Database
from tests.test_controller import FakeEngine, drain


def make_sheet() -> CaseSheet:
    return CaseSheet(
        chief_complaints="Fever with chills & rigors since yesterday\nBody ache × 2 days",
        past_history="HTN",
        personal={"smoking": "No", "alcohol": "—"},
        vitals={"temp": "102", "pulse": "130", "bp": "120/80", "spo2": "99", "rr": ""},
        general_signs={"pallor": "Absent", "icterus": "Present", "cyanosis": "—"},
        cvs="S1 S2 heard", rs="Clear", provisional_diagnosis="Acute febrile illness",
    )


# ------------------------------------------------------------------ case sheet
def test_number_and_bp_parsing() -> None:
    assert parse_number("11,200") == 11200
    assert parse_number("1.5 lakh") == 150000
    assert parse_number("102'") == 102
    assert parse_number("abc") is None
    assert parse_bp("120/80") == (120, 80) and parse_bp("90 60") == (90, 60)
    assert parse_bp("120") is None


def test_vital_flags() -> None:
    assert vital_flag("temp", "102") == "High"
    assert vital_flag("temp", "38.9") == "High"  # °C converted
    assert vital_flag("pulse", "130") == "High" and vital_flag("pulse", "72") == ""
    assert vital_flag("spo2", "88") == "Low"
    assert vital_flag("bp", "160/100") == "High" and vital_flag("bp", "80/50") == "Low"
    assert vital_flag("bp", "120/80") == "" and vital_flag("weight", "70") == ""
    assert vital_flag("pulse", "") == ""


def test_case_sheet_rendering_omits_empty_sections() -> None:
    sheet = make_sheet()
    d = sheet.to_dict()
    assert "rr" not in d["vitals"] and "alcohol" not in d["personal"]
    assert "cyanosis" not in d["general_signs"]
    text = sheet.to_prompt_text()
    assert "Chief complaints: Fever with chills" in text
    assert "Temp 102 °F [HIGH]" in text and "Pulse 130 /min [HIGH]" in text
    assert "B.P. 120/80 mm Hg," in text  # normal value: no flag
    assert "PRESENT: Icterus" in text and "absent: Pallor" in text
    assert "Family history" not in text and "Local examination" not in text
    assert sheet.vital_flags() == {"temp": "High", "pulse": "High"}
    assert not sheet.is_empty() and CaseSheet().is_empty()
    assert CaseSheet().to_prompt_text() == "No history or examination recorded."


def test_case_sheet_roundtrip_and_tolerance() -> None:
    sheet = make_sheet()
    again = CaseSheet.from_dict(json.loads(json.dumps(sheet.to_dict())))
    assert again.to_dict() == sheet.to_dict()
    weird = CaseSheet.from_dict({"cvs": None, "vitals": "bad", "unknown": 1, "rs": 5})
    assert weird.cvs == "" and weird.vitals == {} and weird.rs == "5"
    legacy = CaseSheet.from_legacy("Cough", "Crepts", "Pneumonia")
    assert legacy.chief_complaints == "Cough" and legacy.exam_notes == "Crepts"
    assert set(make_sheet().phrases()) == {"chief_complaints", "past_history", "cvs", "rs",
                                           "provisional_diagnosis"}


def test_step1_prompt_from_case_sheet_and_nothing_compulsory() -> None:
    sheet = make_sheet()
    _, user = build_step1_prompts(Step1Input(34, "Male", case_sheet_text=sheet.to_prompt_text(),
                                             probable_diagnosis="Acute febrile illness"))
    assert "HISTORY:" in user and "EXAMINATION:" in user and "[HIGH]" in user
    assert "outside typical adult reference ranges" in user
    assert "challenge this critically" in user
    # only vitals, no complaints: still allowed
    only_vitals = CaseSheet(vitals={"pulse": "130"})
    build_step1_prompts(Step1Input(None, "", case_sheet_text=only_vitals.to_prompt_text()))
    with pytest.raises(ValueError, match="at least one finding"):
        build_step1_prompts(Step1Input(None, ""))


# ------------------------------------------------------------------ investigations
def test_lab_flags_and_sex_specific_ranges() -> None:
    hb = find_param("CBC", "hb")
    assert hb is not None
    assert lab_flag(hb, "12.5", "Male") == "Low" and lab_flag(hb, "12.5", "Female") == ""
    assert lab_flag(find_param("CBC", "platelets"), "45,000") == "Low"
    assert lab_flag(find_param("CBC", "platelets"), "1.2 lakh") == "Low"
    assert lab_flag(find_param("Fever panel", "dengue_ns1"), "Positive") == "Positive"
    assert lab_flag(find_param("Fever panel", "dengue_ns1"), "Negative") == ""
    assert lab_flag(find_param("Cardiac", "trop_i"), "40") == "High"
    assert lab_flag(find_param("CBC", "hb"), "") == "" and lab_flag(None, "5") == ""


def test_investigations_build_render_roundtrip() -> None:
    inv = Investigations.build(
        {"CBC": {"hb": "9.8", "wbc": "", "platelets": "45000"},
         "Fever panel": {"dengue_ns1": "Positive"}},
        [{"name": "Serum ferritin", "value": "1200", "unit": "ng/mL"},
         {"name": "", "value": "3"}],
        {"USG": {"studies": ["Whole abdomen"], "findings": "Mild splenomegaly, free fluid",
                 "impression": "Polyserositis"},
         "MRI": {"studies": [], "findings": "", "impression": ""}},
        sex="Female",
    )
    assert [r.name for r in inv.labs] == ["Hemoglobin (Hb)", "Platelets",
                                          "Dengue NS1 antigen", "Serum ferritin"]
    assert [r.flag for r in inv.labs] == ["Low", "Low", "Positive", ""]
    assert len(inv.imaging) == 1  # empty MRI dropped
    text = inv.to_prompt_text()
    assert "Platelets: 45000 /µL (ref 150000–410000) [LOW]" in text
    assert "USG — Whole abdomen:" in text and "Impression: Polyserositis" in text
    again = Investigations.from_dict(json.loads(json.dumps(inv.to_dict())))
    assert again.to_dict() == inv.to_dict()
    assert again.lab_values() == {"CBC": {"hb": "9.8", "platelets": "45000"},
                                  "Fever panel": {"dengue_ns1": "Positive"}}
    assert again.custom_labs() == [{"name": "Serum ferritin", "value": "1200",
                                    "unit": "ng/mL"}]
    assert Investigations().is_empty() and Investigations.from_dict({"labs": [{"x": 1}]})
    merged = combine_evidence(text, "PDF text")
    assert merged.index("MANUALLY ENTERED") < merged.index("TEXT EXTRACTED")
    assert combine_evidence("", "") == ""


# ------------------------------------------------------------------ phrases
def test_split_phrases_and_fragment() -> None:
    fake_phone = "Call 9876543210"  # phi-ok - synthetic number, must NOT be learned
    phrases = split_phrases("1. Headache × 2 days\n- Fever, vomiting; ab\n" + fake_phone)
    assert phrases == ["Headache × 2 days", "Fever", "vomiting"]  # short + phone dropped
    assert split_phrases("Fever, fever") == ["Fever"]
    assert current_fragment("Fever × 3 days, headac") == "headac"
    assert current_fragment("Line one\nbod") == "bod"


def test_phrase_index_ranking() -> None:
    idx = PhraseIndex()
    idx.load([
        ("chief_complaints", "Headache × 2 days", 5, "2026-12-01T10:00:00"),
        ("chief_complaints", "Headache", 2, "2026-12-10T10:00:00"),
        ("chief_complaints", "Severe headache", 9, "2026-12-11T10:00:00"),
        ("chief_complaints", "Fever", 1, "2026-12-01T10:00:00"),
        ("past_history", "Headache since childhood", 1, "2026-12-01T10:00:00"),
    ])
    got = idx.suggest("chief_complaints", "headac")
    assert got[:2] == ["Headache × 2 days", "Headache"]  # prefix matches first, by count
    assert got[2] == "Severe headache"  # word match next
    assert got[3] == "Headache since childhood"  # other fields last
    assert idx.suggest("chief_complaints", "h") == []  # too short
    assert idx.suggest("chief_complaints", "fever") == []  # exact match not re-suggested
    idx.add("chief_complaints", ["Fever with rigors"], "2026-12-12T09:00:00")
    assert idx.suggest("chief_complaints", "fev") == ["Fever with rigors"] or \
        "Fever with rigors" in idx.suggest("chief_complaints", "fev")
    assert len(idx) == 6


# ------------------------------------------------------------------ database v2
def test_migration_from_v1_keeps_old_cases(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(_MIGRATIONS[1])
    conn.execute("PRAGMA user_version = 1")
    conn.execute("INSERT INTO cases (case_code, age, sex, status, created_at, updated_at) "
                 "VALUES ('CASE-2026-0001', 40, 'Male', 'step1_done', 't', 't')")
    conn.execute("INSERT INTO step1_records (case_id, symptoms, created_at) "
                 "VALUES (1, 'Cough', 't')")
    conn.commit()
    conn.close()
    repo = CaseRepository(path)
    assert Database(path).schema_version() == SCHEMA_VERSION == 2
    full = repo.get_full_case(1)
    assert full["step1"]["symptoms"] == "Cough" and full["step1"]["case_sheet"] == {}
    assert full["case"]["final_diagnosis"] == ""


def test_repository_phrases_final_dx_and_training_export(tmp_path: Path) -> None:
    repo = CaseRepository(tmp_path / "c.db")
    learned = repo.record_phrases({"chief_complaints": "Fever, Headache × 2 days", "cvs": ""})
    assert learned == {"chief_complaints": ["Fever", "Headache × 2 days"]}
    repo.record_phrases({"chief_complaints": "fever"})
    rows = {(f, p): c for f, p, c, _ in repo.load_phrases()}
    assert rows[("chief_complaints", "fever")] == 2  # case-insensitive upsert, count bumped
    repo.delete_phrase("chief_complaints", "FEVER")
    assert all(p.lower() != "fever" for _, p, _, _ in repo.load_phrases())

    case = repo.create_case(30, "Female")
    sheet = make_sheet()
    repo.save_step1(case["id"], sheet.history_text(), sheet.exam_text(), "AFI", "AI-1", "m",
                    case_sheet=sheet.to_dict())
    repo.save_step2(case["id"], "", [], "", "AI-2", "m",
                    investigations={"labs": [], "imaging": []})
    repo.set_final_diagnosis(case["id"], " Dengue fever ")
    recs = repo.export_training_records()
    assert len(recs) == 1
    rec = recs[0]
    assert rec["final_diagnosis"] == "Dengue fever" and rec["case_sheet"]["vitals"]["temp"]
    assert rec["ai_step1"] == "AI-1" and rec["ai_step2"] == "AI-2"
    assert not {"name", "phone", "address"} & set(rec)
    assert repo.search_cases("dengue")[0]["id"] == case["id"]


# ------------------------------------------------------------------ controller
def test_controller_case_sheet_flow(tmp_path: Path) -> None:
    from src.config import AppConfig, ConfigManager

    ctrl = AppController(config_manager=ConfigManager(tmp_path / "s.json"),
                         config=AppConfig(db_path=str(tmp_path / "c.db")),
                         repository=CaseRepository(tmp_path / "c.db"),
                         engine=FakeEngine())  # type: ignore[arg-type]
    q: queue.Queue[WorkerEvent] = queue.Queue()
    sheet = make_sheet()
    ctrl.run_step1_async({"age": "34", "sex": "Male", "case_sheet": sheet}, q)
    done = drain(q, "step1")[-1]
    assert done.type == EventType.TASK_COMPLETE
    case_id = done.payload["case_id"]
    s1 = ctrl.get_full_case(case_id)["step1"]
    assert s1["case_sheet"]["vitals"]["pulse"] == "130"
    assert "Pulse 130 /min [HIGH]" in s1["exam_findings"]
    assert s1["probable_diagnosis"] == "Acute febrile illness"
    assert "Fever with chills & rigors since yesterday" in ctrl.suggest("chief_complaints",
                                                                        "fever w")

    with pytest.raises(ValueError, match="report value"):
        ctrl.run_step2_async(case_id, "", None, q)
    inv = Investigations.build({"CBC": {"platelets": "45000"}}, [], {})
    ctrl.run_step2_async(case_id, "", None, q, investigations=inv)
    done2 = drain(q, "step2")[-1]
    assert done2.type == EventType.TASK_COMPLETE
    s2 = ctrl.get_full_case(case_id)["step2"]
    assert s2["investigations"]["labs"][0]["flag"] == "Low"
    assert "Platelets" in ctrl.render_case_markdown(case_id)

    ctrl.set_final_diagnosis(case_id, "Dengue fever")
    assert ctrl.suggest("final_diagnosis", "deng") == ["Dengue fever"]
    out, n = ctrl.export_training_data(tmp_path / "train")
    assert out.suffix == ".jsonl" and n == 1
    line = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert line["final_diagnosis"] == "Dengue fever"
    assert "Doctor's Confirmed Final Diagnosis" in ctrl.render_case_markdown(case_id)
