from datetime import date, datetime, time

import pytest

from taskmanager.reminders import due_now, upcoming
from taskmanager.repeat import Repeat
from taskmanager.when import pull_when

MON = date(2026, 12, 28)


def days(repeat, first, count=4):
    found, day = [], first
    for _ in range(count):
        day = repeat.next_day(first, day)
        found.append(day)
    return found


def test_every_day_and_every_third_day():
    assert days(Repeat(), MON, 2) == [date(2026, 12, 29), date(2026, 12, 30)]
    assert days(Repeat(3, "day"), MON, 2) == [date(2026, 12, 31), date(2027, 1, 3)]


def test_chosen_weekdays_and_every_second_week():
    assert days(Repeat(1, "week", (0, 3)), MON, 3) == [date(2026, 12, 31), date(2027, 1, 4), date(2027, 1, 7)]
    assert days(Repeat(2, "week"), MON, 2) == [date(2027, 1, 11), date(2027, 1, 25)]


def test_the_31st_becomes_the_last_day_of_short_months_and_comes_back():
    assert days(Repeat(1, "month"), date(2026, 12, 31), 3) == [date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31)]


def test_every_year_from_a_leap_day():
    assert days(Repeat(1, "year"), date(2028, 2, 29), 1) == [date(2029, 2, 28)]


@pytest.mark.parametrize("repeat", [Repeat(), Repeat(2, "week", (1, 4)), Repeat(1, "year")])
def test_it_survives_being_stored(repeat):
    assert Repeat.read(str(repeat)) == repeat


def test_nonsense_rules_are_refused():
    for bad in ((0, "day"), (1, "hour"), (1, "week", (7,))):
        with pytest.raises(ValueError):
            Repeat(*bad)


# ---------------------------------------------------------------- in the store

def test_ticking_a_repeating_task_moves_it_on_and_keeps_a_done_copy(store, now):
    t = store.add_task("Take medicine", day=MON, time=time(21, 0), repeat=Repeat(), now=now)
    store.set_done(t.id, True, now=now)
    again = store.task(t.id)
    assert (again.day, again.done) == (date(2026, 12, 29), False)
    copy, = store.tasks(done=True)
    assert (copy.title, copy.day, copy.repeat) == ("Take medicine", MON, None)


def test_ticking_a_late_one_goes_to_today_not_to_a_missed_day(store, now):
    t = store.add_task("Take medicine", day=date(2026, 12, 25), repeat=Repeat(), now=now)
    store.set_done(t.id, True, now=now)
    assert store.task(t.id).day == MON


def test_unticking_the_copy_brings_that_day_back(store, now):
    t = store.add_task("Take medicine", day=MON, repeat=Repeat(), now=now)
    store.set_done(t.id, True, now=now)
    copy, = store.tasks(done=True)
    store.set_done(copy.id, False, now=now)
    assert store.tasks(done=True) == []
    assert [x.day for x in store.tasks()] == [MON]


def test_a_missed_day_gives_way_to_the_next_one(store, now):
    t = store.add_task("Take medicine", day=date(2026, 12, 25), repeat=Repeat(), now=now)
    once = store.add_task("Pay rent", day=date(2026, 12, 25), now=now)
    store.roll_repeats(MON)
    assert store.task(t.id).day == MON
    assert store.task(once.id).day == date(2026, 12, 25)


def test_repeating_needs_a_day(store, now):
    with pytest.raises(ValueError):
        store.add_task("Take medicine", repeat=Repeat(), now=now)


def test_moving_a_repeating_task_restarts_the_pattern_there(store, now):
    t = store.add_task("Rent", day=date(2027, 1, 1), repeat=Repeat(1, "month"), now=now)
    t = store.update_task(t.id, day=date(2027, 1, 5), now=now)
    store.set_done(t.id, True, now=datetime(2027, 1, 5, 9))
    assert store.task(t.id).day == date(2027, 2, 5)


def test_the_calendar_shows_every_time_it_comes_round(store, now):
    store.add_task("Take medicine", day=MON, repeat=Repeat(1, "week"), now=now)
    assert set(store.colors_by_day(2027, 1)) == {date(2027, 1, d) for d in (4, 11, 18, 25)}
    assert [t.title for t in store.tasks_on(date(2027, 1, 11))] == ["Take medicine"]
    assert store.tasks_on(date(2027, 1, 12)) == []


# ---------------------------------------------------------------- speaking

def test_it_speaks_every_day_even_if_nobody_ticks_it(store, now):
    store.add_task("Take medicine", day=MON, time=time(21, 0), repeat=Repeat(), now=now)
    for day in (28, 29, 30):
        at = datetime(2026, 12, day, 21, 0, 5)
        store.roll_repeats(at.date())
        due = [r for r in due_now(store, at) if r.kind == "due"]
        assert len(due) == 1
        store.mark_said(due[0])


def test_a_task_just_after_midnight_still_warns_the_evening_before(store, now):
    store.add_task("Night pill", day=date(2026, 12, 29), time=time(0, 30), repeat=Repeat(), now=now)
    ready = due_now(store, datetime(2026, 12, 29, 23, 31))
    assert [(r.kind, r.task.day) for r in ready] == [("hour", date(2026, 12, 30))]


def test_the_phone_gets_a_plain_list_of_what_to_say_and_when(store, now):
    store.add_task("Take medicine", day=MON, time=time(21, 0), repeat=Repeat(), now=now)
    store.add_task("Call mum", day=date(2026, 12, 29), now=now)
    found = upcoming(store, now, days=2)
    assert [(r.at, r.kind) for r in found] == [
        (datetime(2026, 12, 28, 20), "hour"), (datetime(2026, 12, 28, 21), "due"),
        (datetime(2026, 12, 29, 9), "morning"), (datetime(2026, 12, 29, 20), "hour"), (datetime(2026, 12, 29, 21), "due")]


# ---------------------------------------------------------------- in sentences

@pytest.mark.parametrize("words, rest, day, at, repeat", [
    ("take medicine every day at 9 pm", "take medicine", MON, time(21), Repeat()),
    ("take medicine daily at 8 am", "take medicine", date(2026, 12, 29), time(8), Repeat()),
    ("water the plants every other day", "water the plants", MON, None, Repeat(2, "day")),
    ("clean the filter every 3 months", "clean the filter", MON, None, Repeat(3, "month")),
    ("team meeting every monday and thursday at 11 am", "team meeting", MON, time(11), Repeat(1, "week", (0, 3))),
    ("gym every friday", "gym", date(2027, 1, 1), None, Repeat(1, "week", (4,))),
    ("stand up every weekday at 9:30", "stand up", date(2026, 12, 29), time(9, 30), Repeat(1, "week", (0, 1, 2, 3, 4))),
    ("pay rent every month on the 1st", "pay rent", date(2027, 1, 1), None, Repeat(1, "month")),
    ("pay rent on the 1st of every month", "pay rent", date(2027, 1, 1), None, Repeat(1, "month")),
    ("walk every morning", "walk", date(2026, 12, 29), time(9), Repeat()),
    ("renew insurance every year on march 3", "renew insurance", date(2027, 3, 3), None, Repeat(1, "year")),
    ("weekly report every week on friday", "weekly report", date(2027, 1, 1), None, Repeat(1, "week")),
])
def test_repeats_are_heard(words, rest, day, at, repeat, now):
    found = pull_when(words, now)
    assert (found.rest, found.day, found.time, found.repeat) == (rest, day, at, repeat)
