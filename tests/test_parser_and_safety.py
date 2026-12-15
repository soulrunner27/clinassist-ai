"""Tests for PyMuPDF extraction and the de-identification gate (Module 03).

phi-guard: synthetic-fixtures — every identifier below is fabricated test data.
"""

from __future__ import annotations

import base64
from pathlib import Path

import pymupdf
import pytest

from src.core.deidentifier import (
    DeidentificationError,
    deidentify,
    deidentify_or_raise,
    find_identifiers,
)
from src.docs_parser.pdf_extractor import AttachmentError, PDFExtractor

LAB_PAGE_1 = (
    "CITY DIAGNOSTICS - COMPLETE BLOOD COUNT\n"
    "Hemoglobin: 13.5 g/dL (13.0 - 17.0)\n"
    "WBC: 11,200 /uL (4,000 - 11,000)\n"
    "Platelets: 250000 /uL"
)
LAB_PAGE_2 = "CARDIAC MARKERS\nTroponin I: 2.4 ng/mL (< 0.04)"


@pytest.fixture()
def extractor() -> PDFExtractor:
    return PDFExtractor()


# ------------------------------------------------------------------ PDF parsing
def test_multipage_pdf_extracts_in_page_order(extractor: PDFExtractor, lab_pdf_factory) -> None:
    pdf = lab_pdf_factory("cbc.pdf", [LAB_PAGE_1, LAB_PAGE_2])
    doc = extractor.extract_pdf(pdf)
    assert doc.ok and doc.file_type == "pdf" and doc.page_count == 2
    assert "Hemoglobin: 13.5 g/dL" in doc.text
    assert "Troponin I: 2.4 ng/mL" in doc.text
    assert doc.text.index("Page 1") < doc.text.index("Hemoglobin") < doc.text.index("Page 2")
    assert doc.images_b64 == []


def test_scanned_pdf_without_text_is_rendered(extractor: PDFExtractor, tmp_path: Path) -> None:
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.draw_rect(pymupdf.Rect(50, 50, 200, 200), color=(0, 0, 0), fill=(0.5, 0.5, 0.5))
    path = tmp_path / "scan.pdf"
    pdf.save(str(path))
    pdf.close()
    doc = extractor.extract_pdf(path)
    assert doc.text == "" and len(doc.images_b64) == 1
    assert base64.b64decode(doc.images_b64[0])[:4] == b"\x89PNG"


def test_corrupt_pdf_raises_clean_error(extractor: PDFExtractor, tmp_path: Path) -> None:
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"this is not a pdf at all")
    with pytest.raises(AttachmentError, match="corrupt"):
        extractor.extract_pdf(bad)


def test_password_protected_pdf(extractor: PDFExtractor, tmp_path: Path) -> None:
    pdf = pymupdf.open()
    pdf.new_page().insert_text((72, 72), "secret lab")
    path = tmp_path / "locked.pdf"
    pdf.save(str(path), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="u", owner_pw="o")
    pdf.close()
    with pytest.raises(AttachmentError, match="password"):
        extractor.extract_pdf(path)


def test_empty_and_wrong_type_and_oversize(extractor: PDFExtractor, tmp_path: Path) -> None:
    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    with pytest.raises(AttachmentError, match="empty"):
        extractor.extract_pdf(empty)
    exe = tmp_path / "x.exe"
    exe.write_bytes(b"MZ")
    with pytest.raises(AttachmentError, match="Unsupported"):
        extractor.validate_file(exe)
    big = tmp_path / "big.pdf"
    big.write_bytes(b"0" * 2048)
    with pytest.raises(AttachmentError, match="too large"):
        PDFExtractor(max_bytes=1024).validate_file(big)
    with pytest.raises(AttachmentError, match="not found"):
        extractor.validate_file(tmp_path / "missing.pdf")


def test_image_is_base64_encoded(extractor: PDFExtractor, tmp_path: Path) -> None:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 30), False)
    pix.clear_with(200)
    img = tmp_path / "ecg.png"
    pix.save(str(img))
    doc = extractor.extract_image(img)
    assert doc.file_type == "image" and doc.page_count == 1
    assert base64.b64decode(doc.images_b64[0]) == img.read_bytes()


def test_large_image_is_downscaled(extractor: PDFExtractor, tmp_path: Path) -> None:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 4200, 100), False)
    pix.clear_with(255)
    img = tmp_path / "wide.png"
    pix.save(str(img))
    doc = extractor.extract_image(img)
    out = pymupdf.Pixmap(base64.b64decode(doc.images_b64[0]))
    assert out.width <= 2000


def test_corrupt_image(extractor: PDFExtractor, tmp_path: Path) -> None:
    bad = tmp_path / "bad.jpg"
    bad.write_bytes(b"not an image")
    with pytest.raises(AttachmentError):
        extractor.extract_image(bad)


def test_process_attachments_never_raises(
    extractor: PDFExtractor, lab_pdf_factory, tmp_path: Path
) -> None:
    good = lab_pdf_factory("cbc.pdf", [LAB_PAGE_1])
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"garbage")
    txt = tmp_path / "notes.txt"
    txt.write_text("x")
    batch = extractor.process_attachments([good, bad, txt, tmp_path / "missing.png"])
    assert len(batch.documents) == 4
    # Neutral header: lab file names often contain the patient's name, and this goes to the AI.
    assert "=== Report 1 · PDF · 1 page ===" in batch.combined_text
    assert "cbc.pdf" not in batch.combined_text
    assert "Hemoglobin" in batch.combined_text
    assert len(batch.errors) == 3
    meta = batch.metadata()
    assert meta[0]["filename"] == "cbc.pdf" and meta[0]["page_count"] == 1
    assert "images_b64" not in meta[0] and "text" not in meta[0]


# ------------------------------------------------------------ de-identification
SAMPLE_REPORT = """Patient Name: Rameshwar Kumar Sharma   Age: 45 Y   Sex: Male
UHID: HSP-2026-778812   MRN: 99812
Mobile: +91 98765 43210   Email: ramesh.sharma@example.com
Ref. By: Dr. Anita Desai
Aadhaar: 1234 5678 9012
DOB: 12/04/1981
Address: 14 Lake View Road, Pune
Mr. Rameshwar Sharma reports chest pain.
Test Name: Hemoglobin
Hemoglobin: 11.2 g/dL (13.0 - 17.0)
WBC: 14,500 /uL (4,000 - 11,000)
Troponin I: 2.4 ng/mL (< 0.04)
Probable diagnosis: NSTEMI
Call 555-123-4567 or 9876543210 if worse.
"""


def test_deidentify_strips_identifiers_and_keeps_clinical_data() -> None:
    result = deidentify(SAMPLE_REPORT)
    out = result.sanitized_text
    for secret in ["Rameshwar", "Sharma", "Desai", "HSP-2026-778812", "99812", "98765",
                   "43210", "ramesh.sharma@example.com", "1234", "5678", "9012", "12/04/1981",
                   "Lake View", "555-123-4567", "9876543210"]:
        assert secret not in out, secret
    for keep in ["Age: 45 Y", "Sex: Male", "Hemoglobin: 11.2 g/dL (13.0 - 17.0)",
                 "WBC: 14,500 /uL (4,000 - 11,000)", "Troponin I: 2.4 ng/mL (< 0.04)",
                 "Test Name: Hemoglobin", "Probable diagnosis: NSTEMI", "chest pain"]:
        assert keep in out, keep
    rep = result.redaction_report
    assert rep.counts["name"] >= 3
    assert rep.counts["phone"] >= 3
    assert rep.counts["email"] == 1
    assert rep.counts["id"] >= 2
    assert rep.counts["national_id"] == 1
    assert rep.counts["dob"] == 1
    assert rep.counts["address"] == 1
    assert result.verified_clean
    assert "Redacted" in rep.summary()


@pytest.mark.parametrize(
    "text,leak",
    [
        ("Name: Priya Nair, 32F with fever", "Priya"),
        ("Patient Name : john doe   Age: 30", "john"),
        ("Mrs. Lakshmi Iyer presented with cough", "Lakshmi"),
        ("Contact No: 022-2345 6789", "2345"),
        ("Phone: (555) 201-3344", "201-3344"),
        ("IP No. IPD/24/5531 admitted", "5531"),
        ("PAN: ABCDE1234F", "ABCDE1234F"),
        ("ABHA ID: 12-3456-7890-1234", "7890"),
        ("Passport No: K1234567", "K1234567"),
    ],
)
def test_deidentify_variants(text: str, leak: str) -> None:
    result = deidentify(text)
    assert leak not in result.sanitized_text
    assert result.redaction_report.total >= 1


def test_clean_clinical_text_is_untouched() -> None:
    text = ("54-year-old male, exertional chest tightness, BP 148/92, HR 104, SpO2 97%. "
            "Hb 13.5 g/dL, platelets 150000-410000, creatinine 0.9 mg/dL, sodium 138 mmol/L.")
    result = deidentify(text)
    assert result.sanitized_text == text
    assert result.redaction_report.total == 0
    assert result.redaction_report.summary() == "No identifiers detected."
    assert find_identifiers(text) == []


def test_deidentify_or_raise_blocks_when_unverifiable(monkeypatch: pytest.MonkeyPatch) -> None:
    import src.core.deidentifier as d

    monkeypatch.setattr(d, "find_identifiers", lambda _t: ["phone"])
    with pytest.raises(DeidentificationError):
        deidentify_or_raise("anything")


def test_deidentify_empty() -> None:
    assert deidentify("").sanitized_text == ""
    assert deidentify_or_raise("Age: 30").sanitized_text == "Age: 30"
