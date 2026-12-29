"""Every morning Bolt reads out all the tasks of the day by itself, unless that is switched off."""

import json
from datetime import date, datetime, time, timedelta

import pytest

from taskmanager import lang
from taskmanager.assistant import Assistant
from taskmanager.phone import Alarms, Sounds
from taskmanager.reminders import due_now, spoken_text, switch_morning, upcoming
from taskmanager.repeat import Repeat

MONDAY, TUESDAY = date(2026, 12, 28), date(2026, 12, 29)
AT_NINE = datetime(2026, 12, 29, 9, 0)


def said_at(store, now, at):
    return [spoken_text(r, r.at) for r in upcoming(store, now) if r.at == at]


@pytest.fixture
def day(store, now):
    store.add_task("Buy milk", day=TUESDAY, now=now)
    store.add_task("Meeting with boss", day=TUESDAY, time=time(15), now=now)
    store.add_task("Call mum", day=TUESDAY, time=time(11), now=now)
    return store


def test_all_tasks_of_the_day_are_read_together(day, now):
    assert said_at(day, now, AT_NINE) == [
        "Good morning! You have 3 tasks today.\nCall mum at 11 AM.\nMeeting with boss at 3 PM.\nBuy milk."]


def test_the_other_reminders_stay_as_they_were(day, now):
    times = [(r.kind, r.at.hour) for r in upcoming(day, now) if r.at.date() == TUESDAY]
    assert times == [("morning", 9), ("hour", 10), ("due", 11), ("hour", 14), ("due", 15)]


def test_switched_off_only_tasks_without_a_time_are_mentioned(day, now):
    switch_morning(day, now, on=False)
    assert said_at(day, now, AT_NINE) == ["Buy milk is due today."]


def test_one_task_and_a_name(store, now):
    store.add_task("Call mum", day=TUESDAY, time=time(11), now=now)
    store.set("call_me", "Rana")
    assert said_at(store, now, AT_NINE) == ["Good morning, Rana! You have 1 task today.\nCall mum at 11 AM."]


def test_a_day_without_tasks_is_silent(store, now):
    store.add_task("Some day", now=now)
    store.add_task("Yesterday's", day=MONDAY, now=now)
    assert [r for r in upcoming(store, now) if r.kind == "morning"] == []


def test_what_was_not_done_the_day_before_is_counted_too(day, now):
    late = day.add_task("Send invoice", day=MONDAY, now=now)
    assert said_at(day, now, AT_NINE)[0].endswith("Buy milk.\n1 task is late.")
    day.set_done(late.id, True, now=now)
    assert said_at(day, now, AT_NINE)[0].endswith("\nBuy milk.")


def test_repeating_tasks_are_there_every_day_they_come_round(store, now):
    store.add_task("Take medicine", day=MONDAY, time=time(21), repeat=Repeat(), now=now)
    mornings = [r for r in upcoming(store, now) if r.kind == "morning"]
    assert len(mornings) == 59 and mornings[0].at == AT_NINE  # today's is over
    assert {spoken_text(r, r.at) for r in mornings} == {"Good morning! You have 1 task today.\nTake medicine at 9 PM."}


def test_every_task_is_read_however_many_there_are(store, now):
    for n in range(14):
        store.add_task(f"Job {n + 1}", day=TUESDAY, now=now)
    [text] = said_at(store, now, AT_NINE)
    assert text.count("\n") == 14 and "more" not in text


def test_bangla(day, now):
    day.set("language", "bn")
    lang.use("bn")
    [text] = said_at(day, now, AT_NINE)
    assert text.split("\n")[0] == "সুপ্রভাত! আজ আপনার ৩টি কাজ।" and text.split("\n")[1:] == ["Call mum, সকাল ১১টায়।", "Meeting with boss, বিকেল ৩টায়।", "Buy milk।"]


def test_a_task_written_in_bangla_is_read_in_bangla(store, now):
    store.add_task("ওষুধ খাওয়া", day=TUESDAY, time=time(21), now=now)
    [text] = said_at(store, now, AT_NINE)
    assert text == "Good morning! You have 1 task today.\nওষুধ খাওয়া, রাত ৯টায়।"


# ------------------------------------------------ with the app open

def test_the_open_app_says_it_once(day):
    assert due_now(day, AT_NINE - timedelta(seconds=1)) == []
    [morning] = due_now(day, AT_NINE + timedelta(seconds=2))
    assert morning.kind == "morning"
    day.mark_said(morning)
    assert due_now(day, AT_NINE + timedelta(seconds=4)) == []
    day.add_task("Bread", day=TUESDAY, now=AT_NINE - timedelta(1))
    assert due_now(day, AT_NINE + timedelta(minutes=4)) == []
    assert [r for r in upcoming(day, AT_NINE + timedelta(minutes=4)) if r.at.date() == TUESDAY and r.kind == "morning"] == []


def test_a_first_task_written_later_that_day_does_not_start_it(store, now):
    store.add_task("Buy milk", day=MONDAY, now=now)  # at 10
    assert due_now(store, now + timedelta(seconds=2)) == []


def test_it_is_no_longer_said_in_the_afternoon(day):
    assert "morning" in [r.kind for r in due_now(day, datetime(2026, 12, 29, 11, 59))]
    assert "morning" not in [r.kind for r in due_now(day, datetime(2026, 12, 29, 12, 1))]


def test_switching_it_on_or_choosing_an_earlier_time_does_not_make_it_speak_at_once(day):
    now = AT_NINE + timedelta(minutes=30)
    day.set("morning", False)
    switch_morning(day, now, on=True)
    assert due_now(day, now + timedelta(seconds=2)) == []
    day.set("morning_told", "")
    switch_morning(day, now, at=time(7))
    assert day.get("day_only_time") == "07:00" and due_now(day, now + timedelta(seconds=2)) == []


def test_switching_it_off_does_not_say_the_day_again(day):
    now = AT_NINE + timedelta(minutes=30)
    switch_morning(day, now, on=False)
    assert due_now(day, now + timedelta(seconds=2)) == []
    assert [spoken_text(r, r.at) for r in upcoming(day, now) if r.kind == "day"] == []


def test_a_change_in_that_very_minute_does_not_lose_it(tmp_path, day):
    alarms = Alarms(tmp_path, Sounds(tmp_path / "spoken", None), lambda: None, work=lambda job: None)
    day.add_task("Bread", now=AT_NINE + timedelta(seconds=1))
    alarms.update(day, AT_NINE + timedelta(seconds=1))
    assert [x["at"] for x in json.loads((tmp_path / "reminders.json").read_text("utf-8"))["items"]][0] == "2026-12-29T09:00"


def test_a_later_time_can_still_come_today(day):
    switch_morning(day, AT_NINE - timedelta(minutes=30), at=time(10))
    assert [r.at.hour for r in upcoming(day, AT_NINE - timedelta(minutes=30)) if r.kind == "morning"] == [10]


# ------------------------------------------------ with the app closed

def test_android_gets_it_with_every_part_to_speak(tmp_path, day, now):
    from test_phone import Voice
    voice = Voice()
    day.add_task("ওষুধ খাওয়া", day=TUESDAY, time=time(21), now=now)
    alarms = Alarms(tmp_path, Sounds(tmp_path / "spoken", voice), lambda: None, work=lambda job: job())
    alarms.update(day, now)
    items = json.loads((tmp_path / "reminders.json").read_text("utf-8"))["items"]
    [morning] = [x for x in items if x["at"] == "2026-12-29T09:00"]
    assert morning["until"] == "2026-12-29T12:00" and morning["text"].startswith("Good morning! You have 4 tasks today.")
    assert [(p["lang"], p["text"]) for p in morning["parts"]] == [
        ("en", "Good morning! You have 4 tasks today."), ("en", "Call mum at 11 AM."), ("en", "Meeting with boss at 3 PM."), ("bn", "ওষুধ খাওয়া, রাত ৯টায়।"), ("en", "Buy milk.")]
    assert "wav" in morning["parts"][3]


def test_a_change_makes_only_the_sounds_that_are_new(tmp_path, store, now):
    from test_phone import Voice
    voice = Voice()
    store.add_task("ওষুধ খাওয়া", day=MONDAY, time=time(21), repeat=Repeat(), now=now)
    alarms = Alarms(tmp_path, Sounds(tmp_path / "spoken", voice), lambda: None, work=lambda job: job())
    alarms.update(store, now)
    voice.said.clear()
    store.add_task("বাজার করা", day=TUESDAY, now=now)
    alarms.update(store, now)
    assert voice.said == ["বাজার করা।"]  # not 59 long mornings again


def test_without_a_bangla_voice_the_notice_comes_once(tmp_path, store, now):
    from test_phone import Voice
    voice = Voice()
    voice.ready = False
    for title in ("ওষুধ খাওয়া", "বাজার করা"):
        store.add_task(title, day=TUESDAY, now=now)
    Alarms(tmp_path, Sounds(tmp_path / "spoken", voice), lambda: None, work=lambda job: job()).update(store, now)
    [morning] = json.loads((tmp_path / "reminders.json").read_text("utf-8"))["items"]
    assert sum("else" in p for p in morning["parts"]) == 1


# ------------------------------------------------ asking for it

ON = ["Bolt I want that every morning you tell me what my tasks are for the day", "every day in the morning please read all of my tasks", "tell me about my tasks every morning",
      "would you please read me my schedule every morning", "every morning you should read my tasks", "sokal bela protidin amar sob kaj bolo", "protidin sokale amar sob kajer kotha bole dio",
      "প্রত্যেক দিন সকালে আমাকে সব কাজ বলবে", "রোজ সকালে আমার কী কী কাজ আছে বলবে", "read out my tasks every morning", "tell me my tasks every morning", "can you read my tasks to me every morning", "remind me of all my tasks each morning",
      "read out my day every morning", "every morning read out my tasks", "I want you to read all my tasks in the morning every day", "turn on the morning reading",
      "Hey Bolt, please tell me what I have to do every morning", "start reading my tasks in the morning again",
      "প্রতিদিন সকালে আমার কাজগুলো পড়ে শোনাও", "রোজ সকালে আমার সব কাজ বলে দিও", "protidin sokale amar kaj gulo pore shonao"]
OFF = ["I don't want you to read my tasks every morning", "please stop telling me my tasks every morning", "Bolt stop the morning reading", "protidin sokale kaj pore shonano bondho koro",
       "সকালে কাজ বলার দরকার নেই", "stop reading my tasks every morning", "stop reading my tasks in the morning", "don't read my tasks every morning", "turn off the morning reading",
       "please don't read out my day in the morning any more", "you don't have to tell me my tasks every morning", "no more reading my tasks in the morning", "turn off morning briefing",
       "সকালে আর কাজ পড়ে শোনাতে হবে না", "প্রতিদিন সকালে আমার কাজ পড়ে শোনানো বন্ধ করো", "sokale ar kaj pore shonate hobe na"]


@pytest.mark.parametrize("words", ON)
def test_bolt_can_be_asked_to_do_it(store, now, words):
    store.set("morning", False)
    reply = Assistant(store, clock=lambda: now).hear(words)
    assert store.get("morning") is True and store.tasks() == []
    assert "9 AM" in reply.text or "সকাল ৯টা" in reply.text


@pytest.mark.parametrize("words", OFF)
def test_and_to_stop_it(store, now, words):
    Assistant(store, clock=lambda: now).hear(words)
    assert store.get("morning") is False and store.tasks() == []


@pytest.mark.parametrize("words, at", [("read out my tasks every morning at 8", "08:00"), ("tell me my tasks at 7:30 every morning", "07:30"), ("প্রতিদিন সকাল ৭টায় আমার কাজগুলো পড়ে শোনাও", "07:00")])
def test_with_a_time(store, now, words, at):
    reply = Assistant(store, clock=lambda: now).hear(words)
    assert store.get("day_only_time") == at and store.get("morning") is True and store.tasks() == [] and reply.text


@pytest.mark.parametrize("words", ["remind me to read a book every morning", "add read the newspaper every morning", "remind me every morning to check my task list at the office",
                                   "every morning I have to give my son his medicine", "read the bible every morning at 6", "give the cat its food every day", "tell my brother about the plan every day at 9",
                                   "add read the day's news every morning", "প্রতিদিন সকালে মাকে ওষুধ দিতে হবে", "protidin sokale kajer list boss ke pathate hobe",
                                   "প্রতিদিন সকালে কোরআন পড়তে মনে করিয়ে দিও"])
def test_a_task_in_the_morning_is_still_a_task(store, now, words):
    Assistant(store, clock=lambda: now).hear(words)
    assert len(store.tasks()) == 1 and store.get("morning") is True


@pytest.mark.parametrize("words", ["read out my tasks", "what are my tasks tomorrow morning", "good morning", "tell me my tasks for this morning", "what do I have every morning", "what are my tasks every day this week",
                                   "read my tasks in the morning", "সকালে আমার কী কী কাজ আছে বলো"])
def test_a_question_is_still_a_question(store, now, words):
    store.set("morning", False)
    Assistant(store, clock=lambda: now).hear(words)
    assert store.get("morning") is False and store.tasks() == []


def test_the_online_ai_can_switch_it_too(store, now):
    from taskmanager.device import Device
    from taskmanager.tools import Tools
    Tools(store, lambda: now, Device())._change_setting("morning", "off")
    assert store.get("morning") is False
