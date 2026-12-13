"""In-memory phrase library that powers autocomplete.

Every phrase the doctor has typed before (e.g. "headache for 2 days") is kept in
SQLite and loaded here once at startup. Suggestions are computed in memory, so
typing stays instant on the UI thread. No Tkinter imports.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass

from src.core.deidentifier import find_identifiers

MIN_PHRASE = 3
MAX_PHRASE = 120
MIN_FRAGMENT = 2
_SPLIT = re.compile(r"[\n,;]+")
_LEADING = re.compile(r"^[\s\-–•*·0-9.)]+")
_FRAGMENT_SPLIT = re.compile(r"[\n,;]")


def split_phrases(text: str) -> list[str]:
    """Split free text into reusable phrases (by newline, comma, semicolon).

    Leading bullets/numbering are stripped; very short/long items and anything
    that looks like an identifier (phone, ID, email…) are dropped.
    """
    out: list[str] = []
    seen: set[str] = set()
    for raw in _SPLIT.split(text or ""):
        phrase = _LEADING.sub("", raw).strip().rstrip(".")
        phrase = re.sub(r"\s+", " ", phrase)
        if not (MIN_PHRASE <= len(phrase) <= MAX_PHRASE):
            continue
        if find_identifiers(phrase) or "[NAME]" in phrase:
            continue
        key = phrase.lower()
        if key not in seen:
            seen.add(key)
            out.append(phrase)
    return out


def current_fragment(text_before_cursor: str) -> str:
    """Return what the doctor is typing now: text after the last ``,`` ``;`` or newline."""
    return _FRAGMENT_SPLIT.split(text_before_cursor or "")[-1].lstrip()


@dataclass
class _Entry:
    phrase: str
    count: int
    last_used: str


class PhraseIndex:
    """Thread-safe ``field → phrases`` index with ranked prefix suggestions."""

    def __init__(self) -> None:
        """Create an empty index."""
        self._by_field: dict[str, dict[str, _Entry]] = {}
        self._lock = threading.Lock()

    def __len__(self) -> int:
        with self._lock:
            return sum(len(v) for v in self._by_field.values())

    def load(self, rows: list[tuple[str, str, int, str]]) -> None:
        """Replace contents with ``(field, phrase, use_count, last_used)`` rows."""
        data: dict[str, dict[str, _Entry]] = {}
        for fld, phrase, count, last in rows:
            data.setdefault(fld, {})[phrase.lower()] = _Entry(phrase, int(count), str(last))
        with self._lock:
            self._by_field = data

    def add(self, fld: str, phrases: list[str], when: str = "") -> None:
        """Record newly used phrases (increments counts)."""
        with self._lock:
            bucket = self._by_field.setdefault(fld, {})
            for p in phrases:
                e = bucket.get(p.lower())
                if e:
                    e.count += 1
                    e.last_used = when or e.last_used
                else:
                    bucket[p.lower()] = _Entry(p, 1, when)

    def suggest(self, fld: str, fragment: str, limit: int = 6) -> list[str]:
        """Return up to ``limit`` phrases matching ``fragment`` (case-insensitive).

        Ranking: phrases starting with the fragment, then phrases containing a word
        that starts with it, then substring matches; ties broken by use count and
        recency. Phrases from this ``fld`` come first, then other fields.
        """
        frag = (fragment or "").strip().lower()
        if len(frag) < MIN_FRAGMENT:
            return []
        with self._lock:
            own = list(self._by_field.get(fld, {}).values())
            others = [e for f, b in self._by_field.items() if f != fld for e in b.values()]

        def rank(entries: list[_Entry]) -> list[tuple[int, int, str, str]]:
            scored = []
            for e in entries:
                low = e.phrase.lower()
                if low == frag:
                    continue
                if low.startswith(frag):
                    tier = 0
                elif re.search(rf"\b{re.escape(frag)}", low):
                    tier = 1
                elif frag in low:
                    tier = 2
                else:
                    continue
                scored.append((tier, -e.count, e.last_used, e.phrase))
            scored.sort(key=lambda t: (t[0], t[1], _neg(t[2])))
            return scored

        result: list[str] = []
        seen: set[str] = set()
        for _t, _c, _l, phrase in rank(own) + rank(others):
            if phrase.lower() not in seen:
                seen.add(phrase.lower())
                result.append(phrase)
            if len(result) >= limit:
                break
        return result


def _neg(timestamp: str) -> str:
    """Sort key that orders ISO timestamps newest-first."""
    return "".join(chr(0x10FFFF - ord(c)) for c in timestamp)
