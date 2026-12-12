"""User feedback: toast notifications, hover tooltips and a workflow stepper.

* :class:`ToastManager` — small non-blocking messages in the bottom-right corner
  (success / info / warning / error) that disappear on their own. Blocking
  problems still use a ``messagebox`` alert so they cannot be missed.
* :func:`tooltip` — plain-language help that appears when the mouse rests on a
  control for ~0.6 s.
* :class:`WorkflowStepper` — "① Case sheet → ② AI differential → …" progress row.

Pure CustomTkinter / tkinter; no platform hacks.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Sequence
from typing import Any

import customtkinter as ctk

from src.ui.theme import ThemeConfig as T

TOAST_STYLES: dict[str, tuple[str, str]] = {
    "success": ("✔", "status_ok"),
    "info": ("ℹ", "accent"),
    "warning": ("⚠", "status_warn"),
    "error": ("✖", "status_err"),
}
TOAST_MS: dict[str, int] = {"success": 4000, "info": 5000, "warning": 7000, "error": 9000}
MAX_TOASTS = 4
TOOLTIP_DELAY_MS = 600


class ToastManager:
    """Stack of auto-dismissing notifications placed over the root window."""

    def __init__(self, root: ctk.CTk) -> None:
        """Attach to ``root``; toasts are laid out with ``place`` over its content."""
        self.root = root
        self.toasts: list[ctk.CTkFrame] = []
        self.history: list[tuple[str, str]] = []  # (kind, message) — used by tests

    def show(self, message: str, kind: str = "info",
             duration_ms: int | None = None) -> ctk.CTkFrame:
        """Show ``message``; ``kind`` is success / info / warning / error."""
        icon, token = TOAST_STYLES.get(kind, TOAST_STYLES["info"])
        self.history.append((kind, message))
        while len(self.toasts) >= MAX_TOASTS:
            self._dismiss(self.toasts[0])
        toast = ctk.CTkFrame(self.root, fg_color=T.color("bg_card"), corner_radius=10,
                             border_width=2, border_color=T.color(token))
        toast.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(toast, text=icon, font=T.font_header(), width=24,
                     text_color=T.color(token)).grid(row=0, column=0, padx=(12, 4), pady=10)
        ctk.CTkLabel(toast, text=message, font=T.font_body(), anchor="w", justify="left",
                     wraplength=340, text_color=T.color("text_primary")).grid(
            row=0, column=1, sticky="ew", pady=10)
        ctk.CTkButton(toast, text="✕", width=26, height=26, fg_color="transparent",
                      hover_color=T.color("border"), text_color=T.color("text_muted"),
                      command=lambda: self._dismiss(toast)).grid(row=0, column=2, padx=(4, 8))
        self.toasts.append(toast)
        self._layout()
        toast.after(duration_ms or TOAST_MS.get(kind, 5000), lambda: self._dismiss(toast))
        return toast

    def _dismiss(self, toast: ctk.CTkFrame) -> None:
        if toast in self.toasts:
            self.toasts.remove(toast)
            try:
                toast.destroy()
            except tk.TclError:
                pass
            self._layout()

    def _layout(self) -> None:
        y = -20
        for toast in reversed(self.toasts):
            toast.place(relx=1.0, rely=1.0, anchor="se", x=-20, y=y)
            toast.lift()
            toast.update_idletasks()
            y -= toast.winfo_reqheight() + 8

    def clear(self) -> None:
        """Remove every visible toast."""
        for toast in list(self.toasts):
            self._dismiss(toast)


class Tooltip:
    """Hover help for one widget (a borderless Toplevel shown after a short delay)."""

    def __init__(self, widget: Any, text: str) -> None:
        """Bind hover events on ``widget`` (and its inner tk widget for CTk controls)."""
        self.widget = widget
        self.text = text
        self._job: str | None = None
        self._tip: tk.Toplevel | None = None
        targets = [widget]
        for inner in ("_canvas", "_text_label", "_entry", "_textbox"):
            if hasattr(widget, inner):
                targets.append(getattr(widget, inner))
        for target in targets:
            for seq, fn in (("<Enter>", self._schedule), ("<Leave>", self.hide),
                            ("<ButtonPress>", self.hide)):
                try:
                    target.bind(seq, fn, add="+")
                except (tk.TclError, NotImplementedError, ValueError):
                    continue

    def _schedule(self, _event: object = None) -> None:
        self._cancel()
        self._job = self.widget.after(TOOLTIP_DELAY_MS, self.show)

    def _cancel(self) -> None:
        if self._job is not None:
            try:
                self.widget.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def show(self) -> None:
        """Display the tooltip below the widget."""
        self._job = None
        if self._tip is not None or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        except tk.TclError:
            return
        tip = tk.Toplevel(self.widget)
        tip.wm_overrideredirect(True)
        tip.attributes("-topmost", True)
        bg, fg = ("#2B2F36", "#FFFFFF")
        tk.Label(tip, text=self.text, justify="left", wraplength=320, bg=bg, fg=fg,
                 font=("Segoe UI", 9), padx=8, pady=5).pack()
        tip.wm_geometry(f"+{x}+{y}")
        self._tip = tip

    def hide(self, _event: object = None) -> None:
        """Hide the tooltip (and cancel a pending one)."""
        self._cancel()
        if self._tip is not None:
            try:
                self._tip.destroy()
            except tk.TclError:
                pass
            self._tip = None


def tooltip(widget: Any, text: str) -> Tooltip:
    """Attach hover help ``text`` to ``widget`` and return the :class:`Tooltip`."""
    tip = Tooltip(widget, text)
    widget._clin_tooltip = tip  # keep a reference; also lets tests read the text
    return tip


class WorkflowStepper(ctk.CTkFrame):
    """Row of numbered steps showing where the doctor is in the case."""

    def __init__(self, master: Any, steps: Sequence[str]) -> None:
        """Create the stepper with ``steps`` (labels)."""
        super().__init__(master, fg_color=T.color("bg_card"), corner_radius=T.CARD_RADIUS,
                         border_width=T.BORDER_WIDTH, border_color=T.color("border"))
        self.steps = list(steps)
        self.labels: list[ctk.CTkLabel] = []
        for i in range(len(self.steps)):
            self.grid_columnconfigure(i * 2, weight=1)
            lbl = ctk.CTkLabel(self, text="", font=T.font_body(), anchor="center")
            lbl.grid(row=0, column=i * 2, sticky="ew", padx=6, pady=8)
            self.labels.append(lbl)
            if i < len(self.steps) - 1:
                ctk.CTkLabel(self, text="→", font=T.font_body(),
                             text_color=T.color("text_muted")).grid(row=0, column=i * 2 + 1)
        self.done: set[int] = set()
        self.current = 0
        self.set_state(set(), 0)

    def set_state(self, done: set[int], current: int) -> None:
        """Mark ``done`` step indexes ✔ and highlight ``current``."""
        self.done, self.current = set(done), current
        for i, (lbl, name) in enumerate(zip(self.labels, self.steps, strict=True)):
            if i in self.done:
                lbl.configure(text=f"✔ {name}", text_color=T.color("status_ok"),
                              font=T.font_body())
            elif i == current:
                lbl.configure(text=f"{i + 1}. {name}", text_color=T.color("accent"),
                              font=T.font_body_bold())
            else:
                lbl.configure(text=f"{i + 1}. {name}", text_color=T.color("text_muted"),
                              font=T.font_body())
