"""Keyboard and mouse-wheel scrolling fixes for CustomTkinter text boxes and pages.

Problems this solves (reported by the doctor):

* Read-only AI output boxes: the hidden insert cursor sits on line 1, so pressing
  ↓ first jumped back to the top and then appeared to do nothing. Here ↑/↓,
  PgUp/PgDn and Ctrl+Home/End scroll the view directly.
* Mouse wheel over a large text box never scrolled the page, even at the end of
  the text. Now the box scrolls until it reaches its limit, then the page scrolls.
* The page itself had no keyboard scrolling. ↑/↓/PgUp/PgDn now scroll the page
  whenever the focus is not inside a text field.
* Tab in a multi-line box inserted a tab character; it now moves to the next field.
"""

from __future__ import annotations

import sys
import tkinter as tk
from typing import Any

import customtkinter as ctk

_TEXT_INPUT_CLASSES = {"Text", "Entry", "TEntry", "Listbox", "TCombobox", "Spinbox"}


def inner_text(box: ctk.CTkTextbox) -> tk.Text:
    """Return the underlying ``tkinter.Text`` of a ``CTkTextbox``."""
    return box._textbox  # noqa: SLF001 - CTk exposes no public accessor


def _wheel_steps(event: tk.Event) -> int:
    """Convert a wheel event to scroll units (positive = down)."""
    if getattr(event, "num", None) in (4, 5):
        return -3 if event.num == 4 else 3
    delta = getattr(event, "delta", 0) or 0
    if sys.platform == "darwin":
        return -int(delta)
    return -int(delta / 120 * 3) or (-1 if delta > 0 else 1)


def find_scroll_page(widget: Any) -> ctk.CTkScrollableFrame | None:
    """Return the nearest enclosing ``CTkScrollableFrame`` of ``widget``."""
    w = widget
    while w is not None:
        if isinstance(w, ctk.CTkScrollableFrame):
            return w
        w = getattr(w, "master", None)
    return None


def scroll_page(page: ctk.CTkScrollableFrame | None, units: int, what: str = "units") -> None:
    """Scroll a ``CTkScrollableFrame`` by ``units`` lines/pages if it can scroll."""
    if page is None:
        return
    canvas = page._parent_canvas  # noqa: SLF001
    if canvas.yview() == (0.0, 1.0):
        return
    if what == "units":
        canvas.yview_scroll(units * 40, "units")  # CTk uses 1px increments on Windows
    else:
        canvas.yview_scroll(units, "pages")


def _can_scroll(text: tk.Text, steps: int) -> bool:
    first, last = text.yview()
    return (steps < 0 and first > 0.0) or (steps > 0 and last < 1.0)


def enable_wheel_passthrough(box: ctk.CTkTextbox) -> None:
    """Wheel scrolls the box until its end, then scrolls the enclosing page."""
    text = inner_text(box)

    def on_wheel(event: tk.Event) -> str | None:
        steps = _wheel_steps(event)
        if _can_scroll(text, steps):
            text.yview_scroll(steps, "units")
        else:
            scroll_page(find_scroll_page(box), 1 if steps > 0 else -1)
        return "break"

    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        text.bind(seq, on_wheel, add="+")


def enable_readonly_keys(box: ctk.CTkTextbox) -> None:
    """Make a read-only box scroll with ↑/↓, PgUp/PgDn and Ctrl+Home/End."""
    text = inner_text(box)
    text.configure(takefocus=1)

    def scroll(units: int, what: str) -> str:
        text.yview_scroll(units, what)
        return "break"

    bindings = {
        "<Up>": lambda _e: scroll(-1, "units"),
        "<Down>": lambda _e: scroll(1, "units"),
        "<Prior>": lambda _e: scroll(-1, "pages"),
        "<Next>": lambda _e: scroll(1, "pages"),
        "<Control-Home>": lambda _e: (text.yview_moveto(0.0), "break")[1],
        "<Control-End>": lambda _e: (text.yview_moveto(1.0), "break")[1],
        "<Home>": lambda _e: (text.yview_moveto(0.0), "break")[1],
        "<End>": lambda _e: (text.yview_moveto(1.0), "break")[1],
    }
    for seq, fn in bindings.items():
        text.bind(seq, fn)
    text.bind("<Button-1>", lambda _e: text.focus_set(), add="+")
    enable_wheel_passthrough(box)


def enable_editable_keys(box: ctk.CTkTextbox) -> None:
    """Editable box: Tab/Shift+Tab move between fields; cursor keys always keep it visible."""
    text = inner_text(box)

    def focus_next(_e: tk.Event) -> str:
        nxt = text.tk_focusNext()
        if nxt is not None:
            nxt.focus_set()
        return "break"

    def focus_prev(_e: tk.Event) -> str:
        prev = text.tk_focusPrev()
        if prev is not None:
            prev.focus_set()
        return "break"

    text.bind("<Tab>", focus_next)
    text.bind("<Shift-Tab>", focus_prev)
    for seq in ("<KeyRelease-Up>", "<KeyRelease-Down>", "<KeyRelease-Prior>",
                "<KeyRelease-Next>"):
        text.bind(seq, lambda _e: text.see("insert"), add="+")
    text.bind("<FocusIn>", lambda _e: _reveal(box), add="+")
    enable_wheel_passthrough(box)


def _reveal(widget: Any) -> None:
    """Scroll the enclosing page so ``widget`` is fully visible."""
    page = find_scroll_page(widget)
    if page is None:
        return
    try:
        canvas = page._parent_canvas  # noqa: SLF001
        inner = page  # the frame placed inside the canvas
        total = max(inner.winfo_height(), 1)
        top = widget.winfo_rooty() - inner.winfo_rooty()
        bottom = top + widget.winfo_height()
        view_top, view_bottom = (f * total for f in canvas.yview())
        if top < view_top:
            canvas.yview_moveto(max(top - 16, 0) / total)
        elif bottom > view_bottom:
            canvas.yview_moveto(max(bottom - (view_bottom - view_top) + 16, 0) / total)
    except tk.TclError:
        pass


def reveal_on_focus(widget: Any) -> None:
    """Bind ``<FocusIn>`` on an entry-like widget to keep it visible while tabbing."""
    target = getattr(widget, "_entry", widget)
    target.bind("<FocusIn>", lambda _e: _reveal(widget), add="+")


def install_page_keys(root: ctk.CTk, current_page: Any) -> None:
    """Let ↑/↓/PgUp/PgDn/Ctrl+Home/End scroll the visible page when not typing.

    Args:
        root: The application window.
        current_page: Zero-arg callable returning the visible ``CTkScrollableFrame``.
    """

    def handler(units: int, what: str) -> Any:
        def _h(event: tk.Event) -> str | None:
            widget = event.widget
            if isinstance(widget, tk.Misc) and widget.winfo_class() in _TEXT_INPUT_CLASSES:
                return None
            scroll_page(current_page(), units, what)
            return None
        return _h

    for seq, units, what in (("<Up>", -1, "units"), ("<Down>", 1, "units"),
                             ("<Prior>", -1, "pages"), ("<Next>", 1, "pages")):
        root.bind(seq, handler(units, what), add="+")


def enable_shorthand(widget: ctk.CTkTextbox | ctk.CTkEntry) -> None:
    """Expand clinical shorthand ("sob " → "shortness of breath ") as the doctor types."""
    from src.core.shorthand import expand_last_word

    if isinstance(widget, ctk.CTkTextbox):
        inner: Any = inner_text(widget)

        def _before() -> str:
            return inner.get("insert linestart", "insert")

        def _replace(start: int, length: int, text: str) -> None:
            inner.delete(f"insert linestart + {start} chars", "insert")
            inner.insert("insert", text)
    else:
        inner = widget._entry  # noqa: SLF001 - CTk exposes no public accessor

        def _before() -> str:
            return inner.get()[: inner.index("insert")]

        def _replace(start: int, length: int, text: str) -> None:
            inner.delete(start, start + length)
            inner.insert(start, text)

    def _on_key(event: Any) -> None:
        if getattr(event, "char", "") not in (" ", ","):
            return
        before = _before()
        hit = expand_last_word(before)
        if hit is not None:
            start, replacement = hit
            _replace(start, len(before) - start, replacement)

    inner.bind("<KeyRelease>", _on_key, add="+")
