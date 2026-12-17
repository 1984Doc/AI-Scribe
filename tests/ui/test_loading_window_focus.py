"""The "Please wait" window must not appear over another program (the user's EMR).

This software is released under the AGPL-3.0 license.
"""
import pytest

tk = pytest.importorskip("tkinter")


@pytest.fixture
def root():
    try:
        root = tk.Tk()
    except tk.TclError as error:
        pytest.skip(f"Tk cannot open a display: {error}")
    from UI.Theme import Theme
    Theme.init(root)
    root.update()
    root.after(300, lambda: None)
    for _ in range(30):                     # let the desktop's own focus events for the new window pass
        root.update()
        root.after(10)
    yield root
    root.destroy()


def _open(root, monkeypatch, active):
    from UI.LoadingWindow import LoadingWindow
    monkeypatch.setattr(LoadingWindow, "_app_is_active", lambda self: active)
    window = LoadingWindow(root, "Generating Note.", "Generating Note. Please wait.")
    root.update()
    return window


def test_waits_out_of_sight_while_another_program_is_in_front(root, monkeypatch):
    other = []
    root.bind("<FocusIn>", lambda e: other.append(1), add="+")
    window = _open(root, monkeypatch, active=False)
    assert window.popup.state() == "withdrawn"
    assert root.grab_current() is None                  # FreeScribe is not blocked or raised

    root.event_generate("<FocusIn>")                    # the user comes back to FreeScribe
    root.update()
    assert window.popup.state() == "normal"
    assert not window.popup.attributes("-topmost")
    assert other                                        # the app's own focus handler still runs
    other.clear()
    root.event_generate("<FocusIn>")
    root.update()
    assert other and window.popup.state() == "normal"   # our handler is gone, theirs remains
    window.destroy()
    root.update()
    assert not window.popup.winfo_exists()


def test_closes_cleanly_without_ever_being_shown(root, monkeypatch):
    window = _open(root, monkeypatch, active=False)
    window.destroy()
    root.update()
    assert not window.popup.winfo_exists()
    root.event_generate("<FocusIn>")                    # nothing left to show
    root.update()


def test_shown_at_once_when_freescribe_is_in_front_but_not_above_other_programs(root, monkeypatch):
    window = _open(root, monkeypatch, active=True)
    assert window.popup.state() == "normal"
    assert not window.popup.attributes("-topmost")
    window.destroy()
    root.update()
