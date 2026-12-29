from datetime import date, datetime, time, timedelta

from taskmanager.reminders import due_now, reminders_for, spoken_text

NINE = time(9, 0)
DAY = date(2026, 12, 28)


def make(store, now, **kw):
    kw = {"day": DAY, "time": time(15, 0), "now": now, **kw}
    return store.add_task("Call the bank", **kw)


def test_a_timed_task_is_spoken_one_hour_before_and_when_due(store, now):
    task = make(store, now)
    assert [(r.kind, r.at) for r in reminders_for(task, NINE)] == [
        ("hour", datetime(2026, 12, 28, 14, 0)),
        ("due", datetime(2026, 12, 28, 15, 0)),
    ]


def test_each_reminder_can_be_switched_off(store, now):
    assert [r.kind for r in reminders_for(make(store, now, remind_hour=False), NINE)] == ["due"]
    assert [r.kind for r in reminders_for(make(store, now, remind_due=False), NINE)] == ["hour"]


def test_a_task_with_only_a_day_is_spoken_once_in_the_morning(store, now):
    task = make(store, now, day=date(2026, 12, 29), time=None)
    assert [(r.kind, r.at) for r in reminders_for(task, NINE)] == [("day", datetime(2026, 12, 29, 9, 0))]


def test_a_task_without_a_day_has_no_reminders(store, now):
    assert reminders_for(make(store, now, day=None, time=None), NINE) == []


def test_nothing_is_said_early(store, now):
    make(store, now)
    assert due_now(store, datetime(2026, 12, 28, 13, 59, 59)) == []


def test_each_reminder_is_said_exactly_once(store, now):
    make(store, now)
    at_two = datetime(2026, 12, 28, 14, 0, 5)
    first = due_now(store, at_two)
    assert [r.kind for r in first] == ["hour"]
    store.mark_said(first[0])
    assert due_now(store, at_two + timedelta(minutes=5)) == []
    assert [r.kind for r in due_now(store, datetime(2026, 12, 28, 15, 0))] == ["due"]


def test_moving_a_task_brings_its_reminders_back(store, now):
    task = make(store, now)
    for r in reminders_for(task, NINE):
        store.mark_said(r)
    store.update_task(task.id, time=time(18, 0), now=datetime(2026, 12, 28, 15, 30))
    assert [r.kind for r in due_now(store, datetime(2026, 12, 28, 17, 0))] == ["hour"]


def test_done_tasks_are_silent(store, now):
    task = make(store, now)
    store.set_done(task.id, True)
    assert due_now(store, datetime(2026, 12, 28, 15, 0)) == []


def test_a_task_made_less_than_an_hour_ahead_skips_the_hour_reminder(store):
    make(store, datetime(2026, 12, 28, 14, 20))
    assert due_now(store, datetime(2026, 12, 28, 14, 20, 5)) == []
    assert [r.kind for r in due_now(store, datetime(2026, 12, 28, 15, 0))] == ["due"]


def test_waking_up_late_says_the_hour_reminder_with_the_real_time_left(store, now):
    make(store, now)
    late = datetime(2026, 12, 28, 14, 35)
    [reminder] = due_now(store, late)
    assert spoken_text(reminder, late) == "Call the bank is due in 25 minutes."


def test_a_reminder_missed_by_a_long_time_is_not_shouted_later(store, now):
    make(store, now)
    assert due_now(store, datetime(2026, 12, 28, 19, 0)) == []


def test_what_is_said(store, now):
    hour, due = reminders_for(make(store, now), NINE)
    assert spoken_text(hour, hour.at) == "Call the bank is due in 1 hour, at 3 PM."
    assert spoken_text(due, due.at) == "Call the bank is due now."
    [day] = reminders_for(make(store, now, time=None), NINE)
    assert spoken_text(day, day.at) == "Call the bank is due today."


def test_just_after_midnight_the_hour_reminder_is_the_day_before(store, now):
    task = make(store, now, day=date(2026, 12, 29), time=time(0, 30))
    assert reminders_for(task, NINE)[0].at == datetime(2026, 12, 28, 23, 30)
