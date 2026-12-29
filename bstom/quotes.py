"""Quotation marks in generated text.

Friends answer each other and summaries quote the friends, so a quote taken from a line that already quotes
something nests, and nests again one line later. Text meant to be read goes through tidy_quotes(); an excerpt that
gets quoted goes through quoted(), which first drops the marks it came with. Apostrophes (don't, friends') stay."""
import re

_OPEN = {"“": "double", "‘": "single", "「": "corner", "『": "corner2"}
_CLOSE = {"”": "double", "’": "single", "」": "corner", "』": "corner2"}
_BOTH = {'"': "double", "'": "single"}
_MARKS = set(_OPEN) | set(_CLOSE) | set(_BOTH)


def _ascii_word(char):
    return char.isascii() and char.isalnum()


def _read(text):
    """(pairs, stray): the quote pairs to keep, outermost first in reading order, and the marks that belong to none.
    A quote inside a quote stays when its marks differ and it covers only part of the outer one; anything deeper,
    doubled or left open is stray."""
    pairs, stray, stack = [], set(), []
    for i, char in enumerate(text):
        if char not in _MARKS:
            continue
        before, after = text[i - 1:i], text[i + 1:i + 2]
        family = _OPEN.get(char) or _CLOSE.get(char) or _BOTH[char]
        if char in "'’" and _ascii_word(before) and _ascii_word(after):
            continue  # don't
        opened = any(f == family for f, _, _ in stack)
        if char in _CLOSE or (char in _BOTH and opened and (family == "double" or not before.isspace())):
            if opened:
                while stack[-1][0] != family:
                    stray.add(stack.pop()[1])
                _, start, nested = stack.pop()
                if nested or not text[start + 1:i].strip():
                    stray |= {start, i}
                else:
                    pairs.append((start, i))
            elif not (char in "'’" and _ascii_word(before)) and not (char == '"' and before.isdigit()):
                stray.add(i)  # closes nothing; friends' and 5" are left alone
            continue
        if char == '"' and before.isdigit():
            continue  # 5"
        if char == "'" and _ascii_word(before):
            continue  # friends'
        # Same marks again, a third level, or two marks side by side: “““ or “‘
        nested = opened or len(stack) >= 2 or bool(stack and not text[stack[-1][1] + 1:i].strip())
        stack.append((family, i, nested))
    for _, start, _ in stack:
        if not (text[start] in "'‘" and _ascii_word(text[start + 1:start + 2])):
            stray.add(start)  # never closed; '90s is left alone
    return sorted(pairs), stray


def _without(text, places):
    text = "".join(char for i, char in enumerate(text) if i not in places)
    return re.sub(r"[ \t]{2,}", " ", text)


def tidy_quotes(text, line=False):
    """text with nested, doubled and unpaired quotation marks taken out. line=True is for one spoken line or list item:
    marks around all of it go too, and so do all marks when it holds more than two quotes."""
    text = str(text or "")
    if not any(char in _MARKS for char in text):
        return text
    pairs, stray = _read(text)
    if line and pairs:
        start, end = pairs[0]
        if not text[:start].strip() and not text[end + 1:].strip(" .!?~…\n"):
            stray |= {start, end}
            pairs = pairs[1:]
        if len(pairs) > 2:
            stray |= {i for pair in pairs for i in pair}
    return _without(text, stray) if stray else text


def bare(text):
    """text without its quotation marks, to be put inside new ones."""
    text = str(text or "")
    pairs, stray = _read(text)
    return _without(text, stray | {i for pair in pairs for i in pair}).strip()


def quoted(text, limit=0, marks="‘’"):
    """An excerpt in one pair of marks, cut between words when it is longer than limit."""
    text = " ".join(bare(text).split())
    if limit and len(text) > limit:
        cut = text[:limit + 1].rfind(" ")
        text = text[:cut if cut >= limit * .6 else limit].rstrip(" ,.") + "…"
    return marks[0] + text + marks[1]
