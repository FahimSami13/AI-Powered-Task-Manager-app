"""Add or change a task."""

from datetime import datetime, time, timedelta

from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout

from ..lang import digits, group_name, t
from ..reminders import day_only_time, reminders_for, spoken_text
from ..repeat import Repeat
from ..store import Task
from ..understand import capital
from ..when import month_name, say_day, say_repeat, say_time, short_weekday
from .kit import (Button, Column, Field, Heading, Icon, IconButton, Pill, Row, Scroll, Toggle, Text, Word, Wrap,
                  centred)
from .look import color_of, icon_for, look
from .month import month_grid, step_month


class Editor(BoxLayout):
    def __init__(self, app, task=None, day=None, section_id=None, project_id=None):
        super().__init__(orientation="vertical")
        self.app, self.task = app, task
        self.day = task.day if task else day
        self.time = task.time if task else None
        self.section_id = task.section_id if task else section_id or app.store.sections()[0].id
        self.placed, self.guessed, self.usual = bool(task or section_id), False, None  # did the person choose the section?
        self.project_id = task.project_id if task else project_id
        self.repeat = task.repeat if task else None
        self.remind_hour = task.remind_hour if task else True
        self.remind_due = task.remind_due if task else True
        shown = self.day or app.clock().date()
        self.month = (shown.year, shown.month)
        self.picking_day = False

        self.title = Field(task.title if task else "", t("What needs doing?"), size=20, on_enter=self.save)
        self.title.bind(text=self._title_changed)
        self._suggest_soon = Clock.create_trigger(self._suggest, .35)
        self.notes = Field(task.notes if task else "", t("Notes"), lines=3)
        self.problem = Text("", 15, "SemiBold", look.late)

        top = Row(IconButton("close", app.close, t("Close")),
                  Text(t("Change task") if task else t("New task"), 19, "ExtraBold"),
                  Pill(t("Save"), self.save, chosen=True), gap=6, padding=(8, 14, 16, 10))
        self.section_part, self.project_part = Column(gap=8), Column(gap=8)
        self.day_part, self.time_part = Column(gap=10), Column(gap=10)
        self.repeat_part, self.voice_part = Column(gap=10), Column(gap=10)
        self.when_part = Column(gap=22)
        body = Column(Column(self.title, self.problem, gap=4), self.section_part, self.when_part, self.project_part,
                      self.notes, gap=22, padding=(16, 6, 16, 28))
        if task:
            body.add_widget(Button(t("Delete task"), self._delete, icon="trash", kind="danger"))
        self.add_widget(top)
        self.add_widget(Scroll(body))
        self._draw()
        if not task:
            Clock.schedule_once(lambda _: setattr(self.title, "focus", True), .3)

    def _title_changed(self, *_):
        self.problem.text = ""
        self._say_reminders()
        self._suggest_soon()

    def _suggest(self, *_):
        """While they type, pick the section where such tasks go, and remember their usual time for it."""
        memory, title = self.app.assistant.memory, self.title.text
        usual, section_id, guessed = memory.usual_time(title), self.section_id, self.guessed
        if not self.placed:
            section, _ = memory.place(title)
            section_id, guessed = (section or self.app.store.sections()[0]).id, bool(section)
        if self.parent and (usual, section_id, guessed) != (self.usual, self.section_id, self.guessed):
            self._set(usual=usual, section_id=section_id, guessed=guessed)

    def _draw(self):
        self.when_part.clear_widgets()
        parts = (self.day_part, self.time_part, self.repeat_part, self.voice_part) if self.day else (self.day_part,)
        for part in parts:
            self.when_part.add_widget(part)
        self._draw_groups()
        self._draw_day()
        self._draw_time()
        self._draw_repeat()
        self._say_reminders()

    def _set(self, **changes):
        for key, value in changes.items():
            setattr(self, key, value)
        if self.day is None:
            self.time = self.repeat = None
        self.app.softly(self._draw)

    # ------------------------------------------------ section and project

    def _draw_groups(self):
        store = self.app.store
        self.section_part.clear_widgets()
        self.section_part.add_widget(Heading(t("Section")))
        self.section_part.add_widget(Wrap(
            *[Pill(group_name(s), lambda s=s: self._set(section_id=s.id, placed=True, guessed=False), s.id == self.section_id,
                   icon=icon_for(s.name), tint=color_of(s))
              for s in store.sections()],
            Pill("", lambda: self.app.ask_name(t("New section"), "", self._new_section), icon="plus",
                 label=t("New section"))))
        if self.guessed:
            self.section_part.add_widget(Text(t("Chosen for you, because of what you did before."), 14, color=look.soft))
        self.project_part.clear_widgets()
        self.project_part.add_widget(Heading(t("Project")))
        self.project_part.add_widget(Wrap(
            Pill(t("None"), lambda: self._set(project_id=None), self.project_id is None),
            *[Pill(p.name, lambda p=p: self._set(project_id=p.id), p.id == self.project_id)
              for p in store.projects()],
            Pill("", lambda: self.app.ask_name(t("New project"), "", self._new_project), icon="plus",
                 label=t("New project"))))

    def _new_section(self, name):
        self._set(section_id=self.app.store.add_section(name).id, placed=True, guessed=False)

    def _new_project(self, name):
        self._set(project_id=self.app.store.add_project(name).id)

    # ------------------------------------------------ day

    def _draw_day(self):
        today = self.app.clock().date()
        tomorrow = today + timedelta(days=1)
        other = self.day not in (None, today, tomorrow)
        part = self.day_part
        part.clear_widgets()
        part.add_widget(Heading(t("Day")))
        part.add_widget(Wrap(
            Pill(t("No day"), lambda: self._set(day=None, picking_day=False), self.day is None),
            Pill(t("Today"), lambda: self._set(day=today, picking_day=False), self.day == today),
            Pill(t("Tomorrow"), lambda: self._set(day=tomorrow, picking_day=False), self.day == tomorrow),
            Pill(say_day(self.day, today) if other else t("Pick a day"),
                 lambda: self._set(picking_day=not self.picking_day), other, icon="calendar")))
        if self.picking_day:
            year, month = self.month
            part.add_widget(Column(
                Row(Text(f"{month_name(month)} {digits(year)}", 17, "ExtraBold"),
                    IconButton("left", lambda: self._set(month=step_month(*self.month, -1)), t("Month before")),
                    IconButton("right", lambda: self._set(month=step_month(*self.month, 1)), t("Month after")), gap=0),
                month_grid(year, month, self.day, today, self.app.store.colors_by_day(year, month),
                           lambda day: self._set(day=day, picking_day=False, month=(day.year, day.month))),
                gap=6, padding=(12, 6, 8, 10), outline=look.line, radius=16))

    # ------------------------------------------------ time

    def _draw_time(self):
        part = self.time_part
        part.clear_widgets()
        if self.day is None:
            return
        part.add_widget(Heading(t("Time")))
        usual = self.usual and self.time is None and datetime.combine(self.day, self.usual) > self.app.clock()
        part.add_widget(Wrap(Pill(t("No time"), lambda: self._set(time=None), self.time is None),
                             *([Pill(t("{time}, as usual", time=say_time(self.usual)), lambda: self._set(time=self.usual), icon="star")]
                               if usual else []),
                             Pill(say_time(self.time) if self.time else t("Set a time"), self._start_time,
                                  self.time is not None, icon="clock")))
        if self.time:
            part.add_widget(Row(
                self._stepper(digits(self.time.hour % 12 or 12), t("1 hour"), 60),
                Word(":", 28, "ExtraBold"),
                self._stepper(digits(f"{self.time.minute:02d}"), t("5 minutes"), 5),
                self._stepper(t("AM") if self.time.hour < 12 else t("PM"), t("12 hours"), 12 * 60),
                gap=10, padding=(10, 8, 10, 8), outline=look.line, radius=16))

    def _start_time(self):
        if self.time is None:
            now = self.app.clock()
            soon = min(now.hour + 2, 23) if self.day == now.date() else 9
            self._set(time=time(soon, 0))

    def _stepper(self, words, what, minutes):
        def step(by):
            moved = datetime.combine(self.day, self.time) + timedelta(minutes=by)
            self._set(time=moved.time())

        return Column(
            centred(IconButton("up", lambda: step(minutes), t("Later by {what}", what=what))),
            Text(words, 28, "ExtraBold", align="center"),
            centred(IconButton("down", lambda: step(-minutes), t("Earlier by {what}", what=what))))

    # ------------------------------------------------ repeating

    def _draw_repeat(self):
        part = self.repeat_part
        part.clear_widgets()
        weekday = self.day.weekday() if self.day else 0
        choices = [None, Repeat(), Repeat(1, "week", (0, 1, 2, 3, 4)), Repeat(1, "week", (weekday,)), Repeat(1, "month"),
                   Repeat(1, "year")]
        weekly = self.repeat and self.repeat.unit == "week" and self.repeat.every == 1
        names = [t("Once"), t("Every day"), t("Weekdays"), t("Every week"), t("Every month"), t("Every year")]
        now = (3 if weekly and self.repeat != choices[2] else choices.index(self.repeat) if self.repeat in choices else None)
        part.add_widget(Heading(t("Repeat")))
        part.add_widget(Wrap(
            *[Pill(name, lambda c=choice: self._set(repeat=c), n == now, icon="repeat" if n == now and n else None)
              for n, (name, choice) in enumerate(zip(names, choices))],
            *([Pill(say_repeat(self.repeat), lambda: None, True, icon="repeat")] if now is None else [])))
        if now == 3:
            days = self.repeat.days or (weekday,)
            part.add_widget(Wrap(*[Pill(short_weekday(n), lambda n=n: self._flip_day(n, days), n in days) for n in range(7)]))

    def _flip_day(self, n, days):
        days = tuple(sorted(set(days) ^ {n}))
        if days:
            self._set(repeat=Repeat(1, "week", days))

    # ------------------------------------------------ what will be said

    def _say_reminders(self):
        """Show the exact words the assistant will say, with a switch for each."""
        part = self.voice_part
        part.clear_widgets()
        if self.day is None:
            return
        now = self.app.clock()
        title = " ".join(self.title.text.split()) or t("This task")
        draft = Task(0, title, "", self.section_id, None, self.day, self.time, True, True, False, now)
        part.add_widget(Heading(t("I'll say out loud")))
        together = self.app.store.get("morning") and self.time is None
        for r in reminders_for(draft, day_only_time(self.app.store)):
            is_hour = r.kind == "hour"
            on = together or (self.remind_hour if is_hour else self.remind_due)
            passed = r.at <= now
            at = f"{capital(say_day(r.at.date(), now.date()))}, {say_time(r.at.time())}"
            when = t("{when} has already passed", when=at) if passed else at
            lit = on and not passed
            ink = look.on_voice_soft if lit else look.soft
            change = (lambda v: self._set(remind_hour=v)) if is_hour else (lambda v: self._set(remind_due=v))
            row = Row(Icon("speaker" if lit else "speaker-off", 22, ink, fill=lit),
                      Column(Text(t("All tasks of the day, with this one") if together else f"“{spoken_text(r, r.at)}”", 16, "SemiBold", ink), Text(when, 14, color=ink), gap=3),
                      gap=12, padding=(14, 10, 10, 10), color=look.voice_soft if lit else look.card, radius=16)
            if not passed and not together:
                row.add_widget(Toggle(on, change, t("1 hour before") if is_hour else t("When it is due")))
            part.add_widget(row)

    # ------------------------------------------------ finishing

    def save(self):
        fields = dict(title=self.title.text, notes=self.notes.text, section_id=self.section_id,
                      project_id=self.project_id, day=self.day, time=self.time, repeat=self.repeat,
                      remind_hour=self.remind_hour, remind_due=self.remind_due, now=self.app.clock())
        try:
            if self.task:
                self.app.store.update_task(self.task.id, **fields)
            else:
                self.app.store.add_task(**fields, placed=self.placed)
        except ValueError as problem:
            self.problem.text = str(problem)
            return
        self.app.close()

    def _delete(self):
        task = self.task
        self.app.ask_yes(t("Delete {title}?", title=task.title), t("This can't be undone."), t("Delete task"),
                         lambda: self.app.store.delete_task(task.id))

