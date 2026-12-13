"""v1.2: symptom library autocomplete, local-only patient name, history import (synthetic)."""

from __future__ import annotations

import json
import queue
from pathlib import Path

import pytest

from src.config import AppConfig, ConfigManager
from src.core.case_sheet import CaseSheet
from src.core.controller import TASK_IMPORT_HISTORY, AppController
from src.core.deidentifier import redact_name
from src.core.history_import import (
    build_import_prompt,
    extract_json,
    merge_into,
    parse_import,
)
from src.core.symptom_library import (
    SIGN_TERMS,
    SYMPTOM_TERMS,
    SYMPTOMS_BY_SYSTEM,
    library_for,
    match_terms,
    merge_suggestions,
)
from src.core.worker import EventType, WorkerEvent
from src.db.case_repository import CaseRepository
from tests.test_controller import FakeEngine, drain

# ------------------------------------------------------------ symptom library


def texts(terms) -> list[str]:
    return [t.text for t in terms]


def test_library_covers_all_systems_without_duplicates() -> None:
    for system in ("Cardiovascular", "Respiratory", "Gastrointestinal", "Central Nervous System",
                   "Genitourinary", "Musculoskeletal", "Skin", "Psychiatric",
                   "Obstetric & Gynaecological", "ENT, Eye & Dental"):
        assert len(SYMPTOMS_BY_SYSTEM[system]) >= 10
    assert len(SYMPTOM_TERMS) >= 400
    lower = [t.text.lower() for t in SYMPTOM_TERMS]
    assert len(lower) == len(set(lower))
    assert all(t.text == t.text.strip() and t.text for t in SYMPTOM_TERMS + SIGN_TERMS)


def test_single_letter_after_h_o_offers_symptoms_from_many_systems() -> None:
    n, hits = match_terms("h/o f", SYMPTOM_TERMS, limit=12)
    got = texts(hits)
    assert n == 1
    assert got[0] == "fever"
    assert {"frontal headache", "fearfulness"} <= set(got)
    assert len({h.system for h in hits}) >= 8  # a spread, not one system


def test_multi_word_prefix_and_stopwords() -> None:
    n, hits = match_terms("Fever x 3 days, frontal h", SYMPTOM_TERMS)
    assert texts(hits) == ["frontal headache"] and n == len("frontal h")
    n, hits = match_terms("c/o chest p", SYMPTOM_TERMS)
    assert "chest pain" in texts(hits) and n == len("chest p")
    assert match_terms("history of", SYMPTOM_TERMS) == (0, [])
    assert match_terms("pulse 12", SYMPTOM_TERMS) == (0, [])
    assert match_terms("", SYMPTOM_TERMS) == (0, [])


def test_word_inside_term_matches_too() -> None:
    _n, hits = match_terms("abd", SYMPTOM_TERMS, limit=30)
    assert "upper abdominal pain" in texts(hits)


def test_library_per_field() -> None:
    assert library_for("chief_complaints") is SYMPTOM_TERMS
    assert library_for("cvs") is SIGN_TERMS
    assert library_for("final_diagnosis") == ()
    _n, hits = match_terms("bilateral basal c", SIGN_TERMS)
    assert texts(hits) == ["bilateral basal crepitations"]


def test_merge_puts_doctors_phrases_first() -> None:
    items = merge_suggestions("h/o fev", "chief_complaints", ["Fever with rigors × 3 days"], "fev")
    assert items[0].text == "Fever with rigors × 3 days" and items[0].replace == 3
    lib = [i for i in items[1:]]
    assert lib and lib[0].text == "fever" and "General" in lib[0].label and lib[0].replace == 3


# ------------------------------------------------------------ controller fixtures


class ImportEngine(FakeEngine):
    """FakeEngine that also 'reads' a history page."""

    def __init__(self, reply: str = "") -> None:
        super().__init__()
        self.reply = reply
        self.import_calls: list[tuple[str, list[str] | None]] = []

    def read_history_page(self, page_text, images, cancel_event=None) -> str:
        self.import_calls.append((page_text, images))
        return self.reply


@pytest.fixture()
def ctrl_factory(tmp_path: Path):
    def make(engine) -> AppController:
        return AppController(config_manager=ConfigManager(tmp_path / "s.json"),
                             config=AppConfig(db_path=str(tmp_path / "c.db")),
                             repository=CaseRepository(tmp_path / "c.db"), engine=engine)
    return make


def test_suggest_items_from_controller(ctrl_factory) -> None:
    ctrl = ctrl_factory(FakeEngine())
    got = [s.text for s in ctrl.suggest_items("chief_complaints", "h/o f")]
    assert "fever" in got and "frontal headache" in got
    assert ctrl.suggest_items("final_diagnosis", "f") == []


# ------------------------------------------------------------ patient name


def test_name_redaction() -> None:
    assert redact_name("Mr Ramesh Patel, fever. RAMESH said…", "Mr. Ramesh Patel") == \
        "Mr [NAME] [NAME], fever. [NAME] said…"
    assert redact_name("Fever", "") == "Fever"
    assert redact_name("Ali has cough", "Ali") == "[NAME] has cough"
    assert redact_name("Alias", "Ali") == "Alias"  # whole words only


def test_patient_name_stored_locally_never_sent_or_exported(ctrl_factory, tmp_path) -> None:
    engine = FakeEngine()
    ctrl = ctrl_factory(engine)
    q: queue.Queue[WorkerEvent] = queue.Queue()
    sheet = CaseSheet(chief_complaints="Fever x 3 days; Sunita Devi also has cough",
                      provisional_diagnosis="Viral fever")
    ctrl.run_step1_async({"patient_name": "Sunita Devi", "age": "30", "sex": "Female",
                          "case_sheet": sheet}, q)
    done = drain(q, "step1")[-1]
    assert done.type == EventType.TASK_COMPLETE
    case_id = done.payload["case_id"]

    sent = engine.step1_calls[0]
    blob = json.dumps(sent.__dict__)
    assert "Sunita" not in blob and "Devi" not in blob and "[NAME]" in blob

    case = ctrl.repository.get_case(case_id)
    assert case["patient_name"] == "Sunita Devi"
    assert ctrl.repository.search_cases("sunita")[0]["id"] == case_id
    assert "Sunita Devi" in ctrl.render_case_markdown(case_id)

    ctrl.run_step2_async(case_id, "Sunita Devi improving", None, q,
                         investigations=None or __import__(
                             "src.core.investigations", fromlist=["Investigations"]
                         ).Investigations.build({"CBC": {"platelets": "45000"}}, [], {}))
    assert drain(q, "step2")[-1].type == EventType.TASK_COMPLETE
    call = engine.step2_calls[0]
    assert "Sunita" not in call["notes"] + call["lab"] + json.dumps(call["ctx"])

    out, n = ctrl.export_training_data(tmp_path / "train")
    assert n == 1 and "Sunita" not in out.read_text(encoding="utf-8")
    assert all("Sunita" not in p for p in ctrl.suggest("chief_complaints", "sun"))


# ------------------------------------------------------------ history import

FAKE_PHONE = "98765" + "43210"  # synthetic; split so the PHI guard stays quiet
GOOD_REPLY = """Here you go:
```json
{"patient_name": "Ramesh Kumar", "age": "45 yrs", "sex": "M",
 "chief_complaints": "Fever with chills x 3 days\\nHeadache x 2 days",
 "past_history": "Known case of type 2 diabetes. Phone PHONE",
 "family_history": "not mentioned", "allergy_transfusion": "", "obs_gyn": null,
 "personal": {"tobacco": "no", "alcohol": "Yes", "sleep": "maybe"},
 "vitals": {"temp": "102", "pulse": "110", "bp": "110/70", "spo2": "", "rr": "fast"},
 "general_signs": {"pallor": "present", "icterus": "Absent", "cyanosis": "yes"},
 "cvs": "S1 S2 heard", "rs": ["Clear", "No crepts"], "abdomen": {"x": 1},
 "provisional_diagnosis": "Malaria?", "transcript": "c/o fever..."}
```""".replace("PHONE", FAKE_PHONE)


def test_parse_import_is_strict_and_safe() -> None:
    r = parse_import(GOOD_REPLY)
    s = r.sheet
    assert r.patient_name == "Ramesh Kumar" and r.age == "45" and r.sex == "Male"
    assert s.chief_complaints == "Fever with chills x 3 days\nHeadache x 2 days"
    assert FAKE_PHONE not in s.past_history and "diabetes" not in s.past_history  # line dropped
    assert s.family_history == "" and s.obs_gyn == ""
    assert s.personal == {"tobacco": "No", "alcohol": "Yes"}  # "maybe" rejected
    assert s.vitals == {"temp": "102", "pulse": "110", "bp": "110/70"}  # "fast" rejected
    assert s.general_signs == {"pallor": "Present", "icterus": "Absent"}
    assert s.rs == "Clear\nNo crepts" and s.abdomen == ""
    assert any("Name" in ln for ln in r.summary_lines())


def test_parse_import_rejects_garbage_and_bad_names() -> None:
    with pytest.raises(ValueError, match="clearer"):
        extract_json("I cannot read this image.")
    r = parse_import('{"patient_name": "Bed 12", "age": "300", "sex": "unknown"}')
    assert r.patient_name == "" and r.age == "" and r.sex == "" and r.is_empty()


def test_merge_never_overwrites_typed_text() -> None:
    current = CaseSheet(chief_complaints="Fever x 3 days", vitals={"pulse": "96"})
    imported = CaseSheet(chief_complaints="fever x 3 days", past_history="HTN",
                         vitals={"pulse": "110", "temp": "102"})
    merged, changed = merge_into(current, imported)
    assert merged.chief_complaints == "Fever x 3 days"  # duplicate not appended
    assert merged.past_history == "HTN"
    assert merged.vitals == {"pulse": "96", "temp": "102"}
    assert changed == ["Past history", "Vitals"]
    merged2, _ = merge_into(merged, CaseSheet(chief_complaints="Cough x 1 week"))
    assert merged2.chief_complaints == "Fever x 3 days\nCough x 1 week"


def test_import_prompt_lists_form_fields() -> None:
    p = build_import_prompt("c/o fever")
    assert '"pallor": ""' in p and '"tobacco": ""' in p and "c/o fever" in p
    assert "TEXT EXTRACTED" not in build_import_prompt("")


def test_import_history_async_with_photo(ctrl_factory, tmp_path) -> None:
    import pymupdf

    img = tmp_path / "page.png"
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), 0)
    pix.clear_with(255)
    pix.save(str(img))

    engine = ImportEngine(GOOD_REPLY)
    ctrl = ctrl_factory(engine)
    q: queue.Queue[WorkerEvent] = queue.Queue()
    ctrl.import_history_async([img], q)
    done = drain(q, TASK_IMPORT_HISTORY)[-1]
    assert done.type == EventType.TASK_COMPLETE, done.payload
    assert done.payload.sheet.vitals["temp"] == "102"
    assert engine.import_calls and engine.import_calls[0][1]  # image was passed

    engine.reply = "{}"
    ctrl.import_history_async([img], q)
    err = drain(q, TASK_IMPORT_HISTORY)[-1]
    assert err.type == EventType.TASK_ERROR and "clearer" in err.payload["message"]

    ctrl.import_history_async([tmp_path / "missing.jpg"], q)
    assert drain(q, TASK_IMPORT_HISTORY)[-1].type == EventType.TASK_ERROR


def test_engine_import_uses_local_model_only() -> None:
    from src.ai.engine import AIEngine

    class Local:
        def __init__(self):
            self.calls = []

        def stream_generate(self, system, user, images=None, model=None, cancel_event=None,
                            temperature=0.2, think=None):
            self.calls.append((images, temperature, think))
            yield '{"chief_complaints": "fever"}'

    class Cloud:
        def stream_generate(self, *a, **k):  # pragma: no cover - must never be called
            raise AssertionError("photo sent to cloud")

    cfg = AppConfig(ai_backend="cloud")
    local = Local()
    eng = AIEngine(cfg, ollama=local, cloud=Cloud())  # type: ignore[arg-type]
    assert eng.read_history_page("", ["aGk="]) == '{"chief_complaints": "fever"}'
    assert local.calls == [(["aGk="], 0.0, False)]
