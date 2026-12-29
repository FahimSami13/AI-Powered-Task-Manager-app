"""The first screen: your day at a glance, then every task by how soon it is."""

from datetime import timedelta

from kivy.clock import Clock

from ..agenda import groups, is_overdue
from ..lang import digits, group_name, t
from ..when import long_date, say_day, say_repeat, say_time, short_weekday
from .kit import (BEHIND_BAR, Button, Card, Check, Column, Dot, Icon, Pill, Ring, Row, Scroll, SkyHeading, TapColumn,
                  Text, Word, Wrap, centred, section_badge)
from .look import color_of, icon_for, look, rgb
from .wake import first_card


def when_words(task, today):
    if task.day is None:
        return ""
    day = say_day(task.day, today)
    return day[0].upper() + day[1:] + (f", {say_time(task.time)}" if task.time else "")


def task_row(app, task, show_day=True, on_page=False):
    """One task. The circle ticks it off; the words open it."""
    now = app.clock()
    section = app.section(task.section_id)
    project = app.project(task.project_id)
    when = when_words(task, now.date()) if show_day else (say_time(task.time) if task.time else "")
    late = is_overdue(task, now)
    tint = color_of(section)

    details = Wrap(gap=5)
    if when:
        details.add_widget(Icon("clock", 17, look.late if late else look.action, height=24))
        details.add_widget(Word(when + "  ", 14, "SemiBold", look.late if late else look.ink))
    if task.repeat:
        details.add_widget(Icon("repeat", 17, look.action, height=24))
        said = say_repeat(task.repeat)
        details.add_widget(Word(said[0].upper() + said[1:] + "  ", 14, "Regular", look.soft))
    about = " · ".join(filter(None, [group_name(section), project and project.name]))
    details.add_widget(Word(about, 14, "Regular", look.soft))

    def tick(check):
        check.done = not check.done
        app.store.set_done(task.id, check.done, now=app.clock())
        Clock.schedule_once(lambda _: app.refresh(), .3)

    words = TapColumn(Text(task.title, 17, "SemiBold", look.soft if task.done else look.ink), details,
                      gap=2, on_tap=lambda: app.edit(task), label=t("Change {title}", title=task.title))
    tick_words = t("Not done: {title}" if task.done else "Done: {title}", title=task.title)
    return Row(Check(tint, task.done, tick, tick_words), words, section_badge(section, tint, 36),
               gap=5, padding=(6, 11, 14, 10), color=look.card_strong if on_page else look.card, radius=18)


def task_list(app, tasks, show_day=True, on_page=False):
    return Column(*[task_row(app, x, show_day, on_page) for x in tasks], gap=8)


def one_by_one(app, page, tasks, title="", late=False, show_day=True):
    """Put a group of tasks on the page, one for each next(). See kit.Scroll."""
    rows = Column(gap=8)
    if title:
        rows.add_widget(SkyHeading(title, late))
    for n, task in enumerate(tasks):
        if not n:
            page.add_widget(rows)
        rows.add_widget(task_row(app, task, show_day))
        yield


class TasksScreen:
    name = "tasks"

    def __init__(self, app):
        self.app = app
        self.section_id = None  # None shows every section
        self.show_done = False

    def build(self):
        app, store = self.app, self.app.store
        now = app.clock()
        if self.section_id not in [s.id for s in store.sections()]:
            self.section_id = None

        body = Column(self._hello(now), self._week(now.date()), self._sections(), gap=14,
                      padding=(16, 26, 16, BEHIND_BAR))
        first = first_card(app)
        if first:
            body.add_widget(first)
        body.add_widget(Button(t("Add a task"), lambda: app.edit(section_id=self.section_id), icon="plus"))
        tasks = store.tasks(section_id=self.section_id)
        if not tasks:
            body.add_widget(Card(Text(t("Nothing here yet."), 19, "ExtraBold"),
                                 Text(t("Tap Add a task, or tap the microphone and say “{example}”.",
                                        example=t("Add call mum tomorrow at 5 PM")), 16, color=look.soft), gap=4))
        return None, Scroll(body, self._all_tasks(body, tasks, now), app.made_before)

    def _all_tasks(self, body, tasks, now):
        app = self.app
        for title, items in groups(tasks, now):
            yield from one_by_one(app, body, items, t(title), title == "Overdue", title not in ("Today", "Tomorrow"))
        done = app.store.tasks(done=True, section_id=self.section_id)
        if done:
            words = t("Hide done tasks") if self.show_done else t("Show {n} done", n=len(done))
            body.add_widget(centred(Pill(words, self._toggle_done, icon="up" if self.show_done else "check", back=look.card)))
            if self.show_done:
                yield from one_by_one(app, body, done)

    def _hello(self, now):
        """A greeting, the day in one sentence, and how much of today is done."""
        app = self.app
        done, left = app.store.done_on(now.date()), len(app.store.tasks_on(now.date()))
        total = done + left
        ring = Ring(done / total if total else 0, f"{digits(done)}/{digits(total)}" if left else None,
                    look.voice if look.is_dark else look.action, look.line, look.ink, size=78, thick=7, middle=look.card)
        listen = Pill(t("Read it to me"), lambda: app.speak(app.assistant.headline()), icon="speaker", back=look.voice)
        for part in listen.children:
            part.color = look.on_voice
        who = [Pill(app.accounts.email.split("@")[0] or t("Sign in"), app.open_sign_in, icon="user", back=look.card,
                    label=t("Switch account"))] if app.accounts.emails else []
        return Column(
            Row(Column(Text(f"{app.assistant.greeting()}  ·  {long_date(now.date())}", 15, "SemiBold", look.sky_soft),
                       Text(app.assistant.headline(), 26, "ExtraBold", look.sky), gap=2), ring, gap=14),
            Row(listen, Text(""), *who, gap=0), gap=10, padding=(4, 0, 2, 40))

    def _week(self, today):
        """The next seven days. A dot for every section with something to do."""
        app, dots, days = self.app, {}, Row(gap=2)
        for day in (today, today + timedelta(days=6)):
            dots.update(app.store.colors_by_day(day.year, day.month))
        for n in range(7):
            day = today + timedelta(days=n)
            ink = look.on_action if n == 0 else look.ink
            marks = Row(*[Dot(ink if n == 0 else rgb(c), 5) for c in dots.get(day, [])[:3]], gap=3, size_hint=(None, None), height=6)
            days.add_widget(TapColumn(
                Text(short_weekday(day.weekday()), 13, "SemiBold", ink if n == 0 else look.soft, "center"),
                Text(digits(day.day), 19, "ExtraBold", ink, "center"), centred(marks), gap=0, padding=(0, 7, 0, 9),
                on_tap=lambda d=day: app.show_day(d), label=long_date(day), radius=15, color=look.action if n == 0 else None))
        return Column(days, padding=(6, 6), color=look.card, radius=20)

    def _toggle_done(self):
        self.show_done = not self.show_done
        self.app.refresh()

    def _sections(self):
        def pick(section_id):
            self.section_id = section_id
            self.app.refresh()

        wrap = Wrap(Pill(t("All"), lambda: pick(None), chosen=self.section_id is None, back=look.card), gap=8)
        for s in self.app.store.sections():
            wrap.add_widget(Pill(group_name(s), lambda s=s: pick(s.id), chosen=self.section_id == s.id, icon=icon_for(s.name),
                                 tint=color_of(s), back=look.card))
        wrap.add_widget(Pill("", lambda: self.app.ask_name(t("New section"), "", self._add), icon="plus",
                             label=t("New section"), back=look.card))
        return wrap

    def _add(self, name):
        self.section_id = self.app.store.add_section(name).id
