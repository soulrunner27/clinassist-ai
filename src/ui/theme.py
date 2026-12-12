"""Design tokens for the CustomTkinter UI (docs/DESIGN.md).

Colors are exposed as ``(light, dark)`` tuples, which CustomTkinter switches
automatically when ``ctk.set_appearance_mode`` changes. Fonts are plain tuples
so they can be built before a Tk root exists.
"""

from __future__ import annotations

from collections.abc import Iterable

DARK: dict[str, str] = {
    "bg_primary": "#121212",
    "bg_sidebar": "#181825",
    "bg_card": "#1E1E2E",
    "bg_surface_alt": "#252536",
    "border": "#2E2E42",
    "accent": "#14B8A6",
    "accent_hover": "#0D9488",
    "text_primary": "#F1F5F9",
    "text_muted": "#94A3B8",
    "status_ok": "#22C55E",
    "status_warn": "#F59E0B",
    "status_err": "#EF4444",
    "banner_bg": "#2A2414",
    "text_on_accent": "#FFFFFF",
}

LIGHT: dict[str, str] = {
    "bg_primary": "#F8FAFC",
    "bg_sidebar": "#F1F5F9",
    "bg_card": "#FFFFFF",
    "bg_surface_alt": "#E2E8F0",
    "border": "#CBD5E1",
    "accent": "#0D9488",
    "accent_hover": "#0F766E",
    "text_primary": "#0F172A",
    "text_muted": "#64748B",
    "status_ok": "#16A34A",
    "status_warn": "#D97706",
    "status_err": "#DC2626",
    "banner_bg": "#FEF3C7",
    "text_on_accent": "#FFFFFF",
}

FONT_PREFERENCE: tuple[str, ...] = ("Segoe UI Variable Text", "Segoe UI Variable", "Segoe UI")
SEMIBOLD_PREFERENCE: tuple[str, ...] = (
    "Segoe UI Variable Text Semibold",
    "Segoe UI Variable Display Semib", "Segoe UI Variable Display Semibold", "Segoe UI Semibold",
)
MONO_PREFERENCE: tuple[str, ...] = ("Cascadia Mono", "Consolas", "Courier New")


class ThemeConfig:
    """Colour palettes, typography and spacing constants."""

    DARK = DARK
    LIGHT = LIGHT
    MODES: tuple[str, ...] = ("Dark", "Light")

    # Typography sizes (px)
    TITLE_SIZE = 20
    HEADER_SIZE = 15
    BODY_SIZE = 13
    CAPTION_SIZE = 11

    # 8px grid geometry
    GRID = 8
    CARD_PADX = 16
    CARD_PADY = 12
    CARD_RADIUS = 10
    CONTROL_RADIUS = 8
    BORDER_WIDTH = 1
    SIDEBAR_WIDTH = 220
    WINDOW_SIZE = "1150x750"
    MIN_SIZE = (900, 600)
    POLL_MS = 50

    family = "Segoe UI"
    semibold_family = "Segoe UI Semibold"
    mono_family = "Consolas"

    @classmethod
    def color(cls, token: str) -> tuple[str, str]:
        """Return the ``(light, dark)`` colour pair for ``token``.

        Raises:
            KeyError: If the token is unknown.
        """
        return cls.LIGHT[token], cls.DARK[token]

    @classmethod
    def palette(cls, mode: str) -> dict[str, str]:
        """Return the full palette for ``"Dark"`` or ``"Light"``."""
        return cls.DARK if mode == "Dark" else cls.LIGHT

    @staticmethod
    def pick_family(available: Iterable[str], preference: Iterable[str]) -> str | None:
        """Return the first preferred family present in ``available`` (case-insensitive)."""
        lookup = {f.lower(): f for f in available}
        for name in preference:
            if name.lower() in lookup:
                return lookup[name.lower()]
        return None

    @classmethod
    def resolve_fonts(cls, available: Iterable[str]) -> None:
        """Pick installed font families (call once after the Tk root exists)."""
        available = list(available)
        cls.family = cls.pick_family(available, FONT_PREFERENCE) or "Segoe UI"
        cls.semibold_family = cls.pick_family(available, SEMIBOLD_PREFERENCE) or cls.family
        cls.mono_family = cls.pick_family(available, MONO_PREFERENCE) or "Courier New"

    # Font tuples ------------------------------------------------------------
    @classmethod
    def font_title(cls) -> tuple[str, int, str]:
        """20px bold title font."""
        return (cls.family, cls.TITLE_SIZE, "bold")

    @classmethod
    def font_header(cls) -> tuple[str, int]:
        """15px semi-bold section header font."""
        return (cls.semibold_family, cls.HEADER_SIZE)

    @classmethod
    def font_body(cls) -> tuple[str, int]:
        """13px regular body font."""
        return (cls.family, cls.BODY_SIZE)

    @classmethod
    def font_body_bold(cls) -> tuple[str, int, str]:
        """13px bold body font (buttons)."""
        return (cls.family, cls.BODY_SIZE, "bold")

    @classmethod
    def font_caption(cls) -> tuple[str, int]:
        """11px caption / status badge font."""
        return (cls.family, cls.CAPTION_SIZE)

    @classmethod
    def font_mono(cls) -> tuple[str, int]:
        """Monospace font for AI output streams."""
        return (cls.mono_family, cls.BODY_SIZE - 1)

    # Widget kwarg presets ------------------------------------------------------
    @classmethod
    def card_kwargs(cls) -> dict[str, object]:
        """Keyword arguments for an elevated card ``CTkFrame``."""
        return {
            "fg_color": cls.color("bg_card"),
            "border_color": cls.color("border"),
            "border_width": cls.BORDER_WIDTH,
            "corner_radius": cls.CARD_RADIUS,
        }

    @classmethod
    def primary_button_kwargs(cls) -> dict[str, object]:
        """Keyword arguments for a teal primary action button."""
        return {
            "fg_color": cls.color("accent"),
            "hover_color": cls.color("accent_hover"),
            "text_color": cls.color("text_on_accent"),
            "corner_radius": cls.CONTROL_RADIUS,
            "font": cls.font_body_bold(),
            "height": 34,
        }

    @classmethod
    def secondary_button_kwargs(cls) -> dict[str, object]:
        """Keyword arguments for a subtle secondary button."""
        return {
            "fg_color": cls.color("bg_surface_alt"),
            "hover_color": cls.color("border"),
            "text_color": cls.color("text_primary"),
            "border_color": cls.color("border"),
            "border_width": cls.BORDER_WIDTH,
            "corner_radius": cls.CONTROL_RADIUS,
            "font": cls.font_body(),
            "height": 30,
        }

    @classmethod
    def input_kwargs(cls) -> dict[str, object]:
        """Keyword arguments for entries / textboxes."""
        return {
            "fg_color": cls.color("bg_primary"),
            "border_color": cls.color("border"),
            "border_width": cls.BORDER_WIDTH,
            "corner_radius": cls.CONTROL_RADIUS,
            "text_color": cls.color("text_primary"),
            "font": cls.font_body(),
        }
