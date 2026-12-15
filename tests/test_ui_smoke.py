"""UI smoke tests (Module 06): theme tokens, view helpers and a headless App run.

The App test opens a real (withdrawn) Tk window. It is skipped automatically if
no display / Tk is available (e.g. a headless CI runner).
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from src.config import AppConfig, ConfigManager
from src.core.controller import TASK_SERVICES, AppController
from src.core.worker import EventType, WorkerEvent
from src.db.case_repository import CaseRepository
from src.docs_parser.pdf_extractor import ExtractedDocument
from src.ui.history_view import STATUS_FILTERS, format_case_row
from src.ui.sidebar import NAV_ITEMS, ai_badge_text, db_badge_text
from src.ui.theme import DARK, LIGHT, ThemeConfig
from src.ui.workspace import describe_attachment
from tests.test_controller import FakeEngine


# ------------------------------------------------------------------ theme
def test_theme_tokens_match_design_spec() -> None:
    assert set(DARK) == set(LIGHT)
    assert DARK["bg_primary"] == "#121212" and LIGHT["bg_primary"] == "#F8FAFC"
    assert DARK["bg_card"] == "#1E1E2E" and DARK["accent"] == "#14B8A6"
    assert ThemeConfig.color("accent") == ("#0D9488", "#14B8A6")
    assert ThemeConfig.palette("Light") is LIGHT
    assert ThemeConfig.SIDEBAR_WIDTH == 220
    assert ThemeConfig.WINDOW_SIZE == "1150x750" and ThemeConfig.MIN_SIZE == (900, 600)
    assert (ThemeConfig.CARD_PADX, ThemeConfig.CARD_PADY) == (16, 12)
    assert (ThemeConfig.CARD_RADIUS, ThemeConfig.CONTROL_RADIUS) == (10, 8)
    assert ThemeConfig.POLL_MS == 50
    with pytest.raises(KeyError):
        ThemeConfig.color("nope")


def test_font_resolution_prefers_segoe_variable() -> None:
    ThemeConfig.resolve_fonts(["Arial", "segoe ui", "Segoe UI Variable Text", "Consolas"])
    assert ThemeConfig.family == "Segoe UI Variable Text"
    assert ThemeConfig.font_title() == ("Segoe UI Variable Text", 20, "bold")
    assert ThemeConfig.font_body()[1] == 13 and ThemeConfig.font_caption()[1] == 11
    assert ThemeConfig.font_header()[1] == 15
    ThemeConfig.resolve_fonts(["Arial"])
    assert ThemeConfig.family == "Segoe UI"  # safe fallback


# ------------------------------------------------------------------ helpers
def test_badges() -> None:
    assert ai_badge_text({"ok": True, "backend": "ollama"}) == ("● Ollama: Ready", "status_ok")
    assert ai_badge_text({"ok": False, "reachable": False})[0] == "● Ollama: Offline"
    assert ai_badge_text({"ok": False, "reachable": True})[1] == "status_warn"
    assert ai_badge_text({"ok": True, "backend": "google_ai_studio"})[0] == "● Cloud: Ready"
    assert db_badge_text(True) == ("● DB: Connected", "status_ok")
    assert db_badge_text(False)[1] == "status_err"
    assert [k for k, _ in NAV_ITEMS] == ["workspace", "history", "settings"]


def test_history_helpers() -> None:
    assert STATUS_FILTERS == {"All": None, "Step 1 Done": "step1_done", "Finalized": "step2_done"}
    row = {"id": 1, "case_code": "CASE-2026-0001", "age": 54, "sex": "Male",
           "status": "step2_done", "updated_at": "2026-12-12T10:30:00",
           "probable_diagnosis": "x" * 80}
    f = format_case_row(row)
    assert f["date"] == "2026-12-12 10:30" and f["status"] == "Finalized"
    assert f["dx"].endswith("…") and len(f["dx"]) == 58
    assert format_case_row({"status": "step1_pending"})["dx"] == "—"


def test_describe_attachment() -> None:
    ok = ExtractedDocument("a.pdf", "a.pdf", "pdf", page_count=2, text="Hb 13")
    assert "2 pages" in describe_attachment(ok)[0]
    bad = ExtractedDocument("b.pdf", "b.pdf", "pdf", error="corrupt")
    assert describe_attachment(bad) == ("✖ b.pdf — corrupt", "status_err")
    img = ExtractedDocument("c.png", "c.png", "image", images_b64=["x"])
    assert "image" in describe_attachment(img)[0]


def test_ui_modules_have_no_backend_calls() -> None:
    """UI files must not talk to Ollama, SQLite or PyMuPDF directly."""
    ui_dir = Path(__file__).resolve().parent.parent / "src" / "ui"
    for path in ui_dir.glob("*.py"):
        src = path.read_text(encoding="utf-8")
        for forbidden in ("import sqlite3", "import requests", "import pymupdf", "import fitz",
                          "ctypes"):
            assert forbidden not in src, f"{path.name} contains {forbidden}"


# ------------------------------------------------------------------ headless app
@pytest.fixture(scope="module")
def _shared_app(tmp_path_factory: pytest.TempPathFactory):
    """One App per module: Tcl/Tk on Windows is unreliable when roots are re-created."""
    tk = pytest.importorskip("tkinter")
    from src.ui.app import App

    tmp = tmp_path_factory.mktemp("ui")
    ctrl = AppController(
        config_manager=ConfigManager(tmp / "settings.json"),
        config=AppConfig(db_path=str(tmp / "c.db")),
        repository=CaseRepository(tmp / "c.db"),
        engine=FakeEngine(),  # type: ignore[arg-type]
    )
    try:
        application = App(controller=ctrl, check_on_start=False)
    except tk.TclError as exc:  # pragma: no cover - no display available
        pytest.skip(f"Tk not available: {exc}")
    application.withdraw()
    yield application
    application.on_close()


@pytest.fixture()
def app(_shared_app):
    """The shared App, reset to an empty workspace for each test."""
    _shared_app.views["workspace"].new_case(confirm=False)
    _shared_app.show_view("workspace")
    _shared_app.update()
    return _shared_app


def pump(app, until, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.update()
        if until():
            return
        time.sleep(0.01)
    raise AssertionError("UI condition not reached")


def test_app_layout_navigation_and_theme(app) -> None:
    # CTk stores the unscaled values; Tk itself reports DPI-scaled pixels.
    assert (app._min_width, app._min_height) == (900, 600)
    assert app.sidebar.cget("width") == 220
    for name in ("history", "settings", "workspace"):
        app.show_view(name)
        app.update()
        assert app.current_view == name
        assert app.sidebar.nav_buttons[name].cget("fg_color") == ThemeConfig.color("accent")
    app.set_theme("Light")
    assert ConfigManager(Path(app.controller.config_manager.path)).load().theme == "Light"
    app.set_theme("Dark")


def test_app_queue_poller_updates_sidebar(app) -> None:
    app.events.put(WorkerEvent(EventType.TASK_COMPLETE, TASK_SERVICES,
                               {"ai": {"ok": True, "backend": "ollama"}, "db": True}))
    app._poll_queue()
    assert app.sidebar.ai_badge.cget("text") == "● Ollama: Ready"
    assert app.sidebar.db_badge.cget("text") == "● DB: Connected"
    app.events.put(WorkerEvent(EventType.TASK_COMPLETE, "unknown-task", None))
    app._poll_queue()  # unknown tasks are ignored safely


def test_app_step1_streams_into_workspace_and_history(app) -> None:
    ws = app.views["workspace"]
    ws.age_entry.insert(0, "54")
    ws.sheet_form.texts["chief_complaints"].insert("1.0", "Chest tightness radiating to jaw")
    ws.sheet_form.vitals["pulse"].insert(0, "130")
    ws.sheet_form.texts["provisional_diagnosis"].insert(0, "GERD")
    ws.run_step1()
    assert ws.step1_btn.cget("state") == "disabled"  # locked while running
    pump(app, lambda: ws.step1_handle is None)
    assert "Critique" in ws.out1.get_text()
    assert ws.case_id is not None and ws.case_code.startswith("CASE-")
    assert ws.step2_btn.cget("state") == "normal"

    case_id = ws.case_id
    hist = app.views["history"]
    hist.rows = []
    app.show_view("history")
    pump(app, lambda: any(r["id"] == case_id for r in hist.rows))
    row = next(r for r in hist.rows if r["id"] == case_id)
    assert row["probable_diagnosis"] == "GERD"

    ws.new_case(confirm=False)
    assert ws.case_id is None and ws.out1.get_text() == ""
    app.open_case(case_id)
    assert app.current_view == "workspace"
    form = ws.sheet_form
    assert form.texts["provisional_diagnosis"].get() == "GERD"
    assert form.vitals["pulse"].get() == "130"  # structured sheet reloaded
    assert "Critique" in ws.out1.get_text()
    # phrases were learned → autocomplete suggests them for the next patient
    assert "Chest tightness radiating to jaw" in app.controller.suggest("chief_complaints",
                                                                         "chest t")


def test_case_sheet_typing_savers(app) -> None:
    form = app.views["workspace"].sheet_form
    form._append("chief_complaints", "Fever")
    form._append("chief_complaints", "× 3 days")
    form._append("chief_complaints", "Headache")
    assert form._get("chief_complaints") == "Fever × 3 days, Headache"
    form._all_normal()
    form._signs_all_absent()
    form.vitals["temp"].insert(0, "102")
    form._update_vital("temp")
    assert "High" in form.vital_flags["temp"].cget("text")
    sheet = form.get_sheet()
    assert sheet.cvs and sheet.general_signs["pallor"] == "Absent"
    assert "[HIGH]" in sheet.to_prompt_text()
    form.refresh_marks()
    assert all(form.tabs.marked[t] for t in ("1 · Complaints & Vitals",
                                             "3 · Examination (optional)"))
    assert not form.tabs.marked["2 · History (optional)"]
    form.clear()
    assert form.get_sheet().is_empty()


def test_readonly_output_scrolls_with_arrow_keys(app) -> None:
    ws = app.views["workspace"]
    app.deiconify()
    ws.out1.grid()  # shown once a case exists
    ws.out1.set_text("\n".join(f"line {i}" for i in range(300)))
    inner = ws.out1.text._textbox
    inner.yview_moveto(0.0)
    app.update()
    inner.focus_force()
    inner.event_generate("<Down>")
    inner.event_generate("<Next>")
    app.update()
    assert inner.yview()[0] > 0.0  # view moved down, not snapped back to the top
    inner.event_generate("<Home>")
    app.update()
    assert inner.yview()[0] == 0.0
    app.withdraw()


def test_app_step2_with_typed_investigations(app) -> None:
    ws = app.views["workspace"]
    ws.sheet_form.texts["chief_complaints"].insert("1.0", "Fever with rigors × 3 days")
    ws.run_step1()
    pump(app, lambda: ws.step1_handle is None)
    inv = ws.inv_form
    inv.panel_vars["CBC"].set(True)
    inv._toggle_panel("CBC")
    inv.panel_grids["CBC"].inputs["platelets"].insert(0, "45000")
    inv.panel_grids["CBC"]._update("platelets")
    assert "Low" in inv.panel_grids["CBC"].flags["platelets"].cget("text")
    inv.study_vars["USG"]["Whole abdomen"].set(True)
    inv.findings["USG"].insert("1.0", "Splenomegaly")
    ws.run_step2()  # no files and no notes: typed values alone are enough
    pump(app, lambda: ws.step2_handle is None)
    full = app.controller.get_full_case(ws.case_id)
    saved = full["step2"]["investigations"]
    assert saved["labs"][0]["name"] == "Platelets" and saved["labs"][0]["flag"] == "Low"
    assert saved["imaging"][0]["studies"] == ["Whole abdomen"]

    ws.final_entry.insert(0, "Dengue fever with thrombocytopenia")
    ws.save_final_diagnosis()
    case_id = ws.case_id
    ws.new_case(confirm=False)
    app.open_case(case_id)
    assert ws.final_entry.get() == "Dengue fever with thrombocytopenia"
    assert inv.panel_grids["CBC"].inputs["platelets"].get() == "45000"


def test_app_step2_with_attachment(app, lab_pdf_factory) -> None:
    ws = app.views["workspace"]
    ws.sheet_form.texts["chief_complaints"].insert("1.0", "Chest pain")
    ws.run_step1()
    pump(app, lambda: ws.step1_handle is None)
    pdf = lab_pdf_factory("trop.pdf", ["Troponin I: 2.4 ng/mL"])
    ws.parse_files([str(pdf)])
    pump(app, lambda: ws.parse_handle is None and ws.attachments)
    assert "1 of 1" in ws.parse_status.cget("text")
    ws.notes_box.insert("1.0", "ST depression")
    ws.run_step2()
    pump(app, lambda: ws.step2_handle is None)
    assert "NSTEMI" in ws.out2.get_text()
    full = app.controller.get_full_case(ws.case_id)
    assert full["case"]["status"] == "step2_done"
    ws.remove_attachment(0)
    assert ws.attachments == []


def test_settings_form_roundtrip(app) -> None:
    settings = app.views["settings"]
    app.show_view("settings")
    settings.model_var.set("medgemma2:26b")
    settings.save()
    assert app.controller.config.ollama_model == "medgemma2:26b"
    assert "saved" in settings.result_label.cget("text").lower()


# ------------------------------------------------------------------ feedback / alerts
def test_shorthand_expansion_rules() -> None:
    from src.core.shorthand import expand_last_word

    assert expand_last_word("c/o sob ") == (4, "shortness of breath ")
    assert expand_last_word("K/C/O ") == (0, "known case of ")
    assert expand_last_word("fever x3d,") == (6, "× 3 days,")
    assert expand_last_word("sobbing ") is None
    assert expand_last_word("sob") is None  # only after a space or comma


def test_alert_helpers() -> None:
    from src.core.investigations import Investigations, LabResult
    from src.ui.workspace import abnormal_labs, critical_vitals_alert

    sick = {"temp": "103", "pulse": "130", "bp": "88/50", "rr": "28", "spo2": "90",
            "avpu": "New confusion", "o2": "Room air"}
    alert = critical_vitals_alert(sick)
    assert "NEWS2" in alert and "High" in alert and "qSOFA 3/3" in alert
    assert critical_vitals_alert({"pulse": "80"}) == ""
    inv = Investigations(labs=[LabResult("CBC", "hb", "Hemoglobin", "7.2", flag="Low"),
                               LabResult("CBC", "wbc", "WBC", "8000")])
    assert abnormal_labs(inv) == ["Hemoglobin 7.2 (Low)"]


def test_toasts_tooltips_stepper_and_disclosure(app, monkeypatch) -> None:
    from src.ui import workspace as wsmod
    from src.ui.feedback import MAX_TOASTS

    ws = app.views["workspace"]
    # Before Step 1 the page is short: Step 2, its output and the final diagnosis are hidden.
    assert not ws.s2_card.winfo_manager() and not ws.final_card.winfo_manager()
    assert not ws.out1.winfo_manager()
    assert "Ctrl+Enter" in ws.step1_btn._clin_tooltip.text
    for i in range(MAX_TOASTS + 2):
        app.notify(f"message {i}", "success")
    app.update()
    assert len(app.toasts.toasts) == MAX_TOASTS
    assert app.toasts.history[-1] == ("success", f"message {MAX_TOASTS + 1}")
    app.toasts.clear()

    # Engine alert banner appears / disappears.
    ws.set_engine_status(False)
    assert ws.engine_banner.winfo_manager()
    ws.set_engine_status(True)
    assert not ws.engine_banner.winfo_manager()
    assert app.toasts.history[-1][0] == "success"

    # Unsaved-case protection: declining keeps the data.
    ws.sheet_form.texts["chief_complaints"].insert("1.0", "fever x 2 days")
    ws._refresh_state()
    assert 0 in ws.stepper.done
    monkeypatch.setattr(wsmod.messagebox, "askyesno", lambda *a, **k: False)
    ws.new_case()
    assert "fever" in ws.sheet_form.get_sheet().chief_complaints
    monkeypatch.setattr(wsmod.messagebox, "askyesno", lambda *a, **k: True)
    ws.new_case()
    assert ws.sheet_form.get_sheet().is_empty()


def test_output_panel_phases(app) -> None:
    panel = app.views["workspace"].out1
    panel.set_busy(True, "Working…")
    assert "thinking" in panel.phase_text()
    panel.append("x" * 1750)
    assert "50%" in panel.phase_text()
    panel.set_busy(False, "Idle")
    panel.clear()


def test_history_study_mode_and_review_window(app) -> None:
    from src.core.case_sheet import CaseSheet
    from src.ui.case_review import diagnosis_changed
    from src.ui.history_view import format_case_row, library_stats

    assert diagnosis_changed("Viral fever", "Dengue fever")
    assert not diagnosis_changed("Dengue", "Dengue fever with warning signs")
    assert not diagnosis_changed("Viral fever", "")
    row = {"id": 1, "status": "step2_done", "probable_diagnosis": "Viral fever",
           "final_diagnosis": "Scrub typhus"}
    assert format_case_row(row)["changed"] and format_case_row(row)["final"] == "Scrub typhus"
    assert "1 where the final diagnosis differed" in library_stats([row])

    repo = app.controller.repository
    ids = []
    for dx, final in (("Viral fever", "Scrub typhus"), ("Migraine", "")):
        cid = repo.create_case(40, "Male")["id"]
        sheet = CaseSheet(chief_complaints="fever with eschar", provisional_diagnosis=dx,
                          vitals={"pulse": "110"})
        repo.save_step1(cid, sheet.history_text(), sheet.exam_text(), dx, "AI says: …",
                        "fake-model", case_sheet=sheet.to_dict())
        if final:
            repo.set_final_diagnosis(cid, final)
        ids.append(cid)
    hist = app.views["history"]
    hist.all_rows = repo.search_cases("")
    hist.study_var.set(True)
    hist.render(hist.all_rows)
    assert [r["id"] for r in hist.rows] == [ids[0]]
    hist.study_var.set(False)
    hist.render(hist.all_rows)
    win = hist.review(0)
    assert win is not None
    text = win.text.get("1.0", "end")
    assert "Clinical Reasoning Report" in text and "fever with eschar" in text
    assert "Pulse" in text
    win.next()
    win.zoom(2)
    assert win.font_size == 15
    win.destroy()


def test_v12_name_above_age_and_saved_locally(app) -> None:
    ws = app.views["workspace"]
    assert int(ws.name_entry.grid_info()["row"]) < int(ws.age_entry.grid_info()["row"])
    assert ws.name_entry.master is ws.age_entry.master
    ws.name_entry.insert(0, "Test Patient")
    assert ws.has_unsaved_input()
    assert ws.collect_step1()["patient_name"] == "Test Patient"
    ws.new_case(confirm=False)
    assert ws.name_entry.get() == ""


def test_v12_library_autocomplete_replaces_last_word_only(app) -> None:
    from src.ui.autocomplete import Autocomplete

    ws = app.views["workspace"]
    box = ws.sheet_form.texts["chief_complaints"]
    ac = next(a for a in Autocomplete._instances if a.widget is box)
    box.insert("1.0", "h/o f")
    box._textbox.mark_set("insert", "end-1c")
    ac.refresh()
    labels = [s.label for s in ac.items]
    assert any(lbl.strip().startswith("fever") for lbl in labels)
    assert any("frontal headache" in lbl for lbl in labels)
    choice = next(s for s in ac.items if s.text == "frontal headache")
    ac.accept(choice)
    assert box.get("1.0", "end-1c") == "h/o frontal headache"
    ac.hide()


def test_v12_import_fills_form_without_erasing(app) -> None:
    from src.core.history_import import parse_import
    from tests.test_v12_features import GOOD_REPLY

    ws = app.views["workspace"]
    ws.sheet_form._set("chief_complaints", "Vomiting x 1 day")
    ws.age_entry.insert(0, "50")
    changed = ws.apply_import(parse_import(GOOD_REPLY))
    sheet = ws.sheet_form.get_sheet()
    assert sheet.chief_complaints.startswith("Vomiting x 1 day\nFever with chills")
    assert sheet.vitals["temp"] == "102" and sheet.general_signs["pallor"] == "Present"
    assert ws.age_entry.get() == "50"  # typed age kept
    assert ws.name_entry.get() == "Ramesh Kumar" and ws.sex_var.get() == "Male"
    assert "Name" in changed and "Chief complaints" in changed
    assert ws.sheet_form.import_btn.cget("state") == "normal"


def test_output_panel_list_view_and_full_analysis_toggle(app) -> None:
    from src.ui.widgets import VIEW_FULL, VIEW_LIST
    from tests.test_answer_summary import STEP1

    panel = app.views["workspace"].out1
    shown = lambda: panel.text.get("1.0", "end").strip()  # noqa: E731
    assert panel.view_var.get() == VIEW_LIST

    panel.set_busy(True)
    panel.append("## 1. Critique\n- thinking\n")
    app.update()
    assert "will appear here" in panel.list_view_text()
    panel.append(STEP1[STEP1.index("## 2."):])
    panel.set_busy(False)
    assert shown().startswith("DIFFERENTIAL DIAGNOSIS") and "Full analysis" in shown()
    assert "ECG within" not in shown()
    assert "ECG within" in panel.get_text()  # copy/export always get everything

    panel.view_var.set(VIEW_FULL)
    panel._render()
    assert "ECG within" in shown() and "## 1. Critique" in shown()
    panel.view_var.set(VIEW_LIST)
    panel._render()

    panel.set_text("Unformatted answer without any list.\n[Error] Connection lost")
    assert "No diagnosis list found" in shown() and "Connection lost" in shown()
    panel.clear()
    assert shown() == ""


def test_reports_fill_the_form_and_compare_by_date(app, lab_pdf_factory) -> None:
    from tests.test_report_reader import DAY1, DAY2

    ws = app.views["workspace"]
    ws.new_case(confirm=False)
    grid_value = lambda panel, key: ws.inv_form.panel_grids[panel].value(key)  # noqa: E731
    ws.inv_form.fill_from_report({"CBC": {"hb": "11.1"}}, [])  # the doctor typed Hb first
    ws.parse_files([str(lab_pdf_factory("d1.pdf", [DAY1])), str(lab_pdf_factory("d2.pdf", [DAY2]))])
    pump(app, lambda: ws.parse_handle is None and len(ws.attachments) == 2)
    assert grid_value("CBC", "hb") == "11.1"            # typed value kept
    assert grid_value("CBC", "platelets") == "104000"   # newest report fills the rest
    assert grid_value("Fever panel", "malaria") == "Positive"  # never hidden by a later negative
    _filled, conflicts = ws.inv_form.fill_from_report({"Fever panel": {"malaria": "Negative"}},
                                                      [])
    assert conflicts == ["Malaria parasite (smear / rapid test): you entered Positive, "
                         "report says Negative"]
    assert grid_value("Fever panel", "malaria") == "Positive"
    customs = {n.get(): v.get() for n, v, _u in ws.inv_form.custom_rows}
    assert "P.VIVAX" in customs["Malaria parasite (smear / rapid test) (report)"]
    assert "values read" in ws.file_list.winfo_children()[0].cget("text")

    view = ws.compare_view
    assert view.comparison.dates == ["2026-12-12", "2026-12-13"]
    texts = [w.cget("text") for w in view.table.winfo_children()]
    assert "12-12-2026" in texts and "137000 ▼" in texts and "↓" in texts
    ws.new_case(confirm=False)
    assert view.comparison.is_empty()
