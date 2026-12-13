"""Searchable case library backed by SQLite (via the controller, off the UI thread)."""

from __future__ import annotations

from tkinter import messagebox
from typing import TYPE_CHECKING, Any

import customtkinter as ctk

from src.core.controller import TASK_SEARCH
from src.core.worker import EventType, WorkerEvent
from src.ui.case_review import CaseReviewWindow, diagnosis_changed
from src.ui.feedback import tooltip
from src.ui.theme import ThemeConfig as T

if TYPE_CHECKING:
    from src.ui.app import App

STATUS_FILTERS: dict[str, str | None] = {
    "All": None,
    "Step 1 Done": "step1_done",
    "Finalized": "step2_done",
}
STATUS_PILLS: dict[str, tuple[str, str]] = {
    "step1_pending": ("Pending", "text_muted"),
    "step1_done": ("Step 1 Done", "status_warn"),
    "step2_done": ("Finalized", "status_ok"),
}
SEARCH_DEBOUNCE_MS = 300


def format_case_row(row: dict[str, Any]) -> dict[str, str]:
    """Return display strings for a ``search_cases`` row."""
    created = str(row.get("updated_at") or row.get("created_at") or "")
    date = created.replace("T", " ")[:16]
    age = row.get("age")
    demo = f"{age if age is not None else '?'} · {row.get('sex') or '?'}"
    if (row.get("patient_name") or "").strip():
        demo = f"{row['patient_name'].strip()} · {demo}"
    dx = (row.get("probable_diagnosis") or "—").strip() or "—"
    if len(dx) > 60:
        dx = dx[:57] + "…"
    pill, token = STATUS_PILLS.get(str(row.get("status")), (str(row.get("status")), "text_muted"))
    final = (row.get("final_diagnosis") or "").strip()
    if len(final) > 60:
        final = final[:57] + "…"
    return {"date": date, "code": str(row.get("case_code", "")), "demo": demo, "dx": dx,
            "status": pill, "status_token": token, "final": final,
            "changed": diagnosis_changed(row.get("probable_diagnosis"),
                                         row.get("final_diagnosis"))}


def library_stats(rows: list[dict[str, Any]]) -> str:
    """One-line summary of the listed cases for the History footer."""
    confirmed = sum(bool((r.get("final_diagnosis") or "").strip()) for r in rows)
    changed = sum(diagnosis_changed(r.get("probable_diagnosis"), r.get("final_diagnosis"))
                  for r in rows)
    return (f"{len(rows)} case(s) · {confirmed} with your confirmed final diagnosis · "
            f"{changed} where the final diagnosis differed from the working diagnosis")


class HistoryFrame(ctk.CTkFrame):
    """Search bar, status filter and a scrollable list of saved cases."""

    def __init__(self, master: Any, app: App) -> None:
        """Build the view and register the search handler."""
        super().__init__(master, fg_color=T.color("bg_primary"), corner_radius=0)
        self.app = app
        self._debounce: str | None = None
        self.rows: list[dict[str, Any]] = []
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(self, text="Case History / Library", font=T.font_title(), anchor="w",
                     text_color=T.color("text_primary")).grid(
            row=0, column=0, sticky="ew", padx=24, pady=(24, 12))

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 12))
        bar.grid_columnconfigure(0, weight=1)
        self.search_entry = ctk.CTkEntry(
            bar, placeholder_text="Search name, case code, diagnosis or symptoms…",
            **T.input_kwargs())
        self.search_entry.grid(row=0, column=0, sticky="ew")
        self.search_entry.bind("<KeyRelease>", lambda _e: self._schedule_search())
        self.filter_var = ctk.StringVar(value="All")
        ctk.CTkSegmentedButton(
            bar, values=list(STATUS_FILTERS), variable=self.filter_var,
            command=lambda _v: self.refresh(), font=T.font_body(),
            selected_color=T.color("accent"), selected_hover_color=T.color("accent_hover"),
        ).grid(row=0, column=1, padx=(12, 0))
        self.study_var = ctk.BooleanVar(value=False)
        study = ctk.CTkCheckBox(bar, text="Learning cases only", variable=self.study_var,
                                command=lambda: self.render(self.all_rows), font=T.font_body(),
                                fg_color=T.color("accent"), hover_color=T.color("accent_hover"))
        study.grid(row=0, column=2, padx=(12, 0))
        tooltip(study, "Show only cases where your confirmed final diagnosis differed from "
                       "the first working diagnosis — the most useful cases to study.")
        self.all_rows: list[dict[str, Any]] = []

        self.list_frame = ctk.CTkScrollableFrame(self, **T.card_kwargs())
        self.list_frame.grid(row=2, column=0, sticky="nsew", padx=24, pady=(0, 12))
        self.list_frame.grid_columnconfigure(1, weight=1)
        self.count_label = ctk.CTkLabel(self, text="", font=T.font_caption(), anchor="w",
                                        text_color=T.color("text_muted"))
        self.count_label.grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 16))

        app.register_handler(TASK_SEARCH, self._on_search_event)

    def _schedule_search(self) -> None:
        if self._debounce is not None:
            self.after_cancel(self._debounce)
        self._debounce = self.after(SEARCH_DEBOUNCE_MS, self.refresh)

    def refresh(self) -> None:
        """Run the search in a worker thread."""
        self._debounce = None
        self.count_label.configure(text="Searching…")
        self.app.controller.search_cases_async(
            self.search_entry.get().strip(), STATUS_FILTERS[self.filter_var.get()],
            self.app.events,
        )

    def _on_search_event(self, ev: WorkerEvent) -> None:
        if ev.type == EventType.TASK_COMPLETE:
            self.all_rows = list(ev.payload)
            self.render(self.all_rows)
        elif ev.type == EventType.TASK_ERROR:
            self.count_label.configure(text=ev.payload["message"],
                                       text_color=T.color("status_err"))

    def render(self, rows: list[dict[str, Any]]) -> None:
        """Rebuild the case list (applying the 'learning cases only' filter)."""
        if self.study_var.get():
            rows = [r for r in rows if format_case_row(r)["changed"]]
        self.rows = rows
        for child in self.list_frame.winfo_children():
            child.destroy()
        if not rows:
            ctk.CTkLabel(self.list_frame, text="No saved cases match.", font=T.font_body(),
                         text_color=T.color("text_muted")).grid(row=0, column=0, columnspan=5,
                                                                pady=24)
        for i, row in enumerate(rows):
            f = format_case_row(row)
            ctk.CTkLabel(self.list_frame, text=f"{f['code']}\n{f['date']}", justify="left",
                         font=T.font_caption(), anchor="w",
                         text_color=T.color("text_muted")).grid(row=i, column=0, sticky="w",
                                                               padx=(12, 16), pady=6)
            dx_line = f"Working: {f['dx']}"
            if f["final"]:
                dx_line += f"   →   Final: {f['final']}"
                if f["changed"]:
                    dx_line += "   ⚑ changed"
            ctk.CTkLabel(self.list_frame, text=f"{dx_line}\n{f['demo']}", justify="left",
                         font=T.font_body(), anchor="w",
                         text_color=T.color("text_primary")).grid(row=i, column=1, sticky="ew")
            ctk.CTkLabel(self.list_frame, text=f"● {f['status']}", font=T.font_caption(),
                         text_color=T.color(f["status_token"])).grid(row=i, column=2, padx=12)
            review = ctk.CTkButton(self.list_frame, text="Review", width=80,
                                   command=lambda i=i: self.review(i),
                                   **T.primary_button_kwargs())
            review.grid(row=i, column=3, padx=4)
            if i == 0:
                tooltip(review, "Read the whole case (history, AI answers, reports, final "
                                "diagnosis) for study. ← → move between cases.")
            ctk.CTkButton(self.list_frame, text="Open in Workspace", width=140,
                          command=lambda cid=row["id"]: self.app.open_case(cid),
                          **T.secondary_button_kwargs()).grid(row=i, column=5, padx=4)
            ctk.CTkButton(self.list_frame, text="Delete", width=70,
                          command=lambda r=row: self.delete(r),
                          **{**T.secondary_button_kwargs(),
                             "text_color": T.color("status_err")}).grid(
                row=i, column=6, padx=(4, 12))
        self.count_label.configure(text=library_stats(rows), text_color=T.color("text_muted"))

    def review(self, index: int) -> CaseReviewWindow | None:
        """Open the read-only study view at `index` of the current list."""
        if not 0 <= index < len(self.rows):
            return None
        ctrl = self.app.controller
        return CaseReviewWindow(
            self.winfo_toplevel(), ctrl.render_case_markdown, [r["id"] for r in self.rows],
            index, on_open=self.app.open_case, on_export=ctrl.export_case_markdown,
            notify=self.app.notify)

    def delete(self, row: dict[str, Any]) -> None:
        """Permanently delete a case after confirmation."""
        if not messagebox.askyesno(
            "Delete case",
            f"Permanently delete {row['case_code']} and all its Step 1 / Step 2 records?\n"
            "This cannot be undone.",
            icon="warning",
        ):
            return
        self.app.controller.delete_case(row["id"])
        self.app.on_case_deleted(row["id"])
        self.refresh()
