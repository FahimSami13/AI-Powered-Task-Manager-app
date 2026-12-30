"""Repairing what was heard wrong, with the words that can be expected."""
from datetime import datetime

import pytest

from taskmanager.assistant import Assistant
from taskmanager.store import Store
from taskmanager.voice.hints import Hints

NOW = datetime(2026, 12, 28, 10, 0)


@pytest.fixture
def hints():
    store = Store(":memory:")
    store.add_task("Call the bank", day=NOW.date())
    store.add_task("ব্যাংকে ফোন করা", day=NOW.date())
    return Assistant(store, clock=lambda: NOW).hints()


def test_the_words_that_make_sense_are_believed(hints):
    assert hints.best("add buy milk tomorrow", "খাত থানার ঢের ব্যাট মারা", -1.3) == "add buy milk tomorrow"
    assert hints.best("I called the bank.", "আই কোল্ডুদে ব্যাংকোম", -.4) == "I called the bank."
    assert hints.best("Akash cars go there", "আজকে আমার কী কাজ আছে", -2) == "আজকে আমার কী কাজ আছে"
    assert hints.best("", "", -9) == ""


def test_when_both_make_sense_the_surer_one_wins(hints):
    english, bangla = "Delete the bank task.", "ব্যাংকে ফোন করেছি"
    assert hints.best(english, bangla, -.6) == bangla
    assert hints.best(english, bangla, -1.3) == english


def test_bangla_heard_with_english_letters_is_bangla(hints):
    assert hints.best("Ajke amar ki kaj ache", "আজকে আমার কি কাজ আছে", -1.2) == "আজকে আমার কি কাজ আছে"


def test_misheard_words_are_mended_only_when_nothing_makes_sense(hints):
    assert hints.best("Arm shop gards backack home", "আমার সব কাজ দেখাওন", -.8) == "আমার সব কাজ দেখাও"


@pytest.mark.parametrize("heard, meant", [
    ("আমার সব কাজ দেখাওন", "আমার সব কাজ দেখাও"), ("যার্ক মোট চালু কর", "ডার্ক মোড চালু করো"), ("অ্যালেন্ডার খোলুক", "ক্যালেন্ডার খোলো"),
    ("whats on the calender", "what on the calendar")])
def test_misheard_words_are_mended(hints, heard, meant):
    assert hints.mend(hints.mend(heard)) == meant


@pytest.mark.parametrize("heard", ["dance", "তা", "", "Cancels"])
def test_a_single_word_is_never_mended(hints, heard):
    assert hints.mend(heard) == heard


def test_nothing_is_mended_into_something_else_without_need(hints):
    assert hints.best("purple monkey dishwasher", "বেগুনি বানর", -2) == "purple monkey dishwasher"
    assert hints.best("purple monkey dishwasher", "বেগুনি বানর", -.5) == "বেগুনি বানর"


def test_the_bangla_ears_expect_the_names_of_their_tasks(hints):
    words = hints.expected().split("/")
    assert "ব্যাংকে ফোন করা" in words and "দেখাও" in words and "Call the bank" not in words
    assert "\u09bc" not in hints.expected() and "" not in words
    assert "মনে করি\u09dfে দিও" in words


@pytest.mark.parametrize("text, sense", [
    ("what do I have today", True), ("I called the bank", True), ("purple monkey dishwasher", False), ("yes", True), ("আজ কী কাজ", True), ("আই কোল্ডুদে ব্যাংকোম", False),
    ("what is the capital of France", True)])
def test_what_makes_sense(hints, text, sense):
    assert bool(hints.makes_sense(text)) == sense


@pytest.mark.parametrize("guesses, meant", [
    (["who are my dues", "what are my dues"], "what are my dues"), (["what is the capital of France", "purple dishwasher"], "what is the capital of France"),
    (["purple dishwasher", "I called the bank"], "I called the bank"), (["whats on the calender"], "whats on the calender"), (["", " yes "], "yes"), ([], ""),
    (["purple monkey dishwasher"], "purple monkey dishwasher")])
def test_the_guess_it_can_do_something_with_is_believed(hints, guesses, meant):
    assert hints.choose(guesses) == meant


def test_a_task_that_repeats_is_expected_only_once():
    """The phone's speech service takes only the first few names, so there must be room for the others."""
    assert Hints(["Dentist", "Gym", "Dentist", " "]).names == ["Dentist", "Gym"]


def test_the_phone_is_told_to_expect_orders_and_places_before_tasks(hints):
    words = hints.listen_for("en")
    assert words[:3] == ["Bolt", "add a task", "delete the last added task"]
    assert words.index("Office") < words.index("Call the bank") and len(words) <= 50
    assert "কাজ যোগ করো" in hints.listen_for("bn") and "add a task" not in hints.listen_for("bn")


def test_there_is_room_for_the_places_when_there_are_many_tasks(store):
    for n in range(80):
        store.add_task(f"Thing {n}", now=NOW)
    store.add_project("Wedding")
    words = Assistant(store, clock=lambda: NOW).hints().listen_for("en")
    assert len(words) == 50 and "Wedding" in words and "Thing 79" in words


@pytest.mark.parametrize("guesses", [["at a task talk to CO", "add a task talk to CO"], ["delete the last edit task", "delete the last added task"], ["dilute the last added task", "delete the last added task"]])
def test_orders_that_were_misheard_still_make_sense(hints, guesses):
    assert hints.makes_sense(guesses[0]) == 2 and hints.choose(guesses) == guesses[0]


def test_the_guess_with_an_order_wins(hints):
    assert hints.choose(["the elite the lost at a desk", "delete the last added task"]) == "delete the last added task"
