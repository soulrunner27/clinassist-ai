"""Step 2 investigations: tabs for lab values, X-Ray, USG, CT, MRI, ECG/Echo/other.

For reports a patient shows on a mobile phone, the doctor can type the values
instead of attaching a file. Tick any number of lab panels; each shows its
parameters with typical reference ranges and live High/Low flags. Imaging tabs
offer multi-select studies, one-click common findings and autocomplete.
Everything is optional.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from src.core.investigations import (
    FINDING_CHIPS,
    IMAGING_MODALITIES,
    LAB_PANELS,
    QUAL_VALUES,
    Investigations,
    LabParam,
    lab_flag,
)
from src.ui.autocomplete import attach
from src.ui.keyboard import enable_editable_keys, reveal_on_focus
from src.ui.theme import ThemeConfig as T
from src.ui.widgets import TabStrip, append_phrase, chip_grid, field_label

SuggestFn = Callable[[str, str], list[str]]

TAB_LABS = "Lab values"
QUAL_DISPLAY = ("—", "Negative", "Positive")


class _PanelGrid(ctk.CTkFrame):
    """Parameter rows for one lab panel."""

    def __init__(self, master: Any, panel: str, sex_getter: Callable[[], str],
                 on_change: Callable[[], None]) -> None:
        super().__init__(master, fg_color=T.color("bg_surface_alt"),
                         corner_radius=T.CONTROL_RADIUS)
        self.panel = panel
        self.sex_getter = sex_getter
        self.on_change = on_change
        self.inputs: dict[str, ctk.CTkEntry | ctk.CTkSegmentedButton] = {}
        self.flags: dict[str, ctk.CTkLabel] = {}
        self.params: dict[str, LabParam] = {p.key: p for p in LAB_PANELS[panel]}
        self.refs: dict[str, ctk.CTkLabel] = {}
        self.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(self, text=panel, font=T.font_body_bold(), anchor="w",
                     text_color=T.color("accent")).grid(row=0, column=0, columnspan=4,
                                                        sticky="w", padx=10, pady=(6, 2))
        for i, p in enumerate(LAB_PANELS[panel], start=1):
            ctk.CTkLabel(self, text=p.name, font=T.font_body(), anchor="w", width=180,
                         text_color=T.color("text_primary")).grid(row=i, column=0, sticky="w",
                                                                  padx=(10, 6), pady=2)
            if p.qualitative:
                widget: Any = ctk.CTkSegmentedButton(
                    self, values=list(QUAL_DISPLAY), height=26, font=T.font_caption(),
                    selected_color=T.color("accent"), unselected_color=T.color("bg_primary"),
                    selected_hover_color=T.color("accent_hover"),
                    unselected_hover_color=T.color("border"),
                    text_color=T.color("text_primary"),
                    command=lambda _v, k=p.key: self._update(k))
                widget.set(QUAL_DISPLAY[0])
                widget.grid(row=i, column=1, sticky="w", pady=2)
            else:
                widget = ctk.CTkEntry(self, width=130, height=28, placeholder_text=p.unit,
                                      **{**T.input_kwargs(), "fg_color": T.color("bg_primary")})
                widget.grid(row=i, column=1, sticky="w", pady=2)
                widget.bind("<KeyRelease>", lambda _e, k=p.key: self._update(k), add="+")
                reveal_on_focus(widget)
            self.inputs[p.key] = widget
            unit = "" if p.qualitative else p.unit
            ref = ctk.CTkLabel(self, text=f"{unit}   ref {p.ref_text(sex_getter())}",
                               font=T.font_caption(), anchor="w",
                               text_color=T.color("text_muted"))
            ref.grid(row=i, column=2, sticky="w", padx=8)
            self.refs[p.key] = ref
            flag = ctk.CTkLabel(self, text="", font=T.font_caption(), width=80, anchor="w",
                                text_color=T.color("status_err"))
            flag.grid(row=i, column=3, sticky="w", padx=(0, 10))
            self.flags[p.key] = flag
        ctk.CTkFrame(self, height=4, fg_color="transparent").grid(row=len(self.params) + 1,
                                                                 column=0)

    def value(self, key: str) -> str:
        w = self.inputs[key]
        v = w.get().strip()
        return "" if v == QUAL_DISPLAY[0] else v

    def values(self) -> dict[str, str]:
        return {k: self.value(k) for k in self.inputs if self.value(k)}

    def set_values(self, values: dict[str, str]) -> None:
        for key, val in values.items():
            w = self.inputs.get(key)
            if w is None:
                continue
            if isinstance(w, ctk.CTkSegmentedButton):
                w.set(val if val in QUAL_VALUES and val else QUAL_DISPLAY[0])
            else:
                w.delete(0, "end")
                w.insert(0, val)
            self._update(key, notify=False)

    def clear(self) -> None:
        for key, w in self.inputs.items():
            if isinstance(w, ctk.CTkSegmentedButton):
                w.set(QUAL_DISPLAY[0])
            else:
                w.delete(0, "end")
            self.flags[key].configure(text="")

    def refresh_ranges(self) -> None:
        sex = self.sex_getter()
        for key, p in self.params.items():
            unit = "" if p.qualitative else p.unit
            self.refs[key].configure(text=f"{unit}   ref {p.ref_text(sex)}")
            self._update(key, notify=False)

    def _update(self, key: str, notify: bool = True) -> None:
        flag = lab_flag(self.params[key], self.value(key), self.sex_getter())
        arrow = {"High": "▲ High", "Low": "▼ Low", "Positive": "● Positive"}.get(flag, "")
        self.flags[key].configure(text=arrow)
        if notify:
            self.on_change()


class InvestigationsForm(ctk.CTkFrame):
    """Tabbed manual entry of investigations; extra tabs can be added by the workspace."""

    def __init__(self, master: Any, suggest: SuggestFn, sex_getter: Callable[[], str]) -> None:
        """Build the lab and imaging tabs."""
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        self.suggest = suggest
        self.sex_getter = sex_getter
        self.panel_vars: dict[str, ctk.BooleanVar] = {}
        self.panel_grids: dict[str, _PanelGrid] = {}
        self.custom_rows: list[tuple[ctk.CTkEntry, ctk.CTkEntry, ctk.CTkEntry]] = []
        self.study_vars: dict[str, dict[str, ctk.BooleanVar]] = {}
        self.findings: dict[str, ctk.CTkTextbox] = {}
        self.impressions: dict[str, ctk.CTkEntry] = {}

        self.tabs = TabStrip(self)
        self.tabs.grid(row=0, column=0, sticky="ew")
        self._build_labs(self.tabs.add(TAB_LABS))
        for modality in IMAGING_MODALITIES:
            self._build_imaging(self.tabs.add(modality), modality)
        self.tabs.on_change = lambda _n: self.refresh_marks()  # only once all tabs exist

    def add_tab(self, name: str) -> ctk.CTkFrame:
        """Add an extra tab (e.g. file attachments or notes) and return its frame."""
        return self.tabs.add(name)

    def focus_first(self) -> None:
        """Return to the first (lab values) tab, ready for the next entry."""
        self.tabs.select(TAB_LABS)

    # ================================================================ labs
    def _build_labs(self, tab: ctk.CTkFrame) -> None:
        field_label(tab, "Tick the panels you have reports for (any number). Typical adult "
                         "ranges shown; your lab's ranges may differ.").grid(row=0, column=0,
                                                                            sticky="w")
        picks = ctk.CTkFrame(tab, fg_color="transparent")
        picks.grid(row=1, column=0, sticky="ew", pady=(4, 8))
        for i, panel in enumerate(LAB_PANELS):
            var = ctk.BooleanVar(value=False)
            ctk.CTkCheckBox(picks, text=panel, variable=var, font=T.font_body(),
                            checkbox_width=18, checkbox_height=18,
                            fg_color=T.color("accent"), hover_color=T.color("accent_hover"),
                            text_color=T.color("text_primary"),
                            command=lambda p=panel: self._toggle_panel(p)).grid(
                row=i // 5, column=i % 5, sticky="w", padx=(0, 16), pady=3)
            self.panel_vars[panel] = var
        self.panels_frame = ctk.CTkFrame(tab, fg_color="transparent")
        self.panels_frame.grid(row=2, column=0, sticky="ew")
        self.panels_frame.grid_columnconfigure(0, weight=1)

        field_label(tab, "Other tests (name · value · unit)").grid(row=3, column=0, sticky="w",
                                                                  pady=(10, 0))
        self.custom_frame = ctk.CTkFrame(tab, fg_color="transparent")
        self.custom_frame.grid(row=4, column=0, sticky="ew")
        self.custom_frame.grid_columnconfigure(0, weight=1)
        ctk.CTkButton(tab, text="＋ Add another test", width=150, command=self.add_custom_row,
                      **{**T.secondary_button_kwargs(), "font": T.font_caption()}).grid(
            row=5, column=0, sticky="w", pady=(4, 0))
        self.add_custom_row()

    def _toggle_panel(self, panel: str) -> None:
        if self.panel_vars[panel].get():
            grid = self.panel_grids.get(panel)
            if grid is None:
                grid = _PanelGrid(self.panels_frame, panel, self.sex_getter, self.refresh_marks)
                self.panel_grids[panel] = grid
            self._layout_panels()
        else:
            grid = self.panel_grids.get(panel)
            if grid is not None:
                grid.grid_remove()
            self._layout_panels()
        self.refresh_marks()

    def _layout_panels(self) -> None:
        row = 0
        for panel in LAB_PANELS:  # keep catalog order
            grid = self.panel_grids.get(panel)
            if grid is not None and self.panel_vars[panel].get():
                grid.grid(row=row, column=0, sticky="ew", pady=(0, 8))
                row += 1

    def add_custom_row(self, name: str = "", value: str = "", unit: str = "") -> None:
        """Add a free row for a test not in the catalog."""
        r = len(self.custom_rows)
        n = ctk.CTkEntry(self.custom_frame, placeholder_text="Test name, e.g. Serum ferritin",
                         **T.input_kwargs())
        v = ctk.CTkEntry(self.custom_frame, width=120, placeholder_text="value",
                         **T.input_kwargs())
        u = ctk.CTkEntry(self.custom_frame, width=100, placeholder_text="unit",
                         **T.input_kwargs())
        n.grid(row=r, column=0, sticky="ew", pady=2)
        v.grid(row=r, column=1, padx=6, pady=2)
        u.grid(row=r, column=2, pady=2)
        attach(n, "lab_custom_name", self.suggest)
        for w, text in ((n, name), (v, value), (u, unit)):
            if text:
                w.insert(0, text)
            w.bind("<KeyRelease>", lambda _e: self.refresh_marks(), add="+")
            reveal_on_focus(w)
        self.custom_rows.append((n, v, u))

    # ================================================================ imaging
    def _build_imaging(self, tab: ctk.CTkFrame, modality: str) -> None:
        field_label(tab, "Study done (select any)").grid(row=0, column=0, sticky="w")
        picks = ctk.CTkFrame(tab, fg_color="transparent")
        picks.grid(row=1, column=0, sticky="ew", pady=(2, 8))
        self.study_vars[modality] = {}
        for i, study in enumerate(IMAGING_MODALITIES[modality]):
            var = ctk.BooleanVar(value=False)
            ctk.CTkCheckBox(picks, text=study, variable=var, font=T.font_body(),
                            checkbox_width=18, checkbox_height=18,
                            fg_color=T.color("accent"), hover_color=T.color("accent_hover"),
                            text_color=T.color("text_primary"),
                            command=self.refresh_marks).grid(
                row=i // 5, column=i % 5, sticky="w", padx=(0, 16), pady=3)
            self.study_vars[modality][study] = var
        field_label(tab, "Quick findings (click to add)").grid(row=2, column=0, sticky="w")
        box = ctk.CTkTextbox(tab, height=80, wrap="word", **T.input_kwargs())
        chip_grid(tab, FINDING_CHIPS[modality], lambda v, b=box: self._add_finding(b, v),
                  columns=5).grid(row=3, column=0, sticky="ew")
        field_label(tab, "Findings (type or paste from the report)").grid(
            row=4, column=0, sticky="w", pady=(8, 0))
        box.grid(row=5, column=0, sticky="ew")
        enable_editable_keys(box)
        attach(box, f"findings:{modality}", self.suggest)
        box._textbox.bind("<KeyRelease>", lambda _e: self.refresh_marks(), add="+")  # noqa: SLF001
        self.findings[modality] = box
        field_label(tab, "Impression").grid(row=6, column=0, sticky="w", pady=(8, 0))
        imp = ctk.CTkEntry(tab, placeholder_text="e.g. Right lower lobe consolidation",
                           **T.input_kwargs())
        imp.grid(row=7, column=0, sticky="ew")
        attach(imp, "impression", self.suggest)
        reveal_on_focus(imp)
        imp.bind("<KeyRelease>", lambda _e: self.refresh_marks(), add="+")
        self.impressions[modality] = imp

    def _add_finding(self, box: ctk.CTkTextbox, phrase: str) -> None:
        append_phrase(box, phrase)
        self.refresh_marks()

    # ================================================================ data
    def lab_values(self) -> dict[str, dict[str, str]]:
        """Values of ticked panels only (what you see is what is sent)."""
        return {p: g.values() for p, g in self.panel_grids.items()
                if self.panel_vars[p].get() and g.values()}

    def custom_labs(self) -> list[dict[str, str]]:
        """Free test rows that have both a name and a value."""
        return [{"name": n.get().strip(), "value": v.get().strip(), "unit": u.get().strip()}
                for n, v, u in self.custom_rows if n.get().strip() and v.get().strip()]

    def imaging(self) -> dict[str, dict[str, Any]]:
        """Imaging/other reports keyed by modality."""
        out: dict[str, dict[str, Any]] = {}
        for modality in IMAGING_MODALITIES:
            studies = [s for s, var in self.study_vars[modality].items() if var.get()]
            findings = self.findings[modality].get("1.0", "end").strip()
            impression = self.impressions[modality].get().strip()
            if studies or findings or impression:
                out[modality] = {"studies": studies, "findings": findings,
                                 "impression": impression}
        return out

    def get_investigations(self) -> Investigations:
        """Return everything entered as :class:`Investigations`."""
        return Investigations.build(self.lab_values(), self.custom_labs(), self.imaging(),
                                    self.sex_getter())

    def set_investigations(self, inv: Investigations) -> None:
        """Fill the tabs from a saved case."""
        self.clear()
        for panel, values in inv.lab_values().items():
            if panel in self.panel_vars:
                self.panel_vars[panel].set(True)
                self._toggle_panel(panel)
                self.panel_grids[panel].set_values(values)
        for i, row in enumerate(inv.custom_labs()):
            if i >= len(self.custom_rows):
                self.add_custom_row()
            for w, key in zip(self.custom_rows[i], ("name", "value", "unit"), strict=True):
                w.delete(0, "end")
                if row[key]:
                    w.insert(0, row[key])
        for rep in inv.imaging:
            if rep.modality not in IMAGING_MODALITIES:
                continue
            for study in rep.studies:
                var = self.study_vars[rep.modality].get(study)
                if var is not None:
                    var.set(True)
            if rep.findings:
                self.findings[rep.modality].insert("1.0", rep.findings)
            if rep.impression:
                self.impressions[rep.modality].insert(0, rep.impression)
        self.refresh_marks()

    def fill_from_report(self, values: dict[str, dict[str, str]],
                         others: list[dict[str, str]]) -> tuple[int, list[str]]:
        """Put values read from reports into the lab tab.

        Ticks the matching panels and adds results without a catalog field as "Other
        tests" rows. Never overwrites a value the doctor already typed; where the
        report says something different, it is returned as a conflict for the doctor
        to see (e.g. ``"Malaria …: you entered Negative, report says Positive"``).

        Returns:
            ``(values filled, conflicts)``.
        """
        filled = 0
        conflicts: list[str] = []
        for panel, kv in values.items():
            if panel not in self.panel_vars:
                continue
            if not self.panel_vars[panel].get():
                self.panel_vars[panel].set(True)
                self._toggle_panel(panel)
            grid = self.panel_grids[panel]
            for k, v in kv.items():
                typed = grid.value(k) if k in grid.inputs else ""
                if typed and typed.strip().lower() != v.strip().lower():
                    conflicts.append(f"{grid.params[k].name}: you entered {typed}, "
                                     f"report says {v}")
            new = {k: v for k, v in kv.items() if k in grid.inputs and not grid.value(k)}
            grid.set_values(new)
            filled += len(new)
        have = {n.get().strip().lower() for n, _v, _u in self.custom_rows}
        for row in others:
            name = row.get("name", "").strip()
            if not name or not row.get("value", "").strip() or name.lower() in have:
                continue
            empty = next((r for r in self.custom_rows
                          if not r[0].get().strip() and not r[1].get().strip()), None)
            if empty is None:
                self.add_custom_row(name, row["value"], row.get("unit", ""))
            else:
                for w, text in zip(empty, (name, row["value"], row.get("unit", "")), strict=True):
                    w.delete(0, "end")
                    if text:
                        w.insert(0, text)
            have.add(name.lower())
            filled += 1
        self.refresh_marks()
        return filled, conflicts

    def clear(self) -> None:
        """Empty every tab."""
        for panel, var in self.panel_vars.items():
            var.set(False)
            grid = self.panel_grids.get(panel)
            if grid is not None:
                grid.clear()
                grid.grid_remove()
        for row in self.custom_rows:
            for w in row:
                w.delete(0, "end")
        for modality in IMAGING_MODALITIES:
            for var in self.study_vars[modality].values():
                var.set(False)
            self.findings[modality].delete("1.0", "end")
            self.impressions[modality].delete(0, "end")
        self.tabs.select(TAB_LABS)
        self.refresh_marks()

    def on_sex_changed(self) -> None:
        """Recompute sex-specific reference ranges and flags."""
        for grid in self.panel_grids.values():
            grid.refresh_ranges()

    def refresh_marks(self) -> None:
        """Mark tabs that contain data with ``•``."""
        self.tabs.mark(TAB_LABS, bool(self.lab_values() or self.custom_labs()))
        imaging = self.imaging()
        for modality in IMAGING_MODALITIES:
            self.tabs.mark(modality, modality in imaging)
