"""
spoken_commands.py

Punctuation and layout said out loud while dictating: "period", "comma",
"question mark", "new paragraph", "next bullet", "capitalize ...", and so on,
typed as the mark instead of the word.

Some of these words are also medical words ("the sigmoid colon", "her last
period", "cap refill"), so a command word is kept as a word when the words
around it show it is being used as one. Saying "literal" in front of a command
word always types the word ("literal colon").

Two ways of punctuating:

- automatic (the default): the speech-to-text's own punctuation is kept, and
  anything said out loud is added; punctuation the speech-to-text put right
  next to a spoken command is replaced by it.
- full stops only when said: the speech-to-text's own full stops are removed
  (it puts one at every pause, even in the middle of a sentence) and a sentence
  ends only where "period" is said. Its commas, colons, question marks ... are
  kept: it often writes those itself when they are said.

This software is released under the AGPL-3.0 license.
"""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

# kind of mark -> how it sits between words
#   end    . ? !       attached to the word before, the next word starts a sentence
#   mid    , ; : ...   attached to the word before
#   open   ( "         a space before, none after
#   close  ) "         attached to the word before
#   join   - /         no space on either side
#   spaced  -          a space on both sides (a dash)
#   line, para, bullet  line breaks; the next word starts a sentence
#   cap, caps          the next word capitalised / in capitals
#   glue               no space before the next word
COMMANDS: Dict[str, Tuple[str, str]] = {
    "period": (".", "end"),
    "full stop": (".", "end"),
    "question mark": ("?", "end"),
    "exclamation mark": ("!", "end"),
    "exclamation point": ("!", "end"),
    "comma": (",", "mid"),
    "semicolon": (";", "mid"),
    "semi colon": (";", "mid"),
    "colon": (":", "mid"),
    "ellipsis": ("...", "mid"),
    "dot dot dot": ("...", "mid"),
    "open bracket": ("(", "open"),
    "open parenthesis": ("(", "open"),
    "open paren": ("(", "open"),
    "close bracket": (")", "close"),
    "close parenthesis": (")", "close"),
    "close paren": (")", "close"),
    "end bracket": (")", "close"),
    "open quote": ('"', "open"),
    "begin quote": ('"', "open"),
    "close quote": ('"', "close"),
    "end quote": ('"', "close"),
    "unquote": ('"', "close"),
    "hyphen": ("-", "join"),
    "slash": ("/", "join"),
    "forward slash": ("/", "join"),
    "dash": ("-", "spaced"),
    "new line": ("\n", "line"),
    "next line": ("\n", "line"),
    "new paragraph": ("\n\n", "para"),
    "next paragraph": ("\n\n", "para"),
    "bullet point": ("- ", "bullet"),
    "new bullet": ("- ", "bullet"),
    "next bullet": ("- ", "bullet"),
    "capitalize": ("", "cap"),
    "capitalise": ("", "cap"),
    "all caps": ("", "caps"),
    "no space": ("", "glue"),
}

# A command word is kept as a word after these words ...
_ARTICLES = {"the", "a", "an", "her", "his", "their", "my", "your", "our", "its", "this", "that", "whole",
             "entire", "same", "literal"}
KEEP_AFTER: Dict[str, set] = {
    "period": _ARTICLES | {"last", "menstrual", "first", "refractory", "incubation", "waiting", "grace", "trial",
                           "time", "short", "long", "brief", "postpartum", "postoperative", "post-operative",
                           "perioperative", "recovery", "observation", "washout", "latent", "neonatal",
                           "perinatal", "prodromal", "symptom-free", "asymptomatic", "day", "week", "month",
                           "year", "hour", "minute",
                           "follow-up", "study", "treatment", "probation", "heavy", "light", "missed", "no"},
    "colon": _ARTICLES | {"sigmoid", "transverse", "ascending", "descending", "right", "left", "distal",
                          "proximal", "spastic", "irritable", "redundant", "whole", "of", "in", "her", "his"},
    "dash": _ARTICLES,
    "slash": _ARTICLES,
    "comma": set(), "full stop": set(),
}
# ... or before these
KEEP_BEFORE: Dict[str, set] = {
    "period": {"of", "pain", "pains", "cramps", "cramping", "bleeding", "was", "is", "has", "had", "started",
               "came", "comes", "flow", "symptoms", "tracker", "products"},
    "colon": {"cancer", "cancers", "polyp", "polyps", "wall", "mass", "masses", "resection", "biopsy", "lesion",
              "lesions", "and", "is", "was", "cleanse", "prep", "carcinoma", "screening", "surgery", "lining",
              "transit"},
    "dash": {"diet"},
    "slash": {"wound", "wounds", "injury", "injuries", "laceration", "lacerations", "mark", "marks"},
    "new line": {"of", "therapy", "treatment", "agent", "agents", "medication", "medications"},
    "next line": {"of", "therapy", "treatment", "agent", "agents", "medication", "medications"},
}

_PUNCT = ".,;:!?"
_COMMAND = re.compile(
    r"(?P<pre>[\s" + _PUNCT + r"]*)\b(?P<cmd>" +
    "|".join(sorted((re.escape(c).replace(r"\ ", r"[\s-]+") for c in COMMANDS), key=len, reverse=True)) +
    r")\b(?P<post>[" + _PUNCT + r"]*\s*)",
    re.IGNORECASE)
_LITERAL = re.compile(r"\bliteral\s+(?P<cmd>" + "|".join(
    sorted((re.escape(c).replace(r"\ ", r"[\s-]+") for c in COMMANDS), key=len, reverse=True)) + r")\b",
    re.IGNORECASE)
_MARK = ""          # a command in the text: _MARK + index + _MARK
_WORD = ""          # a word kept as typed (after "literal"): _WORD + index + _WORD
_TOKEN = re.compile("([])(\\d+)\\1")

# Abbreviations whose full stop stays when the speech-to-text's punctuation is removed
_ABBREVIATIONS = {"dr", "mr", "mrs", "ms", "st", "jr", "sr", "vs", "etc", "prof", "approx", "no", "fig"}
_I_WORDS = {"I", "I'm", "I've", "I'll", "I'd"}
# Kept from the speech-to-text in spoken-only mode: none. Only the punctuation said out loud is typed
# ("period", "comma", "question mark" ...), so a pause or a change of tone never adds a mark.
_KEPT = ""


def _lookup(phrase: str) -> str:
    """The COMMANDS key for a matched phrase (spacing and hyphens as said)."""
    return re.sub(r"[\s-]+", " ", phrase.lower()).strip()


def _word_before(text: str) -> str:
    m = re.search(r"([A-Za-z][A-Za-z'-]*) +$", text)
    return m.group(1).lower() if m else ""


def _word_after(text: str) -> str:
    m = re.match(r" +([A-Za-z][A-Za-z'-]*)", text)
    return m.group(1).lower() if m else ""


def _kept_as_word(key: str, before: str, after: str) -> bool:
    return _word_before(before) in KEEP_AFTER.get(key, ()) or _word_after(after) in KEEP_BEFORE.get(key, ())


def _strip_auto_punctuation(text: str) -> str:
    """Removes the speech-to-text's own punctuation (keeps decimals, times and abbreviations)."""
    out: List[str] = []
    lower_next = False
    for part in re.split(r"(\s+)", text):
        if not part or part.isspace():
            out.append(part)
            continue
        word = part
        if lower_next and re.fullmatch(r"[A-Z][a-z][A-Za-z'-]*[" + _PUNCT + "]*", word) \
                and word.rstrip(_PUNCT) not in _I_WORDS \
                and word.rstrip(_PUNCT).lower() not in _ABBREVIATIONS:
            word = word[0].lower() + word[1:]
        lower_next = False
        m = re.fullmatch(r"(.*?[^" + _PUNCT + r"])?([" + _PUNCT + r"]+)", word)
        if m and m.group(1) is not None and not _TOKEN.search(m.group(2)):
            stem, marks = m.group(1), m.group(2)
            if marks == "." and (stem.lower() in _ABBREVIATIONS or re.search(r"[A-Za-z]\.[A-Za-z]", stem)):
                out.append(word)        # Dr. / e.g. / a.m.
                continue
            kept = "".join(c for c in marks if c in _KEPT)
            lower_next = any(c in ".?!" for c in marks) and not kept
            word = stem + kept
        elif m and m.group(1) is None:   # punctuation standing alone
            kept = "".join(c for c in m.group(2) if c in _KEPT)
            lower_next = any(c in ".?!" for c in m.group(2)) and not kept
            word = kept
        out.append(word)
    return re.sub(r" {2,}", " ", "".join(out))


def convert(text: str, spoken_only: bool = False) -> Tuple[str, str]:
    """
    ``(text, trailing)``: ``text`` with spoken commands turned into punctuation and layout, and the
    speech-to-text's own punctuation at its very end, held back as ``trailing`` (automatic mode only)
    so a command said at the start of the next stretch of speech can replace it.
    """
    literals: List[str] = []

    def keep_literal(m):
        literals.append(m.group("cmd"))
        return f"{_WORD}{len(literals) - 1}{_WORD}"

    text = _LITERAL.sub(keep_literal, text)
    marks: List[Tuple[str, str]] = []

    def to_mark(m):
        key = _lookup(m.group("cmd"))
        if key not in COMMANDS or _kept_as_word(key, m.string[:m.start("cmd")], m.string[m.end("cmd"):]):
            return m.group(0)
        mark, kind = COMMANDS[key]
        pre = m.group("pre")
        # The speech-to-text's own full stop before a line break is kept (automatic mode)
        if kind in ("line", "para", "bullet") and not spoken_only:
            ends = re.findall(r"[.?!]", pre)
            if ends:
                marks.append((ends[-1], "end"))
                marks.append((mark, kind))
                return f" {_MARK}{len(marks) - 2}{_MARK} {_MARK}{len(marks) - 1}{_MARK} "
        marks.append((mark, kind))
        return f" {_MARK}{len(marks) - 1}{_MARK} "

    text = _COMMAND.sub(to_mark, text)
    trailing = ""
    if spoken_only:
        text = _strip_auto_punctuation(text)
    else:
        m = re.search(r"[" + _PUNCT + r"]+\s*$", text)
        if m:
            trailing, text = m.group(0).strip(), text[:m.start()]
    return _render(text, marks, literals), trailing


def _render(text: str, marks: List[Tuple[str, str]], literals: List[str]) -> str:
    out = ""
    glue = True               # no space before the next word
    sentence = False          # the next word starts a sentence
    case = ""                 # "cap" / "caps" for the next word
    pos = 0

    def add_text(chunk: str):
        nonlocal out, glue, sentence, case
        chunk = re.sub(r"\s+", " ", chunk).strip()
        if not chunk:
            return
        if case:
            first, _, rest = chunk.partition(" ")
            first = first.upper() if case == "caps" else first[:1].upper() + first[1:]
            chunk = first + (" " + rest if rest else "")
            case = ""
        if sentence and chunk[:1].isalpha():
            chunk = chunk[0].upper() + chunk[1:]
        sentence = False
        out += ("" if glue or not out or out.endswith((" ", "\n")) else " ") + chunk
        glue = False

    for m in _TOKEN.finditer(text):
        add_text(text[pos:m.start()])
        pos = m.end()
        index = int(m.group(2))
        if m.group(1) == _WORD:
            add_text(literals[index])
            continue
        mark, kind = marks[index]
        if kind in ("end", "mid", "close"):
            out = out.rstrip(" ")
            if not (kind != "close" and out.endswith(mark)):    # "?" written by the speech-to-text and said
                out += mark
            glue, sentence = False, sentence or kind == "end"
        elif kind == "open":
            out += ("" if not out or out.endswith((" ", "\n", "(")) else " ") + mark
            glue = True
        elif kind == "join":
            out = out.rstrip(" ") + mark
            glue = True
        elif kind == "spaced":
            out = out.rstrip(" ") + " " + mark + " "
            glue = True
        elif kind in ("line", "para"):
            out = out.rstrip(" ") + mark
            glue, sentence = True, True
        elif kind == "bullet":
            out = out.rstrip(" ")
            out += ("" if out.endswith("\n") else "\n") + mark
            glue, sentence = True, True
        elif kind in ("cap", "caps"):
            case = kind
        elif kind == "glue":
            out = out.rstrip(" ")
            glue = True
    add_text(text[pos:])
    return out


def apply(text: str, spoken_only: bool = False) -> str:
    """The whole of ``text`` with commands applied (punctuation at the end kept in automatic mode)."""
    body, trailing = convert(text, spoken_only)
    return body + trailing
