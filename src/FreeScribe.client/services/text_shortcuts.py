"""
text_shortcuts.py

Text shortcuts: type a short trigger such as ``RESP`` and then a space, and it is replaced by its
text ("RESP - CTAB with no accessory muscle use"). They work in FreeScribe's own text boxes and, through
the Chrome extension, in the EMR's text boxes.

A shortcut's text may contain:

- ``{date}``: today's date, such as "December 15, 2026" (``{time}`` gives the time, such as "2:05 PM");
- ``{Any name}``: a blank to fill in. Before the text is typed, a small window asks for each blank;
- ``{{`` and ``}}`` for a literal brace.

A trigger fires only when typed exactly as saved (``RESP`` fires, ``resp`` does not), as a whole word,
followed by a space, Enter or Tab.

The list is kept in ``text_shortcuts.json`` next to the app's other settings.

This software is released under the AGPL-3.0 license.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
from typing import Dict, List, Optional

from utils.file_utils import get_resource_path
from utils.log_config import logger

FILE_NAME = "text_shortcuts.json"
BUILT_IN = ("date", "time")
MAX_TRIGGER = 40

_FIELD = re.compile(r"\{\{|\}\}|\{([^{}\n]{1,60})\}")

_cache: Optional[List[dict]] = None


def path() -> str:
    return get_resource_path(FILE_NAME)


# --------------------------------------------------------------------------------- the list
def load(file_path: Optional[str] = None) -> List[dict]:
    """The saved shortcuts, as ``[{"trigger", "text"}]`` (empty when there are none yet)."""
    try:
        with open(file_path or path(), "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as e:
        logger.exception(f"Text shortcuts could not be read: {e}")
        return []
    items = data.get("shortcuts", []) if isinstance(data, dict) else []
    return clean(items)


def clean(items) -> List[dict]:
    """Valid entries only, the first of any repeated trigger kept."""
    out, seen = [], set()
    for item in items or []:
        if not isinstance(item, dict):
            continue
        trigger = str(item.get("trigger", "")).strip()
        text = str(item.get("text", ""))
        if problem(trigger) or not text or trigger in seen:
            continue
        seen.add(trigger)
        out.append({"trigger": trigger, "text": text})
    return out


def save(items, file_path: Optional[str] = None) -> List[dict]:
    global _cache
    items = clean(items)
    target = file_path or path()
    temp = target + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "shortcuts": items}, f, indent=2, ensure_ascii=False)
    os.replace(temp, target)
    if file_path is None:
        _cache = items
    return items


def current() -> List[dict]:
    """The shortcuts in use (read once, then kept until saved again)."""
    global _cache
    if _cache is None:
        _cache = load()
    return _cache


def by_trigger(items=None) -> Dict[str, str]:
    return {item["trigger"]: item["text"] for item in (current() if items is None else items)}


def revision(items=None) -> str:
    """Changes whenever the list changes (the Chrome extension asks for the list again then)."""
    blob = json.dumps(current() if items is None else items, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:12]


def problem(trigger: str) -> str:
    """Why ``trigger`` can't be used ("" when it can)."""
    if not trigger:
        return "Type the shortcut, such as RESP."
    if re.search(r"\s", trigger):
        return "A shortcut can't contain spaces: it ends when you press space."
    if len(trigger) > MAX_TRIGGER:
        return f"A shortcut can be at most {MAX_TRIGGER} characters."
    return ""


# ---------------------------------------------------------------------------- blanks and date
def fields(text: str) -> List[str]:
    """The blanks to fill in, in order, each once (``{date}`` and ``{time}`` are filled in by themselves)."""
    out = []
    for match in _FIELD.finditer(text or ""):
        name = (match.group(1) or "").strip()
        if name and name.lower() not in BUILT_IN and name not in out:
            out.append(name)
    return out


def today(now: Optional[_dt.datetime] = None) -> str:
    now = now or _dt.datetime.now()
    return f"{now:%B} {now.day}, {now.year}"


def clock(now: Optional[_dt.datetime] = None) -> str:
    now = now or _dt.datetime.now()
    hour = now.hour % 12 or 12
    return f"{hour}:{now:%M} {'AM' if now.hour < 12 else 'PM'}"


def expand(text: str, answers: Optional[Dict[str, str]] = None, now: Optional[_dt.datetime] = None) -> str:
    """The text to type: ``{date}``/``{time}`` filled in, and each blank replaced by its answer."""
    answers = answers or {}

    def one(match):
        token = match.group(0)
        if token == "{{":
            return "{"
        if token == "}}":
            return "}"
        name = match.group(1).strip()
        if name.lower() == "date":
            return today(now)
        if name.lower() == "time":
            return clock(now)
        return str(answers.get(name, ""))

    return _FIELD.sub(one, text or "")


# ------------------------------------------------------------------------------ finding one
def trigger_before(line_before_cursor: str, items=None) -> Optional[str]:
    """The trigger that ends right before the cursor as a whole word, if any (exact case)."""
    match = re.search(r"(\S+)$", line_before_cursor or "")
    if not match:
        return None
    word = match.group(1)
    return word if word in by_trigger(items) else None


# ------------------------------------------------------------------------ AutoHotkey import
_HOTSTRING = re.compile(r"^\s*:([^:]*):([^:]+)::(.*)$")
_KEYS = {"enter": "\n", "tab": "\t", "space": " ", "!": "!", "#": "#", "+": "+", "^": "^", "{": "{{", "}": "}}"}


def _ahk_text(raw: str) -> str:
    """One AutoHotkey ``SendInput``/``Send`` argument as plain text."""
    def key(match):
        name = match.group(1)
        return _KEYS.get(name.lower(), _KEYS.get(name, ""))

    text = re.sub(r"\{([^{}]+|\{|\})\}", key, raw)
    text = text.replace("`n", "\n").replace("`t", "\t").replace("`;", ";").replace("``", "`")
    return text.replace("\u00a0", " ")          # non-breaking spaces (pasted from a word processor)


def parse_ahk(source: str) -> List[dict]:
    """
    The hotstrings of an AutoHotkey script as shortcuts. Handles one-line hotstrings (``::btw::by the
    way``), blocks of ``SendInput``/``Send`` lines ending in ``return``, and the common fill-in window
    pattern (``Gui, Add, Edit, vName`` boxes then a ``Submit`` label that sends ``%Name%``):
    those become blanks such as ``{Name}``, and a ``FormatTime`` variable becomes ``{date}``.
    """
    lines = (source or "").replace("\r\n", "\n").split("\n")
    labels = {}
    for n, line in enumerate(lines):
        m = re.match(r"^\s*([A-Za-z_][\w]*):\s*$", line)
        if m:
            labels[m.group(1)] = n
    out = []
    n = 0
    while n < len(lines):
        m = _HOTSTRING.match(lines[n])
        if not m:
            n += 1
            continue
        trigger, rest = m.group(2).strip(), m.group(3)
        if rest.strip():                       # ::btw::by the way
            out.append({"trigger": trigger, "text": _ahk_text(rest)})
            n += 1
            continue
        body, n = [], n + 1
        while n < len(lines) and not re.match(r"^\s*return\s*$", lines[n], re.I) and not _HOTSTRING.match(lines[n]):
            body.append(lines[n])
            n += 1
        text = _ahk_block(body, lines, labels)
        if text:
            out.append({"trigger": trigger, "text": text})
    return clean(out)


def _sends(body) -> str:
    parts = []
    for line in body:
        m = re.match(r"^\s*Send(?:Input|Raw|Event|Play)?\s*,?\s?(.*)$", line, re.I)
        if m:
            parts.append(_ahk_text(m.group(1)))
    return "".join(parts)


def _ahk_block(body, lines, labels) -> str:
    text = _sends(body)
    if text:
        return text
    # A fill-in window: the text is sent from the button's label after Gui, Submit
    button = next((re.search(r"\bg(\w+)", line) for line in body if re.match(r"^\s*Gui\s*,\s*Add\s*,\s*Button", line, re.I)), None)
    if not button or button.group(1) not in labels:
        return ""
    start = labels[button.group(1)] + 1
    end = start
    while end < len(lines) and not re.match(r"^\s*return\s*$", lines[end], re.I):
        end += 1
    text = _sends(lines[start:end])
    dates = {m.group(1) for line in body if (m := re.match(r"^\s*FormatTime\s*,\s*(\w+)", line, re.I))}
    return re.sub(r"%(\w+)%", lambda v: "{date}" if v.group(1) in dates else "{" + v.group(1) + "}", text)
