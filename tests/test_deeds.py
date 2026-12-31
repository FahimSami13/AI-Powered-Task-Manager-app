"""Longer talks with the assistant: which one, undo, that was wrong, several things at once, and words it does not know."""
from datetime import date, datetime, time, timedelta

import pytest

from taskmanager import banglish
from taskmanager.assistant import Assistant
from taskmanager.repeat import Repeat
from taskmanager.store import Store

NOW = datetime(2026, 12, 28, 10, 0)  # a Monday
TODAY = NOW.date()


@pytest.fixture
def store():
    return Store(":memory:")


@pytest.fixture
def helper(store):
    return Assistant(store, clock=lambda: NOW)


def titles(store):
    return sorted(x.title for x in store.tasks())


# ---------------------------------------------------------------- which one

@pytest.mark.parametrize("answer, left", [
    ("the first one", ["Call Rahim"]), ("second", ["Call Karim"]), ("Karim", ["Call Rahim"]), ("Call Rahim, tomorrow", ["Call Karim"]), ("the one tomorrow", ["Call Karim"]),
    ("no", ["Call Karim", "Call Rahim"])])
def test_asks_which_one_when_two_fit(helper, store, answer, left):
    store.add_task("Call Karim", day=TODAY)
    store.add_task("Call Rahim", day=TODAY + timedelta(1))
    asked = helper.hear("I made the call")
    assert asked.text.startswith("Which one do you mean? ") and all(x in asked.text for x in asked.choices) and len(asked.choices) == 2 and store.tasks(done=True) == []
    helper.hear(answer)
    assert titles(store) == left


def test_another_command_is_fine_while_it_asks_which_one(helper, store):
    store.add_task("Call Karim", day=TODAY)
    store.add_task("Call Rahim", day=TODAY)
    helper.hear("I made the call")
    helper.hear("add buy milk")
    assert titles(store) == ["Buy milk", "Call Karim", "Call Rahim"]


# ---------------------------------------------------------------- taking things back

@pytest.mark.parametrize("command", ["add buy milk", "I called the bank", "move the bank call to Friday", "rename call the bank to visit the bank",
                                     "make a section called Family", "move everything to tomorrow", "add milk and delete call the bank"])
def test_undo_takes_back_the_last_change(helper, store, command):
    store.add_task("Call the bank", day=TODAY, time=time(15))
    before = store.picture()
    helper.hear(command)
    assert store.picture() != before
    assert helper.hear("undo that").text == "Okay, I took that back."
    assert store.picture() == before
    assert helper.hear("undo").text == "There is nothing to undo."


def test_undo_after_deleting_brings_the_task_back(helper, store):
    store.add_task("Call the bank", day=TODAY)
    helper.hear("delete the bank call")
    helper.hear("yes")
    assert titles(store) == []
    helper.hear("bring it back")
    assert titles(store) == ["Call the bank"]


def test_undo_leaves_later_changes_alone(helper, store):
    helper.hear("add buy milk tomorrow")
    other = store.add_task("Made on the screen")
    helper.hear("undo")
    assert [x.id for x in store.tasks()] == [other.id]


def test_says_sorry_when_it_was_wrong(helper, store):
    helper.hear("add buy milk tomorrow")
    assert helper.hear("that's not what I said").text == "Sorry about that. Should I undo it?"
    assert helper.hear("yes").text == "Okay, I took that back. What did you want me to do?"
    assert store.tasks() == []


def test_undo_in_bangla(helper, store):
    helper.hear("দুধ কিনতে হবে কাল")
    assert titles(store) == ["দুধ কেনা"]
    assert helper.hear("ওটা ফিরিয়ে আনো").text == "ঠিক আছে, আগের মতো করে দিয়েছি।"
    assert store.tasks() == []


# ---------------------------------------------------------------- more than one thing at once

def test_two_commands_in_one_sentence(helper, store):
    store.add_task("Call the bank", day=TODAY)
    reply = helper.hear("I called the bank and add buy milk tomorrow at 5")
    assert [(x.title, x.day, x.time) for x in store.tasks()] == [("Buy milk", TODAY + timedelta(1), time(17))]
    assert [x.title for x in store.tasks(done=True)] == ["Call the bank"] and "Buy milk" in reply.text and "Call the bank" in reply.text


def test_a_day_at_the_end_is_for_all_of_them(helper, store):
    helper.hear("call the plumber and pay the rent tomorrow")
    assert [(x.title, x.day) for x in store.tasks()] == [("Call the plumber", TODAY + timedelta(1)), ("Pay the rent", TODAY + timedelta(1))]


@pytest.mark.parametrize("one", ["buy bread and butter", "meeting with Karim and Rahim tomorrow", "add go to the shop and buy milk", "call mum and ask her about Friday",
                                 "add wash and iron the clothes", "চাল আর ডাল কেনা", "মা আর বাবাকে ফোন করতে হবে"])
def test_one_thing_stays_one_thing(helper, store, one):
    helper.hear(one)
    assert len(store.tasks()) == 1


def test_tick_off_everything_asks_first(helper, store):
    for name in ("Call the bank", "Buy milk"):
        store.add_task(name, day=TODAY)
    assert helper.hear("mark everything as done").text == "Tick off all 2 tasks?"
    assert len(store.tasks()) == 2
    helper.hear("yes")
    assert store.tasks() == []


def test_delete_all_asks_first(helper, store):
    store.add_task("Call the bank", day=TODAY)
    store.add_task("Buy milk", day=TODAY + timedelta(1))
    assert helper.hear("delete all tasks for today").text == "Delete 1 task: Call the bank?"
    helper.hear("no")
    assert len(store.tasks()) == 2
    helper.hear("delete all tasks for today")
    helper.hear("yes")
    assert titles(store) == ["Buy milk"]


def test_moving_everything_leaves_what_repeats(helper, store):
    store.add_task("Take medicine", day=TODAY, repeat=Repeat())
    store.add_task("Call the bank", day=TODAY, time=time(15))
    reply = helper.hear("move everything from today to tomorrow")
    assert reply.text == "Moved 1 task to tomorrow: Call the bank. The ones that repeat stay as they are."
    assert {x.title: x.day for x in store.tasks()} == {"Take medicine": TODAY, "Call the bank": TODAY + timedelta(1)}


# ---------------------------------------------------------------- it says what it heard, never an example of its own

@pytest.mark.parametrize("said", ["purple monkey dishwasher", "the blue paper boat", "আকাশের নীল বেলুন"])
def test_words_it_does_not_know_are_repeated_and_nothing_is_done(helper, store, said):
    reply = helper.hear(said)
    assert said.removeprefix("the ") in reply.text and store.tasks() == [] and len(reply.choices) == 2
    helper.hear("না" if "আ" in said else "no")
    assert store.tasks() == []


def test_unknown_words_become_a_task_after_yes(helper, store):
    helper.hear("purple monkey dishwasher")
    helper.hear("yes")
    assert titles(store) == ["Purple monkey dishwasher"]


def test_saying_it_in_other_words_instead_of_yes_or_no(helper, store):
    helper.hear("purple monkey dishwasher")
    helper.hear("add buy milk tomorrow")
    assert titles(store) == ["Buy milk"]


def test_says_it_again(helper, store):
    store.add_task("Call the bank", day=TODAY)
    first = helper.hear("what do I have today")
    assert helper.hear("say that again").text == first.text


# ---------------------------------------------------------------- one task

def test_did_i_do_it(helper, store):
    store.add_task("Call the bank", day=TODAY, time=time(15))
    assert helper.hear("did I call the bank").text == "Call the bank is still open. It is due today at 3 PM."
    helper.hear("I called the bank")
    assert helper.hear("did I call the bank").text == "Yes, Call the bank is done."
    assert helper.hear("I called the bank").text == "Call the bank is already done."
    assert helper.hear("I haven't called the bank yet").text == "Okay, Call the bank is back on your list."
    assert titles(store) == ["Call the bank"]


@pytest.mark.parametrize("question", ["did I call the bank", "have you done the bank call", "is the bank call done", "was the bank called", "should I call the bank",
    "do I have to call the bank", "has the bank call been moved", "did I delete the bank call", "is the bank call cancelled", "ব্যাংকে ফোন করেছি কি", "bank e phone korechi ki"])
def test_a_question_never_changes_a_task(helper, store, question):
    store.add_task("Call the bank" if question.isascii() else "ব্যাংকে ফোন করা", day=TODAY, time=time(15))
    before = store.picture()
    reply = helper.hear(question)
    assert store.picture() == before and "Google" not in reply.text


def test_what_did_i_finish(helper, store):
    assert helper.hear("what have I done today").text == "You have not ticked anything off today."
    store.set_done(store.add_task("Buy milk").id, True, now=NOW)
    assert helper.hear("what have I done today").text == "You finished 1 task today: Buy milk."
    assert helper.hear("আজ কী কী শেষ করেছি").text == "আজ ১টি কাজ শেষ করেছেন: Buy milk।"


def test_moving_by_an_hour_without_a_time_asks_when(helper, store):
    store.add_task("Call the bank", day=TODAY)
    assert helper.hear("push the bank call by one hour").text == "When should I move Call the bank to?"


def test_the_time_and_the_date(helper):
    assert helper.hear("what time is it").text == "It is 10 AM."
    assert helper.hear("what's the date today").text == "Today is Monday, December 28."
    assert helper.hear("এখন কয়টা বাজে").text == "এখন সকাল ১০টা।"


# ---------------------------------------------------------------- Bangla in English letters

@pytest.mark.parametrize("said, is_bangla", [
    ("dudh kinte hobe", True), ("ajke ki ki kaj ache", True), ("bank e call korte hobe", True), ("dhonnobad", True), ("na", True), ("leg day shesh", True),
    ("call the bank", False), ("add a meeting with Kora tomorrow", False), ("no", False), ("buy milk", False), ("remind me to call Rakhi at 5", False), ("switch to Bangla", False),
    ("pay the bill at the same time", False), ("take the bags home", False), ("book a table", False), ("eat", False), ("ব্যাংকে phone", False)])
def test_knows_bangla_in_english_letters(said, is_bangla):
    assert banglish.is_it(said) == is_bangla


def test_the_task_keeps_the_letters_they_typed(helper, store):
    reply = helper.hear("kalke sokal 9 tay daktar er kache jete hobe")
    task = store.tasks()[0]
    assert (task.title, task.day, task.time) == ("Daktar er kache jawa", TODAY + timedelta(1), time(9))
    assert "যোগ করেছি" in reply.text


def test_a_name_heard_a_little_wrong_is_still_found(helper, store):
    store.add_task("Call Kareem about the invoice", day=date(2026, 12, 30))
    helper.hear("I have called Karim about the invois")
    assert [x.title for x in store.tasks(done=True)] == ["Call Kareem about the invoice"]
