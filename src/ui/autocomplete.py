"""Autocomplete for entries and text boxes, fed by the doctor's past phrases.

Typing "headac" in a field shows earlier phrases such as "Headache × 2 days".
↓/↑ choose, Enter or Tab accepts, Esc closes, a click also accepts. Only the
current fragment (text after the last comma/semicolon/new line) is replaced, so
several complaints can be written in one box: "Fever × 3 days, headac▌".
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from typing import Any, ClassVar

import customtkinter as ctk

from src.core.phrase_index import current_fragment
from src.core.symptom_library import Suggestion
from src.ui.theme import ThemeConfig as T

SuggestFn = Callable[[str, str], list[Any]]  # (field, text before cursor) -> str | Suggestion

_IGNORED_KEYS = {
    "Up", "Down", "Left", "Right", "Return", "KP_Enter", "Escape", "Tab", "Shift_L",
    "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Prior", "Next", "Home", "End",
    "Caps_Lock", "ISO_Left_Tab",
}


class Autocomplete:
    """Attach a suggestion popup to a ``CTkEntry`` or ``CTkTextbox``."""

    _instances: ClassVar[list[Autocomplete]] = []

    def __init__(self, widget: ctk.CTkEntry | ctk.CTkTextbox, field: str,
                 suggest: SuggestFn, max_items: int = 12) -> None:
        """Bind to ``widget``; ``suggest(field, fragment)`` returns phrases."""
        self.widget = widget
        self.field = field
        self.suggest = suggest
        self.max_items = max_items
        self.is_text = isinstance(widget, ctk.CTkTextbox)
        self.inner: tk.Text | tk.Entry = widget._textbox if self.is_text else widget._entry  # noqa: SLF001
        self.popup: tk.Toplevel | None = None
        self.listbox: tk.Listbox | None = None
        self.items: list[Suggestion] = []
        self._hide_job: str | None = None
        Autocomplete._instances.append(self)

        self.inner.bind("<KeyRelease>", self._on_key_release, add="+")
        self.inner.bind("<Down>", self._on_down)
        self.inner.bind("<Up>", self._on_up)
        self.inner.bind("<Return>", self._on_accept_key)
        self.inner.bind("<KP_Enter>", self._on_accept_key)
        self.inner.bind("<Tab>", self._on_tab)
        self.inner.bind("<Escape>", lambda _e: self._hide_and_break())
        self.inner.bind("<FocusOut>", lambda _e: self._schedule_hide(), add="+")
        self.inner.bind("<Destroy>", lambda _e: self._forget(), add="+")

    # ------------------------------------------------------------ class helpers
    @classmethod
    def hide_all(cls) -> None:
        """Close every open suggestion popup (e.g. when the page scrolls)."""
        for inst in list(cls._instances):
            inst.hide()

    def _forget(self) -> None:
        self.hide()
        if self in Autocomplete._instances:
            Autocomplete._instances.remove(self)

    # ------------------------------------------------------------ text access
    def _text_before_cursor(self) -> str:
        if self.is_text:
            return self.inner.get("1.0", "insert")
        return self.inner.get()[: self.inner.index("insert")]

    def fragment(self) -> str:
        """Return the fragment currently being typed."""
        return current_fragment(self._text_before_cursor())

    # ------------------------------------------------------------ events
    def _on_key_release(self, event: tk.Event) -> None:
        if event.keysym in _IGNORED_KEYS:
            return
        self.refresh()

    def refresh(self) -> None:
        """Recompute suggestions for the current fragment."""
        before = self._text_before_cursor()
        frag = current_fragment(before)
        raw = self.suggest(self.field, before) if frag.strip() else []
        items = [s if isinstance(s, Suggestion) else Suggestion(str(s), str(s), len(frag))
                 for s in raw]
        if items:
            self.show(items[: self.max_items])
        else:
            self.hide()

    def _visible(self) -> bool:
        return self.popup is not None and bool(self.items)

    def _move(self, delta: int) -> str | None:
        if not self._visible() or self.listbox is None:
            return None
        cur = self.listbox.curselection()
        idx = (cur[0] + delta) if cur else (0 if delta > 0 else len(self.items) - 1)
        idx = max(0, min(len(self.items) - 1, idx))
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(idx)
        self.listbox.see(idx)
        return "break"

    def _on_down(self, _e: tk.Event) -> str | None:
        return self._move(1)

    def _on_up(self, _e: tk.Event) -> str | None:
        return self._move(-1)

    def _on_accept_key(self, _e: tk.Event) -> str | None:
        if not self._visible() or self.listbox is None:
            return None
        cur = self.listbox.curselection()
        if not cur:  # nothing highlighted: Enter keeps its normal meaning
            self.hide()
            return None
        self.accept(self.items[cur[0]])
        return "break"

    def _on_tab(self, _e: tk.Event) -> str | None:
        if self._visible() and self.listbox is not None:
            cur = self.listbox.curselection()
            self.accept(self.items[cur[0] if cur else 0])
            return "break"
        if self.is_text:  # move to next field instead of inserting a tab
            nxt = self.inner.tk_focusNext()
            if nxt is not None:
                nxt.focus_set()
            return "break"
        return None

    def _hide_and_break(self) -> str | None:
        if self._visible():
            self.hide()
            return "break"
        return None

    # ------------------------------------------------------------ accept
    def accept(self, choice: Suggestion | str) -> None:
        """Replace the typed fragment (or just the last word for library terms)."""
        if not isinstance(choice, Suggestion):
            choice = Suggestion(choice, choice, len(self.fragment()))
        n, phrase = choice.replace, choice.text
        if self.is_text:
            self.inner.delete(f"insert - {n} chars", "insert")
            self.inner.insert("insert", phrase)
            self.inner.see("insert")
        else:
            pos = self.inner.index("insert")
            self.inner.delete(pos - n, pos)
            self.inner.insert(pos - n, phrase)
            self.inner.icursor(pos - n + len(phrase))
        self.hide()
        self.inner.focus_set()
        self.inner.event_generate("<<AutocompleteAccepted>>")

    # ------------------------------------------------------------ popup
    def _colors(self) -> dict[str, str]:
        pal = T.palette(ctk.get_appearance_mode())
        return {"bg": pal["bg_card"], "fg": pal["text_primary"], "sel": pal["accent"],
                "border": pal["border"]}

    def _anchor_xy(self) -> tuple[int, int]:
        """Screen position just below the cursor (text) or the field (entry)."""
        if self.is_text:
            bbox = self.inner.bbox("insert")
            if bbox:
                x, y, _w, h = bbox
                return self.inner.winfo_rootx() + x, self.inner.winfo_rooty() + y + h + 2
        return self.widget.winfo_rootx(), self.widget.winfo_rooty() + self.widget.winfo_height()

    def show(self, items: list[Suggestion]) -> None:
        """Display ``items`` under the cursor."""
        self._cancel_hide()
        self.items = items
        colors = self._colors()
        if self.popup is None:
            self.popup = tk.Toplevel(self.inner)
            self.popup.wm_overrideredirect(True)
            try:
                self.popup.wm_attributes("-topmost", True)
            except tk.TclError:
                pass
            self.listbox = tk.Listbox(
                self.popup, activestyle="none", exportselection=False, takefocus=0,
                borderwidth=0, highlightthickness=1, relief="flat",
                font=(T.family, 11))
            self.listbox.pack(fill="both", expand=True)
            self.listbox.bind("<Button-1>", self._on_click)
            self.listbox.bind("<Motion>", self._on_motion)
        assert self.listbox is not None
        self.listbox.configure(bg=colors["bg"], fg=colors["fg"], selectbackground=colors["sel"],
                               selectforeground="#FFFFFF", highlightbackground=colors["border"],
                               highlightcolor=colors["border"])
        self.listbox.delete(0, "end")
        for it in items:
            self.listbox.insert("end", f"  {it.label}  ")
        self.listbox.configure(height=min(len(items), 12))
        width_chars = max(28, min(80, max(len(i.label) for i in items) + 4))
        self.listbox.configure(width=width_chars)
        x, y = self._anchor_xy()
        self.popup.update_idletasks()
        screen_h = self.popup.winfo_screenheight()
        h = self.popup.winfo_reqheight()
        if y + h > screen_h - 40:  # flip above the cursor near the screen bottom
            y = max(0, y - h - 28)
        self.popup.geometry(f"+{x}+{y}")
        self.popup.deiconify()
        self.popup.lift()

    def _on_motion(self, event: tk.Event) -> None:
        if self.listbox is not None:
            idx = self.listbox.nearest(event.y)
            self.listbox.selection_clear(0, "end")
            self.listbox.selection_set(idx)

    def _on_click(self, event: tk.Event) -> str:
        if self.listbox is not None and self.items:
            idx = self.listbox.nearest(event.y)
            if 0 <= idx < len(self.items):
                self.accept(self.items[idx])
        return "break"

    def _schedule_hide(self) -> None:
        self._cancel_hide()
        try:
            self._hide_job = self.inner.after(180, self.hide)
        except tk.TclError:
            pass

    def _cancel_hide(self) -> None:
        if self._hide_job is not None:
            try:
                self.inner.after_cancel(self._hide_job)
            except tk.TclError:
                pass
            self._hide_job = None

    def hide(self) -> None:
        """Close the popup."""
        self._cancel_hide()
        self.items = []
        if self.popup is not None:
            try:
                self.popup.destroy()
            except tk.TclError:
                pass
        self.popup = None
        self.listbox = None


def attach(widget: Any, field: str, suggest: SuggestFn) -> Autocomplete:
    """Convenience wrapper: ``attach(entry, "chief_complaints", controller.suggest)``."""
    return Autocomplete(widget, field, suggest)
