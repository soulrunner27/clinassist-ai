"""Settings: AI backend (local Ollama vs. free cloud fallback), models, storage."""

from __future__ import annotations

from dataclasses import replace
from tkinter import filedialog, messagebox
from typing import TYPE_CHECKING, Any

import customtkinter as ctk

from src.config import (
    BACKEND_CLOUD,
    BACKEND_OLLAMA,
    CLOUD_MODELS,
    OLLAMA_MODELS,
    AppConfig,
    ConfigError,
)
from src.core.controller import TASK_TEST_CONNECTION
from src.core.worker import EventType, WorkerEvent
from src.ui.theme import ThemeConfig as T
from src.ui.widgets import card, field_label

if TYPE_CHECKING:
    from src.ui.app import App

CLOUD_PRIVACY_WARNING = (
    "⚠ Cloud mode sends case text over the internet to Google AI Studio (free tier). "
    "Patient names, phone numbers, emails, IDs, dates of birth and addresses are "
    "automatically redacted, and you must review and confirm the de-identified text "
    "before every request. Lab report images are never sent. Local Ollama mode keeps "
    "everything on this PC."
)


class SettingsFrame(ctk.CTkFrame):
    """Model selection, cloud fallback key and database tools."""

    def __init__(self, master: Any, app: App) -> None:
        """Build the view from the current config."""
        super().__init__(master, fg_color=T.color("bg_primary"), corner_radius=0)
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        cfg = app.controller.config

        ctk.CTkLabel(self, text="Settings", font=T.font_title(), anchor="w",
                     text_color=T.color("text_primary")).grid(
            row=0, column=0, sticky="ew", padx=24, pady=(24, 12))

        # --- AI backend ----------------------------------------------------
        ai, body = card(self, "AI Engine")
        ai.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 12))
        body.grid_columnconfigure((0, 1), weight=1)
        self.backend_var = ctk.StringVar(value=cfg.ai_backend)
        ctk.CTkRadioButton(body, text="Local Ollama (100% Offline) — recommended",
                           variable=self.backend_var, value=BACKEND_OLLAMA, font=T.font_body(),
                           fg_color=T.color("accent"), command=self._sync).grid(
            row=0, column=0, columnspan=2, sticky="w")
        ctk.CTkRadioButton(body, text="Free Cloud API (Google AI Studio) — de-identified",
                           variable=self.backend_var, value=BACKEND_CLOUD, font=T.font_body(),
                           fg_color=T.color("accent"), command=self._sync).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))

        field_label(body, "Ollama URL").grid(row=2, column=0, sticky="w", pady=(12, 0))
        field_label(body, "Local model").grid(row=2, column=1, sticky="w", padx=(12, 0),
                                              pady=(12, 0))
        self.url_entry = ctk.CTkEntry(body, **T.input_kwargs())
        self.url_entry.insert(0, cfg.ollama_url)
        self.url_entry.grid(row=3, column=0, sticky="ew")
        self.model_var = ctk.StringVar(value=cfg.ollama_model)
        self.model_box = ctk.CTkComboBox(body, values=list(OLLAMA_MODELS),
                                         variable=self.model_var, font=T.font_body(),
                                         corner_radius=T.CONTROL_RADIUS)
        self.model_box.grid(row=3, column=1, sticky="ew", padx=(12, 0))
        ctk.CTkLabel(body, text="medgemma2:e4b ≈ 16 GB RAM · medgemma2:26b ≈ 24–32 GB RAM/VRAM",
                     font=T.font_caption(), text_color=T.color("text_muted"), anchor="w").grid(
            row=4, column=0, columnspan=2, sticky="ew")

        field_label(body, "Cloud model").grid(row=5, column=0, sticky="w", pady=(12, 0))
        field_label(body, "Google AI Studio API key (stored only on this PC)").grid(
            row=5, column=1, sticky="w", padx=(12, 0), pady=(12, 0))
        self.cloud_model_var = ctk.StringVar(value=cfg.cloud_model)
        self.cloud_menu = ctk.CTkOptionMenu(body, values=list(CLOUD_MODELS),
                                            variable=self.cloud_model_var, font=T.font_body(),
                                            corner_radius=T.CONTROL_RADIUS,
                                            fg_color=T.color("bg_surface_alt"),
                                            button_color=T.color("border"),
                                            text_color=T.color("text_primary"))
        self.cloud_menu.grid(row=6, column=0, sticky="ew")
        self.key_entry = ctk.CTkEntry(body, show="•", **T.input_kwargs())
        self.key_entry.insert(0, cfg.cloud_api_key)
        self.key_entry.grid(row=6, column=1, sticky="ew", padx=(12, 0))
        self.warning = ctk.CTkLabel(body, text=CLOUD_PRIVACY_WARNING, font=T.font_caption(),
                                    text_color=T.color("status_warn"), anchor="w",
                                    justify="left", wraplength=760)
        self.warning.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(10, 0))

        bar = ctk.CTkFrame(body, fg_color="transparent")
        bar.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(14, 0))
        self.test_btn = ctk.CTkButton(bar, text="Test Connection", width=140,
                                      command=self.test_connection,
                                      **T.secondary_button_kwargs())
        self.test_btn.pack(side="left")
        ctk.CTkButton(bar, text="Save Settings", width=140, command=self.save,
                      **T.primary_button_kwargs()).pack(side="left", padx=8)
        self.result_label = ctk.CTkLabel(bar, text="", font=T.font_caption(), anchor="w",
                                         justify="left", wraplength=480)
        self.result_label.pack(side="left", padx=8, fill="x", expand=True)

        # --- storage ---------------------------------------------------------
        st, body2 = card(self, "Local Storage")
        st.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 24))
        self.db_label = ctk.CTkLabel(body2, font=T.font_body(), anchor="w", justify="left",
                                     text_color=T.color("text_primary"), wraplength=760)
        self.db_label.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(body2, font=T.font_caption(), anchor="w", justify="left", wraplength=760,
                     text_color=T.color("text_muted"),
                     text="Protect this PC with a Windows password and BitLocker / device "
                          "encryption. Back up to an encrypted USB drive.").grid(
            row=1, column=0, sticky="ew", pady=(4, 0))
        btns = ctk.CTkFrame(body2, fg_color="transparent")
        btns.grid(row=2, column=0, sticky="w", pady=(10, 0))
        ctk.CTkButton(btns, text="Backup Database…", width=160, command=self.backup,
                      **T.secondary_button_kwargs()).pack(side="left")
        ctk.CTkButton(btns, text="Export Training Data (JSONL)…", width=230,
                      command=self.export_training,
                      **T.secondary_button_kwargs()).pack(side="left", padx=8)
        ctk.CTkLabel(body2, font=T.font_caption(), anchor="w", justify="left", wraplength=760,
                     text_color=T.color("text_muted"),
                     text="Training export: one line per case with age, sex, the structured "
                          "case sheet, investigations, your working and confirmed final "
                          "diagnosis and the AI outputs. No names or contact details are "
                          "stored. Keep the file on this PC or an encrypted drive.").grid(
            row=3, column=0, sticky="ew", pady=(6, 0))

        app.register_handler(TASK_TEST_CONNECTION, self._on_test_event)
        self.reload()

    # ------------------------------------------------------------------ state
    def reload(self) -> None:
        """Refresh labels from the active config."""
        self.db_label.configure(
            text=f"Database: {self.app.controller.config.resolved_db_path()}")
        self._sync()

    def _sync(self) -> None:
        cloud = self.backend_var.get() == BACKEND_CLOUD
        self.cloud_menu.configure(state="normal" if cloud else "disabled")
        self.key_entry.configure(state="normal" if cloud else "disabled")
        self.model_box.configure(state="disabled" if cloud else "normal")
        self.url_entry.configure(state="disabled" if cloud else "normal")

    def form_config(self) -> AppConfig:
        """Return a new config built from the form (not yet validated)."""
        return replace(
            self.app.controller.config,
            ai_backend=self.backend_var.get(),
            ollama_url=self.url_entry.get().strip(),
            ollama_model=self.model_var.get().strip(),
            cloud_model=self.cloud_model_var.get(),
            cloud_api_key=self.key_entry.get().strip(),
        )

    def _show(self, text: str, token: str) -> None:
        self.result_label.configure(text=text, text_color=T.color(token))

    # ---------------------------------------------------------------- actions
    def test_connection(self) -> None:
        """Test the (unsaved) form settings in a worker thread."""
        cfg = self.form_config()
        try:
            cfg.validate()
        except ConfigError as exc:
            self._show(str(exc), "status_err")
            return
        self._show("Testing…", "text_muted")
        self.test_btn.configure(state="disabled")
        self.app.controller.test_connection_async(cfg, self.app.events)

    def _on_test_event(self, ev: WorkerEvent) -> None:
        if ev.type == EventType.TASK_COMPLETE:
            self.test_btn.configure(state="normal")
            self._show(ev.payload["message"],
                       "status_ok" if ev.payload["ok"] else "status_err")
        elif ev.type == EventType.TASK_ERROR:
            self.test_btn.configure(state="normal")
            self._show(ev.payload["message"], "status_err")

    def save(self) -> None:
        """Validate and persist settings, then refresh status badges."""
        cfg = self.form_config()
        if cfg.ai_backend == BACKEND_CLOUD and not messagebox.askyesno(
            "Enable cloud fallback?",
            CLOUD_PRIVACY_WARNING + "\n\nEnable cloud mode?", icon="warning",
        ):
            return
        try:
            self.app.controller.save_settings(cfg)
        except ConfigError as exc:
            self._show(str(exc), "status_err")
            return
        self._show("Settings saved.", "status_ok")
        self.reload()
        self.app.check_services()

    def backup(self) -> None:
        """Copy the SQLite database to a user-chosen folder."""
        folder = filedialog.askdirectory(title="Choose backup folder")
        if not folder:
            return
        try:
            out = self.app.controller.backup_database(folder)
        except Exception as exc:  # noqa: BLE001 - show any I/O or sqlite failure
            messagebox.showerror("Backup failed", str(exc))
            return
        messagebox.showinfo("Backup complete", f"Database copied to:\n{out}")

    def export_training(self) -> None:
        """Export all cases as JSON Lines for offline model training."""
        path = filedialog.asksaveasfilename(
            title="Export training data", defaultextension=".jsonl",
            initialfile="clinassist_training_data.jsonl",
            filetypes=[("JSON Lines", "*.jsonl")],
        )
        if not path:
            return
        try:
            out, count = self.app.controller.export_training_data(path)
        except Exception as exc:  # noqa: BLE001 - show any I/O or sqlite failure
            messagebox.showerror("Export failed", str(exc))
            return
        messagebox.showinfo("Export complete", f"{count} case(s) written to:\n{out}")
