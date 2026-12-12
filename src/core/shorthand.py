"""Clinical shorthand expansion ("sob" → "shortness of breath") for faster typing.

Only unambiguous, widely used abbreviations are expanded, and only when the
doctor types a space or comma right after them. Expansion keeps the saved text
readable for colleagues, for the AI and for future model training.
"""

from __future__ import annotations

import re

SHORTHAND: dict[str, str] = {
    "c/o": "complaints of",
    "h/o": "history of",
    "k/c/o": "known case of",
    "o/e": "on examination",
    "s/o": "suggestive of",
    "r/o": "rule out",
    "n/v": "nausea and vomiting",
    "b/l": "bilateral",
    "sob": "shortness of breath",
    "dib": "difficulty in breathing",
    "cp": "chest pain",
    "loc": "loss of consciousness",
    "pnd": "paroxysmal nocturnal dyspnoea",
    "abd": "abdominal",
    "rif": "right iliac fossa",
    "lif": "left iliac fossa",
    "ruq": "right upper quadrant",
    "luq": "left upper quadrant",
    "htn": "hypertension",
    "t2dm": "type 2 diabetes mellitus",
    "dm2": "type 2 diabetes mellitus",
    "ihd": "ischaemic heart disease",
    "ckd": "chronic kidney disease",
    "nad": "no abnormality detected",
    "wnl": "within normal limits",
    "lmp": "last menstrual period",
    "uti": "urinary tract infection",
    "urti": "upper respiratory tract infection",
    "gcs": "Glasgow Coma Scale",
    "x1d": "× 1 day",
    "x2d": "× 2 days",
    "x3d": "× 3 days",
    "x5d": "× 5 days",
    "x7d": "× 1 week",
}

_TOKEN = re.compile(r"(?:^|(?<=[\s,(]))(\S+)([ ,])$")


def expand_last_word(text_before_cursor: str) -> tuple[int, str] | None:
    """If the text ends with ``<shorthand><space|comma>`` return ``(start, replacement)``.

    ``start`` is the index in ``text_before_cursor`` where the shorthand begins;
    ``replacement`` includes the trailing space/comma. Returns ``None`` when there
    is nothing to expand. Matching is case-insensitive.
    """
    match = _TOKEN.search(text_before_cursor)
    if not match:
        return None
    word, trail = match.group(1), match.group(2)
    full = SHORTHAND.get(word.lower())
    if full is None:
        return None
    return match.start(1), full + trail
