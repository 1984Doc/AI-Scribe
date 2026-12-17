"""Details of an AI-written note that the visit does not contain (services/note_support.py)."""

import pytest

from services.medical_vocab import DrugLexicon
from services.note_support import describe, find_unsupported, source_numbers

VISIT = ("Doctor: What brings you in today? Patient: I have had chest pain for three days. It comes on when I "
         "climb the stairs. Doctor: Do you take any medications? Patient: I take metformin 500 milligrams for my "
         "diabetes. Doctor: Your blood pressure today is one hundred and forty over ninety, temperature thirty "
         "seven point two. I will order an ECG and some blood work, and see you again next week.")


@pytest.fixture(scope="module")
def lexicon():
    return DrugLexicon.load()


def flagged(note, lexicon=None, sources=(VISIT,), extra=()):
    return [text for _s, _e, text, _why in find_unsupported(note, sources, lexicon, extra)]


def test_numbers_said_in_words_count():
    numbers = source_numbers(VISIT)
    assert {"3", "500", "140", "90", "37.2"} <= numbers
    assert "40" not in numbers and "2" not in numbers     # only the whole of "one hundred and forty"
    assert {"120", "80", "145"} <= source_numbers("BP one twenty over eighty, weight one forty five")


def test_invented_numbers_are_flagged():
    note = "Chest pain for 3 days. BP 140/90, HR 88, temp 37.2. Metformin 500 mg. SpO2 97%."
    assert flagged(note) == ["HR", "88", "97%"]          # heart rate was never mentioned


def test_units_are_flagged_with_the_number():
    assert flagged("Follow up in 2 weeks. Atorvastatin 40 mg daily.") == ["2 weeks", "40 mg"]


def test_list_numbers_and_names_with_digits_are_not_numbers():
    note = "1. Chest pain for 3 days.\n2. Check B12 and vitamin D3.\n3) Metformin 500 mg."
    assert flagged(note) == []


def test_drugs_not_mentioned_are_flagged(lexicon):
    note = "Continue metformin. Start atorvastatin and lisinopril."
    assert flagged(note, lexicon) == ["atorvastatin", "lisinopril"]


def test_a_drug_misheard_in_the_transcript_counts_as_said(lexicon):
    visit = VISIT.replace("metformin", "met form in")
    assert flagged("Continue metformin.", lexicon, sources=(visit,)) == []
    visit = VISIT.replace("metformin", "metforman")
    assert flagged("Continue metformin.", lexicon, sources=(visit,)) == []


def test_tests_and_conditions_not_mentioned_are_flagged(lexicon):
    note = "Plan: ECG, BMP and CBC. CT chest. HTN, DM."
    assert flagged(note, lexicon) == ["BMP", "CBC", "CT", "HTN"]


def test_abbreviations_said_in_words_are_not_flagged():
    note = "S: chest pain. O: BP and temperature taken. A/P: ECG, PRN follow up, F/U next week."
    assert flagged(note) == []


def test_short_letters_inside_words_are_not_a_match():
    # "ct" is inside "doctor" in the visit: CT was still never mentioned
    assert flagged("CT chest.") == ["CT"]


def test_context_counts_as_a_source(lexicon):
    context = "Medications: lisinopril 10 mg daily. Allergies: none."
    assert flagged("Continue lisinopril 10 mg.", lexicon, sources=(VISIT, context)) == []


def test_extra_known_details_are_not_flagged():
    assert flagged("Seen on 2026-12-13 by Dr. Lee, 905-555-0100.",
                   extra=["2026-12-13", "Dr. Lee 905-555-0100"]) == []


def test_nothing_is_flagged_without_a_transcript():
    assert flagged("Metformin 500 mg, BP 150/95.", sources=("",)) == []
    assert flagged("Metformin 500 mg.", sources=("Cough.",)) == []


def test_description():
    flag = find_unsupported("Pulse 88.", [VISIT])[0]
    assert describe(flag) == "The number “88” is not in the transcript or Context"
