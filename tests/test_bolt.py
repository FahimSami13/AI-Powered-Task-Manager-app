"""The assistant is called Bolt: it says so, and it does not mind being called by its name."""

from datetime import date, time

import pytest

from taskmanager import lang
from taskmanager.assistant import Assistant
from taskmanager.called import without_name


@pytest.fixture
def helper(store, now):
    store.add_task("Call the bank", day=date(2026, 12, 28), time=time(15), now=now)
    return Assistant(store, clock=lambda: now)


@pytest.fixture
def ask(helper):
    def say(*lines):
        for line in lines:
            reply = helper.hear(line)
        return reply
    return say


@pytest.mark.parametrize("said, name", [
    ("what is your name", "Bolt"), ("who are you", "Bolt"), ("introduce yourself", "Bolt"), ("is your name Bolt", "Bolt"), ("are you Bolt", "Bolt"),
    ("your name is Bolt", "Bolt"), ("who is Bolt", "Bolt"), ("Hey Bolt, who are you", "Bolt"), ("are you a robot", "Bolt"), ("what should I call you", "Bolt"),
    ("তোমার নাম কী", "বোল্ট"), ("তুমি কে", "বোল্ট"), ("তোমার নাম কি বোল্ট", "বোল্ট"), ("তুমি কি বোল্ট", "বোল্ট"), ("বোল্ট কে", "বোল্ট"), ("তোমাকে কী বলে ডাকব", "বোল্ট"),
    ("tomar nam ki", "বোল্ট"), ("tumi ki bolt", "বোল্ট")])
def test_says_its_name(ask, store, said, name):
    reply = ask(said)
    assert name in reply.text and not store.get("call_me") and len(store.tasks()) == 1, reply.text


def test_introduces_itself_by_name(helper, store):
    assert "Bolt" in helper.introduction().text
    store.set("language", "bn"), lang.use("bn")
    assert "বোল্ট" in helper.introduction().text


@pytest.mark.parametrize("said, left", [
    ("Hey Bolt, what are my tasks", "what are my tasks"), ("hey bolt what are my tasks", "what are my tasks"), ("Bolt, what are my tasks", "what are my tasks"),
    ("Hi Bolt add milk", "add milk"), ("okay bolt add milk", "add milk"), ("Hey bold add milk", "add milk"), ("hey both add milk", "add milk"),
    ("Hey, Bolt! Add milk.", "Add milk."), ("hey volt what is due", "what is due"), ("thank you Bolt", "thank you"), ("good morning, Bolt!", "good morning"),
    ("how are you Bolt?", "how are you"), ("add milk, Bolt", "add milk"), ("hello Bolt", "hello"), ("hello Bolt, add milk", "add milk"), ("Hey Bolt hey Bolt add milk", "add milk"), ("Bolt add milk", "add milk"),
    ("হেই বোল্ট, আজকে আমার কী কাজ আছে", "আজকে আমার কী কাজ আছে"), ("হে বোল্ট আজকে আমার কী কাজ আছে", "আজকে আমার কী কাজ আছে"), ("বোল্ট, দুধ কেনা যোগ করো", "দুধ কেনা যোগ করো"),
    ("এই বোল্ট দুধ কেনা যোগ করো", "দুধ কেনা যোগ করো"), ("হেই বোল্ড দুধ কেনা যোগ করো", "দুধ কেনা যোগ করো"), ("ধন্যবাদ বোল্ট", "ধন্যবাদ"), ("কেমন আছো বোল্ট?", "কেমন আছো"),
    ("hey bolt amar aj ki kaj", "amar aj ki kaj")])
def test_the_name_is_no_part_of_the_words(said, left):
    assert without_name(said) == left


@pytest.mark.parametrize("said", [
    "add buy a bolt cutter", "Bolt the door is a task", "bolt cutters are at home", "remind me to tighten the bolt", "add watch Usain Bolt", "my name is Bolt", "add milk", "yes",
    "hey", "hey bob is here", "দুধ কেনা যোগ করো", "এই বলো কী করব", "a lightning bolt", "I like Bolt", "add a film called Bolt", "বোল্টু আমার ভাই", ""])
def test_other_words_stay_as_they_are(said):
    assert without_name(said) == said


@pytest.mark.parametrize("said", ["Hey Bolt", "Hey Bolt!", "hey, bolt.", "Bolt", "hey bold", "হেই বোল্ট", "এই বোল্ট", "বোল্ট!"])
def test_only_its_name_and_it_listens_on(ask, store, said):
    reply = ask(said)
    assert reply.asks and reply.ours and reply.text and len(store.tasks()) == 1
    assert (lang.of(reply.text) == "bn") == (lang.of(said) == "bn"), reply.text


def test_only_its_name_is_answered_in_the_language_of_the_app(ask, store):
    store.set("language", "bn"), lang.use("bn")
    assert lang.of(ask("Hey Bolt").text) == "bn"


@pytest.mark.parametrize("said", ["Hey Bolt, what are my tasks", "Bolt what are my tasks today", "হেই বোল্ট আজকে আমার কী কাজ আছে", "hey bolt ajke amar ki kaj ache"])
def test_a_question_with_the_name_is_answered(ask, said):
    assert "Call the bank" in ask(said).text


def test_a_job_with_the_name_is_done(ask, store):
    ask("Hey Bolt add buy milk tomorrow at 5 pm")
    assert [x.title for x in store.tasks()][-1] == "Buy milk"


def test_the_name_does_not_lose_a_question_that_waits(ask, store, helper):
    ask("remind me to call Rahim")
    assert helper.is_waiting
    asked = ask("Hey Bolt")
    assert helper.is_waiting and "?" in asked.text
    ask("Bolt, tomorrow")
    assert store.tasks()[-1].day == date(2026, 12, 29)


def test_the_ears_know_that_words_with_the_name_make_sense(helper):
    assert helper.hints().makes_sense("hey bolt what are my tasks") == 2 and helper.hints().makes_sense("Hey Bolt") == 2
    assert "Bolt" in helper.hints().names


def test_what_the_online_ai_answered_is_learned_without_the_name(helper, store):
    helper.remember("Hey Bolt, my name is Rina")
    assert store.get("call_me") == "Rina"


def test_every_brain_knows_its_name():
    from taskmanager import ai, talker
    assert "Bolt" in ai.GUIDE and "Bolt" in talker._RULES["en"] and "বোল্ট" in talker._RULES["bn"]
