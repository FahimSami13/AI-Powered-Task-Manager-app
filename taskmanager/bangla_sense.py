"""Understands Bangla sentences in the person's own words, the way sense.py does for English.

    read("ব্যাংকের কাজটা কালকে করব", ...) -> Command("move", "ব্যাংকের কাজটা", day=tomorrow)
    read("দুধ কিনতে হবে", ...)            -> Command("add", "দুধ কেনা")

A Bangla sentence says at its end what is wanted, and mostly with the form of the verb: করেছি is done, করব is to do.
"""

import re
from dataclasses import replace
from datetime import datetime, timedelta

from .bangla import _find_group, number, plain, pull_when, tidy, understand
from .bangla_verbs import KIND_OF, NOUN_OF
from .match import best, like
from .sense import CERTAIN, _named, exact
from .understand import Command

_LEAD = re.compile(r"^(?:আচ্ছা|শোনো|শুনো|শুনুন|এই যে|হ্যালো|হেই|ওকে|ঠিক আছে|তাহলে|তাইলে|তো|ভাই|আপু|প্লিজ|দয়া করে|একটু|(?:তুমি|আপনি)(?: কি)?|আমার জন্য|আমি চাই|আরেকটা কথা|আর|আবার|এবার)[\s,]+(?=\S+ \S)")
_TRAIL = re.compile(r"[\s,]+(?:প্লিজ|তো|একটু|ঠিক আছে|ওকে|ভাই|দয়া করে|আচ্ছা)$|\s*,\s*কেমন$")
_CAN_YOU = [(re.compile(old + r"(?: কি)? (?:পারবে|পারবেন|পারো|পারেন)(?: কি)?$"), new) for old, new in (("করতে", "করো"), ("দিতে", "দাও"), ("রাখতে", "রাখো"), ("ফেলতে", "ফেলো"))]

_NO_RICE = re.compile(r"^(?P<t>\S+(?: \S+)?) (?:শেষ|ফুরিয়ে)(?: হয়ে)?(?: (?:গেছে|গেল|হয়েছে|যাচ্ছে|গিয়েছে))?[\s,।]+(?:তাই |আবার |নতুন )*(?P<r>(?:কিনতে|আনতে|কেনা|আনা|কিনে|নিয়ে)(?= ).*)$")
# "আজকে জিমে যেতে পারব না, কালকে দাও": the gym is what moves
_CANNOT = (r"(?:আমি )?(?P<t>.+?)(?: (?:যেতে|করতে|খেতে|দিতে|আনতে|কিনতে|যাওয়া|করা))? (?:পারব না|পারবো না|পারছি না|পারতেছি না|হবে না|হচ্ছে না|যাব না|যাবো না|করব না|করবো না)[\s,।]+"
           r"(?:তাই |ওটা |এটা |সেটা |বরং |প্লিজ )*(?P<w>.+?)(?: (?:দাও|দিও|করো|কর|রাখো|নাও|যাব|যাবো|করব|করবো|হবে|সরাও|সরিয়ে দাও|নিয়ে যাও|করে দাও|দিয়ে দাও))?")
_ASK_WORD = r"(?:কী|কি|কোন|কোনো|কোনটা|কখন|কবে|কয়টা|কয়টায়|কটা|কটায়|কত|কতগুলো|কতটা|কেন|কে|কোথায়|কেমন|কীভাবে|কিভাবে)"
_SHOW = r"(?:বলো|বল|বলুন|বলে দাও|দেখাও|দেখান|দেখি|শোনাও|শোনান|জানাও|জানান|পড়ো|পড়ে শোনাও|দাও|দিন)"
_ALL = r"(?:সব|সবগুলো|সবকিছু|সব কিছু|সমস্ত|সকল|প্রতিটা)(?: (?:কাজ|কাজগুলো|কাজই|কাজগুলোই|টাস্ক|গুলো))?"
_DO_IT = r"(?:করে দাও|করে দিন|করে দিও|করে ফেলো|করে রাখো|করো|করুন|কর|দাও|দিন|দিও|ফেলো|ফেলুন|রাখো|রাখুন|নাও|নিন)"
_IS_DONE = (rf"(?:করা )?(?:শেষ|কমপ্লিট|ডান|সম্পন্ন|কমপ্লিট)(?: (?:হয়েছে|হয়ে গেছে|হয়ে গেল|হইছে|করেছি|করলাম|করে ফেলেছি|করে ফেললাম|করছি|{_DO_IT}|আছে))?|"
            r"(?:করা )?(?:হয়ে গেছে|হয়ে গেল|হয়েছে|হয়ে গিয়েছে|হইছে)|সেরে (?:ফেলেছি|ফেললাম|নিয়েছি)|সেরেছি")
_REMIND = (r"(?:আমাকে )?(?:মনে (?:করিয়ে|করায়ে|করাইয়া|করায়|করে) (?:দিও|দিয়ো|দাও|দিন|দিয়েন|দেবে|দেবেন|দিবে|দিবেন|দিবা|রেখো)|মনে (?:করাবে|করাবেন|করাও|করাইও|করিও|রেখো|রাখবে|রাখবেন|রেখ|রাখো)|"
           r"(?:ভুলে|ভুইলা) (?:যেও|যেয়ো|যাবে|যাবেন|যাইও|যাস) না|(?:ভুলো|ভুলবে|ভুলবেন) না|জানিয়ে (?:দিও|দাও|দেবে)|জানাবে|অ্যালার্ম (?:দাও|দিও|সেট করো|দিয়ে রাখো))")
_WRITE = (r"(?:যোগ|অ্যাড|এড|নোট|সেভ|লিস্ট|শিডিউল|সেট)(?: " + _DO_IT + r")|লিখে (?:রাখো|রাখুন|রাখ|নাও|দাও)|লেখো|লিখো|টুকে (?:রাখো|নাও)|রাখো|তুলে (?:রাখো|দাও|নাও)|ঢোকাও|ঢুকিয়ে (?:দাও|রাখো)|বসাও")
_LISTS = r"(?:আমার )?(?:লিস্টে|তালিকায়|টাস্কে|কাজের তালিকায়|কাজের লিস্টে|ক্যালেন্ডারে|নোটে)"
_MOVE_FOR_SURE = (r"(?:সরাও|সরান|সরিয়ে (?:দাও|নাও|নিন|দিন|রাখো)|পিছিয়ে (?:দাও|দিন|নাও)|পেছাও|পিছাও|এগিয়ে (?:আনো|দাও|আনুন|নাও)|আগাও|নিয়ে (?:যাও|যান|আসো|আনো)|শিফট (?:করো|করে দাও)|মুভ (?:করো|করে দাও))")
_MOVE_MAYBE = (r"(?:(?:বদলে|পাল্টে|চেঞ্জ করে|পরিবর্তন করে|বদলিয়ে) (?:দাও|দিন|করো|রাখো)|বদলাও|পাল্টাও|চেঞ্জ করো|পরিবর্তন করো|করে দাও|করো|করুন|দাও|নাও|নিও|রাখো|রাখুন|হবে|হোক|"
               r"করব|করবো|করতে চাই|যাব|যাবো|দেব|দেবো|দিব|দিবো|খাব|খাবো|কিনব|কিনবো|পাঠাব|পাঠাবো|লিখব|লিখবো)")
_UNITS = {"মিনিট": "minutes", "ঘণ্টা": "hours", "দিন": "days", "সপ্তাহ": "weeks"}
_LATE = r"দেরি|মিস|বাদ (?:পড়|গে)|পিছিয়ে (?:আছি|পড়|আছে)|ভুলে গে|সময় (?:পার|চলে|শেষ)|ওভারডিউ|(?<!\S)লেট(?!\S)"
_SMALL = {plain(w) for w in """কাজ কাজের কাজে কাজগুলো কাজগুলি কাজগুলোর কাজটা কাজটি কাজও কাজই টাস্ক টাস্কগুলো প্ল্যান পরিকল্পনা শিডিউল রুটিন তালিকা তালিকাটা তালিকায় লিস্ট লিস্টটা লিস্টে
আমার আমাদের আমি আমরা আমাকে কী কি কোন কোনো কোনটা কিছু আছে আছি নেই নাই রয়েছে রয়ে গেছে গেল বলো বল বলুন বলে বলেন দেখাও দেখান দেখি দেখা দেখাবে জানাও জানান শোনাও শোনান পড়ো পড়ে দাও দিন দিনের দিনে
করতে করব করবো করার করা করি করেছি হবে হয়েছে হয় হচ্ছে কত কতগুলো কতটা কয়টা কটা কয়টি কখন কবে কয়টায় কটায় সময় টাইম তারিখ এই সপ্তাহে সপ্তাহের সপ্তাহ মধ্যে এখন এখনো এখনও আর তো একটু জন্য কিনা বাকি বকেয়া পেন্ডিং
ডিউ সব সবগুলো সমস্ত সকল মোট ফ্রি খালি ব্যস্ত অবসর বিভাগ বিভাগে বিভাগের সেকশন সেকশনে সেকশনের প্রজেক্ট প্রজেক্টে প্রজেক্টের এর এ যে তুমি আপনি শেষ শুরু প্রথমে আগে পরে এরপর তারপর পরের পরবর্তী সামনে সামনের আসছে বাজে
থেকে পর্যন্ত নিয়ে ও এবং উচিত দরকার চাই পারি যাবে যায় নামে দিয়ে সারাদিন সারা রাখা রেখেছি কর তে র আজ আজকে আজকের গুলো টা মিস দেরি লেট হলো হল""".split()}

_TELL = {"বলো", "বোলো", "বইলো", "বলবে", "বলবেন", "বলিও", "বলুন"}
_IRREGULAR = {"যেতে": "যাই", "খেতে": "খাই", "পেতে": "পাই", "দিতে": "দেই", "নিতে": "নেই", "আসতে": "আসি"}
NOT_DONE = {}  # "করিনি" -> করা
for _form, _kind in KIND_OF.items():
    if _kind == "to":
        _stem = _form.removesuffix("তে")
        _now = _IRREGULAR.get(_form) or _stem + ("ই" if _stem[-1] in "াু" else "ি")
        NOT_DONE.setdefault(_now + "নি", NOUN_OF[_form])
NOT_DONE.update({"দিইনি": "দেওয়া", "নিইনি": "নেওয়া"})


def simple(text):
    text = tidy(text)
    while True:
        shorter = _TRAIL.sub("", _LEAD.sub("", text)).strip(" ,")
        for old, new in _CAN_YOU:
            shorter = old.sub(new, shorter)
        shorter = _NO_RICE.sub(r"\g<t> \g<r>", re.sub(r"(?<=তে) হয়$", " হবে", shorter))  # "চাল শেষ, কিনতে হবে" is about buying rice
        if shorter == text or not shorter:
            return text
        text = shorter


def _whole(pattern, text):
    return re.fullmatch(pattern, text, re.I)


def _strong(said, mine, good=.64):
    return bool(best(said, mine.tasks, good))


def _name(title):
    """"ব্যাংকের কাজটা" is good enough for match.py, but not "আমার" and "কাজটা" alone."""
    title = re.sub(r"^(?:আমার|আমি|আমাকে|ওই|সেই|এই)\s+", "", title.strip(" ,"))
    title = re.sub(r"(?<=[A-Za-z]) (?:টা|টি|টাকে|এর|র|কে|এ|তে)(?!\S)", "", title)
    return re.sub(r"\s+(?:কাজটা|কাজটি|কাজটাকে|টাস্কটা|নামের কাজটা)$", "", title) or title


def split(text, understood):
    """"চাল কেনা আর তেল কেনা যোগ করো" is two commands."""
    pieces = [p for p in re.split(r"\s*[,;।]\s*(?:আর |এবং |তারপর )?|\s+(?:আর|এবং|ও|তারপর|তারপরে)\s+", simple(text)) if p]
    if not 2 <= len(pieces) <= 6 or _whole(_CANNOT, simple(text)):
        return [text]
    if _each_with_its_time(pieces) and all(map(understood, pieces)):
        return pieces  # "সকালে অফিস, বিকেলে বাজার, রাতে দাওয়াত"
    ends = re.search(rf"\s*(?:{_WRITE}|{_REMIND})$", pieces[-1])
    parts = [p if n == len(pieces) - 1 or not ends or _complete(p) else p + " " + ends[0].strip() for n, p in enumerate(pieces)]
    whole = all(p.split()[-1] in KIND_OF or _complete(p) or n == len(pieces) - 1 for n, p in enumerate(pieces))
    return parts if whole and all(map(understood, parts)) else [text]


def _each_with_its_time(pieces):
    now = datetime.now()
    found = [pull_when(p, now) for p in pieces]
    return all(f.time and f.rest and not f.repeat and not re.search(rf"(?<!\S){_ASK_WORD}(?!\S)", p) and KIND_OF.get(p.split()[-1]) not in ("have", "did")
               and not re.search(rf"(?:{_MOVE_FOR_SURE}|{_IS_DONE})$", p) for f, p in zip(found, pieces))


def _complete(piece):
    return KIND_OF.get(piece.split()[-1], "noun") in ("have", "did", "will") or bool(re.search(rf"(?:{_DO_IT}|হবে|{_IS_DONE}|লাগবে না)$", piece))


def read(text, now, first, mine):
    """A better command than first, which the fixed wordings gave, or first itself."""
    if first.kind in CERTAIN:
        return first
    said = simple(text)
    if not said:
        return first
    if first.kind in ("unknown", "add") and said != tidy(text):
        again = understand(said, now, mine.sections, mine.projects)
        if again.kind != "unknown":
            first = again
            if first.kind in CERTAIN:
                return first
    for look in (_about_the_app, _what_time, _another_time, _undone, _finished, _done, _delete, _rename, _move):
        found = look(said, now, mine)
        if found:
            return found
    if first.kind in ("place", "delete", "move"):
        return first
    words = said.split()
    tell_me = len(words) > 2 and KIND_OF.get(words[-2]) == "to" and words[-1] in _TELL
    if not tell_me and re.search(rf"(?<!\S){_ASK_WORD}(?!\S)", said) or not tell_me and _whole(rf".*(?<!\S){_SHOW}", said) and not re.search(rf"(?:{_WRITE}|{_REMIND})$", said) or re.search(r"(?<!\S)(?:ফ্রি|ব্যস্ত|বাকি)(?!\S)", said):
        found = _question(said, now, mine)
        if found and not (found.kind == "unknown" and first.kind not in ("unknown", "add", "done")):
            return found
        if first.kind != "add":
            return first
    found = _add(said, now, mine, first)
    if found:
        return found
    if first.kind == "done" and not _strong(first.title, mine) and len(first.title.split()) > 3:
        return Command("unknown", said, means="thing")
    if first.kind == "unknown":
        return Command("unknown", said, means="thing" if len(said.split()) >= 2 else "")
    return first


def _about_the_app(said, now, mine):
    if _whole(r"(?:না[ ,]+|থাক[ ,]+|আচ্ছা[ ,]+)*(?:ওটা |এটা |সেটা )?(?:(?:যেমন ছিল|আগে যেমন ছিল|যা ছিল) (?:তেমন(?:ই|টাই)?|তাই|সেভাবেই|ওভাবেই) (?:রাখো|থাক|রেখে দাও|রাখেন)|(?:আগের মতো|আগের মত|আগের মতোই)(?: করে)? (?:রাখো|থাক|রেখে দাও|দাও|করে দাও|করো)|"
              r"থাক,? (?:বাদ দাও|লাগবে না)|যেমন আছে তেমন(?:ই)? (?:থাক|রাখো))", said):
        return Command("undo", means="leave")
    if _whole(r"(?:আনডু|আনডো)(?: করো)?|(?:আগের মতো|আগের মত) (?:করে দাও|করো)|(?:না[ ,]+)?(?:ওটা |এটা |সেটা )?(?:ফিরিয়ে|ফেরত) (?:আনো|দাও|নাও|আনুন)", said):
        return Command("undo")
    if _whole(r"(?:এটা |না,? )?(?:ভুল|ভুল হয়েছে|ভুল হলো|ভুল করেছো?|ভুল বুঝেছো?|ভুল শুনেছো?|ঠিক হয়নি|হয়নি)|(?:আমি )?(?:এটা|এইটা|এ কথা|ওটা) (?:বলিনি|চাইনি|বলি নাই|চাই নাই)|এটা না|(?:আমার কথা )?(?:বোঝোনি|বুঝোনি|বুঝতে পারোনি|শোনোনি)", said):
        return Command("wrong")
    if _whole(r"(?:কী|কি) (?:বললে|বললা|বললেন|বলছো?|বলেছো?)|(?:আবার|আরেকবার|আরেক বার) (?:বলো|বলুন|বল)|(?:আমি )?(?:বুঝিনি|শুনিনি|শুনতে পাইনি|বুঝতে পারিনি|বুঝি নাই|শুনি নাই)", said):
        return Command("again")
    if _whole(r"(?:আমাকে |আমার কথা )?(?:শুনতে (?:পাচ্ছো?|পাচ্ছেন|পাও|পারছো?)|শুনছো?|শুনছেন)(?: কি| আমাকে)?|(?:তুমি )?(?:আছো?|আছেন)(?: কি| ওখানে)?|টেস্ট.*|মাইক টেস্ট.*", said):
        return Command("hearing")
    if _whole(r"(?:তুমি |আপনি |এটা |অ্যাপটা |এই অ্যাপটা )?(?:অনেক |খুব |বেশ |আসলেই )*(?:ভালো|ভাল|দারুণ|চমৎকার|সুন্দর|অসাধারণ|স্মার্ট|সাবাস|শাবাশ|কাজের)(?: তুমি| কাজ| করেছো?| হয়েছে| লাগলো| লেগেছে)*", said):
        return Command("praise")
    m = _whole(r"(?:আমি|আমার)(?: আজ| আজকে| খুব| অনেক| একটু| ভীষণ)* (?P<how>ক্লান্ত|টায়ার্ড|অসুস্থ|মন খারাপ|বিরক্ত|দুঃখিত|চিন্তিত|টেনশন হচ্ছে|ভালো লাগছে না|শরীর খারাপ|ঘুম পাচ্ছে|খুশি|ভালো আছি|ভালো লাগছে|আনন্দিত)(?: লাগছে)?", said)
    if m:
        return Command("feeling", on=m["how"] in ("খুশি", "ভালো আছি", "ভালো লাগছে", "আনন্দিত"))
    place = re.search(r"(?:স্ক্রিন|স্ক্রীন|ব্যাকগ্রাউন্ড|থিম|মোড|পর্দা|রং|রঙ|অ্যাপ)", said)
    shade = re.search(r"(?<!\S)(?:(?P<dark>কালো|ডার্ক|অন্ধকার|গাঢ়|রাতের)|(?P<light>সাদা|লাইট|উজ্জ্বল|হালকা|দিনের))", said)
    if place and shade and pull_when(said, now)[1:3] == (None, None):
        return Command("theme", on=bool(shade["dark"]) != bool(re.search(r"বন্ধ|সরাও|বাদ|(?<!\S)না$", said)))
    if _whole(r"(?:নতুন |অন্য |আরেকটা |একটা )*(?:ব্যাকগ্রাউন্ড|থিম)(?:টা)?(?: (?:নতুন|অন্য|আরেকটা))? (?:বদলাও|বদলে দাও|পাল্টাও|পাল্টে দাও|চেঞ্জ করো|পরিবর্তন করো|দাও)", said):
        return Command("theme", screen="next")
    for kind, noun, theirs in (("add_section", "বিভাগ|সেকশন|ক্যাটাগরি|ফোল্ডার|গ্রুপ", mine.sections), ("add_project", "প্রজেক্ট|প্রকল্প", mine.projects)):
        make = r"(?:(?:বানাও|বানিয়ে দাও|বানাবো|খোলো|খুলে দাও|তৈরি করো|তৈরি করে দাও|যোগ করো|শুরু করো|লাগবে|চাই|দাও|করো)\s*)"
        m = (_whole(rf"(?P<n>.+?) (?:নামে|নামের) (?:একটা |একটি |নতুন )*(?:{noun})(?:টা)? {make}?", said)
             or _whole(rf"(?:আমার )?(?P<n>.+?)(?:-?এর|ের|র)? জন্য (?:একটা |একটি |নতুন )*(?:{noun}) {make}?", said)
             or _whole(rf"(?:আমার )?(?:একটা |একটি |নতুন )+(?:{noun}) {make}[, ]*(?:(?:তার |ওটার |এটার |যার )?নাম (?:দাও |দিও |হবে |হলো |হচ্ছে |রাখো |রেখো )?)?(?P<n>.+?)?(?: নাম)?", said)
             or _whole(rf"(?:আমার )?(?:একটা |একটি |নতুন )+(?P<n>\S+(?: \S+)?) (?:{noun}) {make}", said))
        if m and not _named(m["n"] or "", theirs):
            return Command(kind, (m["n"] or "").strip(" ,"))
        m = _whole(rf"(?P<n>.+?) (?:{noun})(?:টা|টি)? (?:মুছে (?:দাও|ফেলো)|মোছো|ডিলিট {_DO_IT}|বাদ দাও|বন্ধ করো)", said)
        if m and (group := _named(m["n"], theirs) or _find_group(m["n"], theirs)[0]):
            return Command("drop", group.name, **{kind.removeprefix("add_"): group})


def _what_time(said, now, mine):
    if _whole(r"(?:এখন |বলো তো |তো )*(?:কয়টা|কটা|কত|কয়টায়) (?:বাজে|বাজছে|বাজলো|বাজল|বেজেছে)(?: এখন| বলো| তো)*|(?:এখন )?(?:সময়|টাইম)(?:টা)? (?:কত|কতো|কয়টা|বলো|কত হলো|কত হয়েছে)(?: এখন| হলো)?|এখন (?:সময়|টাইম) কত", said):
        return Command("clock")
    if _whole(r"(?:আজ|আজকে|আজকের) (?:কত তারিখ|তারিখ(?:টা)?(?: কত| কী| কি| বলো)?|(?:কী|কি|কোন) (?:বার|দিন|তারিখ)|কয় তারিখ|বার কী)(?: আজ| বলো| আজকে)?|(?:এখন |আজ )?তারিখ কত(?: আজ| আজকে)?|(?:কত|কয়) তারিখ আজ(?:কে)?", said):
        return Command("date")


def _verb_first(words):
    """(the other words, the act) when a sentence ends with a deed: "ফোন করে ফেলেছি" -> ("ফোন", "করা")."""
    if len(words) >= 2 and KIND_OF.get(words[-2]) == "having" and NOUN_OF.get(words[-1]) in ("ফেলা", "দেওয়া", "নেওয়া", "আসা", "রাখা"):
        return words[:-2], NOUN_OF[words[-2]]
    return words[:-1], NOUN_OF[words[-1]]


_BEFORE = r"^(?:(?:আমি|আজ|আজকে|এইমাত্র|এখন|এখনই|অলরেডি|একটু আগে|কিছুক্ষণ আগে|ইতিমধ্যে|ইতোমধ্যে|গতকাল|মাত্র)\s+)+(?=\S)"


def _another_time(said, now, mine):
    m = _whole(_CANNOT, said)
    if m:
        title, to = _name(pull_when(m["t"], now).rest), pull_when(m["w"], now)
        if (to.day or to.time) and not to.rest and _strong(title, mine):
            return Command("move", title, to.day, to.time, to.day_guessed)


def _undone(said, now, mine):
    m = _whole(r"(?P<t>.+?)(?: এখনো| এখনও| তো)*(?: শেষ| করা| কমপ্লিট)* (?:হয়নি|হয় নাই|হয় নি|হয়নাই)(?: এখনো| এখনও)?", said)
    title = m and m["t"]
    words = said.split()
    if not title and len(words) > 1 and words[-1] in ("নাই", "নি") and words[-2] + "নি" in NOT_DONE:
        words = [*words[:-2], words[-2] + "নি"]
    if not title and words[-1] in NOT_DONE and len(words) > 1:
        title = " ".join([*words[:-1], NOT_DONE[words[-1]]])
    if title and not re.search(rf"(?<!\S){_ASK_WORD}(?!\S)", said):
        title = re.sub(r"(?<!\S)(?:এখনো|এখনও|শেষ)(?!\S)\s*", "", re.sub(_BEFORE, "", title))
        return Command("undone", _name(title))


def _finished(said, now, mine):
    """"আজ কী কী শেষ করেছি"."""
    if re.search(r"(?<!\S)(?:কী|কি|কোন|কয়টা|কতগুলো|কত|কোনগুলো)(?!\S)", said) and re.search(r"(?:শেষ|করেছি|করলাম|হয়েছে|হয়ে গেছে)(?: বলো)?$", said) and not re.search(_LATE + r"|হবে|বাকি", said):
        found = pull_when(said, now)
        if all(w in _SMALL or NOUN_OF.get(w) == "করা" for w in re.sub(r"[,?]", " ", found.rest).split()):
            return Command("finished", day=found.day)


def _done(said, now, mine):
    m = _whole(rf"(?:আমার )?(?P<d>আজকের|আজ|কালকের)? ?(?P<all>{_ALL}) (?:{_IS_DONE})", said)
    if m:
        return Command("done", everything=True, from_day=m["d"] and pull_when(m["d"], now).day)
    m = _whole(rf"(?P<t>.+?) (?:{_IS_DONE})", said)
    if m and not re.search(rf"(?<!\S){_ASK_WORD}(?!\S)", said):
        title = _name(re.sub(_BEFORE, "", m["t"]))
        if _strong(title, mine) or pull_when(said, now).day is None:
            return Command("done", title)
    words = re.sub(_BEFORE, "", said).split()
    if len(words) > 1 and KIND_OF.get(words[-1]) in ("have", "did") and not re.search(rf"(?<!\S){_ASK_WORD}(?!\S)", said):
        rest, act = _verb_first(words)
        if rest:
            return Command("done", _name(" ".join([*rest, act])))
    deed = next((n for n, w in enumerate(words) if KIND_OF.get(w) in ("have", "did")), None)
    if deed is not None and not re.search(rf"(?<!\S){_ASK_WORD}(?!\S)", said):  # "পাঠিয়েছি করিমকে ইনভয়েস"
        title = _name(" ".join([*words[:deed], *words[deed + 1:], NOUN_OF[words[deed]]]))
        if _strong(title, mine):
            return Command("done", title)


def _delete(said, now, mine):
    away = (rf"(?:মুছে {_DO_IT}|মুছুন|মুছো|মোছো|বাদ(?: (?:দাও|দিন|দিয়ে দাও))?|ডিলিট(?: {_DO_IT})?|বাতিল(?: {_DO_IT})?|ক্যান্সেল(?: {_DO_IT})?|ক্যানসেল(?: {_DO_IT})?|কেটে {_DO_IT}|ফেলে দাও|সরিয়ে ফেলো|তুলে (?:ফেলো|দাও))")
    m = _whole(rf"(?:আমার )?(?P<d>আজকের|আগামীকালের|কালকের|শেষ হওয়া|শেষ করা)? ?(?P<all>{_ALL}) {away}", said)
    if m:
        if (m["d"] or "").startswith("শেষ"):
            return Command("clear_done")
        return Command("delete", everything=True, from_day=m["d"] and pull_when(m["d"], now).day)
    m = _whole(rf"(?P<t>.+?) (?:লিস্ট থেকে |তালিকা থেকে )?{away}", said)
    if m:
        return Command("delete", _name(m["t"]))
    m = _whole(r"(?P<t>.+?)(?: আর)? (?:লাগবে না|দরকার নেই|দরকার নাই|দরকার হবে না|হবে না|করব না|করবো না|করা লাগবে না|যাব না|যাবো না|চাই না|লাগতেছে না)(?: আর)?", said)
    if m:
        words = re.sub(r"(?<!\S)(?:আর|করতে|করা)$", "", pull_when(m["t"], now).rest).split()
        if words and KIND_OF.get(words[-1]) in ("to", "of"):
            words[-1] = NOUN_OF[words[-1]]
        title = _name(re.sub(_BEFORE, "", " ".join(words)))
        if _strong(title, mine):
            return Command("delete", title)


def _rename(said, now, mine):
    m = (_whole(r"(?P<t>.+?)(?:-?এর|ের|র)? (?:কাজটার |কাজের )?নাম(?:টা)? (?:(?:বদলে|পাল্টে|চেঞ্জ করে|পরিবর্তন করে|বদলিয়ে) )?(?P<n>.+?) (?:করো|করে দাও|দাও|রাখো|রেখে দাও)", said)
         or _whole(r"(?P<t>.+?)(?:-?কে|টাকে)? (?:বদলে|পাল্টে) (?P<n>.+?) (?:করো|করে দাও|দাও|রাখো)", said))
    if m and (_strong(m["t"], mine) or m["t"] in {plain(x) for x in ("এটা", "ওটা", "সেটা", "কাজটা")}) and pull_when(m["n"], now)[1:3] == (None, None):
        return Command("rename", _name(m["t"]), means=m["n"])


def _move(said, now, mine):
    by = re.search(r"(?P<n>\d{1,3}|\S+) ?(?P<u>মিনিট|ঘণ্টা|দিন|সপ্তাহ) (?P<w>পিছিয়ে|এগিয়ে|পেছাও|পিছাও|আগাও|পরে|আগে|দেরিতে)(?: (?:দাও|নাও|দিন|আনো|করো|করব|করবো|রাখো))?$", said)
    if by:
        title = _name(re.sub(r"(?:-?এর|ের|র)? (?:সময়|টাইম|তারিখ)(?:টা)?$", "", said[:by.start()].strip()))
        try:
            amount = .5 if by["n"] in ("আধা", "আধ") else number(by["n"])
        except KeyError:
            amount = None
        if amount and title and _strong(title, mine):
            step = timedelta(**{_UNITS[by["u"]]: amount})
            return Command("move", title, shift=-step if by["w"] in ("এগিয়ে", "আগে", "আগাও") else step)
    ends = re.search(rf"(?:^|\s)(?P<sure>{_MOVE_FOR_SURE})$|(?:^|\s){_MOVE_MAYBE}$", said)
    if not ends:
        return None
    rest = said[:ends.start()].strip(" ,")
    m = _whole(rf"(?:আমার )?(?P<d>আজকের|আজ|কালকের|আগামীকালের)? ?{_ALL}(?:কে)? (?P<to>.+)", rest)
    if m and (target := pull_when(m["to"], now)).day and not target.rest:
        return Command("move", day=target.day, time=target.time, everything=True, from_day=m["d"] and pull_when(m["d"], now).day)
    found = pull_when(rest, now)
    if found.day is None and found.time is None or found.repeat:
        return None
    verb = said.split()[-1]
    title = re.sub(r"(?:-?এর|ের|র)? (?:সময়|টাইম|তারিখ|দিন)(?:টা)?(?: (?:বদলে|পাল্টে|চেঞ্জ করে|পরিবর্তন করে))?$", "", found.rest)
    title = re.sub(r"\s+(?:বদলে|পাল্টে|চেঞ্জ করে|পরিবর্তন করে|এখন|তাহলে)$", "", title)
    title = _name(title)
    if ends["sure"] and _strong(title, mine):
        return Command("move", title, found.day, found.time, found.day_guessed)
    act = NOUN_OF.get(verb)
    # "ইনভয়েসটা" is one they have, "ইনভয়েস" may be new
    good = .5 if re.search(r"কাজ(?:টা|টি|টাকে)$", found.rest) else .64 if re.search(r"(?:টা|টি|টাকে)$", found.rest) else .8
    named = _strong(title, mine, good) or act and _strong(f"{title} {act}", mine, .9)
    if title and named and not re.search(r"(?:যোগ|অ্যাড|সেট|নোট)$", rest):
        return Command("move", exact(title, mine) if _strong(title, mine, .5) else f"{title} {act}", found.day, found.time, found.day_guessed)


def _question(said, now, mine):
    found = pull_when(said, now)
    left_text, groups = found.rest, {}
    for kind, theirs in (("project", mine.projects), ("section", mine.sections)):
        group, words = _find_group(left_text, theirs)
        if not group:
            group, words = _sounds_like(left_text, theirs)
        if group:
            groups[kind], left_text = group, left_text.replace(words, " ", 1)
    left = [w for w in re.sub(r"[,?।]", " ", left_text).split() if plain(w) not in _SMALL and NOUN_OF.get(w) != "করা"]
    day, section, project = found.day, groups.get("section"), groups.get("project")
    asks_when = re.search(r"(?<!\S)(?:কখন|কবে|কয়টায়|কটায়|কোন সময়|কোন সময়ে|কোন দিন|কত তারিখে|সময় কত|কয়টা)(?!\S)", said)
    if left and asks_when:
        title = " ".join([*left[:-1], NOUN_OF.get(left[-1], left[-1])])
        if _strong(title, mine) or asks_when[0] != "কয়টা":
            return Command("when", title)
    if not left and re.search(r"এখন (?:আমি |আমার )?(?:কী|কি|কোন)(?: কাজ| কাজটা)?(?: আমি)? (?:কর|শুরু)|(?:কী|কি|কোনটা|কোন কাজ) (?:দিয়ে|আগে|প্রথমে)|এখন কী(?: করণীয়)?$", said):
        return Command("now")
    if re.search(_LATE, said):
        return Command("overdue")
    if re.search(r"(?:জরুরি|জরুরী|গুরুত্বপূর্ণ|দরকারি|ইম্পর্ট্যান্ট|ইম্পরট্যান্ট|আর্জেন্ট)", said) and len(left) <= 2 and not _strong(" ".join(left), mine):
        return Command("now")
    if left:
        words = " ".join(left)
        if len(left) and _strong(words, mine):
            return Command("about", words, day=day, section=section, project=project) if not re.search(r"(?:হবে|হয়েছে|আছে)(?: কি)?$", said) or not day else Command("whether", words, day=day)
        return Command("unknown", said, day=day, means="question")
    if re.search(r"(?<!\S)(?:এরপর|এর পর|এর পরে|তারপর|পরের কাজ|পরবর্তী)", said) and not day:
        return Command("next")
    week = "সপ্তাহ" in said and not day
    if re.search(r"(?<!\S)(?:কয়টা|কতগুলো|কত|কয়টি|কটা)(?!\S)", said):
        return Command("list", day=day, section=section, project=project, week=week, everything=day is None)
    if day or week or section or project:
        return Command("list", day=day, section=section, project=project, week=week)
    if re.search(r"(?:কাজ|বাকি|ডিউ|সব|লিস্ট|তালিকা|টাস্ক|পেন্ডিং|করতে হবে|প্ল্যান|শিডিউল)", said):
        return Command("pending") if re.search(r"(?:কাজ|বাকি|ডিউ|সব|লিস্ট|তালিকা|টাস্ক|পেন্ডিং)", said) else Command("list", day=now.date())


def _sounds_like(text, groups):
    """"জিমের" is about the section "Gym"."""
    for g in groups:
        size, words = len(g.name.split()), text.split()
        for n in range(len(words) - size + 1):
            if all(like(a, b) >= .78 for a, b in zip(words[n:n + size], g.name.split())):
                return g, " ".join(words[n:n + size])
    return None, None


def _add(said, now, mine, first):
    """A new task. Their own words become its title, with the verb as a thing to do: "দুধ কিনতে হবে" -> "দুধ কেনা"."""
    found = pull_when(said, now)
    title, asked = found.rest, False
    for _ in range(4):
        before = title
        title = re.sub(rf"^(?:{_LISTS}|(?:একটা |একটি )?(?:নতুন )?(?:কাজ|টাস্ক|রিমাইন্ডার|নোট)(?: (?:হলো|হচ্ছে|{_WRITE}))?)(?:[\s,:-]+)(?=\S)", "", title)
        title = re.sub(rf"^(?:{_REMIND})(?: যে| যেন)?[\s,:-]+(?=\S)", "", title)
        title = re.sub(rf"(?:^|[\s,]+)(?:{_REMIND})$", "", title)
        title = re.sub(rf"(?:^|[\s,]+)(?:{_LISTS}\s+)?(?:{_WRITE})$", "", title)
        title = re.sub(r"(?:^|[\s,]+)(?:একটা |একটি )?(?:অ্যালার্ম|রিমাইন্ডার)$", "", title)
        asked = asked or title != before
        if title == before:
            break
    title = re.sub(r"^(?:আমাকে|আমার|আমি|আমাদের)(?:\s+|$)", "", title).strip(" ,")
    if len(title.split()) > 2 and title.split()[-1] in _TELL and KIND_OF.get(title.split()[-2]) == "to":  # "চুলা বন্ধ করতে বলো"
        title, asked = " ".join(title.split()[:-1]), True
    if m := _whole(r"(?:.* )?(?:ঘুম থেকে (?:তুলে|ডেকে|উঠিয়ে|জাগিয়ে)|উঠিয়ে|তুলে|জাগিয়ে|ডেকে) (?:দিও|দাও|দিবে|দেবে|দিয়ো)", title):
        title, asked = "ঘুম থেকে ওঠা", True
    words = title.split()
    timed = found.day is not None or found.time is not None
    if words and words[-1] in ("কথা", "কথাটা", "জন্য") and len(words) > 1:
        words, asked = words[:-1], True
        if KIND_OF.get(words[-1]) != "of":
            words[-1] = re.sub(r"(?:য়ের|ের|র)$", "", words[-1])
    if len(words) > 1 and words[-1] in ("হবে", "লাগবে", "চাই", "দরকার", "উচিত", "আছে"):
        deed = KIND_OF.get(words[-2]) in ("to", "noun", "of")
        if deed or timed or words[-1] == "লাগবে":
            words, asked = words[:-1], True
    if words and KIND_OF.get(words[-1]) in ("to", "of", "will"):
        asked = asked or KIND_OF[words[-1]] == "will" and len(words) > 1
        words[-1] = NOUN_OF[words[-1]]
    bare = len(words) >= 2 and KIND_OF.get(words[-1]) == "noun"
    if not words:
        return Command("add", "", found.day, found.time, found.day_guessed, repeat=found.repeat) if asked else None
    if not (asked or timed or bare):
        return None
    if first.kind == "add" and first.title and not (asked or bare):
        return first
    title = " ".join(words)
    place = {k: v for k in ("section", "project") if first.kind == "add" and (v := getattr(first, k))}
    if place:  # the fixed wordings took "in the office section" out of the title
        shorter = first.title.split()
        if shorter and KIND_OF.get(shorter[-1]) in ("to", "of", "will"):
            shorter[-1] = NOUN_OF[shorter[-1]]
        title = " ".join(shorter) if len(shorter) < len(words) else title
    made = Command("add", title, found.day, found.time, found.day_guessed, repeat=found.repeat, **place)
    if not place:
        m = _whole(r"(?P<g>\S+(?: \S+)?) (?:বিভাগে|সেকশনে|লিস্টে|তালিকায়|প্রজেক্টে)\s+(?P<t>.+)", title)
        if m and (group := _named(m["g"], mine.sections) or _sounds_like(m["g"], mine.sections)[0]):
            made = replace(made, title=m["t"], section=group)
        elif m and (group := _named(m["g"], mine.projects) or _sounds_like(m["g"], mine.projects)[0]):
            made = replace(made, title=m["t"], project=group)
    return made
