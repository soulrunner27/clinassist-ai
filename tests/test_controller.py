"""Tests for the worker runner and AppController (Module 05). AI is mocked."""

from __future__ import annotations

import queue
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from src.ai.ollama_client import HealthStatus, OllamaConnectionError
from src.config import AppConfig, ConfigManager
from src.core.controller import TASK_PARSE, TASK_STEP1, TASK_STEP2, AppController
from src.core.deidentifier import deidentify
from src.core.worker import CANCELLED_MESSAGE, EventType, TaskRunner, WorkerEvent
from src.db.case_repository import STATUS_STEP1_DONE, STATUS_STEP2_DONE, CaseRepository


class FakeEngine:
    """Deterministic stand-in for AIEngine that records what it was asked."""

    uses_cloud = False
    model_name = "ollama:fake"

    def __init__(self, gate: threading.Event | None = None, fail: Exception | None = None) -> None:
        self.gate = gate
        self.fail = fail
        self.step1_calls: list[Any] = []
        self.step2_calls: list[dict[str, Any]] = []
        self.config = AppConfig()

    def health(self) -> HealthStatus:
        return HealthStatus(True, True, ["medgemma2:e4b"], "ready")

    def preview_deidentification(self, *texts: str):
        return deidentify("\n\n".join(texts))

    def _chunks(self, chunks: list[str], cancel_event: threading.Event | None):
        for c in chunks:
            if self.gate is not None:
                self.gate.wait(2)
            if self.fail is not None:
                raise self.fail
            yield c

    def stream_step1(self, data, cancel_event=None, cloud_confirmed=False):
        self.step1_calls.append(data)
        yield from self._chunks(["## 1. Critique", " — consider ACS", "\n⚠ disclaimer"],
                                cancel_event)

    def stream_step2(self, ctx, lab_text, notes, images=None, cancel_event=None,
                     cloud_confirmed=False):
        self.step2_calls.append({"ctx": ctx, "lab": lab_text, "notes": notes, "images": images})
        yield from self._chunks(["## 5. Final", " NSTEMI"], cancel_event)


def drain(q: queue.Queue[WorkerEvent], task: str, timeout: float = 5.0) -> list[WorkerEvent]:
    """Collect events for ``task`` until it completes or errors."""
    events: list[WorkerEvent] = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            ev = q.get(timeout=0.1)
        except queue.Empty:
            continue
        if ev.task != task:
            continue
        events.append(ev)
        if ev.type in (EventType.TASK_COMPLETE, EventType.TASK_ERROR):
            return events
    raise AssertionError(f"task {task} did not finish; got {events}")


@pytest.fixture()
def controller(tmp_path: Path) -> AppController:
    cfg = AppConfig(db_path=str(tmp_path / "c.db"))
    return AppController(
        config_manager=ConfigManager(tmp_path / "settings.json"),
        config=cfg,
        repository=CaseRepository(tmp_path / "c.db"),
        engine=FakeEngine(),  # type: ignore[arg-type]
    )


CASE = {"age": "54", "sex": "Male", "symptoms": "Chest tightness to jaw",
        "exam_findings": "HR 104", "probable_diagnosis": "GERD"}


# ------------------------------------------------------------------ worker
def test_runner_complete_and_error_events() -> None:
    q: queue.Queue[WorkerEvent] = queue.Queue()
    runner = TaskRunner()

    def ok(ctx):
        ctx.emit_status("s")
        ctx.emit_chunk("a")
        return 42

    runner.start("t", ok, q)
    evs = drain(q, "t")
    assert [e.type for e in evs] == [EventType.STATUS_UPDATE, EventType.STREAM_CHUNK,
                                     EventType.TASK_COMPLETE]
    assert evs[-1].payload == 42

    runner.start("bad", lambda ctx: (_ for _ in ()).throw(OllamaConnectionError("offline!")), q)
    err = drain(q, "bad")[-1]
    assert err.type == EventType.TASK_ERROR
    assert err.payload == {"message": "offline!", "cancelled": False}

    runner.start("boom", lambda ctx: 1 / 0, q)
    msg = drain(q, "boom")[-1].payload["message"]
    assert "ZeroDivisionError" in msg


def test_runner_cancel_all() -> None:
    q: queue.Queue[WorkerEvent] = queue.Queue()
    runner = TaskRunner()

    def slow(ctx):
        while True:
            ctx.raise_if_cancelled()
            time.sleep(0.01)

    handle = runner.start("slow", slow, q)
    assert handle.is_running and runner.active()
    runner.cancel_all()
    ev = drain(q, "slow")[-1]
    assert ev.payload == {"message": CANCELLED_MESSAGE, "cancelled": True}
    assert not handle.is_running


# ------------------------------------------------------------------ controller
def test_step1_is_non_blocking_and_ordered(tmp_path: Path) -> None:
    gate = threading.Event()
    ctrl = AppController(
        config_manager=ConfigManager(tmp_path / "s.json"), config=AppConfig(),
        repository=CaseRepository(tmp_path / "c.db"), engine=FakeEngine(gate=gate),  # type: ignore[arg-type]
    )
    q: queue.Queue[WorkerEvent] = queue.Queue()
    t0 = time.monotonic()
    handle = ctrl.run_step1_async(CASE, q)
    assert time.monotonic() - t0 < 0.5  # returned immediately while the model "thinks"
    assert handle.is_running
    gate.set()
    evs = drain(q, TASK_STEP1)
    types = [e.type for e in evs]
    assert types[0] == EventType.STATUS_UPDATE and evs[0].payload["event"] == "case_ready"
    assert types[-1] == EventType.TASK_COMPLETE
    chunks = [e.payload for e in evs if e.type == EventType.STREAM_CHUNK]
    assert "".join(chunks) == evs[-1].payload["response"]
    assert types.index(EventType.STREAM_CHUNK) < types.index(EventType.TASK_COMPLETE)


def test_step1_validation_is_synchronous(controller: AppController) -> None:
    q: queue.Queue[WorkerEvent] = queue.Queue()
    with pytest.raises(ValueError, match="at least one finding"):
        controller.run_step1_async({"age": "40", "sex": "Male", "symptoms": " "}, q)
    with pytest.raises(ValueError, match="Age"):
        controller.run_step1_async({**CASE, "age": "abc"}, q)
    with pytest.raises(ValueError, match="Age"):
        controller.run_step1_async({**CASE, "age": "500"}, q)
    assert q.empty()


def test_end_to_end_step1_to_step2_persistence(
    controller: AppController, lab_pdf_factory, tmp_path: Path
) -> None:
    q: queue.Queue[WorkerEvent] = queue.Queue()
    controller.run_step1_async(CASE, q)
    s1 = drain(q, TASK_STEP1)[-1].payload
    case_id = s1["case_id"]
    assert controller.repository.get_case(case_id)["status"] == STATUS_STEP1_DONE

    pdf = lab_pdf_factory("trop.pdf", ["Troponin I: 2.4 ng/mL (< 0.04)"])
    controller.parse_attachments_async([pdf], q)
    batch = drain(q, TASK_PARSE)[-1].payload
    assert "Troponin I" in batch.combined_text

    controller.run_step2_async(case_id, "ST depression V4-V6", batch, q)
    s2 = drain(q, TASK_STEP2)[-1]
    assert s2.type == EventType.TASK_COMPLETE, s2.payload
    call = controller.engine.step2_calls[0]  # type: ignore[attr-defined]
    assert call["ctx"]["symptoms"] == CASE["symptoms"]
    assert call["ctx"]["probable_diagnosis"] == "GERD"
    assert "Critique" in call["ctx"]["ai_differential_response"]
    assert "Troponin I" in call["lab"] and call["notes"] == "ST depression V4-V6"

    full = controller.get_full_case(case_id)
    assert full["case"]["status"] == STATUS_STEP2_DONE
    assert full["step2"]["attached_files"][0]["filename"] == "trop.pdf"
    assert "NSTEMI" in full["step2"]["ai_final_response"]

    out = controller.export_case_markdown(case_id, tmp_path / "exports" / "report.docx")
    assert out.suffix == ".md"
    text = out.read_text(encoding="utf-8")
    for piece in [s1["case_code"], "Step 1", "Step 2", "GERD", "NSTEMI", "trop.pdf",
                  "clinician review only"]:
        assert piece in text


def test_step1_rerun_updates_existing_case(controller: AppController) -> None:
    q: queue.Queue[WorkerEvent] = queue.Queue()
    controller.run_step1_async(CASE, q)
    first = drain(q, TASK_STEP1)[-1].payload
    controller.run_step1_async({**CASE, "case_id": first["case_id"], "age": "55"}, q)
    second = drain(q, TASK_STEP1)[-1].payload
    assert second["case_id"] == first["case_id"]
    assert controller.repository.get_case(first["case_id"])["age"] == 55
    assert len(controller.repository.search_cases()) == 1


def test_step2_with_file_paths_and_errors(controller: AppController, lab_pdf_factory,
                                          tmp_path: Path) -> None:
    q: queue.Queue[WorkerEvent] = queue.Queue()
    controller.run_step1_async(CASE, q)
    case_id = drain(q, TASK_STEP1)[-1].payload["case_id"]
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"junk")
    good = lab_pdf_factory("cbc.pdf", ["WBC: 14,500 /uL"])
    controller.run_step2_async(case_id, "", [good, bad], q)
    done = drain(q, TASK_STEP2)[-1].payload
    assert len(done["attachment_errors"]) == 1 and "bad.pdf" in done["attachment_errors"][0]


def test_step2_requires_step1(controller: AppController) -> None:
    q: queue.Queue[WorkerEvent] = queue.Queue()
    with pytest.raises(ValueError):
        controller.run_step2_async(0, "notes", None, q)
    case = controller.repository.create_case(30, "Female")
    controller.run_step2_async(case["id"], "notes", None, q)
    err = drain(q, TASK_STEP2)[-1]
    assert err.type == EventType.TASK_ERROR and "Step 1" in err.payload["message"]


def test_cancellation_does_not_save(tmp_path: Path) -> None:
    gate = threading.Event()
    repo = CaseRepository(tmp_path / "c.db")
    ctrl = AppController(config_manager=ConfigManager(tmp_path / "s.json"), config=AppConfig(),
                         repository=repo, engine=FakeEngine(gate=gate))  # type: ignore[arg-type]
    q: queue.Queue[WorkerEvent] = queue.Queue()
    handle = ctrl.run_step1_async(CASE, q)
    handle.cancel()
    gate.set()
    ev = drain(q, TASK_STEP1)[-1]
    assert ev.type == EventType.TASK_ERROR and ev.payload["cancelled"]
    rows = repo.search_cases()
    assert rows and rows[0]["status"] == "step1_pending"


def test_ai_error_reaches_queue(tmp_path: Path) -> None:
    ctrl = AppController(
        config_manager=ConfigManager(tmp_path / "s.json"), config=AppConfig(),
        repository=CaseRepository(tmp_path / "c.db"),
        engine=FakeEngine(fail=OllamaConnectionError("Cannot reach Ollama")),  # type: ignore[arg-type]
    )
    q: queue.Queue[WorkerEvent] = queue.Queue()
    ctrl.run_step1_async(CASE, q)
    ev = drain(q, TASK_STEP1)[-1]
    assert ev.type == EventType.TASK_ERROR and "Cannot reach Ollama" in ev.payload["message"]


def test_check_services_and_search(controller: AppController) -> None:
    q: queue.Queue[WorkerEvent] = queue.Queue()
    controller.check_services_async(q)
    status = drain(q, "services")[-1].payload
    assert status["db"] is True and status["ai"]["ok"] is True
    controller.run_step1_async(CASE, q)
    drain(q, TASK_STEP1)
    controller.search_cases_async("GERD", None, q)
    rows = drain(q, "search")[-1].payload
    assert len(rows) == 1 and rows[0]["probable_diagnosis"] == "GERD"


def test_save_settings_and_backup(controller: AppController, tmp_path: Path) -> None:
    new = AppConfig(theme="Light", db_path=str(tmp_path / "new.db"))
    controller.save_settings(new)
    assert controller.config.theme == "Light"
    assert controller.repository.db.path == tmp_path / "new.db"
    assert ConfigManager(tmp_path / "settings.json").load().theme == "Light"
    backup = controller.backup_database(tmp_path / "bk")
    assert backup.exists() and backup.stat().st_size > 0
    preview = controller.preview_cloud_payload("Name: Asha Rao  Age: 30")  # phi-ok
    assert "Asha" not in preview.sanitized_text
    controller.shutdown()
