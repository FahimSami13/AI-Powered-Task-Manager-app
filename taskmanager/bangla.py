"""Understands Bangla sentences, the same way when.py and understand.py do for English.

    understand("কাল বিকেল ৫টায় মাকে ফোন করার কথা মনে করিয়ে দিও", now)
    -> Command(kind="add", title="মাকে ফোন করা", day=tomorrow, time=17:00)

Plain rules again, so it needs no internet. Bangla digits (৫) and English ones (5)
both work, because Python reads them the same.
"""

import re
import unicodedata
from datetime import datetime, timedelta

from . import when as english
from .backgrounds import NAMES
from .bangla_words import WORDS
from .repeat import Repeat

_NUMBERS = {}
for _n, _words in enumerate(
        "এক দুই|দু তিন চার পাঁচ ছয়|ছ সাত আট নয় দশ এগারো|এগার বারো|বার তেরো|তের চৌদ্দ পনেরো|পনের ষোলো|ষোল সতেরো|সতের "
        "আঠারো|আঠার উনিশ বিশ|কুড়ি একুশ বাইশ তেইশ চব্বিশ পঁচিশ ছাব্বিশ সাতাশ আটাশ ঊনত্রিশ|উনত্রিশ ত্রিশ|তিরিশ একত্রিশ".split(), 1):
    _NUMBERS.update(dict.fromkeys(_words.split("|"), _n))
_NUMBERS.update({"পঁয়ত্রিশ": 35, "চল্লিশ": 40, "পঁয়তাল্লিশ": 45, "পঞ্চাশ": 50, "পঞ্চান্ন": 55})
_N = r"\d{1,2}|" + "|".join(sorted(_NUMBERS, key=len, reverse=True))

_WEEKDAYS = ["সোম", "মঙ্গল", "বুধ", "বৃহস্পতি|বৃহঃ|বিষ্যুদ", "শুক্র", "শনি", "রবি"]
_WEEKDAY = "|".join(_WEEKDAYS)
MONTHS = ["জানুয়ারি|জানুয়ারী", "ফেব্রুয়ারি|ফেব্রুয়ারী", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট|অগাস্ট",
           "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"]
_MONTH = "|".join(MONTHS)

# word at that part of the day: (name for "no clock time given", is it before noon?)
_PARTS = {"ভোর": "dawn", "সকাল": "morning", "দুপুর": "noon", "বিকেল": "afternoon", "বিকাল": "afternoon",
          "সন্ধ্যা": "evening", "রাত": "night"}
_PART = "|".join(_PARTS)


def number(word):
    return int(word) if word.isdigit() else _NUMBERS[word]


def plain(text):
    """One spelling for letters that can be typed two ways, and no invisible characters."""
    text = unicodedata.normalize("NFC", re.sub("[\u200b-\u200d]", "", text))
    return " ".join(text.replace("ঘন্টা", "ঘণ্টা").split())


def _which(names, word):
    return next(n for n, name in enumerate(names) if re.fullmatch(name, word))


class _Sentence:
    def __init__(self, text):
        self.text = text

    def take(self, pattern, accept=lambda m: True):
        """Find the pattern as whole words; if accept() likes it, take those words out."""
        for m in re.finditer(rf"(?<!\S)(?:{pattern})(?![^\s,।?!])", self.text):
            result = accept(m)
            if result:
                self.text = " ".join(f"{self.text[:m.start()]} | {self.text[m.end():]}".split())
                return result
        return None

    def rest(self):
        return " ".join(self.text.replace("|", " ").split()).strip(" ,।.?!-")


def _pull_relative(s, now):
    def later(m):
        n = 1 if m["n"] in ("এক", None) else number(m["n"])
        unit = m["unit"]
        if unit in ("মিনিট", "ঘণ্টা"):
            return now + (timedelta(minutes=n) if unit == "মিনিট" else timedelta(hours=n))
        return (now + timedelta(days=n * (7 if unit == "সপ্তাহ" else 1))).date()

    after = r"(?:পরে|পর|বাদে|বাদ|এর মধ্যে)"
    return (s.take(rf"(?:আধা|আধ) ?ঘণ্টা {after}", lambda m: now + timedelta(minutes=30))
            or s.take(rf"(?P<n>{_N}) ?(?P<unit>মিনিট|ঘণ্টা|দিন|সপ্তাহ) {after}", later))


def _pull_repeat(s, today):
    every = r"(?:প্রতিটি|প্রত্যেক|প্রতি)"

    def weekdays(m):
        return Repeat(1, "week", tuple(sorted({_which(_WEEKDAYS, w) for w in re.findall(_WEEKDAY, m["days"])})))

    first = s.take(rf"{every} মাসের? (?P<d>{_N}) ?তারিখে?", lambda m: english._day_of_month(today, number(m["d"])))
    if first:
        return Repeat(1, "month"), first
    weekly = s.take(rf"{every} ?(?P<days>(?:{_WEEKDAY})(?:বারে|বার)?(?:(?: ও| এবং| আর|,)? (?:{every} )?(?:{_WEEKDAY})(?:বারে|বার))*)",
                    weekdays)
    if weekly:
        return weekly, next(d for d in (today + timedelta(n) for n in range(7)) if d.weekday() in weekly.days)
    if s.take(rf"{every} ?(?:দিন(?:ই)?)|রোজ রোজ|রোজ|দৈনিক") or re.search(rf"(?<!\S){every} (?={_PART})", s.text):
        s.text = re.sub(rf"(?<!\S){every} (?={_PART})", "", s.text)
        return Repeat(), None
    units = {"দিন": "day", "সপ্তাহ": "week", "মাস": "month", "বছর": "year"}
    unit = rf"(?P<unit>{'|'.join(units)})"
    return (s.take(rf"{every} (?P<n>{_N}) {unit}(?:ে)?(?: পর পর| পরপর| অন্তর)?",
                   lambda m: Repeat(number(m["n"]), units[m["unit"]]))
            or s.take(rf"(?P<n>{_N}) {unit} (?:পর পর|পরপর|অন্তর)", lambda m: Repeat(number(m["n"]), units[m["unit"]]))
            or s.take(r"(?:একদিন|এক দিন) (?:পর পর|পরপর|অন্তর)", lambda m: Repeat(2))
            or s.take(rf"{every} {unit}(?:ে)?", lambda m: Repeat(1, units[m["unit"]]))), None


def _pull_day(s, today):
    of = r"(?:কের|কে|র)?"  # আজ, আজকে, আজকের
    for pattern, away in ((rf"পরশু(?:দিন)?{of}", 2), (rf"আগামী ?কাল{of}|কাল{of}", 1), (rf"আজ{of}", 0),
                          (r"(?:আগামী|সামনের|পরের) সপ্তাহে", 7)):
        if s.take(pattern):
            return today + timedelta(days=away)

    def weekday(m):
        day = _which(_WEEKDAYS, m["w"])
        if m["which"] and m["which"] != "এই ":
            return today + timedelta(days=7 - today.weekday() + day)
        return today + timedelta(days=(day - today.weekday() - 1) % 7 + 1)

    def date_of(m):
        return english._date_on(today, _which(MONTHS, m["m"]) + 1, number(m["d"]), m["y"] and int(m["y"]))

    month = rf"(?P<m>{_MONTH})(?:ের|ে)?"
    day = rf"(?P<d>{_N}) ?(?:ই|শে|লা|রা|ঠা)?"
    return (s.take(rf"{day} {month}(?: (?P<y>\d{{4}}))?(?: তারিখে?)?", date_of)
            or s.take(rf"{month} {day}(?P<y>)(?: তারিখে?)?", date_of)
            or s.take(rf"(?:মাসের )?(?P<d>{_N}) ?তারিখে?", lambda m: english._day_of_month(today, number(m["d"])))
            or s.take(rf"(?P<which>আগামী |সামনের |পরের |এই )?(?P<w>{_WEEKDAY})বার(?:ে|ের)?", weekday))


def _pull_clock(s):
    """Returns (hour, minute) or None."""
    end = r"(?:য়|র সময়|র সময়ে|র দিকে|র মধ্যে|র আগে|তে|রে| এ)"

    def clock(m):
        g = m.groupdict()
        hour, minute = number(g["h"]), number(g["min"]) if g.get("min") else 0
        hour, minute = {"সাড়ে": (hour, 30), "সোয়া": (hour, 15), "পৌনে": (hour - 1 or 12, 45)}.get(
            g.get("bit"), (hour, minute))
        return (hour, minute) if hour <= 23 and minute <= 59 else None

    def after_part(m):
        """৩টা alone usually counts things ("3 eggs"). After বিকেল, or as the whole answer, it is a time."""
        before = m.string[:m.start()].strip(" |")
        return re.search(rf"(?<!\S)(?:{_PART})(?:েও|ও|ে)?$", before) or not (before + m.string[m.end():]).strip(" |")

    return (s.take(rf"দেড় ?টা{end}?", lambda m: (1, 30)) or s.take(rf"আড়াই ?টা{end}?", lambda m: (2, 30))
            or s.take(rf"(?P<bit>সাড়ে|সোয়া|পৌনে) (?P<h>{_N}) ?টা(?:{end}|ই)?", clock)
            or s.take(rf"(?P<h>{_N}) ?টা (?P<min>{_N})(?: ?মিনিটে| ?মিনিট| ?-?এ)?", clock)
            or s.take(rf"(?P<h>{_N}) ?টা{end}", clock)
            or s.take(rf"(?P<h>{_N}) ?টা\S{{0,3}}", lambda m: after_part(m) and clock(m))
            or s.take(r"(?P<h>\d{1,2})[:.](?P<min>\d\d)(?: ?-?(?:এ|টায়|টা|মিনিটে|মিনিট))?", clock))


def _before_noon(hour, part):
    """Bangla says the part of the day first: রাত ২টা is 2 AM and দুপুর ২টা is 2 PM."""
    if part in ("dawn", "morning"):
        return hour != 12
    if part == "noon":
        return hour == 11
    return part == "night" and (hour == 12 or hour <= 4)


def pull_when(text, now):
    text = re.sub(r"((?:আজ|কাল|পরশু|বার)(?:কে)?(?:ের|র)) (?:মধ্যে|মধ্যেই|ভিতর|ভেতর)(?!\S)", r"\1", text)  # by tomorrow
    s = _Sentence(plain(text))
    later = _pull_relative(s, now)
    if isinstance(later, datetime):
        return english.When(s.rest(), later.date(), later.time().replace(second=0, microsecond=0))
    repeat, first = (None, None) if later else _pull_repeat(s, now.date())
    day = later or _pull_day(s, now.date()) or first
    clock = _pull_clock(s) or s.take(plain(r"(?:রাতে )?(?:ঘুমানোর|ঘুমাবার|ঘুমের|শোয়ার|ঘুমাতে যাওয়ার) আগে"), lambda m: (22, 0))
    part = (s.take(rf"(?P<p>{_PART})(?:েও|ও|ে|য়|বেলা)? \|", lambda m: _PARTS[m["p"]]) if clock else None) or s.take(
        rf"(?P<p>{_PART})(?:ে|য়|বেলা|বেলায়)", lambda m: _PARTS[m["p"]]) or s.take(
        rf"\| (?P<p>{_PART})", lambda m: _PARTS[m["p"]])
    if clock:
        hour, minute = clock
        early = _before_noon(hour, part) if part else None
        clock = (hour, minute, None if early is None or hour > 12 else "am" if early else "pm")
    found = english.finish(s.rest(), now, day, clock, part, repeat)
    if part == "night" and clock and clock[2] == "am" and found.day == now.date() and not repeat:
        found = found._replace(day=found.day + timedelta(days=1))  # "tonight at 1" is already tomorrow
    return found


# ---------------------------------------------------------------- what they want

# The offline ears often get the small ending of a word wrong, so near misses are listed too.
_REMIND = r"মনে (?:করিয়ে|করি যে|করিতে|করিয়া|করে) (?:দিও|দিয়ো|দাও|দিন|দিয়েন|দেবে|দেবেন|দিবে|দিবা)"
_DO = r"(?:করে দাও|করে দিন|করে দিও|করে রাখো|করে রাখুন|করো|করুন|কর|করু|করব|করবে|দাও|দিন)"
_MAKE = rf"(?:বানাও|বানান|বানিয়ে দাও|তৈরি {_DO}|তৈরী {_DO}|খোলো|খুলুন|খুলে দাও|যোগ {_DO}|শুরু {_DO})"
_POLITE = re.compile(r"^(?:প্লিজ|দয়া করে|হেই|ওকে|আচ্ছা|শোনো|এই যে)[\s,]+(?=\S)")
_YES = r"হ্যাঁ|হ্যা|হাঁ|হা|জি|জ্বি|জী|হুম|ঠিক আছে|আচ্ছা|ওকে|অবশ্যই|করো|করুন|(?:হ্যাঁ|জি),? (?:করো|করুন|দাও|মুছে দাও)"
_NO = r"না|নাহ|থাক|না থাক|বাতিল|বাতিল করো|দরকার নেই|লাগবে না|এখন না|না,? (?:থাক|দরকার নেই|লাগবে না)"
_HELP = r"সাহায্য.*|হেল্প.*|(?:তুমি |আপনি )?(?:কী|কি)(?: কী| কি)? করতে (?:পারো|পারেন)|আমি (?:কী|কি)(?: কী| কি)? বলতে পারি"
_TALK_ABOUT = {  # small talk
    "hello": r"হ্যালো|হেলো|হাই|সালাম|আসসালামু ?আলাইকুম|আসসালামুয়ালাইকুম|নমস্কার",
    "how": r"(?:তুমি |আপনি )?কেমন (?:আছো|আছেন|আছ|আছিস)|(?:কী|কি) (?:খবর|অবস্থা)",
    "name": r"(?:তোমার|আপনার|নিজের) (?:সম্পর্কে|ব্যাপারে|কথা) (?:কিছু |একটু )*(?:বলো|বলুন|বল)|(?:তোমার|আপনার|নিজের) পরিচয় (?:দাও|দিন|দেন)|(?:তুমি|আপনি) (?:কে|কি বোল্ট|বোল্ট(?: কি)?)|(?:তোমার|আপনার) নাম (?:কী|কি|বোল্ট)|বোল্ট কে|(?:তোমাকে|আপনাকে) (?:কী|কি) (?:বলে |নামে )?ডাক(?:ব|বো|তে পারি|তে হবে)",
    "thanks": r"(?:অনেক |আচ্ছা |ঠিক আছে )?(?:ধন্যবাদ|থ্যাংক ইউ|থ্যাঙ্ক ইউ|থ্যাংকস)(?: তোমাকে| আপনাকে)?",
    "bye": r"বিদায়|বাই|টাটা|শুভ ?রাত্রি|(?:আল্লাহ|খোদা) হাফেজ|আর কিছু (?:না|নেই|লাগবে না)|কিছু না|এটুকুই|এইটুকুই|পরে কথা হবে",
}
_BRIEF = r"(?:শুভ|সুপ্রভাত).*|সুপ্রভাত|(?:আজকের|আমার) দিনটা কেমন.*|আজকের (?:সারাংশ|সামারি).*"
_THEME = (r"(?:ব্যাকগ্রাউন্ড |থিম )?(?P<shade>ডার্ক|কালো|অন্ধকার|গাঢ়|লাইট|সাদা|উজ্জ্বল)"
          r"(?: ?(?:মোড|মোট|থিম|ব্যাকগ্রাউন্ড))?(?P<off> বন্ধ)?(?: ?(?:চালু|অন))?(?: " + _DO + ")?")
_BACKGROUND = (r"^(?=.*(?:ব্যাকগ্রাউন্ড|থিম)).*?(?<!\S)(?P<name>" + "|".join(
    sorted((plain(WORDS[n]) for n in NAMES.values()), key=len, reverse=True)) + r")(?!\S)")
_QUIET = r"চুপ(?: করো| করুন| থাকো| থাকুন)?|কথা (?:বলা )?বন্ধ (?:করো|করুন)|আর কথা বলো না"
_TALK = r"(?:আবার )?কথা (?:বলো|বলুন)|(?:আবার )?কথা বলা শুরু করো"
_LANGUAGE = rf"(?:ভাষা )?(?P<l>ইংরেজি|ইংলিশ|বাংলা)(?:তে|য়)?(?: ভাষা(?:য়)?)?(?: (?:{_DO}|কথা (?:বলো|বলুন)|চালু {_DO}|বদলাও))"
_OPEN = (r"(?P<screen>(?:ক্যা|অ্যা|কে)লেন্ডার|প্রজেক্ট|প্রকল্প|সেটিংস|সেটিং|হোম)(?:গুলো|টা|ে|এ)?"
         r" (?:খোলো|খুলুন|খুলে দাও|দেখাও|দেখান|যাও|এ যাও)")
_SCREENS = {"প্রজেক্ট": "projects", "প্রকল্প": "projects", "হোম": "tasks"}
_GROUP_WORDS = {"section": "বিভাগ|সেকশন|ক্যাটাগরি", "project": "প্রজেক্ট|প্রকল্প"}
_PLACE_WORD = "বিভাগ|সেকশন|ক্যাটাগরি|প্রজেক্ট|প্রকল্প|তালিকা|লিস্ট"
_DELETE = (r"(?P<t>.*?) ?(?:কাজটা |কাজটি )?(?:মুছে (?:দাও|দিন|ফেলো|ফেলুন|ফেল)|মুছুন|মুছো|মোছো|বাদ (?:দাও|দিন)|"
           rf"ডিলিট(?: {_DO})?|বাতিল(?: {_DO})?)")
_MOVE = (r"(?P<t>.*?) ?(?:সরাও|সরান|সরিয়ে (?:দাও|নাও|নিন|দিন)|পিছিয়ে (?:দাও|দিন)|পেছাও|এগিয়ে (?:আনো|দাও|আনুন)|"
         r"নিয়ে যাও|বদলে দাও|বদলাও)")
_DONE = (r"(?P<t>.*?) ?(?:কাজটা |কাজটি )?(?:শেষ(?: হয়েছে| হয়ে গেছে| করেছি| করে ফেলেছি| করলাম| " + _DO + r")?|হয়ে গেছে|"
         r"হয়েছে|সম্পন্ন(?: হয়েছে| " + _DO + r")?|কমপ্লিট(?: " + _DO + r")?|করে ফেলেছি|করেছি|করলাম|দিয়েছি|দিয়ে দিয়েছি)")
_WHEN_IS = r"(?P<t>.+?) (?:কবে|কখন)(?: (?:করতে হবে|আছে|হবে))?"
_OVERDUE = r"(?:.*(?:কাজ|কোন|কী|কি).*)?(?:দেরি|সময় (?:পার|চলে|শেষ)|মিস হ|ওভারডিউ).*"
_NEXT = r"(?:এরপরে?|এর পরে?|তারপরে?)(?: (?:কী|কি|কোন))?(?: কাজ)?(?: আছে| করতে হবে)?|(?:পরের|পরবর্তী) কাজ(?:টা|টি)?(?: (?:কী|কি|কোনটা|বলো|বলুন))?"
_PENDING = r"বাকি|বকেয়া|পেন্ডিং|অসমাপ্ত|ডিউ|সব|সবগুলো|সমস্ত|সকল"
_ABOUT_TASKS = r"কাজ|কাজের|কাজগুলো|কাজগুলি|কাজগুলোর|কাজটা|কাজে|প্ল্যান|পরিকল্পনা|শিডিউল|রুটিন|সময়সূচি|তালিকা|তালিকাটা|লিস্ট|লিস্টটা"
_TASK_WORDS = set((f"{_ABOUT_TASKS}|{_PENDING}|আমার|আমাদের|আমি|আমাকে|কী|কি|কোন|কোনো|কিছু|আছে|নেই|রয়েছে|রয়ে|গেছে|বলো|বল|"
                   "বলুন|বলে|দেখাও|দেখান|দেখি|দেখা|জানাও|জানান|শোনাও|শোনান|পড়ো|পড়ে|দাও|দিন|দিনের|করতে|হবে|করার|কত|কতগুলো|কয়টা|কতটা|"
                   "এই|সপ্তাহে|সপ্তাহের|সপ্তাহ|মধ্যে|এখন|এখনো|আর|তো|একটু|জন্য|কিনা|প্রজেক্টে|প্রজেক্টের|প্রকল্পের|প্রকল্পে|বিভাগের|বিভাগে|"
                   "সেকশনের|সেকশনে").split("|"))
_ADD_LEAD = (r"^(?:আমাকে |আমার )?" + _REMIND + r"[\s,:-]*(?:যে |যেন )?|"
             rf"^(?:একটা |একটি )?(?:নতুন )?(?:কাজ|টাস্ক|রিমাইন্ডার) (?:যোগ|অ্যাড|এড|সেট|তৈরি) {_DO}[\s,:-]*|"
             r"^নতুন (?:কাজ|টাস্ক)[\s,:-]+")
_ADD_END = (rf"[\s,]*(?:(?:আমাকে )?{_REMIND}|"
            rf"(?:যোগ|অ্যাড|এড) {_DO}|লিখে (?:রাখো|রাখুন|রাখ)|রিমাইন্ডার (?:দাও|দিন|সেট {_DO}))$")


# What they teach the assistant (see memory.py)
_KNOW = r"(?:জানো|জানেন|শিখেছ|শিখেছো|শিখেছেন|শিখলে|শিখলেন|মনে রেখেছ|মনে রেখেছো|মনে রেখেছেন)"
_LEARNED = rf"(?:তুমি |আপনি )?আমার (?:সম্পর্কে|ব্যাপারে|বিষয়ে|কথা) (?:(?:কী|কি)(?: (?:কী|কি))? {_KNOW}|(?:কিছু )?(?:বলো|বলুন)|কিছু {_KNOW}(?: কি)?)|(?:তুমি |আপনি )?(?:কী|কি)(?: (?:কী|কি))? {_KNOW}"
_FORGET_ALL = r"(?:আমার )?(?:সব|সবকিছু|সব কিছু|যা শিখেছ|যা শিখেছো|যা শিখেছেন|যা যা শিখেছ|যা যা শিখেছো)(?: কথা)? ভুলে (?:যাও|যান)"
_FORGET = r"(?P<t>.+?)(?:-?এর কথা| কথাটা| শব্দটা)? ভুলে (?:যাও|যান)"
_WHEN_I_SAY = (r"(?P<i>(?:যখন )?আমি |যখন )?(?P<x>.+?) বললে (?:মানে |তুমি |আপনি )?(?P<y>.+?)"
               r"(?: (?:বুঝবে|বুঝবেন|বুঝে নেবে|বুঝে নিও|বুঝো|বোঝাই|বুঝাই|বোঝায়|বুঝায়))?")
_MEANS = r"(?:মনে (?:রাখো|রেখো|রাখুন|রাখবে),? )?(?P<x>\S+(?: \S+){0,4}?) মানে (?P<y>(?!(?:কী|কি)$).+)"
_MINE = r"আমার (?P<x>.+?)(?:য়ের|ের|র) নাম (?P<y>(?!(?:কী|কি|বলো|বলুন)$).+)|আমার (?P<x2>\S+)(?:টা)? (?:হলো|হল|হচ্ছে) (?P<y2>.+)"
_ANSWER = r"(?:বলো|বলুন|বলবে|বলবেন|উত্তর (?:দাও|দিও|দিন|দেবে|দেবেন))"
_SHORT = rf"(?:আরও |আরো |একটু |খুব )?(?:ছোট করে|সংক্ষেপে|অল্প কথায়|কম কথায়|ছোট) {_ANSWER}|কম কথা (?:বলো|বলুন)"
_LONG = rf"(?:আরও |আরো |একটু |সব )?(?:বিস্তারিত|বড় করে|খুলে|বেশি করে|পুরোটা) {_ANSWER}"

# "না, ব্যক্তিগত", right after a task was added
_NOT_THAT = r"(?:(?:না|নাহ|উঁহু|ভুল|আসলে|সরি|দুঃখিত|থামো)[\s,]+)*(?:(?:এটা|ওটা|সেটা|এইটা|ঐটা|এটি|ওটি|এটাকে|ওটাকে|কাজটা|কাজটি)\s+)?"
_PUT = r"\s+(?:রাখো|রাখুন|রাখ|দাও|দিন|সরাও|সরান|নাও|নিন|হবে|যাবে|করো|করুন|করে দাও|করে দিন|নিয়ে যাও|বসাও)$"
_NO_TIME = r"(?:কোনো )?সময় (?:ছাড়া|নেই|লাগবে না|দরকার নেই|বাদ দাও|দিও না)|(?:কোনো )?সময় ছাড়াই?(?: রাখো| রাখুন)?"


def tidy(text):
    text = re.sub(r"[\"“”।?!]", " ", plain(text)).strip(" ,.")
    text = " ".join(text.split())
    while (shorter := _POLITE.sub("", text)) != text:
        text = shorter
    return re.sub(r"[\s,]+(?:প্লিজ|দয়া করে)$", "", text)


def _names(group):
    from .bangla_words import WORDS
    return [n for n in (group.name, WORDS.get(group.name)) if n and (n == group.name or group.name in ("Office", "Personal"))]


def _find_group(text, groups):
    """(group, the words that named it) when one of the user's own is mentioned."""
    for g in groups:
        for name in _names(g):
            m = re.search(rf"(?<!\S){re.escape(plain(name))}(?:-?এর|-?এ|ের|ে|র|তে|য়)?(?!\S)", text, re.I)
            if m:
                return g, m[0]
    return None, None


def _title_from(text):
    """Turns "মাকে ফোন করার কথা" into "মাকে ফোন করা"."""
    text = re.sub(r"^(?:আমাকে|আমার)\s+", "", text)
    m = re.match(r"^(.*?)(\S+?)\s+(?:কথা|কথাটা|জন্য)$", text)
    if m:
        word = re.sub(r"ার$", "া", m[2])
        if word == m[2]:
            word = re.sub(r"(?:য়ের|ের|র)$", "", word)
        text = m[1] + word
    return text.strip(" ,:-")


def understand(text, now, sections=(), projects=()):
    from .understand import Command
    text = tidy(text)

    def whole(pattern):
        return re.fullmatch(pattern, text, re.I)

    for kind, pattern in (("yes", _YES), ("no", _NO), ("help", _HELP), *_TALK_ABOUT.items(), ("brief", _BRIEF)):
        if whole(pattern):
            return Command(kind)
    for kind, pattern in (("learned", _LEARNED), ("forget_all", _FORGET_ALL)):
        if whole(pattern):
            return Command(kind)
    if whole(_SHORT) or whole(_LONG):
        return Command("short", on=whole(_SHORT) is not None)
    m = whole(_WHEN_I_SAY)
    if m and (m["i"] or understand(m["y"], now, sections, projects).kind not in ("unknown", "add")):
        return Command("teach", m["x"].strip(" ,"), means=m["y"].strip(" ,"))
    if pull_when(text, now)[1:3] == (None, None) and not re.search(_ADD_END, text):  # with a day it is a task
        if m := whole(_FORGET):
            return Command("forget", m["t"])
        if m := whole(_MEANS):
            return Command("teach", m["x"].strip(" ,"), means=m["y"].strip(" ,"))
        if m := whole(_MINE):
            return Command("teach", m["x"] or m["x2"], means=m["y"] or m["y2"])
    if whole(_QUIET) or whole(_TALK):
        return Command("speak", on=not whole(_QUIET))
    if m := whole(_LANGUAGE):
        return Command("language", screen="bn" if m["l"] == "বাংলা" else "en")
    if m := re.search(_BACKGROUND, text):
        return Command("theme", screen=next(k for k, n in NAMES.items() if plain(WORDS[n]) == m["name"]))
    if m := whole(_THEME):
        return Command("theme", on=(m["shade"] in ("ডার্ক", "কালো", "অন্ধকার", "গাঢ়")) != bool(m["off"]))
    if m := whole(_OPEN):
        return Command("open", screen="calendar" if "লেন্ডার" in m["screen"] else _SCREENS.get(m["screen"], "settings"))
    for kind, noun in _GROUP_WORDS.items():
        m = (whole(rf"(?P<n>.+?) নামে (?:একটা |একটি )?(?:নতুন )?(?:{noun}) {_MAKE}")
             or whole(rf"(?:একটা |একটি )?(?:নতুন )?(?:{noun}) {_MAKE}(?:[ ,]*(?:তার |ওটার |এটার |যার )?নাম(?: (?:দাও|দিন|দিও|হবে|হলো|হচ্ছে|রাখো|রাখুন|রেখো)(?= ))?)?(?P<n>.*)")
             or whole(rf"(?:একটা |একটি )?নতুন (?:{noun})(?P<n>.*?)(?: {_MAKE})?"))
        if m:
            return Command("add_" + kind, m["n"].strip(" ,:-"))
    if m := whole(_DELETE):
        return Command("delete", m["t"])
    if m := whole(_MOVE):
        found = pull_when(m["t"], now)
        for kind, groups in (("section", sections), ("project", projects)) if found.day is None and found.time is None else ():
            group, said = _find_group(m["t"], groups)
            title = re.sub(rf"\s*{re.escape(said)}(?: (?:{_PLACE_WORD})\S*)?$", "", m["t"]) if group else m["t"]
            if group and title != m["t"]:
                return Command("place", title, **{kind: group})
        return Command("move", found.rest, found.day, found.time, found.day_guessed)
    if whole(_OVERDUE):
        return Command("overdue")
    if whole(_NEXT):
        return Command("next")
    project, said_project = _find_group(text, projects)
    section, said_section = _find_group(text, sections)
    question = _ask(text, now, (section, said_section), (project, said_project))
    if question:
        return question
    if m := whole(_WHEN_IS):
        return Command("when", m["t"])
    if m := whole(_DONE):
        return Command("done", m["t"])
    return _add(text, now, (section, said_section), (project, said_project)) or Command("unknown")


def correction(text, now, sections=(), projects=()):
    """The same as understand.correction()."""
    from .understand import Command
    text = tidy(text)
    if re.fullmatch(_NO_TIME, text):
        return Command("untime", "it")
    rest = re.sub(_PUT, "", text[re.match(_NOT_THAT, text).end():])
    if not rest or rest == text:
        return None
    for kind, groups in (("section", sections), ("project", projects)):
        group, said = _find_group(rest, groups)
        if group and not re.sub(rf"(?:{_PLACE_WORD})\S*", "", rest.replace(said, "", 1)).strip(" ,"):
            return Command("place", "it", **{kind: group})
    found = pull_when(rest, now)
    if not found.rest and (found.day or found.time):
        only_a_time = found.day == now.date() and found.time and not re.search(plain("আজ|এখন"), rest)  # "no, in the afternoon"
        return Command("move", "it", found.day, found.time, found.day_guessed or bool(only_a_time))


def _ask(text, now, section, project):
    from .understand import Command
    found = pull_when(text, now)
    left = found.rest
    for _, said in (section, project):
        left = left.replace(said, "") if said else left
    words = re.sub(r"[,।?]", " ", left).split()
    if not words or not set(words) <= _TASK_WORDS or not re.search(rf"(?<!\S)(?:{_ABOUT_TASKS}|{_PENDING}|কী|কি)(?!\S)", left):
        return None
    if found.day is None and re.search(rf"(?<!\S)(?:{_PENDING})(?!\S)", left) and "সপ্তাহ" not in left:
        return Command("pending", section=section[0], project=project[0])
    return Command("list", day=found.day, section=section[0], project=project[0], week="সপ্তাহ" in left)


def _add(text, now, section, project):
    from .understand import Command
    found = pull_when(text, now)
    title = found.rest
    shorter = re.sub(_ADD_END, "", re.sub(_ADD_LEAD, "", title))
    asked = shorter != title
    if not asked and found.day is None and found.time is None:
        return None
    place = {}
    for kind, (group, said) in (("project", project), ("section", section)):
        if not group:
            continue
        trimmed, named = re.subn(rf"(?<!\S){re.escape(said)}\s+(?:{_GROUP_WORDS[kind]})(?:ে|ের জন্য|-এ)?(?!\S)", "", shorter)
        if not named and asked:
            trimmed = shorter.replace(said, "", 1)
            named = len(trimmed.split()) >= 2  # "go to the office" keeps its office
        if named:
            place[kind], shorter = group, " ".join(trimmed.split())
    return Command("add", _title_from(shorter), found.day, found.time, found.day_guessed, repeat=found.repeat, **place)
