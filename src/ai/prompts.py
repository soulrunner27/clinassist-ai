"""Clinical prompt builders.

* Step 1 — anti-anchoring differential diagnosis: the model must challenge the
  doctor's working diagnosis, weigh supporting AND contradicting evidence,
  rank differentials, surface must-not-miss red flags and suggest workup.
* Step 2 — Bayesian lab-report refinement: the model receives the complete
  Step 1 thread plus new lab evidence and the doctor's deeper notes, then
  states which differentials gained or lost likelihood and why.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.ai.danger_checklist import render_checklist
from src.config import CLINICAL_DISCLAIMER

MAX_LAB_TEXT_CHARS = 24_000

DISCLAIMER_FOOTER = (
    "\n\n---\n"
    f"⚠ {CLINICAL_DISCLAIMER} "
    "This tool assists in narrowing differential diagnoses; it is not an autonomous "
    "diagnostic authority and can make mistakes. The treating doctor retains final "
    "diagnostic authority."
)

STEP1_SECTIONS: tuple[str, ...] = (
    "## 1. Critique of Working Diagnosis",
    "## 2. Ranked Differential Diagnosis",
    "## 3. Must-Not-Miss Red Flags",
    "## 4. Suggested Workup",
)

STEP2_SECTIONS: tuple[str, ...] = (
    "## 1. Evidence from Labs",
    "## 2. Bayesian Update — Updated Ranking",
    "## 3. Ruled-Out / Downgraded Differentials",
    "## 4. Reconciliation of Conflicting Findings",
    "## 5. Final Suggested Diagnosis",
    "## 6. Remaining Uncertainties & Next Steps",
)

ANTI_ANCHORING_INSTRUCTION = (
    "ANTI-ANCHORING RULE: The doctor's working diagnosis is a hypothesis to be tested, "
    "not a conclusion to be confirmed. Do NOT be sycophantic and do NOT simply agree. "
    "Actively look for evidence that CONTRADICTS it, consider premature closure, "
    "availability and confirmation bias, and say plainly if another diagnosis fits better "
    "or a dangerous alternative has not been excluded."
)

_COMMON_RULES = (
    "You are a cautious clinical decision-support assistant helping a licensed physician. "
    "You never replace clinical judgement. Use only the information provided; never invent "
    "exam findings, vital signs or lab values. When information is insufficient or "
    "conflicting, say so explicitly instead of fabricating certainty. Use concise clinical "
    "language and Markdown headings exactly as specified."
)

STEP1_SYSTEM_PROMPT = f"""{_COMMON_RULES}

TASK: Step 1 — Initial differential diagnosis with anti-anchoring critique.

{ANTI_ANCHORING_INSTRUCTION}

Respond with exactly these sections, in this order:

{STEP1_SECTIONS[0]}
- Evidence SUPPORTING the working diagnosis (bullet points).
- Evidence CONTRADICTING or not explained by the working diagnosis (bullet points).
- Verdict: Plausible / Questionable / Unlikely, with a one-line reason.

{STEP1_SECTIONS[1]}
A numbered list ranked from most to least likely. For each: diagnosis, estimated
pre-test likelihood (High / Moderate / Low), and key reasoning. ALWAYS include the doctor's
working diagnosis in this list at its honest rank, even if its likelihood is Low.

{STEP1_SECTIONS[2]}
List THREE TO SIX life- or organ-threatening diagnoses that must be actively excluded even
if less likely, each with the specific feature that raises concern. When a CAN'T-MISS
CHECKLIST is given, go through every item on it and keep each one that is not clearly
excluded. A false alarm is safer than a missed dangerous diagnosis.

{STEP1_SECTIONS[3]}
Targeted investigations (bedside tests, labs, imaging) that best discriminate between
the leading differentials and exclude the red flags, in order of priority.
"""

STEP2_SYSTEM_PROMPT = f"""{_COMMON_RULES}

TASK: Step 2 — Bayesian refinement of the Step 1 differential using new lab reports,
images and the doctor's deeper clinical notes.

Treat the Step 1 ranking as the PRIOR. Treat each new result as evidence with a
likelihood ratio. Explicitly state, for each relevant differential, whether its
probability INCREASED, DECREASED or was RULED OUT, and which specific result caused it.
Remain anti-anchored: do not favour the doctor's working diagnosis unless the evidence
supports it. If lab data are insufficient, borderline or conflicting, state this and
recommend what would resolve it rather than forcing a confident diagnosis.

Respond with exactly these sections, in this order:

{STEP2_SECTIONS[0]}
Key abnormal and pertinent normal results, with values, units and reference ranges.
List EVERY positive or diagnostic finding first: organisms or parasites seen (e.g. malaria
parasite species on smear), positive antigen / antibody / culture results, and report
impressions. A positive specific test outweighs nonspecific values such as CRP or counts.
When reports have different dates, give the date with each value and describe the trend.

{STEP2_SECTIONS[1]}
Numbered posterior ranking. For each: prior → posterior likelihood
(e.g. Moderate → High) and the evidence that moved it.

{STEP2_SECTIONS[2]}
Differentials that lost likelihood or are excluded, and the evidence for that. ALWAYS start
this section with the doctor's initial working diagnosis by name and state whether the new
evidence SUPPORTS, DOWNGRADES or RULES OUT it, and why.

{STEP2_SECTIONS[3]}
Any results that conflict with each other or with the clinical picture, and how to
interpret them.

{STEP2_SECTIONS[4]}
The single most likely diagnosis with confidence (High / Moderate / Low) and reasoning.

{STEP2_SECTIONS[5]}
What remains uncertain, red flags still not excluded, and next investigations.
"""


FLAG_NOTE = (
    "Values marked [HIGH]/[LOW]/[POSITIVE] are outside typical adult reference ranges "
    "(flagged automatically; local lab ranges may differ)."
)

EMPTY_STEP1_MESSAGE = (
    "Enter at least one finding — a complaint, vital sign, examination finding or "
    "provisional diagnosis. Every field is optional, but the AI needs something to work with."
)


@dataclass
class Step1Input:
    """Doctor-entered Step 1 data (no name or contact details).

    Every field is optional. ``case_sheet_text`` (the rendered structured case
    sheet) is used when present; ``symptoms``/``exam_findings`` are the free-text
    equivalents used by the harness and older records.
    """

    age: int | None
    sex: str
    symptoms: str = ""
    exam_findings: str = ""
    probable_diagnosis: str = ""
    case_sheet_text: str = ""

    def validate(self) -> None:
        """Raise ``ValueError`` if nothing clinical was entered or age is invalid."""
        if not any(s.strip() for s in (self.symptoms, self.exam_findings,
                                         self.probable_diagnosis, self.case_sheet_text)):
            raise ValueError(EMPTY_STEP1_MESSAGE)
        if self.age is not None and not (0 <= int(self.age) <= 130):
            raise ValueError("Age must be between 0 and 130")


def _demographics(age: int | None, sex: str) -> str:
    age_txt = f"{age} years" if age is not None else "not stated"
    return f"Age: {age_txt}\nSex: {sex or 'not stated'}"


def build_step1_prompts(data: Step1Input) -> tuple[str, str]:
    """Return ``(system_prompt, user_prompt)`` for Step 1.

    The anti-anchoring instruction is always present in the system prompt and
    is repeated next to the doctor's working diagnosis when one is provided.
    """
    data.validate()
    parts = ["PATIENT (de-identified)", _demographics(data.age, data.sex), ""]
    if data.case_sheet_text.strip():
        parts += [data.case_sheet_text.strip(), ""]
        if "[" in data.case_sheet_text:
            parts += [FLAG_NOTE, ""]
    else:
        parts += [
            "SYMPTOMS / HISTORY:",
            data.symptoms.strip() or "Not provided.",
            "",
            "EXAMINATION FINDINGS:",
            data.exam_findings.strip() or "Not provided.",
            "",
        ]
    parts += ["Sections the doctor did not fill in were simply not recorded; do not assume "
              "they are normal or abnormal.", ""]
    checklist = render_checklist("\n".join((data.case_sheet_text, data.symptoms,
                                             data.exam_findings)))
    if checklist:
        parts += [checklist, ""]
    if data.probable_diagnosis.strip():
        parts += [
            "DOCTOR'S WORKING (PROBABLE) DIAGNOSIS — challenge this critically:",
            data.probable_diagnosis.strip(),
            "",
            ANTI_ANCHORING_INSTRUCTION,
        ]
    else:
        parts += [
            "DOCTOR'S WORKING DIAGNOSIS: none provided. In section 1, state that no working "
            "diagnosis was given and briefly note the most tempting premature conclusion "
            "and why it should not be accepted without further evidence."
        ]
    return STEP1_SYSTEM_PROMPT, "\n".join(parts)


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n[... lab text truncated: {len(text) - limit} characters omitted ...]"


def combine_evidence(investigations_text: str, extracted_text: str) -> str:
    """Merge manually entered investigations with text extracted from report files.

    Manual entries come first so they survive truncation of long PDFs.
    """
    blocks = []
    if investigations_text.strip():
        blocks.append("MANUALLY ENTERED INVESTIGATIONS:\n" + investigations_text.strip()
                      + "\n" + FLAG_NOTE)
    if extracted_text.strip():
        blocks.append("TEXT EXTRACTED FROM ATTACHED REPORT FILES:\n" + extracted_text.strip())
    return "\n\n".join(blocks)


def build_step2_prompts(
    step1: dict[str, Any],
    extracted_lab_text: str,
    deeper_notes: str,
    image_count: int = 0,
    max_lab_chars: int = MAX_LAB_TEXT_CHARS,
) -> tuple[str, str]:
    """Return ``(system_prompt, user_prompt)`` for Step 2.

    Args:
        step1: Step 1 context with keys ``age``, ``sex``, ``symptoms``,
            ``exam_findings``, ``probable_diagnosis`` and ``ai_differential_response``.
        extracted_lab_text: Text extracted from attached lab reports.
        deeper_notes: Doctor's deeper diagnosis / follow-up notes.
        image_count: Number of report images attached to the request.
        max_lab_chars: Truncation limit for lab text.

    Raises:
        ValueError: If there is no Step 1 context or no new evidence at all.
    """
    if not any(str(step1.get(k) or "").strip()
               for k in ("symptoms", "exam_findings", "probable_diagnosis")):
        raise ValueError("Step 2 requires the Step 1 context — run Step 1 first")
    if not (extracted_lab_text.strip() or deeper_notes.strip() or image_count):
        raise ValueError("Step 2 needs at least one new piece of evidence: a report value, "
                         "an attached file or a clinical note")

    lab_block = _truncate(extracted_lab_text.strip(), max_lab_chars) or "None provided."
    parts = [
        "=== STEP 1 CONTEXT (PRIOR) ===",
        _demographics(step1.get("age"), str(step1.get("sex") or "")),
        "",
        "SYMPTOMS / HISTORY:",
        str(step1.get("symptoms") or "Not provided.").strip(),
        "",
        "EXAMINATION FINDINGS (incl. vitals):",
        str(step1.get("exam_findings") or "Not provided.").strip(),
        "",
        "DOCTOR'S INITIAL WORKING DIAGNOSIS:",
        str(step1.get("probable_diagnosis") or "None provided.").strip(),
        "",
        "STEP 1 AI DIFFERENTIAL (prior ranking):",
        str(step1.get("ai_differential_response") or "Not available.").strip(),
        "",
        "=== STEP 2 NEW EVIDENCE ===",
        "LAB / IMAGING / TEST REPORTS:",
        lab_block,
        "",
    ]
    if image_count:
        parts += [f"ATTACHED REPORT IMAGES: {image_count} (read them carefully).", ""]
    parts += [
        "DOCTOR'S DEEPER DIAGNOSIS / FOLLOW-UP NOTES:",
        deeper_notes.strip() or "None provided.",
    ]
    return STEP2_SYSTEM_PROMPT, "\n".join(parts)
