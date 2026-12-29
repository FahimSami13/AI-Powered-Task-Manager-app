"""Every sentence the app can show or say exists in Bangla, with the same parts to fill in."""
import ast
import re
import unicodedata
from pathlib import Path

import pytest

from taskmanager import lang
from taskmanager.assistant import EXAMPLES
from taskmanager.backgrounds import NAMES
from taskmanager.bangla_words import WORDS
from taskmanager.when import DAYS, MONTHS

ROOT = Path(__file__).resolve().parent.parent
FILLED_IN = {  # sentences put together from a few choices
    "There's no {{name}} {what} yet. Should I make it?": ("section", "project"),
    "What should I call the {what}?": ("section", "project"), "Give the {what} a name.": ("section", "project", "task"),
    "You already have a {what} called {{name}}.": ("section", "project"),
    "every {repeat.unit}": ("day", "week", "month", "year"), "every {{n}} {repeat.unit}s": ("day", "week", "month", "year"),
}


def strings(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node.value
    elif isinstance(node, ast.IfExp):
        yield from strings(node.body)
        yield from strings(node.orelse)
    elif isinstance(node, ast.JoinedStr):
        text = ast.unparse(node)[2:-1]
        for pattern, choices in FILLED_IN.items():
            if text == pattern:
                hole = re.search(r"(?<!\{)\{[^{}]+\}(?!\})", pattern)[0]
                yield from (pattern.replace(hole, c).replace("{{", "{").replace("}}", "}") for c in choices)


def used():
    found = {}
    for file in (ROOT / "taskmanager").rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text("utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("t", "tn"):
                for arg in node.args[:1] if node.func.id == "t" else node.args[1:3]:
                    for text in strings(arg):
                        found[text] = file.name
    for text in [*EXAMPLES, *NAMES.values(), *(d.capitalize() for d in DAYS), *(d.capitalize()[:3] for d in DAYS),
                 *(m.capitalize() for m in MONTHS), "Overdue", "Today", "Tomorrow", "Next 7 days", "Later", "No date specified"]:
        found.setdefault(text, "lists")
    return found


def test_every_sentence_is_in_bangla():
    missing = sorted(f"{file}: {text}" for text, file in used().items() if text not in WORDS)
    assert not missing, "\n".join(missing)


@pytest.mark.parametrize("english, bangla", WORDS.items())
def test_the_same_parts_are_filled_in(english, bangla):
    parts = lambda s: sorted(set(re.findall(r"\{(\w+)\}", s)))
    assert parts(english) == parts(bangla)
    assert unicodedata.normalize("NFC", bangla) == bangla


def test_numbers_and_languages():
    with lang.talking("bn"):
        assert lang.t("{n} tasks are late.", n=12).startswith("১২টি")
    assert lang.of("Report জমা") == "bn" and lang.of("Report 5 PM") == "en" and lang.current() == "en"
