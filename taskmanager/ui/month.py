"""The calendar: a whole month, with the chosen day's tasks underneath."""

import calendar
from datetime import date

from kivy.graphics import Color, Rectangle, SmoothEllipse, SmoothLine
from kivy.metrics import dp
from kivy.uix.gridlayout import GridLayout
from kivy.uix.widget import Widget

from ..lang import digits, t
from ..when import long_date, month_name, short_weekday
from .kit import BEHIND_BAR, Button, Card, Column, Header, IconButton, Pill, Row, Scroll, SkyHeading, Text, _Pressable, letters_of
from .look import look, rgb
from .tasks import task_list

FIRST_WEEKDAY = calendar.MONDAY


class DayCell(_Pressable, Widget):
    """One day: a number with some dots under it. Drawn as one piece, because a month has 42 of them."""

    def __init__(self, day, chosen, is_today, faded, dots, on_tap):
        super().__init__(size_hint_y=None, height=dp(48))
        self.label = long_date(day)
        ink = look.on_action if chosen else look.soft if faded else look.ink
        number = letters_of("ExtraBold" if is_today or chosen else "Regular", 17, text=digits(day.day))
        number.refresh()
        self._high = .55 if dots else .48
        with self.canvas:
            Color(*(look.action if chosen or is_today else (0, 0, 0, 0)))
            self._circle = SmoothEllipse(size=(dp(44), dp(44))) if chosen else SmoothLine(width=dp(1.1)) if is_today else None
            Color(*ink)
            self._number = Rectangle(texture=number.texture, size=number.texture.size)
            self._dots = []
            for color in dots[:3]:
                Color(*(look.on_action if chosen else rgb(color)))
                self._dots.append(SmoothEllipse(size=(dp(5), dp(5))))
        self.bind(pos=self._place, size=self._place, on_release=lambda *_: on_tap(day))

    def _place(self, *_):
        x, y, half = self.x + self.width / 2, self.y + self.height / 2, dp(22)
        if isinstance(self._circle, SmoothEllipse):
            self._circle.pos = x - half, y - half
        elif self._circle:
            self._circle.circle = x, y, half
        wide, tall = self._number.size
        self._number.pos = int(x - wide / 2), int(y + (self._high - .5) * 2 * half - tall / 2)
        step = dp(5 + 3)
        for n, dot in enumerate(self._dots):
            dot.pos = x - (len(self._dots) * step - dp(3)) / 2 + n * step, y - .3 * 2 * half - dp(2.5)


def month_grid(year, month, chosen, today, dots, on_day):
    """Seven columns of days. dots is {day: [colours]}."""
    grid = GridLayout(cols=7, size_hint_y=None)
    grid.bind(minimum_height=grid.setter("height"))
    for n in range(7):
        grid.add_widget(Text(short_weekday((FIRST_WEEKDAY + n) % 7), 13, "SemiBold", look.soft, "center"))
    for week in calendar.Calendar(FIRST_WEEKDAY).monthdatescalendar(year, month):
        for day in week:
            grid.add_widget(DayCell(day, day == chosen, day == today, day.month != month, dots.get(day, []), on_day))
    return grid


def step_month(year, month, by):
    n = year * 12 + month - 1 + by
    return n // 12, n % 12 + 1


class CalendarScreen:
    name = "calendar"

    def __init__(self, app):
        self.app = app
        today = app.clock().date()
        self.chosen = today
        self.year, self.month = today.year, today.month

    def choose(self, day):
        self.chosen, self.year, self.month = day, day.year, day.month

    def show(self, day):
        self.choose(day)
        self.app.refresh()

    def _step(self, by):
        self.year, self.month = step_month(self.year, self.month, by)
        today = self.app.clock().date()
        self.chosen = today if (today.year, today.month) == (self.year, self.month) else date(self.year, self.month, 1)
        self.app.refresh(slide=by)

    def build(self):
        app = self.app
        today = app.clock().date()
        arrows = Row(IconButton("left", lambda: self._step(-1), t("Month before"), color=look.ink, back=look.card),
                     IconButton("right", lambda: self._step(1), t("Month after"), color=look.ink, back=look.card),
                     gap=8, size_hint_x=None)
        top = Header(f"{month_name(self.month)} {digits(self.year)}", after=arrows)
        dots = {}
        for by in (-1, 0, 1):  # the grid also shows the ends of the months either side
            dots.update(app.store.colors_by_day(*step_month(self.year, self.month, by)))
        body = Column(Card(month_grid(self.year, self.month, self.chosen, today, dots, self.show), padding=(8, 12, 8, 8)),
                      gap=16, padding=(14, 2, 14, BEHIND_BAR))
        tasks = app.store.tasks_on(self.chosen)
        heading = Row(SkyHeading(long_date(self.chosen)), gap=8)
        if self.chosen != today:
            heading.add_widget(Pill(t("Today"), lambda: self.show(today), back=look.card))
        body.add_widget(heading)
        body.add_widget(task_list(app, tasks, show_day=False) if tasks else
                        Card(Text(t("No tasks on this day."), 16, color=look.soft)))
        body.add_widget(Button(t("Add to this day"), lambda: app.edit(day=self.chosen), icon="plus"))
        return top, Scroll(body)
