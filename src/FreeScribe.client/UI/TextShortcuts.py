"""
TextShortcuts.py

Text shortcuts in FreeScribe's own text boxes (services/text_shortcuts.py has the list):

- :func:`attach` makes a text box expand a trigger when space or Enter is pressed after it;
- :class:`BlanksDialog` asks for a shortcut's blanks (such as {Treatment}) before its text is typed;
- :class:`TextShortcutsWindow` is Tools > Text shortcuts: add, change, delete and import shortcuts.

This software is released under the AGPL-3.0 license.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog
from typing import Callable, Dict, List, Optional

import UI.Helpers
from services import text_shortcuts
from UI.Theme import Theme, Palette
from UI.Widgets.Controls import Button
from utils.log_config import logger

# Set by the app when it starts (tests and other windows leave text boxes alone)
enabled = False

_KEYS = {"space": " ", "Return": "\n", "KP_Enter": "\n"}
# Keys held with Space / Enter that mean "not typing": the bits differ by windowing system. On Windows
# Mod1 (0x0008) is Num Lock being on, not Alt, so it must not count there.
_MODIFIERS = {
    "x11": 0x0004 | 0x0008 | 0x0040 | 0x0080,     # Control, Alt (Mod1), Super (Mod4), Mod5
    "win32": 0x0004 | 0x20000,                    # Control, Alt
    "aqua": 0x0004 | 0x0008 | 0x0010,             # Control, Command (Mod1), Option (Mod2)
}


def _modifiers(widget) -> int:
    try:
        return _MODIFIERS.get(str(widget.tk.call("tk", "windowingsystem")), _MODIFIERS["x11"])
    except tk.TclError:
        return _MODIFIERS["x11"]


def attach(text: tk.Text, readonly: Callable[[], bool] = lambda: False) -> None:
    """Expand text shortcuts typed in ``text``."""
    for sequence in ("<KeyPress-space>", "<KeyPress-Return>", "<KeyPress-KP_Enter>"):
        text.bind(sequence, lambda event, w=text: on_key(w, event, readonly), add="+")


def on_key(text: tk.Text, event, readonly: Callable[[], bool] = lambda: False):
    """Replace the trigger before the cursor with its text. Returns "break" when it did."""
    if not enabled or (getattr(event, "state", 0) or 0) & _modifiers(text):
        return None
    try:
        if readonly() or str(text.cget("state")) == "disabled" or text.tag_ranges("sel"):
            return None
        trigger = text_shortcuts.trigger_before(text.get("insert linestart", "insert"))
        if not trigger:
            return None
        body = text_shortcuts.by_trigger()[trigger]
        typed = _KEYS.get(event.keysym, "")
        text.mark_set("fs_shortcut_start", f"insert-{len(trigger)}c")
        text.mark_gravity("fs_shortcut_start", "left")
        text.mark_set("fs_shortcut_end", "insert")
        text.mark_gravity("fs_shortcut_end", "right")
        blanks = text_shortcuts.fields(body)
        if not blanks:
            _put(text, text_shortcuts.expand(body), typed)
            return "break"

        def done(answers):
            if answers is None:        # cancelled: the trigger stays, with the key that was pressed
                text.insert("fs_shortcut_end", typed)
                text.mark_set("insert", "fs_shortcut_end")
            else:
                _put(text, text_shortcuts.expand(body, answers), typed)
            text.focus_set()

        BlanksDialog(text.winfo_toplevel(), trigger, body, blanks, done)
        return "break"
    except (tk.TclError, KeyError) as e:
        logger.warning(f"Text shortcut not expanded: {e}")
        return None


def _put(text: tk.Text, value: str, typed: str) -> None:
    # A shortcut whose text already ends in a space or line break doesn't get another
    if typed and value and value[-1].isspace() and typed in (" ", "\n"):
        typed = ""
    # One undo step (Tk's automatic steps would merge it with the typing before)
    automatic = text.cget("autoseparators")
    text.configure(autoseparators=False)
    try:
        text.edit_separator()
        text.delete("fs_shortcut_start", "fs_shortcut_end")
        text.insert("fs_shortcut_start", value + typed)
        text.edit_separator()
    finally:
        text.configure(autoseparators=automatic)
    text.mark_set("insert", "fs_shortcut_end")
    text.see("insert")


# -------------------------------------------------------------------------------- the blanks
class BlanksDialog:
    """Asks for each blank of a shortcut; calls ``done(answers)``, or ``done(None)`` when cancelled."""

    def __init__(self, parent, trigger: str, body: str, blanks: List[str], done: Callable[[Optional[Dict[str, str]]], None]):
        self.done = done
        self.blanks = blanks
        self.body = body
        self.answered = False
        self.window = tk.Toplevel(parent)
        self.window.title(f"Fill in {trigger}")
        self.window.configure(bg=Palette.BG)
        UI.Helpers.set_window_icon(self.window)
        self.window.transient(parent)
        self.window.resizable(False, False)
        self.window.protocol("WM_DELETE_WINDOW", self.cancel)
        pad = Theme.px(20)
        frame = tk.Frame(self.window, bg=Palette.BG)
        frame.pack(fill="both", expand=True, padx=pad, pady=(Theme.px(16), Theme.px(8)))
        self.preview = tk.Label(frame, bg=Palette.SURFACE, fg=Palette.TEXT, font=Theme.font("base"), justify="left",
                                anchor="w", wraplength=Theme.px(440), padx=Theme.px(10), pady=Theme.px(8))
        self.preview.pack(fill="x", pady=(0, Theme.px(12)))
        self.entries: Dict[str, tk.Entry] = {}
        for name in blanks:
            tk.Label(frame, text=name, bg=Palette.BG, fg=Palette.TEXT, font=Theme.font("small", "semibold"),
                     anchor="w").pack(fill="x")
            entry = tk.Entry(frame, font=Theme.font("base"), relief="flat", bg=Palette.SURFACE, fg=Palette.TEXT,
                             insertbackground=Palette.TEXT, highlightthickness=1, highlightcolor=Palette.PRIMARY,
                             highlightbackground=Palette.BORDER)
            entry.pack(fill="x", pady=(Theme.px(2), Theme.px(10)), ipady=Theme.px(4))
            entry.bind("<KeyRelease>", lambda e: self._refresh())
            entry.bind("<Return>", self._next)
            self.entries[name] = entry
        footer = tk.Frame(self.window, bg=Palette.BG)
        footer.pack(fill="x", padx=pad, pady=(0, Theme.px(16)))
        Button(footer, text="Insert", variant="primary", command=self.ok).pack(side="right")
        Button(footer, text="Cancel", variant="neutral", command=self.cancel).pack(side="right", padx=(0, Theme.px(8)))
        self.window.bind("<Escape>", lambda e: self.cancel())
        self._refresh()
        parent.update_idletasks()
        w, h = self.window.winfo_reqwidth(), self.window.winfo_reqheight()
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - w) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - h) // 3)
        self.window.geometry(f"+{x}+{y}")
        self.entries[blanks[0]].focus_set()

    def answers(self) -> Dict[str, str]:
        return {name: entry.get().strip() for name, entry in self.entries.items()}

    def _refresh(self):
        shown = {name: value or f"[{name}]" for name, value in self.answers().items()}
        self.preview.configure(text=text_shortcuts.expand(self.body, shown))

    def _next(self, event=None):
        names = list(self.entries)
        current = next((n for n, e in self.entries.items() if e is self.window.focus_get()), names[-1])
        index = names.index(current)
        if index + 1 < len(names):
            self.entries[names[index + 1]].focus_set()
        else:
            self.ok()
        return "break"

    def ok(self):
        self._finish(self.answers())

    def cancel(self):
        self._finish(None)

    def _finish(self, answers):
        if self.answered:
            return
        self.answered = True
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        self.done(answers)


# ------------------------------------------------------------------------------ the editor
HELP = ("Type a shortcut exactly as saved, then a space or Enter, and it is replaced by its text. This works in "
        "FreeScribe and, through the Chrome extension, in OSCAR. In the text, {date} is today's date, and a name "
        "in braces such as {Reason} is a blank: a small window asks for it first.")


class TextShortcutsWindow:
    """
    :param parent: the main window
    :param on_save: called with the list after it was saved
    """

    def __init__(self, parent, on_save: Callable[[List[dict]], None] = lambda items: None,
                 load: Callable[[], List[dict]] = text_shortcuts.current,
                 save: Callable[[List[dict]], List[dict]] = text_shortcuts.save):
        self.parent = parent
        self.on_save = on_save
        self._save = save
        self.items = [dict(item) for item in load()]
        self.selected: Optional[int] = None
        self.dirty = False

        self.window = tk.Toplevel(parent)
        self.window.title("Text shortcuts")
        self.window.configure(bg=Palette.BG)
        UI.Helpers.set_window_icon(self.window)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.minsize(Theme.px(720), Theme.px(460))
        self._build()
        self._fill_list()
        if self.items:
            self._select(0)
        else:
            self._show_editor(False)
        parent.update_idletasks()
        w, h = Theme.px(820), Theme.px(560)
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - w) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - h) // 3)
        self.window.geometry(f"{w}x{h}+{x}+{y}")

    # ------------------------------------------------------------------ layout
    def _build(self):
        pad = Theme.px(22)
        head = tk.Frame(self.window, bg=Palette.BG)
        head.pack(fill="x", padx=pad, pady=(Theme.px(18), Theme.px(10)))
        tk.Label(head, text="Text shortcuts", bg=Palette.BG, fg=Palette.TEXT, font=Theme.font("large", "semibold"),
                 anchor="w").pack(fill="x")
        tk.Label(head, text=HELP, bg=Palette.BG, fg=Palette.TEXT_MUTED, font=Theme.font("small"), justify="left",
                 anchor="w", wraplength=Theme.px(770)).pack(fill="x", pady=(Theme.px(4), 0))

        body = tk.Frame(self.window, bg=Palette.BG)
        body.pack(fill="both", expand=True, padx=pad)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        left = tk.Frame(body, bg=Palette.BG)
        left.grid(row=0, column=0, sticky="nsw", padx=(0, Theme.px(16)))
        border = tk.Frame(left, bg=Palette.BORDER, padx=1, pady=1)
        border.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(border, width=18, activestyle="none", exportselection=False, relief="flat", bd=0,
                                  font=Theme.font("base"), bg=Palette.SURFACE, fg=Palette.TEXT,
                                  selectbackground=Palette.SELECTED, selectforeground=Palette.TEXT,
                                  highlightthickness=0)
        self.listbox.pack(fill="both", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self._on_pick)
        buttons = tk.Frame(left, bg=Palette.BG)
        buttons.pack(fill="x", pady=(Theme.px(8), 0))
        Button(buttons, text="New", variant="neutral", size="sm", command=self.new).pack(side="left")
        self.delete_button = Button(buttons, text="Delete", variant="ghost", size="sm", command=self.delete)
        self.delete_button.pack(side="left", padx=(Theme.px(6), 0))

        self.editor = tk.Frame(body, bg=Palette.BG)
        self.editor.grid(row=0, column=1, sticky="nsew")
        tk.Label(self.editor, text="Shortcut", bg=Palette.BG, fg=Palette.TEXT, font=Theme.font("small", "semibold"),
                 anchor="w").pack(fill="x")
        self.trigger = tk.Entry(self.editor, font=Theme.font("base", "semibold"), relief="flat", bg=Palette.SURFACE,
                                fg=Palette.TEXT, insertbackground=Palette.TEXT, highlightthickness=1,
                                highlightcolor=Palette.PRIMARY, highlightbackground=Palette.BORDER, width=24)
        self.trigger.pack(anchor="w", pady=(Theme.px(2), Theme.px(10)), ipady=Theme.px(4))
        self.trigger.bind("<KeyRelease>", self._edited)
        tk.Label(self.editor, text="Text", bg=Palette.BG, fg=Palette.TEXT, font=Theme.font("small", "semibold"),
                 anchor="w").pack(fill="x")
        border = tk.Frame(self.editor, bg=Palette.BORDER, padx=1, pady=1)
        border.pack(fill="both", expand=True, pady=(Theme.px(2), 0))
        self.text = tk.Text(border, wrap="word", undo=True, relief="flat", bd=0, font=Theme.font("base"),
                            padx=Theme.px(10), pady=Theme.px(8), bg=Palette.BG, fg=Palette.TEXT,
                            insertbackground=Palette.TEXT, highlightthickness=0, height=10)
        self.text.pack(fill="both", expand=True)
        self.text.bind("<KeyRelease>", self._edited)
        insert = tk.Frame(self.editor, bg=Palette.BG)
        insert.pack(fill="x", pady=(Theme.px(6), 0))
        Button(insert, text="Insert today's date", variant="ghost", size="sm",
               command=lambda: self._insert_token("{date}")).pack(side="left")
        Button(insert, text="Insert a blank…", variant="ghost", size="sm",
               command=self._insert_blank).pack(side="left", padx=(Theme.px(6), 0))

        self.message = tk.Label(self.window, bg=Palette.BG, fg=Palette.DANGER, font=Theme.font("small"),
                                justify="left", anchor="w", wraplength=Theme.px(770))
        self.message.pack(fill="x", padx=pad, pady=(Theme.px(8), 0))
        footer = tk.Frame(self.window, bg=Palette.BG)
        footer.pack(fill="x", padx=pad, pady=(Theme.px(6), Theme.px(16)))
        Button(footer, text="Import from AutoHotkey…", variant="ghost", command=self.import_ahk).pack(side="left")
        self.save_button = Button(footer, text="Save", variant="primary", command=self.save)
        self.save_button.pack(side="right")
        Button(footer, text="Close", variant="neutral", command=self.close).pack(side="right", padx=(0, Theme.px(8)))

    def _show_editor(self, shown: bool):
        state = "normal" if shown else "disabled"
        self.trigger.configure(state=state)
        self.text.configure(state=state)
        self.delete_button.set_enabled(shown)
        if not shown:
            self._say("No shortcuts yet. Press New, or import your AutoHotkey file.", error=False)

    def _say(self, text, error=True):
        self.message.configure(text=text, fg=Palette.DANGER if error else Palette.TEXT_MUTED)

    # ------------------------------------------------------------------ the list
    def _fill_list(self):
        self.listbox.delete(0, "end")
        for item in self.items:
            self.listbox.insert("end", item["trigger"] or "(new)")

    def _select(self, index: Optional[int]):
        self.selected = index
        self.listbox.selection_clear(0, "end")
        if index is None or not (0 <= index < len(self.items)):
            self.selected = None
            self._show_editor(False)
            return
        self._show_editor(True)
        self.listbox.selection_set(index)
        self.listbox.see(index)
        item = self.items[index]
        self.trigger.delete(0, "end")
        self.trigger.insert(0, item["trigger"])
        self.text.delete("1.0", "end")
        self.text.insert("1.0", item["text"])
        self.text.edit_reset()
        self._check()

    def _on_pick(self, event=None):
        picked = self.listbox.curselection()
        if picked and picked[0] != self.selected:
            self._select(picked[0])

    def _edited(self, event=None):
        if self.selected is None:
            return
        item = self.items[self.selected]
        trigger, value = self.trigger.get().strip(), self.text.get("1.0", "end-1c")
        if (trigger, value) != (item["trigger"], item["text"]):
            item["trigger"], item["text"] = trigger, value
            self.dirty = True
            self.listbox.delete(self.selected)
            self.listbox.insert(self.selected, trigger or "(new)")
            self.listbox.selection_set(self.selected)
        self._check()

    def problems(self) -> str:
        seen = set()
        for item in self.items:
            trigger = item["trigger"].strip()
            reason = text_shortcuts.problem(trigger)
            if reason:
                return f"{trigger or 'A new shortcut'}: {reason}"
            if not item["text"].strip():
                return f"{trigger}: type the text it should become."
            if trigger in seen:
                return f"There are two “{trigger}” shortcuts. Rename or delete one."
            seen.add(trigger)
        return ""

    def _check(self):
        reason = self.problems()
        if reason:
            self._say(reason)
        elif self.selected is not None:
            blanks = text_shortcuts.fields(self.items[self.selected]["text"])
            self._say(("Asks for: " + ", ".join(blanks)) if blanks else "", error=False)
        self.save_button.set_enabled(not reason)

    def _insert_token(self, token: str):
        if self.selected is None:
            return
        self.text.insert("insert", token)
        self.text.focus_set()
        self._edited()

    def _insert_blank(self):
        if self.selected is None:
            return
        from tkinter import simpledialog
        name = simpledialog.askstring("Insert a blank", "What should the blank be called? (for example: Reason)",
                                      parent=self.window)
        name = (name or "").strip().replace("{", "").replace("}", "")
        if name:
            self._insert_token("{" + name + "}")

    # ------------------------------------------------------------------ actions
    def new(self):
        self.items.append({"trigger": "", "text": ""})
        self.dirty = True
        self._fill_list()
        self._select(len(self.items) - 1)
        self.trigger.focus_set()

    def delete(self):
        if self.selected is None:
            return
        del self.items[self.selected]
        self.dirty = True
        self._fill_list()
        self._select(min(self.selected, len(self.items) - 1) if self.items else None)
        self._check()

    def import_ahk(self, file_path: Optional[str] = None):
        file_path = file_path or filedialog.askopenfilename(
            parent=self.window, title="Import AutoHotkey shortcuts",
            filetypes=[("AutoHotkey scripts", "*.ahk"), ("All files", "*")])
        if not file_path:
            return 0
        try:
            with open(file_path, "r", encoding="utf-8-sig", errors="replace") as f:
                found = text_shortcuts.parse_ahk(f.read())
        except OSError as e:
            self._say(f"That file could not be read ({e}).")
            return 0
        existing = {item["trigger"]: item for item in self.items}
        added = replaced = 0
        for item in found:
            if item["trigger"] in existing:
                if existing[item["trigger"]]["text"] != item["text"]:
                    existing[item["trigger"]]["text"] = item["text"]
                    replaced += 1
            else:
                self.items.append(dict(item))
                added += 1
        if added or replaced:
            self.dirty = True
        self._fill_list()
        self._select(0 if self.items else None)
        self._say(f"Imported {added} new shortcut{'s' if added != 1 else ''}"
                  + (f" and updated {replaced}" if replaced else "") + ". Press Save to keep them."
                  if found else "No shortcuts were found in that file.", error=not found)
        return added + replaced

    def save(self):
        reason = self.problems()
        if reason:
            self._say(reason)
            return False
        saved = self._save(self.items)
        self.dirty = False
        self.on_save(saved)
        self._say(f"Saved {len(saved)} shortcut{'s' if len(saved) != 1 else ''}.", error=False)
        return True

    def close(self):
        if self.dirty and not self.problems():
            from tkinter import messagebox
            answer = messagebox.askyesnocancel("Text shortcuts", "Save your changes?", parent=self.window)
            if answer is None:
                return
            if answer:
                self.save()
        self.window.destroy()
