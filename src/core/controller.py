"""``AppController``: the only boundary between the CustomTkinter UI and the backend.

Every slow operation (Ollama, PyMuPDF, SQLite searches) runs in a daemon thread
via :class:`~src.core.worker.TaskRunner` and reports back through a
``queue.Queue`` of :class:`~src.core.worker.WorkerEvent`. No Tkinter imports here.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import queue
import sqlite3
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from src.ai.engine import AIEngine
from src.ai.ollama_client import OllamaError
from src.ai.prompts import (
    Step1Input,
    build_step1_prompts,
    build_step2_prompts,
    combine_evidence,
)
from src.config import AppConfig, ConfigManager
from src.core.case_sheet import CaseSheet
from src.core.deidentifier import DeidentificationResult, redact_name
from src.core.history_import import ImportedHistory, parse_import
from src.core.investigations import Investigations
from src.core.phrase_index import PhraseIndex, current_fragment
from src.core.report_reader import (
    Comparison,
    ParsedReport,
    compare_reports,
    comparison_prompt_text,
    parse_report_text,
    split_documents,
)
from src.core.symptom_library import Suggestion, merge_suggestions
from src.core.worker import (
    STREAM_RESTART,
    TaskContext,
    TaskHandle,
    TaskRunner,
    WorkerEvent,
)
from src.db.case_repository import CaseRepository
from src.docs_parser.pdf_extractor import AttachmentBatch, PDFExtractor

logger = logging.getLogger(__name__)

TASK_SERVICES = "services"
TASK_STEP1 = "step1"
TASK_STEP2 = "step2"
TASK_PARSE = "parse"
TASK_IMPORT_HISTORY = "import_history"
MAX_REPORT_PHOTO_PAGES = 3  # pages per report photo/scan sent to the local model
MAX_IMPORT_IMAGES = 4  # pages per import (keeps the local model within memory)
TASK_SEARCH = "search"
TASK_TEST_CONNECTION = "test_connection"

EventQueue = queue.Queue[WorkerEvent]


def _parse_age(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        age = int(str(value).strip())
    except ValueError as exc:
        raise ValueError("Age must be a whole number") from exc
    if not 0 <= age <= 130:
        raise ValueError("Age must be between 0 and 130")
    return age


class AppController:
    """Facade over config, repository, extractor and AI engine."""

    def __init__(
        self,
        config_manager: ConfigManager | None = None,
        config: AppConfig | None = None,
        repository: CaseRepository | None = None,
        extractor: PDFExtractor | None = None,
        engine: AIEngine | None = None,
    ) -> None:
        """Wire services; anything not injected is built from the config."""
        self.config_manager = config_manager or ConfigManager()
        self.config = config or self.config_manager.load()
        self.repository = repository or CaseRepository(self.config.resolved_db_path())
        self.extractor = extractor or PDFExtractor()
        self.engine = engine or AIEngine(self.config)
        self.runner = TaskRunner()
        self.phrases = PhraseIndex()
        self.reload_phrases()

    # ----------------------------------------------------------- autocomplete
    def reload_phrases(self) -> None:
        """Load the doctor's phrase library from SQLite into memory."""
        try:
            self.phrases.load(self.repository.load_phrases())
        except sqlite3.Error:
            logger.exception("Could not load phrase library")

    def suggest(self, fld: str, fragment: str, limit: int = 6) -> list[str]:
        """Return the doctor's past phrases matching ``fragment`` (in-memory, UI-safe)."""
        return self.phrases.suggest(fld, current_fragment(fragment), limit)

    def suggest_items(self, fld: str, text_before_cursor: str,
                      limit: int = 12) -> list[Suggestion]:
        """Past phrases + built-in symptom / sign library for the text being typed.

        ``"h/o f"`` offers fever, frontal headache, fearfulness … from every system.
        """
        fragment = current_fragment(text_before_cursor)
        phrases = self.phrases.suggest(fld, fragment, 6) if fragment.strip() else []
        return merge_suggestions(text_before_cursor, fld, phrases, fragment, limit)

    def learn_phrases(self, texts: dict[str, str]) -> None:
        """Persist phrases from ``{field: text}`` and add them to the live index."""
        texts = {k: v for k, v in texts.items() if v and v.strip()}
        if not texts:
            return
        learned = self.repository.record_phrases(texts)
        now = datetime.now().isoformat(timespec="seconds")
        for fld, phrases in learned.items():
            self.phrases.add(fld, phrases, now)

    def forget_phrase(self, fld: str, phrase: str) -> None:
        """Remove a phrase from suggestions (e.g. a typo)."""
        self.repository.delete_phrase(fld, phrase)
        self.reload_phrases()

    # ----------------------------------------------------------- settings
    def save_settings(self, new_config: AppConfig) -> None:
        """Validate, persist and apply new settings (rebuilds engine / repository).

        Raises:
            ConfigError: If the settings are invalid.
        """
        self.config_manager.save(new_config)
        db_changed = new_config.resolved_db_path() != self.config.resolved_db_path()
        self.config = new_config
        self.engine = AIEngine(new_config)
        if db_changed:
            self.repository = CaseRepository(new_config.resolved_db_path())
        logger.info("Settings applied (backend=%s)", new_config.ai_backend)

    @property
    def uses_cloud(self) -> bool:
        """True when the cloud fallback is the active backend."""
        return self.engine.uses_cloud

    # ----------------------------------------------------------- services
    def check_services_async(self, out_queue: EventQueue) -> TaskHandle:
        """Check AI backend and SQLite status off the UI thread.

        Completes with ``{"ai": {...HealthStatus..., "ok": bool, "backend": str}, "db": bool}``.
        """
        engine, repo = self.engine, self.repository

        def _task(_ctx: TaskContext) -> dict[str, Any]:
            health = engine.health()
            ai = asdict(health) | {"ok": health.ok, "backend": engine.config.ai_backend}
            return {"ai": ai, "db": repo.check_connection()}

        return self.runner.start(TASK_SERVICES, _task, out_queue)

    def test_connection_async(self, config: AppConfig, out_queue: EventQueue) -> TaskHandle:
        """Test an (unsaved) configuration's AI backend; completes with a health dict."""

        def _task(_ctx: TaskContext) -> dict[str, Any]:
            health = AIEngine(config).health()
            return asdict(health) | {"ok": health.ok, "backend": config.ai_backend}

        return self.runner.start(TASK_TEST_CONNECTION, _task, out_queue)

    # ----------------------------------------------------------- cloud gate
    def preview_cloud_payload(self, *texts: str) -> DeidentificationResult:
        """Return the de-identified text + redaction report for doctor confirmation."""
        return self.engine.preview_deidentification(*texts)

    def preview_step1_cloud(self, case_data: dict[str, Any]) -> DeidentificationResult:
        """De-identify the exact Step 1 case text that would be sent to the cloud."""
        _, user_prompt = build_step1_prompts(self.validate_step1(case_data))
        return self.preview_cloud_payload(user_prompt)

    def preview_step2_cloud(
        self,
        case_id: int,
        deeper_notes: str,
        batch: AttachmentBatch | None,
        investigations: Investigations | None = None,
    ) -> DeidentificationResult:
        """De-identify the exact Step 2 case text that would be sent to the cloud."""
        batch = batch or AttachmentBatch()
        name = self._patient_name(case_id)
        evidence = self._step2_evidence(case_id, investigations or Investigations(), batch)
        _, user_prompt = build_step2_prompts(
            self.build_step1_context(case_id), redact_name(evidence, name),
            redact_name(deeper_notes, name), 0
        )
        return self.preview_cloud_payload(user_prompt)

    # ----------------------------------------------------------- step 1
    @staticmethod
    def case_sheet_from(case_data: dict[str, Any]) -> CaseSheet:
        """Return the structured case sheet in ``case_data`` (or wrap legacy free text)."""
        if case_data.get("case_sheet") is not None:
            sheet = case_data["case_sheet"]
            return sheet if isinstance(sheet, CaseSheet) else CaseSheet.from_dict(sheet)
        return CaseSheet.from_legacy(str(case_data.get("symptoms") or ""),
                                     str(case_data.get("exam_findings") or ""),
                                     str(case_data.get("probable_diagnosis") or ""))

    def validate_step1(self, case_data: dict[str, Any]) -> Step1Input:
        """``before_ai_request`` hook: validate Step 1 inputs synchronously.

        ``case_data`` holds ``age``, ``sex`` and either ``case_sheet`` (a
        :class:`CaseSheet` or its dict) or the legacy ``symptoms`` /
        ``exam_findings`` / ``probable_diagnosis`` strings. Nothing is compulsory,
        but a completely empty form is refused.

        Raises:
            ValueError: With a doctor-friendly message.
        """
        age = _parse_age(case_data.get("age"))
        sex = str(case_data.get("sex") or "")
        if case_data.get("case_sheet") is not None:
            sheet = self.case_sheet_from(case_data)
            data = Step1Input(age, sex, sheet.history_text(), sheet.exam_text(),
                              sheet.provisional_diagnosis.strip(),
                              "" if sheet.is_empty() else sheet.to_prompt_text())
        else:
            data = Step1Input(
                age=age, sex=sex,
                symptoms=str(case_data.get("symptoms") or ""),
                exam_findings=str(case_data.get("exam_findings") or ""),
                probable_diagnosis=str(case_data.get("probable_diagnosis") or ""),
            )
        data.validate()
        name = str(case_data.get("patient_name") or "")
        if name.strip():  # the name stays local: scrub it if it was typed into the notes
            data = dataclasses.replace(data, **{
                f: redact_name(getattr(data, f), name)
                for f in ("symptoms", "exam_findings", "probable_diagnosis", "case_sheet_text")})
        return data

    def _patient_name(self, case_id: int) -> str:
        try:
            return str(self.repository.get_case(int(case_id)).get("patient_name") or "")
        except Exception:  # noqa: BLE001 - a missing name must never block the analysis
            return ""

    def run_step1_async(
        self, case_data: dict[str, Any], out_queue: EventQueue, cloud_confirmed: bool = False
    ) -> TaskHandle:
        """Create/update the case, stream the Step 1 differential and save it.

        ``case_data`` keys: ``case_id`` (optional), ``age``, ``sex``, ``symptoms``,
        ``exam_findings``, ``probable_diagnosis``. Emits a status
        ``{"event": "case_ready", "case_id", "case_code"}``, then chunks, then
        completes with ``{"case_id", "case_code", "record_id", "response"}``.

        Raises:
            ValueError: Synchronously, if inputs are invalid.
        """
        data = self.validate_step1(case_data)
        sheet = self.case_sheet_from(case_data)
        case_id = case_data.get("case_id")
        patient_name = str(case_data.get("patient_name") or "").strip()  # local only
        repo, engine = self.repository, self.engine

        def _task(ctx: TaskContext) -> dict[str, Any]:
            if case_id:
                repo.update_demographics(int(case_id), data.age, data.sex)
                case = repo.get_case(int(case_id))
            else:
                case = repo.create_case(data.age, data.sex)
            repo.set_patient_name(case["id"], patient_name)  # never sent to the AI
            ctx.emit_status({"event": "case_ready", "case_id": case["id"],
                             "case_code": case["case_code"]})
            # Learn the doctor's phrases first, so they are kept even if the AI fails.
            self.learn_phrases({k: redact_name(v, patient_name)
                                for k, v in sheet.phrases().items()})
            ctx.emit_status("Generating differential diagnosis…")
            parts: list[str] = []
            for chunk in engine.stream_step1(data, ctx.cancel_event, cloud_confirmed):
                ctx.raise_if_cancelled()
                if chunk == STREAM_RESTART:  # answer is being regenerated: drop the partial
                    parts.clear()
                else:
                    parts.append(chunk)
                ctx.emit_chunk(chunk)
            response = "".join(parts)
            record_id = repo.save_step1(case["id"], data.symptoms, data.exam_findings,
                                        data.probable_diagnosis, response, engine.model_name,
                                        case_sheet=sheet.to_dict())
            return {"case_id": case["id"], "case_code": case["case_code"],
                    "record_id": record_id, "response": response}

        return self.runner.start(TASK_STEP1, _task, out_queue)

    # ----------------------------------------------------------- attachments
    def parse_attachments_async(
        self, file_paths: list[str | Path], out_queue: EventQueue
    ) -> TaskHandle:
        """``on_pdf_ingested`` hook: extract the files and read their lab values, off the UI thread.

        Completes with an :class:`AttachmentBatch`; each readable document carries the
        values read from it in ``lab_report`` (``ParsedReport.to_dict()``), for the
        doctor to check in the form.
        """
        extractor = self.extractor
        paths = [Path(p) for p in file_paths]

        def _task(ctx: TaskContext) -> AttachmentBatch:
            ctx.emit_status(f"Reading {len(paths)} file(s)…")
            batch = extractor.process_attachments(paths)
            self.read_report_values(batch, ctx)
            return batch

        return self.runner.start(TASK_PARSE, _task, out_queue)

    def read_report_values(self, batch: AttachmentBatch, ctx: TaskContext | None = None) -> None:
        """Fill ``lab_report`` on every readable document of ``batch``.

        Text PDFs are read directly (instant). Photos and scanned PDFs are first
        transcribed by the LOCAL model (never the cloud); if that is not possible the
        document gets a ``note`` saying why, and its image is still used in Step 2.
        """
        photos = [d for d in batch.documents if d.ok and not d.text.strip() and d.images_b64]
        done = 0
        for doc in batch.documents:
            if not doc.ok:
                continue
            report = parse_report_text(doc.text, source=doc.filename) if doc.text.strip() \
                else ParsedReport(source=doc.filename)
            note = ""
            if report.is_empty() and doc.images_b64:
                done += 1
                if ctx is not None:
                    ctx.raise_if_cancelled()
                    ctx.emit_status(f"Reading values from photo {done} of {len(photos)} with the "
                                    "offline AI (about 1 minute each)…")
                try:
                    transcript = self.engine.read_lab_report(
                        doc.images_b64[:MAX_REPORT_PHOTO_PAGES], doc.text,
                        ctx.cancel_event if ctx else None)
                except OllamaError as exc:
                    logger.info("Report photo not transcribed: %s", type(exc).__name__)
                    reason = str(exc).strip().rstrip(".") or type(exc).__name__
                    note = (f"Values not read automatically: {reason}. The photo is still "
                            "used in Step 2.")
                else:
                    report = parse_report_text(transcript, source=doc.filename, method="ai")
                    if not doc.text.strip() and transcript.strip():
                        doc.text = transcript.strip()
            elif report.is_empty():
                note = "No lab values recognised in this file; its text is still used in Step 2."
            data = report.to_dict()
            if note:
                data["note"] = note
            doc.lab_report = data

    @staticmethod
    def batch_reports(batch: AttachmentBatch | None) -> list[ParsedReport]:
        """Reports read from a batch (empty ones skipped)."""
        if batch is None:
            return []
        reports = [ParsedReport.from_dict(d.lab_report) for d in batch.documents
                   if d.ok and d.lab_report]
        return [r for r in reports if not r.is_empty()]

    def case_reports(self, case_id: int) -> list[ParsedReport]:
        """Reports saved for a case; for older cases, read again from the saved report text."""
        if not case_id:
            return []
        stored = [ParsedReport.from_dict(d) for d in self.repository.load_lab_reports(case_id)]
        if stored:
            return stored
        reports: list[ParsedReport] = []
        for rec in self.repository.get_full_case(case_id)["step2_history"]:
            for header, text in split_documents(rec.get("extracted_lab_text") or ""):
                rep = parse_report_text(text, source=header)
                if not rep.is_empty():
                    reports.append(rep)
        return _unique_reports(reports)

    def report_comparison(self, case_id: int | None, pending: AttachmentBatch | None,
                          sex: str = "") -> Comparison:
        """Date-wise comparison of every report of the case plus those attached now."""
        saved = self.case_reports(case_id) if case_id else []
        return compare_reports(_unique_reports(saved + self.batch_reports(pending)), sex)

    def _step2_evidence(self, case_id: int, inv: Investigations,
                        batch: AttachmentBatch) -> str:
        """Typed values + serial (date-wise) values + the report text, for the prompt."""
        sex = str(self.repository.get_case(case_id).get("sex") or "")
        serial = comparison_prompt_text(self.report_comparison(case_id, batch, sex))
        typed = "\n\n".join(t for t in (inv.to_prompt_text(), serial) if t)
        return combine_evidence(typed, batch.combined_text)

    def import_history_async(
        self, file_paths: list[str | Path], out_queue: EventQueue
    ) -> TaskHandle:
        """Read a written history (photo / PDF) into the case sheet, off the UI thread.

        Uses the local model only. Completes with an :class:`ImportedHistory` for
        the doctor to review before it goes into the form.
        """
        extractor, engine = self.extractor, self.engine
        paths = [Path(p) for p in file_paths]

        def _task(ctx: TaskContext) -> ImportedHistory:
            ctx.emit_status(f"Opening {len(paths)} page(s)…")
            batch = extractor.process_attachments(paths)
            if batch.errors and not any(d.ok for d in batch.documents):
                raise ValueError("Could not open the file: " + "; ".join(batch.errors))
            text, images = batch.combined_text, batch.images_b64[:MAX_IMPORT_IMAGES]
            if not text.strip() and not images:
                raise ValueError("Nothing readable was found in the file.")
            ctx.emit_status("The offline AI is reading the page… (about 1–2 minutes)")
            reply = engine.read_history_page(text, images, ctx.cancel_event)
            ctx.raise_if_cancelled()
            result = parse_import(reply)
            if result.is_empty():
                raise ValueError("No history could be read from this page. Try a clearer "
                                 "photo, taken straight from above in good light.")
            return result

        return self.runner.start(TASK_IMPORT_HISTORY, _task, out_queue)

    # ----------------------------------------------------------- step 2
    def build_step1_context(self, case_id: int) -> dict[str, Any]:
        """Load the Step 1 thread from SQLite as a prompt context dict.

        Raises:
            ValueError: If Step 1 has not been completed.
        """
        full = self.repository.get_full_case(case_id)
        step1 = full["step1"]
        if not step1:
            raise ValueError("Run Step 1 for this case before Step 2.")
        case = full["case"]
        return {
            "age": case["age"], "sex": case["sex"],
            "symptoms": step1["symptoms"], "exam_findings": step1["exam_findings"],
            "probable_diagnosis": step1["probable_diagnosis"],
            "ai_differential_response": step1["ai_differential_response"],
        }

    def run_step2_async(
        self,
        case_id: int,
        deeper_notes: str,
        attachments: AttachmentBatch | list[str | Path] | None,
        out_queue: EventQueue,
        cloud_confirmed: bool = False,
        investigations: Investigations | None = None,
    ) -> TaskHandle:
        """Load Step 1 from SQLite, stream the Bayesian refinement and save Step 2.

        ``attachments`` may be an already-parsed :class:`AttachmentBatch` or a list
        of file paths (parsed in the worker). ``investigations`` holds lab values and
        imaging reports typed in manually. Completes with
        ``{"case_id", "record_id", "response", "attachment_errors"}``.

        Raises:
            ValueError: Synchronously, if no case is selected or there is no new evidence.
        """
        if not case_id:
            raise ValueError("Run Step 1 first to create a case.")
        inv = investigations or Investigations()
        has_files = bool(attachments.images_b64 or attachments.combined_text.strip()) if \
            isinstance(attachments, AttachmentBatch) else bool(attachments)
        if inv.is_empty() and not has_files and not deeper_notes.strip():
            raise ValueError("Add at least one report value, attached file or clinical note "
                             "for Step 2.")
        repo, engine, extractor = self.repository, self.engine, self.extractor

        def _task(ctx: TaskContext) -> dict[str, Any]:
            context = self.build_step1_context(int(case_id))
            if attachments is None:
                batch = AttachmentBatch()
            elif isinstance(attachments, AttachmentBatch):
                batch = attachments
            else:
                ctx.emit_status("Reading lab reports…")
                batch = extractor.process_attachments(list(attachments))
            ctx.raise_if_cancelled()
            name = self._patient_name(int(case_id))  # lab PDFs often print the name
            self.learn_phrases({k: redact_name(v, name) for k, v in
                                (inv.phrases() | {"step2_notes": deeper_notes}).items()})
            ctx.emit_status("Updating differential with new evidence…")
            lab_text = batch.combined_text
            evidence = redact_name(self._step2_evidence(int(case_id), inv, batch), name)
            parts: list[str] = []
            for chunk in engine.stream_step2(context, evidence, redact_name(deeper_notes, name),
                                             batch.images_b64,
                                             ctx.cancel_event, cloud_confirmed):
                ctx.raise_if_cancelled()
                if chunk == STREAM_RESTART:  # answer is being regenerated: drop the partial
                    parts.clear()
                else:
                    parts.append(chunk)
                ctx.emit_chunk(chunk)
            response = "".join(parts)
            record_id = repo.save_step2(int(case_id), deeper_notes, batch.metadata(), lab_text,
                                        response, engine.model_name,
                                        investigations=inv.to_dict(),
                                        lab_reports=[r.to_dict()
                                                     for r in self.batch_reports(batch)])
            return {"case_id": int(case_id), "record_id": record_id, "response": response,
                    "attachment_errors": batch.errors}

        return self.runner.start(TASK_STEP2, _task, out_queue)

    # ----------------------------------------------------------- library
    def search_cases_async(
        self, query: str, status_filter: str | None, out_queue: EventQueue
    ) -> TaskHandle:
        """Search the case library off the UI thread; completes with a list of rows."""
        repo = self.repository
        return self.runner.start(
            TASK_SEARCH, lambda _ctx: repo.search_cases(query, status_filter), out_queue
        )

    def get_full_case(self, case_id: int) -> dict[str, Any]:
        """Return the full two-step thread for one case (fast single-row reads)."""
        return self.repository.get_full_case(case_id)

    def delete_case(self, case_id: int) -> bool:
        """Delete a case and its records."""
        return self.repository.delete_case(case_id)

    def set_patient_name(self, case_id: int, name: str) -> None:
        """Save/change the patient's name for a case (local database only)."""
        self.repository.set_patient_name(int(case_id), name)

    def set_final_diagnosis(self, case_id: int, diagnosis: str) -> None:
        """Save the doctor-confirmed final diagnosis (training label) and learn it."""
        self.repository.set_final_diagnosis(int(case_id), diagnosis)
        self.learn_phrases({"final_diagnosis": diagnosis})

    # ----------------------------------------------------------- training data
    def export_training_data(self, output_path: str | Path) -> tuple[Path, int]:
        """Write all cases as JSON Lines for offline model fine-tuning.

        Records contain only de-identified clinical data (age, sex, case sheet,
        investigations, diagnoses, AI outputs). Returns ``(path, record_count)``.
        """
        path = Path(output_path)
        if path.suffix.lower() not in (".jsonl", ".json"):
            path = path.with_suffix(".jsonl")
        records = self.repository.export_training_records()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as fh:
            for rec in records:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        logger.info("Exported %d training records", len(records))
        return path, len(records)

    # ----------------------------------------------------------- export
    def render_case_markdown(self, case_id: int) -> str:
        """Render the full two-step clinical reasoning report as Markdown."""
        full = self.repository.get_full_case(case_id)
        case, s1, s2 = full["case"], full["step1"], full["step2"]
        lines = [
            f"# Clinical Reasoning Report — {case['case_code']}",
            "",
            *([f"- **Patient:** {case['patient_name']}"] if case.get("patient_name") else []),
            f"- **Age / Sex:** {case['age'] if case['age'] is not None else '—'} / "
            f"{case['sex'] or '—'}",
            f"- **Status:** {case['status']}",
            f"- **Created:** {case['created_at']}  |  **Updated:** {case['updated_at']}",
            f"- **Exported:** {datetime.now().isoformat(timespec='seconds')}",
            "",
            "> AI-assisted differential for clinician review only. Verify all findings and "
            "red flags independently. The treating doctor retains final diagnostic authority.",
            "",
        ]
        if s1 and s1.get("case_sheet"):
            sheet = CaseSheet.from_dict(s1["case_sheet"])
            lines += [
                "## Step 1 — Initial Assessment", "",
                "### History", sheet.history_text() or "—", "",
                "### Vitals & Examination", sheet.exam_text() or "—", "",
                "### Doctor's Working Diagnosis", s1["probable_diagnosis"] or "—", "",
                f"### AI Differential ({s1['model_used']}, {s1['created_at']})", "",
                s1["ai_differential_response"], "",
            ]
        elif s1:
            lines += [
                "## Step 1 — Initial Assessment", "",
                "### Symptoms / History", s1["symptoms"], "",
                "### Examination Findings", s1["exam_findings"] or "—", "",
                "### Doctor's Working Diagnosis", s1["probable_diagnosis"] or "—", "",
                f"### AI Differential ({s1['model_used']}, {s1['created_at']})", "",
                s1["ai_differential_response"], "",
            ]
        if s2:
            files = ", ".join(f["filename"] for f in s2["attached_files"]) or "None"
            inv_text = Investigations.from_dict(s2.get("investigations")).to_prompt_text()
            lines += [
                "## Step 2 — Lab Reports & Final Synthesis", "",
                f"**Attached files:** {files}", "",
                "### Investigations Entered", inv_text or "—", "",
                "### Doctor's Deeper Notes", s2["deeper_diagnosis_notes"] or "—", "",
                "### Extracted Lab Text", "```", s2["extracted_lab_text"] or "—", "```", "",
                f"### AI Final Synthesis ({s2['model_used']}, {s2['created_at']})", "",
                s2["ai_final_response"], "",
            ]
        if case.get("final_diagnosis"):
            lines += ["## Doctor's Confirmed Final Diagnosis", "", case["final_diagnosis"], ""]
        return "\n".join(lines)

    def export_case_markdown(self, case_id: int, output_path: str | Path) -> Path:
        """Write the case report to a local ``.md`` or ``.txt`` file and return its path."""
        path = Path(output_path)
        if path.suffix.lower() not in (".md", ".txt"):
            path = path.with_suffix(".md")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.render_case_markdown(case_id), encoding="utf-8")
        logger.info("Exported case id=%d report", case_id)
        return path

    def backup_database(self, dest_dir: str | Path) -> Path:
        """Copy the SQLite database to ``dest_dir`` using the online backup API."""
        dest = Path(dest_dir) / f"clinical_cases_backup_{datetime.now():%Y%m%d_%H%M%S}.db"
        dest.parent.mkdir(parents=True, exist_ok=True)
        src = sqlite3.connect(str(self.repository.db.path))
        try:
            dst = sqlite3.connect(str(dest))
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
        return dest

    # ----------------------------------------------------------- lifecycle
    def shutdown(self) -> None:
        """``on_app_shutdown`` hook: cancel running workers cleanly."""
        self.runner.cancel_all()


def _unique_reports(reports: list[ParsedReport]) -> list[ParsedReport]:
    """Drop repeats of the same report (same date and values), keeping the first."""
    seen: set[str] = set()
    out = []
    for rep in reports:
        key = json.dumps([rep.report_date, rep.values, rep.others], sort_keys=True)
        if key not in seen:
            seen.add(key)
            out.append(rep)
    return out
