"""Complaint-based can't-miss checklist in the Step 1 prompt (synthetic text only)."""

from __future__ import annotations

from src.ai.danger_checklist import MAX_ITEMS, RULES, build_checklist, render_checklist
from src.ai.prompts import STEP1_SYSTEM_PROMPT, Step1Input, build_step1_prompts


def complaints(text: str) -> list[str]:
    return [c for c, _ in build_checklist(text)]


def dangers(text: str) -> str:
    return " | ".join(d for _c, ds in build_checklist(text) for d in ds)


def test_common_presentations_open_the_right_dangers() -> None:
    assert "Aortic dissection" in dangers("central chest pain radiating to back")
    assert "Cerebral venous sinus thrombosis" in dangers("Sudden severe HEADACHE, vomiting")
    assert "Placental abruption" in dangers("G2P1 at 32 weeks gestation with headache")
    assert "Testicular torsion" in dangers("pain in the left testis since morning")
    assert "Compartment syndrome" in dangers("pain in the right leg, leg feels cold")
    assert "krait" in dangers("woke with ptosis and difficulty in swallowing").lower()
    assert "Mesenteric ischaemia" in dangers("pain in abdomen x 1 day, AF")
    assert "Hypovolaemic / haemorrhagic shock" in dangers("H/O haematemesis and melaena")


def test_no_false_triggers_on_normal_findings_or_empty_text() -> None:
    assert complaints("abdomen soft, non-tender; bowel sounds present") == []
    assert build_checklist("") == [] and render_checklist("") == ""
    assert complaints("protesting about the wait") == []  # 'testi' inside a word
    assert complaints("no complaints") == []


def test_no_duplicates_and_capped() -> None:
    everything = " ".join(t.replace("\\b", "") for r in RULES for t in r.triggers[:1])
    items = [d for _c, ds in build_checklist(everything) for d in ds]
    assert len(items) == len(set(items)) <= MAX_ITEMS


def test_checklist_reaches_step1_prompt_and_section_3_uses_it() -> None:
    system, user = build_step1_prompts(Step1Input(
        age=60, sex="Male", symptoms="Chest pain for 1 hour", exam_findings="Sweating",
        probable_diagnosis="Gastritis"))
    assert "CAN'T-MISS CHECKLIST" in user and "Aortic dissection" in user
    assert user.index("CAN'T-MISS") < user.index("Gastritis")
    assert "THREE TO SIX" in STEP1_SYSTEM_PROMPT and "CHECKLIST" in STEP1_SYSTEM_PROMPT
    _s, plain = build_step1_prompts(Step1Input(age=30, sex="Female",
                                               symptoms="Itchy scalp for a month"))
    assert "CAN'T-MISS" not in plain


# ------------------------------------------------------------ clinical-review fixes


def test_every_trigger_pattern_compiles() -> None:
    import re

    for rule in RULES:
        for trigger in rule.triggers:
            re.compile(trigger)


def test_fair_allocation_never_drops_a_whole_complaint() -> None:
    groups = dict(build_checklist("chest pain, breathlessness, sudden headache, fever with "
                                  "chills, vomiting, rash, pain in abdomen, H/O melaena"))
    assert sum(len(d) for d in groups.values()) <= MAX_ITEMS
    for complaint in ("Chest pain", "Fever", "GI bleeding", "Rash with illness"):
        assert groups.get(complaint), complaint
    assert groups["Fever"][0] == "Sepsis / septic shock"  # most important kept first
    assert groups["Chest pain"][0] == "Acute coronary syndrome"


def test_low_oxygen_from_the_case_sheet_opens_breathing_dangers() -> None:
    from src.core.case_sheet import CaseSheet

    text = CaseSheet(chief_complaints="Tiredness", vitals={"spo2": "75"}).to_prompt_text()
    assert "Pulmonary embolism" in dangers(text)
    for low in ("SpO2 91%", "spo2: 88", "SpO₂ 60 %", "desaturating on air"):
        assert "Breathlessness" in complaints(low), low
    for normal in ("SpO2 98 %", "SpO2 100%", "SpO₂ 96 %"):
        assert "Breathlessness" not in complaints(normal), normal


def test_negated_complaints_do_not_count_but_commas_end_negation() -> None:
    assert complaints("No chest pain or breathlessness. Denies any headache") == []
    assert complaints("no fever, cough and chest pain") == ["Chest pain"]
    assert complaints("headache, no vomiting") == ["Severe or sudden headache"]
    assert "Fever" in complaints("fever not relieved by paracetamol")


def test_narrowed_pregnancy_and_bite_triggers() -> None:
    assert complaints("LMP 2 weeks ago, regular cycles") == []
    assert "Pregnancy or post-partum" in complaints("6 weeks since LMP, spotting")
    assert "Pregnancy or post-partum" in complaints("missed period, lower abdominal pain")
    assert "Poisoning / bite / overdose" not in complaints("tongue bite during the fit")
    for bite in ("krait bite at night", "bitten by a dog", "scorpion sting on foot"):
        assert "Poisoning / bite / overdose" in complaints(bite), bite
