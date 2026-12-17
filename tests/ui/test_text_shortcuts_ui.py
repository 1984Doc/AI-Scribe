"""Text shortcuts expand in FreeScribe's text boxes, and Tools > Text shortcuts edits the list."""
import pytest

tk = pytest.importorskip("tkinter")

from services import text_shortcuts  # noqa: E402

ITEMS = [
    {"trigger": "RESP", "text": "RESP - CTAB"},
    {"trigger": "PSY", "text": "Gen - NAD\nMood - ?"},
    {"trigger": "Re-assess", "text": "Re-assess if no improvement in "},
    {"trigger": "NOTE/", "text": "Assessed on {date}, requires {Treatment} due to {Reason}."},
]


@pytest.fixture
def root(monkeypatch):
    try:
        root = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"Tk cannot open a display: {error}")
    from UI.Theme import Theme
    from UI import TextShortcuts
    Theme.init(root)
    monkeypatch.setattr(text_shortcuts, "_cache", [dict(i) for i in ITEMS])
    monkeypatch.setattr(TextShortcuts, "enabled", True)
    yield root
    root.destroy()


def _area(root):
    from UI.Widgets.Controls import TextArea
    area = TextArea(root)
    area.pack()
    root.update()
    return area


def _type(root, area, text, key):
    area.text.insert("insert", text)
    area.text.edit_separator()                 # as between real key presses
    area.text.focus_force()
    root.update()
    area.text.event_generate(f"<KeyPress-{key}>", keysym=key)
    root.update()


def test_trigger_then_space_expands(root):
    area = _area(root)
    _type(root, area, "Exam: RESP", "space")
    assert area.get_text() == "Exam: RESP - CTAB "
    area.text.edit_undo()                       # one undo brings the trigger back
    assert area.get_text() == "Exam: RESP"


def test_multi_line_text_and_enter(root):
    area = _area(root)
    _type(root, area, "PSY", "Return")
    assert area.get_text() == "Gen - NAD\nMood - ?\n"


def test_text_ending_in_a_space_gets_no_second_one(root):
    area = _area(root)
    _type(root, area, "Re-assess", "space")
    assert area.get_text() == "Re-assess if no improvement in "


def test_other_case_or_part_of_a_word_is_left_alone(root):
    area = _area(root)
    _type(root, area, "resp", "space")
    _type(root, area, "XRESP", "space")
    assert area.get_text() == "resp XRESP "    # only the key's own space was typed


def test_read_only_box_is_left_alone(root):
    area = _area(root)
    area.text.insert("1.0", "RESP")
    area._readonly = True
    area.text.mark_set("insert", "end")
    area.text.event_generate("<KeyPress-space>", keysym="space")
    root.update()
    assert area.get_text() == "RESP"


def test_blanks_are_asked_for_then_typed(root, monkeypatch):
    from UI import TextShortcuts
    opened = []
    real = TextShortcuts.BlanksDialog

    def capture(*args, **kwargs):
        dialog = real(*args, **kwargs)
        opened.append(dialog)
        return dialog

    monkeypatch.setattr(TextShortcuts, "BlanksDialog", capture)
    area = _area(root)
    _type(root, area, "Plan: NOTE/", "space")
    assert opened and area.get_text() == "Plan: NOTE/"       # nothing typed until it is filled in
    dialog = opened[0]
    dialog.entries["Treatment"].insert(0, "light duties")
    dialog.entries["Reason"].insert(0, "back strain")
    dialog.ok()
    root.update()
    expected = text_shortcuts.expand(ITEMS[3]["text"], {"Treatment": "light duties", "Reason": "back strain"})
    assert area.get_text() == "Plan: " + expected + " "


def test_cancelled_blanks_leave_the_trigger(root, monkeypatch):
    from UI import TextShortcuts
    opened = []
    real = TextShortcuts.BlanksDialog
    monkeypatch.setattr(TextShortcuts, "BlanksDialog", lambda *a, **k: opened.append(real(*a, **k)) or opened[-1])
    area = _area(root)
    _type(root, area, "NOTE/", "space")
    opened[0].cancel()
    root.update()
    assert area.get_text() == "NOTE/ "


def test_editor_imports_edits_and_saves(root, tmp_path):
    from UI.TextShortcuts import TextShortcutsWindow
    script = tmp_path / "Fastkey.ahk"
    script.write_text("::CVS::\nSendInput CVS - S1, S2, RRR, no MRG\nreturn\n::RESP::\nSendInput RESP - clear\nreturn\n",
                      encoding="utf-8")
    saved = []
    window = TextShortcutsWindow(root, load=lambda: [dict(ITEMS[0])], save=lambda items: saved.append(items) or items)
    assert window.import_ahk(str(script)) == 2                # CVS added, RESP updated
    assert [i["trigger"] for i in window.items] == ["RESP", "CVS"]
    assert window.items[0]["text"] == "RESP - clear"

    window.new()
    window.trigger.insert(0, "two words")
    window.text.insert("1.0", "x")
    window._edited()
    assert window.problems() and not window.save()            # a space in a shortcut is refused
    window.trigger.delete(0, "end")
    window.trigger.insert(0, "ABD")
    window._edited()
    assert window.save()
    assert [i["trigger"] for i in saved[-1]] == ["RESP", "CVS", "ABD"]
    window.delete()
    assert [i["trigger"] for i in window.items] == ["RESP", "CVS"]
    window.window.destroy()


@pytest.mark.parametrize("system, state, expands", [
    ("win32", 0x0008, True),       # Num Lock on (Windows): still typing
    ("win32", 0x20000, False),     # Alt held (Windows)
    ("x11", 0x0010, True),         # Num Lock on (Linux)
    ("x11", 0x0008, False),        # Alt held (Linux)
    ("aqua", 0x0010, False),       # Option held (Mac)
    ("aqua", 0x0002, True),        # Caps Lock
])
def test_modifier_keys_by_system(root, monkeypatch, system, state, expands):
    from types import SimpleNamespace
    from UI import TextShortcuts
    area = _area(root)
    area.text.insert("insert", "RESP")
    monkeypatch.setattr(TextShortcuts, "_modifiers", lambda widget: TextShortcuts._MODIFIERS[system])
    result = TextShortcuts.on_key(area.text, SimpleNamespace(keysym="space", state=state, char=" "))
    assert (result == "break") == expands
    assert area.get_text().startswith("RESP - CTAB") == expands
