"""Read lab values out of report text, and compare reports date by date.

Most Indian lab software prints one result per line::

    Haemoglobin            :  14.80    gm%      13.5 - 17.0 gm%
    PARASITES              :  RINGS & TROPHOZOITES OF P.VIVAX ARE SEEN (++)

:func:`parse_report_text` turns such text into the same values the doctor would
type into the Step 2 lab form (catalog parameters, converted to the form's units),
plus "other" rows for results that have no catalog field. Photos and scanned
PDFs are first transcribed into this layout by the local model
(:data:`TRANSCRIBE_SYSTEM_PROMPT`), then parsed the same way, so every value
goes through the same checks.

Everything here is pure (no I/O) and deterministic. Values are always shown to
the doctor in the form before they are used: reading a report is never trusted
blindly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from src.core.investigations import LAB_PANELS, LabParam, find_param, lab_flag

# ----------------------------------------------------------------- aliases
# (panel, key, label regex [full match on the normalised label], context)
# context: "blood" = not inside a urine report, "urine" = only inside one, "" = any.
# Order matters: more specific patterns first (fasting before random sugar, direct
# before total bilirubin).
_A = tuple[str, str, str, str]
ALIASES: tuple[_A, ...] = (
    # CBC
    ("CBC", "hb", r"(haemoglobin|hemoglobin|hb|hgb)( (hb|hgb))?", "blood"),
    ("CBC", "wbc", r"(total )?(wbc|w b c|leucocytes?|leukocytes?|tlc|total leucocyte|"
                   r"total leukocyte|white blood cells?)( count)?( tlc| wbc)?", "blood"),
    ("CBC", "rbc", r"(total )?(rbc|red blood cells?|erythrocytes?)( count)?", "blood"),
    ("CBC", "platelets", r"(total )?(platelets?|plt|thrombocytes?)( count)?", "blood"),
    ("CBC", "neutrophils", r"(neutrophils?|polymorphs?|segmented neutrophils?|segmenters|"
                           r"polys|neut)", "blood"),
    ("CBC", "lymphocytes", r"(lymphocytes?|lymph)", "blood"),
    ("CBC", "eosinophils", r"(eosinophils?|eos)", "blood"),
    ("CBC", "monocytes", r"(monocytes?|mono)", "blood"),
    ("CBC", "basophils", r"(basophils?|baso)", "blood"),
    ("CBC", "pcv", r"(pcv|haematocrit|hematocrit|hct|packed cell volume)( pcv| hct)?", "blood"),
    ("CBC", "mcv", r"mcv|mean corpuscular volume( mcv)?", "blood"),
    ("CBC", "mchc", r"mchc|mean corpuscular h(a)?emoglobin concentration( mchc)?", "blood"),
    ("CBC", "mch", r"mch|mean corpuscular h(a)?emoglobin( mch)?", "blood"),
    ("CBC", "rdw", r"rdw( cv)?|red cell distribution width( cv)?( rdw)?( cv)?", "blood"),
    # Fever panel
    ("Fever panel", "dengue_ns1", r"(dengue )?ns ?1( antigen| ag)?( dengue)?", ""),
    ("Fever panel", "dengue_igm", r"dengue igm( antibody| antibodies)?|igm dengue", ""),
    ("Fever panel", "malaria", r"(.* )?(malaria|malarial|parasites?|m p|mp|mpt|mp test)"
                               r"( .*)?", "blood"),
    ("Fever panel", "widal", r"widal( test)?", ""),
    ("Fever panel", "typhidot", r"typhi ?dot( igm)?|typhoid igm|salmonella typhi igm", ""),
    ("Fever panel", "lepto", r"lepto(spira)? igm|leptospira", ""),
    ("Fever panel", "scrub", r"scrub typhus( igm)?|orientia.*|scrub igm", ""),
    # LFT
    ("LFT", "dbil", r"(serum )?(direct|conjugated) bilirubin|bilirubin (direct|d|conjugated)",
     ""),
    ("LFT", "tbil", r"(serum |s )?(total )?bilirubin( total| t)?", ""),
    ("LFT", "ast", r"(sgot|ast|s g o t)( ast| sgot)?|aspartate (amino)?transferase( ast)?", ""),
    ("LFT", "alt", r"(sgpt|alt|s g p t)( alt| sgpt)?|alanine (amino)?transferase( alt)?", ""),
    ("LFT", "alp", r"(serum )?(alkaline phosphatase|alk phos|alp)( alp)?", ""),
    ("LFT", "albumin", r"(serum |s )?albumin", "blood"),
    ("LFT", "tprotein", r"(serum |s )?(total proteins?|proteins? total)", "blood"),
    # RFT / KFT
    ("RFT / KFT", "urea", r"(blood |serum |s )?urea", ""),
    ("RFT / KFT", "creatinine", r"(serum |s )?creatinine", ""),
    ("RFT / KFT", "uric_acid", r"(serum |s )?uric acid", ""),
    # Electrolytes
    ("Electrolytes", "na", r"(serum |s )?(sodium|na)( na)?", ""),
    ("Electrolytes", "k", r"(serum |s )?(potassium|k)( k)?", ""),
    ("Electrolytes", "cl", r"(serum |s )?(chloride|cl)( cl)?", ""),
    ("Electrolytes", "ca", r"(serum |s )?(total )?calcium( total)?", ""),
    # Blood sugar
    ("Blood sugar", "hba1c", r"hba1c|glyc(at|osylat)ed h(a)?emoglobin( hba1c)?", ""),
    ("Blood sugar", "fbs", r"(fbs|fasting (blood |plasma )?(sugar|glucose))( fbs)?|"
                           r"(blood |plasma )?(sugar|glucose) fasting", "blood"),
    ("Blood sugar", "ppbs", r"(ppbs|pp (blood )?sugar|post ?prandial (blood |plasma )?"
                            r"(sugar|glucose))( ppbs)?|(blood )?(sugar|glucose) pp", "blood"),
    ("Blood sugar", "rbs", r"(rbs|random (blood |plasma )?(sugar|glucose))( rbs)?|"
                           r"(blood |plasma )?(sugar|glucose)( random)?", "blood"),
    # Cardiac
    ("Cardiac", "trop_i", r"(hs )?(troponin|trop)( i)?( hs)?", ""),
    ("Cardiac", "ckmb", r"ck ?mb|cpk ?mb", ""),
    ("Cardiac", "ntprobnp", r"nt ?pro ?bnp", ""),
    # Inflammatory
    ("Inflammatory", "crp", r"(c )?reactive protein( crp)?( quantitative)?|crp( quantitative)?|"
                            r"hs ?crp", ""),
    ("Inflammatory", "esr", r"esr( .*)?|erythrocyte sedimentation rate( .*)?", ""),
    ("Inflammatory", "pct", r"procalcitonin( pct)?|pct", ""),
    ("Inflammatory", "ddimer", r"d ?dimer", ""),
    # Urine routine (only inside a urine report)
    ("Urine routine", "u_pus", r"pus cells?( hpf)?", "urine"),
    ("Urine routine", "u_rbc", r"(rbcs?|red blood cells?)( hpf)?", "urine"),
    ("Urine routine", "u_albumin", r"albumin|proteins?", "urine"),
    ("Urine routine", "u_sugar", r"sugar|glucose", "urine"),
    ("Urine routine", "u_ketones", r"ketones?|ketone bodies|acetone", "urine"),
    ("Urine routine", "u_nitrite", r"nitrites?", "urine"),
    # Lipid profile
    ("Lipid profile", "tc", r"(serum )?(total )?cholesterol( total)?", ""),
    ("Lipid profile", "tg", r"(serum )?triglycerides?", ""),
    ("Lipid profile", "hdl", r"hdl( cholesterol)?|(hdl )?cholesterol hdl", ""),
    ("Lipid profile", "ldl", r"ldl( cholesterol)?|(ldl )?cholesterol ldl", ""),
    # Thyroid
    ("Thyroid", "tsh", r"(ultrasensitive |us )?tsh( ultrasensitive)?|thyroid stimulating "
                       r"hormone( tsh)?", ""),
    ("Thyroid", "ft4", r"free t4|ft4|free thyroxine( ft4)?", ""),
    ("Thyroid", "ft3", r"free t3|ft3|free triiodothyronine( ft3)?", ""),
    # ABG
    ("ABG", "ph", r"ph", "blood"),
    ("ABG", "pco2", r"p ?co2|pco₂", ""),
    ("ABG", "po2", r"p ?o2|po₂", ""),
    ("ABG", "hco3", r"hco3|bicarbonate|hco₃", ""),
    ("ABG", "lactate", r"(serum )?lactate|lactic acid", ""),
    # Coagulation
    ("Coagulation", "inr", r"inr", ""),
    ("Coagulation", "pt", r"(prothrombin time|pt)( pt| test| patient)?", ""),
    ("Coagulation", "aptt", r"a ?ptt|activated partial thromboplastin time( aptt)?", ""),
)
_COMPILED = tuple((panel, key, re.compile(rx), ctx) for panel, key, rx, ctx in ALIASES)

# Labels that are about the patient or the lab, not results. Matched against the WHOLE
# label (not any word in it), so "HIV 1 & 2 Test" or "Bleeding Time" are still results.
_ADMIN = re.compile(
    r"(patient )?(name|age|sex|gender|age sex|age gender|sex age|dob|date of birth)|"
    r"ref(erred)?( by)?( dr| doctor)?|dr .*|doctor|consultant|hospital|address|"
    r"(report|reporting|collection|collected|sample|registration|reg|receiving|received|"
    r"print|printed|bill|billing|authenticated|approved)( date| time| on| at| id| no| by)*|"
    r"date|time|date time|uhid|mrn|(mobile|phone|contact|lab|ipd|opd|bill|reg|registration|"
    r"report|patient|sample|visit|barcode|accession)( no| id| number)?|"
    r"sample( type)?|specimen( type)?|material|kit( used)?|method(ology)?|instrument|"
    r"page( no)?|test( name)?|tests|parameters?|investigations?|results?|units?|"
    r"(bio )?ref(erence)?( range| interval| value)?.*|interpretation|comments?|"
    r"quantity|signature|pathologist|technician|technologist|remarks?|notes?|"
    r"end of report|done on.*|id|no"
)
# A label that is a person ("Mr Ramesh Kumar : 45 Y / M") is never copied.
_PERSON = re.compile(r"(mr|mrs|ms|miss|master|baby|b o|smt|shri|sri|kum|kumari|dr)( .*)?")
# Numbering / bullets in front of a result line: "1.", "(2)", "a)", "•", "*".
_BULLET = re.compile(r"^\s*(\(?\d{1,2}[.)]|\(?[a-z][.)]|[•*·▪◦\-–])\s+", re.IGNORECASE)
# Abnormal-flag markers printed before the value: "H 16.3", "L 8.2", "* 140", "↑ 9".
_LEADING_FLAG = re.compile(r"^(hh|ll|h|l|high|low|\*+|↑|↓)\s+(?=[<>≤≥]?\s*\d)", re.IGNORECASE)
_LINE = re.compile(
    r"^\s*(?P<label>[A-Za-z][A-Za-z0-9 .,()/%+\-&'₂₃]*?)\s*(?::|\s{2,}|\t)\s*(?P<rest>\S.*?)\s*$"
)
_NUMBER = re.compile(r"^[<>≤≥]?\s*\d[\d,]*(?:\.\d+)?(?:\s*-\s*\d+(?:\.\d+)?)?")
_RANGE = re.compile(r"\d\s*-\s*\d|^(up ?to|<|>|less|more)", re.IGNORECASE)
_URINE_HEADING = re.compile(r"\burine\b", re.IGNORECASE)
_STOOL_HEADING = re.compile(r"\b(stool|faeces|feces|motion)\b", re.IGNORECASE)
_NOT_BLOOD_SMEAR = re.compile(r"\b(ova|cysts?|stool|occult|urine|faecal|fecal)\b")
_BLOOD_HEADING = re.compile(
    r"haemogram|hemogram|blood|biochem|serum|profile|cbc|complete|lipid|liver|kidney|renal|"
    r"thyroid|sugar|glucose|coagul|cardiac|electrolyte|widal|typh|dengue|malaria",
    re.IGNORECASE,
)
# A negative phrase runs to the end of its clause ("no parasites seen", "P. falciparum
# not seen"), so the rest of the result can still be checked for a positive finding.
NEGATIVE_WORDS = re.compile(
    r"(\bnot\s+(seen|detected|found|present|isolated)\b|\b(no|nil|negative|absent|"
    r"non[- ]?reactive|neg|nad)\b[^,;]*|^\s*-\s*$)", re.IGNORECASE)
POSITIVE_WORDS = re.compile(
    r"\b(seen|detected|positive|reactive|present|found|trace)\b|\+|^\s*pos", re.IGNORECASE)

MAX_OTHER_ROWS = 40


# ----------------------------------------------------------------- dates
_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"),
    start=1)}
_DATE_NUM = re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})\b")
_DATE_TXT = re.compile(r"\b(\d{1,2})[\s\-/.]*([A-Za-z]{3})[A-Za-z]*[\s\-/.,]*(\d{2,4})\b")
_DATE_LABEL = re.compile(
    r"(report(ed)?|collect(ed|ion)|sample|receiv(ed)?|registration|reg)?\s*(date|on)\b",
    re.IGNORECASE)


def _to_iso(day: int, month: int, year: int) -> str:
    year += 2000 if year < 100 else 0
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return ""


def _first_date(text: str) -> str:
    for m in _DATE_NUM.finditer(text):  # Indian reports print day/month/year
        iso = _to_iso(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if iso:
            return iso
    for m in _DATE_TXT.finditer(text):
        month = _MONTHS.get(m.group(2).lower())
        if month:
            iso = _to_iso(int(m.group(1)), month, int(m.group(3)))
            if iso:
                return iso
    return ""


def find_report_date(text: str) -> str:
    """Return the report date as ``YYYY-MM-DD`` ("" if none found).

    Prefers a date on a line labelled "Date", "Reported on", "Collected" etc.;
    otherwise the first date in the report. Dates are read as day/month/year.
    """
    for line in text.splitlines():
        if _DATE_LABEL.search(line) and not re.search(r"birth|dob", line, re.IGNORECASE):
            label_end = _DATE_LABEL.search(line).start()  # type: ignore[union-attr]
            iso = _first_date(line[label_end:])
            if iso:
                return iso
    return _first_date(text)


def format_date(iso: str) -> str:
    """``2026-12-13`` → ``13-12-2026`` (or "No date")."""
    if not iso:
        return "No date"
    y, m, d = iso.split("-")
    return f"{d}-{m}-{y}"


# ----------------------------------------------------------------- parsing
@dataclass
class ParsedReport:
    """Values read from one report (one file / one transcription)."""

    source: str = ""        # shown to the doctor only (e.g. "Report 1 · PDF")
    report_date: str = ""   # YYYY-MM-DD, or "" if the report has no date
    values: dict[str, dict[str, str]] = field(default_factory=dict)  # panel -> key -> value
    others: list[dict[str, str]] = field(default_factory=list)       # name, value, unit
    method: str = "text"    # "text" (read directly) or "ai" (transcribed by the local model)

    def count(self) -> int:
        """Number of values read."""
        return sum(len(v) for v in self.values.values()) + len(self.others)

    def is_empty(self) -> bool:
        """True if nothing was read."""
        return self.count() == 0

    def to_dict(self) -> dict[str, Any]:
        """JSON-safe representation."""
        return {"source": self.source, "report_date": self.report_date,
                "values": self.values, "others": self.others, "method": self.method}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ParsedReport:
        """Rebuild from :meth:`to_dict` (tolerant of bad data)."""
        data = data or {}
        values = {str(p): {str(k): str(v) for k, v in (kv or {}).items()}
                  for p, kv in (data.get("values") or {}).items() if isinstance(kv, dict)}
        others = [{"name": str(o.get("name", "")), "value": str(o.get("value", "")),
                   "unit": str(o.get("unit", ""))}
                  for o in data.get("others") or [] if isinstance(o, dict)]
        return cls(str(data.get("source") or ""), str(data.get("report_date") or ""),
                   values, others, str(data.get("method") or "text"))


def normalise_label(label: str) -> str:
    """Lower-case, punctuation to spaces: ``"S. Creatinine"`` → ``"s creatinine"``."""
    s = label.lower().replace("₂", "2").replace("₃", "3")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _columns(rest: str) -> list[str]:
    return [c.strip() for c in re.split(r"\s{2,}|\t", rest) if c.strip()]


def _split_value(rest: str) -> tuple[str, str, bool]:
    """Return ``(value, unit, numeric)`` from the text after the label."""
    cols = _columns(rest)
    first = _LEADING_FLAG.sub("", cols[0] if cols else rest.strip())
    m = _NUMBER.match(first)
    if not m:
        return first, "", False
    value = m.group().replace(" ", "")
    tail = first[m.end():].strip()
    unit = tail.split()[0] if tail else ""
    if not unit and len(cols) > 1 and len(cols[1]) <= 14 and not _RANGE.search(cols[1]):
        unit = cols[1]
    return value, unit, True


def _qualitative(text: str) -> str:
    """Positive / Negative / "" for a text result.

    Patient safety: a mixed result ("P. vivax seen, P. falciparum not seen") is
    Positive — the negative part must never hide the positive one.
    """
    remainder = NEGATIVE_WORDS.sub(" ", text)
    if POSITIVE_WORDS.search(remainder):
        return "Positive"
    if NEGATIVE_WORDS.search(text):
        return "Negative"
    return ""


def _fmt(number: float) -> str:
    return f"{number:.0f}" if number == int(number) else f"{number:g}"


def _convert(param: LabParam, value: str, unit: str) -> str | None:
    """Convert a numeric report value to the form's unit; None if implausible."""
    try:
        number = float(re.sub(r"[<>≤≥,\s]", "", value).split("-")[0])
    except ValueError:
        return None
    u = unit.lower()
    if param.key == "platelets":
        if "lac" in u or "lakh" in u or number < 10:
            number *= 100_000
        elif "10^3" in u or "10³" in u or "thou" in u or "k/" in u or number < 2000:
            number *= 1000
    elif param.key == "wbc" and ("10^3" in u or "10³" in u or "thou" in u or number < 200):
        number *= 1000
    elif param.key == "rbc" and number > 100:  # reported per µL instead of millions
        number /= 1_000_000
    elif param.key == "hb" and ("g/l" in u or number > 30):
        number /= 10
    elif param.key == "crp" and "mg/dl" in u:
        number *= 10
    if param.unit == "%" and number > 100:  # an absolute count, not a percentage
        return None
    if param.unit == "%" and ("/" in u or "cmm" in u or "µl" in u or "ul" in u):
        return None
    if "-" in value and param.key.startswith("u_"):  # urine "3-5 /hpf": keep the range
        return value
    return _fmt(number)


def _match(label: str, context: str, heading: str) -> tuple[str, str] | None:
    norm = normalise_label(label)
    if not norm:
        return None
    if norm in ("igm", "igm antibody", "ig m antibody", "ig m", "igm antibodies"):
        if re.search(r"typh", heading, re.IGNORECASE):
            return "Fever panel", "typhidot"
        if re.search(r"dengue", heading, re.IGNORECASE):
            return "Fever panel", "dengue_igm"
        if re.search(r"lepto", heading, re.IGNORECASE):
            return "Fever panel", "lepto"
        if re.search(r"scrub", heading, re.IGNORECASE):
            return "Fever panel", "scrub"
        return None
    for panel, key, rx, ctx in _COMPILED:
        if ctx and ctx != context:
            continue
        if key == "malaria" and _NOT_BLOOD_SMEAR.search(norm):
            continue  # "Ova / Cyst / Parasites" is a stool test, not a malaria smear
        if rx.fullmatch(norm):
            return panel, key
    return None


def parse_report_text(text: str, source: str = "", method: str = "text") -> ParsedReport:
    """Read every result line of one report into a :class:`ParsedReport`.

    Catalog parameters go into ``values`` (converted to the form's units); a
    second result with the same name (e.g. absolute neutrophil count) and results
    with no catalog field go into ``others``. Positive qualitative results keep the
    report's own words as an extra "(report)" row, e.g. the malaria species.
    """
    report = ParsedReport(source=source, report_date=find_report_date(text), method=method)
    context, heading = "blood", ""
    in_results = False  # "other" rows only after the results start (not the header)
    seen_others: set[tuple[str, str]] = set()
    for raw in text.splitlines():
        raw = _BULLET.sub("", raw)
        line = raw.strip()
        if not line:
            continue
        norm_line = normalise_label(line)
        if re.search(r"\btest\b", norm_line) and re.search(r"\bresults?\b|\bvalue\b", norm_line):
            in_results = True  # the "TEST  RESULT  UNIT  REFERENCE" column header
            continue
        m = _LINE.match(raw)
        if not m or (":" not in raw and not _NUMBER.match(m.group("rest"))
                     and not _qualitative(m.group("rest"))):
            # A heading ("EXAMINATION OF URINE", "HAEMOGRAM PROFILE") sets the context.
            if len(line) <= 60 and not re.search(r"\d", line):
                heading = line
                if _URINE_HEADING.search(line):
                    context = "urine"
                elif _STOOL_HEADING.search(line):
                    context = "stool"
                elif _BLOOD_HEADING.search(line):
                    context = "blood"
            continue
        label, rest = m.group("label").strip(" .:-"), m.group("rest")
        value, unit, numeric = _split_value(rest)
        if not value or re.fullmatch(r"[-–—.]+", value):
            continue
        norm = normalise_label(label)
        if _ADMIN.fullmatch(norm) or _PERSON.fullmatch(norm):
            continue
        hit = _match(label, context, heading)
        if hit is not None:
            in_results = True
            panel, key = hit
            param = find_param(panel, key)
            if param is None:
                continue
            already = key in report.values.get(panel, {})
            if param.qualitative:
                word = _qualitative(value)
                if word and not already:
                    report.values.setdefault(panel, {})[key] = word
                    plain = normalise_label(value) in ("positive", "reactive")
                    if word == "Positive" and not plain:
                        _add_other(report, seen_others, f"{param.name} (report)", value, "")
                    continue
            elif numeric and not already:
                converted = _convert(param, value, unit)
                if converted is not None:
                    report.values.setdefault(panel, {})[key] = converted
                    continue
        if hit is None and not in_results:
            # Header area: names, IDs and addresses are never copied. A positive /
            # negative test result (e.g. "HIV 1 & 2 : Reactive") is always kept, and
            # marks the start of the results.
            if not _qualitative(value):
                continue
            in_results = True
        if hit is not None and not numeric:
            # Urine "RBC / hpf : NIL" is a count of zero; smear "RBC : NORMOCYTIC" is a
            # description, kept as its own row.
            param = find_param(*hit)
            if (param is not None and param.key.startswith("u_") and not param.qualitative
                    and re.fullmatch(r"nil|none|absent|not seen", value.strip(), re.IGNORECASE)):
                report.values.setdefault(hit[0], {}).setdefault(hit[1], "0")
                continue
        if hit is None:
            name = label
        elif numeric:
            name = f"{label} ({unit})" if unit else f"{label} (other)"
        else:
            name = f"{label} (description)"
        _add_other(report, seen_others, name, value, unit)
    return report


def _add_other(report: ParsedReport, seen: set[tuple[str, str]], name: str, value: str,
               unit: str) -> None:
    key = (normalise_label(name), value.lower())
    if key in seen or len(report.others) >= MAX_OTHER_ROWS:
        return
    seen.add(key)
    report.others.append({"name": name.strip(), "value": value.strip(), "unit": unit.strip()})


_DOC_HEADER = re.compile(r"^=== (?P<label>.+?) ===\s*$", re.MULTILINE)


def split_documents(combined_text: str) -> list[tuple[str, str]]:
    """Split saved combined report text back into ``(header, text)`` per document."""
    marks = list(_DOC_HEADER.finditer(combined_text))
    if not marks:
        return [("Report", combined_text)] if combined_text.strip() else []
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(combined_text)
        out.append((m.group("label"), combined_text[m.end():end]))
    return out


# ----------------------------------------------------------------- merging into the form
def merge_reports(reports: list[ParsedReport]) -> ParsedReport:
    """Combine reports into one set of form values: the latest dated value wins.

    Exception (patient safety): a POSITIVE qualitative result (e.g. malaria smear)
    is never replaced by a later negative one. The form keeps "Positive" and the
    later negative is added as a dated "other" row, so neither result is hidden.
    """
    merged = ParsedReport(source="merged")
    for rep in sorted(reports, key=lambda r: r.report_date or ""):
        for panel, kv in rep.values.items():
            target = merged.values.setdefault(panel, {})
            for key, value in kv.items():
                param = find_param(panel, key)
                if (param is not None and param.qualitative and target.get(key) == "Positive"
                        and value != "Positive"):
                    when = f" ({format_date(rep.report_date)})" if rep.report_date else " (later)"
                    _merge_other(merged, {"name": f"{param.name}{when}", "value": value,
                                          "unit": ""})
                    continue
                target[key] = value
        for o in rep.others:
            _merge_other(merged, o)
    return merged


def _merge_other(merged: ParsedReport, other: dict[str, str]) -> None:
    name, value = other["name"].lower(), other["value"].lower()
    for i, o in enumerate(merged.others):
        if o["name"].lower() == name:
            if o["value"].lower() != value:  # newer report: replace the older value
                merged.others[i] = dict(other)
            return
    merged.others.append(dict(other))


# ----------------------------------------------------------------- comparison
@dataclass
class CompareRow:
    """One parameter across report dates."""

    panel: str
    name: str
    unit: str
    ref: str
    cells: list[tuple[str, str]]  # (value, flag) per date column; ("", "") if not done
    trend: str = ""                # "↑", "↓", "→" between the last two numeric values


@dataclass
class Comparison:
    """Date-wise table of every value in a set of reports."""

    dates: list[str] = field(default_factory=list)  # YYYY-MM-DD ("" = undated), oldest first
    rows: list[CompareRow] = field(default_factory=list)

    def is_empty(self) -> bool:
        """True if there is nothing to compare."""
        return not self.rows


def _trend(cells: list[tuple[str, str]]) -> str:
    nums = []
    for value, _flag in cells:
        m = _NUMBER.match(value or "")
        if m:
            try:
                nums.append(float(m.group().replace(",", "").lstrip("<>≤≥ ").split("-")[0]))
            except ValueError:
                continue
    if len(nums) < 2:
        return ""
    a, b = nums[-2], nums[-1]
    if abs(b - a) <= max(abs(a) * 0.02, 1e-9):
        return "→"
    return "↑" if b > a else "↓"


def compare_reports(reports: list[ParsedReport], sex: str = "") -> Comparison:
    """Build a date-wise comparison: rows = tests, columns = report dates.

    Reports with the same date are combined into one column (e.g. the CBC and
    urine report of one day). Catalog tests come first in catalog order, with
    High/Low/Positive flags; other results follow by name.
    """
    by_date: dict[str, ParsedReport] = {}
    for rep in reports:
        if rep.is_empty():
            continue
        by_date.setdefault(rep.report_date, ParsedReport(report_date=rep.report_date))
        by_date[rep.report_date] = merge_reports([by_date[rep.report_date], rep])
    dates = sorted(by_date, key=lambda d: d or "0000")
    table = Comparison(dates=dates)
    for panel, params in LAB_PANELS.items():
        for p in params:
            cells = []
            for d in dates:
                value = by_date[d].values.get(panel, {}).get(p.key, "")
                cells.append((value, lab_flag(p, value, sex) if value else ""))
            if any(v for v, _f in cells):
                unit = "" if p.qualitative else p.unit
                table.rows.append(CompareRow(panel, p.name, unit, p.ref_text(sex), cells,
                                             "" if p.qualitative else _trend(cells)))
    names: dict[str, str] = {}
    for d in dates:
        for o in by_date[d].others:
            names.setdefault(o["name"].lower(), o["name"])
    for low, name in names.items():
        cells, unit = [], ""
        for d in dates:
            hit = next((o for o in by_date[d].others if o["name"].lower() == low), None)
            cells.append((hit["value"], "") if hit else ("", ""))
            unit = unit or (hit["unit"] if hit else "")
        table.rows.append(CompareRow("Other", name, unit, "", cells, _trend(cells)))
    return table


def comparison_prompt_text(table: Comparison, max_rows: int = 40) -> str:
    """Serial values for the AI prompt (only when there are at least two report dates)."""
    if len(table.dates) < 2:
        return ""
    lines = ["SERIAL LAB VALUES BY REPORT DATE (oldest → newest):"]
    for row in table.rows:
        done = [(d, v, f) for d, (v, f) in zip(table.dates, row.cells, strict=True) if v]
        if len(done) < 2 and row.panel != "Fever panel" and not row.name.endswith("(report)"):
            continue
        unit = f" ({row.unit})" if row.unit and row.unit not in row.name else ""
        series = " → ".join(f"{format_date(d)}: {v}{f' [{f.upper()}]' if f else ''}"
                            for d, v, f in done)
        lines.append(f"- {row.name}{unit}: {series}{(' ' + row.trend) if row.trend else ''}")
        if len(lines) > max_rows:
            break
    return "\n".join(lines) if len(lines) > 1 else ""


# ----------------------------------------------------------------- photo transcription
TRANSCRIBE_SYSTEM_PROMPT = """You transcribe photographed or scanned medical laboratory
reports into plain text for a doctor. Copy, do not interpret.

Output rules:
- First line: Date : <the report date exactly as printed> (or "Date : not printed").
- Then one line per test result, in this exact form:
  <Test name as printed> : <result as printed> <unit>
- Copy numbers exactly as printed (keep decimals and commas). Never guess a value
  you cannot read; skip that test instead.
- For text results copy the words exactly (e.g. "PARASITES : P. vivax rings seen",
  "NS1 antigen : Negative").
- Write a heading line before each section, e.g. "HAEMOGRAM" or "URINE EXAMINATION".
- Do NOT copy the patient's name, age, phone number, address, IDs, doctor or lab names.
- No commentary, no markdown, no reference ranges.
"""


def build_transcribe_prompt(page_text: str = "") -> str:
    """User prompt for transcribing a lab report photo (any text layer is included)."""
    hint = (f"\n\nText already found on the page (may be incomplete):\n{page_text[:4000]}"
            if page_text.strip() else "")
    return "Transcribe the laboratory report in the attached image(s)." + hint
