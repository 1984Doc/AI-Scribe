"""Drug names misheard while dictating are fixed before they are typed (services/drug_correction.py)."""

import pytest

from services.drug_correction import DrugFixer, english_words
from services.medical_vocab import DrugLexicon

# A small English list so the test does not depend on the computer's word list
ENGLISH = {"she", "takes", "met", "form", "in", "twice", "daily", "start", "continue", "a", "tor", "va", "he", "is",
           "on", "and", "the", "patient", "reports", "insulting", "comments", "at", "work", "increase", "dose", "of",
           "night", "exercise", "diet", "follow", "up", "next", "week", "chest", "pain", "pressure", "blood", "rest",
           "statin", "relieved", "by", "exertion", "inhaler", "prescribed", "was", "also", "taking", "reassured"}


@pytest.fixture(scope="module")
def fixer():
    return DrugFixer(DrugLexicon.load(), english=ENGLISH)


@pytest.mark.parametrize("said,typed", [
    ("She takes met form in 500 mg twice daily.", "She takes metformin 500 mg twice daily."),
    ("Met form in 500 mg.", "Metformin 500 mg."),
    ("Continue a tor va statin 40 mg.", "Continue atorvastatin 40 mg."),
    ("Start amlodapine 5 mg daily.", "Start amlodipine 5 mg daily."),
    ("She was prescribed salbutamal inhaler.", "She was prescribed salbutamol inhaler."),
    ("Taking levothyroxin and lisinipril.", "Taking levothyroxine and lisinopril."),
    ("Increase the dose of insalin at night.", "Increase the dose of insulin at night."),
    ("Start Lipator.", "Start Lipitor."),
    ("Taper pernisone, switch to canisartan.", "Taper prednisone, switch to candesartan."),
])
def test_misheard_drug_names_are_fixed(fixer, said, typed):
    assert fixer.fix(said) == typed


@pytest.mark.parametrize("said", [
    "Patient reports insulting comments at work.",          # an English word close to "insulin"
    "Chest pain on exertion, relieved by rest. Blood pressure 140 over 90.",
    "He is on Lipitor and metformin. Started on Ozempic.",   # already right
    "Mrs. Kowalczyk and Mr. Okonkwo were seen.",            # surnames
    "Check the COPD plan.",
])
def test_everything_else_is_left_as_said(fixer, said):
    assert fixer.fix(said) == said


def test_without_an_english_word_list_only_exact_joins_are_made():
    fixer = DrugFixer(DrugLexicon.load(), english=set())
    assert fixer.fix("met form in and amlodapine") == "metformin and amlodapine"


def test_system_word_list_is_read_when_there_is_one(tmp_path):
    import services.drug_correction as dc
    words = tmp_path / "words"
    words.write_text("Apple\nbanana\n")
    dc._english_cache = None
    try:
        assert english_words([str(words)]) == {"apple", "banana"}
    finally:
        dc._english_cache = None


def test_dictation_types_the_fixed_name(fixer):
    import time
    import numpy as np
    from services.live_dictation import LiveDictation

    class Stream:
        pos = 0
        data = np.concatenate([np.full(int(1.4 * 16000), 3000, np.int16), np.zeros(16000, np.int16)]).tobytes()

        def read(self, n, exception_on_overflow=False):
            chunk = self.data[self.pos:self.pos + n * 2]
            self.pos += n * 2
            if not chunk:
                time.sleep(0.01)
            return chunk.ljust(n * 2, b"\0")

        def stop_stream(self):
            pass

        def close(self):
            pass

    stream = Stream()
    d = LiveDictation(lambda: (stream, None), lambda audio: "She takes met form in daily.", correct=fixer.fix)
    d.start()
    while stream.pos < len(stream.data):
        time.sleep(0.02)
    time.sleep(0.2)
    d.stop(wait=5)
    assert d.text == "She takes metformin daily."


def test_other_languages_are_left_alone():
    fixer = DrugFixer(DrugLexicon.load(), english=ENGLISH | {"for", "pain", "with", "her", "today"})
    french = "Elle prend la metformine et amlodapine depuis trois semaines pour la tension."
    assert fixer.fix(french) == french
    assert fixer.fix("She takes amlodapine for pain.") == "She takes amlodipine for pain."


def test_visit_transcripts_get_the_same_fixes(monkeypatch):
    """client.transcribe_local runs the fixer on every stretch of a visit (checked without loading the app)."""
    import ast
    import pathlib
    source = pathlib.Path(__file__).resolve().parents[2] / "src" / "FreeScribe.client" / "client.py"
    tree = ast.parse(source.read_text())
    local = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "transcribe_local")
    returns = [n for n in ast.walk(local) if isinstance(n, ast.Return) and n.value is not None]
    assert any(isinstance(r.value, ast.Call) and getattr(r.value.func, "id", "") == "_fix_drugs_safely"
               for r in returns)
