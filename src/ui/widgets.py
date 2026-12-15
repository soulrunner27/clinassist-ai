"""Reusable UI building blocks: cards, streamed output panel, cloud confirmation dialog."""

from __future__ import annotations

import time
import tkinter as tk
from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from src.config import CLINICAL_DISCLAIMER
from src.core.deidentifier import DeidentificationResult
from src.core.worker import STREAM_RESTART
from src.ui.feedback import tooltip
from src.ui.keyboard import enable_readonly_keys
from src.ui.theme import ThemeConfig as T


class TabStrip(ctk.CTkFrame):
    """Row of tab buttons over a content area that grows with its content.

    Unlike ``CTkTabview`` it has no fixed height, so long tabs simply extend the
    page (one scrollbar for the whole workspace, no nested scrolling). Tabs with
    data show a ``•`` marker.
    """

    def __init__(self, master: Any, on_change: Callable[[str], None] | None = None) -> None:
        """Create an empty strip; add tabs with :meth:`add`."""
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        self.bar = ctk.CTkFrame(self, fg_color=T.color("bg_surface_alt"),
                                corner_radius=T.CONTROL_RADIUS)
        self.bar.grid(row=0, column=0, sticky="ew")
        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        self.content.grid_columnconfigure(0, weight=1)
        self.tabs: dict[str, ctk.CTkFrame] = {}
        self.buttons: dict[str, ctk.CTkButton] = {}
        self.marked: dict[str, bool] = {}
        self.current = ""
        self.on_change = on_change

    def add(self, name: str) -> ctk.CTkFrame:
        """Add a tab and return its content frame."""
        col = len(self.tabs)
        # Width from the label (not CTk's fixed 140 px), so long names are never clipped.
        btn = ctk.CTkButton(self.bar, text=name, height=30, corner_radius=T.CONTROL_RADIUS,
                            width=9 * len(name) + 30,
                            font=T.font_body(), command=lambda n=name: self.select(n),
                            fg_color="transparent", hover_color=T.color("border"),
                            text_color=T.color("text_primary"))
        btn.grid(row=0, column=col, padx=3, pady=3, sticky="ew")
        self.bar.grid_columnconfigure(col, weight=1)
        frame = ctk.CTkFrame(self.content, fg_color="transparent")
        frame.grid_columnconfigure(0, weight=1)
        self.tabs[name], self.buttons[name], self.marked[name] = frame, btn, False
        if not self.current:
            self.select(name)
        return frame

    def select(self, name: str) -> None:
        """Show tab ``name``."""
        if name not in self.tabs:
            return
        if self.current:
            self.tabs[self.current].grid_remove()
            self.buttons[self.current].configure(fg_color="transparent",
                                                 text_color=T.color("text_primary"))
        self.tabs[name].grid(row=0, column=0, sticky="nsew")
        self.buttons[name].configure(fg_color=T.color("accent"),
                                     text_color=T.color("text_on_accent"))
        self.current = name
        if self.on_change:
            self.on_change(name)

    def mark(self, name: str, filled: bool) -> None:
        """Show/hide the ``•`` filled marker on tab ``name``."""
        if name in self.buttons and self.marked.get(name) != filled:
            self.marked[name] = filled
            self.buttons[name].configure(text=f"{name}  •" if filled else name)


def chip_grid(
    master: Any,
    labels: tuple[str, ...] | list[str],
    on_click: Callable[[str], None],
    columns: int = 6,
) -> ctk.CTkFrame:
    """Grid of small one-click buttons ("chips") that insert common phrases."""
    frame = ctk.CTkFrame(master, fg_color="transparent")
    for i, label in enumerate(labels):
        ctk.CTkButton(
            frame, text=label, height=26, corner_radius=13, font=T.font_caption(),
            fg_color=T.color("bg_surface_alt"), hover_color=T.color("accent_hover"),
            text_color=T.color("text_primary"), border_width=1, border_color=T.color("border"),
            command=lambda v=label: on_click(v),
        ).grid(row=i // columns, column=i % columns, padx=3, pady=3, sticky="ew")
    for c in range(min(columns, len(labels))):
        frame.grid_columnconfigure(c, weight=1, uniform="chips")
    return frame


def append_phrase(widget: Any, phrase: str, sep: str = ", ") -> None:
    """Append ``phrase`` to an entry/textbox, adding ``sep`` when needed."""
    is_text = isinstance(widget, ctk.CTkTextbox)
    raw = widget.get("1.0", "end") if is_text else widget.get()
    current = raw[:-1] if is_text and raw.endswith("\n") else raw  # Tk adds a final newline
    joiner = join_for(current, phrase, sep)
    widget.insert("end", joiner + phrase)
    if is_text:
        widget.see("end")
    widget.focus_set()


def join_for(current: str, phrase: str, sep: str = ", ") -> str:
    """Return the text to put between ``current`` and an appended ``phrase``.

    Durations ("× 3 days", "since yesterday") attach to the previous item with a
    space; other phrases start a new comma-separated item.
    """
    stripped = current.rstrip()
    if not stripped or current.endswith("\n"):
        return ""
    if phrase.startswith(("×", "since")) or stripped.endswith((",", ";")):
        return "" if current.endswith(" ") else " "
    return sep


def card(master: Any, title: str, subtitle: str = "") -> tuple[ctk.CTkFrame, ctk.CTkFrame]:
    """Create an elevated card with a header; return ``(card, body)``."""
    frame = ctk.CTkFrame(master, **T.card_kwargs())
    frame.grid_columnconfigure(0, weight=1)
    ctk.CTkLabel(frame, text=title, font=T.font_header(), text_color=T.color("text_primary"),
                 anchor="w").grid(row=0, column=0, sticky="ew", padx=T.CARD_PADX,
                                  pady=(T.CARD_PADY, 0))
    if subtitle:
        ctk.CTkLabel(frame, text=subtitle, font=T.font_caption(), anchor="w", justify="left",
                     text_color=T.color("text_muted")).grid(
            row=1, column=0, sticky="ew", padx=T.CARD_PADX)
    body = ctk.CTkFrame(frame, fg_color="transparent")
    body.grid(row=2, column=0, sticky="nsew", padx=T.CARD_PADX, pady=(8, T.CARD_PADY))
    body.grid_columnconfigure(0, weight=1)
    return frame, body


def field_label(master: Any, text: str) -> ctk.CTkLabel:
    """Small muted label placed above an input."""
    return ctk.CTkLabel(master, text=text, font=T.font_caption(), anchor="w",
                        text_color=T.color("text_muted"))


VIEW_LIST = "Diagnosis list"
VIEW_FULL = "Full analysis"


class OutputPanel(ctk.CTkFrame):
    """Streamed AI output with status, progress, disclaimer and utility buttons."""

    def __init__(
        self,
        master: Any,
        title: str,
        on_copy: Callable[[], None],
        on_export: Callable[[], None],
        on_stop: Callable[[], None],
        height: int = 280,
        expected_chars: int = 3500,
        summarize: Callable[[str], str] | None = None,
    ) -> None:
        """Build the panel; callbacks run on the UI thread.

        ``summarize(full_text)`` returns the short "diagnosis list" view (``""`` when no
        list can be found, in which case the full analysis is shown instead).
        """
        super().__init__(master, **T.card_kwargs())
        self.grid_columnconfigure(0, weight=1)
        self.summarize = summarize
        self.full_height = height
        self._full = ""
        self._render_job: str | None = None

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=T.CARD_PADX, pady=(T.CARD_PADY, 4))
        head.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(head, text=title, font=T.font_header(),
                     text_color=T.color("text_primary")).grid(row=0, column=0, sticky="w")
        self.status = ctk.CTkLabel(head, text="Idle", font=T.font_caption(),
                                   text_color=T.color("text_muted"))
        self.status.grid(row=0, column=1, sticky="e", padx=(8, 0))
        self.view_var = ctk.StringVar(value=VIEW_LIST if summarize else VIEW_FULL)
        self.view_toggle: ctk.CTkSegmentedButton | None = None
        if summarize is not None:
            self.view_toggle = ctk.CTkSegmentedButton(
                head, values=[VIEW_LIST, VIEW_FULL], variable=self.view_var, height=28,
                font=T.font_caption(), selected_color=T.color("accent"),
                selected_hover_color=T.color("accent_hover"),
                unselected_color=T.color("bg_surface_alt"),
                unselected_hover_color=T.color("border"), text_color=T.color("text_primary"),
                command=lambda _v: self._render())
            self.view_toggle.grid(row=0, column=2, sticky="e", padx=(12, 0))
            tooltip(self.view_toggle, "Diagnosis list: just the ranked diagnoses. Full analysis: "
                                      "the AI's reasoning, evidence for and against, red flags "
                                      "and suggested tests.")

        self.progress_row = ctk.CTkFrame(self, fg_color="transparent")
        self.progress_row.grid(row=1, column=0, sticky="ew", padx=T.CARD_PADX)
        self.progress_row.grid_columnconfigure(0, weight=1)
        self.progress = ctk.CTkProgressBar(self.progress_row, mode="indeterminate", height=8,
                                           progress_color=T.color("accent"))
        self.progress.grid(row=0, column=0, sticky="ew", pady=(2, 0))
        self.phase = ctk.CTkLabel(self.progress_row, text="", font=T.font_caption(), anchor="w",
                                  text_color=T.color("accent"))
        self.phase.grid(row=1, column=0, sticky="ew")
        self.progress_row.grid_remove()
        self.expected_chars = expected_chars
        self._busy = False
        self._t0 = 0.0
        self._chars = 0
        self._tick_job: str | None = None

        self.text = ctk.CTkTextbox(self, height=height, wrap="word", **{
            **T.input_kwargs(), "font": T.font_mono()})
        self.text.grid(row=2, column=0, sticky="nsew", padx=T.CARD_PADX, pady=(8, 4))
        self.text.configure(state="disabled")
        enable_readonly_keys(self.text)

        ctk.CTkLabel(self, text=f"⚠ {CLINICAL_DISCLAIMER}", font=T.font_caption(), anchor="w",
                     text_color=T.color("status_warn")).grid(
            row=3, column=0, sticky="ew", padx=T.CARD_PADX)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=4, column=0, sticky="ew", padx=T.CARD_PADX, pady=(4, T.CARD_PADY))
        self.copy_btn = ctk.CTkButton(bar, text="Copy Output", width=110, command=on_copy,
                                      **T.secondary_button_kwargs())
        self.copy_btn.pack(side="left")
        self.export_btn = ctk.CTkButton(bar, text="Export Case Report", width=150,
                                        command=on_export, **T.secondary_button_kwargs())
        self.export_btn.pack(side="left", padx=8)
        self.stop_btn = ctk.CTkButton(bar, text="Stop", width=80, command=on_stop,
                                      **{**T.secondary_button_kwargs(),
                                         "text_color": T.color("status_err")})
        self.stop_btn.pack(side="right")
        self.stop_btn.configure(state="disabled")
        tooltip(self.copy_btn, "Copy this AI answer, e.g. to paste into a referral letter.")
        tooltip(self.export_btn, "Save the whole case (your entries + both AI answers + final "
                                 "diagnosis) as a report file.")
        tooltip(self.stop_btn, "Stop the AI. Partial answers are not saved.")
    # ------------------------------------------------------------ state
    def set_busy(self, busy: bool, status: str = "") -> None:
        """Show/hide the progress bar, phase text and timer; enable Stop while running."""
        self._busy = busy
        if busy:
            self._t0 = time.monotonic()
            self._chars = 0
            self.progress.configure(mode="indeterminate")
            self.progress_row.grid()
            self.progress.start()
            self.stop_btn.configure(state="normal")
            self._tick()
        else:
            if self._tick_job is not None:
                self.after_cancel(self._tick_job)
                self._tick_job = None
            self.progress.stop()
            self.progress_row.grid_remove()
            self.stop_btn.configure(state="disabled")
            self._render()  # final list (or full text if no list was found)
        if status:
            self.set_status(status)

    def elapsed(self) -> float:
        """Seconds since the current run started (0 when idle)."""
        return time.monotonic() - self._t0 if self._busy else 0.0

    def phase_text(self) -> str:
        """Human-readable progress line, e.g. ``Writing the answer… 45% · 18 s``."""
        secs = int(self.elapsed())
        if not self._chars:
            return (f"Step 1/2 · The AI model is reading the case and thinking… {secs} s "
                    "(usually 10–25 s; nothing to do — it is working)")
        pct = min(97, int(100 * self._chars / max(1, self.expected_chars)))
        return f"Step 2/2 · Writing the answer… about {pct}% · {secs} s"

    def _tick(self) -> None:
        self._tick_job = None
        if not self._busy:
            return
        self.phase.configure(text=self.phase_text())
        self._tick_job = self.after(500, self._tick)

    def set_status(self, text: str, token: str = "text_muted") -> None:
        """Update the small status text."""
        self.status.configure(text=text, text_color=T.color(token))

    def clear(self) -> None:
        """Remove all output text."""
        self._full = ""
        self._show("")

    def showing_list(self) -> bool:
        """True when the short diagnosis-list view is selected."""
        return self.summarize is not None and self.view_var.get() == VIEW_LIST

    def _show(self, text: str) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", text)
        self.text.configure(state="disabled")

    def list_view_text(self) -> str:
        """What the diagnosis-list view shows for the current answer."""
        if self.summarize is None:
            return self._full
        short = self.summarize(self._full)
        if not short:
            if self._busy:
                return ("The diagnosis list will appear here as soon as the AI writes it…\n\n"
                        "(Click “Full analysis” to watch the whole answer being written.)")
            if not self._full.strip():
                return ""
            # Never hide an answer: no list found → show everything.
            return ("[No diagnosis list found in this answer — showing the full analysis.]\n\n"
                    + self._full)
        errors = [ln for ln in self._full.splitlines() if ln.startswith("[Error]")]
        tail = "\n\n" + "\n".join(errors) if errors else ""
        more = ("" if self._busy else
                "\n\n▸ Reasons, evidence for/against, red flags and suggested tests: "
                "click “Full analysis” above.")
        return short + tail + more

    def _render(self) -> None:
        """Redraw the textbox for the selected view."""
        if self._render_job is not None:
            try:
                self.after_cancel(self._render_job)
            except tk.TclError:
                pass
            self._render_job = None
        if self.showing_list():
            shown = self.list_view_text()
            self._show(shown)
            if not shown.startswith("[No diagnosis list"):
                # fit the short list instead of a tall, mostly empty box
                rows = shown.count("\n") + 2
                self.text.configure(height=max(100, min(self.full_height, rows * 17)))
                return
        else:
            self._show(self._full)
            self.text.see("end" if self._busy else "1.0")
        self.text.configure(height=self.full_height)

    def append(self, chunk: str) -> None:
        """Append a streamed chunk (the list view refreshes a few times a second)."""
        if chunk == STREAM_RESTART:  # the answer was cut off and is being redone
            self._full = ""
            self._chars = 0
            self._render()
            self.set_status("Answer was cut off — regenerating…", "status_warn")
            return
        self._full += chunk
        if self.showing_list():
            if self._render_job is None:
                self._render_job = self.after(300, self._render)
        else:
            self.text.configure(state="normal")
            self.text.insert("end", chunk)
            self.text.see("end")
            self.text.configure(state="disabled")
        if self._busy:
            if not self._chars:
                self.progress.stop()
                self.progress.configure(mode="determinate")
            self._chars += len(chunk)
            self.progress.set(min(0.97, self._chars / max(1, self.expected_chars)))

    def set_text(self, text: str) -> None:
        """Replace the output with ``text``."""
        self._full = text
        self._render()

    def get_text(self) -> str:
        """Return the full AI answer (whichever view is shown)."""
        return self._full.rstrip()


class CloudConfirmDialog(ctk.CTkToplevel):
    """Modal dialog: show de-identified text and require explicit doctor confirmation."""

    def __init__(self, master: Any, result: DeidentificationResult) -> None:
        """Build the dialog; read ``confirmed`` after ``wait_window``."""
        super().__init__(master)
        self.title("Confirm cloud request — privacy check")
        self.geometry("720x560")
        self.minsize(560, 420)
        self.configure(fg_color=T.color("bg_primary"))
        self.confirmed = False
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(
            self, font=T.font_header(), anchor="w", text_color=T.color("status_warn"),
            text="This case will be sent to Google AI Studio (internet).",
        ).grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 4))
        clean = "Automatic check passed." if result.verified_clean else (
            "Automatic check FAILED — identifiers may remain. Sending is blocked.")
        ctk.CTkLabel(
            self, font=T.font_body(), anchor="w", justify="left", wraplength=680,
            text_color=T.color("text_primary"),
            text=(f"{result.redaction_report.summary()} {clean}\n"
                  "Review the exact text below. Confirm ONLY if no patient name, phone, ID, "
                  "address or other identifier remains. Images are never sent to the cloud."),
        ).grid(row=1, column=0, sticky="ew", padx=16)
        box = ctk.CTkTextbox(self, wrap="word", **{**T.input_kwargs(), "font": T.font_mono()})
        box.grid(row=2, column=0, sticky="nsew", padx=16, pady=12)
        box.insert("1.0", result.sanitized_text)
        box.configure(state="disabled")
        enable_readonly_keys(box)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 16))
        ctk.CTkButton(bar, text="Cancel", width=100, command=self._cancel,
                      **T.secondary_button_kwargs()).pack(side="right")
        confirm = ctk.CTkButton(bar, text="I confirm: no identifiers — send", width=240,
                                command=self._confirm, **T.primary_button_kwargs())
        confirm.pack(side="right", padx=8)
        if not result.verified_clean:
            confirm.configure(state="disabled")
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.transient(master)
        self.after(50, self._grab)

    def _grab(self) -> None:
        try:
            self.grab_set()
            self.focus_force()
        except Exception:  # noqa: BLE001 - window may already be closing
            pass

    def _confirm(self) -> None:
        self.confirmed = True
        self.destroy()

    def _cancel(self) -> None:
        self.confirmed = False
        self.destroy()


def ask_cloud_confirmation(master: Any, result: DeidentificationResult) -> bool:
    """Show :class:`CloudConfirmDialog` modally and return the doctor's decision."""
    dialog = CloudConfirmDialog(master, result)
    master.wait_window(dialog)
    return dialog.confirmed
