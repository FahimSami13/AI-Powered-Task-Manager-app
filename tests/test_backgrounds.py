"""Every background can be shown, named, asked for by voice, and read on."""
from pathlib import Path

import pytest

from taskmanager.assistant import Assistant
from taskmanager.backgrounds import DARK, LIGHT, NAMES, partner
from taskmanager.bangla_words import WORDS

PICTURES = Path(__file__).resolve().parents[1] / "assets" / "backgrounds"


def test_there_is_one_plain_light_and_one_plain_dark():
    plain = [n for n in NAMES if not (PICTURES / f"{n}.jpg").exists()]
    assert plain == ["light", "dark"]


def test_every_picture_belongs_to_a_background():
    for folder in (PICTURES, PICTURES / "small"):
        assert {p.stem for p in folder.glob("*.jpg")} == set(NAMES) - {"light", "dark"}


def test_every_light_one_has_its_own_dark_twin():
    assert set(LIGHT) | set(DARK) == set(NAMES) and len(LIGHT) == len(DARK)
    for name in NAMES:
        assert partner(partner(name, True), True) in DARK
        assert partner(partner(name, name not in DARK), name in DARK) == name


@pytest.mark.parametrize("name", NAMES)
def test_by_voice(store, now, name):
    Assistant(store, lambda: now).hear(f"Change the background to {NAMES[name]}")
    assert store.get("background") == name


@pytest.mark.parametrize("name", NAMES)
def test_by_voice_in_bangla(store, now, name):
    Assistant(store, lambda: now).hear(f"ব্যাকগ্রাউন্ড {WORDS[NAMES[name]]} করো")
    assert store.get("background") == name


def test_a_background_from_an_older_version_does_not_stop_the_app():
    pytest.importorskip("kivy")
    from taskmanager.ui.look import look
    look.use("river")
    assert look.name in NAMES
