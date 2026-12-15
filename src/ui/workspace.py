"""Two-step diagnostic workspace (Step 1 case sheet → Step 2 investigations → final diagnosis).

UI only: every backend call goes through ``AppController`` and returns via the
App's event queue. Nothing on this page is compulsory.
"""

from __future__ import annotations

import logging
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import TYPE_CHECKING, Any

import customtkinter as ctk

from src.config import ALLOWED_ATTACHMENT_EXTENSIONS
from src.core.answer_summary import summarize_step1, summarize_step2
from src.core.case_sheet import CaseSheet
from src.core.controller import TASK_IMPORT_HISTORY, TASK_PARSE, TASK_STEP1, TASK_STEP2
from src.core.history_import import ImportedHistory, merge_into
from src.core.investigations import Investigations
from src.core.report_reader import Comparison, ParsedReport, format_date, merge_reports
from src.core.scores import news2, qsofa
from src.core.worker import STREAM_RESTART, EventType, TaskHandle, WorkerEvent
from src.docs_parser.pdf_extractor import AttachmentBatch, ExtractedDocument
from src.ui.autocomplete import attach
from src.ui.case_sheet_view import CaseSheetForm
from src.ui.feedback import WorkflowStepper, tooltip
from src.ui.investigations_view import InvestigationsForm
from src.ui.keyboard import enable_editable_keys, enable_shorthand, reveal_on_focus
from src.ui.report_compare_view import ReportComparisonView
from src.ui.theme import ThemeConfig as T
from src.ui.widgets import OutputPanel, ask_cloud_confirmation, card, field_label

if TYPE_CHECKING:
    from src.ui.app import App

logger = logging.getLogger(__name__)

SEX_OPTIONS: tuple[str, ...] = ("Male", "Female", "Other")
STATUS_LABELS = {
    "step1_pending": "Step 1 pending",
    "step1_done": "Step 1 done",
    "step2_done": "Finalized",
}
BANNER_TEXT = (
    "⚕ AI Clinical Decision Support — Doctor retains final diagnostic authority. "
    "Suggestions may be wrong; verify independently."
)
TAB_FILES = "Attach files"
TAB_NOTES = "Notes"
TAB_COMPARE = "Compare reports"
IMPORT_BTN_TEXT = "📷 Fill history from photo / PDF…"
WORKFLOW_STEPS: tuple[str, ...] = (
    "Case sheet", "AI differential", "Investigations", "AI final analysis", "Final diagnosis")
ENGINE_DOWN_TEXT = (
    "⚠ The offline AI engine (Ollama) is not responding, so the AI steps will not work. "
    "Wait a minute and click Retry. If it continues: Start menu → "
    "'ClinAssist AI - Repair AI setup'. You can still fill in and save the case sheet.")


def abnormal_labs(inv: Investigations) -> list[str]:
    """Return ``["Hemoglobin 7.2 (Low)", …]`` for flagged lab values."""
    return [f"{r.name} {r.value} ({r.flag})" for r in inv.labs if r.flag]


def critical_vitals_alert(vitals: dict[str, str]) -> str:
    """Return an alert sentence when NEWS2 is High / any single 3 or qSOFA ≥ 2, else ""."""
    n, q = news2(vitals), qsofa(vitals)
    parts: list[str] = []
    if n.components and (n.risk in ("High", "Medium") or n.red_flag):
        parts.append(f"NEWS2 {n.total}{'' if n.complete else '+'} ({n.risk} risk) — "
                     f"{n.response}")
    if q.positive:
        parts.append(f"qSOFA {q.score}/3 — screen for sepsis")
    return " · ".join(parts)


def describe_attachment(doc: ExtractedDocument) -> tuple[str, str]:
    """Return ``(text, color_token)`` describing a parsed attachment for the file list."""
    if not doc.ok:
        return f"✖ {doc.filename} — {doc.error}", "status_err"
    read = doc.lab_report or {}
    if read.get("note"):
        kind = "photo" if doc.file_type == "image" else "PDF"
        return f"⚠ {doc.filename} — {kind}. {read['note']}", "status_warn"
    if read:
        report = ParsedReport.from_dict(read)
        dated = f", dated {format_date(report.report_date)}" if report.report_date else ""
        how = " by the offline AI from the photo — check carefully" if report.method == "ai" \
            else ""
        return f"✔ {doc.filename} — {report.count()} values read{how}{dated}", "status_ok"
    if doc.file_type == "image":
        return f"🖼 {doc.filename} — image (sent to local vision model)", "text_primary"
    if doc.text:
        pages = f"{doc.page_count} page{'s' if doc.page_count != 1 else ''}"
        return f"📄 {doc.filename} — {pages}, {len(doc.text):,} chars", "text_primary"
    return f"📄 {doc.filename} — scanned ({len(doc.images_b64)} page image(s))", "status_warn"


class MainWorkspaceFrame(ctk.CTkScrollableFrame):
    """Stacked Step 1 / Step 2 workflow with streamed output panels."""

    def __init__(self, master: Any, app: App) -> None:
        """Build the workspace and register queue handlers with ``app``."""
        super().__init__(master, fg_color=T.color("bg_primary"), corner_radius=0)
        self.app = app
        self.case_id: int | None = None
        self.case_code: str | None = None
        self.attachments: list[ExtractedDocument] = []
        self.step1_handle: TaskHandle | None = None
        self.step2_handle: TaskHandle | None = None
        self.parse_handle: TaskHandle | None = None
        self.import_handle: TaskHandle | None = None
        suggest = app.controller.suggest_items

        self.grid_columnconfigure(0, weight=1)
        pad = {"padx": 24, "sticky": "ew"}

        # --- banner -----------------------------------------------------
        banner = ctk.CTkFrame(self, fg_color=T.color("banner_bg"), corner_radius=T.CARD_RADIUS,
                              border_width=T.BORDER_WIDTH, border_color=T.color("status_warn"))
        banner.grid(row=0, column=0, pady=(20, 12), **pad)
        ctk.CTkLabel(banner, text=BANNER_TEXT, font=T.font_body(), anchor="w", justify="left",
                     text_color=T.color("text_primary"), wraplength=820).pack(
            fill="x", padx=T.CARD_PADX, pady=8)

        # --- header -----------------------------------------------------
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=1, column=0, pady=(0, 12), **pad)
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text="Diagnostic Workspace", font=T.font_title(), anchor="w",
                     text_color=T.color("text_primary")).grid(row=0, column=0, sticky="w")
        self.case_label = ctk.CTkLabel(header, font=T.font_caption(), anchor="e",
                                       text_color=T.color("text_muted"))
        self.case_label.grid(row=0, column=1, sticky="e", padx=(0, 12))
        new_btn = ctk.CTkButton(header, text="＋ New Case", width=120, command=self.new_case,
                                **T.secondary_button_kwargs())
        new_btn.grid(row=0, column=2, sticky="e")
        tooltip(new_btn, "Clear the form for the next patient (Ctrl+N). Saved cases stay in "
                         "History.")
        self.stepper = WorkflowStepper(header, WORKFLOW_STEPS)
        self.stepper.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        tooltip(self.stepper, "Where you are in this case. Only Step 1 is needed for a "
                              "differential; the rest can be added later, even another day.")

        self.engine_banner = ctk.CTkFrame(self, fg_color=T.color("banner_bg"),
                                          corner_radius=T.CARD_RADIUS,
                                          border_width=T.BORDER_WIDTH,
                                          border_color=T.color("status_err"))
        self.engine_banner.grid(row=2, column=0, pady=(0, 12), padx=24, sticky="ew")
        self.engine_banner.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(self.engine_banner, text=ENGINE_DOWN_TEXT, font=T.font_body(), anchor="w",
                     justify="left", wraplength=760, text_color=T.color("text_primary")).grid(
            row=0, column=0, sticky="ew", padx=T.CARD_PADX, pady=8)
        ctk.CTkButton(self.engine_banner, text="Retry", width=80,
                      command=self.app.check_services, **T.primary_button_kwargs()).grid(
            row=0, column=1, padx=(0, T.CARD_PADX))
        self.engine_banner.grid_remove()
        self._engine_ok: bool | None = None

        # --- step 1 card ------------------------------------------------
        s1, body = card(self, "Step 1 · History & Clinical Examination",
                        "Every field is optional — fill what you have. The name stays on this "
                        "computer; the AI only ever sees age, sex and clinical details.")
        s1.grid(row=3, column=0, pady=(0, 12), **pad)
        demo = ctk.CTkFrame(body, fg_color="transparent")
        demo.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        demo.grid_columnconfigure(2, weight=1)
        field_label(demo, "Patient name (optional) — saved only on this computer, never sent "
                          "to the AI").grid(row=0, column=0, columnspan=3, sticky="w")
        self.name_entry = ctk.CTkEntry(demo, placeholder_text="e.g. Ramesh Patel",
                                       **T.input_kwargs())
        self.name_entry.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(0, 8))
        reveal_on_focus(self.name_entry)
        tooltip(self.name_entry, "For finding the case later in History. It is stored in the "
                                 "local database only and is removed from everything the AI "
                                 "sees, from cloud requests and from the training export.")
        field_label(demo, "Age (years)").grid(row=2, column=0, sticky="w")
        field_label(demo, "Sex").grid(row=2, column=1, sticky="w", padx=(12, 0))
        self.age_entry = ctk.CTkEntry(demo, width=120, placeholder_text="e.g. 54",
                                      **T.input_kwargs())
        self.age_entry.grid(row=3, column=0, sticky="w")
        reveal_on_focus(self.age_entry)
        self.sex_var = ctk.StringVar(value=SEX_OPTIONS[0])
        ctk.CTkSegmentedButton(
            demo, values=list(SEX_OPTIONS), variable=self.sex_var, width=240, height=30,
            font=T.font_body(), selected_color=T.color("accent"),
            selected_hover_color=T.color("accent_hover"),
            unselected_color=T.color("bg_surface_alt"), unselected_hover_color=T.color("border"),
            text_color=T.color("text_primary"), command=lambda _v: self._on_sex_changed(),
        ).grid(row=3, column=1, sticky="w", padx=(12, 0))
        # The quickest start for a written history: same action as the History tab button.
        self.import_top_btn = ctk.CTkButton(demo, text=IMPORT_BTN_TEXT, width=250,
                                            command=self.import_history,
                                            **T.secondary_button_kwargs())
        self.import_top_btn.grid(row=3, column=2, sticky="e")
        tooltip(self.import_top_btn, "Upload a photo (JPG/PNG) or PDF of the written history. "
                                     "The offline AI reads it on this computer and fills the "
                                     "case sheet after you check what it read.")

        self.sheet_form = CaseSheetForm(body, suggest, on_import=self.import_history)
        self.sheet_form.grid(row=1, column=0, sticky="ew")
        self.step1_btn = ctk.CTkButton(body, text="Run Step 1 Differential", width=220,
                                       command=self.run_step1, **T.primary_button_kwargs())
        self.step1_btn.grid(row=2, column=0, sticky="w", pady=(14, 0))
        tooltip(self.step1_btn, "Ask the offline AI for a differential diagnosis and a critique "
                                "of your working diagnosis (Ctrl+Enter). Takes ~30–60 s. The "
                                "case is saved automatically.")

        self.out1 = OutputPanel(self, "Step 1 · AI Differential & Anchoring Critique",
                                on_copy=lambda: self.copy_output(self.out1),
                                on_export=self.export_report,
                                on_stop=lambda: self._stop(self.step1_handle),
                                summarize=summarize_step1)
        self.out1.grid(row=4, column=0, pady=(0, 20), **pad)

        # --- step 2 card ------------------------------------------------
        s2, body2 = card(self, "Step 2 · Investigations & Refinement",
                         "Type report values (e.g. from the patient's phone), attach PDF/images, "
                         "or both — any tab, any combination, nothing compulsory.")
        s2.grid(row=5, column=0, pady=(0, 12), **pad)
        self.s2_card = s2
        self.inv_form = InvestigationsForm(body2, suggest, self.sex_var.get)
        self.inv_form.grid(row=0, column=0, sticky="ew")

        files_tab = self.inv_form.add_tab(TAB_FILES)
        drop = ctk.CTkFrame(files_tab, fg_color=T.color("bg_surface_alt"),
                            corner_radius=T.CONTROL_RADIUS, border_width=T.BORDER_WIDTH,
                            border_color=T.color("border"))
        drop.grid(row=0, column=0, sticky="ew")
        drop.grid_columnconfigure(0, weight=1)
        self.add_files_btn = ctk.CTkButton(drop, text="📎 Add Lab Reports…", width=180,
                                           command=self.add_files, **T.secondary_button_kwargs())
        self.add_files_btn.grid(row=0, column=0, pady=(12, 4))
        tooltip(self.add_files_btn, "Attach lab-report PDFs or photos (PNG/JPG). Text is read "
                                    "on this computer; nothing is uploaded.")
        self.parse_status = ctk.CTkLabel(drop, text="No files attached. PDF, PNG, JPG · max "
                                                    "25 MB each.", font=T.font_caption(),
                                         text_color=T.color("text_muted"))
        self.parse_status.grid(row=1, column=0, pady=(0, 8))
        self.file_list = ctk.CTkFrame(drop, fg_color="transparent")
        self.file_list.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 8))
        self.file_list.grid_columnconfigure(0, weight=1)

        notes_tab = self.inv_form.add_tab(TAB_NOTES)
        field_label(notes_tab, "Deeper diagnosis / follow-up clinical notes").grid(
            row=0, column=0, sticky="w")
        self.notes_box = ctk.CTkTextbox(notes_tab, height=100, wrap="word", **T.input_kwargs())
        self.notes_box.grid(row=1, column=0, sticky="ew")
        enable_editable_keys(self.notes_box)
        enable_shorthand(self.notes_box)
        attach(self.notes_box, "step2_notes", suggest)
        self.notes_box._textbox.bind(  # noqa: SLF001
            "<KeyRelease>", lambda _e: self._mark_step2_tabs(), add="+")

        compare_tab = self.inv_form.add_tab(TAB_COMPARE)
        compare_tab.grid_columnconfigure(0, weight=1)
        self.compare_view = ReportComparisonView(compare_tab, on_refresh=self.refresh_comparison)
        self.compare_view.grid(row=0, column=0, sticky="ew")
        form_tabs_changed = self.inv_form.tabs.on_change

        def _tab_changed(name: str) -> None:
            if form_tabs_changed:
                form_tabs_changed(name)
            if name == TAB_COMPARE:
                self.refresh_comparison()

        self.inv_form.tabs.on_change = _tab_changed

        self.step2_btn = ctk.CTkButton(body2, text="Run Step 2 Final Analysis", width=220,
                                       command=self.run_step2, **T.primary_button_kwargs())
        self.step2_btn.grid(row=1, column=0, sticky="w", pady=(14, 0))
        tooltip(self.step2_btn, "Re-rank the Step 1 differentials using the reports and notes "
                                "you entered (Ctrl+Enter). Any tab, any amount — nothing is "
                                "compulsory.")

        self.out2 = OutputPanel(self, "Step 2 · Bayesian Update & Final Suggested Diagnosis",
                                on_copy=lambda: self.copy_output(self.out2),
                                on_export=self.export_report,
                                on_stop=lambda: self._stop(self.step2_handle),
                                summarize=summarize_step2)
        self.out2.grid(row=6, column=0, pady=(0, 12), **pad)

        # --- final diagnosis --------------------------------------------
        fd, body3 = card(self, "Final Diagnosis (confirmed by you)",
                         "Saved with the case as the label for training your offline model. "
                         "Can be added or changed at any time, e.g. after follow-up.")
        fd.grid(row=7, column=0, pady=(0, 24), **pad)
        self.final_card = fd
        body3.grid_columnconfigure(0, weight=1)
        self.final_entry = ctk.CTkEntry(body3, placeholder_text="e.g. Dengue fever with "
                                                                "thrombocytopenia",
                                        **T.input_kwargs())
        self.final_entry.grid(row=0, column=0, sticky="ew")
        attach(self.final_entry, "final_diagnosis", suggest)
        reveal_on_focus(self.final_entry)
        self.final_btn = ctk.CTkButton(body3, text="Save Final Diagnosis", width=180,
                                       command=self.save_final_diagnosis,
                                       **T.primary_button_kwargs())
        self.final_btn.grid(row=0, column=1, padx=(10, 0))
        tooltip(self.final_btn, "Your confirmed diagnosis. It is the 'correct answer' used to "
                                "measure and train the offline model — please fill it after "
                                "follow-up.")
        self.final_entry.bind("<Return>", lambda _e: self.save_final_diagnosis(), add="+")
        self.final_status = ctk.CTkLabel(body3, text="", font=T.font_caption(), anchor="w",
                                         text_color=T.color("text_muted"))
        self.final_status.grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))

        app.register_handler(TASK_STEP1, self._on_step1_event)
        app.register_handler(TASK_STEP2, self._on_step2_event)
        app.register_handler(TASK_PARSE, self._on_parse_event)
        app.register_handler(TASK_IMPORT_HISTORY, self._on_import_event)
        self._refresh_state()

    # ================================================================ helpers
    @staticmethod
    def _text(box: ctk.CTkTextbox) -> str:
        return box.get("1.0", "end").strip()

    @staticmethod
    def _set_box(box: ctk.CTkTextbox, text: str) -> None:
        box.delete("1.0", "end")
        if text:
            box.insert("1.0", text)

    @staticmethod
    def _set_entry(entry: ctk.CTkEntry, text: str) -> None:
        entry.delete(0, "end")
        if text:
            entry.insert(0, text)

    def _busy(self) -> bool:
        return any(h is not None and h.is_running
                   for h in (self.step1_handle, self.step2_handle, self.parse_handle))

    def _refresh_state(self, status: str | None = None) -> None:
        busy = self._busy()
        self.step1_btn.configure(state="disabled" if busy else "normal")
        self.step2_btn.configure(state="disabled" if busy or not self.case_id else "normal")
        self.add_files_btn.configure(state="disabled" if busy else "normal")
        self.final_btn.configure(state="normal" if self.case_id else "disabled")
        if self.case_code:
            label = STATUS_LABELS.get(status or "", status or "")
            self.case_label.configure(text=f"{self.case_code}  ·  {label}" if label
                                      else self.case_code)
        else:
            self.case_label.configure(text="New case (not yet saved)")
        if status:
            self._status = status
        self._update_disclosure()
        self._update_stepper()

    _status: str = ""

    def _update_disclosure(self) -> None:
        """Show each section only when it is useful, so the page stays short."""
        show_out1 = bool(self.case_id or self.out1.get_text()
                         or (self.step1_handle is not None and self.step1_handle.is_running))
        show_case = bool(self.case_id)
        for widget, show in ((self.out1, show_out1), (self.s2_card, show_case),
                             (self.out2, show_case and bool(self.out2.get_text() or (
                                 self.step2_handle is not None and self.step2_handle.is_running))),
                             (self.final_card, show_case)):
            if show and not widget.winfo_manager():
                widget.grid()
            elif not show and widget.winfo_manager():
                widget.grid_remove()

    def _update_stepper(self) -> None:
        done: set[int] = set()
        sheet_filled = not self.sheet_form.get_sheet().is_empty()
        if sheet_filled or self.case_id:
            done.add(0)
        if self.case_id and self.out1.get_text() and self._status != "step1_pending":
            done.add(1)
        inv_filled = (not self.inv_form.get_investigations().is_empty()
                      or bool(self._text(self.notes_box)) or any(d.ok for d in self.attachments))
        if inv_filled or self._status == "step2_done":
            done.add(2)
        if self._status == "step2_done":
            done.add(3)
        if self.final_entry.get().strip() and self.case_id:
            done.add(4)
        current = next((i for i in range(len(WORKFLOW_STEPS)) if i not in done),
                       len(WORKFLOW_STEPS) - 1)
        self.stepper.set_state(done, current)

    def set_engine_status(self, ok: bool) -> None:
        """Show / hide the 'AI engine not running' alert (called by the App)."""
        if ok == self._engine_ok:
            return
        was_down = self._engine_ok is False
        self._engine_ok = ok
        if ok:
            self.engine_banner.grid_remove()
            if was_down:
                self.app.notify("The offline AI engine is running again.", "success")
        else:
            self.engine_banner.grid()

    def has_unsaved_input(self) -> bool:
        """True when the form holds data that has not yet been saved as a case."""
        return self.case_id is None and (
            not self.sheet_form.get_sheet().is_empty() or bool(self.age_entry.get().strip())
            or bool(self.name_entry.get().strip()))

    def _stop(self, handle: TaskHandle | None) -> None:
        if handle is not None and handle.is_running:
            handle.cancel()

    def _on_sex_changed(self) -> None:
        self.inv_form.on_sex_changed()
        self.refresh_comparison()

    def refresh_comparison(self) -> None:
        """Redraw the date-wise report comparison (saved reports + files attached now)."""
        try:
            table = self.app.controller.report_comparison(self.case_id, self.current_batch(),
                                                          self.sex_var.get())
        except Exception:  # noqa: BLE001 - a broken old record must not break the page
            logger.exception("Report comparison failed")
            self.app.notify("Could not build the report comparison for this case.", "warning")
            return
        self.compare_view.show(table)
        self.inv_form.tabs.mark(TAB_COMPARE, not table.is_empty())

    def _mark_step2_tabs(self) -> None:
        self.inv_form.tabs.mark(TAB_FILES, any(d.ok for d in self.attachments))
        self.inv_form.tabs.mark(TAB_NOTES, bool(self._text(self.notes_box)))

    def collect_step1(self) -> dict[str, Any]:
        """Return the Step 1 form values as a dict for the controller."""
        return {
            "case_id": self.case_id,
            "patient_name": self.name_entry.get().strip(),
            "age": self.age_entry.get().strip(),
            "sex": self.sex_var.get(),
            "case_sheet": self.sheet_form.get_sheet(),
        }

    def current_batch(self) -> AttachmentBatch:
        """Return successfully parsed attachments as a batch."""
        return AttachmentBatch(documents=[d for d in self.attachments if d.ok])

    # ================================================================ actions
    def new_case(self, confirm: bool = True) -> None:
        """Reset the workspace for a new anonymous case."""
        if confirm and not self._busy() and self.has_unsaved_input() and not messagebox.askyesno(
                "Discard this case?",
                "This case sheet has not been saved yet (it is saved when you run Step 1).\n\n"
                "Clear it and start a new case?", icon="warning"):
            return
        if self._busy():
            if not messagebox.askyesno("Stop current analysis?",
                                       "An analysis is running. Stop it and start a new case?"):
                return
            for h in (self.step1_handle, self.step2_handle, self.parse_handle):
                self._stop(h)
        self.case_id = None
        self.case_code = None
        self._status = ""
        self.attachments = []
        self._set_entry(self.name_entry, "")
        self._set_entry(self.age_entry, "")
        self.sex_var.set(SEX_OPTIONS[0])
        self.sheet_form.clear()
        self.inv_form.clear()
        self._set_box(self.notes_box, "")
        self._set_entry(self.final_entry, "")
        self.final_status.configure(text="")
        for panel in (self.out1, self.out2):
            panel.clear()
            panel.set_status("Idle")
        self._render_files()
        self.compare_view.show(Comparison())
        self.inv_form.tabs.mark(TAB_COMPARE, False)
        self._refresh_state()
        canvas = getattr(self, "_parent_canvas", None)  # CTkScrollableFrame internal
        if canvas is not None:
            canvas.yview_moveto(0)

    def _confirm_cloud(self, preview_fn: Any) -> bool | None:
        """If cloud mode is active, show the privacy dialog. None = cancelled."""
        if not self.app.controller.uses_cloud:
            return False
        try:
            result = preview_fn()
        except ValueError as exc:
            messagebox.showwarning("Check inputs", str(exc))
            return None
        return True if ask_cloud_confirmation(self.winfo_toplevel(), result) else None

    def run_step1(self) -> None:
        """Validate inputs (before_ai_request) and start Step 1 in a worker thread."""
        data = self.collect_step1()
        ctrl = self.app.controller
        try:
            ctrl.validate_step1(data)
        except ValueError as exc:
            messagebox.showwarning("Check inputs", str(exc))
            return
        confirmed = self._confirm_cloud(lambda: ctrl.preview_step1_cloud(data))
        if confirmed is None:
            return
        self.out1.clear()
        alert = critical_vitals_alert(data["case_sheet"].to_dict()["vitals"])
        if alert:
            self.app.notify(f"Clinical alert: {alert}", "error", 12000)
        self.out1.set_busy(True, "Working…")
        self.out1.grid()
        try:
            self.step1_handle = ctrl.run_step1_async(data, self.app.events, confirmed)
        except ValueError as exc:
            self.out1.set_busy(False, "Idle")
            messagebox.showwarning("Check inputs", str(exc))
            return
        self._refresh_state()

    def run_step2(self) -> None:
        """Start the Step 2 Bayesian refinement for the current case."""
        if not self.case_id:
            messagebox.showinfo("Step 1 first", "Run Step 1 to create the case first.")
            return
        notes = self._text(self.notes_box)
        batch = self.current_batch()
        inv = self.inv_form.get_investigations()
        if not (notes or batch.documents or not inv.is_empty()):
            messagebox.showwarning("Nothing new",
                                   "Enter at least one report value, attach a file or write "
                                   "a clinical note.")
            return
        ctrl = self.app.controller
        case_id = self.case_id
        confirmed = self._confirm_cloud(
            lambda: ctrl.preview_step2_cloud(case_id, notes, batch, inv))
        if confirmed is None:
            return
        self.out2.clear()
        flagged = abnormal_labs(inv)
        if flagged:
            more = f" and {len(flagged) - 4} more" if len(flagged) > 4 else ""
            listed = "; ".join(flagged[:4]) + more
            self.app.notify(f"{len(flagged)} abnormal lab value(s): {listed}",
                            "warning", 10000)
        self.out2.set_busy(True, "Working…")
        self.out2.grid()
        try:
            self.step2_handle = ctrl.run_step2_async(case_id, notes, batch, self.app.events,
                                                     confirmed, investigations=inv)
        except ValueError as exc:
            self.out2.set_busy(False, "Idle")
            messagebox.showwarning("Check inputs", str(exc))
            return
        self._refresh_state()

    def save_final_diagnosis(self) -> None:
        """Store the doctor-confirmed final diagnosis for the current case."""
        if not self.case_id:
            return
        text = self.final_entry.get().strip()
        try:
            self.app.controller.set_patient_name(self.case_id, self.name_entry.get())
            self.app.controller.set_final_diagnosis(self.case_id, text)
        except Exception as exc:  # noqa: BLE001 - show any storage failure to the doctor
            messagebox.showerror("Not saved", str(exc))
            return
        self.final_status.configure(
            text="✔ Final diagnosis saved." if text else "Final diagnosis cleared.",
            text_color=T.color("status_ok"))
        self.app.notify(f"Final diagnosis saved for {self.case_code}." if text else
                        "Final diagnosis cleared.", "success")
        self._refresh_state()
        self.app.on_case_saved()

    def add_files(self) -> None:
        """Pick lab reports and parse them off the UI thread (on_pdf_ingested)."""
        patterns = " ".join(f"*{e}" for e in ALLOWED_ATTACHMENT_EXTENSIONS)
        paths = filedialog.askopenfilenames(
            title="Attach lab / test reports",
            filetypes=[("Lab reports", patterns), ("PDF", "*.pdf"),
                       ("Images", "*.png *.jpg *.jpeg")],
        )
        if paths:
            self.parse_files(list(paths))

    # ------------------------------------------------------ history import
    def import_history(self, paths: list[str] | None = None) -> None:
        """Pick a photo / PDF of a written history and let the offline AI read it."""
        if self.import_handle is not None:
            self.app.notify("Still reading the previous page — please wait.", "info")
            return
        if paths is None:
            paths = list(filedialog.askopenfilenames(
                title="Choose a photo or PDF of the patient's history",
                filetypes=[("Photo or PDF", "*.jpg *.jpeg *.png *.pdf"),
                           ("Images", "*.jpg *.jpeg *.png"), ("PDF", "*.pdf")]))
        if not paths:
            return
        self.import_handle = self.app.controller.import_history_async(paths, self.app.events)
        self._set_import_buttons(False)
        self.app.notify("Reading the page on this computer… about 1–2 minutes. You can keep "
                        "typing meanwhile.", "info", 6000)

    def _set_import_buttons(self, ready: bool) -> None:
        for btn, text in ((self.sheet_form.import_btn, "📷 Fill from photo / PDF…"),
                          (self.import_top_btn, IMPORT_BTN_TEXT)):
            btn.configure(state="normal" if ready else "disabled",
                          text=text if ready else "⏳ Reading page…")

    def _on_import_event(self, ev: WorkerEvent) -> None:
        if ev.type == EventType.STATUS_UPDATE and isinstance(ev.payload, str):
            self._set_import_buttons(False)
            return
        if ev.type not in (EventType.TASK_COMPLETE, EventType.TASK_ERROR):
            return
        self.import_handle = None
        self._set_import_buttons(True)
        if ev.type == EventType.TASK_ERROR:
            if not ev.payload.get("cancelled"):
                self.app.notify(ev.payload["message"], "error", 8000)
            return
        result: ImportedHistory = ev.payload
        if ask_import_review(self, result):
            self.apply_import(result)

    def apply_import(self, result: ImportedHistory) -> list[str]:
        """Put an imported history into the form (adds to what is typed; never erases)."""
        merged, changed = merge_into(self.sheet_form.get_sheet(), result.sheet)
        self.sheet_form.set_sheet(merged)
        if result.patient_name and not self.name_entry.get().strip():
            self.name_entry.insert(0, result.patient_name)
            changed.insert(0, "Name")
        if result.age and not self.age_entry.get().strip():
            self.age_entry.insert(0, result.age)
            changed.insert(0, "Age")
        if result.sex and result.sex in SEX_OPTIONS and self.sex_var.get() == SEX_OPTIONS[0]:
            self.sex_var.set(result.sex)
        self._refresh_state()
        if changed:
            self.app.notify("Filled from the page: " + ", ".join(changed) + ". Please check "
                            "every field — the AI can misread handwriting.", "success", 8000)
        else:
            self.app.notify("Nothing new on the page — the form already had all of it.", "info")
        return changed

    def parse_files(self, paths: list[str]) -> None:
        """Start background parsing of ``paths``."""
        existing = {d.path for d in self.attachments}
        new = [p for p in paths if str(Path(p)) not in existing]
        if not new:
            return
        self.parse_status.configure(text=f"Reading {len(new)} file(s)…",
                                    text_color=T.color("text_muted"))
        self.parse_handle = self.app.controller.parse_attachments_async(new, self.app.events)
        self._refresh_state()

    def remove_attachment(self, index: int) -> None:
        """Remove an attachment from the list."""
        if 0 <= index < len(self.attachments):
            del self.attachments[index]
            self._render_files()
            self.refresh_comparison()

    def _render_files(self) -> None:
        for child in self.file_list.winfo_children():
            child.destroy()
        for i, doc in enumerate(self.attachments):
            text, token = describe_attachment(doc)
            ctk.CTkLabel(self.file_list, text=text, font=T.font_caption(), anchor="w",
                         text_color=T.color(token)).grid(row=i, column=0, sticky="ew")
            ctk.CTkButton(self.file_list, text="Remove", width=70,
                          command=lambda i=i: self.remove_attachment(i),
                          **{**T.secondary_button_kwargs(), "height": 22,
                             "font": T.font_caption()}).grid(row=i, column=1, padx=(8, 0),
                                                             pady=2)
        ok = sum(d.ok for d in self.attachments)
        if self.attachments:
            self.parse_status.configure(
                text=f"{ok} of {len(self.attachments)} file(s) ready for Step 2.",
                text_color=T.color("text_muted"))
        else:
            self.parse_status.configure(text="No files attached. PDF, PNG, JPG · max 25 MB "
                                             "each.", text_color=T.color("text_muted"))
        self._mark_step2_tabs()

    def copy_output(self, panel: OutputPanel) -> None:
        """Copy a panel's text to the Windows clipboard."""
        text = panel.get_text()
        if not text:
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        panel.set_status("Copied to clipboard", "status_ok")
        self.app.notify("AI answer copied — paste it with Ctrl+V.", "success")

    def export_report(self) -> None:
        """Export the full two-step case report to a Markdown/text file."""
        if not self.case_id:
            messagebox.showinfo("No case", "Run Step 1 first; the case is saved automatically.")
            return
        path = filedialog.asksaveasfilename(
            title="Export case report", defaultextension=".md",
            initialfile=f"{self.case_code or 'case'}.md",
            filetypes=[("Markdown", "*.md"), ("Text", "*.txt")],
        )
        if not path:
            return
        try:
            out = self.app.controller.export_case_markdown(self.case_id, path)
        except (OSError, LookupError) as exc:
            messagebox.showerror("Export failed", str(exc))
            return
        self.app.notify(f"Report saved: {out}", "success", 8000)

    # ================================================================ load
    def load_case(self, full: dict[str, Any]) -> None:
        """Populate the workspace from a stored case thread (History → Open)."""
        case, s1, s2 = full["case"], full["step1"], full["step2"]
        self.new_case(confirm=False)
        self.case_id = case["id"]
        self.case_code = case["case_code"]
        self._set_entry(self.name_entry, case.get("patient_name") or "")
        self._set_entry(self.age_entry, "" if case["age"] is None else str(case["age"]))
        self.sex_var.set(case["sex"] if case["sex"] in SEX_OPTIONS else SEX_OPTIONS[0])
        if s1:
            sheet_data = s1.get("case_sheet") or {}
            sheet = (CaseSheet.from_dict(sheet_data) if sheet_data else
                     CaseSheet.from_legacy(s1["symptoms"], s1["exam_findings"],
                                           s1["probable_diagnosis"]))
            self.sheet_form.set_sheet(sheet)
            self.out1.set_text(s1["ai_differential_response"])
            self.out1.set_status(f"Saved · {s1['model_used']} · {s1['created_at']}")
        if s2:
            self.inv_form.set_investigations(Investigations.from_dict(s2.get("investigations")))
            self._set_box(self.notes_box, s2["deeper_diagnosis_notes"])
            self.out2.set_text(s2["ai_final_response"])
            self.out2.set_status(f"Saved · {s2['model_used']} · {s2['created_at']}")
            names = ", ".join(f["filename"] for f in s2["attached_files"])
            if names:
                self.parse_status.configure(
                    text=f"Previously analysed: {names} (re-attach to run Step 2 again)")
            self._mark_step2_tabs()
        self._set_entry(self.final_entry, case.get("final_diagnosis") or "")
        self._refresh_state(case["status"])
        self.refresh_comparison()

    # ================================================================ events
    def _on_step1_event(self, ev: WorkerEvent) -> None:
        if ev.type == EventType.STREAM_CHUNK:
            self.out1.append(ev.payload)
            if ev.payload != STREAM_RESTART:
                self.out1.set_status("Streaming…", "accent")
        elif ev.type == EventType.STATUS_UPDATE:
            if isinstance(ev.payload, dict) and ev.payload.get("event") == "case_ready":
                self.case_id = ev.payload["case_id"]
                self.case_code = ev.payload["case_code"]
                self._refresh_state("step1_pending")
            elif isinstance(ev.payload, str):
                self.out1.set_status(ev.payload)
        elif ev.type == EventType.TASK_COMPLETE:
            self.out1.set_busy(False)
            self.out1.set_status("Complete · saved to local database", "status_ok")
            self.step1_handle = None
            self._refresh_state("step1_done")
            self.app.notify(f"Step 1 done — saved as {self.case_code}. Read the answer, then add "
                            "reports in Step 2 when you have them.", "success", 7000)
            self.inv_form.focus_first()
            self.app.on_case_saved()
        elif ev.type == EventType.TASK_ERROR:
            self._on_error(self.out1, ev.payload)
            self.step1_handle = None
            self._refresh_state()

    def _on_step2_event(self, ev: WorkerEvent) -> None:
        if ev.type == EventType.STREAM_CHUNK:
            self.out2.append(ev.payload)
            if ev.payload != STREAM_RESTART:
                self.out2.set_status("Streaming…", "accent")
        elif ev.type == EventType.STATUS_UPDATE and isinstance(ev.payload, str):
            self.out2.set_status(ev.payload)
        elif ev.type == EventType.TASK_COMPLETE:
            self.out2.set_busy(False)
            self.out2.set_status("Complete · case finalized and saved", "status_ok")
            self.step2_handle = None
            self._refresh_state("step2_done")
            self.refresh_comparison()
            self.app.notify("Step 2 done. Please confirm the final diagnosis at the bottom "
                            "(it trains your model).", "success", 7000)
            self.final_entry.focus_set()
            self.app.on_case_saved()
        elif ev.type == EventType.TASK_ERROR:
            self._on_error(self.out2, ev.payload)
            self.step2_handle = None
            self._refresh_state()

    def _on_parse_event(self, ev: WorkerEvent) -> None:
        if ev.type == EventType.STATUS_UPDATE and isinstance(ev.payload, str):
            self.parse_status.configure(text=ev.payload)
        elif ev.type == EventType.TASK_COMPLETE:
            docs = ev.payload.documents
            self.attachments.extend(docs)
            self.parse_handle = None
            self._render_files()
            self.apply_report_values(docs)
            self.refresh_comparison()
            self._refresh_state()
        elif ev.type == EventType.TASK_ERROR:
            self.parse_handle = None
            self.parse_status.configure(text=ev.payload["message"],
                                        text_color=T.color("status_err"))
            self._refresh_state()

    def apply_report_values(self, docs: list[ExtractedDocument]) -> int:
        """Fill the lab form with the values read from newly attached reports."""
        reports = self.app.controller.batch_reports(AttachmentBatch(documents=list(docs)))
        if not reports:
            return 0
        merged = merge_reports(reports)
        filled, conflicts = self.inv_form.fill_from_report(merged.values, merged.others)
        from_photo = any(r.method == "ai" for r in reports)
        if conflicts:
            more = f" (+{len(conflicts) - 3} more)" if len(conflicts) > 3 else ""
            self.app.notify("Report differs from what you typed — your value was kept: "
                            + "; ".join(conflicts[:3]) + more, "warning", 15000)
        if filled:
            self.app.notify(
                f"Filled {filled} value(s) from {len(reports)} report(s) into “Lab values”"
                + (" — some were read from a photo by the AI, so check them carefully"
                   if from_photo else " — please check them against the report")
                + ". Values you had typed were kept.", "success", 9000)
        else:
            self.app.notify("The report values are already in the form.", "info")
        return filled

    def _on_error(self, panel: OutputPanel, payload: dict[str, Any]) -> None:
        panel.set_busy(False)
        if payload.get("cancelled"):
            panel.set_status("Stopped — partial output not saved", "status_warn")
            self.app.notify("AI stopped. Nothing from this run was saved.", "warning")
            return
        panel.set_status("Error", "status_err")
        panel.append(f"\n\n[Error] {payload['message']}")
        messagebox.showerror("Analysis failed", payload["message"])


def ask_import_review(parent: Any, result: ImportedHistory) -> bool:
    """Show what the AI read from the page and ask before filling the form."""
    lines = result.summary_lines()
    preview = "\n".join(f"• {ln}" for ln in lines[:14])
    if len(lines) > 14:
        preview += f"\n… and {len(lines) - 14} more"
    return messagebox.askyesno(
        "Fill the form from this page?",
        "The offline AI read this from the page:\n\n" + preview +
        "\n\nAdd it to the form? (Nothing you typed is erased.) Check every field "
        "afterwards — handwriting can be misread.", parent=parent)
