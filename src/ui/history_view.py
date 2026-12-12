"""Searchable case library backed by SQLite (via the controller, off the UI thread)."""

from __future__ import annotations

from tkinter import messagebox
from typing import TYPE_CHECKING, Any

import customtkinter as ctk

from src.core.controller import TASK_SEARCH
from src.core.worker import EventType, WorkerEvent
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
    dx = (row.get("probable_diagnosis") or "—").strip() or "—"
    if len(dx) > 60:
        dx = dx[:57] + "…"
    pill, token = STATUS_PILLS.get(str(row.get("status")), (str(row.get("status")), "text_muted"))
    return {"date": date, "code": str(row.get("case_code", "")), "demo": demo, "dx": dx,
            "status": pill, "status_token": token}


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
            bar, placeholder_text="Search case code, working diagnosis or symptoms…",
            **T.input_kwargs())
        self.search_entry.grid(row=0, column=0, sticky="ew")
        self.search_entry.bind("<KeyRelease>", lambda _e: self._schedule_search())
        self.filter_var = ctk.StringVar(value="All")
        ctk.CTkSegmentedButton(
            bar, values=list(STATUS_FILTERS), variable=self.filter_var,
            command=lambda _v: self.refresh(), font=T.font_body(),
            selected_color=T.color("accent"), selected_hover_color=T.color("accent_hover"),
        ).grid(row=0, column=1, padx=(12, 0))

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
            self.render(ev.payload)
        elif ev.type == EventType.TASK_ERROR:
            self.count_label.configure(text=ev.payload["message"],
                                       text_color=T.color("status_err"))

    def render(self, rows: list[dict[str, Any]]) -> None:
        """Rebuild the case list."""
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
            ctk.CTkLabel(self.list_frame, text=f"{f['dx']}\n{f['demo']}", justify="left",
                         font=T.font_body(), anchor="w",
                         text_color=T.color("text_primary")).grid(row=i, column=1, sticky="ew")
            ctk.CTkLabel(self.list_frame, text=f"● {f['status']}", font=T.font_caption(),
                         text_color=T.color(f["status_token"])).grid(row=i, column=2, padx=12)
            ctk.CTkButton(self.list_frame, text="Open in Workspace", width=140,
                          command=lambda cid=row["id"]: self.app.open_case(cid),
                          **T.secondary_button_kwargs()).grid(row=i, column=3, padx=4)
            ctk.CTkButton(self.list_frame, text="Delete", width=70,
                          command=lambda r=row: self.delete(r),
                          **{**T.secondary_button_kwargs(),
                             "text_color": T.color("status_err")}).grid(
                row=i, column=4, padx=(4, 12))
        self.count_label.configure(text=f"{len(rows)} case(s)", text_color=T.color("text_muted"))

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
