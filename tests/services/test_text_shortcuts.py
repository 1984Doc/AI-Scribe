"""Text shortcuts: the list, blanks and date, and importing an AutoHotkey script."""
import datetime as dt

from services import text_shortcuts as ts

AHK = r"""
::Side::
SendInput Side effects discussed
return

::Re-assess::
SendInput Re-assess if no improvement in
return

::btw::by the way

::UPSET::
SendInput You look really upset.{Enter}
SendInput Tell me about it.
return

::NOTE/::
FormatTime, currentDate,, MMMM d, yyyy
Gui, Add, Text,, This patient was assessed on %currentDate% and requires
Gui, Add, Edit, vTreatment ym
Gui, Add, Text,, due to
Gui, Add, Edit, vReason
Gui, Add, Button, gSubmit, OK
Gui, Show
return

Submit:
Gui, Submit
Gui, Destroy
SendInput This patient was assessed on %currentDate% and requires %Treatment% due to %Reason%. Thank you{!}
return
""".replace("improvement in\n", "improvement in \n")    # (a trailing space, as in the real script)

NOW = dt.datetime(2026, 12, 15, 14, 5)


def test_autohotkey_script_is_imported():
    items = {i["trigger"]: i["text"] for i in ts.parse_ahk(AHK)}
    assert items["Side"] == "Side effects discussed"
    assert items["Re-assess"] == "Re-assess if no improvement in "     # its trailing space kept
    assert items["btw"] == "by the way"
    assert items["UPSET"] == "You look really upset.\nTell me about it."
    assert items["NOTE/"] == ("This patient was assessed on {date} and requires {Treatment} due to {Reason}. "
                              "Thank you!")
    assert "Submit" not in items


def test_non_breaking_spaces_from_a_word_processor_become_spaces():
    items = ts.parse_ahk("::EXT::\nSendInput intact. No edema\nreturn\n")
    assert items == [{"trigger": "EXT", "text": "intact. No edema"}]


def test_blanks_and_date_are_filled_in():
    text = "Seen {date} at {time}; needs {Treatment} due to {Reason}, {Treatment}. Literal {{x}}"
    assert ts.fields(text) == ["Treatment", "Reason"]
    out = ts.expand(text, {"Treatment": "rest", "Reason": "strain"}, now=NOW)
    assert out == "Seen December 15, 2026 at 2:05 PM; needs rest due to strain, rest. Literal {x}"


def test_trigger_is_found_only_as_a_whole_word_in_exact_case():
    items = [{"trigger": "RESP", "text": "RESP - CTAB"}, {"trigger": "NOTE/", "text": "x"}]
    assert ts.trigger_before("Exam: RESP", items) == "RESP"
    assert ts.trigger_before("RESP", items) == "RESP"
    assert ts.trigger_before("resp", items) is None
    assert ts.trigger_before("XRESP", items) is None
    assert ts.trigger_before("see NOTE/", items) == "NOTE/"
    assert ts.trigger_before("RESP ", items) is None


def test_bad_entries_are_refused():
    assert ts.problem("") and ts.problem("two words") and ts.problem("x" * 41)
    assert ts.problem("NOTE/") == ""
    cleaned = ts.clean([{"trigger": "A", "text": "one"}, {"trigger": "A", "text": "two"},
                        {"trigger": "B", "text": ""}, {"trigger": "has space", "text": "x"}, "junk"])
    assert cleaned == [{"trigger": "A", "text": "one"}]


def test_saved_and_loaded(tmp_path):
    file_path = str(tmp_path / "text_shortcuts.json")
    assert ts.load(file_path) == []
    items = [{"trigger": "RESP", "text": "RESP - CTAB"}, {"trigger": "UPSET", "text": "a\nb"}]
    ts.save(items, file_path)
    assert ts.load(file_path) == items
    assert ts.revision(items) != ts.revision(items[:1])
