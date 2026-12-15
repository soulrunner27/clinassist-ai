"""Standard-library background task runner (``threading`` + ``queue``).

Worker threads never touch Tkinter. They push :class:`WorkerEvent` objects onto
a ``queue.Queue`` that the UI drains every 50 ms with ``self.after``.
"""

from __future__ import annotations

import logging
import queue
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from src.ai.cloud_fallback import CloudError
from src.ai.ollama_client import GenerationCancelled, OllamaError
from src.db.case_repository import CaseNotFoundError
from src.docs_parser.pdf_extractor import AttachmentError

logger = logging.getLogger(__name__)

CANCELLED_MESSAGE = "Generation stopped by the doctor."
# Streamed as a chunk when an answer is being regenerated: the UI clears what it showed.
STREAM_RESTART = "\x00restart\x00"


class EventType(StrEnum):
    """Kinds of messages a worker can send to the UI."""

    STREAM_CHUNK = "chunk"
    STATUS_UPDATE = "status"
    TASK_COMPLETE = "done"
    TASK_ERROR = "error"


@dataclass(frozen=True)
class WorkerEvent:
    """A message from a worker thread: ``(type, task name, payload)``."""

    type: EventType
    task: str
    payload: Any = None


class TaskContext:
    """Passed to task functions so they can stream output and observe cancellation."""

    def __init__(self, task: str, out_queue: queue.Queue[WorkerEvent],
                 cancel_event: threading.Event) -> None:
        """Bind the task name, output queue and cancel flag."""
        self.task = task
        self.queue = out_queue
        self.cancel_event = cancel_event

    @property
    def cancelled(self) -> bool:
        """True once cancellation was requested."""
        return self.cancel_event.is_set()

    def raise_if_cancelled(self) -> None:
        """Raise :class:`GenerationCancelled` if cancellation was requested."""
        if self.cancelled:
            raise GenerationCancelled()

    def emit_chunk(self, text: str) -> None:
        """Send a streamed text chunk to the UI."""
        self.queue.put(WorkerEvent(EventType.STREAM_CHUNK, self.task, text))

    def emit_status(self, payload: Any) -> None:
        """Send a status update (string or dict) to the UI."""
        self.queue.put(WorkerEvent(EventType.STATUS_UPDATE, self.task, payload))


class TaskHandle:
    """Handle to a running background task."""

    def __init__(self, name: str, thread: threading.Thread, cancel_event: threading.Event) -> None:
        """Wrap the thread and its cancel flag."""
        self.name = name
        self.thread = thread
        self.cancel_event = cancel_event

    def cancel(self) -> None:
        """Request cooperative cancellation."""
        self.cancel_event.set()

    @property
    def is_running(self) -> bool:
        """True while the worker thread is alive."""
        return self.thread.is_alive()

    def join(self, timeout: float | None = None) -> None:
        """Wait for the worker thread to finish."""
        self.thread.join(timeout)


def user_message(exc: BaseException) -> str:
    """Convert an exception into a clear, PHI-free message for the doctor."""
    if isinstance(exc, (OllamaError, CloudError, AttachmentError, CaseNotFoundError, ValueError)):
        return str(exc)
    if isinstance(exc, sqlite3.Error):
        return f"Local database error: {exc}"
    if isinstance(exc, OSError):
        return f"File error: {exc.strerror or exc}"
    return f"Unexpected error ({type(exc).__name__}). See the log file for details."


class TaskRunner:
    """Starts daemon worker threads and tracks them for clean shutdown."""

    def __init__(self) -> None:
        """Create an empty runner."""
        self._handles: list[TaskHandle] = []
        self._lock = threading.Lock()

    def start(
        self,
        name: str,
        fn: Callable[[TaskContext], Any],
        out_queue: queue.Queue[WorkerEvent],
    ) -> TaskHandle:
        """Run ``fn(ctx)`` in a daemon thread.

        On success a ``TASK_COMPLETE`` event carries the return value. On failure
        a ``TASK_ERROR`` event carries ``{"message": str, "cancelled": bool}``.
        """
        cancel_event = threading.Event()
        ctx = TaskContext(name, out_queue, cancel_event)

        def _run() -> None:
            try:
                result = fn(ctx)
            except GenerationCancelled:
                out_queue.put(WorkerEvent(EventType.TASK_ERROR, name,
                                          {"message": CANCELLED_MESSAGE, "cancelled": True}))
            except Exception as exc:  # noqa: BLE001 - every failure must reach the UI
                if not isinstance(exc, (OllamaError, CloudError, AttachmentError, ValueError)):
                    logger.exception("Task %s failed", name)
                else:
                    logger.info("Task %s failed: %s", name, type(exc).__name__)
                out_queue.put(WorkerEvent(EventType.TASK_ERROR, name,
                                          {"message": user_message(exc), "cancelled": False}))
            else:
                out_queue.put(WorkerEvent(EventType.TASK_COMPLETE, name, result))

        thread = threading.Thread(target=_run, name=f"task-{name}", daemon=True)
        handle = TaskHandle(name, thread, cancel_event)
        with self._lock:
            self._handles = [h for h in self._handles if h.is_running]
            self._handles.append(handle)
        thread.start()
        return handle

    def active(self) -> list[TaskHandle]:
        """Return handles that are still running."""
        with self._lock:
            return [h for h in self._handles if h.is_running]

    def cancel_all(self, join_timeout: float = 2.0) -> None:
        """Cancel every running task and wait briefly for them to stop."""
        for handle in self.active():
            handle.cancel()
        for handle in self.active():
            handle.join(join_timeout)
