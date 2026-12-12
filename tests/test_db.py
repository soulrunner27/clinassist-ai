"""Tests for the SQLite database and case repository (Module 02)."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

import pytest

from src.db.case_repository import (
    STATUS_STEP1_DONE,
    STATUS_STEP1_PENDING,
    STATUS_STEP2_DONE,
    CaseNotFoundError,
    CaseRepository,
)
from src.db.database import SCHEMA_VERSION, Database


@pytest.fixture()
def repo(tmp_db_path: Path) -> CaseRepository:
    return CaseRepository(tmp_db_path)


def _step1(repo: CaseRepository, case_id: int, dx: str = "GERD") -> int:
    return repo.save_step1(
        case_id, "Chest tightness radiating to jaw", "HR 104, BP 148/92", dx,
        "## Critique\nConsider ACS.", "medgemma2:e4b",
    )


def test_schema_initialised_with_fk(tmp_db_path: Path) -> None:
    db = Database(tmp_db_path)
    db.initialize()
    db.initialize()  # idempotent
    assert db.schema_version() == SCHEMA_VERSION
    with db.connect() as conn:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"cases", "step1_records", "step2_records"} <= tables


def test_create_case_codes_are_sequential(repo: CaseRepository) -> None:
    year = datetime.now().year
    a = repo.create_case(54, "Male")
    b = repo.create_case(30, "Female")
    assert a["case_code"] == f"CASE-{year}-0001"
    assert b["case_code"] == f"CASE-{year}-0002"
    assert a["status"] == STATUS_STEP1_PENDING


@pytest.mark.parametrize("age,sex", [(-1, "Male"), (200, "Male"), (40, "Robot")])
def test_create_case_validates(repo: CaseRepository, age: int, sex: str) -> None:
    with pytest.raises(ValueError):
        repo.create_case(age, sex)


def test_step1_then_step2_thread_persists_across_reopen(tmp_db_path: Path) -> None:
    repo = CaseRepository(tmp_db_path)
    case = repo.create_case(54, "Male")
    _step1(repo, case["id"])
    assert repo.get_case(case["id"])["status"] == STATUS_STEP1_DONE

    # Simulate closing and reopening the app.
    repo2 = CaseRepository(tmp_db_path)
    files = [{"filename": "trop.pdf", "file_type": "pdf", "page_count": 1}]
    repo2.save_step2(case["id"], "ST depression V4-V6", files, "Troponin I 2.4 ng/mL",
                     "## Final\nNSTEMI", "medgemma2:e4b")

    full = repo2.get_full_case(case["id"])
    assert full["case"]["status"] == STATUS_STEP2_DONE
    assert full["step1"]["probable_diagnosis"] == "GERD"
    assert full["step2"]["extracted_lab_text"] == "Troponin I 2.4 ng/mL"
    assert full["step2"]["attached_files"] == files
    assert len(full["step1_history"]) == 1 and len(full["step2_history"]) == 1


def test_step2_requires_step1(repo: CaseRepository) -> None:
    case = repo.create_case(40, "Female")
    with pytest.raises(ValueError):
        repo.save_step2(case["id"], "", [], "", "", "m")


def test_rerun_step1_keeps_finalized_status(repo: CaseRepository) -> None:
    case = repo.create_case(40, "Female")
    _step1(repo, case["id"])
    repo.save_step2(case["id"], "n", [], "", "final", "m")
    _step1(repo, case["id"], dx="Biliary colic")
    full = repo.get_full_case(case["id"])
    assert full["case"]["status"] == STATUS_STEP2_DONE
    assert full["step1"]["probable_diagnosis"] == "Biliary colic"
    assert len(full["step1_history"]) == 2


def test_search_and_filter(repo: CaseRepository) -> None:
    a = repo.create_case(54, "Male")
    _step1(repo, a["id"], dx="GERD")
    b = repo.create_case(28, "Female")
    _step1(repo, b["id"], dx="Migraine")
    repo.save_step2(b["id"], "", [], "", "final", "m")
    repo.create_case(70, "Other")  # pending

    assert len(repo.search_cases()) == 3
    assert [r["id"] for r in repo.search_cases("migraine")] == [b["id"]]
    assert [r["id"] for r in repo.search_cases("", STATUS_STEP1_DONE)] == [a["id"]]
    assert [r["id"] for r in repo.search_cases("", STATUS_STEP2_DONE)] == [b["id"]]
    assert repo.search_cases("gerd", STATUS_STEP2_DONE) == []
    assert repo.search_cases(a["case_code"])[0]["probable_diagnosis"] == "GERD"
    # SQL injection attempt is treated as a literal string.
    assert repo.search_cases("'; DROP TABLE cases; --") == []
    assert len(repo.search_cases("", "all")) == 3
    with pytest.raises(ValueError):
        repo.search_cases("", "bogus")


def test_delete_cascades(repo: CaseRepository) -> None:
    case = repo.create_case(54, "Male")
    _step1(repo, case["id"])
    assert repo.delete_case(case["id"]) is True
    assert repo.delete_case(case["id"]) is False
    with pytest.raises(CaseNotFoundError):
        repo.get_full_case(case["id"])
    with repo.db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM step1_records").fetchone()[0] == 0


def test_check_connection(repo: CaseRepository, tmp_path: Path) -> None:
    assert repo.check_connection() is True
    broken = CaseRepository(tmp_path / "b.db")
    with broken.db.connect() as conn:
        conn.execute("DROP TABLE step1_records")
        conn.execute("DROP TABLE step2_records")
        conn.execute("DROP TABLE cases")
    assert broken.check_connection() is False


def test_missing_case_raises(repo: CaseRepository) -> None:
    with pytest.raises(CaseNotFoundError):
        repo.get_case(999)
    with pytest.raises(CaseNotFoundError):
        _step1(repo, 999)


def test_rollback_on_error(repo: CaseRepository) -> None:
    with pytest.raises(sqlite3.IntegrityError), repo.db.connect() as conn:
        conn.execute(
            "INSERT INTO cases (case_code, status, created_at, updated_at)"
            " VALUES ('X', 'bad', 't', 't')"
        )
    assert repo.search_cases() == []
