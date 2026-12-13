"""Built-in clinical vocabulary for autocomplete: symptoms by system and examination signs.

Typing a single letter in a history box ("h/o f") offers matching symptoms from
every system — fever, frontal headache, fearfulness, foul-smelling discharge … —
so the doctor can pick instead of typing. Entries are plain English terms as
commonly written in Indian OPD case sheets (including "giddiness", "loose
motions", "burning micturition"). No Tkinter imports; pure data + lookup.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SYMPTOMS_BY_SYSTEM: dict[str, tuple[str, ...]] = {
    "General": (
        "fever", "fever with chills", "fever with rigors", "high-grade fever", "low-grade fever",
        "intermittent fever", "continuous fever", "evening rise of temperature",
        "step-ladder fever", "fatigue", "generalised weakness", "malaise", "lethargy",
        "body ache", "myalgia", "loss of appetite", "weight loss", "weight gain",
        "night sweats", "excessive sweating", "chills", "rigors", "feeling cold",
        "heat intolerance", "cold intolerance", "excessive thirst", "dehydration",
        "failure to thrive", "swelling all over the body", "facial puffiness",
        "pallor noticed by family", "yellowish discolouration of eyes", "lymph node swelling",
        "neck swelling", "lump", "fainting", "excessive tiredness",
    ),
    "Cardiovascular": (
        "chest pain", "central chest pain", "left-sided chest pain", "retrosternal chest pain",
        "chest tightness", "chest heaviness", "chest discomfort on exertion",
        "chest pain radiating to left arm", "chest pain radiating to jaw",
        "chest pain radiating to back", "tearing chest pain", "palpitations",
        "fast heartbeat", "irregular heartbeat", "breathlessness on exertion",
        "orthopnoea", "paroxysmal nocturnal dyspnoea", "swelling of feet", "pedal oedema",
        "ankle swelling", "syncope", "presyncope", "fainting on exertion",
        "calf pain on walking", "claudication", "cold extremities", "bluish discolouration",
        "sweating with chest pain", "fatigue on exertion",
    ),
    "Respiratory": (
        "cough", "dry cough", "productive cough", "cough with expectoration",
        "cough with sputum", "yellow sputum", "green sputum", "blood-stained sputum",
        "haemoptysis", "rusty sputum", "foul-smelling sputum", "frothy sputum",
        "breathlessness", "breathlessness at rest", "shortness of breath", "wheezing",
        "noisy breathing", "stridor", "chest congestion", "pleuritic chest pain",
        "pain on deep breathing", "nocturnal cough", "chronic cough", "cough for 2 weeks",
        "running nose", "nasal blockage", "sneezing", "snoring", "hoarseness of voice",
        "fast breathing", "difficulty in breathing",
    ),
    "Gastrointestinal": (
        "abdominal pain", "upper abdominal pain", "epigastric pain", "periumbilical pain",
        "right upper abdominal pain", "right lower abdominal pain", "left lower abdominal pain",
        "lower abdominal pain", "colicky abdominal pain", "abdominal pain radiating to back",
        "abdominal distension", "bloating", "gas", "flatulence", "belching", "acidity",
        "heartburn", "sour eructation", "nausea", "vomiting", "vomiting after food",
        "projectile vomiting", "vomiting of blood", "haematemesis", "coffee-ground vomitus",
        "loose motions", "loose stools", "diarrhoea", "watery diarrhoea", "bloody diarrhoea",
        "mucus in stools", "blood in stools", "black tarry stools", "melaena",
        "constipation", "alternating constipation and diarrhoea", "straining at stool",
        "tenesmus", "pain during defecation", "bleeding per rectum", "mass per rectum",
        "difficulty in swallowing", "dysphagia", "painful swallowing", "odynophagia",
        "regurgitation", "loss of taste", "mouth ulcers", "bad breath", "jaundice",
        "yellow urine", "pale stools", "clay-coloured stools", "itching with jaundice",
        "abdominal lump", "fullness after small meals", "early satiety", "hiccups",
        "food poisoning", "worms in stool",
    ),
    "Genitourinary": (
        "burning micturition", "painful urination", "dysuria", "increased frequency of urine",
        "frequency of micturition", "urgency", "urge incontinence", "nocturia",
        "passing urine at night", "polyuria", "reduced urine output", "oliguria",
        "no urine output", "anuria", "blood in urine", "haematuria", "red urine",
        "cola-coloured urine", "frothy urine", "cloudy urine", "foul-smelling urine",
        "difficulty in passing urine", "poor urinary stream", "dribbling of urine",
        "incomplete voiding", "retention of urine", "urinary incontinence",
        "flank pain", "loin pain", "loin to groin pain", "renal colic",
        "scrotal pain", "scrotal swelling", "testicular pain", "penile discharge",
        "genital ulcer", "genital itching", "groin swelling", "erectile dysfunction",
    ),
    "Obstetric & Gynaecological": (
        "missed period", "amenorrhoea", "irregular periods", "heavy menstrual bleeding",
        "menorrhagia", "painful periods", "dysmenorrhoea", "scanty periods",
        "intermenstrual bleeding", "post-coital bleeding", "postmenopausal bleeding",
        "white discharge per vaginum", "foul-smelling vaginal discharge", "vaginal itching",
        "bleeding per vaginum", "spotting", "lower abdominal pain in pregnancy",
        "leaking per vaginum", "reduced fetal movements", "pain during intercourse",
        "infertility", "hot flushes", "breast lump", "breast pain", "nipple discharge",
        "morning sickness", "excessive vomiting in pregnancy", "pelvic pain",
        "something coming out per vaginum", "labour pains",
    ),
    "Central Nervous System": (
        "headache", "frontal headache", "occipital headache", "temporal headache",
        "one-sided headache", "throbbing headache", "worst headache of life",
        "sudden severe headache", "headache with vomiting", "early morning headache",
        "giddiness", "dizziness", "vertigo", "spinning sensation", "unsteadiness",
        "imbalance while walking", "loss of consciousness", "altered sensorium",
        "confusion", "drowsiness", "unresponsiveness", "seizures", "convulsions",
        "fits", "jerky movements of limbs", "tongue bite", "frothing from mouth",
        "weakness of one side of body", "weakness of limbs", "weakness of both legs",
        "facial deviation", "deviation of angle of mouth", "slurred speech",
        "difficulty in speaking", "loss of speech", "difficulty in walking",
        "numbness", "tingling", "pins and needles", "burning feet", "tremors",
        "involuntary movements", "memory loss", "forgetfulness", "neck stiffness",
        "photophobia", "double vision", "blurring of vision", "drooping of eyelids",
        "difficulty in swallowing liquids", "nasal regurgitation", "fainting attacks",
        "back pain radiating to leg", "loss of bladder control", "loss of bowel control",
    ),
    "Musculoskeletal": (
        "joint pain", "multiple joint pain", "knee pain", "hip pain", "shoulder pain",
        "elbow pain", "wrist pain", "ankle pain", "small joint pain of hands",
        "joint swelling", "joint stiffness", "morning stiffness", "low back pain",
        "back pain", "neck pain", "pain in heel", "muscle cramps", "muscle pain",
        "muscle weakness", "difficulty in getting up from squatting", "limp",
        "restricted movement", "swelling after injury", "pain after fall", "bone pain",
        "deformity", "calf pain", "leg pain", "foot pain",
    ),
    "Skin": (
        "rash", "itching", "itchy rash", "red spots", "petechiae", "bruising",
        "skin lesions", "blisters", "boils", "ulcer", "non-healing ulcer", "wound",
        "discharge from wound", "skin peeling", "dry skin", "hair loss",
        "white patches", "dark patches", "hives", "urticaria", "redness of skin",
        "swelling of skin", "insect bite", "dog bite", "snake bite", "burns",
        "nail changes", "fungal infection",
    ),
    "ENT, Eye & Dental": (
        "sore throat", "throat pain", "pain on swallowing", "ear pain", "ear discharge",
        "hearing loss", "ringing in ears", "tinnitus", "blocked ear", "nose bleed",
        "epistaxis", "loss of smell", "facial pain", "sinus pain", "toothache",
        "swelling of gums", "bleeding gums", "jaw pain", "difficulty opening mouth",
        "red eye", "eye pain", "watering of eyes", "itching in eyes", "eye discharge",
        "diminished vision", "sudden loss of vision", "floaters", "flashes of light",
        "coloured haloes", "swelling around eyes",
    ),
    "Endocrine & Metabolic": (
        "increased hunger", "increased urination", "unexplained weight loss",
        "slow healing wounds", "neck swelling (goitre)", "hair thinning",
        "excessive hair growth", "voice change", "puffiness of face", "constipation and lethargy",
        "tremors and palpitations", "low sugar symptoms", "sweating and shakiness",
    ),
    "Psychiatric": (
        "anxiety", "fearfulness", "panic attacks", "low mood", "sadness", "loss of interest",
        "sleeplessness", "insomnia", "excessive sleep", "irritability", "anger outbursts",
        "suicidal thoughts", "self-harm", "hallucinations", "hearing voices", "suspiciousness",
        "abnormal behaviour", "talking to self", "restlessness", "poor concentration",
        "alcohol withdrawal", "substance use", "excessive worry", "stress",
    ),
    "Haematological": (
        "easy bruising", "bleeding tendency", "prolonged bleeding after cut",
        "recurrent infections", "pallor and weakness", "breathlessness due to anaemia",
        "bone pain and fatigue", "swollen glands",
    ),
    "Exposure & Context": (
        "recent travel", "contact with similar illness", "family members with similar complaints",
        "outside food intake", "consumed street food", "exposure to rain water",
        "worked in fields", "animal contact", "recent surgery", "long journey",
        "on oral contraceptives", "post-partum", "recent vaccination", "drug intake",
        "poison consumption", "pesticide exposure", "alcohol intake", "tobacco chewing",
        "smoking", "trauma", "road traffic accident", "fall from height",
    ),
}

SIGNS_BY_SYSTEM: dict[str, tuple[str, ...]] = {
    "CVS": (
        "S1 S2 heard", "no murmur", "pansystolic murmur", "ejection systolic murmur",
        "mid-diastolic murmur", "early diastolic murmur", "S3 gallop", "S4",
        "muffled heart sounds", "pericardial rub", "raised JVP", "irregularly irregular pulse",
        "tachycardia", "bradycardia", "displaced apex beat", "pulse deficit",
        "radio-femoral delay", "weak peripheral pulses", "absent pedal pulses",
    ),
    "RS": (
        "bilateral air entry equal", "normal vesicular breath sounds", "reduced air entry",
        "bronchial breath sounds", "fine crepitations", "coarse crepitations",
        "bilateral basal crepitations", "wheeze", "rhonchi", "pleural rub",
        "dull note on percussion", "stony dull note", "hyper-resonant note",
        "tracheal deviation", "use of accessory muscles", "intercostal retractions",
        "decreased chest expansion",
    ),
    "Abdomen": (
        "soft", "non-tender", "tenderness", "epigastric tenderness",
        "right iliac fossa tenderness", "right hypochondrium tenderness", "guarding",
        "rigidity", "rebound tenderness", "Murphy's sign positive", "McBurney's point tenderness",
        "hepatomegaly", "splenomegaly", "hepatosplenomegaly", "free fluid", "shifting dullness",
        "ascites", "distension", "bowel sounds present", "bowel sounds absent",
        "sluggish bowel sounds", "renal angle tenderness", "palpable mass",
        "palpable bladder", "hernial orifices free",
    ),
    "CNS": (
        "conscious", "oriented", "GCS 15/15", "drowsy", "disoriented", "neck stiffness",
        "Kernig's sign positive", "Brudzinski's sign positive", "pupils equal and reacting",
        "pinpoint pupils", "dilated pupils", "facial palsy", "hemiparesis", "paraparesis",
        "power 5/5 all limbs", "hypotonia", "hypertonia", "brisk reflexes", "absent reflexes",
        "plantar flexor", "plantar extensor", "sensory deficit", "cerebellar signs",
        "nystagmus", "ataxia", "flapping tremor", "fasciculations", "ptosis",
    ),
    "Local / General": (
        "pallor", "icterus", "cyanosis", "clubbing", "pedal oedema", "lymphadenopathy",
        "dehydration", "dry tongue", "sunken eyes", "skin rash", "petechiae", "eschar",
        "cellulitis", "abscess", "ulcer with slough", "crepitus", "tenderness",
        "swelling", "warmth", "redness", "restricted range of movement", "deformity",
        "wound discharge", "goitre", "conjunctival suffusion",
    ),
}

SYMPTOM_FIELDS: frozenset[str] = frozenset({
    "chief_complaints", "past_history", "family_history", "step2_notes", "history_import",
})
SIGN_FIELDS: frozenset[str] = frozenset({"cvs", "rs", "abdomen", "cns", "local_exam"})

# Words that are too common to trigger a symptom popup on their own.
STOPWORDS: frozenset[str] = frozenset({
    "a", "an", "and", "as", "at", "by", "for", "from", "h/o", "c/o", "k/c/o", "o/e", "in",
    "is", "of", "on", "or", "the", "to", "with", "since", "x", "×", "no", "not", "has",
    "had", "was", "his", "her", "pt", "history", "complaints", "known", "case", "days",
    "day", "weeks", "week", "months", "month", "years", "year", "hours", "hrs",
})


@dataclass(frozen=True)
class Term:
    """One library entry: the text and the system it belongs to."""

    text: str
    system: str


def _flatten(library: dict[str, tuple[str, ...]]) -> tuple[Term, ...]:
    seen: set[str] = set()
    out: list[Term] = []
    for system, terms in library.items():
        for t in terms:
            if t.lower() not in seen:
                seen.add(t.lower())
                out.append(Term(t, system))
    return tuple(out)


SYMPTOM_TERMS: tuple[Term, ...] = _flatten(SYMPTOMS_BY_SYSTEM)
SIGN_TERMS: tuple[Term, ...] = _flatten(SIGNS_BY_SYSTEM)

_WORD = re.compile(r"[A-Za-z][A-Za-z'’/-]*$")


def library_for(fld: str) -> tuple[Term, ...]:
    """Return the vocabulary used for field ``fld`` (empty if none)."""
    if fld in SIGN_FIELDS:
        return SIGN_TERMS
    if fld in SYMPTOM_FIELDS:
        return SYMPTOM_TERMS
    return ()


def match_terms(text_before_cursor: str, terms: tuple[Term, ...],
                limit: int = 10) -> tuple[int, list[Term]]:
    """Find library terms completing the words just typed.

    Tries the last three, two, then one word(s) as a prefix ("frontal h" →
    "frontal headache"); single words also match any word inside a term
    ("f" → "fever", "frontal headache", "fearfulness"). Returns
    ``(chars_to_replace, terms)``; ``chars_to_replace`` is how many characters
    before the cursor the chosen term should replace.
    """
    text = text_before_cursor or ""
    if not terms or not _WORD.search(text):
        return 0, []
    seg_start = max(text.rfind(c) for c in "\n,;") + 1
    tokens = list(re.finditer(r"\S+", text[seg_start:]))
    if not tokens or not re.match(r"[A-Za-z]", tokens[-1].group()):
        return 0, []
    seg_len = len(text) - seg_start
    for n in (3, 2):
        if len(tokens) >= n:
            span = seg_len - tokens[-n].start()
            phrase = re.sub(r"\s+", " ", text[-span:]).lower()
            hits = [t for t in terms if t.text.lower().startswith(phrase)
                    and t.text.lower() != phrase]
            if hits:
                return span, hits[:limit]
    last = tokens[-1].group().lower()
    if last in STOPWORDS:
        return 0, []
    starts = [t for t in terms if t.text.lower().startswith(last) and t.text.lower() != last]
    inner = [t for t in terms if t not in starts and t.text.lower() != last
             and re.search(rf"\b{re.escape(last)}", t.text.lower())]
    return len(last), (_interleave(starts) + inner)[:limit]


def _interleave(terms: list[Term]) -> list[Term]:
    """Round-robin across systems so one letter shows a spread (fever, frontal headache …)."""
    groups: dict[str, list[Term]] = {}
    for term in terms:
        groups.setdefault(term.system, []).append(term)
    out: list[Term] = []
    while any(groups.values()):
        for system in list(groups):
            if groups[system]:
                out.append(groups[system].pop(0))
    return out


@dataclass(frozen=True)
class Suggestion:
    """An autocomplete choice: ``label`` is shown, ``text`` replaces ``replace`` chars."""

    label: str
    text: str
    replace: int


def merge_suggestions(text_before_cursor: str, fld: str, phrases: list[str],
                      fragment: str, limit: int = 12) -> list[Suggestion]:
    """Past phrases first (they are the doctor's own wording), then library terms."""
    out: list[Suggestion] = [Suggestion(p, p, len(fragment)) for p in phrases]
    seen = {p.lower() for p in phrases}
    n, terms = match_terms(text_before_cursor, library_for(fld), limit)
    for term in terms:
        if term.text.lower() not in seen and len(out) < limit:
            seen.add(term.text.lower())
            out.append(Suggestion(f"{term.text}   · {term.system}", term.text, n))
    return out[:limit]
