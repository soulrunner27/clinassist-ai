"""CRUD operations for the stateful two-step clinical case thread.

All SQL is parameterised. No patient names or contact details are stored:
cases are identified by an anonymous ``case_code`` such as ``CASE-2026-0001``.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from src.core.deidentifier import redact_name
from src.core.phrase_index import split_phrases
from src.db.database import Database

logger = logging.getLogger(__name__)

STATUS_STEP1_PENDING = "step1_pending"
STATUS_STEP1_DONE = "step1_done"
STATUS_STEP2_DONE = "step2_done"
VALID_STATUSES: tuple[str, ...] = (STATUS_STEP1_PENDING, STATUS_STEP1_DONE, STATUS_STEP2_DONE)
VALID_SEXES: tuple[str, ...] = ("Male", "Female", "Other", "")


class CaseNotFoundError(LookupError):
    """Raised when a case id does not exist."""


def _loads(text: str | None, default: Any) -> Any:
    """Decode JSON stored in a column, returning ``default`` on bad/missing data."""
    try:
        value = json.loads(text or "")
    except (json.JSONDecodeError, TypeError):
        return default
    return value if isinstance(value, type(default)) else default


MAX_NAME_LEN = 100


def _now() -> str:
    """Return the current local time as an ISO-8601 string (seconds precision)."""
    return datetime.now().isoformat(timespec="seconds")


class CaseRepository:
    """Repository for cases, Step 1 records and Step 2 records."""

    def __init__(self, db: Database | Path | str) -> None:
        """Wrap ``db`` (a :class:`Database` or a path) and ensure the schema exists."""
        self.db = db if isinstance(db, Database) else Database(db)
        self.db.initialize()

    # ------------------------------------------------------------------ cases
    def _next_case_code(self, conn: sqlite3.Connection) -> str:
        """Return the next ``CASE-YYYY-NNNN`` code for the current year."""
        prefix = f"CASE-{datetime.now().year}-"
        row = conn.execute(
            "SELECT case_code FROM cases WHERE case_code LIKE ? ORDER BY case_code DESC LIMIT 1",
            (prefix + "%",),
        ).fetchone()
        seq = int(row["case_code"].rsplit("-", 1)[1]) + 1 if row else 1
        return f"{prefix}{seq:04d}"

    def create_case(self, age: int | None, sex: str) -> dict[str, Any]:
        """Create an anonymous case and return its row as a dict.

        Raises:
            ValueError: If age or sex is invalid.
        """
        if age is not None and not (0 <= int(age) <= 130):
            raise ValueError("Age must be between 0 and 130")
        if sex not in VALID_SEXES:
            raise ValueError(f"Sex must be one of {VALID_SEXES}")
        now = _now()
        with self.db.connect() as conn:
            code = self._next_case_code(conn)
            cur = conn.execute(
                "INSERT INTO cases (case_code, age, sex, status, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (code, age, sex, STATUS_STEP1_PENDING, now, now),
            )
            case_id = int(cur.lastrowid)
        logger.info("Created case id=%d", case_id)
        return self.get_case(case_id)

    def get_case(self, case_id: int) -> dict[str, Any]:
        """Return the case row as a dict.

        Raises:
            CaseNotFoundError: If the case does not exist.
        """
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if row is None:
            raise CaseNotFoundError(f"Case {case_id} not found")
        return dict(row)

    def update_demographics(self, case_id: int, age: int | None, sex: str) -> None:
        """Update age/sex of an existing case."""
        if sex not in VALID_SEXES:
            raise ValueError(f"Sex must be one of {VALID_SEXES}")
        with self.db.connect() as conn:
            cur = conn.execute(
                "UPDATE cases SET age = ?, sex = ?, updated_at = ? WHERE id = ?",
                (age, sex, _now(), case_id),
            )
            if cur.rowcount == 0:
                raise CaseNotFoundError(f"Case {case_id} not found")

    def set_patient_name(self, case_id: int, name: str) -> None:
        """Store the patient's name (local only; excluded from AI and training export)."""
        name = " ".join((name or "").split())[:MAX_NAME_LEN]
        with self.db.connect() as conn:
            cur = conn.execute("UPDATE cases SET patient_name = ? WHERE id = ?", (name, case_id))
            if cur.rowcount == 0:
                raise CaseNotFoundError(f"Case {case_id} not found")

    def _set_status(self, conn: sqlite3.Connection, case_id: int, status: str) -> None:
        cur = conn.execute(
            "UPDATE cases SET status = ?, updated_at = ? WHERE id = ?", (status, _now(), case_id)
        )
        if cur.rowcount == 0:
            raise CaseNotFoundError(f"Case {case_id} not found")

    # ------------------------------------------------------------------ steps
    def save_step1(
        self,
        case_id: int,
        symptoms: str,
        exam_findings: str,
        probable_diagnosis: str,
        ai_differential_response: str,
        model_used: str,
        case_sheet: dict[str, Any] | None = None,
    ) -> int:
        """Append a Step 1 record, mark the case ``step1_done`` and return the record id.

        ``case_sheet`` is the structured history/examination (``CaseSheet.to_dict()``);
        ``symptoms``/``exam_findings`` hold its readable text for search and display.
        """
        self.get_case(case_id)
        with self.db.connect() as conn:
            cur = conn.execute(
                "INSERT INTO step1_records (case_id, symptoms, exam_findings, probable_diagnosis,"
                " ai_differential_response, model_used, created_at, case_sheet_json)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (case_id, symptoms, exam_findings, probable_diagnosis,
                 ai_differential_response, model_used, _now(),
                 json.dumps(case_sheet or {}, ensure_ascii=False)),
            )
            # A re-run Step 1 on a finalized case keeps it finalized.
            status = self.get_case_status(conn, case_id)
            new_status = STATUS_STEP2_DONE if status == STATUS_STEP2_DONE else STATUS_STEP1_DONE
            self._set_status(conn, case_id, new_status)
            return int(cur.lastrowid)

    @staticmethod
    def get_case_status(conn: sqlite3.Connection, case_id: int) -> str:
        """Return the case status using an open connection."""
        row = conn.execute("SELECT status FROM cases WHERE id = ?", (case_id,)).fetchone()
        if row is None:
            raise CaseNotFoundError(f"Case {case_id} not found")
        return str(row["status"])

    def save_step2(
        self,
        case_id: int,
        deeper_diagnosis_notes: str,
        attached_files: list[dict[str, Any]],
        extracted_lab_text: str,
        ai_final_response: str,
        model_used: str,
        investigations: dict[str, Any] | None = None,
        lab_reports: list[dict[str, Any]] | None = None,
    ) -> int:
        """Append a Step 2 record, mark the case ``step2_done`` and return the record id.

        ``lab_reports`` (values read from the attached reports) are stored in the same
        transaction, so a Step 2 is never saved without them or the other way round.

        ``investigations`` holds manually entered labs/imaging (``Investigations.to_dict()``).

        Raises:
            ValueError: If Step 1 has not been completed for this case.
        """
        self.get_case(case_id)
        with self.db.connect() as conn:
            has_step1 = conn.execute(
                "SELECT 1 FROM step1_records WHERE case_id = ? LIMIT 1", (case_id,)
            ).fetchone()
            if not has_step1:
                raise ValueError("Step 1 must be completed before Step 2")
            cur = conn.execute(
                "INSERT INTO step2_records (case_id, deeper_diagnosis_notes, attached_files_json,"
                " extracted_lab_text, ai_final_response, model_used, created_at,"
                " investigations_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (case_id, deeper_diagnosis_notes, json.dumps(attached_files),
                 extracted_lab_text, ai_final_response, model_used, _now(),
                 json.dumps(investigations or {}, ensure_ascii=False)),
            )
            self._insert_lab_reports(conn, case_id, lab_reports or [])
            self._set_status(conn, case_id, STATUS_STEP2_DONE)
            return int(cur.lastrowid)

    def save_lab_reports(self, case_id: int, reports: list[dict[str, Any]]) -> int:
        """Store values read from reports (``ParsedReport.to_dict()``); return how many were new.

        A report already stored for the case (same date, source and values) is skipped,
        so running Step 2 again with the same files does not duplicate columns.
        """
        self.get_case(case_id)
        with self.db.connect() as conn:
            return self._insert_lab_reports(conn, case_id, reports)

    @staticmethod
    def _insert_lab_reports(conn: sqlite3.Connection, case_id: int,
                            reports: list[dict[str, Any]]) -> int:
        existing = {(r["report_date"], r["source"], r["data_json"]) for r in conn.execute(
            "SELECT report_date, source, data_json FROM lab_reports WHERE case_id = ?",
            (case_id,))}
        added = 0
        for rep in reports:
            data = json.dumps(rep, ensure_ascii=False, sort_keys=True)
            key = (str(rep.get("report_date") or ""), str(rep.get("source") or ""), data)
            if key in existing:
                continue
            conn.execute(
                "INSERT INTO lab_reports (case_id, report_date, source, data_json, created_at)"
                " VALUES (?, ?, ?, ?, ?)", (case_id, *key, _now()))
            existing.add(key)
            added += 1
        return added

    def load_lab_reports(self, case_id: int) -> list[dict[str, Any]]:
        """Return the stored report values for a case, oldest report date first."""
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT data_json FROM lab_reports WHERE case_id = ? ORDER BY report_date, id",
                (case_id,)).fetchall()
        return [_loads(r["data_json"], {}) for r in rows]

    def set_final_diagnosis(self, case_id: int, diagnosis: str) -> None:
        """Store the doctor-confirmed final diagnosis (the label for model training)."""
        with self.db.connect() as conn:
            cur = conn.execute(
                "UPDATE cases SET final_diagnosis = ?, updated_at = ? WHERE id = ?",
                (diagnosis.strip(), _now(), case_id),
            )
            if cur.rowcount == 0:
                raise CaseNotFoundError(f"Case {case_id} not found")

    # ------------------------------------------------------------- phrases
    def record_phrases(self, texts: dict[str, str]) -> dict[str, list[str]]:
        """Learn reusable phrases from ``{field: free_text}`` for autocomplete.

        Returns:
            ``{field: [phrases recorded]}`` so the in-memory index can be updated.
        """
        now = _now()
        learned: dict[str, list[str]] = {}
        with self.db.connect() as conn:
            for fld, text in texts.items():
                phrases = split_phrases(text)
                for p in phrases:
                    conn.execute(
                        "INSERT INTO phrases (field, phrase, phrase_key, use_count, last_used)"
                        " VALUES (?, ?, ?, 1, ?) ON CONFLICT(field, phrase_key) DO UPDATE SET"
                        " use_count = use_count + 1, last_used = excluded.last_used,"
                        " phrase = excluded.phrase",
                        (fld, p, p.lower(), now),
                    )
                if phrases:
                    learned[fld] = phrases
        return learned

    def load_phrases(self) -> list[tuple[str, str, int, str]]:
        """Return all ``(field, phrase, use_count, last_used)`` rows."""
        with self.db.connect() as conn:
            return [(r["field"], r["phrase"], int(r["use_count"]), r["last_used"])
                    for r in conn.execute("SELECT field, phrase, use_count, last_used"
                                          " FROM phrases")]

    def delete_phrase(self, fld: str, phrase: str) -> None:
        """Forget a phrase (e.g. a typo the doctor does not want suggested)."""
        with self.db.connect() as conn:
            conn.execute("DELETE FROM phrases WHERE field = ? AND phrase_key = ?",
                         (fld, phrase.strip().lower()))

    # ------------------------------------------------------------- training
    def export_training_records(self) -> list[dict[str, Any]]:
        """Return one de-identified record per case for offline model training.

        Each record has demographics, the latest structured case sheet, the latest
        investigations, the doctor's working and final diagnoses, and the AI outputs.
        """
        out = []
        with self.db.connect() as conn:
            ids = [int(r["id"]) for r in conn.execute("SELECT id FROM cases ORDER BY id")]
        for cid in ids:
            full = self.get_full_case(cid)
            s1, s2, case = full["step1"], full["step2"], full["case"]
            if s1 is None:
                continue
            out.append({
                "case_code": case["case_code"],
                "age": case["age"],
                "sex": case["sex"],
                "case_sheet": s1.get("case_sheet") or {},
                "history_text": s1["symptoms"],
                "exam_text": s1["exam_findings"],
                "working_diagnosis": s1["probable_diagnosis"],
                "ai_step1": s1["ai_differential_response"],
                "investigations": (s2 or {}).get("investigations") or {},
                "lab_report_text": (s2 or {}).get("extracted_lab_text", ""),
                "doctor_notes_step2": (s2 or {}).get("deeper_diagnosis_notes", ""),
                "ai_step2": (s2 or {}).get("ai_final_response", ""),
                "final_diagnosis": case.get("final_diagnosis", ""),
                "created_at": case["created_at"],
            })
            name = case.get("patient_name") or ""
            if name.strip():  # the name may also have been typed inside the notes
                out[-1] = json.loads(redact_name(json.dumps(out[-1], ensure_ascii=False),
                                                 name))
        return out

    def get_full_case(self, case_id: int) -> dict[str, Any]:
        """Return the combined Step 1 + Step 2 thread.

        Returns:
            ``{"case": {...}, "step1": latest|None, "step2": latest|None,
            "step1_history": [...], "step2_history": [...]}``. Step 2 records
            include a decoded ``attached_files`` list.
        """
        case = self.get_case(case_id)
        with self.db.connect() as conn:
            s1 = [dict(r) for r in conn.execute(
                "SELECT * FROM step1_records WHERE case_id = ? ORDER BY id", (case_id,))]
            s2 = [dict(r) for r in conn.execute(
                "SELECT * FROM step2_records WHERE case_id = ? ORDER BY id", (case_id,))]
        for rec in s2:
            rec["attached_files"] = _loads(rec.get("attached_files_json"), [])
            rec["investigations"] = _loads(rec.get("investigations_json"), {})
        for rec in s1:
            rec["case_sheet"] = _loads(rec.get("case_sheet_json"), {})
        return {
            "case": case,
            "step1": s1[-1] if s1 else None,
            "step2": s2[-1] if s2 else None,
            "step1_history": s1,
            "step2_history": s2,
        }

    # ------------------------------------------------------------- library
    def search_cases(
        self, query: str = "", status_filter: str | None = None, limit: int = 500
    ) -> list[dict[str, Any]]:
        """Search cases by code, working diagnosis or symptoms, newest first.

        Args:
            query: Case-insensitive substring; empty matches all.
            status_filter: ``None``/``"all"`` or one of :data:`VALID_STATUSES`.
            limit: Maximum rows returned.
        """
        if status_filter in (None, "", "all"):
            status_filter = None
        elif status_filter not in VALID_STATUSES:
            raise ValueError(f"Unknown status filter: {status_filter!r}")
        like = f"%{query.strip()}%"
        sql = """
            SELECT c.*,
                   (SELECT probable_diagnosis FROM step1_records s
                     WHERE s.case_id = c.id ORDER BY s.id DESC LIMIT 1) AS probable_diagnosis
              FROM cases c
             WHERE (c.case_code LIKE ? OR c.final_diagnosis LIKE ? OR c.patient_name LIKE ?
                    OR EXISTS (SELECT 1 FROM step1_records s WHERE s.case_id = c.id
                               AND (s.probable_diagnosis LIKE ? OR s.symptoms LIKE ?))
                    OR EXISTS (SELECT 1 FROM step2_records t WHERE t.case_id = c.id
                               AND t.deeper_diagnosis_notes LIKE ?))
               AND (? IS NULL OR c.status = ?)
             ORDER BY c.updated_at DESC, c.id DESC
             LIMIT ?
        """
        params = (like, like, like, like, like, like, status_filter, status_filter, int(limit))
        with self.db.connect() as conn:
            return [dict(r) for r in conn.execute(sql, params)]

    def delete_case(self, case_id: int) -> bool:
        """Delete a case and (via cascade) its Step 1/2 records. Return True if deleted."""
        with self.db.connect() as conn:
            cur = conn.execute("DELETE FROM cases WHERE id = ?", (case_id,))
            deleted = cur.rowcount > 0
        if deleted:
            logger.info("Deleted case id=%d", case_id)
        return deleted

    def check_connection(self) -> bool:
        """Return True if the database is reachable and has the expected schema."""
        try:
            with self.db.connect() as conn:
                conn.execute("SELECT COUNT(*) FROM cases").fetchone()
            return True
        except sqlite3.Error:
            return False
