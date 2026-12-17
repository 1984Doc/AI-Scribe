"""
note_support.py

Finds details in an AI-written note that the visit does not support: numbers
(doses, vital signs, dates, durations), drug names, and abbreviations for tests
and conditions that appear nowhere in the transcript or the session's Context.
They are underlined in the note so the clinician can check them; nothing is
changed. No AI is used: a small model can add a test that was never ordered or
a dose that was never said, and this catches that without asking it again.

This software is released under the AGPL-3.0 license.
"""

from __future__ import annotations

import re
from typing import Iterable, List, Optional, Set, Tuple

# Fewer words than this in the transcript and Context together: nothing to check against
MIN_SOURCE_WORDS = 15

# ------------------------------------------------------------------ numbers said as words
_UNITS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split())}
_TENS = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if i >= 2}
_SCALES = {"hundred": 100, "thousand": 1000}
_NUMBER_WORD = re.compile(r"\b(?:" + "|".join(list(_UNITS) + list(_TENS) + list(_SCALES) + ["and", "point", "a"])
                          + r")(?:[\s-]+(?:" + "|".join(list(_UNITS) + list(_TENS) + list(_SCALES) + ["and", "point"])
                          + r"))*\b", re.IGNORECASE)
_EXTRA_WORDS = {"once": "1", "twice": "2", "half": "0.5", "dozen": "12", "single": "1", "double": "2", "triple": "3"}


def _words_value(words: List[str]) -> Optional[str]:
    """'one hundred and thirty' -> '130'; 'thirty seven point five' -> '37.5' (None when not a number)."""
    words = [w for w in words if w != "and"]
    if not words or words == ["a"]:
        return None
    if words[0] == "a":
        words = ["one"] + words[1:]
    decimals = ""
    if "point" in words:
        at = words.index("point")
        tail = words[at + 1:]
        if not tail or any(w not in _UNITS or _UNITS[w] > 9 for w in tail):
            return None
        decimals = "." + "".join(str(_UNITS[w]) for w in tail)
        words = words[:at]
    total, current = 0, 0
    for w in words:
        if w in _UNITS:
            current += _UNITS[w]
        elif w in _TENS:
            current += _TENS[w]
        elif w == "hundred":
            current = max(current, 1) * 100
        elif w == "thousand":
            total += max(current, 1) * 1000
            current = 0
        else:
            return None
    return str(total + current) + decimals


def _number_key(text: str) -> str:
    """One spelling per number: '1,000' -> '1000', '0.50' -> '0.5', '.5' -> '0.5'."""
    text = text.replace(",", "")
    try:
        value = float(text)
    except ValueError:
        return text
    return str(int(value)) if value == int(value) else repr(value)


def source_numbers(text: str) -> Set[str]:
    """Every number in ``text``, in figures or in words."""
    found = {_number_key(m.group(0)) for m in re.finditer(r"\d+(?:[.,]\d+)*|\.\d+", text)}
    lowered = text.lower()
    for m in _NUMBER_WORD.finditer(lowered):
        words = re.split(r"[\s-]+", m.group(0))
        value = _words_value(words)
        if value is not None:
            found.add(_number_key(value))
        plain = [w for w in words if w != "and"]
        # "one twenty over eighty", "one forty five": the hundreds left unsaid
        if len(plain) >= 2 and plain[0] in _UNITS and 1 <= _UNITS[plain[0]] <= 9 and plain[1] in _TENS:
            rest = _words_value(plain[1:])
            if rest is not None and "." not in rest:
                found.add(str(_UNITS[plain[0]] * 100 + int(rest)))
    for word, value in _EXTRA_WORDS.items():
        if re.search(r"\b" + word + r"\b", lowered):
            found.add(value)
    return found


# ------------------------------------------------------------------ abbreviations
# Never flagged: note headings, how and when a drug is taken, and the like
ALWAYS_OK = {
    "S", "O", "A", "P", "SOAP", "HPI", "ROS", "PMH", "PSH", "FH", "SH", "PE", "CC", "ID", "DDX", "MSE", "A/P",
    "PRN", "BID", "TID", "QID", "QD", "OD", "QHS", "HS", "PO", "IV", "IM", "SC", "SL", "OTC", "NA", "N/A",
    "MG", "MCG", "ML", "KG", "CM", "MM", "MMHG", "BPM", "IU", "AM", "PM", "DR", "MD", "NP", "RN", "PA",
    "OK", "USA", "US", "UK", "I", "II", "III", "IV", "AND", "OR", "THE", "NOT", "NO", "YES", "ER", "ED", "ICU",
    "F/U", "FU", "RTC", "PLAN", "NOTE", "SOB", "NAD", "WNL", "LMP", "BMI", "EMR", "PHI",
}
# An abbreviation counts as said when any of these is in the transcript or Context
SAID_AS = {
    "BP": ["blood pressure", "pressure", "bp", "hypertension"],
    "HR": ["heart rate", "pulse", "hr"],
    "RR": ["respiratory rate", "breathing rate", "breaths"],
    "SPO2": ["oxygen", "sats", "saturation", "o2"],
    "O2": ["oxygen", "sats", "saturation"],
    "T": ["temperature", "temp", "fever"],
    "ECG": ["ecg", "ekg", "electrocardiogram", "heart tracing", "cardiogram"],
    "EKG": ["ecg", "ekg", "electrocardiogram", "heart tracing", "cardiogram"],
    "CBC": ["cbc", "blood count"],
    "BMP": ["bmp", "metabolic panel"],
    "CMP": ["cmp", "metabolic panel"],
    "TSH": ["tsh", "thyroid"],
    "CT": ["ct", "cat scan", "cat-scan"],
    "MRI": ["mri"],
    "CXR": ["chest x-ray", "chest xray", "cxr"],
    "XR": ["x-ray", "xray"],
    "UA": ["urinalysis", "urine test", "urine sample", "ua"],
    "UTI": ["urinary tract infection", "bladder infection", "uti"],
    "URTI": ["upper respiratory", "cold", "urti"],
    "COPD": ["copd", "emphysema", "chronic bronchitis"],
    "CHF": ["heart failure", "chf"],
    "HF": ["heart failure"],
    "HTN": ["hypertension", "high blood pressure", "htn"],
    "DM": ["diabetes", "diabetic"],
    "T2DM": ["diabetes", "diabetic"],
    "T1DM": ["diabetes", "diabetic"],
    "GERD": ["reflux", "heartburn", "gerd"],
    "OA": ["osteoarthritis", "arthritis"],
    "RA": ["rheumatoid"],
    "MI": ["heart attack", "myocardial infarction"],
    "CAD": ["coronary", "heart disease"],
    "AF": ["atrial fibrillation", "a-fib", "afib", "a fib"],
    "AFIB": ["atrial fibrillation", "a-fib", "afib", "a fib"],
    "DVT": ["dvt", "blood clot", "clot"],
    "CKD": ["kidney"],
    "AKI": ["kidney"],
    "MSK": ["muscle", "muscular", "musculoskeletal", "strain", "sprain"],
    "LBP": ["back pain", "low back"],
    "ROM": ["range of motion", "move", "movement"],
    "PT": ["physio", "physical therapy", "physiotherapy"],
    "OT": ["occupational therapy"],
    "NSAID": ["nsaid", "anti-inflammator", "ibuprofen", "naproxen", "advil", "aleve", "motrin"],
    "NSAIDS": ["nsaid", "anti-inflammator", "ibuprofen", "naproxen", "advil", "aleve", "motrin"],
    "SSRI": ["ssri", "antidepressant"],
    "PPI": ["ppi", "omeprazole", "pantoprazole", "esomeprazole", "lansoprazole", "rabeprazole"],
    "ADHD": ["adhd", "attention"],
    "PTSD": ["ptsd", "trauma"],
    "GAD": ["anxiety"],
    "MDD": ["depression", "depressed"],
    "STI": ["sti", "std", "sexually transmitted"],
    "HIV": ["hiv"],
    "INR": ["inr", "warfarin", "coumadin"],
    "A1C": ["a1c", "sugar", "glucose"],
    "HBA1C": ["a1c", "sugar", "glucose"],
    "LFT": ["liver"],
    "LFTS": ["liver"],
    "PSA": ["psa", "prostate"],
}

_ABBREVIATION = re.compile(r"(?<![A-Za-z0-9])([A-Z][A-Z0-9]{1,5}s?)(?![A-Za-z0-9])")
# A number that is not part of a name ("B12", "HbA1c", "COVID-19", "SpO2")
_NUMBER = re.compile(r"(?<![A-Za-z0-9.])(?<![A-Za-z]-)(\d+(?:[.,]\d+)*|\.\d+)")
_UNIT_AFTER = re.compile(r"\s?%|\s?(?:mg|mcg|g|kg|lbs?|ml|mL|L|units?|IU|%|mmHg|bpm|cm|mm|°C|°F|C|F|"
                         r"days?|weeks?|months?|years?|hours?|minutes?|hrs?|mins?|times?|tabs?|tablets?|puffs?)\b")
_LIST_MARKER = re.compile(r"(?m)^[ \t]*(\d+)[.)][ \t]")


Flag = Tuple[int, int, str, str]     # (start, end, text, why)


def find_unsupported(note: str, sources: Iterable[str], lexicon=None, extra: Iterable[str] = ()) -> List[Flag]:
    """
    The details in ``note`` not found in ``sources`` (transcript, Context): numbers, drug names and
    abbreviations for tests and conditions. ``extra`` is text whose details are known to be right without
    being in the visit (today's date, the clinician's own name and address). ``lexicon`` is a DrugLexicon.
    """
    sources = [s for s in sources if s and s.strip()]
    said = "\n".join(sources)
    if len(said.split()) < MIN_SOURCE_WORDS or not note.strip():
        return []
    known = said + "\n" + "\n".join(e for e in extra if e)
    lowered = known.lower()
    squashed = re.sub(r"[\s\-]+", "", lowered)
    numbers = source_numbers(known)
    flags: List[Flag] = []
    list_markers = {m.start(1) for m in _LIST_MARKER.finditer(note)}

    # Numbers
    for m in _NUMBER.finditer(note):
        if m.start() in list_markers:
            continue
        if _number_key(m.group(1)) in numbers:
            continue
        unit = _UNIT_AFTER.match(note, m.end())
        end = unit.end() if unit else m.end()
        flags.append((m.start(), end, note[m.start():end], "number"))

    # Drug names
    if lexicon is not None:
        heard_words = None
        for name in lexicon.find_in_text(note):
            key = name.lower()
            if re.search(r"\b" + re.escape(key) + r"\b", lowered) or re.sub(r"[\s\-]+", "", key) in squashed:
                continue
            if heard_words is None:     # misheard drug names in the transcript count as said
                heard_words = set()
                for word in set(re.findall(r"[A-Za-z][A-Za-z\-]{3,}", known)):
                    for option in lexicon.suggestions(word):
                        heard_words.add(option.lower())
            if key in heard_words:
                continue
            for m in re.finditer(r"\b" + re.escape(name) + r"\b", note, re.IGNORECASE):
                flags.append((m.start(), m.end(), m.group(0), "drug"))

    # Abbreviations for tests and conditions
    for m in _ABBREVIATION.finditer(note):
        word = m.group(1)
        key = word.upper().rstrip("S") if word.endswith("s") and word[:-1].isupper() else word.upper()
        if key in ALWAYS_OK or word.upper() in ALWAYS_OK or not re.search(r"[A-Z]{2}", key):
            continue
        # A heading such as "PLAN:" or a word in capitals for emphasis is not an abbreviation
        if len(key) >= 4 and key.isalpha() and key.lower() in _COMMON_WORDS:
            continue
        if re.search(r"\b" + re.escape(key.lower()) + r"s?\b", lowered):
            continue
        if any(re.search(r"\b" + re.escape(phrase), lowered) for phrase in SAID_AS.get(key, ())):
            continue
        if lexicon is not None and key.lower() in getattr(lexicon, "display", {}):
            continue                     # a drug name in capitals: checked above
        flags.append((m.start(), m.end(), word, "abbreviation"))

    flags.sort()
    # Overlaps (a number inside a flagged phrase): keep the first
    kept: List[Flag] = []
    for flag in flags:
        if kept and flag[0] < kept[-1][1]:
            continue
        kept.append(flag)
    return kept


_COMMON_WORDS = {
    "plan", "note", "none", "past", "history", "exam", "vitals", "assessment", "subjective", "objective",
    "follow", "review", "today", "patient", "advice", "notes", "summary", "impression", "medications", "allergies",
    "social", "family", "general", "chief", "complaint", "referral", "reason", "dear", "signed", "with", "from",
    "only", "also", "must", "will", "then", "when", "urgent", "stat", "high", "normal", "pain", "left", "right",
}


def describe(flag: Flag) -> str:
    """What the clinician is told about a flagged detail."""
    _start, _end, text, why = flag
    what = {"number": "The number ", "drug": "The drug "}.get(why, "")
    return f"{what}“{text}” is not in the transcript or Context"
