"""Complaint-based "can't-miss" checklist injected into the Step 1 prompt.

Small local models list the dangerous alternatives they happen to think of; a
fixed checklist per presenting complaint (standard emergency-medicine teaching,
adapted to Indian practice: krait bite, falciparum malaria, organophosphates)
makes Step 1 work through them systematically. The checklist never asserts a
diagnosis: the model must say, for each item, whether the case features keep it
open or make it unlikely. Pure functions, no I/O.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_ITEMS = 18


@dataclass(frozen=True)
class DangerRule:
    """Trigger words (regex fragments, whole-word start) and the dangers they open."""

    complaint: str
    triggers: tuple[str, ...]
    dangers: tuple[str, ...]


RULES: tuple[DangerRule, ...] = (
    DangerRule("Chest pain", ("chest pain", "chest tight", "chest heav", "retrosternal",
                              "chest discomfort"),
               ("Acute coronary syndrome", "Aortic dissection", "Pulmonary embolism",
                "Tension pneumothorax", "Cardiac tamponade", "Oesophageal rupture")),
    DangerRule("Breathlessness", ("breathless", "dyspn", "shortness of breath", "sob\\b",
                                  "difficulty in breathing", "tachypn",
                                  "spo[2₂][^\\d\\n]{0,4}([0-8]?\\d|9[0-3])(?![\\d.])",
                                  "spo[2₂][^\\n,;]{0,12}\\[low\\]", "hypox", "desaturat"),
               ("Pulmonary embolism", "Pneumothorax", "Acute heart failure / pulmonary oedema",
                "Acute coronary syndrome", "Severe asthma / anaphylaxis",
                "Foreign body aspiration (children)", "Respiratory muscle failure")),
    DangerRule("Severe or sudden headache", ("headache", "thunderclap", "worst headache"),
               ("Subarachnoid haemorrhage", "Cerebral venous sinus thrombosis",
                "Bacterial meningitis / encephalitis", "Intracerebral haemorrhage",
                "Acute angle-closure glaucoma", "Pre-eclampsia / eclampsia (if pregnant or "
                "post-partum)", "Hypertensive emergency", "Carbon monoxide poisoning")),
    DangerRule("Eye pain / red eye / visual loss", ("eye pain", "red eye", "blurr", "halo",
                                                    "visual loss", "loss of vision",
                                                    "diminished vision"),
               ("Acute angle-closure glaucoma", "Subarachnoid haemorrhage",
                "Giant cell arteritis (age > 50)", "Orbital cellulitis", "Retinal detachment")),
    DangerRule("Weakness / ptosis / double vision / swallowing difficulty",
               ("ptosis", "drooping", "diplopia", "double vision", "dysphagia",
                "difficulty in swallowing", "slurred", "weakness of", "paralys", "paresis",
                "descending weakness", "cannot lift", "nasal regurgitation"),
               ("Neurotoxic snake bite (krait: night-time bite while sleeping on the floor, "
                "often no visible fang marks)", "Stroke / brainstem stroke",
                "Guillain-Barré syndrome", "Myasthenic crisis", "Botulism",
                "Organophosphate poisoning", "Respiratory failure from neuromuscular weakness",
                "Hypokalaemic paralysis")),
    DangerRule("Altered sensorium / seizure / collapse", ("confus", "drows", "unconscious",
                                                          "altered sensorium", "seizure",
                                                          "convuls", "fits", "syncope",
                                                          "collapse", "faint", "gcs"),
               ("Hypoglycaemia", "Meningitis / encephalitis", "Stroke / intracranial bleed",
                "Poisoning / overdose", "Cerebral malaria", "Sepsis",
                "Arrhythmia (if syncope)")),
    DangerRule("Abdominal / flank / back pain",
               ("abdominal pain", "abdomen pain", "pain (in )?(the )?abdomen", "abd pain",
                "abdominal (discomfort|distension)", "pain abd", "epigastric", "flank pain",
                "loin", "renal colic", "back pain", "periumbilical", "iliac fossa",
                "hypochondri", "colic"),
               ("Ruptured / leaking abdominal aortic aneurysm (age > 50, hypotension)",
                "Mesenteric ischaemia (pain out of proportion to signs, AF)",
                "Perforated viscus", "Acute pancreatitis", "Bowel obstruction / strangulation",
                "Ectopic pregnancy (women of child-bearing age)", "Aortic dissection",
                "Inferior myocardial infarction (epigastric pain)",
                "Diabetic ketoacidosis")),
    DangerRule("GI bleeding", ("haematemesis", "hematemesis", "melaena", "melena",
                               "vomiting of blood", "blood in vomit", "black stool",
                               "black tarry", "coffee", "bleeding per rectum",
                               "blood in stool"),
               ("Hypovolaemic / haemorrhagic shock", "Variceal bleeding",
                "Perforated peptic ulcer", "Aorto-enteric fistula (after aortic surgery)")),
    DangerRule("Pregnancy or post-partum", ("pregnan", "gestation", "trimester", "antenatal",
                                            "post-partum", "postpartum", "weeks of amenorr",
                                            "\\bg\\dp\\d", "primigravida", "multigravida",
                                            "missed periods?", "amenorrh",
                                            "weeks? since (the )?lmp", "periods? (is |are )?late"),
               ("Pre-eclampsia / eclampsia / HELLP", "Placental abruption",
                "Ectopic pregnancy", "Postpartum haemorrhage", "Peripartum cardiomyopathy",
                "Cerebral venous sinus thrombosis", "Pulmonary embolism")),
    DangerRule("Scrotal / groin pain", ("scrot", "testi", "testes", "groin", "inguinal"),
               ("Testicular torsion", "Incarcerated / strangulated inguinal hernia",
                "Fournier's gangrene", "Torsion of testicular appendage")),
    DangerRule("Limb pain / swelling / cold limb",
               ("(leg|limb|arm|calf|thigh|foot)s? (pain|swell)", "calf",
                "pain in (the )?((left|right) )?(leg|limb|arm|calf|thigh|foot)",
                "swelling of (the )?((left|right) )?(leg|limb|arm|calf|foot)",
                "(cold|pale|numb|pulseless|blue|mottled) (leg|limb|arm|foot)",
                "(leg|limb|arm|foot)s? (feels? |is |are )?(cold|pale|numb|mottled)",
                "pulseless", "absent (\\w+ )*pulses?", "pulses? absent"),
               ("Acute limb ischaemia", "Compartment syndrome", "Deep vein thrombosis with PE",
                "Necrotising fasciitis", "Septic arthritis")),
    DangerRule("Fever", ("fever", "febrile", "pyrexia", "chills", "rigor"),
               ("Sepsis / septic shock", "Falciparum / severe malaria",
                "Dengue with warning signs / shock", "Bacterial meningitis",
                "Leptospirosis / scrub typhus", "Enteric fever with perforation")),
    DangerRule("Vomiting / diarrhoea", ("vomit", "loose stool", "loose motion", "diarrh"),
               ("Diabetic ketoacidosis", "Severe dehydration / shock", "Adrenal crisis",
                "Bowel obstruction", "Raised intracranial pressure", "Myocardial infarction",
                "Poisoning (organophosphate, paracetamol)")),
    DangerRule("Sore throat / neck swelling", ("sore throat", "throat pain", "stridor",
                                               "drool", "neck swelling", "trismus"),
               ("Epiglottitis", "Peritonsillar / retropharyngeal abscess",
                "Ludwig's angina", "Diphtheria")),
    DangerRule("Rash with illness", ("rash", "petechi", "purpur", "blister"),
               ("Meningococcal sepsis", "Dengue haemorrhagic fever",
                "Stevens-Johnson syndrome / TEN", "Necrotising fasciitis")),
    DangerRule("Poisoning / bite / overdose",
               ("poison", "overdose", "ingest", "pesticide", "tablets", "bitten", "fang",
                "(snake|krait|cobra|viper|dog|insect|scorpion|animal|cat|monkey|rat|bee|wasp)s?"
                " ?(bite|sting)",
                "stung"),
               ("Organophosphate poisoning", "Paracetamol overdose (delayed liver failure)",
                "Snake envenomation", "Scorpion sting (autonomic storm, pulmonary oedema)",
                "Methanol poisoning")),
)


# "no", "denies" … up to three words before a complaint, with no punctuation in between
# ("no chest pain or breathlessness"). A comma ends the negation: in "no fever, cough"
# only fever is negated. When in doubt the complaint counts (a false alarm is safer).
_NEGATION = re.compile(r"(?<![a-z])(no|denies|denied|without|nil|not|negative for)"
                       r"( +[a-z/']+){0,3} +$")


def _matches(text: str, trigger: str) -> bool:
    """True if ``trigger`` occurs in ``text`` at least once without being negated."""
    for m in re.finditer(rf"(?<![a-z]){trigger}", text):
        if not _NEGATION.search(text[max(0, m.start() - 60):m.start()]):
            return True
    return False


def build_checklist(case_text: str) -> list[tuple[str, list[str]]]:
    """Return ``[(complaint, dangers)]`` for complaints found in ``case_text``.

    Negated complaints ("no chest pain") do not count. Dangers already listed under an
    earlier complaint are not repeated; the total is capped at :data:`MAX_ITEMS`, shared
    round-robin so every matched complaint keeps its most important dangers.
    """
    text = (case_text or "").lower()
    seen: set[str] = set()
    groups: list[tuple[str, list[str]]] = []
    for rule in RULES:
        if not any(_matches(text, t) for t in rule.triggers):
            continue
        fresh = [d for d in rule.dangers if d.lower() not in seen]
        if fresh:
            seen.update(d.lower() for d in fresh)
            groups.append((rule.complaint, fresh))
    # Share the places fairly: every complaint's 1st danger, then every 2nd, … so a
    # patient with many complaints never loses a whole complaint (e.g. fever → sepsis).
    keep = [0] * len(groups)
    budget, depth = MAX_ITEMS, 0
    while budget > 0 and any(depth < len(ds) for _c, ds in groups):
        for i, (_c, ds) in enumerate(groups):
            if depth < len(ds) and budget > 0:
                keep[i] += 1
                budget -= 1
        depth += 1
    return [(c, ds[:n]) for (c, ds), n in zip(groups, keep, strict=True) if n]


def render_checklist(case_text: str) -> str:
    """Render the checklist block for the Step 1 user prompt ('' if nothing matched)."""
    groups = build_checklist(case_text)
    if not groups:
        return ""
    lines = ["CAN'T-MISS CHECKLIST for this presentation (standard emergency teaching, not a "
             "diagnosis). In section 3, go through EVERY item: list each one that the case "
             "features do NOT clearly exclude, with the feature that keeps it open; you may "
             "skip an item only if a specific finding makes it very unlikely."]
    for complaint, dangers in groups:
        lines.append(f"- {complaint}: " + "; ".join(dangers))
    return "\n".join(lines)
