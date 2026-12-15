"""Step 2 "Compare reports" tab: every lab value side by side, one column per report date.

Values come from the attached report PDFs/photos of this case (read on this
computer). High/Low/Positive values are coloured, and the last column shows
whether a value went up or down between the two most recent reports.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from src.core.report_reader import Comparison, format_date
from src.ui.theme import ThemeConfig as T

EMPTY_TEXT = ("No reports to compare yet. Attach the patient's report PDFs or photos in the "
              "“Attach files” tab: their values are read automatically and lined up here by "
              "report date, oldest on the left.")
ONE_DATE_TEXT = ("All reports so far have the same date. Attach reports from other days to "
                 "see the trend.")
FLAG_TOKENS = {"High": "status_err", "Positive": "status_err", "Low": "accent"}
FLAG_MARKS = {"High": " ▲", "Low": " ▼", "Positive": " ●"}
TREND_HELP = "↑ / ↓ / →  change between the two most recent reports"
MAX_VALUE_CHARS = 34


class ReportComparisonView(ctk.CTkFrame):
    """A read-only, date-wise table of report values."""

    def __init__(self, master: Any, on_refresh: Callable[[], None] | None = None) -> None:
        """Build the header (title, refresh) and an empty table area."""
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew")
        head.grid_columnconfigure(0, weight=1)
        self.caption = ctk.CTkLabel(head, text=EMPTY_TEXT, font=T.font_caption(), anchor="w",
                                    justify="left", wraplength=760,
                                    text_color=T.color("text_muted"))
        self.caption.grid(row=0, column=0, sticky="w")
        if on_refresh is not None:
            ctk.CTkButton(head, text="↻ Refresh", width=90, command=on_refresh,
                          **{**T.secondary_button_kwargs(), "font": T.font_caption()}).grid(
                row=0, column=1, padx=(8, 0))
        self.table = ctk.CTkFrame(self, fg_color=T.color("bg_surface_alt"),
                                  corner_radius=T.CONTROL_RADIUS)
        self.table.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self.comparison = Comparison()

    def _cell(self, text: str, row: int, column: int, token: str = "text_primary",
              bold: bool = False, anchor: str = "w") -> ctk.CTkLabel:
        label = ctk.CTkLabel(self.table, text=text, anchor=anchor, justify="left",
                             font=T.font_body_bold() if bold else T.font_body(),
                             text_color=T.color(token))
        label.grid(row=row, column=column, sticky="ew", padx=(10, 6), pady=1)
        return label

    def show(self, comparison: Comparison) -> None:
        """Redraw the table for ``comparison``."""
        self.comparison = comparison
        for child in self.table.winfo_children():
            child.destroy()
        if comparison.is_empty():
            self.caption.configure(text=EMPTY_TEXT)
            self.table.grid_remove()
            return
        self.table.grid()
        dates = comparison.dates
        intro = (f"{len(comparison.rows)} tests from {len(dates)} report date(s), oldest on "
                 f"the left. ▲ high  ▼ low  ● positive (typical adult ranges). {TREND_HELP}.")
        self.caption.configure(text=intro if len(dates) > 1 else f"{intro}\n{ONE_DATE_TEXT}")
        self._cell("Test", 0, 0, "text_muted", bold=True)
        for j, d in enumerate(dates, start=1):
            self._cell(format_date(d), 0, j, "text_muted", bold=True)
        trend_col = len(dates) + 1
        self._cell("Trend", 0, trend_col, "text_muted", bold=True, anchor="center")
        self._cell("Reference", 0, trend_col + 1, "text_muted", bold=True)
        panel = None
        r = 1
        for row in comparison.rows:
            if row.panel != panel:
                panel = row.panel
                self._cell(panel, r, 0, "accent", bold=True)
                r += 1
            name = f"{row.name} ({row.unit})" if row.unit and row.unit not in row.name \
                else row.name
            self._cell(name, r, 0)
            for j, (value, flag) in enumerate(row.cells, start=1):
                shown = value if len(value) <= MAX_VALUE_CHARS else value[:MAX_VALUE_CHARS] + "…"
                self._cell((shown + FLAG_MARKS.get(flag, "")) if value else "—", r, j,
                           FLAG_TOKENS.get(flag, "text_primary" if value else "text_muted"),
                           bold=bool(flag))
            self._cell(row.trend, r, trend_col, "text_primary", anchor="center")
            self._cell(row.ref, r, trend_col + 1, "text_muted")
            r += 1
