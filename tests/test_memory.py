"""The assistant learns from what the person does and says, and changes how it works because of it."""
import sqlite3
from datetime import date, datetime, time, timedelta

import pytest

from taskmanager.assistant import Assistant
from taskmanager.device import Device
from taskmanager.repeat import Repeat
from taskmanager.store import Store


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now

    def later(self, **much):
        self.now += timedelta(**much)


class Phone(Device):
    can = {"maps", "call", "contacts"}

    def __init__(self):
        self.done = []

    def contacts(self, name):
        return [("Ayesha Begum", "0171")] if name.lower() == "ayesha" else [("আয়েশা", "0171")] if name == "আয়েশা" else []

    def call(self, number):
        self.done.append(("call", number))

    def show(self, page):
        self.done.append(page)


@pytest.fixture
def clock(now):
    return Clock(now)


@pytest.fixture
def phone():
    return Phone()


@pytest.fixture
def helper(store, clock, phone):
    return Assistant(store, clock, phone)


@pytest.fixture
def ask(helper):
    return lambda *said: [helper.hear(s) for s in said][-1]


def section(store, task=None):
    task = task or max(store.tasks(), key=lambda x: x.id)
    return next(s.name for s in store.sections() if s.id == task.section_id)


def newest(store):
    return max(store.tasks(), key=lambda x: x.id)


# ---------------------------------------------------------------- where a task goes

def test_puts_a_task_where_the_same_one_went_before(ask, store):
    ask("add buy milk tomorrow in personal", "add buy milk on friday")
    assert section(store) == "Personal"


def test_puts_a_task_where_similar_ones_went_and_says_why(ask, store):
    ask("add buy milk tomorrow in personal")
    reply = ask("add buy eggs tomorrow")
    assert section(store) == "Personal"
    assert "to Personal" in reply.text and "because of Buy milk" in reply.text


def test_the_section_they_name_always_wins(ask, store):
    ask("add buy milk tomorrow in personal", "add buy printer paper tomorrow in office")
    assert section(store) == "Office"


def test_a_task_nobody_placed_teaches_nothing(ask, store):
    ask("add buy milk tomorrow")  # went to Office only because that is the first section
    store.add_section("Shopping")
    ask("add buy pens tomorrow in shopping")
    ask("add buy eggs tomorrow")
    assert section(store) == "Shopping"


def test_moving_a_task_on_the_screen_teaches_it(ask, store):
    ask("add buy milk tomorrow")
    personal = store.sections()[1]
    store.update_task(newest(store).id, section_id=personal.id)
    ask("add buy eggs tomorrow")
    assert section(store) == "Personal"


def test_a_telling_word_beats_the_newest_choice(ask, store):
    ask("add call the bank tomorrow in office", "add call mum tomorrow in personal", "add call the bank manager tomorrow")
    assert section(store) == "Office", "both have call, but only one has bank"
    ask("add call mum again on friday")
    assert section(store) == "Personal"


def test_the_newest_choice_wins_when_a_word_points_both_ways(ask, store):
    ask("add buy the domain tomorrow in office", "add buy milk tomorrow in personal", "add buy eggs tomorrow")
    assert section(store) == "Personal"
    ask("add buy paper tomorrow in office", "add buy pens tomorrow")
    assert section(store) == "Office"


def test_says_nothing_about_the_place_where_everything_goes_anyway(ask, store):
    ask("add call the bank tomorrow in office")
    assert "because" not in ask("add call the plumbing people tomorrow").text and section(store) == "Office"


def test_a_verb_alone_does_not_say_where_it_goes(ask, store):
    ask("add call the bank tomorrow in office")
    assert "because" not in ask("add call mum tomorrow").text and section(store) == "Personal"


def test_one_exception_does_not_undo_a_habit(ask, store):
    ask(*[f"add buy {x} tomorrow in office" for x in ("paper", "pens", "ink")], "add buy milk tomorrow in personal", "add buy toner tomorrow")
    assert section(store) == "Office"


def test_never_falls_back_to_a_section_that_makes_no_sense(ask, store):
    store.add_section("Market")
    ask("add buy fish tomorrow in market", "add buy milk tomorrow in personal", "add buy eggs tomorrow")
    assert section(store) in ("Personal", "Market")


def test_follows_when_they_change_their_mind(ask, store):
    ask(*["add buy milk tomorrow in personal"] * 3)
    store.add_section("Shopping")
    ask("add buy milk tomorrow in shopping", "add buy milk on friday")
    assert section(store) == "Shopping"


def test_deleting_a_section_does_not_teach_the_one_its_tasks_move_to(ask, store):
    gym = store.add_section("Gym")
    ask("add lift weights tomorrow in gym")
    store.delete_section(gym.id)
    store.add_section("Sport")
    ask("add lift boxes tomorrow in sport", "add lift bags tomorrow")
    assert section(store) == "Sport"


def test_works_in_bangla(ask, store):
    ask("কাল সকাল ৯টায় ব্যক্তিগত বিভাগে দুধ কেনা যোগ করো")
    assert section(store) == "Personal"
    reply = ask("কাল সকাল ১০টায় ডিম কেনা যোগ করো")
    assert section(store) == "Personal" and "দুধ কেনা" in reply.text


# ---------------------------------------------------------------- putting it right by voice

@pytest.mark.parametrize("said", ["no, personal", "put it in personal", "it belongs in personal", "move it to personal",
                                  "that's personal", "no, put it in my personal section", "move send flowers to personal"])
def test_one_word_puts_it_in_another_section(ask, store, said):
    ask("add send flowers tomorrow")
    reply = ask(said)
    assert section(store) == "Personal" and "Personal" in reply.text and len(store.tasks()) == 1
    ask("add send flowers on friday")
    assert section(store) == "Personal", "and it remembers"


@pytest.mark.parametrize("said, when", [("no, at 7 pm", (date(2026, 12, 29), time(19))), ("make it 7 pm", (date(2026, 12, 29), time(19))),
                                        ("change it to friday at 9 am", (date(2027, 1, 1), time(9))), ("no, friday", (date(2027, 1, 1), time(17)))])
def test_one_word_changes_the_time(ask, store, said, when):
    ask("add call mum tomorrow at 5 pm")
    ask(said)
    assert (newest(store).day, newest(store).time) == when and len(store.tasks()) == 1


@pytest.mark.parametrize("said", ["না, ব্যক্তিগত", "এটা ব্যক্তিগত বিভাগে রাখো", "ওটা ব্যক্তিগত তালিকায় দাও"])
def test_puts_it_right_in_bangla(ask, store, said):
    ask("কাল বিকেল ৫টায় ফুল পাঠানো যোগ করো")
    ask(said)
    assert section(store) == "Personal" and len(store.tasks()) == 1


def test_no_to_a_guessed_section_asks_where(ask, store):
    ask("add buy milk tomorrow in personal")
    store.add_section("Shopping")
    ask("add buy eggs tomorrow")
    reply = ask("no")
    assert reply.choices == ("Office", "Shopping")
    assert ask("Shopping").text == "Buy eggs is in Shopping now."
    assert section(store) == "Shopping"


def test_puts_it_right_before_there_is_a_day(ask, store):
    ask("add send flowers")
    reply = ask("no, personal")
    assert section(store) == "Personal" and "When is it due?" in reply.text
    ask("tomorrow at 5 pm")
    assert (newest(store).day, newest(store).time) == (date(2026, 12, 29), time(17))


def test_a_plain_no_still_just_ends_the_talk(ask):
    ask("add call mum tomorrow at 5 pm")
    assert ask("no").rest


def test_makes_a_section_that_is_missing_when_moving_there(ask, store):
    ask("add call mum tomorrow at 5 pm", "move call mum to the family section", "yes")
    assert section(store) == "Family"


def test_it_means_the_last_task(ask, store):
    ask("add call mum tomorrow at 5 pm", "add send report tomorrow at 9 am in office")
    ask("move it to friday")
    assert newest(store).day == date(2027, 1, 1)
    ask("delete it", "yes")
    assert [x.title for x in store.tasks()] == ["Call mum"]


# ---------------------------------------------------------------- their usual time

def test_uses_the_usual_time_and_says_so(ask, store, clock):
    ask("add gym tomorrow at 6 pm")
    clock.later(days=2)
    ask("add gym tomorrow at 6 pm")
    clock.later(days=5)
    reply = ask("add gym tomorrow")
    assert newest(store).time == time(18)
    assert "6 PM" in reply.text and "usual time" in reply.text


def test_uses_it_when_only_a_day_is_the_answer(ask, store, clock):
    ask("add gym tomorrow at 6 pm", "add gym on friday at 6 pm")
    ask("add gym", "on saturday")
    assert (newest(store).day, newest(store).time) == (date(2027, 1, 2), time(18))


def test_one_time_is_not_a_habit(ask, store):
    ask("add gym tomorrow at 6 pm", "add gym on friday")
    assert newest(store).time is None


def test_no_usual_time_that_has_already_passed(ask, store, clock):
    ask("add gym tomorrow at 9 am", "add gym on friday at 9 am", "add gym today")  # it is 10 o'clock
    assert newest(store).time is None


def test_no_takes_the_guess_back_and_twice_ends_it(ask, store):
    ask("add gym tomorrow at 6 pm", "add gym on thursday at 6 pm")
    ask("add gym on 3 january", "no")
    assert newest(store).time is None
    ask("add gym on 8 january", "no time")
    assert newest(store).time is None
    ask("add gym on 10 january")
    assert newest(store).time is None


def test_moves_with_a_new_habit(ask, store):
    ask("add gym tomorrow at 6 pm", "add gym on wednesday at 6 pm", "add gym on thursday at 7 am", "add gym on friday at 7 am",
        "add gym on saturday")
    assert newest(store).time == time(7)


# ---------------------------------------------------------------- things that come round

def add_weekly(ask, clock, title, times, days=7):
    for _ in range(times):
        reply = ask(f"add {title} today at 6 pm")
        clock.later(days=days)
    clock.later(days=-days)
    return reply


def test_offers_to_repeat_what_comes_every_week(ask, store, clock):
    reply = add_weekly(ask, clock, "water the plants", 3)
    assert "every Monday" in reply.text and reply.choices == ("Yes", "No")
    ask("yes")
    assert newest(store).repeat == Repeat(1, "week", (0,))


def test_offers_every_day_and_every_month(ask, store, clock):
    assert "every day" in add_weekly(ask, clock, "take pills", 3, days=1).text
    ask("no")
    clock.now = datetime(2027, 3, 5, 10)
    for month in (3, 4, 5):
        clock.now = datetime(2027, month, 5, 10)
        reply = ask("add pay rent today at 6 pm")
    assert "every month" in reply.text


def test_does_not_ask_again_after_no(ask, store, clock):
    add_weekly(ask, clock, "water the plants", 3)
    assert ask("no").text == "Okay, just this once."
    clock.later(days=7)
    assert not add_weekly(ask, clock, "water the plants", 2).choices


def test_no_offer_for_something_irregular_or_already_repeating(ask, store, clock):
    ask("add water the plants every monday at 6 pm")
    assert not add_weekly(ask, clock, "water the plants", 3).choices
    for gap in (1, 4, 2):
        reply = ask("add call sara today at 6 pm")
        clock.later(days=gap)
    assert not reply.choices


# ---------------------------------------------------------------- words they teach

@pytest.mark.parametrize("lesson", ["when I say chill time, turn on dark mode", "When I say “chill time”, I mean turn on dark mode.",
                                    "chill time means turn on dark mode", "if I say chill time turn on dark mode",
                                    "remember that chill time means turn on dark mode"])
def test_learns_a_command_of_their_own(ask, store, lesson):
    assert "chill time" in ask(lesson).text
    store.set("background", "mist")
    assert ask("Chill time!").text == "Dark background on."


def test_learns_who_and_where(ask, phone):
    ask("mum means Ayesha", "call mum", "yes")
    assert phone.done == [("call", "0171")]
    ask("my office is at Gulshan 2", "take me to my office")
    assert "Gulshan" in phone.done[-1]


def test_learns_in_bangla(ask, store, phone):
    assert "আরাম" in ask("আমি আরাম বললে ডার্ক মোড চালু করো").text
    store.set("background", "mist")
    assert ask("আরাম").text == "ডার্ক ব্যাকগ্রাউন্ড চালু করেছি।"
    ask("আমার মায়ের নাম আয়েশা", "মাকে কল করো", "হ্যাঁ")
    assert phone.done == [("call", "0171")]


def test_a_new_meaning_replaces_the_old_one(ask, store):
    ask("chill time means turn on dark mode", "chill time means open the calendar")
    assert ask("chill time").open == "calendar"


@pytest.mark.parametrize("said", ["yes means no", "my report is due on friday", "my task is late", "my boss is late", "what does this mean",
                                  "add find out what this means tomorrow", "এর মানে কী"])
def test_not_everything_is_a_lesson(ask, store, said):
    ask(said)
    assert not store.taught()


@pytest.mark.parametrize("said, title", [
    ("forget the meeting tomorrow", "Forget the meeting"), ("remember to call the bank tomorrow", "Call the bank"),
    ("আমার ডাক্তারের নাম জিজ্ঞেস করা কাল যোগ করো", "ডাক্তারের নাম জিজ্ঞেস করা"), ("বস বললে রিপোর্ট পাঠাব কাল", "বস বললে রিপোর্ট পাঠানো"),
    ("আমার বাসা হলো কাল পরিষ্কার করা", "বাসা হলো পরিষ্কার করা")])
def test_a_task_with_a_day_stays_a_task(ask, store, said, title):
    ask(said)
    assert [x.title for x in store.tasks()] == [title] and not store.taught()


@pytest.mark.parametrize("said", ["my boss is Karim", "my boss is called karim", "remember that my boss is Karim"])
def test_learns_who_someone_is(ask, store, said):
    ask(said)
    assert [(a, b.lower()) for a, b in store.told()] == [("name of boss", "my boss's name is karim")]


def test_offers_to_remember_after_they_say_it_another_way(ask, store):
    ask("add call mum tomorrow at 5 pm", "gimme the lowdown")
    reply = ask("what are my dues")
    assert "1 pending task" in reply.text and "gimme the lowdown" in reply.text and reply.choices == ("Yes", "No")
    ask("yes")
    assert "1 pending task" in ask("Gimme the low down").text, "nearly the same words will do"


def test_does_not_remember_after_no(ask, store):
    ask("gimme the lowdown", "what are my dues", "no")
    assert not store.taught()


# ---------------------------------------------------------------- names it hears wrong

def test_learns_a_name_that_was_put_right_twice(ask, store):
    for day in ("tomorrow", "friday"):
        ask(f"add call rohim {day} at 5 pm")
        store.update_task(newest(store).id, title="Call Rahim")
    ask("add email rohim on saturday at 5 pm")
    assert newest(store).title == "Email Rahim"


def test_once_is_not_enough_to_change_their_words(ask, store):
    ask("add call mom tomorrow at 5 pm")
    store.update_task(newest(store).id, title="Call Tom")
    ask("add call mom on friday at 5 pm")
    assert newest(store).title == "Call mom"


# ---------------------------------------------------------------- the person

def test_calls_them_by_their_name(ask, helper):
    assert "Rafi" in ask("call me Rafi").text
    assert ask("hello").text.startswith("Good morning, Rafi!")
    assert "Rafi" in ask("what's my name").text
    ask("আমার নাম রাফি")
    assert ask("হ্যালো").text.startswith("সুপ্রভাত, রাফি!")


@pytest.mark.parametrize("said, name", [
    ("আমাকে রাফি বলে ডাকো", "রাফি"), ("আমাকে রাফি নামে ডাকবে", "রাফি"), ("আমাকে রাফি ডাকো", "রাফি"), ("আমার নাম রাফি", "রাফি"),
    ("আমাকে ফাহিম ভাই বলে ডাকবেন", "ফাহিম ভাই"), ("you can call me Rafi", "Rafi"), ("my name is Rafi", "Rafi")])
def test_only_the_name_is_the_name(ask, store, said, name):
    ask(said)
    assert store.get("call_me") == name


@pytest.mark.parametrize("said", ["call me back", "call me a taxi", "call me tomorrow at 5 pm"])
def test_a_name_is_a_name(ask, store, said):
    ask(said)
    assert store.get("call_me") == ""


def test_shorter_answers_when_they_like_that(ask, store):
    for n in range(5):
        ask(f"add job {'abcde'[n]} tomorrow at {n + 1} pm")
    ask("keep it short")
    assert ask("add call mum tomorrow at 5 pm").text == "Added Call mum to Personal, tomorrow at 5 PM."
    assert "4 more" in ask("what are my dues").text
    ask("give me longer answers")
    assert "I'll remind you" in ask("add call dad tomorrow at 5 pm").text


# ---------------------------------------------------------------- what they ask

def test_their_own_questions_come_first(ask, helper):
    before = helper.suggestions()
    ask("what is late", "what is late", "what do I have tomorrow")
    assert helper.suggestions()[0] == "What is late" and len(helper.suggestions()) == len(before)
    assert "What do I have tomorrow" not in helper.suggestions(), "once is not a habit"


def test_hello_answers_what_they_always_ask_first(ask, helper, clock):
    ask("add call mum on friday at 5 pm")
    for _ in range(3):
        ask("what are my dues", "what is late")
        clock.later(days=1)
    hello = helper.hello()
    assert "1 pending task" in hello.text and hello.tasks
    clock.later(days=1)
    assert "1 pending task" in helper.hello().text, "answering it early does not break the habit"


def test_hello_stays_the_same_without_a_habit(ask, helper, clock):
    ask("what are my dues")
    clock.later(days=1)
    assert helper.hello().text == "Good morning! Nothing due today. What can I do for you?"


# ---------------------------------------------------------------- seeing it, and forgetting it

def teach_all(ask, store, clock):
    ask("call me Rafi", "chill time means turn on dark mode", "add buy milk tomorrow at 9 am in personal",
        "add gym tomorrow at 6 pm", "add gym on friday at 6 pm")
    for day in ("tomorrow", "friday"):
        ask(f"add call rohim {day} at 5 pm")
        store.update_task(newest(store).id, title="Call Rahim")
    for _ in range(3):
        ask("what are my dues", "what are my dues")
        clock.later(days=1)


def test_tells_what_it_has_learned(ask, helper, store, clock):
    assert ask("what have you learned about me").text.startswith("Nothing yet")
    teach_all(ask, store, clock)
    said = [f.text for f in helper.memory.facts()]
    for part in ("Rafi", "chill time", "Personal", "Gym", "Rahim", "What are my dues"):
        assert any(part in x for x in said), (part, said)
    assert "Rafi" in ask("what do you know about me").text
    assert "রাফি" not in ask("আমার সম্পর্কে কী জানো").text and "Rafi" in ask("তুমি কী কী শিখেছ").text


def test_each_thing_can_be_forgotten_alone(ask, helper, store, clock):
    teach_all(ask, store, clock)
    while facts := helper.memory.facts():
        facts[0].forget()
        left = [f.text for f in helper.memory.facts()]
        assert left == [f.text for f in facts[1:]]
    ask("add gym on saturday", "add blue paint on saturday")
    assert newest(store).time is None and section(store) == "Office"
    assert len(store.tasks()) == 7, "the tasks themselves stay"


def test_forgets_everything_when_asked_twice(ask, helper, store, clock):
    teach_all(ask, store, clock)
    assert ask("forget everything you learned").choices == ("Yes", "No")
    assert helper.memory.facts()
    ask("yes")
    assert not helper.memory.facts() and store.tasks()


def test_forgets_one_word(ask, store):
    ask("chill time means turn on dark mode")
    assert "chill time" in ask("forget chill time").text
    assert not store.taught()


def test_learns_again_after_forgetting(ask, helper, store):
    ask("add buy milk tomorrow in personal", "forget everything you learned", "yes", "add blue paint tomorrow")
    assert section(store) == "Office"
    ask("add blue paint tomorrow in personal", "add blue pens on friday")
    assert section(store) == "Personal"


def test_learning_can_be_switched_off(ask, helper, store, clock):
    teach_all(ask, store, clock)
    store.set("learn", False)
    ask("add gym on saturday", "add buy eggs on saturday")
    assert newest(store).time is None and section(store) == "Office"
    ask("chill time")
    assert store.get("background") != "mist", "what they said in so many words still counts"
    ask("gimme the lowdown")
    assert not ask("what are my dues").choices


# ---------------------------------------------------------------- it lasts

def test_it_is_all_there_the_next_day(tmp_path, clock):
    store = Store(tmp_path / "a.db")
    for said in ("add buy milk tomorrow in personal", "chill time means turn on dark mode", "call me Rafi"):
        Assistant(store, clock).hear(said)
    store.close()
    store = Store(tmp_path / "a.db")
    helper = Assistant(store, clock)
    helper.hear("add buy eggs tomorrow")
    assert section(store) == "Personal" and helper.hear("chill time").text == "Dark background on."
    assert "Rafi" in helper.hear("hello").text


def test_opens_tasks_saved_by_an_older_version(tmp_path, clock):
    path = tmp_path / "old.db"
    Store(path).close()
    db = sqlite3.connect(path)
    with db:
        for table in ("taught", "asked", "forgotten"):
            db.execute(f"DROP TABLE {table}")
        db.execute("ALTER TABLE tasks DROP COLUMN placed")
        db.execute("ALTER TABLE tasks DROP COLUMN heard")
        db.execute("INSERT INTO tasks (title, section_id, timed_at) VALUES ('Old one', 1, '2026-12-01T10:00:00')")
    db.close()
    store = Store(path)
    assert [x.title for x in store.tasks()] == ["Old one"]
    Assistant(store, clock).hear("add buy milk tomorrow in personal")
    assert section(store) == "Personal"


def test_stays_quick_with_years_of_tasks(store, clock):
    import time as watch
    with store.db:
        store.db.executemany("INSERT INTO tasks (title, section_id, timed_at, placed, day, time, done_at) VALUES (?, ?, ?, 1, ?, ?, ?)",
                             [(f"Job {n % 97} for client {n % 41}", 1 + n % 2, "2026-01-01T10:00:00", "2026-01-01", "10:00",
                               "2026-01-01T10:00:00") for n in range(5000)])
    helper = Assistant(store, clock)
    start = watch.perf_counter()
    helper.hear("add job 5 for client 3 tomorrow")
    assert watch.perf_counter() - start < .5


def test_a_noun_says_more_than_a_verb_about_where_it_goes(store, now):
    office, personal = store.sections()
    store.add_task("Read a book", section_id=personal.id, now=now)
    store.add_task("Write the home page", section_id=office.id, now=now)
    Assistant(store, clock=lambda: now).hear("add a task write a book")
    assert {x.title: x.section_id for x in store.tasks()}["Write a book"] == personal.id
