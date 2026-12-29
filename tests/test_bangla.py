"""Bangla: what people say, and what the assistant says back."""
from datetime import date, time

import pytest

from taskmanager import lang
from taskmanager.assistant import Assistant
from taskmanager.repeat import Repeat
from taskmanager.understand import understand
from taskmanager.when import pull_when, say_day, say_time

MON, TUE = date(2026, 12, 28), date(2026, 12, 29)


@pytest.fixture
def ask(store, now):
    a = Assistant(store, lambda: now)
    return a.hear


@pytest.mark.parametrize("words, rest, day, at, repeat", [
    ("আগামীকাল বিকেল ৫টায় মাকে ফোন", "মাকে ফোন", TUE, time(17), None),
    ("কালকে বিকাল পাঁচটায় মাকে ফোন", "মাকে ফোন", TUE, time(17), None),
    ("কাল সকাল সাড়ে দশটায় মিটিং", "মিটিং", TUE, time(10, 30), None),
    ("আজ রাত ৯টা ৪৫ মিনিটে ওষুধ", "ওষুধ", MON, time(21, 45), None),
    ("পৌনে চারটায় ব্যাংক", "ব্যাংক", MON, time(15, 45), None),
    ("দুপুর দেড়টায় খাবার", "খাবার", MON, time(13, 30), None),
    ("পরশু বাজার", "বাজার", date(2026, 12, 30), None, None),
    ("শুক্রবার সন্ধ্যা ৭:৩০ এ দাওয়াত", "দাওয়াত", date(2027, 1, 1), time(19, 30), None),
    ("আগামী সোমবার রিপোর্ট জমা", "রিপোর্ট জমা", date(2027, 1, 4), None, None),
    ("৫ জানুয়ারি পাসপোর্ট", "পাসপোর্ট", date(2027, 1, 5), None, None),
    ("১৫ তারিখে বেতন", "বেতন", date(2027, 1, 15), None, None),
    ("২ ঘণ্টা পর ওষুধ", "ওষুধ", MON, time(12), None),
    ("তিন দিন পরে ডাক্তার", "ডাক্তার", date(2026, 12, 31), None, None),
    ("আজ রাতে ময়লা ফেলা", "ময়লা ফেলা", MON, time(20), None),
    ("প্রতিদিন রাত ৯টায় ওষুধ খাওয়া", "ওষুধ খাওয়া", MON, time(21), Repeat()),
    ("প্রতি শুক্রবার বাজার করা", "বাজার করা", date(2027, 1, 1), None, Repeat(1, "week", (4,))),
    ("প্রতি সোমবার ও বৃহস্পতিবার সকাল ১১টায় মিটিং", "মিটিং", MON, time(11), Repeat(1, "week", (0, 3))),
    ("প্রতি মাসের ১ তারিখে ভাড়া দেওয়া", "ভাড়া দেওয়া", date(2027, 1, 1), None, Repeat(1, "month")),
    ("মাকে ফোন", "মাকে ফোন", None, None, None),
    ("৩টা ডিম কেনা", "৩টা ডিম কেনা", None, None, None),
    ("আজ বিকেল ৩টা মিটিং", "মিটিং", MON, time(15), None),
    ("আজ রাত ১টায় খেলা", "খেলা", TUE, time(1), None),
    ("৫টা", "", MON, time(17), None),
    ("কালকে সন্ধ্যা সাড়ে সাতটাই ডাক্তার", "ডাক্তার", TUE, time(19, 30), None),
    ("কাল বিকেল পাঁচটা এ মাকে ফোন", "মাকে ফোন", TUE, time(17), None),
    ("দুইটাই ভালো বই কেনা", "দুইটাই ভালো বই কেনা", None, None, None),
    ("আগামীকাল বিকেলেও পাঁচটার মাকে ফোন", "মাকে ফোন", TUE, time(17), None),  # as the offline ears hear it
])
def test_days_and_times_in_bangla(words, rest, day, at, repeat, now):
    found = pull_when(words, now)
    assert (found.rest, found.day, found.time, found.repeat) == (rest, day, at, repeat)


@pytest.mark.parametrize("words, title, day, at", [
    ("কাল বিকেল ৫টায় মাকে ফোন করার কথা মনে করিয়ে দিও", "মাকে ফোন করা", TUE, time(17)),
    ("আমাকে মনে করিয়ে দাও আজ সন্ধ্যা ৬টায় ওষুধ কেনার কথা", "ওষুধ কেনা", MON, time(18)),
    ("একটা নতুন কাজ যোগ করো বাজার করা", "বাজার করা", None, None),
    ("বিদ্যুৎ বিল দেওয়া যোগ করুন", "বিদ্যুৎ বিল দেওয়া", None, None),
    ("কাল আমাকে ব্যাংকে যেতে হবে", "ব্যাংকে যেতে হবে", TUE, None),
    ("Karim কে email পাঠানো যোগ করো আগামীকাল", "Karim কে email পাঠানো", TUE, None),
])
def test_adding_in_bangla(words, title, day, at, now):
    c = understand(words, now)
    assert (c.kind, c.title, c.day, c.time) == ("add", title, day, at)


@pytest.mark.parametrize("words, kind", [
    ("আজকে আমার কী কী কাজ আছে?", "list"), ("আজকের কাজগুলো বলো", "list"), ("কালকে কী কাজ আছে", "list"),
    ("এই সপ্তাহের কাজ দেখাও", "list"), ("অফিসের কাজ দেখাও", "list"),
    ("আমার কী কী কাজ বাকি আছে", "pending"), ("বাকি কাজগুলো বলো", "pending"), ("সব কাজ দেখাও", "pending"),
    ("কোন কাজে দেরি হয়ে গেছে", "overdue"), ("এরপর কী কাজ", "next"), ("পরের কাজ কী", "next"),
    ("মাকে ফোন করা শেষ", "done"), ("মাকে ফোন করেছি", "done"), ("মাকে ফোন করা হয়ে গেছে", "done"),
    ("মাকে ফোন করা মুছে দাও", "delete"), ("মাকে ফোন করা কাল বিকেল ৫টায় সরাও", "move"),
    ("হ্যাঁ", "yes"), ("জি", "yes"), ("না", "no"), ("থাক", "no"), ("সাহায্য", "help"),
    ("ডার্ক মোড চালু করো", "theme"), ("চুপ করো", "speak"), ("ক্যালেন্ডার খোলো", "open"),
    ("বাসা বদল নামে একটা প্রজেক্ট বানাও", "add_project"), ("নতুন বিভাগ বাজার", "add_section"),
    ("শুভ সকাল", "brief"), ("ভাষা ইংরেজি করো", "language"), ("অ্যালেন্ডার খোলো", "open"),
])
def test_what_people_ask_for_in_bangla(words, kind, store, now):
    assert understand(words, now, store.sections(), store.projects()).kind == kind


def test_it_answers_in_the_language_it_was_spoken_to_in(ask, store):
    assert lang.current() == "en"
    bangla = ask("কাল বিকেল ৫টায় মাকে ফোন করার কথা মনে করিয়ে দিও")
    assert "মাকে ফোন করা" in bangla.text and "আগামীকাল বিকেল ৫টায়" in bangla.text
    assert not any(c.isascii() and c.isalpha() for c in bangla.text)
    assert ask("what do I have tomorrow?").text == "You have 1 task tomorrow: মাকে ফোন করা at 5 PM."
    assert lang.current() == "en"


def test_a_question_keeps_going_in_bangla(ask, store):
    ask("মাকে ফোন করা যোগ করো")
    ask("আগামীকাল দুপুর ২টায়")
    task, = store.tasks()
    assert (task.title, task.day, task.time) == ("মাকে ফোন করা", TUE, time(14))
    assert ask("মাকে ফোন করা মুছে দাও").choices == ("হ্যাঁ", "না")
    ask("হ্যাঁ")
    assert store.tasks() == []


def test_the_first_sections_can_be_named_in_bangla(ask, store):
    ask("কাল অফিসে রিপোর্ট পাঠানো যোগ করো")
    task, = store.tasks()
    assert (task.title, task.section_id) == ("রিপোর্ট পাঠানো", store.sections()[0].id)


def test_times_and_days_are_said_the_bangla_way():
    with lang.talking("bn"):
        assert say_time(time(17)) == "বিকেল ৫টা" and say_time(time(9, 30)) == "সকাল ৯:৩০"
        assert say_day(TUE, MON) == "আগামীকাল" and say_day(date(2027, 1, 20), MON) == "বুধবার, ২০ জানুয়ারি"
