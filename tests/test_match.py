"""Which of their own tasks someone means, in their own words."""

import pytest

from taskmanager.match import best, like, sound
from taskmanager.store import Store

TITLES = ["Send invoice to Karim", "Call the bank", "Leg day", "Take medicine", "Renew passport", "Write the home page", "Buy flowers",
          "ব্যাংকে টাকা জমা দেওয়া", "ফুল গাছে পানি দেওয়া"]


@pytest.fixture
def tasks():
    store = Store(":memory:")
    return [store.add_task(title) for title in TITLES]


@pytest.mark.parametrize("said, title", [
    ("the bank call", "Call the bank"), ("called the bank", "Call the bank"), ("calls a bank", "Call the bank"),
    ("invoice", "Send invoice to Karim"), ("sent the invoice to Kareem", "Send invoice to Karim"),
    ("bought the flowers", "Buy flowers"), ("the flower task", "Buy flowers"), ("home page", "Write the home page"),
    ("took my medicines", "Take medicine"), ("lag day", "Leg day"), ("passport renewal", "Renew passport"),
    ("ইনভয়েস পাঠানো", "Send invoice to Karim"), ("লেগ ডে", "Leg day"), ("পাসপোর্টের কাজটা", "Renew passport"),
    ("মেডিসিন", "Take medicine"), ("ওষুধ খেয়েছি", "Take medicine"), ("ফুল গাছে পানি দিয়েছি", "ফুল গাছে পানি দেওয়া"),
    ("ব্যাংকে টাকা জমা দিয়েছি", "ব্যাংকে টাকা জমা দেওয়া"),
])
def test_finds_the_task_they_mean(tasks, said, title):
    found = best(said, tasks)
    assert found and found[0].title == title and len(found) == 1


@pytest.mark.parametrize("said", ["buy milk", "call Nadia", "the dentist", "go to school", "pay the bill", "take a photo", "book", "", "the task"])
def test_finds_nothing_when_it_is_something_else(tasks, said):
    assert best(said, tasks) == []


def test_two_that_fit_equally_well_are_both_given():
    store = Store(":memory:")
    for title in ("Call Rahim about the car", "Call Rahim about the house", "Buy milk"):
        store.add_task(title)
    assert [x.title for x in best("call Rahim", store.tasks())] == ["Call Rahim about the car", "Call Rahim about the house"]
    assert [x.title for x in best("call Rahim about the car", store.tasks())] == ["Call Rahim about the car"]


@pytest.mark.parametrize("a, b", [("gym", "জিম"), ("gym", "Jim"), ("Karim", "করিম"), ("invoice", "ইনভয়েস"), ("bank", "ব্যাংক"), ("passport", "পাসপোর্ট"),
                                  ("doctor", "ডাক্তার"), ("phone", "ফোন")])
def test_words_that_sound_the_same(a, b):
    assert sound(a) == sound(b) and like(a, b) >= .75


@pytest.mark.parametrize("a, b", [("book", "bike"), ("milk", "bank"), ("buy", "pay"), ("call", "clean"), ("দুধ", "দাঁত")])
def test_words_that_do_not(a, b):
    assert like(a, b) < .75
