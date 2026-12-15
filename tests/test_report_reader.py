"""Reading lab values from report text, merging them safely and comparing by date.

All report text here is synthetic (made-up lab, no patient details).
"""

from __future__ import annotations

import queue
import threading
from pathlib import Path

from src.ai.ollama_client import OllamaModelNotFoundError
from src.config import AppConfig, ConfigManager
from src.core.controller import TASK_PARSE, TASK_STEP2, AppController
from src.core.report_reader import (
    ParsedReport,
    compare_reports,
    comparison_prompt_text,
    find_report_date,
    merge_reports,
    parse_report_text,
    split_documents,
)
from src.db.case_repository import CaseRepository
from tests.test_controller import FakeEngine, drain

DAY1 = """
Ref By   : DEMO CLINIC                                  Date         : 12/12/2026
                     HAEMOGRAM PROFILE
   TEST                          RESULT       UNIT        REFERENCE INTERVAL
  Haemoglobin                 :  16.30    gm%          13.5 - 17.0 gm%
   Total WBC                  :  6400     /cmm         4,000 - 11,000/cmm
   Platelet Count             :  137,000   /cmm        1.5 - 4.0 Lac/cmm.
   Neutrophils                :  79      %             55 - 70 %
  Lymphocytes                 :  14      %             20 - 40 %
  ABSOLUTE COUNTS
   Neutrophils                :  5056        /µL       2000 - 7000 /µL
  RBC                         :  NORMOCYTIC, NORMOCHROMIC
   PARASITES                  :  RINGS & TROPHOZOITES OF P.VIVAX ARE SEEN (++)
  C. Reactive Protein - CRP   :  51.9      mg/L         00 - 6 mg/L
                           TYPHI DOT REPORT
   Ig M Antibody              :  NEGATIVE                NEGATIVE
"""

DAY2 = """
Date : 13-Dec-2026
                     HAEMOGRAM PROFILE
  Haemoglobin                 :  14.80    gm%
   Total WBC                  :  4.5      10^3/µL
   Platelet Count             :  1.04     Lac/cmm
   PARASITES                  :  M.P. NOT DETECTED
  SGPT                        :  72.0         IU/L
  CRP                         :  114.6      mg/L
"""

URINE = """
Date : 12/12/2026
                        EXAMINATION OF URINE
  Albumin                     :  PRESENT (TRACE)
  Sugar                       :  NIL
   Pus Cells / hpf            :  3-5
  RBC / hpf                   :  NIL
  Colour                      :  PALE YELLOW
"""


def test_reads_a_haemogram_like_the_doctor_would_type_it() -> None:
    rep = parse_report_text(DAY1, "r1")
    assert rep.report_date == "2026-12-12"
    cbc = rep.values["CBC"]
    assert cbc == {"hb": "16.3", "wbc": "6400", "platelets": "137000",
                   "neutrophils": "79", "lymphocytes": "14"}
    assert rep.values["Fever panel"] == {"malaria": "Positive", "typhidot": "Negative"}
    assert rep.values["Inflammatory"] == {"crp": "51.9"}
    others = {o["name"]: o["value"] for o in rep.others}
    # the species is kept in the report's own words; absolute count is not taken as a %
    assert "P.VIVAX" in others["Malaria parasite (smear / rapid test) (report)"]
    assert others["Neutrophils (/µL)"] == "5056"
    assert others["RBC (description)"] == "NORMOCYTIC, NORMOCHROMIC"
    assert not any("Ref" in n or "Date" in n for n in others)


def test_units_are_converted_to_the_form_units() -> None:
    rep = parse_report_text(DAY2)
    assert rep.report_date == "2026-12-13"
    assert rep.values["CBC"] == {"hb": "14.8", "wbc": "4500", "platelets": "104000"}
    assert rep.values["Fever panel"] == {"malaria": "Negative"}
    assert rep.values["LFT"] == {"alt": "72"}


def test_urine_report_uses_urine_fields() -> None:
    rep = parse_report_text(URINE)
    assert rep.values["Urine routine"] == {"u_albumin": "Positive", "u_sugar": "Negative",
                                           "u_pus": "3-5", "u_rbc": "0"}
    assert "CBC" not in rep.values  # "RBC / hpf" in urine is not a blood count
    names = [o["name"] for o in rep.others]
    assert "Albumin / protein (report)" in names and "Colour" in names


def test_report_dates() -> None:
    assert find_report_date("Name : X\nDOB : 01/02/1980\nReported on : 05/06/2026") == \
        "2026-06-05"
    assert find_report_date("Sample collected 3 Jan 26") == "2026-01-03"
    assert find_report_date("no date here") == ""


def test_a_positive_result_is_never_hidden_by_a_later_negative() -> None:
    merged = merge_reports([parse_report_text(DAY2), parse_report_text(DAY1)])
    assert merged.values["Fever panel"]["malaria"] == "Positive"
    others = {o["name"]: o["value"] for o in merged.others}
    assert others["Malaria parasite (smear / rapid test) (13-12-2026)"] == "Negative"
    assert merged.values["CBC"]["platelets"] == "104000"  # numbers: the newest wins


def test_date_wise_comparison_and_prompt_text() -> None:
    table = compare_reports([parse_report_text(DAY2), parse_report_text(DAY1),
                             parse_report_text(URINE)], "Male")
    assert table.dates == ["2026-12-12", "2026-12-13"]
    rows = {r.name: r for r in table.rows}
    plt = rows["Platelets"]
    assert plt.cells == [("137000", "Low"), ("104000", "Low")] and plt.trend == "↓"
    assert rows["CRP"].trend == "↑"
    malaria = rows["Malaria parasite (smear / rapid test)"]
    assert malaria.cells == [("Positive", "Positive"), ("Negative", "")]
    assert rows["Pus cells"].cells[0][0] == "3-5"  # same-day urine report joins day 1
    text = comparison_prompt_text(table)
    assert "Platelets (/µL): 12-12-2026: 137000 [LOW] → 13-12-2026: 104000 [LOW] ↓" in text
    assert "P.VIVAX" in text
    assert comparison_prompt_text(compare_reports([parse_report_text(DAY1)])) == ""


def test_split_saved_text_back_into_reports() -> None:
    combined = f"=== Report 1 · PDF · 1 page ===\n{DAY1}\n\n=== old_name.pdf (1 page) ===\n{DAY2}"
    docs = split_documents(combined)
    assert [h for h, _t in docs] == ["Report 1 · PDF · 1 page", "old_name.pdf (1 page)"]
    assert ParsedReport.from_dict(parse_report_text(docs[1][1]).to_dict()).values["LFT"]


# ------------------------------------------------------------------ controller + storage
class PhotoEngine(FakeEngine):
    """Fake engine whose 'vision model' transcribes a report photo."""

    def __init__(self, fail: Exception | None = None) -> None:
        super().__init__()
        self.photo_fail = fail
        self.photo_calls = 0

    def read_lab_report(self, images, page_text="", cancel_event=None) -> str:
        self.photo_calls += 1
        if self.photo_fail is not None:
            raise self.photo_fail
        return DAY2


def _controller(tmp_path: Path, engine: FakeEngine) -> AppController:
    return AppController(config_manager=ConfigManager(tmp_path / "s.json"),
                         config=AppConfig(db_path=str(tmp_path / "c.db")),
                         repository=CaseRepository(tmp_path / "c.db"),
                         engine=engine)  # type: ignore[arg-type]


def _photo(tmp_path: Path) -> Path:
    import pymupdf

    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), False)
    pix.clear_with(200)
    path = tmp_path / "report_photo.png"
    pix.save(str(path))
    return path


def test_parse_reads_pdf_values_and_photo_values(tmp_path: Path, lab_pdf_factory) -> None:
    engine = PhotoEngine()
    ctrl = _controller(tmp_path, engine)
    q: queue.Queue = queue.Queue()
    pdf = lab_pdf_factory("Some Patient Name cbc.pdf",
                          ["Date : 12/12/2026\nHaemoglobin : 9.2 g/dL\nPlatelet Count : 90000"])
    ctrl.parse_attachments_async([pdf, _photo(tmp_path)], q)
    batch = drain(q, TASK_PARSE)[-1].payload
    pdf_doc, photo_doc = batch.documents
    assert pdf_doc.lab_report["values"]["CBC"] == {"hb": "9.2", "platelets": "90000"}
    assert photo_doc.lab_report["method"] == "ai" and engine.photo_calls == 1
    assert photo_doc.lab_report["values"]["CBC"]["platelets"] == "104000"
    assert "Patient Name" not in batch.combined_text  # file names never reach the AI
    assert "dated 12-12-2026" in batch.combined_text


def test_photo_without_ai_gets_a_note_not_a_failure(tmp_path: Path) -> None:
    ctrl = _controller(tmp_path, PhotoEngine(fail=OllamaModelNotFoundError(
        "Model 'medgemma2:e4b' is not installed.")))
    q: queue.Queue = queue.Queue()
    ctrl.parse_attachments_async([_photo(tmp_path)], q)
    batch = drain(q, TASK_PARSE)[-1].payload
    note = batch.documents[0].lab_report["note"]
    assert batch.documents[0].ok and "is not installed" in note  # the real reason is shown


def test_step2_saves_reports_and_sends_serial_values(tmp_path: Path, lab_pdf_factory) -> None:
    engine = PhotoEngine()
    ctrl = _controller(tmp_path, engine)
    q: queue.Queue = queue.Queue()
    case = ctrl.repository.create_case(30, "Male")
    ctrl.repository.save_step1(case["id"], "Fever with chills", "", "Viral fever", "## 1", "m")
    ctrl.parse_attachments_async([lab_pdf_factory("a.pdf", [DAY1]),
                                  _photo(tmp_path)], q)
    batch = drain(q, TASK_PARSE)[-1].payload
    ctrl.run_step2_async(case["id"], "", batch, q)
    drain(q, TASK_STEP2)
    sent = engine.step2_calls[-1]["lab"]
    assert "SERIAL LAB VALUES BY REPORT DATE" in sent and "104000" in sent
    assert len(ctrl.repository.load_lab_reports(case["id"])) == 2
    # running Step 2 again with the same files does not duplicate the reports
    ctrl.run_step2_async(case["id"], "", batch, q)
    drain(q, TASK_STEP2)
    assert len(ctrl.repository.load_lab_reports(case["id"])) == 2
    table = ctrl.report_comparison(case["id"], None, "Male")
    assert len(table.dates) == 2


def test_older_cases_are_compared_from_their_saved_text(tmp_path: Path) -> None:
    ctrl = _controller(tmp_path, FakeEngine())
    case = ctrl.repository.create_case(30, "Male")
    ctrl.repository.save_step1(case["id"], "Fever", "", "", "## 1", "m")
    saved = f"=== old.pdf (1 page) ===\n{DAY1}\n\n=== old2.pdf (1 page) ===\n{DAY2}"
    ctrl.repository.save_step2(case["id"], "", [], saved, "## 5", "m")
    table = ctrl.report_comparison(case["id"], None, "Male")
    assert table.dates == ["2026-12-12", "2026-12-13"]


def test_reader_is_thread_safe_enough_for_the_worker() -> None:
    # pure functions: parsing the same text from two threads gives identical results
    out: list[dict] = []
    threads = [threading.Thread(target=lambda: out.append(parse_report_text(DAY1).to_dict()))
               for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert out[0] == out[1]


# ------------------------------------------------------------------ review fixes
def test_mixed_smear_is_positive_and_negative_phrases_are_negative() -> None:
    def malaria(text: str) -> str:
        return parse_report_text(f"PARASITES : {text}").values["Fever panel"]["malaria"]

    assert malaria("P. VIVAX SEEN, P. FALCIPARUM NOT SEEN") == "Positive"
    assert malaria("No malarial parasites seen") == "Negative"
    assert malaria("M.P. NOT DETECTED") == "Negative"
    assert malaria("Rings of P. falciparum seen (+)") == "Positive"
    ns1 = parse_report_text("Dengue NS1 : Non Reactive").values["Fever panel"]["dengue_ns1"]
    assert ns1 == "Negative"


def test_stool_parasites_are_not_a_malaria_result() -> None:
    rep = parse_report_text("STOOL EXAMINATION\nTEST  RESULT\nOva / Cyst / Parasites : Not seen")
    assert "Fever panel" not in rep.values
    assert {"name": "Ova / Cyst / Parasites", "value": "Not seen", "unit": ""} in rep.others


def test_tests_with_admin_like_words_are_kept() -> None:
    rep = parse_report_text("HIV 1 & 2 Test : REACTIVE\nMantoux test : Positive\n"
                            "Bleeding Time : 3 min\nUrine Pregnancy Test : POSITIVE")
    names = {o["name"]: o["value"] for o in rep.others}
    assert names == {"HIV 1 & 2 Test": "REACTIVE", "Mantoux test": "Positive",
                     "Bleeding Time": "3", "Urine Pregnancy Test": "POSITIVE"}


def test_numbered_lines_and_flag_letters_are_read() -> None:
    rep = parse_report_text("1. Haemoglobin : L 8.2 g/dL\n(2) Platelet count : 40000\n"
                            "• Total WBC : H 14500")
    assert rep.values["CBC"] == {"hb": "8.2", "platelets": "40000", "wbc": "14500"}


def test_patient_details_in_the_header_are_never_copied() -> None:
    rep = parse_report_text("Mr Ramesh Kumar Sharma : 45 Y / M\nRamesh Kumar : 45 Y\n"
                            "Patient ID : 1234\nAge / Sex : 45 / M\nHaemoglobin : 9\n"
                            "Mrs Sita Devi : 30 Y")
    assert rep.values == {"CBC": {"hb": "9"}} and rep.others == []


def test_urine_ranges_are_flagged_on_their_upper_value() -> None:
    from src.core.investigations import find_param, lab_flag

    pus = find_param("Urine routine", "u_pus")
    assert lab_flag(pus, "3-8") == "High" and lab_flag(pus, "2-4 /hpf") == ""
    assert lab_flag(find_param("CBC", "hb"), "8.2") == "Low"


def test_prompt_says_values_may_come_from_reports() -> None:
    from src.core.investigations import Investigations

    text = Investigations.build({"CBC": {"hb": "9"}}, [], {}).to_prompt_text()
    assert "read from the attached reports" in text and "SERIAL LAB VALUES" in text


def test_step2_and_its_report_values_are_saved_together(tmp_path: Path) -> None:
    repo = CaseRepository(tmp_path / "c.db")
    case = repo.create_case(30, "Male")
    repo.save_step1(case["id"], "Fever", "", "", "## 1", "m")
    rep = parse_report_text(DAY1).to_dict()
    repo.save_step2(case["id"], "", [], "", "## 5", "m", lab_reports=[rep])
    repo.save_step2(case["id"], "", [], "", "## 5", "m", lab_reports=[rep])  # not duplicated
    assert repo.load_lab_reports(case["id"]) == [rep]
