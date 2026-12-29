"""Tasks that come round again: every day, every Monday and Thursday, every 2 months..."""

import calendar
from dataclasses import dataclass
from datetime import timedelta

UNITS = ("day", "week", "month", "year")


@dataclass(frozen=True)
class Repeat:
    every: int = 1
    unit: str = "day"
    days: tuple = ()  # for weeks: which weekdays, Monday is 0. Empty means the first day's weekday.

    def __post_init__(self):
        if self.unit not in UNITS or not 1 <= self.every <= 99 or not all(d in range(7) for d in self.days):
            raise ValueError("That is not a way a task can repeat.")

    def __str__(self):
        return f"{self.every} {self.unit} {','.join(map(str, self.days))}".strip()

    @classmethod
    def read(cls, text):
        every, unit, *days = text.split()
        return cls(int(every), unit, tuple(int(d) for d in days[0].split(",")) if days else ())

    def falls_on(self, first, day):
        """Does a task that started on `first` come round on `day`?"""
        if day < first:
            return False
        if self.unit == "day":
            return (day - first).days % self.every == 0
        if self.unit == "week":
            weeks = ((day - timedelta(day.weekday())) - (first - timedelta(first.weekday()))).days // 7
            return weeks % self.every == 0 and day.weekday() in (self.days or (first.weekday(),))
        months = (day.year - first.year) * 12 + day.month - first.month
        last = calendar.monthrange(day.year, day.month)[1]
        step = self.every * (12 if self.unit == "year" else 1)
        return months % step == 0 and day.day == min(first.day, last)

    def next_day(self, first, after):
        """The next time it comes round, later than `after`."""
        day = max(after, first - timedelta(1))
        while True:
            day += timedelta(1)
            if self.falls_on(first, day):
                return day
