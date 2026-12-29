"""Whole sentences the way people say them, with everything around the point that people also say."""

from datetime import date, time

import pytest

from taskmanager.assistant import Assistant

TODAY, TOMORROW = date(2026, 12, 28), date(2026, 12, 29)


@pytest.fixture
def ask(store, now):
    office, personal = store.sections()
    for title, place, day, at in (
            ("Send invoice to Karim", office, date(2026, 12, 27), None), ("Call the bank", office, TODAY, time(15)), ("Gym", personal, TODAY, time(18, 30)),
            ("Take medicine", personal, TODAY, time(21)), ("Meeting with Rahim", office, date(2026, 12, 30), time(11)), ("Renew passport", personal, date(2027, 1, 13), None)):
        store.add_task(title, section_id=place.id, day=day, time=at, now=now)
    return Assistant(store, clock=lambda: now).hear


def the_new_one(store):
    return max(store.tasks(), key=lambda x: x.id)


@pytest.mark.parametrize("said, title, day, at", [
    ("I should really buy some groceries on the way home", "Buy some groceries on the way home", None, None),
    ("tomorrow morning I'm meeting Sadia for breakfast", "Meeting Sadia for breakfast", TOMORROW, time(9)),
    ("could you set something up for paying the electricity bill on the tenth", "Paying the electricity bill", date(2027, 1, 10), None),
    ("um I think I need to talk to my boss about leave on Sunday", "Talk to my boss about leave", date(2027, 1, 3), None),
    ("I guess I have to call the plumber tomorrow at 4 pm", "Call the plumber", TOMORROW, time(16)),
    ("I was thinking we should visit grandma on Sunday", "Visit grandma", date(2027, 1, 3), None),
    ("oh and by the way I have to return the book tomorrow", "Return the book", TOMORROW, None),
    ("চাল শেষ হয়ে গেছে, কিনতে হবে", "চাল কেনা", None, None),
    ("প্রতি মাসের দশ তারিখে বাসা ভাড়া দিতে হয়", "বাসা ভাড়া দেওয়া", date(2027, 1, 10), None),
    ("কালকের মধ্যে রিপোর্টটা জমা দিতে হবে", "রিপোর্টটা জমা দেওয়া", TOMORROW, None),
    ("ma ke raat e phone korte hobe mone koriye dio", "Ma ke phone kora", TODAY, time(20)),
])
def test_adds_what_was_meant_and_not_the_words_around_it(ask, store, said, title, day, at):
    reply = ask(said)
    task = the_new_one(store)
    assert (task.title, task.day, task.time) == (title, day, at), reply.text
    assert len(store.tasks()) == 7


@pytest.mark.parametrize("said, title, day, at", [
    ("the meeting is at 12 not 11", "Meeting with Rahim", date(2026, 12, 30), time(12)),
    ("the gym is at 7 not 6:30", "Gym", TODAY, time(19)),
    ("actually the bank call is tomorrow", "Call the bank", TOMORROW, time(15)),
    ("I can't make it to the gym today, move it to tomorrow", "Gym", TOMORROW, time(18, 30)),
    ("I can't go to the gym today, let's do it tomorrow", "Gym", TOMORROW, time(18, 30)),
    ("আজকে জিমে যেতে পারব না, কালকে দাও", "Gym", TOMORROW, time(18, 30)),
    ("আজকে জিমে যেতে পারছি না, কালকে যাব", "Gym", TOMORROW, time(18, 30)),
])
def test_moves_what_was_meant(ask, store, said, title, day, at):
    reply = ask(said)
    task = next(x for x in store.tasks() if x.title == title)
    assert (task.day, task.time) == (day, at), reply.text
    assert len(store.tasks()) == 6 and "still on your list" not in reply.text and len(reply.text) < 120


@pytest.mark.parametrize("said, answer", [
    ("what's the most important thing right now", "Start with Send invoice to Karim"),
    ("what is most urgent", "Start with Send invoice to Karim"),
    ("সবচেয়ে জরুরি কাজ কোনটা", "Send invoice to Karim"),
    ("কোন কাজটা সবচেয়ে গুরুত্বপূর্ণ", "Send invoice to Karim"),
    ("how busy is my week", "4 tasks in the next 7 days"),
    ("what does my week look like", "4 tasks in the next 7 days"),
    ("good morning how are you", "I'm well"),
    ("hey how are you doing", "I'm well"),
    ("what can you do for me", "You can say"),
    ("so what all can you do", "You can say"),
    ("no I meant tomorrow", "say it again"),
])
def test_answers_what_was_asked(ask, store, said, answer):
    assert answer in ask(said).text and len(store.tasks()) == 6


def test_a_correction_after_adding(ask, store):
    ask("add buy milk today")
    ask("no I meant tomorrow")
    assert the_new_one(store).title == "Buy milk" and the_new_one(store).day == TOMORROW and len(store.tasks()) == 7


def test_a_sentence_it_cannot_place_can_become_a_task(ask, store):
    reply = ask("we're running out of rice")
    assert reply.choices and len(store.tasks()) == 6
    ask("yes")
    assert "rice" in the_new_one(store).title and len(store.tasks()) == 7
