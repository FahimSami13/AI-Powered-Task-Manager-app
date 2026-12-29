"""Find a day and a time inside a sentence, and say days and times out loud.

    pull_when("call the bank tomorrow at three p m", now)
    -> rest="call the bank", day=tomorrow, time=15:00

Works on typed text and on speech, where numbers arrive as words.
No internet needed: it is all plain rules.
"""

import re
from collections import namedtuple
from datetime import date, datetime, time, timedelta

from . import lang
from .lang import t
from .repeat import Repeat

# day_guessed: only a time was given, so the day is the next one it fits
When = namedtuple("When", "rest day time day_guessed repeat", defaults=[False, None])

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july",
          "august", "september", "october", "november", "december"]

_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
         "fourteen fifteen sixteen seventeen eighteen nineteen").split()
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}
_NUMBERS = {w: n for n, w in enumerate(_ONES)}
_ORDINALS = {w: n for n, w in enumerate(
    ("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth "
     "thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth").split(), 1)}
_ORDINALS.update({"twentieth": 20, "thirtieth": 30})

_PART_HOUR = {"dawn": 6, "noon": 13, "morning": 9, "afternoon": 15, "evening": 18, "night": 20}

_DAY_NAMES = "|".join(DAYS)
_SHORT_DAYS = "mon|tues?|wed|thu(?:rs?)?|fri|sat|sun"
_MONTH_NAMES = "|".join(MONTHS + ["jan", "feb", "mar", "apr", "jun", "jul", "aug", "sept?", "oct", "nov", "dec"])
_GAP = "|"  # marks where something was already taken out


# ---------------------------------------------------------------- reading

_AFTER_A_TIME = {"", "in", "on", "for", "to", "today", "tomorrow", "and", "every"}


class _Words:
    """The sentence as matchable pieces, each remembering the word it came from."""

    def __init__(self, text):
        self.original = text.split()
        self.pieces = []  # (text to match, set of word positions)
        i = 0
        while i < len(self.original):
            i += self._read(i)

    def _plain(self, i):
        if i >= len(self.original):
            return ""
        word = self.original[i].lower().strip(",.!?;\"")
        word = re.sub(r"^([ap])\.?m$", r"\1m", word)
        return word.replace("'", "").replace("’", "")

    def _read(self, i):
        word, following = self._plain(i), self._plain(i + 1)
        if word in ("a", "p") and following == "m":
            self.pieces.append((word + "m", {i, i + 1}))
            return 2
        if word in ("a", "p") and following in _AFTER_A_TIME and self.pieces and re.fullmatch(r"\d{1,2}(?::\d{2})?", self.pieces[-1][0]):
            self.pieces.append((word + "m", {i}))  # "at ten thirty A in office": the m was not heard
            return 1
        if word in _TENS and _NUMBERS.get(following, 0) in range(1, 10):
            self.pieces.append((str(_TENS[word] + _NUMBERS[following]), {i, i + 1}))
            return 2
        if word in _TENS and _ORDINALS.get(following, 99) < 10:
            self.pieces.append((f"{_TENS[word] + _ORDINALS[following]}th", {i, i + 1}))
            return 2
        stuck = re.fullmatch(r"(\d{1,2}(?:[:.]\d{2})?)([ap])\.?m", word)
        if stuck:
            self.pieces += [(stuck[1].replace(".", ":"), {i}), (stuck[2] + "m", {i})]
        elif following in ("am", "pm") and re.fullmatch(r"\d{1,2}\.\d{2}", word):
            self.pieces.append((word.replace(".", ":"), {i}))
        elif word in _TENS:
            self.pieces.append((str(_TENS[word]), {i}))
        elif word in _NUMBERS:
            self.pieces.append((str(_NUMBERS[word]), {i}))
        elif word in _ORDINALS:
            self.pieces.append((f"{_ORDINALS[word]}th", {i}))
        else:
            self.pieces.append((word, {i}))
        return 1

    def take(self, pattern, accept=lambda m: True):
        """Find the pattern; if accept() likes it, remove those words."""
        line, starts = "", []
        for text, _ in self.pieces:
            starts.append(len(line))
            line += text + " "
        for m in re.finditer(rf"(?<!\S)(?:{pattern})(?!\S)", line):
            result = accept(m)
            if result:
                first = next(k for k, s in enumerate(starts) if s + len(self.pieces[k][0]) > m.start())
                last = max(k for k, s in enumerate(starts) if s < m.end())
                self.pieces[first:last + 1] = [(_GAP, set())]
                return result
        return None

    def rest(self):
        kept = sorted(set().union(*(where for _, where in self.pieces), set()))
        words = [self.original[i] for i in kept]
        if len(kept) < len(self.original):
            glue = {"on", "at", "by", "and", "for", "in", "around", "before"}
            while words and words[-1].lower().strip(",") in glue:
                words.pop()
            while words and words[0].lower().strip(",") in {"at", "on", "and", "by"}:
                words.pop(0)
        return " ".join(words).strip(" ,.")


def _month_number(name):
    return next(n for n, full in enumerate(MONTHS, 1) if full.startswith(name[:3]))


def _date_on(today, month, day, year=None):
    """The next time this date comes round, or None if there is no such date."""
    for y in ([int(year)] if year else [today.year, today.year + 1]):
        try:
            found = date(y, month, int(day))
        except ValueError:
            continue
        if year or found >= today:
            return found
    return None


def _day_of_month(today, day):
    year, month = today.year, today.month
    for _ in range(12):
        try:
            found = date(year, month, int(day))
            if found >= today:
                return found
        except ValueError:
            pass
        month += 1
        if month > 12:
            year, month = year + 1, 1
    return None


def _next_month(today):
    """The first day of it."""
    return (today.replace(day=28) + timedelta(days=4)).replace(day=1)


def _weekday(today, name, is_next):
    target = next(n for n, full in enumerate(DAYS) if full.startswith(name[:3]))
    if is_next:
        monday = today - timedelta(days=today.weekday()) + timedelta(days=7)
        return monday + timedelta(days=target)
    return today + timedelta(days=(target - today.weekday() - 1) % 7 + 1)


def _pull_relative(words, now):
    def later(m):
        amount, unit = m["n"], m["unit"]
        if amount == "half an":
            return now + timedelta(minutes=30) if unit == "hour" else None
        n = 1 if amount in ("a", "an") else int(amount)
        if unit in ("minute", "min", "hour"):
            return now + (timedelta(hours=n) if unit == "hour" else timedelta(minutes=n))
        return (now + timedelta(days=n * {"day": 1, "week": 7}[unit])).date()

    soon = r"(?:in|after|within)"
    half = lambda m: now + timedelta(minutes=60 * (1 if m["n"] in ("a", "an", None) else int(m["n"])) + 30)
    amount = r"(?P<n>half an|an?|\d{1,3}) (?P<unit>minute|min|hour|day|week)s?"
    return (words.take(rf"{soon} (?P<n>an|1) hour and a half", half) or words.take(rf"{soon} (?P<n>\d{{1,2}}) and a half hours", half)
            or words.take(rf"{soon} a (?:couple of|few) (?P<unit>minute|hour|day|week)s",
                          lambda m: later({"n": "2", "unit": m["unit"]}))
            or words.take(f"{soon} {amount}(?: time)?", later) or words.take(f"{amount} from now", later))


def _pull_day(words, today):
    """Returns (day, is_tonight)."""
    if words.take("(?:the )?day after tomorrow"):
        return today + timedelta(days=2), False
    if words.take("tomorrows?"):
        return today + timedelta(days=1), False
    if words.take("tonight"):
        return today, True
    if words.take("todays?"):
        return today, False
    if words.take("next week"):
        return today + timedelta(days=7), False
    if words.take("(?:on |at |over )?(?:this |the )weekend"):
        return today + timedelta(days=max(5 - today.weekday(), 0)), False
    if words.take("(?:at |by )?(?:the )?end of (?:the|this) month"):
        return _next_month(today) - timedelta(days=1), False
    if words.take("next month"):
        first = _next_month(today)
        return min(first + timedelta(days=today.day - 1), _next_month(first) - timedelta(days=1)), False
    on = r"(?:on |by )?"
    number = r"(?P<d>\d{1,2})(?:st|nd|rd|th)?"
    month = rf"(?P<m>{_MONTH_NAMES})"
    year = r"(?: (?P<y>20\d\d))?"

    def by_month(m):
        return _date_on(today, _month_number(m["m"]), m["d"], m["y"])

    def by_iso(m):
        try:
            return date.fromisoformat(m["iso"])
        except ValueError:
            return None

    found = (
        words.take(rf"{on}(?P<iso>\d{{4}}-\d\d-\d\d)", by_iso)
        or words.take(rf"{on}(?:the )?{number} (?:of )?{month}{year}", by_month)
        or words.take(rf"{on}{month} (?:the )?{number}{year}", by_month)
        or words.take(r"(?:on|by) (?:the )?(?P<d>\d{1,2})(?:st|nd|rd|th)", lambda m: _day_of_month(today, m["d"]))
        or words.take(rf"{on}(?P<which>this |next |coming )?(?P<w>{_DAY_NAMES})",
                      lambda m: _weekday(today, m["w"], m["which"] == "next "))
        or words.take(rf"(?:on |by )?(?P<which>this |next |on )(?P<w>{_SHORT_DAYS})",
                      lambda m: _weekday(today, m["w"], m["which"] == "next "))
    )
    return found, False


def _pull_clock(words):
    """Returns (hour, minute, 'am' / 'pm' / None) or None."""
    def clock(m):
        g = m.groupdict()
        hour, minute, half = int(g["h"]), int(g.get("min") or 0), g.get("half")
        if minute > 59 or hour > (12 if half else 23) or (half and hour == 0):
            return None
        return hour, minute, half

    lead = r"(?:at |by |around )?"
    half = r"(?P<half>am|pm)"

    def past(minutes):
        def read(m):
            hour = int(m["h"])
            if not 1 <= hour <= 12:
                return None
            if minutes < 0:
                return (hour - 1 or 12), 60 + minutes, m["half"]
            return hour, minutes, m["half"]
        return read

    def in_part(m):
        """"6 in the morning", "10 at night"."""
        hour, part = int(m["h"]), m["p"]
        if not 1 <= hour <= 12:
            return None
        early = part == "morning" or part == "night" and (hour == 12 or hour <= 4)
        return hour, int(m["min"] or 0), "am" if early else "pm"

    ends = r"(?= \||\s*$)"  # nothing that it could count comes after it
    hour = rf"(?P<h>\d{{1,2}})(?: {half})?"
    return (
        words.take(rf"{lead}half past {hour}", past(30))
        or words.take(rf"{lead}(?:a )?quarter past {hour}", past(15))
        or words.take(rf"{lead}(?:a )?quarter to {hour}", past(-15))
        or words.take(rf"at (?P<n>5|10|20|25) (?:minutes )?(?P<way>to|past) {hour}",
                      lambda m: past(int(m["n"]) * (1 if m["way"] == "past" else -1))(m))
        or words.take(rf"{lead}(?P<h>\d{{1,2}})(?:[:. ](?P<min>[0-5]\d))? (?:oclock )?(?:in the |at |this )(?P<p>morning|afternoon|evening|night)", in_part)
        or words.take(rf"{lead}(?P<h>\d{{1,2}})[:. ](?P<min>\d\d) {half}", clock)
        or words.take(rf"{lead}(?P<h>\d{{1,2}}) (?:oclock )?{half}", clock)
        or words.take(rf"{lead}(?P<h>\d{{1,2}}):(?P<min>\d\d)", clock)
        or words.take(rf"{lead}(?P<h>\d{{1,2}}) oclock", clock)
        or words.take(r"at (?P<h>\d{1,2})(?:[. ](?P<min>[0-5]\d))?", clock)
        or words.take(rf"(?:by|around|before) (?P<h>\d{{1,2}}){ends}", clock)
        or words.take(rf"{lead}(?:12 )?(?:noon|midday)", lambda m: (12, 0, "pm"))
        or words.take(rf"{lead}(?:12 )?midnight", lambda m: (12, 0, "am"))
        or words.take(r"(?:right |just )?before (?:i )?(?:go(?:ing)? to )?(?:sleep(?:ing)?|bed(?: ?time)?)|at bed ?time", lambda m: (10, 0, "pm"))
    )


def _settle(clock, part, day, now):
    """Turn '3' into 3 AM or 3 PM, using whatever hints there are."""
    hour, minute, half = clock
    if half is None and part:
        half = "am" if part == "morning" or (part == "night" and hour == 12) else "pm"
    if hour > 12 or hour == 0:
        return time(hour, minute)
    if half:
        return time(hour % 12 + (12 if half == "pm" else 0), minute)
    if day in (None, now.date()):
        for h in (hour % 12, hour % 12 + 12):
            if h >= 7 and time(h, minute) > now.time():
                return time(h, minute)
    return time(hour if 7 <= hour <= 12 else hour + 12, minute)


def _pull_repeat(words, today):
    """Returns (repeat, first day or None, part of the day or None)."""
    unit = r"(?P<unit>day|week|month|year)s?"
    adverbs = {"daily": "day", "everyday": "day", "weekly": "week", "monthly": "month", "yearly": "year",
               "annually": "year"}

    def on_days(m):
        names = re.findall(rf"{_DAY_NAMES}", m["days"])
        return Repeat(1, "week", tuple(sorted({DAYS.index(n) for n in names})))

    def first_of(repeat):
        return next(d for d in (today + timedelta(days=n) for n in range(7)) if d.weekday() in repeat.days)

    monthly = (words.take(r"(?:every|each) month on the (?P<d>\d{1,2})(?:st|nd|rd|th)?", lambda m: _day_of_month(today, m["d"]))
               or words.take(r"(?:on )?the (?P<d>\d{1,2})(?:st|nd|rd|th)? of (?:every|each) month",
                             lambda m: _day_of_month(today, m["d"])))
    if monthly:
        return Repeat(1, "month"), monthly, None
    weekly = (words.take(rf"(?:on )?(?:every|each) (?P<days>(?:{_DAY_NAMES})(?:(?: and| or|,)? (?:every )?(?:{_DAY_NAMES}))*)", on_days)
              or words.take(r"(?:on )?(?:every |each )?weekdays?", lambda m: Repeat(1, "week", (0, 1, 2, 3, 4)))
              or words.take(r"(?:on )?(?:every |each )weekends?", lambda m: Repeat(1, "week", (5, 6))))
    if weekly:
        return weekly, first_of(weekly), None
    part = words.take(r"(?:every|each) (?P<p>morning|afternoon|evening|night)", lambda m: m["p"])
    if part:
        return Repeat(), None, part
    return (words.take(rf"(?:every|each) other {unit}", lambda m: Repeat(2, m["unit"]))
            or words.take(rf"every (?P<n>\d{{1,2}}) {unit}", lambda m: Repeat(int(m["n"]), m["unit"]) if int(m["n"]) else None)
            or words.take(rf"(?:every|each) {unit}", lambda m: Repeat(1, m["unit"]))
            or words.take("(?P<a>" + "|".join(adverbs) + ")(?! (?:report|meeting|review|newsletter|sales))",
                          lambda m: Repeat(1, adverbs[m["a"]]))), None, None


def pull_when(text, now):
    """Take the day and time out of a sentence, in either language. Missing parts are None."""
    if lang.of(text) == "bn":
        from . import bangla
        return bangla.pull_when(text, now)
    words = _Words(text)
    later = _pull_relative(words, now)
    if isinstance(later, datetime):
        return When(words.rest(), later.date(), later.time().replace(second=0, microsecond=0))
    repeat, first, part = (None, None, None) if later else _pull_repeat(words, now.date())
    day, tonight = (later, False) if later else _pull_day(words, now.date())
    day = day or first
    clock = _pull_clock(words) or tonight and words.take(r"(?P<h>\d{1,2})(?: (?P<min>[0-5]\d))? \|", lambda m: (int(m["h"]), int(m["min"] or 0), None))
    part = part or words.take(r"(?:\| |in the |this |at )(?P<p>morning|afternoon|evening|night)", lambda m: m["p"])
    return finish(words.rest(), now, day, clock, "night" if tonight and not part else part, repeat)


def finish(rest, now, day, clock, part, repeat):
    """Turn what was heard into one day and one time. Shared by both languages."""
    if part and day is None and clock is None and not repeat:
        day = now.date()
    at, guessed = None, False
    if clock:
        at = _settle(clock, part, now.date() + timedelta(days=1) if repeat else day, now)
    elif part:
        at = time(_PART_HOUR[part])
    if repeat:
        if day is None:
            day = now.date()
        if at and datetime.combine(day, at) <= now:
            day = repeat.next_day(day, day)
    elif at and day is None:
        guessed = True
        day = now.date() if at > now.time() else now.date() + timedelta(days=1)
    return When(rest, day, at, guessed, repeat)


# ---------------------------------------------------------------- saying

def say_time(at):
    minutes = f":{at.minute:02d}" if at.minute else ""
    if lang.current() == "bn":
        part = next(name for until, name in _BN_PARTS if at.hour < until)
        return lang.digits(f"{part} {at.hour % 12 or 12}{minutes or 'টা'}")
    return f"{at.hour % 12 or 12}{minutes} {'AM' if at.hour < 12 else 'PM'}"


_BN_PARTS = [(4, "রাত"), (6, "ভোর"), (12, "সকাল"), (15, "দুপুর"), (18, "বিকেল"), (20, "সন্ধ্যা"), (24, "রাত")]


def at_time(at):
    """The time with its little word: "at 5 PM", or the same in Bangla."""
    if lang.current() == "bn":
        return say_time(at) + ("-এ" if at.minute else "য়")
    return f"at {say_time(at)}"


def month_name(n):
    return t(MONTHS[n - 1].capitalize())


def weekday_name(n):
    return t(DAYS[n].capitalize())


def short_weekday(n):
    return t(DAYS[n].capitalize()[:3])


def say_date(day, with_year=False):
    """"January 5", or "৫ জানুয়ারি"."""
    if lang.current() == "bn":
        return lang.digits(f"{day.day} {month_name(day.month)}" + (f" {day.year}" if with_year else ""))
    return f"{month_name(day.month)} {day.day}" + (f", {day.year}" if with_year else "")


def long_date(day):
    return f"{weekday_name(day.weekday())}, {say_date(day)}"


def say_day(day, today):
    away = (day - today).days
    if away in (-1, 0, 1):
        return t({-1: "yesterday", 0: "today", 1: "tomorrow"}[away])
    if 1 < away < 7:
        return weekday_name(day.weekday())
    return f"{weekday_name(day.weekday())}, {say_date(day, abs(away) >= 300)}"


def say_repeat(repeat):
    """"every day", "every 2 weeks", "every Monday and Thursday"."""
    if repeat.unit == "week" and repeat.days and repeat.every == 1:
        if repeat.days == (0, 1, 2, 3, 4):
            return t("every weekday")
        names = [weekday_name(d) for d in repeat.days]
        return t("every {days}", days=names[0] if len(names) == 1 else
                 t("{some} and {last}", some=", ".join(names[:-1]), last=names[-1]))
    if repeat.every == 1:
        return t(f"every {repeat.unit}")
    return t(f"every {{n}} {repeat.unit}s", n=repeat.every)
