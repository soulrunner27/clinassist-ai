"""Lab report extraction with PyMuPDF (``pymupdf``, formerly imported as ``fitz``).

* PDFs: page-ordered text. Scanned PDFs with no text layer are rendered to PNG
  so a vision-capable model (MedGemma 2 / Gemini) can still read them.
* Images (``.png``/``.jpg``/``.jpeg``): validated with PyMuPDF and base64-encoded
  for multimodal input.

Nothing here raises to the caller during batch processing: failures are
returned as per-file error messages so the UI never crashes.
"""

from __future__ import annotations

import base64
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import pymupdf

from src.config import ALLOWED_ATTACHMENT_EXTENSIONS, MAX_ATTACHMENT_BYTES

logger = logging.getLogger(__name__)

IMAGE_EXTENSIONS: tuple[str, ...] = (".png", ".jpg", ".jpeg")
MAX_RENDERED_SCAN_PAGES = 5
SCAN_RENDER_DPI = 150
MAX_IMAGE_SIDE_PX = 2000


class AttachmentError(Exception):
    """Raised for an invalid, unreadable, encrypted or empty attachment."""


@dataclass
class ExtractedDocument:
    """Result of processing one attachment."""

    filename: str
    path: str
    file_type: str  # "pdf" | "image" | "unknown"
    size_bytes: int = 0
    page_count: int = 0
    text: str = ""
    images_b64: list[str] = field(default_factory=list)
    error: str | None = None
    # Values read from the report (``ParsedReport.to_dict()``), filled in by the controller.
    lab_report: dict[str, Any] | None = None

    @property
    def ok(self) -> bool:
        """True if the document was processed without error."""
        return self.error is None

    def metadata(self) -> dict[str, Any]:
        """Return JSON-safe metadata (no image payloads, no text)."""
        meta = asdict(self)
        meta.pop("images_b64")
        meta.pop("text")
        meta.pop("lab_report")
        meta["image_count"] = len(self.images_b64)
        meta["char_count"] = len(self.text)
        return meta


@dataclass
class AttachmentBatch:
    """Combined result of :meth:`PDFExtractor.process_attachments`."""

    documents: list[ExtractedDocument] = field(default_factory=list)

    @property
    def combined_text(self) -> str:
        """Concatenated text of all successful documents, one neutral header each.

        Headers say "Report 1 · PDF · 2 pages · dated 12-12-2026", never the file name:
        lab file names often contain the patient's name, and this text goes to the AI.
        """
        parts = []
        for i, d in enumerate((d for d in self.documents if d.ok and d.text.strip()), start=1):
            pages = f"{d.page_count} page{'s' if d.page_count != 1 else ''}"
            iso = str((d.lab_report or {}).get("report_date") or "")
            dated = f" · dated {iso[8:10]}-{iso[5:7]}-{iso[:4]}" if len(iso) == 10 else ""
            kind = "PDF" if d.file_type == "pdf" else "photo (transcribed)"
            parts.append(f"=== Report {i} · {kind} · {pages}{dated} ===\n{d.text.strip()}")
        return "\n\n".join(parts)

    @property
    def images_b64(self) -> list[str]:
        """All base64 image payloads across successful documents."""
        return [img for d in self.documents if d.ok for img in d.images_b64]

    @property
    def errors(self) -> list[str]:
        """Human-readable error messages, one per failed file."""
        return [f"{d.filename}: {d.error}" for d in self.documents if not d.ok]

    def metadata(self) -> list[dict[str, Any]]:
        """Metadata for every document (successful or failed)."""
        return [d.metadata() for d in self.documents]


class PDFExtractor:
    """Validates and extracts lab report PDFs and images."""

    def __init__(
        self,
        max_bytes: int = MAX_ATTACHMENT_BYTES,
        allowed_extensions: tuple[str, ...] = ALLOWED_ATTACHMENT_EXTENSIONS,
    ) -> None:
        """Configure size and extension limits."""
        self.max_bytes = max_bytes
        self.allowed_extensions = allowed_extensions

    # -------------------------------------------------------------- validation
    def validate_file(self, path: Path) -> None:
        """Check existence, extension and size before parsing.

        Raises:
            AttachmentError: If the file fails any check.
        """
        if not path.is_file():
            raise AttachmentError("File not found")
        if path.suffix.lower() not in self.allowed_extensions:
            allowed = ", ".join(self.allowed_extensions)
            raise AttachmentError(f"Unsupported file type '{path.suffix}'. Allowed: {allowed}")
        size = path.stat().st_size
        if size == 0:
            raise AttachmentError("File is empty")
        if size > self.max_bytes:
            raise AttachmentError(
                f"File is too large ({size / 1_048_576:.1f} MB). "
                f"Limit is {self.max_bytes / 1_048_576:.0f} MB"
            )

    # -------------------------------------------------------------- extraction
    def extract_pdf(self, path: Path) -> ExtractedDocument:
        """Extract page-ordered text from a PDF.

        Raises:
            AttachmentError: For corrupt, password-protected or empty PDFs.
        """
        self.validate_file(path)
        try:
            doc = pymupdf.open(str(path))
        except Exception as exc:  # FileDataError / MuPDF FzError* on bad data
            raise AttachmentError("PDF is corrupt or unreadable") from exc
        try:
            if doc.needs_pass or doc.is_encrypted:
                raise AttachmentError(
                    "PDF is password-protected. Remove the password and re-attach it"
                )
            if doc.page_count == 0:
                raise AttachmentError("PDF has no pages")
            pages: list[str] = []
            for i, page in enumerate(doc, start=1):
                text = page.get_text("text", sort=True).strip()
                if text:
                    pages.append(f"--- Page {i} ---\n{text}" if doc.page_count > 1 else text)
            images: list[str] = []
            if not pages:
                # Scanned report: render the first pages for vision models.
                for page in list(doc)[:MAX_RENDERED_SCAN_PAGES]:
                    pix = page.get_pixmap(dpi=SCAN_RENDER_DPI)
                    images.append(base64.b64encode(pix.tobytes("png")).decode("ascii"))
                if not images:
                    raise AttachmentError("PDF contains no readable text or images")
            return ExtractedDocument(
                filename=path.name,
                path=str(path),
                file_type="pdf",
                size_bytes=path.stat().st_size,
                page_count=doc.page_count,
                text="\n\n".join(pages),
                images_b64=images,
            )
        except AttachmentError:
            raise
        except Exception as exc:
            raise AttachmentError("PDF could not be parsed") from exc
        finally:
            doc.close()

    def extract_image(self, path: Path) -> ExtractedDocument:
        """Validate an image with PyMuPDF and return it base64-encoded (downscaled if huge).

        Raises:
            AttachmentError: If the image is invalid.
        """
        self.validate_file(path)
        try:
            pix = pymupdf.Pixmap(str(path))
            if pix.width == 0 or pix.height == 0:
                raise AttachmentError("Image has no content")
            if max(pix.width, pix.height) > MAX_IMAGE_SIDE_PX or pix.alpha or pix.n > 3:
                # Normalise: drop alpha / CMYK and shrink very large scans.
                if pix.alpha or pix.n > 3:
                    pix = pymupdf.Pixmap(pymupdf.csRGB, pix, 0)
                while max(pix.width, pix.height) > MAX_IMAGE_SIDE_PX:
                    pix.shrink(1)
                data = pix.tobytes("png")
            else:
                data = path.read_bytes()
        except AttachmentError:
            raise
        except Exception as exc:  # MuPDF raises FzError* subclasses for bad data
            raise AttachmentError("Image is corrupt or unsupported") from exc
        return ExtractedDocument(
            filename=path.name,
            path=str(path),
            file_type="image",
            size_bytes=path.stat().st_size,
            page_count=1,
            text="",
            images_b64=[base64.b64encode(data).decode("ascii")],
        )

    def process_file(self, path: Path | str) -> ExtractedDocument:
        """Process a single attachment; never raises (errors are returned in ``error``)."""
        path = Path(path)
        suffix = path.suffix.lower()
        try:
            if suffix == ".pdf":
                return self.extract_pdf(path)
            if suffix in IMAGE_EXTENSIONS:
                return self.extract_image(path)
            self.validate_file(path)  # raises the unsupported-type message
            raise AttachmentError("Unsupported file type")
        except AttachmentError as exc:
            logger.info("Attachment rejected (%s): %s", suffix or "no-ext", exc)
            return ExtractedDocument(
                filename=path.name,
                path=str(path),
                file_type="pdf" if suffix == ".pdf" else
                "image" if suffix in IMAGE_EXTENSIONS else "unknown",
                error=str(exc),
            )
        except Exception as exc:  # last-resort guard: never crash the UI
            logger.exception("Unexpected attachment failure")
            return ExtractedDocument(
                filename=path.name, path=str(path), file_type="unknown",
                error=f"Unexpected error: {type(exc).__name__}",
            )

    def process_attachments(self, file_paths: list[Path | str]) -> AttachmentBatch:
        """Process several attachments in order and return a combined batch."""
        return AttachmentBatch(documents=[self.process_file(p) for p in file_paths])
