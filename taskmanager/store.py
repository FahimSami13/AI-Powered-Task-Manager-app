"""Everything the app remembers, kept in one small SQLite file on the device."""

import calendar
import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from .lang import t
from .repeat import Repeat
from .services import SERVICES

COLORS = ["#2E86C9", "#D9622B", "#8658C9", "#2F9461", "#CF4583", "#B98A12", "#4C63D6", "#6F7F86"]

DEFAULTS = {
    "language": "en",          # of the screens and reminders; the assistant follows whoever is talking
    "background": "mist",      # a name from ui/look.py
    "speak": True,             # say reminders and replies out loud
    "morning": True,           # read out all tasks of the day every morning
    "day_only_time": "09:00",  # when to do that. Without it: when to mention tasks that have a day but no time
    "morning_told": "",        # the last morning that was read out
    "hello": True,             # say hello, and what is due, when the app opens
    "met": False,              # the assistant has introduced itself
    "greeted": "",             # the last day it said hello
    "learn": True,             # the assistant learns from what the person does (memory.py)
    "call_me": "",             # their name, once they have said it
    "real_name": "",           # the same, when they would rather be called "Sir"
    "short": False,            # they like short answers
    "phone_ears": True,        # let the phone's own speech service listen. It hears far better, but the voice goes to its maker
    "wake": True,              # on a phone: listen for "Hey Bolt" while the app is closed
    "wake_locked": True,       # also while the phone is locked
    "wake_told": False,        # they know about it, and what Android has to allow for it
    "complete_told": False,    # they know that one download gives Bolt its own ears, voice and brain
    "get_voices": False,       # they asked for its ears and voice, so that download goes on after a break
    "get_brain": False,        # and for its brain
    "spoken_of": [],          # the same for the task they only spoke about
    "just_added": [],          # the number of the task the assistant added last, and when. The app and the microphone on the home screen are two programs
    "ear_language": "",        # what that service listens for, "en" or "bn". Empty: the language of the app
    "patience": 3,             # so many seconds it may be quiet while they talk, before they have finished
    # The online AI, an extra on top of the app's own assistant. Keys are kept only on this device
    "smart": False,            # False: always the offline assistant. True: the online AI, when it is set up and there is internet
    "service": "claude",       # a name from services.py
    "key": "", **{f"key_{s}": "" for s in SERVICES if s != "claude"},                 # "key" is the one for Claude
    **{f"model_{s}": "" for s in SERVICES},                                           # empty: the usual one
    "name_other": "", "address_other": "",
}

_TABLES = """
CREATE TABLE IF NOT EXISTS sections (id INTEGER PRIMARY KEY, name TEXT NOT NULL, color TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS projects (id INTEGER PRIMARY KEY, name TEXT NOT NULL, color TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    section_id INTEGER NOT NULL REFERENCES sections(id),
    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
    day TEXT,
    time TEXT,
    remind_hour INTEGER NOT NULL DEFAULT 1,
    remind_due INTEGER NOT NULL DEFAULT 1,
    done_at TEXT,
    timed_at TEXT NOT NULL,
    repeat TEXT NOT NULL DEFAULT '',
    first_day TEXT,
    copy_of INTEGER,
    placed INTEGER NOT NULL DEFAULT 0,
    heard TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS said (
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (task_id, kind, at)
);
CREATE TABLE IF NOT EXISTS taught (said TEXT PRIMARY KEY, means TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS told (about TEXT PRIMARY KEY, words TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS asked (id INTEGER PRIMARY KEY, at TEXT NOT NULL, words TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forgotten (about TEXT PRIMARY KEY, up_to INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

_NEWER_COLUMNS = {"placed": "INTEGER NOT NULL DEFAULT 0",  # the person chose the section themselves
                  "heard": "TEXT NOT NULL DEFAULT ''"}     # the title as the assistant heard it

_SOONEST_FIRST = "ORDER BY day IS NULL, day, time IS NULL, time, id"


@dataclass(frozen=True)
class Group:
    """A section or a project: something with a name and a colour."""
    id: int
    name: str
    color: str


@dataclass(frozen=True)
class Task:
    id: int
    title: str
    notes: str
    section_id: int
    project_id: int | None
    day: date | None
    time: time | None
    remind_hour: bool
    remind_due: bool
    done: bool
    timed_at: datetime  # when its day, time or reminders were last set
    repeat: Repeat | None = None
    first_day: date | None = None  # where the repeating started


@dataclass(frozen=True)
class Past:
    """A task as an example to learn from."""
    id: int
    title: str
    section_id: int
    day: date | None
    time: time | None
    repeat: str
    placed: int
    heard: str


def _clean(name, what):
    name = " ".join(name.split())
    if not name:
        raise ValueError(t(f"Give the {what} a name."))
    return name


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(str(path))
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        is_new = not self.db.execute("SELECT 1 FROM sqlite_master WHERE name = 'sections'").fetchone()
        self.db.executescript(_TABLES)
        there = {r["name"] for r in self.db.execute("PRAGMA table_info(tasks)")}
        for column, kind in _NEWER_COLUMNS.items():
            if column not in there:  # the file was made by an older version
                self._run(f"ALTER TABLE tasks ADD COLUMN {column} {kind}")
        if is_new:
            self.add_section("Office")
            self.add_section("Personal")

    def close(self):
        self.db.close()

    def version(self):
        """Another one after every change, also when the home screen microphone made it."""
        return self.db.total_changes, self.db.execute("PRAGMA data_version").fetchone()[0]

    def _run(self, sql, values=()):
        with self.db:
            return self.db.execute(sql, values)

    # ------------------------------------------------ sections and projects

    def _groups(self, table):
        return [Group(**r) for r in self.db.execute(f"SELECT * FROM {table} ORDER BY id")]

    def _add_group(self, table, what, name):
        name = self._free_name(table, what, name)
        used = len(self._groups(table))
        color = COLORS[(used + (3 if table == "projects" else 0)) % len(COLORS)]
        made = self._run(f"INSERT INTO {table} (name, color) VALUES (?, ?)", (name, color))
        return Group(made.lastrowid, name, color)

    def _free_name(self, table, what, name, ignore_id=None):
        name = _clean(name, what)
        for g in self._groups(table):
            if g.name.casefold() == name.casefold() and g.id != ignore_id:
                raise ValueError(t(f"You already have a {what} called {{name}}.", name=g.name))
        return name

    def sections(self):
        return self._groups("sections")

    def add_section(self, name):
        return self._add_group("sections", "section", name)

    def rename_section(self, section_id, name):
        name = self._free_name("sections", "section", name, section_id)
        self._run("UPDATE sections SET name = ? WHERE id = ?", (name, section_id))

    def delete_section(self, section_id):
        others = [s for s in self.sections() if s.id != section_id]
        if not others:
            raise ValueError(t("Keep at least one section."))
        with self.db:
            self.db.execute("UPDATE tasks SET section_id = ?, placed = 0 WHERE section_id = ?", (others[0].id, section_id))
            self.db.execute("DELETE FROM sections WHERE id = ?", (section_id,))

    def projects(self):
        return self._groups("projects")

    def add_project(self, name):
        return self._add_group("projects", "project", name)

    def rename_project(self, project_id, name):
        name = self._free_name("projects", "project", name, project_id)
        self._run("UPDATE projects SET name = ? WHERE id = ?", (name, project_id))

    def delete_project(self, project_id):
        self._run("DELETE FROM projects WHERE id = ?", (project_id,))

    def progress(self, project_id):
        done, total = self.db.execute(
            "SELECT COUNT(done_at), COUNT(*) FROM tasks WHERE project_id = ?", (project_id,)).fetchone()
        return done, total

    # ------------------------------------------------ tasks

    @staticmethod
    def _task(r):
        return Task(
            id=r["id"], title=r["title"], notes=r["notes"],
            section_id=r["section_id"], project_id=r["project_id"],
            day=date.fromisoformat(r["day"]) if r["day"] else None,
            time=time.fromisoformat(r["time"]) if r["time"] else None,
            remind_hour=bool(r["remind_hour"]), remind_due=bool(r["remind_due"]),
            done=r["done_at"] is not None, timed_at=datetime.fromisoformat(r["timed_at"]),
            repeat=Repeat.read(r["repeat"]) if r["repeat"] else None,
            first_day=date.fromisoformat(r["first_day"]) if r["first_day"] else None,
        )

    def add_task(self, title, notes="", section_id=None, project_id=None, day=None, time=None,
                 remind_hour=True, remind_due=True, repeat=None, now=None, placed=None, heard=""):
        """placed: did the person choose the section? If not said, yes when there is one. heard: the title before it was put right."""
        title, notes = self._check(title, notes, day, time, repeat)
        made = self._run(
            "INSERT INTO tasks (title, notes, section_id, project_id, day, time, remind_hour, remind_due, timed_at, "
            "repeat, first_day, placed, heard) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (title, notes, section_id or self.sections()[0].id, project_id,
             day and day.isoformat(), time and time.strftime("%H:%M"), remind_hour, remind_due,
             (now or datetime.now()).isoformat(), str(repeat or ""), day.isoformat() if repeat else None,
             section_id is not None if placed is None else placed, heard))
        return self.task(made.lastrowid)

    @staticmethod
    def _check(title, notes, day, time, repeat):
        title = " ".join(title.split())
        if not title:
            raise ValueError(t("Give the task a title."))
        if time and not day:
            raise ValueError(t("Pick a day to go with the time."))
        if repeat and not day:
            raise ValueError(t("Pick a day for it to start repeating."))
        return title, notes.strip()

    def update_task(self, task_id, now=None, **changes):
        old = self.task(task_id)
        new = {k: getattr(old, k) for k in ("title", "notes", "section_id", "project_id", "day", "time",
                                            "remind_hour", "remind_due", "repeat")}
        unknown = set(changes) - set(new)
        if unknown:
            raise TypeError(f"A task has no {', '.join(sorted(unknown))}")
        new.update(changes)
        new["title"], new["notes"] = self._check(new["title"], new["notes"], new["day"], new["time"], new["repeat"])
        retimed = any(new[k] != getattr(old, k) for k in ("day", "time", "remind_hour", "remind_due"))
        timed_at = (now or datetime.now()) if retimed else old.timed_at
        same_pattern = new["repeat"] == old.repeat and new["day"] == old.day
        first = None if not new["repeat"] else old.first_day if same_pattern else new["day"]
        self._run(
            "UPDATE tasks SET title=?, notes=?, section_id=?, project_id=?, day=?, time=?, "
            "remind_hour=?, remind_due=?, timed_at=?, repeat=?, first_day=?, placed=MAX(placed, ?) WHERE id=?",
            (new["title"], new["notes"], new["section_id"], new["project_id"],
             new["day"] and new["day"].isoformat(), new["time"] and new["time"].strftime("%H:%M"),
             new["remind_hour"], new["remind_due"], timed_at.isoformat(), str(new["repeat"] or ""),
             first and first.isoformat(), new["section_id"] != old.section_id, task_id))
        return self.task(task_id)

    def set_done(self, task_id, done, now=None):
        """Tick a task off, or put it back.

        A repeating task leaves a ticked copy behind and moves on to its next day.
        """
        now = now or datetime.now()
        task = self.task(task_id)
        if done and task.repeat:
            day = task.repeat.next_day(task.first_day, max(task.day, now.date() - timedelta(1)))
            with self.db:
                self.db.execute(
                    "INSERT INTO tasks (title, notes, section_id, project_id, day, time, remind_hour, remind_due, "
                    "timed_at, done_at, copy_of) SELECT title, notes, section_id, project_id, day, time, remind_hour, "
                    "remind_due, timed_at, ?, id FROM tasks WHERE id = ?", (now.isoformat(), task_id))
                self.db.execute("UPDATE tasks SET day = ? WHERE id = ?", (day.isoformat(), task_id))
            return
        original = self.db.execute(
            "SELECT id FROM tasks WHERE id = (SELECT copy_of FROM tasks WHERE id = ?)", (task_id,)).fetchone()
        if original and not done:
            with self.db:
                self.db.execute("UPDATE tasks SET day = ? WHERE id = ?", (task.day.isoformat(), original["id"]))
                self.db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            return
        self._run("UPDATE tasks SET done_at = ? WHERE id = ?", (now.isoformat() if done else None, task_id))

    def roll_repeats(self, today):
        """A repeating task that was missed stays late only until its next day comes."""
        for task in self.tasks():
            if task.repeat and task.day < today:
                day = task.day
                while (later := task.repeat.next_day(task.first_day, day)) <= today:
                    day = later
                if day != task.day:
                    self._run("UPDATE tasks SET day = ? WHERE id = ?", (day.isoformat(), task.id))

    def delete_task(self, task_id):
        self._run("DELETE FROM tasks WHERE id = ?", (task_id,))

    def task(self, task_id):
        row = self.db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            raise KeyError(f"No task {task_id}")
        return self._task(row)

    def tasks(self, done=False, section_id=None, project_id=None, day=None):
        where, values = ["done_at IS NOT NULL" if done else "done_at IS NULL"], []
        for column, value in (("section_id", section_id), ("project_id", project_id),
                              ("day", day and day.isoformat())):
            if value is not None:
                where.append(f"{column} = ?")
                values.append(value)
        order = "ORDER BY done_at DESC" if done else _SOONEST_FIRST
        return [self._task(r) for r in
                self.db.execute(f"SELECT * FROM tasks WHERE {' AND '.join(where)} {order}", values)]

    def tasks_on(self, day):
        """Open tasks for one day, counting the days a repeating task will come round."""
        found = [x for x in self.tasks() if x.day == day or
                 (x.repeat and x.day < day and x.repeat.falls_on(x.first_day, day))]
        return sorted(found, key=lambda x: (x.time is None, x.time or time(), x.id))

    def colors_by_day(self, year, month):
        """For the calendar: the section colours to show under each day with open tasks."""
        colors, found = {s.id: s.color for s in self.sections()}, {}
        tasks = sorted(self.tasks(), key=lambda x: (x.time is None, x.time or time(), x.id))
        for n in range(1, calendar.monthrange(year, month)[1] + 1):
            day = date(year, month, n)
            for x in tasks:
                if x.day and (x.day == day or (x.repeat and x.day < day and x.repeat.falls_on(x.first_day, day))):
                    shown = found.setdefault(day, [])
                    if colors[x.section_id] not in shown:
                        shown.append(colors[x.section_id])
        return found

    def finished(self, most):
        """The latest finished tasks with the moment each was ticked off."""
        rows = self.db.execute("SELECT * FROM tasks WHERE done_at IS NOT NULL ORDER BY done_at DESC LIMIT ?", (most,))
        return [(self._task(r), datetime.fromisoformat(r["done_at"])) for r in rows]

    def done_on(self, day):
        """How many tasks were ticked off on this day."""
        return self.db.execute("SELECT COUNT(*) FROM tasks WHERE done_at LIKE ?", (f"{day.isoformat()}%",)).fetchone()[0]

    # ------------------------------------------------ undoing

    def picture(self):
        """Every section, project and task as it is now."""
        return {table: {r["id"]: dict(r) for r in self.db.execute(f"SELECT * FROM {table}")} for table in ("sections", "projects", "tasks")}

    def put_back(self, before, after):
        """Undo what happened between two pictures. Anything else, such as what changed later, is left alone."""
        with self.db:
            for table in before:
                for number, row in before[table].items():
                    if row != after[table].get(number):
                        columns = ", ".join(row)
                        self.db.execute(f"INSERT INTO {table} ({columns}) VALUES ({', '.join('?' * len(row))}) ON CONFLICT (id) DO UPDATE SET "
                                        + ", ".join(f"{c} = excluded.{c}" for c in row), tuple(row.values()))
            for table in reversed(before):
                for number in set(after[table]) - set(before[table]):
                    self.db.execute(f"DELETE FROM {table} WHERE id = ?", (number,))

    # ------------------------------------------------ reminders already spoken

    def was_said(self, reminder):
        if reminder.kind == "morning":
            return self.get("morning_told") == reminder.at.isoformat()
        return self.db.execute("SELECT 1 FROM said WHERE task_id = ? AND kind = ? AND at = ?",
                               (reminder.task.id, reminder.kind, reminder.at.isoformat())).fetchone() is not None

    def mark_said(self, reminder):
        if reminder.kind == "morning":
            self.set("morning_told", reminder.at.isoformat())
            return
        self._run("INSERT OR IGNORE INTO said VALUES (?, ?, ?)",
                  (reminder.task.id, reminder.kind, reminder.at.isoformat()))

    # ------------------------------------------------ what the assistant learns from (see memory.py)

    def past(self, most=400):
        """Their latest tasks, newest first. The ticked copies of a repeating task count once."""
        rows = self.db.execute("SELECT id, title, section_id, day, time, repeat, placed, heard FROM tasks "
                               "WHERE copy_of IS NULL ORDER BY id DESC LIMIT ?", (most,))
        return [Past(**{**r, "day": r["day"] and date.fromisoformat(r["day"]), "time": r["time"] and time.fromisoformat(r["time"])}) for r in map(dict, rows)]

    def taught(self):
        return [tuple(r) for r in self.db.execute("SELECT said, means FROM taught ORDER BY rowid")]

    def teach(self, said, means):
        self._run("INSERT OR REPLACE INTO taught VALUES (?, ?)", (said, means))

    def unteach(self, said):
        self._run("DELETE FROM taught WHERE said = ?", (said,))

    def told(self):
        """[(what it is about, their own words)] of what they said about themselves (facts.py), oldest first."""
        return [tuple(r) for r in self.db.execute("SELECT about, words FROM told ORDER BY rowid")]

    def tell(self, about, words):
        self._run("INSERT OR REPLACE INTO told VALUES (?, ?)", (about, words))

    def untell(self, about):
        self._run("DELETE FROM told WHERE about = ?", (about,))

    def note_question(self, words, now):
        self._run("INSERT INTO asked (at, words) VALUES (?, ?)", (now.isoformat(), words))
        self._run("DELETE FROM asked WHERE id <= (SELECT MAX(id) FROM asked) - 300")

    def asked(self):
        """(number, moment, words) of the latest questions, newest first."""
        return [(r["id"], datetime.fromisoformat(r["at"]), r["words"]) for r in
                self.db.execute("SELECT * FROM asked ORDER BY id DESC")]

    def newest_ids(self):
        """The number of the last task and of the last question."""
        return tuple(self.db.execute(f"SELECT COALESCE(MAX(id), 0) FROM {table}").fetchone()[0] for table in ("tasks", "asked"))

    def forget(self, about, up_to):
        """Learn nothing about this from tasks or questions up to this number."""
        self._run("INSERT OR REPLACE INTO forgotten VALUES (?, ?)", (about, up_to))

    def forgotten(self):
        """{about: number}"""
        return {r["about"]: r["up_to"] for r in self.db.execute("SELECT * FROM forgotten")}

    # ------------------------------------------------ settings

    def get(self, key):
        row = self.db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return json.loads(row["value"]) if row else DEFAULTS[key]

    def set(self, key, value):
        if key not in DEFAULTS:
            raise KeyError(key)
        self._run("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, json.dumps(value)))
