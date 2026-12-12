"""Root window: grid layout, view router, lifecycle hooks and the 50 ms queue poller."""

from __future__ import annotations

import logging
import queue
import tkinter.font as tkfont
from collections.abc import Callable
from tkinter import messagebox

import customtkinter as ctk

from src.config import APP_NAME, ConfigError
from src.core.controller import TASK_SERVICES, AppController
from src.core.worker import EventType, WorkerEvent
from src.ui.autocomplete import Autocomplete
from src.ui.feedback import ToastManager
from src.ui.history_view import HistoryFrame
from src.ui.keyboard import install_page_keys
from src.ui.settings_view import SettingsFrame
from src.ui.sidebar import SidebarFrame
from src.ui.theme import ThemeConfig as T
from src.ui.workspace import MainWorkspaceFrame

logger = logging.getLogger(__name__)

MAX_EVENTS_PER_TICK = 200
SERVICE_RECHECK_MS = 30_000

EventHandler = Callable[[WorkerEvent], None]


class App(ctk.CTk):
    """ClinAssist AI main window."""

    def __init__(
        self, controller: AppController | None = None, check_on_start: bool = True
    ) -> None:
        """Create the window. ``controller`` is injectable for tests."""
        self.controller = controller or AppController()
        ctk.set_appearance_mode(self.controller.config.theme)
        ctk.set_default_color_theme("blue")
        super().__init__(fg_color=T.color("bg_primary"))
        T.resolve_fonts(tkfont.families(self))

        self.title(f"{APP_NAME} — Clinical Decision Support")
        self.geometry(self._fitted_geometry())
        self.minsize(*T.MIN_SIZE)
        self.grid_columnconfigure(0, weight=0, minsize=T.SIDEBAR_WIDTH)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.events: queue.Queue[WorkerEvent] = queue.Queue()
        self._handlers: dict[str, list[EventHandler]] = {}
        self._poll_id: str | None = None
        self._recheck_id: str | None = None
        self._closing = False

        self.sidebar = SidebarFrame(self, on_navigate=self.show_view,
                                    on_theme_change=self.set_theme,
                                    initial_mode=self.controller.config.theme)
        self.sidebar.grid(row=0, column=0, sticky="nsw")

        self.views: dict[str, ctk.CTkFrame] = {
            "workspace": MainWorkspaceFrame(self, self),
            "history": HistoryFrame(self, self),
            "settings": SettingsFrame(self, self),
        }
        for view in self.views.values():
            view.grid(row=0, column=1, sticky="nsew")
            view.grid_remove()
        self.current_view = ""
        self.show_view("workspace")
        install_page_keys(self, self._current_scroll_page)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(seq, lambda _e: Autocomplete.hide_all(), add="+")
        self.bind("<Configure>", self._on_root_configure, add="+")

        self.toasts = ToastManager(self)
        self.bind("<Control-Return>", lambda _e: self._shortcut_run(), add="+")
        self.bind("<Control-n>", lambda _e: self._shortcut_new(), add="+")
        self.bind("<Control-N>", lambda _e: self._shortcut_new(), add="+")

        self.register_handler(TASK_SERVICES, self._on_services_event)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._poll_id = self.after(T.POLL_MS, self._poll_queue)
        if check_on_start:
            self.on_startup()

    def _fitted_geometry(self) -> str:
        """Return ``WxH+X+Y``: the design size (1150x750), shrunk to fit and centred.

        CTk scales geometry by the Windows DPI factor, so the screen size is
        converted to unscaled units first.
        """
        width, height = (int(v) for v in T.WINDOW_SIZE.split("x"))
        try:
            scale = float(self._get_window_scaling())
        except (AttributeError, TypeError, ValueError):
            scale = 1.0
        screen_w = int(self.winfo_screenwidth() / scale)
        screen_h = int(self.winfo_screenheight() / scale)
        width = max(T.MIN_SIZE[0], min(width, screen_w - 40))
        height = max(T.MIN_SIZE[1], min(height, screen_h - 100))  # leave room for taskbar
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height - 60) // 2)
        return f"{width}x{height}+{x}+{y}"

    def notify(self, message: str, kind: str = "info", duration_ms: int | None = None) -> None:
        """Show a non-blocking toast (success / info / warning / error)."""
        try:
            self.toasts.show(message, kind, duration_ms)
        except Exception:  # noqa: BLE001 - feedback must never break the workflow
            logger.exception("Toast failed")

    def _workspace(self) -> MainWorkspaceFrame:
        return self.views["workspace"]  # type: ignore[return-value]

    def _shortcut_run(self) -> str:
        """Ctrl+Enter: run Step 1, or Step 2 once Step 1 exists."""
        if self.current_view == "workspace":
            ws = self._workspace()
            if ws._busy():  # noqa: SLF001
                self.notify("The AI is still working — please wait or press Stop.", "info")
            elif ws.case_id:
                ws.run_step2()
            else:
                ws.run_step1()
        return "break"

    def _shortcut_new(self) -> str:
        self.show_view("workspace")
        self._workspace().new_case()
        return "break"

    def _current_scroll_page(self) -> ctk.CTkScrollableFrame | None:
        view = self.views.get(self.current_view)
        return view if isinstance(view, ctk.CTkScrollableFrame) else None

    def _on_root_configure(self, event: object) -> None:
        if getattr(event, "widget", None) is self:  # window moved/resized
            Autocomplete.hide_all()

    # ------------------------------------------------------------- events
    def register_handler(self, task: str, handler: EventHandler) -> None:
        """Route worker events for ``task`` to ``handler`` (called on the UI thread)."""
        self._handlers.setdefault(task, []).append(handler)

    def _poll_queue(self) -> None:
        """Drain worker events and update widgets safely on the Tk main thread."""
        for _ in range(MAX_EVENTS_PER_TICK):
            try:
                ev = self.events.get_nowait()
            except queue.Empty:
                break
            for handler in self._handlers.get(ev.task, []):
                try:
                    handler(ev)
                except Exception:  # noqa: BLE001 - a UI bug must not stop the poller
                    logger.exception("UI handler failed for task %s", ev.task)
        if not self._closing:
            self._poll_id = self.after(T.POLL_MS, self._poll_queue)

    # ------------------------------------------------------------- lifecycle
    def on_startup(self) -> None:
        """``on_app_startup`` hook: check Ollama + SQLite and schedule periodic rechecks."""
        self.check_services()

    def check_services(self) -> None:
        """Refresh the sidebar status badges in the background."""
        self.sidebar.set_status(None)
        self.controller.check_services_async(self.events)
        if self._recheck_id is not None:
            self.after_cancel(self._recheck_id)
        self._recheck_id = self.after(SERVICE_RECHECK_MS, self._quiet_recheck)

    def _quiet_recheck(self) -> None:
        self._recheck_id = None
        if not self._closing:
            self.controller.check_services_async(self.events)
            self._recheck_id = self.after(SERVICE_RECHECK_MS, self._quiet_recheck)

    def _on_services_event(self, ev: WorkerEvent) -> None:
        if ev.type == EventType.TASK_COMPLETE:
            self.sidebar.set_status(ev.payload, self.controller.engine.model_name)
            ai = ev.payload.get("ai") if isinstance(ev.payload, dict) else None
            ok = bool(ai.get("ok")) if isinstance(ai, dict) else bool(getattr(ai, "ok", False))
            self._workspace().set_engine_status(ok or self.controller.uses_cloud)
        elif ev.type == EventType.TASK_ERROR:
            self.sidebar.set_status({"ai": {"ok": False, "reachable": False}, "db": False})
            self._workspace().set_engine_status(False)

    def on_close(self) -> None:
        """``on_app_shutdown`` hook: stop workers, cancel timers and close the window."""
        self._closing = True
        for after_id in (self._poll_id, self._recheck_id):
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except Exception:  # noqa: BLE001
                    pass
        self.controller.shutdown()
        self.destroy()

    # ------------------------------------------------------------- navigation
    def show_view(self, name: str) -> None:
        """Show one of ``workspace``, ``history`` or ``settings``."""
        if name not in self.views or name == self.current_view:
            return
        if self.current_view:
            self.views[self.current_view].grid_remove()
        self.views[name].grid()
        self.current_view = name
        self.sidebar.set_active(name)
        if name == "history":
            self.views["history"].refresh()  # type: ignore[attr-defined]
        elif name == "settings":
            self.views["settings"].reload()  # type: ignore[attr-defined]

    def set_theme(self, mode: str) -> None:
        """Switch Dark/Light mode and persist the choice."""
        ctk.set_appearance_mode(mode)
        try:
            cfg = self.controller.config
            cfg.theme = mode
            self.controller.config_manager.save(cfg)
        except (ConfigError, OSError):
            logger.warning("Could not persist theme preference")

    def open_case(self, case_id: int) -> None:
        """Load a saved case into the workspace (History → Open)."""
        try:
            full = self.controller.get_full_case(case_id)
        except LookupError as exc:
            messagebox.showerror("Case not found", str(exc))
            return
        workspace: MainWorkspaceFrame = self.views["workspace"]  # type: ignore[assignment]
        workspace.load_case(full)
        self.show_view("workspace")

    def on_case_saved(self) -> None:
        """Called after Step 1/2 persistence so the library stays fresh."""
        if self.current_view == "history":
            self.views["history"].refresh()  # type: ignore[attr-defined]

    def on_case_deleted(self, case_id: int) -> None:
        """Clear the workspace if the open case was deleted."""
        workspace: MainWorkspaceFrame = self.views["workspace"]  # type: ignore[assignment]
        if workspace.case_id == case_id:
            workspace.new_case()
