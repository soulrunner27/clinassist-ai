"""SQLite connection manager and schema migrations.

Each operation opens a short-lived connection, so the database can be used
safely from any worker thread (``sqlite3`` connections are not shareable
across threads by default). Schema versions are tracked with
``PRAGMA user_version`` for safe in-place upgrades.
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 4

_MIGRATIONS: dict[int, str] = {
    1: """
    CREATE TABLE IF NOT EXISTS cases (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        case_code   TEXT    NOT NULL UNIQUE,
        age         INTEGER,
        sex         TEXT,
        status      TEXT    NOT NULL DEFAULT 'step1_pending'
                    CHECK (status IN ('step1_pending', 'step1_done', 'step2_done')),
        created_at  TEXT    NOT NULL,
        updated_at  TEXT    NOT NULL
    );

    CREATE TABLE IF NOT EXISTS step1_records (
        id                       INTEGER PRIMARY KEY AUTOINCREMENT,
        case_id                  INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
        symptoms                 TEXT    NOT NULL,
        exam_findings            TEXT    NOT NULL DEFAULT '',
        probable_diagnosis       TEXT    NOT NULL DEFAULT '',
        ai_differential_response TEXT    NOT NULL DEFAULT '',
        model_used               TEXT    NOT NULL DEFAULT '',
        created_at               TEXT    NOT NULL
    );

    CREATE TABLE IF NOT EXISTS step2_records (
        id                     INTEGER PRIMARY KEY AUTOINCREMENT,
        case_id                INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
        deeper_diagnosis_notes TEXT    NOT NULL DEFAULT '',
        attached_files_json    TEXT    NOT NULL DEFAULT '[]',
        extracted_lab_text     TEXT    NOT NULL DEFAULT '',
        ai_final_response      TEXT    NOT NULL DEFAULT '',
        model_used             TEXT    NOT NULL DEFAULT '',
        created_at             TEXT    NOT NULL
    );

    CREATE INDEX IF NOT EXISTS idx_step1_case ON step1_records(case_id);
    CREATE INDEX IF NOT EXISTS idx_step2_case ON step2_records(case_id);
    CREATE INDEX IF NOT EXISTS idx_cases_status ON cases(status);
    """,
    # v2: structured case sheet, manual investigations, doctor-confirmed final
    # diagnosis (training label) and the autocomplete phrase library.
    2: """
    ALTER TABLE step1_records ADD COLUMN case_sheet_json TEXT NOT NULL DEFAULT '{}';
    ALTER TABLE step2_records ADD COLUMN investigations_json TEXT NOT NULL DEFAULT '{}';
    ALTER TABLE cases ADD COLUMN final_diagnosis TEXT NOT NULL DEFAULT '';

    CREATE TABLE IF NOT EXISTS phrases (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        field       TEXT    NOT NULL,
        phrase      TEXT    NOT NULL,
        phrase_key  TEXT    NOT NULL,
        use_count   INTEGER NOT NULL DEFAULT 1,
        last_used   TEXT    NOT NULL,
        UNIQUE (field, phrase_key)
    );
    CREATE INDEX IF NOT EXISTS idx_phrases_field ON phrases(field);
    """,
    # v3: optional patient name, kept ONLY in this local database. It is never put
    # into AI prompts, cloud requests, the phrase library or the training export.
    3: """
    ALTER TABLE cases ADD COLUMN patient_name TEXT NOT NULL DEFAULT '';
    """,
    # v4: lab values read from each attached report, with the report's own date,
    # for the date-wise "Compare reports" tab.
    4: """
    CREATE TABLE IF NOT EXISTS lab_reports (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        case_id      INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
        report_date  TEXT    NOT NULL DEFAULT '',
        source       TEXT    NOT NULL DEFAULT '',
        data_json    TEXT    NOT NULL DEFAULT '{}',
        created_at   TEXT    NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_lab_reports_case ON lab_reports(case_id);
    """,
}


class Database:
    """Owns the SQLite file path, schema initialisation and connections."""

    def __init__(self, path: Path | str) -> None:
        """Create a database manager for ``path`` (use ``":memory:"`` only in tests)."""
        self.path = Path(path)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a connection with foreign keys on; commit on success, rollback on error."""
        conn = sqlite3.connect(str(self.path), timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        """Create the parent directory and apply any pending schema migrations."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            current = conn.execute("PRAGMA user_version").fetchone()[0]
            for version in sorted(v for v in _MIGRATIONS if v > current):
                conn.executescript(_MIGRATIONS[version])
                conn.execute(f"PRAGMA user_version = {int(version)}")
                logger.info("Applied database schema migration v%d", version)

    def schema_version(self) -> int:
        """Return the current ``PRAGMA user_version``."""
        with self.connect() as conn:
            return int(conn.execute("PRAGMA user_version").fetchone()[0])
