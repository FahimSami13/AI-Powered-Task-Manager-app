"""The things the online AI may do here: change tasks and settings, and use the phone."""

import re
from datetime import date, datetime, time, timedelta

from . import lang
from .backgrounds import NAMES
from .lang import t
from .reminders import switch_morning
from .repeat import Repeat, UNITS
from .when import DAYS, at_time, say_day


class Wrong(Exception):
    """A tool was used in a way that can't work. The words go back to the AI."""


def _tool(name, description, needs=(), /, **fields):
    return {"name": name, "description": description,
            "input_schema": {"type": "object", "properties": fields, "required": list(needs)}}


def _text(description):
    return {"type": "string", "description": description}


def _one_of(description, *choices):
    return {"type": "string", "enum": list(choices), "description": description}


_ID = {"type": "integer", "description": "The task's number from the newest <app> block."}
_TASK = {
    "title": _text("Short, without the day or time in it."),
    "day": _text("YYYY-MM-DD, or \"none\" for no date."),
    "time": _text("24-hour HH:MM, or \"none\" for no time. Needs a day."),
    "section": _text("Name of a section. It is made if it does not exist, so use an existing name unless they asked for a new one."),
    "project": _text("Name of a project, or \"none\". It is made if it does not exist."),
    "notes": _text("Extra details worth keeping."),
    "repeat": {"type": "object", "description": "How it comes round again. Leave out for a one-time task.",
               "properties": {
                   "every": {"type": "integer", "description": "1 for every, 2 for every second, up to 99."},
                   "unit": _one_of("", *UNITS),
                   "weekdays": {"type": "array", "items": {"type": "string", "enum": DAYS},
                                "description": "Only with unit week, for certain days."}},
               "required": ["every", "unit"]},
}

_TOOLS = [
    (None, _tool("add_task", "Add one task. Call it once per task whenever someone mentions something they need to do, "
                 "remember or be reminded of. Never for a task that is in the open tasks already: that is change_task.", ["title"], **_TASK,
                 another={"type": "boolean", "description": "True only when they clearly want a second task with the same title."})),
    (None, _tool("change_task", "Change an open task: rename it, move it to another day or time, put it in another "
                 "section or project, or make it repeat. Send only what changes.", ["id"], id=_ID, **_TASK,
                 stop_repeating={"type": "boolean", "description": "True to make it a one-time task."})),
    (None, _tool("finish_task", "Tick a task off when someone says they did it.", ["id"], id=_ID)),
    (None, _tool("delete_task", "Delete a task for good, when someone wants it gone rather than done.", ["id"], id=_ID)),
    (None, _tool("read_done_tasks", "Read the tasks that were finished lately, for questions about what got done.")),
    (None, _tool("change_group", "Make, rename or delete a section or a project.", ["kind", "action", "name"],
                 kind=_one_of("", "section", "project"), action=_one_of("", "make", "rename", "delete"),
                 name=_text("Its name now, or the name for a new one."), new_name=_text("Only for rename."))),
    (None, _tool("change_setting", "Change how the app looks or sounds when someone asks for it.", ["setting", "value"],
                 setting=_one_of("", "background", "language", "speak", "morning"),
                 value=_text(f"background: one of {', '.join(f'{k} ({v})' for k, v in NAMES.items())}. "
                             "language: en or bn. speak: on or off. morning, which reads out all tasks of the day every morning: on, off or a time like 07:30."))),
    (None, _tool("open_screen", "Show a screen of the app, or one of their projects.", ["screen"],
                 screen=_one_of("", "tasks", "calendar", "projects", "settings"),
                 project=_text("Only with the screen \"projects\": the name of the one project to show."))),
    ("contacts", _tool("find_contact", "Look up a person's phone number by name. Always do this before call or "
                       "write_message unless a number was given.", ["name"], name=_text("Part of the name is enough."))),
    ("call", _tool("call", "Phone someone.", ["name", "number"], name=_text("Who it is."), number=_text("The number."))),
    ("message", _tool("write_message", "Open a text or WhatsApp message with the words already typed. The person presses "
                      "send themselves, so say it is ready, not sent.", ["number", "text"], number=_text("The number."),
                      text=_text("The message."), app=_one_of("sms if they did not say.", "sms", "whatsapp"))),
    ("calendar", _tool("read_calendar", "Read the phone's calendar, which includes Google Calendar. Use it for questions "
                       "about their day, meetings or free time.", ["first", "last"], first=_text("First day, YYYY-MM-DD."),
                       last=_text("Last day, YYYY-MM-DD."))),
    ("calendar", _tool("add_to_calendar", "Put an event in the phone's calendar. Only when they ask for the calendar; "
                       "ordinary reminders are tasks.", ["title", "day", "start"], title=_text("Its name."),
                       day=_text("YYYY-MM-DD."), start=_text("HH:MM."),
                       minutes={"type": "integer", "description": "How long. 60 if not said."})),
    ("google", _tool("search_google", "Show Google results on the screen, when they say \"google it\" or want to look "
                     "for themselves.", ["query"], query=_text("What to look for."))),
    ("maps", _tool("open_map", "Show a place, or the way to it, in Google Maps.", ["place"], place=_text("The place."),
                   directions={"type": "boolean", "description": "True for the way there."})),
    ("apps", _tool("open_app", "Open another app on the phone, such as YouTube or Gmail.", ["name"], name=_text("Its name."))),
]


class Tools:
    NEED_YES = {"delete_task", "call", "add_to_calendar"}

    def __init__(self, store, clock, device):
        self.store, self.clock, self.device = store, clock, device
        self.start()

    def start(self):
        """A new question: nothing touched or opened yet."""
        self.touched, self.opened = set(), ""

    def offered(self):
        return [tool for need, tool in _TOOLS if need is None or need in self.device.can] + [
            {"type": "web_search_20260318", "name": "web_search", "max_uses": 4}]

    # ------------------------------------------------ checking what was asked for

    def _check(self, name, what):
        tool = next((tool for tool in self.offered() if tool["name"] == name and "input_schema" in tool), None)
        if not tool:
            raise Wrong(f"There is no tool called {name}.")
        what = what if isinstance(what, dict) else {}
        fields = tool["input_schema"]["properties"]
        kinds = {"string": str, "integer": int, "boolean": bool, "object": dict, "array": list}
        for field in tool["input_schema"]["required"]:
            if what.get(field) in (None, ""):
                raise Wrong(f"{field} is missing.")
        for field, value in what.items():
            if field not in fields:
                raise Wrong(f"{name} has no {field}.")
            kind = fields[field]["type"]
            if not isinstance(value, kinds[kind]) or (kind == "integer" and isinstance(value, bool)):
                raise Wrong(f"{field} must be a {kind}.")
            if value not in fields[field].get("enum", [value]):
                raise Wrong(f"{field} must be one of {', '.join(fields[field]['enum'])}.")
        return what

    def run(self, name, what):
        """Do it and return what to tell the AI."""
        what = self._check(name, what)
        try:
            return getattr(self, "_" + name)(**what)
        except (ValueError, KeyError) as problem:
            raise Wrong(problem.args[0] if problem.args else "That didn't work.")
        except (OSError, NotImplementedError, PermissionError) as problem:
            raise Wrong(f"The phone could not do that: {problem}")

    def question(self, name, what):
        """What to ask the person before doing it."""
        what = self._check(name, what)
        if name == "delete_task":
            return t("Delete {title}?", title=self._task(what["id"]).title)
        if name == "call":
            return t("Call {name} on {number}?", name=what["name"], number=what["number"])
        start = self._moment(what["day"], what["start"])
        return t("Put {title} in your calendar, {when}?", title=what["title"],
                 when=f"{say_day(start.date(), self.clock().date())} {at_time(start.time())}")

    # ------------------------------------------------ reading what the AI wrote

    def _task(self, task_id):
        try:
            task = self.store.task(task_id)
        except KeyError:
            task = None
        if not task or task.done:
            raise Wrong(f"There is no open task number {task_id}.")
        return task

    @staticmethod
    def _day(text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            raise Wrong("Write days as YYYY-MM-DD.")

    @staticmethod
    def _time(text):
        if not re.fullmatch(r"[0-2]\d:[0-5]\d", text) or text >= "24":
            raise Wrong("Write times as HH:MM, like 17:00.")
        return time.fromisoformat(text)

    def _moment(self, day, start):
        return datetime.combine(self._day(day), self._time(start))

    def _group(self, kind, name):
        """The section or project with this name, made if there is none."""
        with lang.talking("bn"):
            groups = {k.casefold(): g for g in getattr(self.store, kind + "s")() for k in (g.name, lang.group_name(g))}
        return groups.get(name.strip().casefold()) or getattr(self.store, "add_" + kind)(name)

    def _fields(self, title=None, day=None, time=None, section=None, project=None, notes=None, repeat=None):
        fields = {}
        if title is not None:
            fields["title"] = title
        if notes is not None:
            fields["notes"] = notes
        if day is not None:
            fields["day"] = None if day == "none" else self._day(day)
        if time is not None:
            fields["time"] = None if time == "none" else self._time(time)
        if fields.get("day", 0) is None:
            fields.setdefault("time", None)
            fields["repeat"] = None
        if repeat is not None:
            days = repeat.get("weekdays") or []
            if not set(days) <= set(DAYS):
                raise Wrong("weekdays must be names like monday.")
            try:
                fields["repeat"] = Repeat(int(repeat.get("every", 1)), repeat.get("unit"), tuple(sorted(DAYS.index(d) for d in days)))
            except (TypeError, ValueError):
                raise Wrong("repeat needs every (1 to 99) and unit (day, week, month or year).")
        if section is not None:
            fields["section_id"] = self._group("section", section).id
        if project is not None:
            fields["project_id"] = None if project == "none" else self._group("project", project).id
        return fields

    def _saved(self, task):
        self.touched.add(task.id)
        when = f"{DAYS[task.day.weekday()]} {task.day}" + (f" {task.time:%H:%M}" if task.time else "") if task.day else "no date"
        return f"Saved as number {task.id}: {task.title}, {when}."

    # ------------------------------------------------ tasks

    def _add_task(self, title, another=False, **what):
        if what.get("time", "none") != "none" and what.get("day", "none") == "none":
            raise Wrong("A time needs a day.")
        if what.get("repeat") and what.get("day", "none") == "none":
            what["day"] = self.clock().date().isoformat()
        title = " ".join(title.split())
        if not title:
            raise Wrong("title is empty.")
        there = next((x for x in self.store.tasks() if x.title.casefold() == title.casefold() and self._same_project(x, what.get("project"))), None)
        if there and not another:
            raise Wrong(f"{there.title} is on the list already, as number {there.id}. To move or change it use change_task with that number. "
                        "Only if they clearly want a second one, call add_task again with another set to true.")
        return self._saved(self.store.add_task(**self._fields(title, **what), now=self.clock()))

    def _same_project(self, task, name):
        """Is it in the project they name? With none named, any will do."""
        if name is None:
            return True
        project = next((x for x in self.store.projects() if x.id == task.project_id), None)
        return (project.name.casefold() if project else "none") == name.strip().casefold()

    def _change_task(self, id, stop_repeating=False, **what):
        task = self._task(id)
        fields = self._fields(**what)
        if stop_repeating:
            fields["repeat"] = None
        if fields.get("repeat") and not fields.get("day", task.day):
            fields["day"] = self.clock().date()
        return self._saved(self.store.update_task(task.id, **fields, now=self.clock()))

    def _finish_task(self, id):
        task = self._task(id)
        self.store.set_done(task.id, True, now=self.clock())
        return f"{task.title} is done." + (f" It comes round again on {self.store.task(id).day}." if task.repeat else "")

    def _delete_task(self, id):
        task = self._task(id)
        self.store.delete_task(task.id)
        return f"{task.title} is deleted."

    def _read_done_tasks(self):
        done = self.store.finished(30)
        return "\n".join(f"{x.title} | finished {at:%Y-%m-%d %H:%M}" for x, at in done) or "Nothing finished yet."

    def _change_group(self, kind, action, name, new_name=""):
        if action == "make":
            return f"Made {getattr(self.store, 'add_' + kind)(name).name}."
        group = next((g for g in getattr(self.store, kind + "s")() if g.name.casefold() == name.strip().casefold()), None)
        if not group:
            raise Wrong(f"There is no {kind} called {name}.")
        if action == "rename":
            getattr(self.store, "rename_" + kind)(group.id, new_name)
            return f"{group.name} is now {new_name}."
        getattr(self.store, "delete_" + kind)(group.id)
        return f"{group.name} is deleted. Its tasks were kept."

    # ------------------------------------------------ the app

    def _change_setting(self, setting, value):
        if setting == "morning":
            at = self._time(value) if value not in ("on", "off") else None
            switch_morning(self.store, self.clock(), value != "off", at)
            return f"The day is read out every morning at {self.store.get('day_only_time')}." if value != "off" else "The day is no longer read out in the morning."
        allowed = {"background": {k: k for k in NAMES}, "language": {k: k for k in lang.LANGUAGES},
                   "speak": {"on": True, "off": False}}[setting]
        if value not in allowed:
            raise Wrong(f"{setting} can be {', '.join(allowed)}.")
        self.store.set(setting, allowed[value])
        return f"{setting} is now {value}."

    def _open_screen(self, screen, project=""):
        self.opened = screen
        if project:
            theirs = {p.name.casefold(): p for p in self.store.projects()}
            one = theirs.get(project.strip().casefold())
            if not one:
                self.opened = ""
                raise Wrong(f"There is no project called {project}. There is: {', '.join(p.name for p in theirs.values()) or 'none'}.")
            self.opened, screen = f"projects/{one.id}", one.name
        return f"{screen} is on the screen now."

    # ------------------------------------------------ the phone

    def _find_contact(self, name):
        found = self.device.contacts(name)
        return "\n".join(f"{n}: {number}" for n, number in found[:10]) or f"Nobody called {name} in the contacts."

    def _call(self, name, number):
        self.device.call(number)
        return f"Calling {name}."

    def _write_message(self, number, text, app="sms"):
        self.device.message(number, text, app)
        return "The message is open and ready to send."

    def _read_calendar(self, first, last):
        events = self.device.events(self._day(first), self._day(last))
        return "\n".join(f"{title} | {start} to {end}" for title, start, end in events) or "The calendar is empty then."

    def _add_to_calendar(self, title, day, start, minutes=60):
        begins = self._moment(day, start)
        self.device.add_event(title, begins, begins + timedelta(minutes=max(5, minutes)))
        return f"{title} is in the calendar."

    def _search_google(self, query):
        self.device.google(query)
        return "Google is open with the results."

    def _open_map(self, place, directions=False):
        self.device.map(place, directions)
        return "Maps is open."

    def _open_app(self, name):
        found = self.device.open_app(name)
        if not found:
            raise Wrong(f"There is no app called {name} on this phone.")
        return f"{found} is open."
