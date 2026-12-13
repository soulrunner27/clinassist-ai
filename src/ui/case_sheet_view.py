"""Step 1 structured case sheet: tabs mirroring the paper "History and Clinical Examination".

Tabs: Complaints → History → Vitals & General → Systemic Exam. The provisional
(working) diagnosis sits below the tabs so it is always visible. Nothing is
compulsory. Typing savers: autocomplete from past entries, one-click complaint /
duration / comorbidity chips, "Normal" buttons per system, "All absent" for
general signs and live High/Low flags on vitals.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from src.core.case_sheet import (
    COMMON_COMPLAINTS,
    COMORBIDITIES,
    DURATIONS,
    GENERAL_SIGNS,
    PERSONAL_HABITS,
    SIGN_VALUES,
    SYSTEM_NORMALS,
    SYSTEMS,
    VITALS,
    CaseSheet,
    vital_flag,
)
from src.core.scores import AVPU_VALUES, O2_VALUES, news2, qsofa
from src.ui.autocomplete import attach
from src.ui.feedback import tooltip
from src.ui.keyboard import enable_editable_keys, enable_shorthand, reveal_on_focus
from src.ui.theme import ThemeConfig as T
from src.ui.widgets import TabStrip, append_phrase, chip_grid, field_label

SuggestFn = Callable[[str, str], list[str]]

TAB_COMPLAINTS = "1 · Complaints & Vitals"
TAB_HISTORY = "2 · History (optional)"
TAB_SYSTEMIC = "3 · Examination (optional)"
TAB_VITALS = TAB_COMPLAINTS  # vitals now live on the first tab (kept for compatibility)
TAB_HELP = {
    TAB_COMPLAINTS: "The essentials: complaints, vitals and early-warning scores. "
                    "Often this tab + the working diagnosis is enough.",
    TAB_HISTORY: "Past, family, personal, allergy and obstetric history — only if relevant.",
    TAB_SYSTEMIC: "General signs, CVS/RS/Abdomen/CNS and local examination — "
                  "one-click 'Normal' buttons available.",
}
DICTATION_TIP = ("Tip: press  ⊞ Win + H  to dictate by voice (built into Windows). "
                 "Shorthand like c/o, h/o, k/c/o, sob, cp, n/v, b/l, abd, htn, x3d "
                 "expands automatically.")

VITAL_PLACEHOLDERS = {"temp": "e.g. 102", "pulse": "e.g. 130", "bp": "120/80", "rr": "e.g. 18",
                      "spo2": "e.g. 99", "rbs": "mg/dL", "weight": "kg"}


def _segmented(master: Any, values: tuple[str, ...], width: int = 210) -> ctk.CTkSegmentedButton:
    seg = ctk.CTkSegmentedButton(
        master, values=list(values), width=width, height=28, font=T.font_caption(),
        selected_color=T.color("accent"), selected_hover_color=T.color("accent_hover"),
        unselected_color=T.color("bg_surface_alt"), unselected_hover_color=T.color("border"),
        text_color=T.color("text_primary"), fg_color=T.color("bg_surface_alt"))
    seg.set(values[0])
    return seg


class CaseSheetForm(ctk.CTkFrame):
    """Tabbed History & Clinical Examination form (sections 1–10)."""

    def __init__(self, master: Any, suggest: SuggestFn,
                 on_import: Callable[[], None] | None = None) -> None:
        """Build all tabs. ``suggest(field, text)`` powers autocomplete.

        ``on_import`` (optional) is called by the "history from photo / PDF" button.
        """
        super().__init__(master, fg_color="transparent")
        self.on_import = on_import
        self.grid_columnconfigure(0, weight=1)
        self.suggest = suggest
        self.texts: dict[str, ctk.CTkTextbox | ctk.CTkEntry] = {}
        self.personal: dict[str, ctk.CTkSegmentedButton] = {}
        self.vitals: dict[str, ctk.CTkEntry] = {}
        self.vital_flags: dict[str, ctk.CTkLabel] = {}
        self.signs: dict[str, ctk.CTkSegmentedButton] = {}
        self.vital_choices: dict[str, ctk.CTkSegmentedButton] = {}

        self.tabs = TabStrip(self)
        self.tabs.grid(row=0, column=0, sticky="ew")
        first = self.tabs.add(TAB_COMPLAINTS)
        self._build_complaints(first)
        self._build_vitals(first, row0=6)
        self._build_history(self.tabs.add(TAB_HISTORY))
        exam = self.tabs.add(TAB_SYSTEMIC)
        self._build_signs(exam)
        self._build_systemic(exam, row0=3)
        for name, text in TAB_HELP.items():
            tooltip(self.tabs.buttons[name], text)
        self.tabs.on_change = lambda _n: self.refresh_marks()  # only once all tabs exist

        dx = ctk.CTkFrame(self, fg_color="transparent")
        dx.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        dx.grid_columnconfigure(0, weight=1)
        field_label(dx, "10. Provisional (working) diagnosis — the AI will challenge it to "
                        "avoid anchoring bias").grid(row=0, column=0, sticky="w")
        self._entry(dx, "provisional_diagnosis", "e.g. Viral fever / Dengue fever").grid(
            row=1, column=0, sticky="ew")

    # ================================================================ builders
    def _textbox(self, master: Any, key: str, height: int = 70) -> ctk.CTkTextbox:
        box = ctk.CTkTextbox(master, height=height, wrap="word", **T.input_kwargs())
        enable_editable_keys(box)
        enable_shorthand(box)
        attach(box, key, self.suggest)
        box._textbox.bind("<KeyRelease>", lambda _e: self._mark_soon(), add="+")  # noqa: SLF001
        self.texts[key] = box
        return box

    def _entry(self, master: Any, key: str, placeholder: str = "") -> ctk.CTkEntry:
        entry = ctk.CTkEntry(master, placeholder_text=placeholder, **T.input_kwargs())
        enable_shorthand(entry)
        attach(entry, key, self.suggest)
        reveal_on_focus(entry)
        entry.bind("<KeyRelease>", lambda _e: self._mark_soon(), add="+")
        self.texts[key] = entry
        return entry

    def _build_complaints(self, tab: ctk.CTkFrame) -> None:
        field_label(tab, "1. Chief complaints / O.D.P. — type a few letters for past entries "
                         "(↓ to choose, Enter/Tab to accept)").grid(row=0, column=0, sticky="w")
        box = self._textbox(tab, "chief_complaints", height=90)
        box.grid(row=1, column=0, sticky="ew")
        tooltip(box, "Type freely or click the buttons below. Past phrases are suggested as "
                     "you type. Win+H = voice typing.")
        ctk.CTkLabel(tab, text=DICTATION_TIP, font=T.font_caption(), anchor="w",
                     text_color=T.color("accent")).grid(row=2, column=0, sticky="w")
        chip_grid(tab, COMMON_COMPLAINTS, lambda v: self._append("chief_complaints", v),
                  columns=5).grid(row=3, column=0, sticky="ew", pady=(4, 0))
        chip_grid(tab, DURATIONS, lambda v: self._append("chief_complaints", v),
                  columns=8).grid(row=4, column=0, sticky="ew")

    def _build_history(self, tab: ctk.CTkFrame) -> None:
        tab.grid_columnconfigure((0, 1), weight=1)
        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.grid(row=0, column=0, columnspan=2, sticky="ew")
        top.grid_columnconfigure(0, weight=1)
        field_label(top, "2. Past history — H/O operation / hospitalisation / illnesses").grid(
            row=0, column=0, sticky="w")
        self.import_btn = ctk.CTkButton(
            top, text="📷 Fill from photo / PDF…", width=190,
            command=lambda: self.on_import() if self.on_import else None,
            **{**T.secondary_button_kwargs(), "font": T.font_caption(), "height": 26})
        self.import_btn.grid(row=0, column=1, sticky="e")
        tooltip(self.import_btn, "Take a photo of a handwritten or printed history page (or "
                                 "choose a PDF). The offline AI reads it and fills this form "
                                 "for you to check. Nothing is uploaded.")
        self._textbox(tab, "past_history", height=50).grid(row=1, column=0, columnspan=2,
                                                            sticky="ew")
        chip_grid(tab, COMORBIDITIES, lambda v: self._append("past_history", v),
                  columns=9).grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0))

        field_label(tab, "3. Family history").grid(row=3, column=0, sticky="w", pady=(8, 0))
        field_label(tab, "5. Drug allergy & blood transfusion").grid(
            row=3, column=1, sticky="w", padx=(12, 0), pady=(8, 0))
        self._entry(tab, "family_history", "e.g. Father — DM, HTN").grid(row=4, column=0,
                                                                         sticky="ew")
        allergy = ctk.CTkFrame(tab, fg_color="transparent")
        allergy.grid(row=4, column=1, sticky="ew", padx=(12, 0))
        allergy.grid_columnconfigure(0, weight=1)
        self._entry(allergy, "allergy_transfusion", "e.g. Sulfa allergy").grid(
            row=0, column=0, sticky="ew")
        ctk.CTkButton(allergy, text="No known allergy", width=130,
                      command=lambda: self._set("allergy_transfusion",
                                                "No known drug allergy, no H/O transfusion"),
                      **{**T.secondary_button_kwargs(), "font": T.font_caption()}).grid(
            row=0, column=1, padx=(6, 0))

        field_label(tab, "4. Personal history").grid(row=5, column=0, columnspan=2, sticky="w",
                                                     pady=(8, 0))
        grid = ctk.CTkFrame(tab, fg_color="transparent")
        grid.grid(row=6, column=0, columnspan=2, sticky="ew")
        for i, (key, label, values) in enumerate(PERSONAL_HABITS):
            r, c = divmod(i, 3)
            ctk.CTkLabel(grid, text=label, font=T.font_body(), width=70, anchor="w",
                         text_color=T.color("text_primary")).grid(row=r, column=c * 2,
                                                                  sticky="w", padx=(0, 4), pady=3)
            seg = _segmented(grid, values, width=190)
            seg.configure(command=lambda _v: self._mark_soon())
            seg.grid(row=r, column=c * 2 + 1, sticky="w", padx=(0, 18), pady=3)
            self.personal[key] = seg

        field_label(tab, "6. Obstetric & gynaecological history (LMP, G P L A …)").grid(
            row=7, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self._entry(tab, "obs_gyn", "e.g. LMP 7 weeks ago, G2P1L1").grid(
            row=8, column=0, columnspan=2, sticky="ew")

    def _build_vitals(self, tab: ctk.CTkFrame, row0: int = 0) -> None:
        field_label(tab, "7. Vitals — abnormal values are flagged; NEWS2 / qSOFA are "
                         "calculated for you").grid(row=row0, column=0, sticky="w", pady=(12, 0))
        grid = ctk.CTkFrame(tab, fg_color="transparent")
        grid.grid(row=row0 + 1, column=0, sticky="ew")
        for i, (key, label, unit, _rng) in enumerate(VITALS):
            r, c = divmod(i, 7 if len(VITALS) <= 7 else 4)
            grid.grid_columnconfigure(c, weight=1, uniform="vitals")
            cell = ctk.CTkFrame(grid, fg_color="transparent")
            cell.grid(row=r, column=c, sticky="ew", padx=(0, 8), pady=4)
            cell.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(cell, text=f"{label} ({unit})", font=T.font_caption(), anchor="w",
                         text_color=T.color("text_muted")).grid(row=0, column=0, sticky="w")
            flag = ctk.CTkLabel(cell, text="", font=T.font_caption(), anchor="e",
                                text_color=T.color("status_err"))
            flag.grid(row=0, column=1, sticky="e")
            entry = ctk.CTkEntry(cell, placeholder_text=VITAL_PLACEHOLDERS.get(key, ""),
                                 **T.input_kwargs())
            entry.grid(row=1, column=0, columnspan=2, sticky="ew")
            entry.bind("<KeyRelease>", lambda _e, k=key: self._update_vital(k), add="+")
            reveal_on_focus(entry)
            self.vitals[key], self.vital_flags[key] = entry, flag

        extra = ctk.CTkFrame(tab, fg_color="transparent")
        extra.grid(row=row0 + 2, column=0, sticky="ew", pady=(6, 0))
        for col, (key, label, values) in enumerate((
                ("avpu", "Consciousness (AVPU)", AVPU_VALUES),
                ("o2", "Breathing", O2_VALUES))):
            field_label(extra, label).grid(row=0, column=col, sticky="w", padx=(0, 24))
            seg = _segmented(extra, values, width=430 if key == "avpu" else 230)
            seg.configure(command=lambda _v: self._update_scores())
            seg.grid(row=1, column=col, sticky="w", padx=(0, 24))
            self.vital_choices[key] = seg
        self.score_label = ctk.CTkLabel(tab, text="", font=T.font_body_bold(), anchor="w",
                                        justify="left", wraplength=900,
                                        text_color=T.color("text_muted"))
        self.score_label.grid(row=row0 + 3, column=0, sticky="ew", pady=(8, 0))
        tooltip(self.score_label, "NEWS2 (Royal College of Physicians) and qSOFA (Sepsis-3) "
                                  "are calculated automatically. Missing vitals give a "
                                  "minimum score, never false reassurance.")

    def _build_signs(self, tab: ctk.CTkFrame) -> None:
        head = ctk.CTkFrame(tab, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew")
        head.grid_columnconfigure(0, weight=1)
        field_label(head, "General signs (leave '—' if not examined)").grid(row=0, column=0,
                                                                          sticky="w")
        ctk.CTkButton(head, text="Mark all Absent (NAD)", width=170,
                      command=self._signs_all_absent,
                      **{**T.secondary_button_kwargs(), "font": T.font_caption()}).grid(
            row=0, column=1, sticky="e")
        signs = ctk.CTkFrame(tab, fg_color="transparent")
        signs.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        for i, (key, label) in enumerate(GENERAL_SIGNS):
            r, c = divmod(i, 2)
            ctk.CTkLabel(signs, text=label, font=T.font_body(), width=100, anchor="w",
                         text_color=T.color("text_primary")).grid(row=r, column=c * 2,
                                                                  sticky="w", pady=3)
            seg = _segmented(signs, SIGN_VALUES, width=210)
            seg.configure(command=lambda _v: self._mark_soon())
            seg.grid(row=r, column=c * 2 + 1, sticky="w", padx=(0, 30), pady=3)
            self.signs[key] = seg

    def _build_systemic(self, master: ctk.CTkFrame, row0: int = 0) -> None:
        tab = ctk.CTkFrame(master, fg_color="transparent")
        tab.grid(row=row0, column=0, sticky="ew")
        tab.grid_columnconfigure(1, weight=1)
        head = ctk.CTkFrame(tab, fg_color="transparent")
        head.grid(row=0, column=0, columnspan=3, sticky="ew")
        head.grid_columnconfigure(0, weight=1)
        field_label(head, "8. Systemic examination").grid(row=0, column=0, sticky="w")
        ctk.CTkButton(head, text="All systems normal", width=160, command=self._all_normal,
                      **{**T.secondary_button_kwargs(), "font": T.font_caption()}).grid(
            row=0, column=1, sticky="e")
        for i, (key, label) in enumerate(SYSTEMS, start=1):
            ctk.CTkLabel(tab, text=label, font=T.font_body(), width=90, anchor="w",
                         text_color=T.color("text_primary")).grid(row=i, column=0, sticky="w",
                                                                  pady=4)
            self._entry(tab, key, "type findings, or click Normal →").grid(
                row=i, column=1, sticky="ew", pady=4)
            ctk.CTkButton(tab, text="Normal", width=70,
                          command=lambda k=key: self._set(k, SYSTEM_NORMALS[k]),
                          **{**T.secondary_button_kwargs(), "font": T.font_caption()}).grid(
                row=i, column=2, padx=(6, 0), pady=4)
        n = len(SYSTEMS) + 1
        field_label(tab, "9. Local examination").grid(row=n, column=0, columnspan=3, sticky="w",
                                                      pady=(8, 0))
        self._textbox(tab, "local_exam", height=60).grid(row=n + 1, column=0, columnspan=3,
                                                          sticky="ew")

    # ================================================================ actions
    def _append(self, key: str, phrase: str) -> None:
        append_phrase(self.texts[key], phrase)
        self.refresh_marks()

    def _set(self, key: str, text: str) -> None:
        w = self.texts[key]
        if isinstance(w, ctk.CTkTextbox):
            w.delete("1.0", "end")
            w.insert("1.0", text)
        else:
            w.delete(0, "end")
            w.insert(0, text)
        self.refresh_marks()

    def _all_normal(self) -> None:
        for key, _label in SYSTEMS:
            if not self._get(key):
                self._set(key, SYSTEM_NORMALS[key])

    def _signs_all_absent(self) -> None:
        for seg in self.signs.values():
            if seg.get() == SIGN_VALUES[0]:
                seg.set("Absent")
        self.refresh_marks()

    def _update_vital(self, key: str) -> None:
        flag = vital_flag(key, self.vitals[key].get())
        self.vital_flags[key].configure(text=f"▲ {flag}" if flag == "High" else
                                        (f"▼ {flag}" if flag == "Low" else ""))
        self._update_scores()

    def _update_scores(self) -> None:
        """Recompute NEWS2 / qSOFA live from the entered vitals."""
        vitals = self.get_sheet().to_dict()["vitals"]
        n, q = news2(vitals), qsofa(vitals)
        if not n.components:
            self.score_label.configure(text="NEWS2 / qSOFA appear here as you enter vitals.",
                                       text_color=T.color("text_muted"))
        else:
            token = {"High": "status_err", "Medium": "status_warn",
                     "Low-medium": "status_warn"}.get(n.risk, "status_ok")
            if q.positive:
                token = "status_err"
            lines = [f"⚠ {n.summary()}" if token != "status_ok" else n.summary()]
            if n.complete or n.risk != "Low":
                lines.append(f"Response: {n.response}")
            if len(q.missing) < 3:
                lines.append(q.summary())
            self.score_label.configure(text="\n".join(lines), text_color=T.color(token))
        self._mark_soon()

    _mark_job: str | None = None

    def _mark_soon(self) -> None:
        if self._mark_job is not None:
            self.after_cancel(self._mark_job)
        self._mark_job = self.after(300, self._run_marks)

    def _run_marks(self) -> None:
        self._mark_job = None
        self.refresh_marks()

    def refresh_marks(self) -> None:
        """Mark tabs that contain data with ``•``."""
        d = self.get_sheet().to_dict()
        self.tabs.mark(TAB_COMPLAINTS, bool(d["chief_complaints"] or d["vitals"]))
        self.tabs.mark(TAB_HISTORY, any(d[k] for k in ("past_history", "family_history",
                                                        "allergy_transfusion", "obs_gyn",
                                                        "personal")))
        self.tabs.mark(TAB_SYSTEMIC, any(d[k] for k in ("cvs", "rs", "abdomen", "cns",
                                                         "local_exam", "general_signs")))

    # ================================================================ data
    def _get(self, key: str) -> str:
        w = self.texts[key]
        if isinstance(w, ctk.CTkTextbox):
            return w.get("1.0", "end").strip()
        return w.get().strip()

    def get_sheet(self) -> CaseSheet:
        """Return the form contents as a :class:`CaseSheet`."""
        return CaseSheet(
            **{k: self._get(k) for k in self.texts},
            personal={k: s.get() for k, s in self.personal.items()},
            vitals={k: e.get() for k, e in self.vitals.items()}
            | {k: s.get() for k, s in self.vital_choices.items()},
            general_signs={k: s.get() for k, s in self.signs.items()},
        )

    def set_sheet(self, sheet: CaseSheet) -> None:
        """Fill the form from a stored :class:`CaseSheet` (History → Open)."""
        self.clear()
        d = sheet.to_dict()
        if d.get("exam_notes") and not d.get("local_exam"):
            d["local_exam"] = d["exam_notes"]  # older free-text examination
        for key in self.texts:
            if d.get(key):
                self._set(key, d[key])
        for key, seg in self.personal.items():
            if d["personal"].get(key) in seg.cget("values"):
                seg.set(d["personal"][key])
        for key, entry in self.vitals.items():
            if d["vitals"].get(key):
                entry.insert(0, d["vitals"][key])
                self._update_vital(key)
        for key, seg in self.vital_choices.items():
            if d["vitals"].get(key) in seg.cget("values"):
                seg.set(d["vitals"][key])
        for key, seg in self.signs.items():
            if d["general_signs"].get(key) in SIGN_VALUES:
                seg.set(d["general_signs"][key])
        self._update_scores()
        self.refresh_marks()

    def clear(self) -> None:
        """Empty every field and return to the first tab."""
        for w in self.texts.values():
            if isinstance(w, ctk.CTkTextbox):
                w.delete("1.0", "end")
            else:
                w.delete(0, "end")
        for seg in self.personal.values():
            seg.set(seg.cget("values")[0])
        for key, entry in self.vitals.items():
            entry.delete(0, "end")
            self.vital_flags[key].configure(text="")
        for seg in self.vital_choices.values():
            seg.set(seg.cget("values")[0])
        for seg in self.signs.values():
            seg.set(SIGN_VALUES[0])
        self._update_scores()
        self.tabs.select(TAB_COMPLAINTS)
        self.refresh_marks()
