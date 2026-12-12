"""Read-only case review window for study: the whole case on one scrollable page.

Opened from History → "Review". Shows the case sheet, both AI answers, the
investigations and the doctor's confirmed final diagnosis, with Previous / Next
to step through the current History list, text size buttons, Copy and Export.
"""

from __future__ import annotations

from collections.abc import Callable
from tkinter import filedialog
from typing import Any

import customtkinter as ctk

from src.ui.feedback import tooltip
from src.ui.keyboard import enable_readonly_keys
from src.ui.theme import ThemeConfig as T

MIN_FONT, MAX_FONT = 10, 22


def diagnosis_changed(working: str | None, final: str | None) -> bool:
    """True when a confirmed final diagnosis differs from the working diagnosis.

    Both must be present; one containing the other (e.g. "Dengue" vs "Dengue fever
    with warning signs") counts as the same diagnosis.
    """
    w = (working or "").strip().lower()
    f = (final or "").strip().lower()
    if not w or not f:
        return False
    return w not in f and f not in w


class CaseReviewWindow(ctk.CTkToplevel):
    """Scrollable read-only view of one saved case, with navigation."""

    def __init__(
        self,
        master: Any,
        render: Callable[[int], str],
        case_ids: list[int],
        index: int,
        on_open: Callable[[int], None],
        on_export: Callable[[int, str], Any],
        notify: Callable[[str, str], None],
    ) -> None:
        """Create the window showing ``case_ids[index]``."""
        super().__init__(master)
        self.render, self.case_ids, self.index = render, case_ids, index
        self.on_open, self.on_export, self.notify = on_open, on_export, notify
        self.font_size = 13
        self.title("Case review (read-only)")
        self.geometry("900x700")
        self.minsize(640, 480)
        self.configure(fg_color=T.color("bg_primary"))
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 6))
        bar.grid_columnconfigure(2, weight=1)
        self.prev_btn = ctk.CTkButton(bar, text="◀ Previous", width=100, command=self.prev,
                                      **T.secondary_button_kwargs())
        self.prev_btn.grid(row=0, column=0)
        self.next_btn = ctk.CTkButton(bar, text="Next ▶", width=90, command=self.next,
                                      **T.secondary_button_kwargs())
        self.next_btn.grid(row=0, column=1, padx=(6, 0))
        self.pos_label = ctk.CTkLabel(bar, text="", font=T.font_caption(),
                                      text_color=T.color("text_muted"))
        self.pos_label.grid(row=0, column=2)
        for col, (text, cmd, tip) in enumerate((
                ("A−", lambda: self.zoom(-1), "Smaller text"),
                ("A+", lambda: self.zoom(1), "Larger text"),
                ("Copy", self.copy, "Copy the whole case report"),
                ("Export…", self.export, "Save this case as a report file"),
                ("Open in Workspace", self.open_in_workspace,
                 "Load this case into the workspace to add reports, re-run the AI or "
                 "update the final diagnosis")), start=3):
            btn = ctk.CTkButton(bar, text=text, width=44 if len(text) <= 2 else 90,
                                command=cmd, **(T.primary_button_kwargs() if text.startswith(
                                    "Open") else T.secondary_button_kwargs()))
            if text.startswith("Open"):
                btn.configure(width=150)
            btn.grid(row=0, column=col, padx=(6, 0))
            tooltip(btn, tip)

        self.text = ctk.CTkTextbox(self, wrap="word", **T.input_kwargs())
        self.text.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 16))
        enable_readonly_keys(self.text)
        self.bind("<Left>", lambda _e: self.prev())
        self.bind("<Right>", lambda _e: self.next())
        self.bind("<Escape>", lambda _e: self.destroy())
        self.transient(master)
        self.show()
        self.after(50, self.focus_force)

    @property
    def case_id(self) -> int:
        """The case currently shown."""
        return self.case_ids[self.index]

    def show(self) -> None:
        """Render the current case into the text box with simple heading styles."""
        try:
            report = self.render(self.case_id)
        except LookupError:
            report = "This case no longer exists (it may have been deleted)."
        inner = self.text._textbox  # noqa: SLF001 - CTk exposes no public accessor
        family = T.font_body()[0]
        inner.tag_configure("h1", font=(family, self.font_size + 6, "bold"))
        inner.tag_configure("h2", font=(family, self.font_size + 3, "bold"), spacing1=10)
        inner.tag_configure("h3", font=(family, self.font_size + 1, "bold"), spacing1=6)
        inner.tag_configure("body", font=(family, self.font_size))
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        for line in report.splitlines():
            tag = ("h1" if line.startswith("# ") else "h2" if line.startswith("## ")
                   else "h3" if line.startswith("### ") else "body")
            shown = line.lstrip("#").strip() if tag != "body" else line
            inner.insert("end", shown.replace("**", "") + "\n", tag)
        self.text.configure(state="disabled")
        self.text._textbox.yview_moveto(0)  # noqa: SLF001
        n = len(self.case_ids)
        self.pos_label.configure(text=f"Case {self.index + 1} of {n}   (← → keys to move)")
        self.prev_btn.configure(state="normal" if self.index > 0 else "disabled")
        self.next_btn.configure(state="normal" if self.index < n - 1 else "disabled")

    def prev(self) -> None:
        """Show the previous case in the list."""
        if self.index > 0:
            self.index -= 1
            self.show()

    def next(self) -> None:
        """Show the next case in the list."""
        if self.index < len(self.case_ids) - 1:
            self.index += 1
            self.show()

    def zoom(self, step: int) -> None:
        """Change the text size."""
        self.font_size = max(MIN_FONT, min(MAX_FONT, self.font_size + step))
        self.show()

    def copy(self) -> None:
        """Copy the report text to the clipboard."""
        self.clipboard_clear()
        self.clipboard_append(self.text.get("1.0", "end").strip())
        self.notify("Case report copied.", "success")

    def export(self) -> None:
        """Save the report to a file chosen by the doctor."""
        path = filedialog.asksaveasfilename(
            parent=self, title="Export case report", defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("Text", "*.txt")])
        if path:
            try:
                out = self.on_export(self.case_id, path)
            except (OSError, LookupError) as exc:
                self.notify(f"Export failed: {exc}", "error")
                return
            self.notify(f"Report saved: {out}", "success")

    def open_in_workspace(self) -> None:
        """Load this case into the workspace and close the review window."""
        self.on_open(self.case_id)
        self.destroy()
