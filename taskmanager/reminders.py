"""Works out what to say out loud, and when.

Every morning all tasks of the day are read out together.
A task with a time is also spoken one hour before, and when it is due.
With the morning reading switched off, a task with only a day is still spoken in the morning, by itself.
"""

from bisect import bisect_left
from collections import namedtuple
from dataclasses import replace
from datetime import datetime, time, timedelta

from . import lang
from .lang import t, tn
from .when import at_time

Reminder = namedtuple("Reminder", "task kind at until")  # kind: 'hour', 'due' or 'day'


class Morning(namedtuple("Morning", "at until tasks late name")):
    """All tasks of a day, read out together. late: how many are still open from the days before."""
    kind, task = "morning", None


HOUR = timedelta(hours=1)
STILL_NEWS = timedelta(minutes=15)  # how late "is due now" may still be said


def reminders_for(task, day_only_time):
    if task.day is None:
        return []
    if task.time is None:
        at = datetime.combine(task.day, day_only_time)
        midnight = datetime.combine(task.day, time()) + timedelta(days=1)
        return [Reminder(task, "day", at, midnight)] if task.remind_due else []
    due = datetime.combine(task.day, task.time)
    found = []
    if task.remind_hour:
        found.append(Reminder(task, "hour", due - HOUR, due))
    if task.remind_due:
        found.append(Reminder(task, "due", due, due + STILL_NEWS))
    return found


def day_only_time(store):
    return time.fromisoformat(store.get("day_only_time"))


def _comings(task, until):
    """The task on its own day and, if it repeats, on each later day up to `until`."""
    yield task
    if task.repeat:
        day = task.repeat.next_day(task.first_day, task.day)
        while day <= until:
            yield replace(task, day=day)
            day = task.repeat.next_day(task.first_day, day)


def _of_days(store, now, days):
    """(the single reminders, what is read out each morning) from today on, for this many days."""
    at, together = day_only_time(store), store.get("morning")
    last = now.date() + timedelta(days=days - 1)
    tasks = [x for x in store.tasks() if x.day]
    single, by_day = [], {}
    for task in tasks:
        for one in _comings(task, last):
            single += [r for r in reminders_for(one, at) if not (together and r.kind == "day")]
            by_day.setdefault(one.day, []).append(one)
    return single, [_morning(store, day, at, by_day, tasks) for day in sorted(by_day) if now.date() <= day <= last] if together else []


def _morning(store, day, at, by_day, tasks):
    today = sorted(by_day.get(day, ()), key=lambda x: (x.time is None, x.time or time()))
    here = {x.id for x in today}
    first = datetime.combine(day, at)
    midnight = datetime.combine(day, time()) + timedelta(days=1)
    late = bisect_left(tasks, day, key=lambda x: x.day) - sum(x.id in here and x.day < day for x in tasks if x.repeat)
    return Morning(first, min(max(first + 3 * HOUR, datetime.combine(day, time(12))), midnight), today, late, store.get("call_me"))


def this_morning(store, now):
    """What would be read out for today, also when there is nothing."""
    tasks = [x for x in store.tasks() if x.day]
    return _morning(store, now.date(), day_only_time(store), {now.date(): store.tasks_on(now.date())}, tasks)


def due_now(store, now):
    """Reminders that should be spoken at this moment and have not been yet."""
    single, mornings = _of_days(store, now, 2)
    ready = [r for r in mornings if r.at <= now < r.until and any(x.timed_at <= r.at for x in r.tasks)]
    return [r for r in ready + [r for r in single if r.at <= now < r.until and r.at >= r.task.timed_at] if not store.was_said(r)]


def upcoming(store, now, days=60, just=timedelta(0)):
    """Everything still to be said, soonest first. The phone sets its alarms from this.
    just: also what came up this short time ago, and is perhaps being said at this moment."""
    single, mornings = _of_days(store, now, days)
    last = now.date() + timedelta(days=days - 1)
    found = [r for r in mornings + single if r.at.date() <= last and (r.at > now or r.at > now - just and (
        any(x.timed_at <= r.at for x in r.tasks) if r.kind == "morning" else r.at >= r.task.timed_at))]
    return sorted(found, key=lambda r: r.at)


def switch_morning(store, now, on=None, at=None):
    """Reading out the day: on or off, and when. What is over for today does not start speaking because of the change."""
    if on is not None:
        store.set("morning", on)
    if at is not None:
        store.set("day_only_time", at.strftime("%H:%M"))
    single, mornings = _of_days(store, now, 1)
    for r in mornings + [r for r in single if r.kind == "day"]:
        if r.at <= now < r.until and not store.was_said(r):
            store.mark_said(r)


def greeting(hour, name=""):
    words = t("Good morning" if 4 <= hour < 12 else "Good afternoon" if hour < 17 and hour >= 12 else "Good evening")
    return f"{words}, {name}" if name else words


def _in_its_language(title):
    """A task written in Bangla is always announced in Bangla, so no part of it is skipped."""
    return lang.talking("bn" if lang.of(title) == "bn" else None)


def _read_out(day):
    """A line for each task, so a notification can show a list."""
    n = len(day.tasks)
    lines = [greeting(day.at.hour, day.name) + t("!") + " " + (tn(n, "You have 1 task today.", "You have {n} tasks today.") if n else t("Nothing due today."))]
    for task in day.tasks:
        with _in_its_language(task.title):
            words = t("{title} {time}", title=task.title, time=at_time(task.time)) if task.time else task.title
            lines.append(words if words[-1] in ".?!।" else words + t("."))
    if day.late:
        lines.append(tn(day.late, "1 task is late.", "{n} tasks are late."))
    return "\n".join(lines)


def spoken_text(reminder, now, late=False):
    """What to say. late=True gives a sentence that is right at any moment before the task is due."""
    if reminder.kind == "morning":
        return _read_out(reminder)
    title = reminder.task.title
    with _in_its_language(title):
        if reminder.kind == "day":
            return t("{title} is due today.", title=title)
        if reminder.kind == "due":
            return t("{title} is due now.", title=title)
        if late:
            return t("{title} is due {when}.", title=title, when=at_time(reminder.task.time))
        minutes = max(1, round((reminder.at + HOUR - now).total_seconds() / 60))
        if minutes >= 59:
            return t("{title} is due in 1 hour, {time}.", title=title, time=at_time(reminder.task.time))
        return tn(minutes, "{title} is due in 1 minute.", "{title} is due in {n} minutes.", title=title)
