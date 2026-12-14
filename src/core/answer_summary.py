"""Short "diagnosis list" view of the AI answers (the full analysis stays one click away).

Step 1 → the ranked differential (name + likelihood) and a one-line list of the
must-not-miss dangers. Step 2 → the final suggested diagnosis and the updated
ranking (name + likelihood change). Parsing is tolerant of the small model's
formatting; when no list can be found the caller must show the full text
(``summarize_*`` returns ``""``), so nothing is ever silently hidden.
Pure functions, no Tkinter.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_LEVEL = r"(?:very\s+high|very\s+low|high|moderate|low|ruled[\s-]*out|excluded|unlikely)"
_LIKELIHOOD = re.compile(rf"({_LEVEL})(?:\s*(?:→|->|to)\s*({_LEVEL}))?", re.IGNORECASE)
_ITEM = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s+(.+)$")
_HEADING = re.compile(r"^\s*#{1,4}\s*(\d+)\.?\s*(.*)$")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_NAME_END = re.compile(r"\s+[-–—:]\s+|\s*\(|:\s|\s+[-–—]$")


@dataclass(frozen=True)
class Ranked:
    """One differential: its name and the likelihood text (may be empty)."""

    name: str
    likelihood: str = ""


def sections(text: str) -> dict[int, str]:
    """Split a Markdown answer into ``{section number: body}`` using ``## N.`` headings."""
    out: dict[int, str] = {}
    current: int | None = None
    lines: list[str] = []
    for line in (text or "").splitlines():
        m = _HEADING.match(line)
        if m:
            if current is not None:
                out[current] = "\n".join(lines).strip()
            current, lines = int(m.group(1)), []
        elif current is not None:
            lines.append(line)
    if current is not None:
        out[current] = "\n".join(lines).strip()
    return out


def _clean(name: str) -> str:
    name = re.sub(r"[*_`]+", "", name).strip(" .:-–—")
    return re.sub(r"\s+", " ", name)


def _split_item(item: str) -> Ranked | None:
    """Turn one list line into name + likelihood."""
    bold = _BOLD.search(item)
    if bold and bold.start() <= 3:
        name, rest = bold.group(1), item[bold.end():]
    else:
        m = _NAME_END.search(item)
        name, rest = (item[:m.start()], item[m.start():]) if m else (item, "")
    name = _clean(name)
    if not name or len(name) > 90:
        return None
    lk = _LIKELIHOOD.search(rest[:90])
    likelihood = ""
    if lk:
        likelihood = _title(lk.group(1))
        if lk.group(2):
            likelihood += f" → {_title(lk.group(2))}"
    return Ranked(name, likelihood)


def _title(level: str) -> str:
    level = re.sub(r"[\s-]+", " ", level.strip().lower())
    return {"ruled out": "Ruled out", "excluded": "Ruled out"}.get(level, level.capitalize())


def ranked_items(body: str, limit: int = 8) -> list[Ranked]:
    """Return the list items (numbered or bulleted) of a section body."""
    out: list[Ranked] = []
    top: int | None = None  # indentation of the first item = the top level
    for line in body.splitlines():
        m = _ITEM.match(line)
        if not m:
            continue
        indent = len(line.expandtabs(4)) - len(line.expandtabs(4).lstrip())
        if top is None:
            top = indent
        if indent > top:
            continue  # nested reasoning bullet, not a diagnosis
        item = _split_item(m.group(1))
        if item and item.name.lower() not in {r.name.lower() for r in out}:
            out.append(item)
        if len(out) >= limit:
            break
    return out


def _render(items: list[Ranked]) -> list[str]:
    width = max(len(i.name) for i in items)
    return [f"  {n}. {i.name.ljust(width)}   {i.likelihood}".rstrip()
            for n, i in enumerate(items, 1)]


def summarize_step1(text: str) -> str:
    """Differential list + must-not-miss names, or ``""`` if no list was found."""
    secs = sections(text)
    ranked = ranked_items(secs.get(2, ""))
    if not ranked:
        return ""
    lines = ["DIFFERENTIAL DIAGNOSIS (most → least likely)", "", *_render(ranked)]
    flags = ranked_items(secs.get(3, ""), limit=8)
    if flags:
        lines += ["", "⚠ Must not miss: " + "; ".join(f.name for f in flags)]
    return "\n".join(lines)


def final_diagnosis(text: str) -> str:
    """The diagnosis named in section 5 of a Step 2 answer (``""`` if absent)."""
    body = sections(text).get(5, "")
    bold = _BOLD.search(body)
    if bold and bold.start() <= 3:
        return _clean(bold.group(1))
    first = next((ln for ln in body.splitlines() if ln.strip()), "")
    cut = re.split(r"\s+with\s+|\.\s|[(:]", first, maxsplit=1)[0]
    name = _clean(cut)
    return name if len(name) <= 90 else ""


def summarize_step2(text: str) -> str:
    """Final diagnosis + updated ranking, or ``""`` if no ranking was found."""
    ranked = ranked_items(sections(text).get(2, ""))
    final = final_diagnosis(text)
    if not ranked and not final:
        return ""
    lines: list[str] = []
    if final:
        lines += [f"FINAL SUGGESTED DIAGNOSIS:  {final}", ""]
    if ranked:
        lines += ["UPDATED DIFFERENTIAL (after reports)", "", *_render(ranked)]
    return "\n".join(lines)
