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
    _shared_app.views["workspace"].new_case()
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

    ws.new_case()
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
    assert all(form.tabs.marked[t] for t in ("1 · Complaints", "3 · Vitals & General",
                                             "4 · Systemic Exam"))
    assert not form.tabs.marked["2 · History"]
    form.clear()
    assert form.get_sheet().is_empty()


def test_readonly_output_scrolls_with_arrow_keys(app) -> None:
    ws = app.views["workspace"]
    app.deiconify()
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
    ws.new_case()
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
