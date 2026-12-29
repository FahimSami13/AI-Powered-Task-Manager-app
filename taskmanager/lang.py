"""English and Bangla: which one is in use, and the words for it.

    t("Added {title}.", title="Milk")   -> the same sentence in the language in use

The screens use the language chosen in Settings. The assistant switches to
whatever language it is spoken to in, for that one answer.
"""

import re
from contextlib import contextmanager

LANGUAGES = {"en": "English", "bn": "বাংলা"}

_BANGLA = re.compile(r"[\u0980-\u09ff]")
_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
_now = "en"


def current():
    return _now


def use(language):
    global _now
    _now = language if language in LANGUAGES else "en"


@contextmanager
def talking(language):
    """Use a language for a moment, then go back."""
    before = _now
    use(language or before)
    try:
        yield
    finally:
        use(before)


def of(text):
    """The language a sentence is written in: 'bn' if it has any Bangla letters."""
    return "bn" if _BANGLA.search(text or "") else "en"


def digits(text, language=None):
    """Numbers the way a language writes them, or the one in use."""
    return str(text).translate(_DIGITS) if (language or _now) == "bn" else str(text)


def t(text, **parts):
    if _now == "bn":
        from .bangla_words import WORDS
        text = WORDS.get(text, text)
    if not parts:
        return text
    return text.format(**{k: digits(v) if isinstance(v, int) else v for k, v in parts.items()})


def tn(n, one, many, **parts):
    """One sentence for exactly one thing and another for the rest."""
    return t(one if n == 1 else many, n=n, **parts)


def group_name(group):
    """The two sections every new app starts with have a name in both languages."""
    return t(group.name) if group.name in ("Office", "Personal") else group.name
