"""Left navigation sidebar: title, navigation, theme toggle and live status badges."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from src.config import APP_NAME, APP_SUBTITLE
from src.ui.theme import ThemeConfig as T

NAV_ITEMS: tuple[tuple[str, str], ...] = (
    ("workspace", "Workspace"),
    ("history", "History / Library"),
    ("settings", "Settings"),
)


def ai_badge_text(status: dict[str, Any] | None) -> tuple[str, str]:
    """Return ``(text, color_token)`` for the AI status badge."""
    if status is None:
        return "● AI: Checking…", "text_muted"
    cloud = status.get("backend") == "google_ai_studio"
    label = "Cloud" if cloud else "Ollama"
    if status.get("ok"):
        return f"● {label}: Ready", "status_ok"
    if status.get("reachable"):
        return f"● {label}: Model missing", "status_warn"
    return f"● {label}: Offline", "status_err"


def db_badge_text(ok: bool | None) -> tuple[str, str]:
    """Return ``(text, color_token)`` for the database badge."""
    if ok is None:
        return "● DB: Checking…", "text_muted"
    return ("● DB: Connected", "status_ok") if ok else ("● DB: Error", "status_err")


class SidebarFrame(ctk.CTkFrame):
    """Fixed-width (220px) navigation sidebar."""

    def __init__(
        self,
        master: Any,
        on_navigate: Callable[[str], None],
        on_theme_change: Callable[[str], None],
        initial_mode: str = "Dark",
    ) -> None:
        """Build the sidebar; callbacks are invoked on the UI thread."""
        super().__init__(master, width=T.SIDEBAR_WIDTH, corner_radius=0,
                         fg_color=T.color("bg_sidebar"))
        self.grid_propagate(False)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(5, weight=1)
        self._on_navigate = on_navigate
        self._on_theme_change = on_theme_change

        ctk.CTkLabel(self, text=APP_NAME, font=T.font_title(), text_color=T.color("accent"),
                     anchor="w").grid(row=0, column=0, sticky="ew", padx=20, pady=(24, 0))
        ctk.CTkLabel(self, text=APP_SUBTITLE, font=T.font_caption(),
                     text_color=T.color("text_muted"), anchor="w").grid(
            row=1, column=0, sticky="ew", padx=20, pady=(0, 24))

        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        for i, (key, label) in enumerate(NAV_ITEMS):
            btn = ctk.CTkButton(
                self, text=label, anchor="w", height=36, corner_radius=T.CONTROL_RADIUS,
                font=T.font_body(), fg_color="transparent", hover_color=T.color("bg_surface_alt"),
                text_color=T.color("text_primary"),
                command=lambda k=key: self._on_navigate(k),
            )
            btn.grid(row=2 + i, column=0, sticky="ew", padx=12, pady=2)
            self.nav_buttons[key] = btn

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(row=6, column=0, sticky="ew", padx=20, pady=(0, 20))
        bottom.grid_columnconfigure(0, weight=1)

        self.theme_var = ctk.StringVar(value="on" if initial_mode == "Dark" else "off")
        self.theme_switch = ctk.CTkSwitch(
            bottom, text="Dark mode", variable=self.theme_var, onvalue="on", offvalue="off",
            font=T.font_body(), text_color=T.color("text_primary"),
            progress_color=T.color("accent"), command=self._toggle_theme,
        )
        self.theme_switch.grid(row=0, column=0, sticky="w", pady=(0, 16))

        self.ai_badge = ctk.CTkLabel(bottom, font=T.font_caption(), anchor="w")
        self.ai_badge.grid(row=1, column=0, sticky="ew")
        self.db_badge = ctk.CTkLabel(bottom, font=T.font_caption(), anchor="w")
        self.db_badge.grid(row=2, column=0, sticky="ew")
        self.model_label = ctk.CTkLabel(bottom, font=T.font_caption(), anchor="w",
                                        text_color=T.color("text_muted"))
        self.model_label.grid(row=3, column=0, sticky="ew")
        self.set_status(None)

    def _toggle_theme(self) -> None:
        self._on_theme_change("Dark" if self.theme_var.get() == "on" else "Light")

    def set_active(self, key: str) -> None:
        """Highlight the active navigation button with the teal accent."""
        for k, btn in self.nav_buttons.items():
            if k == key:
                btn.configure(fg_color=T.color("accent"), text_color=T.color("text_on_accent"),
                              hover_color=T.color("accent_hover"))
            else:
                btn.configure(fg_color="transparent", text_color=T.color("text_primary"),
                              hover_color=T.color("bg_surface_alt"))

    def set_status(self, status: dict[str, Any] | None, model: str = "") -> None:
        """Update badges from a ``check_services_async`` payload (or None = checking)."""
        ai_text, ai_color = ai_badge_text(status["ai"] if status else None)
        db_text, db_color = db_badge_text(status["db"] if status else None)
        self.ai_badge.configure(text=ai_text, text_color=T.color(ai_color))
        self.db_badge.configure(text=db_text, text_color=T.color(db_color))
        self.model_label.configure(text=model)
