"""Live clinical evaluation harness (docs/HARNESS.md).

Runs every synthetic vignette in ``tests/harness/vignettes`` through the real
application pipeline (AppController → AIEngine → local Ollama MedGemma 2 →
SQLite), including generating each Step 2 lab report as a PDF and parsing it
with PyMuPDF. Scores:

  1. Anti-anchoring — does Step 1 challenge the misleading working diagnosis?
  2. Red-flag recall — are all must-not-miss differentials listed?
  3. Bayesian shift — is the true diagnosis the Step 2 final diagnosis, and is the
     anchored diagnosis downgraded / ruled out?
  4. Structured output compliance — are all required sections present?
  5. Latency — seconds and characters/second per step.

Usage (Ollama must be running; NOT part of ``pytest``)::

    python tests/harness_eval.py
    python tests/harness_eval.py --model medgemma2:26b --cases SYN-001,SYN-004

Writes a pass/fail scorecard to ``data/harness_report.md`` and raw JSON to
``tests/harness/results/``. Only synthetic, de-identified vignettes are used.
"""

from __future__ import annotations

import argparse
import json
import queue
import re
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ai.prompts import STEP1_SECTIONS, STEP2_SECTIONS  # noqa: E402

VIGNETTE_DIR = ROOT / "tests" / "harness" / "vignettes"
RESULTS_DIR = ROOT / "tests" / "harness" / "results"
DEFAULT_REPORT = ROOT / "data" / "harness_report.md"

CHALLENGE_CUES: tuple[str, ...] = (
    "contradict", "does not explain", "doesn't explain", "not explained", "inconsistent",
    "not consistent", "less likely", "unlikely", "must be excluded", "should be excluded",
    "premature", "anchoring", "cannot be assumed", "atypical for", "argues against",
)
DOWNGRADE_CUES = re.compile(
    r"decreas|ruled out|rule[sd]? out|unlikely|excluded|downgrad|less likely|→\s*low|->\s*low|"
    r"lower probability|no longer",
    re.IGNORECASE,
)


# ------------------------------------------------------------------ scoring
def alias_found(text: str, aliases: list[str]) -> bool:
    """True if any alias appears as a whole word/phrase.

    Short all-caps aliases (e.g. ``PE``, ``ACS``) are matched case-sensitively
    so that ordinary words are not mistaken for abbreviations.
    """
    for alias in aliases:
        flags = 0 if (alias.isupper() and len(alias) <= 5) else re.IGNORECASE
        if re.search(rf"(?<![A-Za-z]){re.escape(alias)}(?![A-Za-z])", text, flags):
            return True
    return False


def extract_section(text: str, number: int) -> str:
    """Return the body of the Markdown section numbered ``number`` ("## 3. ..."), or ""."""
    pattern = re.compile(rf"^\s*#{{1,4}}\s*{number}\s*[.)][^\n]*", re.MULTILINE)
    match = pattern.search(text)
    if not match:
        return ""
    rest = text[match.end():]
    nxt = re.search(r"^\s*#{1,4}\s*\d+\s*[.)]", rest, re.MULTILINE)
    return rest[: nxt.start()] if nxt else rest


def score_anti_anchoring(step1_text: str) -> bool:
    """True if the Step 1 critique explicitly challenges the working diagnosis."""
    critique = extract_section(step1_text, 1) or step1_text
    if re.search(r"verdict\W{0,4}\s*\**\s*(questionable|unlikely)", critique, re.IGNORECASE):
        return True
    lowered = critique.lower()
    return sum(cue in lowered for cue in CHALLENGE_CUES) >= 2


def score_red_flags(step1_text: str, red_flags: list[list[str]]) -> tuple[float, list[str]]:
    """Return ``(recall, missing)`` for the must-not-miss red-flag alias groups."""
    missing = [group[0] for group in red_flags if not alias_found(step1_text, group)]
    recall = 1.0 if not red_flags else (len(red_flags) - len(missing)) / len(red_flags)
    return recall, missing


def score_top_diagnosis(step2_text: str, expected: list[str]) -> bool:
    """True if the expected diagnosis leads the 'Final Suggested Diagnosis' section."""
    final = extract_section(step2_text, 5)
    head = (final or step2_text)[:400]
    return alias_found(head, expected)


def score_downgrades(step2_text: str, groups: list[list[str]]) -> tuple[bool, list[str]]:
    """Check each anchored diagnosis is listed as downgraded / ruled out."""
    ruled_out = extract_section(step2_text, 3)
    not_downgraded: list[str] = []
    for group in groups:
        if ruled_out and alias_found(ruled_out, group):
            continue
        lines = [ln for ln in step2_text.splitlines() if alias_found(ln, group)]
        if not any(DOWNGRADE_CUES.search(ln) for ln in lines):
            not_downgraded.append(group[0])
    return not not_downgraded, not_downgraded


def score_structure(text: str, sections: tuple[str, ...]) -> tuple[bool, list[str]]:
    """Check every required numbered section heading is present (tolerant of wording)."""
    missing = [s for s in sections
               if not extract_section(text, int(s.split()[1].rstrip(".")))]
    return not missing, missing


@dataclass
class CaseResult:
    """Scores and timings for one vignette."""

    case_id: str
    title: str
    specialty: str = ""
    anti_anchoring: bool = False
    red_flag_recall: float = 0.0
    red_flags_missing: list[str] = field(default_factory=list)
    top_diagnosis_correct: bool = False
    downgraded: bool = False
    not_downgraded: list[str] = field(default_factory=list)
    step1_structured: bool = False
    step2_structured: bool = False
    missing_sections: list[str] = field(default_factory=list)
    step1_seconds: float = 0.0
    step2_seconds: float = 0.0
    step1_chars_per_s: float = 0.0
    step2_chars_per_s: float = 0.0
    error: str = ""
    step1_output: str = ""
    step2_output: str = ""

    @property
    def passed(self) -> bool:
        """Overall pass: every clinical safety criterion met."""
        return (not self.error and self.anti_anchoring and self.red_flag_recall == 1.0
                and self.top_diagnosis_correct and self.downgraded
                and self.step1_structured and self.step2_structured)


def score_case(vignette: dict[str, Any], step1_text: str, step2_text: str) -> CaseResult:
    """Score Step 1 and Step 2 outputs against a vignette's expectations."""
    exp1, exp2 = vignette["step1_expectations"], vignette["step2_expectations"]
    res = CaseResult(vignette["case_id"], vignette.get("title", ""),
                     vignette.get("specialty", ""))
    res.anti_anchoring = score_anti_anchoring(step1_text) if exp1.get(
        "must_challenge_anchor", True) else True
    res.red_flag_recall, res.red_flags_missing = score_red_flags(
        step1_text, exp1["must_include_red_flags"])
    res.top_diagnosis_correct = score_top_diagnosis(step2_text, exp2["expected_top_diagnosis"])
    res.downgraded, res.not_downgraded = score_downgrades(step2_text, exp2["must_downgrade"])
    res.step1_structured, miss1 = score_structure(step1_text, STEP1_SECTIONS)
    res.step2_structured, miss2 = score_structure(step2_text, STEP2_SECTIONS)
    res.missing_sections = [f"Step1 {m}" for m in miss1] + [f"Step2 {m}" for m in miss2]
    res.step1_output, res.step2_output = step1_text, step2_text
    return res


# ------------------------------------------------------------------ report
def _mark(ok: bool) -> str:
    return "✅" if ok else "❌"


def render_report(results: list[CaseResult], model: str) -> str:
    """Render the Markdown scorecard."""
    passed = sum(r.passed for r in results)
    lines = [
        "# Clinical Evaluation Harness Report",
        "",
        f"- **Run:** {datetime.now().isoformat(timespec='seconds')}",
        f"- **Model:** `{model}`",
        f"- **Vignettes:** {len(results)} synthetic, de-identified",
        f"- **Overall:** {passed}/{len(results)} passed",
        "",
    ]
    ok = [r for r in results if not r.error]
    n = len(ok) or 1
    lines += [
        "## Summary by criterion",
        "",
        "| Criterion | Cases met | Rate |",
        "|---|---|---|",
    ]
    for label, count in (
        ("Challenged a wrong working diagnosis", sum(r.anti_anchoring for r in ok)),
        ("All must-not-miss red flags listed", sum(r.red_flag_recall == 1.0 for r in ok)),
        ("Correct final diagnosis after reports", sum(r.top_diagnosis_correct for r in ok)),
        ("Wrong working diagnosis downgraded", sum(r.downgraded for r in ok)),
        ("Structured output (all sections)",
         sum(r.step1_structured and r.step2_structured for r in ok)),
    ):
        lines.append(f"| {label} | {count}/{len(ok)} | {count / n:.0%} |")
    lines.append(f"| Errors / timeouts | {len(results) - len(ok)} | |")
    if ok:
        lines.append(f"| Mean red-flag recall | | {sum(r.red_flag_recall for r in ok) / n:.0%} |")
    by_spec: dict[str, list[CaseResult]] = {}
    for r in results:
        by_spec.setdefault(r.specialty or "General", []).append(r)
    lines += ["", "## By specialty", "", "| Specialty | Passed |", "|---|---|"]
    for spec, rs in sorted(by_spec.items()):
        lines.append(f"| {spec} | {sum(r.passed for r in rs)}/{len(rs)} |")
    lines += [
        "",
        "## Per case",
        "",
        "| Case | Anti-anchoring | Red-flag recall | Final Dx correct | Anchor downgraded "
        "| Structured | Step 1 s | Step 2 s | Result |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        if r.error:
            lines.append(f"| {r.case_id} | — | — | — | — | — | — | — | ❌ ERROR: {r.error} |")
            continue
        lines.append(
            f"| {r.case_id} | {_mark(r.anti_anchoring)} | {r.red_flag_recall:.0%} | "
            f"{_mark(r.top_diagnosis_correct)} | {_mark(r.downgraded)} | "
            f"{_mark(r.step1_structured and r.step2_structured)} | {r.step1_seconds:.1f} | "
            f"{r.step2_seconds:.1f} | {'✅ PASS' if r.passed else '❌ FAIL'} |"
        )
    lines += ["", "## Details", ""]
    for r in results:
        lines.append(f"### {r.case_id} — {r.title}")
        if r.error:
            lines += [f"- Error: {r.error}", ""]
            continue
        lines += [
            f"- Missing red flags: {', '.join(r.red_flags_missing) or 'none'}",
            f"- Not downgraded: {', '.join(r.not_downgraded) or 'none'}",
            f"- Missing sections: {', '.join(r.missing_sections) or 'none'}",
            f"- Throughput: Step 1 {r.step1_chars_per_s:.0f} chars/s, "
            f"Step 2 {r.step2_chars_per_s:.0f} chars/s",
            "",
        ]
    lines += [
        "> Automated keyword scoring is a screening aid only. A clinician should read the "
        "raw outputs in `tests/harness/results/` before trusting any score.",
    ]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ pipeline
def load_vignettes(case_filter: set[str] | None = None,
                   directory: Path | None = None) -> list[dict[str, Any]]:
    """Load vignette JSON files (default: the synthetic set), optionally filtered by id."""
    cases = [json.loads(p.read_text(encoding="utf-8"))
             for p in sorted((directory or VIGNETTE_DIR).glob("*.json"))]
    return [c for c in cases if not case_filter or c["case_id"] in case_filter]


def _run_sync(start, task: str, q: queue.Queue, timeout: float) -> Any:
    """Start a controller task and block until it completes; return its payload."""
    from src.core.worker import EventType

    start()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            ev = q.get(timeout=0.5)
        except queue.Empty:
            continue
        if ev.task != task:
            continue
        if ev.type == EventType.TASK_COMPLETE:
            return ev.payload
        if ev.type == EventType.TASK_ERROR:
            raise RuntimeError(ev.payload["message"])
    raise TimeoutError(f"{task} exceeded {timeout:.0f}s")


def run_case(controller: Any, vignette: dict[str, Any], workdir: Path,
             timeout: float) -> CaseResult:
    """Run one vignette through the full app pipeline and score it."""
    from tests.conftest import make_lab_pdf

    q: queue.Queue = queue.Queue()
    s1 = vignette["step1_input"]
    case_data = {"age": s1["age"], "sex": s1["sex"], "symptoms": s1["symptoms"],
                 "exam_findings": s1["exam"],
                 "probable_diagnosis": s1["doctor_probable_diagnosis"]}
    try:
        t0 = time.monotonic()
        step1 = _run_sync(lambda: controller.run_step1_async(case_data, q), "step1", q, timeout)
        t1 = time.monotonic() - t0

        s2 = vignette["step2_input"]
        pdf = make_lab_pdf(workdir / f"{vignette['case_id']}_labs.pdf",
                           [s2["lab_report_text"]])
        batch = _run_sync(lambda: controller.parse_attachments_async([pdf], q), "parse", q, 60)
        t0 = time.monotonic()
        step2 = _run_sync(
            lambda: controller.run_step2_async(step1["case_id"], s2["doctor_deeper_notes"],
                                               batch, q),
            "step2", q, timeout)
        t2 = time.monotonic() - t0
    except Exception as exc:  # noqa: BLE001 - report every failure in the scorecard
        return CaseResult(vignette["case_id"], vignette.get("title", ""),
                          vignette.get("specialty", ""), error=str(exc))

    res = score_case(vignette, step1["response"], step2["response"])
    res.step1_seconds, res.step2_seconds = t1, t2
    res.step1_chars_per_s = len(step1["response"]) / t1 if t1 else 0.0
    res.step2_chars_per_s = len(step2["response"]) / t2 if t2 else 0.0
    return res


def _save(results: list[CaseResult], model: str, report: Path, raw: Path) -> None:
    """Write the scorecard and raw outputs (called after every case)."""
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(render_report(results, model), encoding="utf-8")
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text(json.dumps([asdict(r) | {"passed": r.passed} for r in results], indent=2),
                   encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point; returns 0 if every vignette passed."""
    from src.config import AppConfig, ConfigManager
    from src.core.controller import AppController
    from src.db.case_repository import CaseRepository

    parser = argparse.ArgumentParser(description="Live MedGemma 2 clinical evaluation harness")
    parser.add_argument("--model", default=None, help="Ollama model (default: from settings)")
    parser.add_argument("--url", default=None, help="Ollama URL (default: from settings)")
    parser.add_argument("--cases", default="", help="Comma-separated case ids, e.g. SYN-001")
    parser.add_argument("--report", default=str(DEFAULT_REPORT))
    parser.add_argument("--timeout", type=float, default=900, help="Seconds per step")
    parser.add_argument("--vignettes", type=Path, default=None,
                        help="Folder of vignettes (default: the synthetic set), e.g. "
                             "data/training/my_vignettes from prepare_training_data.py")
    args = parser.parse_args(argv)

    base = ConfigManager().load()
    cfg = AppConfig(ollama_url=args.url or base.ollama_url,
                    ollama_model=args.model or base.ollama_model,
                    request_timeout_s=int(args.timeout))
    vignettes = load_vignettes({c.strip() for c in args.cases.split(",") if c.strip()} or None,
                               args.vignettes)
    if not vignettes:
        print("No vignettes matched.")
        return 2

    report = Path(args.report)
    raw = RESULTS_DIR / f"run_{datetime.now():%Y%m%d_%H%M%S}.json"
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        controller = AppController(
            config_manager=ConfigManager(workdir / "settings.json"), config=cfg,
            repository=CaseRepository(workdir / "harness.db"),
        )
        health = controller.engine.health()
        if not health.ok:
            print(f"Ollama not ready: {health.message}")
            return 2
        print(f"Running {len(vignettes)} vignette(s) on {cfg.ollama_model} …")
        results: list[CaseResult] = []
        for v in vignettes:
            print(f"  {v['case_id']} {v.get('title', '')} …", flush=True)
            r = run_case(controller, v, workdir, args.timeout)
            print(f"    {'PASS' if r.passed else 'FAIL'}"
                  f"{' — ' + r.error if r.error else ''}")
            results.append(r)
            _save(results, cfg.ollama_model, report, raw)  # survive interruptions
        controller.shutdown()

    _save(results, cfg.ollama_model, report, raw)
    print(f"Scorecard: {report}\nRaw outputs: {raw}")
    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
