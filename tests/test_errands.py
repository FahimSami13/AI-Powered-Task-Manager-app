"""The free offline assistant can use the phone too: Google, Maps, calls, other apps, the calendar."""
from datetime import datetime, time

import pytest

from taskmanager import lang
from taskmanager.assistant import Assistant
from taskmanager.device import Device
from taskmanager.store import Store

NOW = datetime(2026, 12, 28, 10, 5)
PEOPLE = [("Karim Uddin", "+8801700000001"), ("Karima", "+8801700000002"), ("মা", "+8801700000003"), ("Rahim", "+8801700000004")]


class Phone(Device):
    can = {"contacts", "call", "message", "calendar", "google", "maps", "apps"}

    def __init__(self):
        self.did = []

    def google(self, query):
        self.did.append(("google", query))

    def map(self, place, directions=False):
        self.did.append(("way" if directions else "map", place))

    def contacts(self, name):
        return [p for p in PEOPLE if name.lower() in p[0].lower()]

    def call(self, number):
        self.did.append(("call", number))

    def message(self, number, text, app):
        self.did.append(("message", number, text, app))

    def open_app(self, name):
        return self.did.append(("app", name)) or {"youtube": "YouTube", "ইউটিউব": "YouTube"}.get(name.lower())

    def events(self, first, last):
        self.did.append(("events", first.isoformat(), last.isoformat()))
        return [("Dentist", datetime(2026, 12, 28, 16), datetime(2026, 12, 28, 17))]


@pytest.fixture
def phone():
    return Phone()


@pytest.fixture
def a(phone):
    return Assistant(Store(":memory:"), lambda: NOW, phone)


@pytest.mark.parametrize("words, did", [
    ("google weather tomorrow", ("google", "weather tomorrow")),
    ("Search for cheap flights to Dubai.", ("google", "cheap flights to Dubai")),
    ("search google for bangla recipes", ("google", "bangla recipes")),
    ("গুগলে আজকের আবহাওয়া খুঁজে দাও", ("google", "আজকের আবহাওয়া")),
    ("সোনার দাম গুগলে সার্চ করো", ("google", "সোনার দাম")),
    ("directions to Gulshan 2", ("way", "Gulshan 2")),
    ("How do I get to the airport?", ("way", "the airport")),
    ("Take me to Banani", ("way", "Banani")),
    ("গুলশান যাওয়ার রাস্তা দেখাও", ("way", "গুলশান")),
    ("ধানমন্ডি কীভাবে যাব?", ("way", "ধানমন্ডি")),
    ("Where is Lalbagh Fort?", ("map", "Lalbagh Fort")),
    ("open YouTube", ("app", "YouTube")),
    ("ইউটিউব খোলো", ("app", "ইউটিউব")),
])
def test_it_uses_the_phone(a, phone, words, did):
    reply = a.hear(words)
    assert phone.did == [did]
    assert not a.did_not_understand and not a.store.tasks()
    assert lang.of(reply.text) == lang.of(words)


@pytest.mark.parametrize("words", ["call Rahim", "Call Rahim now", "dial Rahim", "phone Rahim please"])
def test_it_asks_before_calling(a, phone, words):
    assert a.hear(words).text == "Call Rahim?" and a.is_waiting and not phone.did
    assert a.hear("yes").text == "Calling Rahim." and phone.did == [("call", "+8801700000004")]


@pytest.mark.parametrize("words", ["মাকে ফোন করো", "মা কে কল দাও", "মাকে একটা কল দাও"])
def test_it_calls_in_bangla(a, phone, words):
    assert "মা" in a.hear(words).text and a.is_waiting
    a.hear("হ্যাঁ")
    assert phone.did == [("call", "+8801700000003")]


def test_no_means_no_call(a, phone):
    a.hear("call Rahim")
    a.hear("no")
    assert not phone.did and not a.is_waiting


def test_it_asks_which_person(a, phone):
    reply = a.hear("call Karim")
    assert reply.choices == ("Karim Uddin", "Karima")
    a.hear("Karima")
    assert phone.did == [("call", "+8801700000002")]


def test_nobody_by_that_name(a, phone):
    assert a.hear("call Zorro").text == "I can't find Zorro in your contacts." and not a.is_waiting


def test_an_app_that_is_not_there(a):
    assert "bKash" in a.hear("open bKash").text


@pytest.mark.parametrize("words", ["What's on my calendar today?", "আজ আমার ক্যালেন্ডারে কী আছে?"])
def test_the_calendar_and_the_tasks_together(a, phone, words):
    a.store.add_task("Gym", day=NOW.date(), time=time(18))
    reply = a.hear(words)
    assert "Dentist" in reply.text and "Gym" in reply.text
    assert phone.did == [("events", "2026-12-28", "2026-12-28")]


@pytest.mark.parametrize("words, title", [("Add call Karim tomorrow at 5 PM", "Call Karim"), ("Call Karim tomorrow at 5 PM", "Call Karim"),
                                          ("add google the best price", "Google the best price"),
                                          ("Search for a new chair tomorrow at 5 PM", "Search for a new chair"), ("কাল মাকে ফোন করা যোগ করো", "মাকে ফোন করা")])
def test_things_to_do_later_stay_tasks(a, phone, words, title):
    a.hear(words)
    assert [x.title for x in a.store.tasks()] == [title] and not phone.did


@pytest.mark.parametrize("words", ["open the calendar", "open settings", "ক্যালেন্ডার খোলো"])
def test_its_own_screens_come_first(a, phone, words):
    assert a.hear(words).open and not phone.did


def test_a_computer_says_what_only_the_phone_can_do():
    a = Assistant(Store(":memory:"), lambda: NOW, Device())
    assert a.hear("call Rahim").text == "I can only do that on your phone."
    assert a.hear("What's on my calendar today?").text == "Nothing today."


def test_a_missing_permission_is_explained(a, phone):
    def refuse(name):
        raise PermissionError("Please allow it on the screen, then ask me again.")
    phone.contacts = refuse
    assert a.hear("call Rahim").text == "Please allow it on the screen, then ask me again."


@pytest.mark.parametrize("words, text", [
    ("tell Rahim I'm late", "I'm late"), ("tell Rahim that I will be there at 5", "I will be there at 5"), ("text Rahim saying the meeting is over", "the meeting is over"), ("send a message to Rahim that I'm on my way", "I'm on my way"),
    ("let Rahim know I can't come", "I can't come"), ("can you message Rahim that we are ready", "we are ready"), ("send Rahim a text saying happy birthday", "happy birthday")])
def test_it_opens_a_message_that_is_ready(a, phone, words, text):
    assert a.hear(words).text == f"Text Rahim: “{text}”?" and not phone.did
    assert "Rahim" in a.hear("yes").text and phone.did == [("message", "+8801700000004", text, "sms")]
    assert not a.store.tasks()


def test_it_opens_a_message_in_bangla(a, phone):
    a.hear("মাকে জানিয়ে দাও আমার দেরি হবে")
    a.hear("হ্যাঁ")
    assert phone.did == [("message", "+8801700000003", "আমার দেরি হবে", "sms")]


@pytest.mark.parametrize("words", ["remind me to tell Rahim about the party", "tell Rahim about the party tomorrow at 5", "add text Rahim about the money"])
def test_telling_somebody_later_is_a_task(a, phone, words):
    a.hear(words)
    assert len(a.store.tasks()) == 1 and not phone.did


@pytest.mark.parametrize("words", ["tell me what I have today", "tell me a joke", "tell me about my tasks"])
def test_tell_me_is_for_bolt(a, phone, words):
    a.hear(words)
    assert not phone.did and "Text" not in a.latest() and "Text" not in a.hear("again").text
