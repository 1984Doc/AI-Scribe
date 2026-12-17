"""
drug_correction.py

Fixes drug names that speech-to-text clearly misheard while dictating, before the
words are typed: "met form in" -> "metformin", "amlodapine" -> "amlodipine".

Only sure fixes are made. A word is changed when it is not an English word and is
very close to exactly one drug name, or when two to four words run together spell
a drug name exactly. Anything less certain is left as said: the note still
underlines a word that looks like a misheard drug name, with suggestions.

This software is released under the AGPL-3.0 license.
"""

from __future__ import annotations

import difflib
import os
import re
from typing import Iterable, List, Optional, Set

# A word list that ships with Linux and macOS: the English words never to change
WORD_LISTS = ("/usr/share/dict/words", "/usr/share/dict/american-english", "/usr/share/dict/british-english",
              "/usr/share/dict/web2")
MIN_JOINED = 7         # "met form in": the joined name is at least this long
MIN_WORD = 6           # a single misheard word is at least this long
SURE = 0.84            # how close a misheard word must be to the drug name (as close as the underline asks)
MARGIN = 0.05          # ... and how much closer than the next best

_WORD = re.compile(r"[A-Za-z][A-Za-z\-]*")
_english_cache: Optional[Set[str]] = None


def english_words(paths: Iterable[str] = WORD_LISTS) -> Set[str]:
    """English words from the system's word list (empty when it has none, as on Windows)."""
    global _english_cache
    if _english_cache is not None:
        return _english_cache
    words: Set[str] = set()
    for path in paths:
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8", errors="ignore") as handle:
                    words.update(line.strip().lower() for line in handle if line.strip())
            except OSError:
                pass
    _english_cache = words
    return words


class DrugFixer:
    """
    :param lexicon: a :class:`services.medical_vocab.DrugLexicon`
    :param english: English words never to change; when empty only exact joins are made
    """

    def __init__(self, lexicon, english: Optional[Set[str]] = None):
        self.lexicon = lexicon
        self.english = english if english is not None else english_words()

    def _is_word(self, word: str) -> bool:
        key = word.lower()
        return key in self.english or key in self.lexicon.common or key in self.lexicon.display

    def _single(self, word: str) -> Optional[str]:
        """The drug name ``word`` was surely meant to be, or None."""
        if len(word) < MIN_WORD or not self.english or self._is_word(word) or "-" in word:
            return None
        if not word[1:].islower():
            return None                           # an abbreviation, a name in capitals, "camelCase"
        options = self.lexicon.suggestions(word, count=3)
        if not options:
            return None
        scored = sorted(((difflib.SequenceMatcher(None, word.lower(), o.lower()).ratio(), o) for o in options),
                        reverse=True)
        best, name = scored[0]
        runner_up = scored[1][0] if len(scored) > 1 else 0.0
        if best >= SURE and best - runner_up >= MARGIN:
            return name
        return None

    def looks_english(self, text: str) -> bool:
        """Most of ``text``'s words are English (another language's words would look like misheard drugs)."""
        words = [w.lower() for w in _WORD.findall(text) if len(w) > 2]
        if not self.english:
            return True            # no word list: only exact joins are made then
        known = [w for w in words if w in self.english or w in self.lexicon.display]
        # Words that look like a misheard drug name say nothing about the language
        rest = [w for w in words if w not in known and not self.lexicon.suggestions(w)]
        judged = len(known) + len(rest)
        return judged < 3 or len(known) >= 0.6 * judged

    def fix(self, text: str) -> str:
        """``text`` with surely misheard drug names corrected (English text only)."""
        if not text or self.lexicon is None or not self.looks_english(text):
            return text
        words = [(m.start(), m.end(), m.group(0)) for m in _WORD.finditer(text)]
        out: List[str] = []
        pos = 0
        i = 0
        while i < len(words):
            start, end, word = words[i]
            replacement, last = None, i
            # Two to four words that spell a drug name together ("met form in", "a tor va statin")
            for n in (4, 3, 2):
                group = words[i:i + n]
                if len(group) < n:
                    continue
                gaps = [text[group[k][1]:group[k + 1][0]] for k in range(n - 1)]
                if any(g not in (" ", "-") for g in gaps):
                    continue
                joined = "".join(w for _s, _e, w in group).lower()
                if len(joined) >= MIN_JOINED and joined in self.lexicon.display \
                        and joined not in self.english and joined not in self.lexicon.common:
                    replacement, last = self.lexicon.display[joined], i + n - 1
                    break
            if replacement is None:
                replacement = self._single(word)
            if replacement is not None:
                if word[:1].isupper() and replacement[:1].islower():
                    replacement = replacement[0].upper() + replacement[1:]   # at the start of a sentence
                out.append(text[pos:start])
                out.append(replacement)
                pos = words[last][1]
                i = last + 1
                continue
            i += 1
        out.append(text[pos:])
        return "".join(out)
