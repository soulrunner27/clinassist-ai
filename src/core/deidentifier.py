"""Local de-identification gate (mandatory before any cloud request).

Removes direct patient identifiers — labelled names, honorific names, phone
numbers, emails, hospital/patient IDs (UHID, MRN, ...), national IDs, dates of
birth and addresses — while preserving clinically essential content: age, sex,
symptoms, exam findings, lab values, reference ranges, units and diagnoses.

This is a conservative regex scrubber, not a guarantee. The UI must still ask
the doctor to confirm no identifying information remains before a cloud call.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Words that end a labelled name value ("Name: A B   Age: 45").
_STOP = (
    r"(?:age|sex|gender|dob|d\.o\.b|uhid|mrn|id|date|ref|referred|sample|lab|reg|ip|op|bed|ward)"
)
_NAME_WORD = r"[A-Za-z][A-Za-z.'\-]*"
_NAME_VALUE = rf"{_NAME_WORD}(?:[ ](?!{_STOP}\b){_NAME_WORD}){{0,4}}"

_I = re.IGNORECASE
_M = re.MULTILINE

# (type, compiled pattern, group index to redact; 0 = whole match). Order matters.
_RULES: list[tuple[str, re.Pattern[str], int]] = [
    ("email", re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"), 0),
    (
        "national_id",
        re.compile(
            r"\b((?:Aadhaar|Aadhar|ABHA|PAN|Passport|SSN|Voter\s*ID)"
            r"(?:\s*(?:No|Number|ID|Card))?\.?\s*[:#\-]?\s*)"
            r"((?=[A-Za-z0-9 \-]*\d)[A-Za-z0-9](?:[A-Za-z0-9\-]|[ ](?=[A-Za-z0-9]*\d)){4,}"
            r"[A-Za-z0-9])",
            _I,
        ),
        2,
    ),
    (
        "id",
        re.compile(
            r"\b((?:UHID|MRN|MR\s*No|CR\s*No|IP\s*No|OP\s*No|IPD\s*No|OPD\s*No|"
            r"Reg(?:istration)?\.?\s*No|Patient\s*ID|Pt\.?\s*ID|Hospital\s*(?:ID|No)|"
            r"Lab\s*(?:ID|No)|Sample\s*(?:ID|No)|Accession\s*No|Barcode|Bed\s*No|"
            r"Policy\s*No|ID)\.?\s*[:#\-]?\s*)"
            r"((?=[A-Za-z0-9/\-]*\d)[A-Za-z0-9][A-Za-z0-9/\-]{2,})",
            _I,
        ),
        2,
    ),
    ("dob", re.compile(
        r"\b((?:DOB|D\.O\.B\.?|Date\s*of\s*Birth)\s*[:\-]?\s*)"
        r"(\d{1,4}[/\-.]\d{1,2}[/\-.]\d{1,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})", _I), 2),
    ("address", re.compile(r"^(\s*(?:Address|Addr\.?|Residence)\s*[:\-]\s*)(.+)$", _I | _M), 2),
    ("national_id", re.compile(r"(?<!\d)\d{4}[ \-]\d{4}[ \-]\d{4}(?!\d)"), 0),  # Aadhaar-like
    ("national_id", re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)"), 0),  # SSN-like
    ("national_id", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), 0),  # PAN-like
    ("phone", re.compile(
        r"\b((?:Phone|Ph|Mobile|Mob|Tel|Telephone|Contact|Cell)\.?\s*(?:No\.?)?\s*[:\-]?\s*)"
        r"(\+?[\d][\d\s()\-]{6,}\d)", _I), 2),
    ("phone", re.compile(r"(?<![\w.])\+\d{1,3}[\s\-]?\d[\d\s\-]{7,13}\d(?!\d)"), 0),
    ("phone", re.compile(r"(?<![\d.])[6-9]\d{4}[ ]?\d{5}(?![\d.])"), 0),  # Indian mobile
    ("phone", re.compile(r"(?<![\d.])0\d{2,4}[\s\-]\d{6,8}(?![\d.])"), 0),  # Indian landline
    ("phone", re.compile(r"(?:\(\d{3}\)\s?|(?<![\d.])\d{3}[.\-])\d{3}[.\-]\d{4}(?![\d.])"), 0),
    ("name", re.compile(
        # Bare "Name" must not follow another word ("Test Name: Hemoglobin" is kept).
        rf"\b((?:Patient'?s?\s*Name|Pt\.?\s*Name|Name\s*of\s*(?:the\s*)?Patient|"
        rf"(?<![A-Za-z][ ])(?<![A-Za-z]\t)Name|"
        rf"Ref(?:erred)?\.?\s*By|Consultant|Guardian|Father'?s?\s*Name|Husband'?s?\s*Name|"
        rf"Mother'?s?\s*Name|Attendant)\s*[:\-]\s*)((?:(?:Mr|Mrs|Ms|Miss|Mx|Dr|Master|Baby|"
        rf"Shri|Smt|Kum)\.?\s+)?{_NAME_VALUE})", _I), 2),
    ("name", re.compile(
        r"\b(?:Mr|Mrs|Ms|Miss|Mx|Dr|Shri|Smt|Kum)\.?\s+[A-Z][A-Za-z'\-]*\.?"
        r"(?:\s+[A-Z][A-Za-z'\-]*\.?){0,2}"), 0),
]

_TOKENS = {
    "email": "[REDACTED-EMAIL]",
    "id": "[REDACTED-ID]",
    "dob": "[REDACTED-DOB]",
    "address": "[REDACTED-ADDRESS]",
    "national_id": "[REDACTED-NATIONAL-ID]",
    "phone": "[REDACTED-PHONE]",
    "name": "[REDACTED-NAME]",
}


@dataclass
class RedactionReport:
    """Counts of redacted items by type."""

    counts: dict[str, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        """Total number of redactions."""
        return sum(self.counts.values())

    def add(self, kind: str, n: int = 1) -> None:
        """Increment the count for ``kind``."""
        if n:
            self.counts[kind] = self.counts.get(kind, 0) + n

    def summary(self) -> str:
        """Return a short human-readable summary for the confirmation dialog."""
        if not self.total:
            return "No identifiers detected."
        items = ", ".join(f"{n} {k.replace('_', ' ')}" for k, n in sorted(self.counts.items()))
        return f"Redacted {self.total} item(s): {items}."


@dataclass
class DeidentificationResult:
    """Sanitised text plus a report of what was removed."""

    sanitized_text: str
    redaction_report: RedactionReport
    verified_clean: bool


class DeidentificationError(RuntimeError):
    """Raised when text cannot be verified as free of identifiers."""


def _apply(text: str, report: RedactionReport | None) -> str:
    for kind, pattern, group in _RULES:
        token = _TOKENS[kind]
        hits = 0

        def _sub(m: re.Match[str], token: str = token, group: int = group) -> str:
            nonlocal hits
            if m.group(group).startswith("[REDACTED"):
                return m.group(0)  # already scrubbed in an earlier pass
            hits += 1
            if group == 0:
                return token
            start, end = m.span(group)
            return m.group(0)[: start - m.start()] + token + m.group(0)[end - m.start():]

        text = pattern.sub(_sub, text)
        if report is not None:
            report.add(kind, hits)
    return text


def find_identifiers(text: str) -> list[str]:
    """Return the identifier types still detectable in ``text`` (ignoring redaction tokens)."""
    found: list[str] = []
    for kind, pattern, group in _RULES:
        for m in pattern.finditer(text):
            value = m.group(group)
            if not value.startswith("[REDACTED"):
                found.append(kind)
                break
    return sorted(set(found))


def deidentify(text: str) -> DeidentificationResult:
    """Strip direct identifiers from ``text``.

    Args:
        text: Free clinical text (symptoms, notes, extracted lab report text).

    Returns:
        A :class:`DeidentificationResult`. ``verified_clean`` is True only if a
        second scan of the sanitised text finds no remaining identifiers.
    """
    report = RedactionReport()
    sanitized = _apply(text or "", report)
    # Second pass catches identifiers revealed by the first substitutions.
    sanitized = _apply(sanitized, report)
    return DeidentificationResult(
        sanitized_text=sanitized,
        redaction_report=report,
        verified_clean=not find_identifiers(sanitized),
    )


def deidentify_or_raise(text: str) -> DeidentificationResult:
    """Like :func:`deidentify` but raise if the result cannot be verified clean.

    Raises:
        DeidentificationError: If identifiers remain after scrubbing.
    """
    result = deidentify(text)
    if not result.verified_clean:
        raise DeidentificationError(
            "De-identification could not be verified; cloud request blocked."
        )
    return result


_NAME_TITLES = frozenset({"mr", "mrs", "ms", "miss", "dr", "shri", "smt", "kum", "master",
                          "baby", "md", "bhai", "ben"})


def redact_name(text: str, name: str) -> str:
    """Replace the patient's name (each part of it, whole words) with ``[NAME]``.

    The name field is kept only in the local database; this makes sure it also
    never reaches the AI when it appears in typed notes or in a lab-report PDF.
    """
    if not text or not (name or "").strip():
        return text
    parts = {p for p in re.findall(r"[^\W\d_]+", name) if len(p) >= 3
             and p.lower() not in _NAME_TITLES}
    for part in sorted(parts, key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(part)}\b", "[NAME]", text, flags=re.IGNORECASE)
    return text
