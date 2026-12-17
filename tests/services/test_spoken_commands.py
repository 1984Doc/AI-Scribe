"""Spoken punctuation and layout while dictating (services/spoken_commands.py and live dictation)."""

import time

import numpy as np
import pytest

from services import live_dictation as ld
from services.spoken_commands import apply, convert


@pytest.mark.parametrize("said,typed", [
    ("BP is high period the patient is tired period", "BP is high. The patient is tired."),
    ("Assessment colon stable angina semicolon continue aspirin", "Assessment: stable angina; continue aspirin"),
    ("Is she pregnant question mark", "Is she pregnant?"),
    ("Blood pressure 130 slash 80 comma heart rate 72", "Blood pressure 130/80, heart rate 72"),
    ("She said open quote I feel fine close quote period", 'She said "I feel fine".'),
    ("open bracket see attached close bracket", "(see attached)"),
    ("Plan next bullet metformin 500 mg twice daily next bullet follow up in 2 weeks",
     "Plan\n- Metformin 500 mg twice daily\n- Follow up in 2 weeks"),
    ("Cough new line fever new paragraph plan rest", "Cough\nFever\n\nPlan rest"),
    ("capitalize aspirin all caps copd", "Aspirin COPD"),
    ("well no space being", "wellbeing"),
    ("Follow the DASH diet dash low salt", "Follow the DASH diet - low salt"),
    ("Exclamation mark", "!"),
    ("semi-colon", ";"),
])
def test_commands_said(said, typed):
    assert apply(said, spoken_only=True) == typed


@pytest.mark.parametrize("said", [
    "Polyp in the sigmoid colon",
    "Colon cancer screening is due",
    "Her last menstrual period was in May",
    "A two week period of rest",
    "Period pain for three days",
    "Cap refill less than 2 seconds",
    "Next line of therapy is insulin",
    "No slash wounds",
])
def test_medical_words_stay_words(said):
    assert apply(said, spoken_only=True) == said


def test_literal_types_the_word():
    assert apply("type literal colon here", spoken_only=True) == "type colon here"


def test_automatic_punctuation_is_replaced_next_to_a_command():
    assert apply("BP is high. Period. The patient is tired.") == "BP is high. The patient is tired."
    assert apply("Cough, comma, fever.") == "Cough, fever."
    # The speech-to-text's own punctuation is kept elsewhere
    assert apply("Plan: rest, fluids.") == "Plan: rest, fluids."


def test_automatic_punctuation_at_the_end_is_held_back():
    assert convert("The patient has a cough.") == ("The patient has a cough", ".")
    assert convert("The patient has a cough.", spoken_only=True) == ("The patient has a cough", "")


def test_spoken_only_drops_the_speech_to_text_full_stops():
    assert apply("The patient has a cough. For three days.", spoken_only=True) == \
        "The patient has a cough for three days"
    # Decimals, times and abbreviations are not punctuation
    assert apply("Temperature 37.5. Dr. Smith saw her at 10:30 a.m. today.", spoken_only=True) == \
        "Temperature 37.5 Dr. Smith saw her at 10:30 a.m. today"
    assert apply("I think. I'm tired.", spoken_only=True) == "I think I'm tired"
    # Its question marks, commas and colons go too: only what is said is typed
    assert apply("Is she pregnant?", spoken_only=True) == "Is she pregnant"
    assert apply("Is she pregnant? Yes.", spoken_only=True) == "Is she pregnant yes"
    assert apply("She reports a cough, a fever and chills.", spoken_only=True) == \
        "She reports a cough a fever and chills"
    assert apply("Plan: rest; fluids!", spoken_only=True) == "Plan rest fluids"
    assert apply("Is she pregnant? Question mark.", spoken_only=True) == "Is she pregnant?"
    assert apply("Cough, comma, fever.", spoken_only=True) == "Cough, fever"


def test_period_after_a_number_of_days_is_a_command():
    assert apply("She has had it for three days period.", spoken_only=True) == "She has had it for three days."


# ---------------------------------------------------------------- across pauses
class Stream:
    """One stretch of loud audio per entry in ``said``, each followed by a pause."""

    def __init__(self, count, rate=16000):
        loud, quiet = np.full(int(1.4 * rate), 3000, np.int16), np.zeros(int(0.9 * rate), np.int16)
        self.data = np.concatenate([loud, quiet] * count).tobytes()
        self.pos = 0

    def read(self, n, exception_on_overflow=False):
        chunk = self.data[self.pos:self.pos + n * 2]
        self.pos += n * 2
        if not chunk:
            time.sleep(0.01)
        return chunk.ljust(n * 2, b"\x00")

    def stop_stream(self):
        pass

    def close(self):
        pass


def dictate(said, **kw):
    stream, queue = Stream(len(said)), list(said)
    d = ld.LiveDictation(lambda: (stream, None), lambda audio: queue.pop(0) if queue else "", **kw)
    d.start()
    deadline = time.time() + 15
    while stream.pos < len(stream.data) and time.time() < deadline:
        time.sleep(0.01)
    time.sleep(0.2)
    d.stop(wait=5)
    return d


def test_a_command_after_a_pause_replaces_the_automatic_full_stop():
    d = dictate(["Is the patient pregnant.", "Question mark.", "Yes."])
    assert d.text == "Is the patient pregnant? Yes."


def test_automatic_full_stop_is_typed_with_the_next_words():
    d = dictate(["The patient has a cough.", "She has a fever."])
    assert d.text == "The patient has a cough. She has a fever."
    assert [p for _, p in d.pieces()] == ["The patient has a cough", ". She has a fever", "."]


def test_a_bullet_said_by_itself():
    d = dictate(["Plan rest.", "Next bullet.", "Recheck blood pressure."], spoken_only=True)
    assert d.text == "Plan rest\n- Recheck blood pressure"


def test_a_question_mark_written_and_said_is_typed_once():
    d = dictate(["Is the patient pregnant?", "Question mark.", "She reports a cough."], spoken_only=True)
    assert d.text == "Is the patient pregnant? She reports a cough"


def test_spoken_only_across_pauses():
    d = dictate(["The patient has a cough.", "For three days.", "Period.", "Plan rest."], spoken_only=True)
    assert d.text == "The patient has a cough for three days. Plan rest"


def test_translation_keeps_pieces_as_said():
    d = dictate(["Hola.", "Period."], plain=True)
    assert [p for _, p in d.pieces()] == ["Hola.", "Period."]
