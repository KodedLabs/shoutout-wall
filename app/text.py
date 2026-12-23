"""Cleans what people type before it is measured, stored or shown."""

import unicodedata

# Direction overrides can flip the text around them, on this card and in logs.
_BIDI_CONTROLS = set("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
# Two marks cover real writing such as Yoruba tone over a dotted vowel; four
# leaves room to spare and still stops stacks that spill over other cards.
_MAX_MARKS = 4


def clean(text: str) -> str:
    """Return one line of NFC text with runs of whitespace collapsed.

    Drops control characters (PostgreSQL rejects NUL), lone surrogates (they
    cannot be encoded) and direction overrides. Keeps joiners, which emoji need.
    """
    kept = []
    marks = 0
    for char in unicodedata.normalize("NFC", text):
        category = unicodedata.category(char)
        if char.isspace():
            char = " "
        elif category in ("Cc", "Cs") or char in _BIDI_CONTROLS:
            continue
        marks = marks + 1 if category in ("Mn", "Me") else 0
        if marks <= _MAX_MARKS:
            kept.append(char)
    return " ".join("".join(kept).split())


def is_blank(text: str) -> bool:
    """True when nothing would be visible, for example only zero-width characters."""
    invisible = ("Cf", "Zs", "Mn", "Me")
    return all(unicodedata.category(char) in invisible for char in text)
