"""The Android side in Python. A stand-in plays the part of the Java classes, which have tests of their own."""
import json
import os
import re
import subprocess
import sys
import threading
import wave
from datetime import date, datetime, time, timedelta
from pathlib import Path

import numpy as np
import pytest

from taskmanager import about, lang
from taskmanager.phone import Alarms, Phone, PhoneDevice, PhoneListener, PhoneSpeaker, Sounds
from taskmanager.repeat import Repeat
from taskmanager.store import Store
from taskmanager.voice.hints import Hints
from taskmanager.voice.listener import NO_ANSWER, NO_EARS, read_sound
from taskmanager.voice.packs import BANGLA, BANGLA_VOICE, BRAIN, ENGLISH, megabytes
from test_packs import with_files


def until(ready, seconds=3):
    wait = threading.Event()
    for _ in range(int(seconds * 100)):
        if ready():
            return True
        wait.wait(.01)
    return False


class Voice:
    """Says Bangla as a short beep."""
    ready, packs = True, {}

    def __init__(self):
        self.said = []

    def sound(self, text):
        self.said.append(text)
        return np.zeros(2205, np.float32), 22050


class Recorder:
    level, heard, finished, problem = .5, True, False, None

    def __init__(self, file, patience):
        self.file = file

    def start(self):
        np.array([0, 16384, -32768], "<i2").tofile(self.file)
        self.finished = True

    def finish(self):
        self.finished = True


class Speech:
    def __init__(self):
        self.said, self.stopped, self.speaking = [], 0, False

    def say(self, parts):
        self.said.append(json.loads(parts))

    def stop(self):
        self.stopped += 1

    def close(self):
        pass

    def isSpeaking(self):
        return self.speaking


class Android:
    """What phone.Android offers, without a phone."""

    files = libraries = Path("/nowhere")

    def __init__(self, allowed=(), in_app=True):
        self.allowed, self.in_app, self.asked, self.did, self.alarms_set = set(allowed), in_app, [], [], 0
        self.Recorder, self.voice, self.people, self.week, self.works = Recorder, Speech(), [], [], True
        self.followed, self.may_show, self.stays_awake = 0, False, False  # for "Hey Bolt"

    def on_screen_asked(self, then):
        pass

    def add_widget(self):
        return True

    def follow_wake(self):
        self.followed += 1

    def may(self, name):
        return name in self.allowed

    def ask(self, names, then=None):
        self.asked.append(tuple(names))
        self.then = then

    def speech(self):
        return self.voice

    def set_alarms(self):
        self.alarms_set += 1

    def can_hear(self):
        return False

    def is_online(self):
        return True

    def phone(self, what, *details):
        self.did.append((what, *details))
        return {"mayOpen": self.may_show, "mayShow": self.may_show, "staysAwake": self.stays_awake, "contacts": json.dumps(self.people), "events": json.dumps(self.week), "openApp": self.works and "YouTube" or None}.get(what, self.works)


@pytest.fixture
def android():
    return Android(["READ_CONTACTS", "CALL_PHONE", "READ_CALENDAR", "WRITE_CALENDAR", "RECORD_AUDIO"])


# ------------------------------------------------ what it will say

def test_a_bangla_sentence_becomes_a_sound_file_and_english_stays_words(tmp_path):
    voice = Voice()
    parts = Sounds(tmp_path, voice).parts("এখন সময় হয়েছে: Karim invoice")
    assert [(p["lang"], p["text"]) for p in parts] == [("bn", "এখন সময় হয়েছে:"), ("en", "Karim invoice")]
    with wave.open(parts[0]["wav"]) as sound:
        assert (sound.getframerate(), sound.getnframes(), sound.getsampwidth()) == (22050, 2205, 2)
    assert "wav" not in parts[1]


def test_the_same_words_are_made_only_once(tmp_path):
    voice = Voice()
    sounds = Sounds(tmp_path, voice)
    assert sounds.parts("ওষুধ খাওয়া") == sounds.parts("ওষুধ খাওয়া") == Sounds(tmp_path, voice).parts("ওষুধ খাওয়া")
    assert len(voice.said) == 1


def test_without_the_bangla_voice_there_is_an_english_notice_once(tmp_path):
    voice = Voice()
    voice.ready = False
    parts = Sounds(tmp_path, voice).parts("আজ Report আর Gym আছে")
    assert [bool(p.get("else")) for p in parts if p["lang"] == "bn"] == [True, False, False]
    assert "phone" in parts[0]["else"] and "wav" not in parts[0]


def test_a_voice_that_breaks_does_not_stop_the_reminder(tmp_path):
    voice = Voice()
    voice.sound = lambda text: 1 / 0
    assert Sounds(tmp_path, voice).parts("ওষুধ")[0]["text"] == "ওষুধ"


# ------------------------------------------------ alarms

@pytest.fixture
def alarms(tmp_path, android):
    return Alarms(tmp_path, Sounds(tmp_path / "spoken", Voice()), android.set_alarms, work=lambda job: job())


def written(tmp_path):
    return json.loads((tmp_path / "reminders.json").read_text("utf-8"))


def test_every_reminder_is_written_down_with_its_words(tmp_path, android, alarms, store, now):
    store.add_task("Call the bank", day=now.date(), time=time(15), now=now)
    alarms.update(store, now)
    hour, due = written(tmp_path)["items"]
    assert (hour["at"], hour["until"]) == ("2026-12-28T14:00", "2026-12-28T15:00")
    assert hour["text"] == "Call the bank is due in 1 hour, at 3 PM."
    assert hour["late"]["text"] == "Call the bank is due at 3 PM."  # when the phone was off at 2
    assert (due["at"], due["text"]) == ("2026-12-28T15:00", "Call the bank is due now.")
    assert due["parts"][0]["text"] == due["text"] and android.alarms_set


@pytest.mark.parametrize("title", ["ওষুধ খাওয়া", "Karim সাহেবকে invoice পাঠানো", "২টা report জমা"])
def test_bangla_and_mixed_reminders_have_their_sound_ready(tmp_path, alarms, store, now, title):
    store.add_task(title, day=now.date(), time=time(15), now=now)
    alarms.update(store, now)
    for item in written(tmp_path)["items"]:
        bangla = [p for p in item["parts"] if p["lang"] == "bn"]
        assert bangla and all(Path(p["wav"]).is_file() for p in bangla)
        assert "".join(p["text"] for p in item["parts"]).replace(" ", "") == item["text"].replace(" ", "")


def test_the_alarm_is_set_before_the_sounds_are_made(tmp_path, android, store, now):
    later = []
    a = Alarms(tmp_path, Sounds(tmp_path / "spoken", Voice()), android.set_alarms, work=later.append)
    store.add_task("ওষুধ", day=now.date(), time=time(15), now=now)
    a.update(store, now)
    assert android.alarms_set == 1 and "wav" not in written(tmp_path)["items"][0]["parts"][0]
    later.pop()()
    assert "wav" in written(tmp_path)["items"][0]["parts"][0]


def test_changes_do_not_pile_up_while_sounds_are_made(tmp_path, android, store, now):
    jobs = []
    a = Alarms(tmp_path, Sounds(tmp_path / "spoken", Voice()), android.set_alarms, work=jobs.append)
    for title in ("ওষুধ", "চা", "বই"):
        store.add_task(title, day=now.date(), time=time(15), now=now)
        a.update(store, now)
    assert len(jobs) == 1 and len(written(tmp_path)["items"]) == 6
    jobs.pop()()
    assert all("wav" in part for item in written(tmp_path)["items"] for part in item["parts"] if part["lang"] == "bn")
    store.add_task("ফুল", day=now.date(), time=time(15), now=now)
    a.update(store, now)
    assert len(jobs) == 1


def test_after_a_fault_the_next_change_makes_sounds_again(tmp_path, android, store, now):
    jobs = []
    a = Alarms(tmp_path, Sounds(tmp_path / "spoken", Voice()), android.set_alarms, work=jobs.append)
    store.add_task("ওষুধ", day=now.date(), time=time(15), now=now)
    a.update(store, now)
    keep_only, a._sounds.keep_only = a._sounds.keep_only, lambda files: 1 / 0
    with pytest.raises(ZeroDivisionError):
        jobs.pop()()
    a._sounds.keep_only = keep_only
    store.add_task("চা", day=now.date(), time=time(15), now=now)
    a.update(store, now)
    assert len(jobs) == 1


def test_an_answer_is_spoken_before_the_reminders_are(tmp_path, android, store, now):
    made, go = [], threading.Event()

    class Slow(Voice):
        def sound(self, text):
            made.append(text)
            go.wait(3)
            return super().sound(text)

    sounds = Sounds(tmp_path / "spoken", Slow())
    a = Alarms(tmp_path, sounds, android.set_alarms)
    for title in ("ওষুধ", "চা", "বই"):
        store.add_task(title, day=now.date(), time=time(15), now=now)
    a.update(store, now)
    assert until(lambda: made)
    answer = threading.Thread(target=lambda: sounds.parts("এই যে উত্তর"))
    answer.start()
    assert until(lambda: sounds._answers)
    go.set(), answer.join(3), a.wait()
    assert made[1] == "এই যে উত্তর" and len(made) > 3


def test_making_sounds_does_not_slow_the_screen_down(tmp_path, android, store, now):
    came = []

    class Look(Voice):
        def sound(self, text):
            came.append(os.getpriority(os.PRIO_PROCESS, 0))
            return super().sound(text)

    store.add_task("ওষুধ", day=now.date(), time=time(15), now=now)
    a = Alarms(tmp_path, Sounds(tmp_path / "spoken", Look()), android.set_alarms)
    a.update(store, now), a.wait()
    assert came and min(came) >= 10 > os.getpriority(os.PRIO_PROCESS, 0)


def test_repeating_tasks_are_there_for_every_day(tmp_path, alarms, store, now):
    store.add_task("Medicine", day=now.date(), time=time(21), repeat=Repeat(), now=now)
    alarms.update(store, now)
    days = {i["at"][:10] for i in written(tmp_path)["items"]}
    assert len(days) >= 59 and (now.date() + timedelta(days=58)).isoformat() in days


def test_nothing_is_written_when_nothing_changed(tmp_path, android, alarms, store, now):
    task = store.add_task("Gym", day=now.date(), time=time(18), now=now)
    alarms.update(store, now), alarms.update(store, now)
    assert android.alarms_set == 1
    store.set_done(task.id, True, now=now)
    alarms.update(store, now)
    assert android.alarms_set == 2 and written(tmp_path)["items"] == []


def test_voice_off_in_settings_reaches_the_alarm(tmp_path, alarms, store, now):
    store.set("speak", False)
    alarms.update(store, now)
    assert written(tmp_path)["speak"] is False


def test_old_sounds_are_thrown_away(tmp_path, alarms, store, now):
    task = store.add_task("ওষুধ", day=now.date(), time=time(15), now=now)
    alarms.update(store, now)
    assert len(list((tmp_path / "spoken").iterdir())) == 3
    fresh = alarms._sounds.parts("এই কথাটা এখন বলা হচ্ছে")[0]["wav"]
    for file in (tmp_path / "spoken").iterdir():
        if str(file) != fresh:
            os.utime(file, (1, 1))
    store.delete_task(task.id)
    store.add_task("চা", day=now.date(), time=time(15), now=now)
    alarms.update(store, now)
    left = {str(f) for f in (tmp_path / "spoken").iterdir()}
    assert len(left) == 4 and fresh in left


# ------------------------------------------------ speaking and listening

def test_the_speaker_says_things_and_stops(tmp_path, android):
    speaker = PhoneSpeaker(android, Sounds(tmp_path, Voice()))
    speaker.say("Added চা.")
    assert until(lambda: android.voice.said) and until(lambda: not speaker.speaking)
    assert [p["lang"] for p in android.voice.said[0]] == ["en", "bn"]
    android.voice.speaking = True
    assert speaker.speaking
    speaker.stop()
    assert android.voice.stopped == 1


def test_long_answers_are_said_sentence_by_sentence(tmp_path, android):
    voice = Voice()
    speaker = PhoneSpeaker(android, Sounds(tmp_path, voice))
    speaker.say("আজ ২টি কাজ। প্রথমে Gym, ৩.৫ ঘণ্টা! তারপর চা।")
    assert until(lambda: len(android.voice.said) == 3)
    assert ["".join(p["text"] for p in parts)[-4:] for parts in android.voice.said][0] == "কাজ।"


def test_the_english_notice_comes_once_in_a_long_answer(tmp_path):
    voice = Voice()
    voice.ready = False
    said = list(Sounds(tmp_path, voice).one_by_one("আজ কাজ। কাল কাজ।"))
    assert [bool(parts[0].get("else")) for parts in said] == [True, False]


def test_words_that_were_stopped_are_never_said(tmp_path, android):
    voice, go = Voice(), threading.Event()
    plain = voice.sound
    voice.sound = lambda text: go.wait(2) and plain(text)
    speaker = PhoneSpeaker(android, Sounds(tmp_path, voice))
    speaker.say("ওষুধ")
    speaker.stop()
    speaker.say("Second")
    go.set()
    assert until(lambda: android.voice.said)
    assert [p[0]["text"] for p in android.voice.said] == ["Second"]


def test_sound_from_the_recorder_is_read_right(tmp_path):
    np.array([0, 16384, -32768], "<i2").tofile(tmp_path / "a")
    assert read_sound(tmp_path / "a").tolist() == [0, .5, -1]


def listen(listener):
    got, wrong, levels = [], [], []
    listener.write_down = lambda samples: f"{len(samples)} samples"
    listener.listen(levels.append, got.append, wrong.append)
    until(lambda: got or wrong, .5)
    return got, wrong


def test_the_phone_listens(tmp_path, android):
    assert listen(with_files(PhoneListener(tmp_path, android))) == (["3 samples"], [])


class Service:
    """The phone's own speech service. Each listening goes through one story: what the fields say, look after look."""
    stories, asked = [], []

    def __init__(self, language, names, patience):
        self.asked.append((language, names, patience))
        self._story, self._n, self.stopped = self.stories.pop(0), 0, 0

    def start(self):
        pass

    def finish(self):
        self.stopped += 1

    level, ready, began = .5, True, True

    @property
    def finished(self):
        self._n += 1
        return self._n >= len(self._story)

    def __getattr__(self, name):
        moment = self._story[min(self._n, len(self._story)) - 1 if self._n else 0]
        return moment.get(name, False if name == "failed" else "")


@pytest.fixture
def service(android):
    android.can_hear, android.Ears = lambda: True, Service
    Service.stories[:], Service.asked[:] = [], []
    return Service


def live(tmp_path, android, language="en", **more):
    listener = PhoneListener(tmp_path, android)
    listener.packs = {}  # nothing is missing
    listener.live, listener.parts, listener.languages = language, [], []
    listener.on_part, listener.on_language = listener.parts.append, listener.languages.append
    for name, value in more.items():
        setattr(listener, name, value)
    return listener


def test_the_phones_speech_service_listens_live(tmp_path, android, service):
    service.stories.append([{}, {"words": "buy"}, {"words": "buy milk"}, {"words": "buy milk", "guesses": "by milk\nbuy milk"}])
    listener = live(tmp_path, android, hints=Hints(["Gym", "Rahim"], lambda text: 2 if text.startswith("buy") else 0))
    assert listen(listener) == (["buy milk"], []) and service.asked == [("en", "\n".join(listener.hints.listen_for("en")), 3000)]
    assert service.asked[0][1].startswith("Gym\nadd a task\n") and service.asked[0][1].endswith("\nRahim")
    assert listener.parts == ["", "buy", "buy milk"] and not listener.listening  # "": it listens now


def test_it_waits_as_long_as_was_chosen(tmp_path, android, service):
    service.stories.append([{}, {"guesses": "buy milk"}])
    listen(live(tmp_path, android, patience=6))
    assert service.asked[0][2] == 6000
    recorder = android.Recorder
    android.Recorder = lambda *asked: (service.asked.append(asked), recorder(*asked))[1]
    listen(live(tmp_path, android, None, patience=6))
    assert service.asked[1][1] == 6000


def test_nobody_said_anything_to_it(tmp_path, android, service):
    service.stories.append([{}, {}])
    assert listen(live(tmp_path, android)) == ([""], [])


@pytest.mark.parametrize("why", ["none", "offline", "off", "online ai"])
def test_the_apps_own_ears_listen_when_the_service_cannot_or_should_not(why, tmp_path, android, service):
    listener = live(tmp_path, android, None if why == "off" else "en", online=print if why == "online ai" else None)
    if why == "none":
        android.can_hear = lambda: False
    if why == "offline":
        android.is_online = lambda: False
    assert listen(listener) == (["3 samples"], []) and not service.asked


@pytest.mark.parametrize("online", [True, False])
def test_without_its_own_ears_it_asks_the_service_even_offline_and_never_records_for_nothing(online, tmp_path, android, service):
    """Some phones can write down speech without internet too."""
    android.is_online = lambda: online
    listener = live(tmp_path, android)
    listener.packs = {tmp_path / "english": ENGLISH}  # not there
    service.stories.append([{}, {"guesses": "buy milk"}])
    assert listen(listener) == (["buy milk"], [])
    service.stories += [[{}, {"failed": True}]] * 2
    assert listen(listener) == ([], [NO_ANSWER if online else NO_EARS]) and "" in listener.parts


def test_with_internet_the_service_gets_a_second_chance(tmp_path, android, service):
    listener = live(tmp_path, android)
    listener.packs = {tmp_path / "english": ENGLISH}  # not there
    service.stories += [[{}, {"failed": True}], [{}, {"guesses": "buy milk"}]]
    assert listen(listener) == (["buy milk"], []) and listener.parts.count("Please say that once more.") == 1


def test_the_home_screen_microphone_knows_who_can_hear(tmp_path, store, now):
    phone = Phone(tmp_path, Android())
    setup = lambda: (phone.update(store, now, {}), json.loads((tmp_path / "widget.json").read_text("utf-8")))[1]
    assert (setup()["ready"], setup()["own"]) == (False, False)
    phone.listener.helped = lambda: True
    assert (setup()["ready"], setup()["own"]) == (True, False) and setup()["no_ears"] == NO_EARS
    assert setup()["no_answer"] == NO_ANSWER and re.fullmatch(r"Get Bolt's ears \(\d{3} MB\)", setup()["get_ears"])
    assert f"({megabytes([ENGLISH, BANGLA, BANGLA_VOICE])} MB)" in setup()["get_ears"]  # the voice comes along
    phone.listener.packs = {}
    assert (setup()["ready"], setup()["own"]) == (True, True)


@pytest.mark.parametrize("began, said", [(False, [""]), (True, ["", "Please say that once more."])])
def test_the_apps_own_ears_take_over_when_the_service_breaks(began, said, tmp_path, android, service):
    service.stories.append([{}, {"failed": True}])
    service.began = began
    listener = live(tmp_path, android)
    assert listen(listener) == (["3 samples"], []) and listener.parts[:len(said)] == said
    service.began = True


def test_it_changes_to_the_language_that_was_spoken(tmp_path, android, service):
    service.stories += [[{}, {"spoken": "bn", "guesses": "comedy core"}], [{}, {"spoken": "bn", "guesses": "কাল দুধ কিনতে হবে"}]]
    listener = live(tmp_path, android, hints=Hints(makes_sense=lambda text: 2 if "দুধ" in text else 0))
    assert listen(listener) == (["কাল দুধ কিনতে হবে"], []) and listener.languages == ["bn"]
    assert [language for language, *_ in service.asked] == ["en", "bn"] and any("Bangla" in p for p in listener.parts)


def test_words_that_make_sense_are_taken_whatever_the_phone_thinks_of_the_language(tmp_path, android, service):
    service.stories.append([{}, {"spoken": "bn", "guesses": "buy milk"}])
    listener = live(tmp_path, android)
    assert listen(listener) == (["buy milk"], []) and not listener.languages


def test_a_tap_ends_it_once(tmp_path, android, service):
    service.stories.append([{}] * 4 + [{"guesses": "buy"}])
    made, plain = [], service.start
    service.start = lambda self: made.append(self)
    listener = live(tmp_path, android)
    got = []
    listener.listen(lambda level: listener.finish(), got.append, print)
    assert until(lambda: got) and got == ["buy"] and made[0].stopped == 1  # each call would make it wait longer
    service.start = plain


@pytest.mark.parametrize("live_ears", [True, False])
def test_listening_can_start_again_with_the_other_language(live_ears, tmp_path, android, service):
    service.stories.append([{}] * 1000)
    listener, got, free = live(tmp_path, android, "en" if live_ears else None), [], []
    service.cancel = lambda self: got.append("cancelled")
    listener.write_down = lambda samples: pytest.fail("that takes long, and nobody needs it")
    android.Recorder = type("Long", (Recorder,), {"start": lambda self: Path(self.file).write_bytes(b""), "finish": lambda self: setattr(self, "finished", True)})
    listener.listen(lambda level: listener.drop(lambda: free.append(listener.listening)), got.append, got.append)
    assert until(lambda: free) and free == [False] and got == ["cancelled"] * live_ears
    listener.drop(lambda: free.append("at once"))
    assert free[-1] == "at once"


def test_what_the_home_screen_microphone_could_not_get_answered_comes_to_the_app(tmp_path, android):
    came, quick = [], tmp_path / "quick"
    quick.mkdir()
    (quick / "1.text.app").write_text("by milk\nbuy milk", "utf-8")
    np.array([0, 16384], "<i2").tofile(quick / "2.sound.app")
    android.on_screen_asked = lambda go: [go("talk", "1.text.app"), go("talk", "2.sound.app"), go("talk", "gone.text.app"), go("calendar")]
    Phone(tmp_path, android).on_screen_asked(lambda name, heard: came.append((name, heard if heard is None else list(heard))))
    assert came == [("talk", ["by milk", "buy milk"]), ("talk", [0, .5]), ("talk", None), ("calendar", None)]
    assert not list(quick.iterdir())


def test_it_asks_for_the_microphone_first(tmp_path, android):
    android.allowed.clear()
    listener = PhoneListener(tmp_path, android)
    assert listen(listener) == ([], []) and android.asked == [("RECORD_AUDIO",)]


def test_no_microphone_allowed_is_explained(tmp_path, android):
    android.allowed.clear()
    wrong = []
    PhoneListener(tmp_path, android).listen(print, print, wrong.append)
    android.then(False)
    assert "microphone" in wrong[0]


def test_a_busy_microphone_is_a_problem(tmp_path, android):
    android.Recorder = type("Busy", (Recorder,), {"problem": "The microphone is busy or switched off."})
    assert listen(with_files(PhoneListener(tmp_path, android))) == ([], ["The microphone is busy or switched off."])


# ------------------------------------------------ phone, calendar, Google

def test_people(android):
    android.people = [["Karim", "017"], ["Karim", "017"], ["Karim", "018"]]
    assert PhoneDevice(android).contacts("karim") == [("Karim", "017"), ("Karim", "018")]


def test_google_and_maps_open_on_the_phone(android):
    d = PhoneDevice(android)
    d.google("চা recipe"), d.map("Gulshan 2", directions=True)
    assert android.did == [("web", "https://www.google.com/search?q=%E0%A6%9A%E0%A6%BE%20recipe"),
                           ("web", "https://www.google.com/maps/dir/?api=1&destination=Gulshan%202")]


def test_the_first_time_it_asks_for_permission(android):
    android.allowed.clear()
    with pytest.raises(PermissionError, match="allow it on the screen"):
        PhoneDevice(android).contacts("karim")
    assert android.asked == [("READ_CONTACTS", "CALL_PHONE")] and not android.did


def test_the_helper_cannot_ask_so_it_sends_people_to_the_app(android):
    android.allowed.clear()
    android.in_app = False
    with pytest.raises(PermissionError, match="open the app"):
        PhoneDevice(android).events(date(2026, 12, 28), date(2026, 12, 28))
    assert not android.asked


def ms(*when):
    return int(datetime(*when).timestamp() * 1000)


def test_the_calendar(android):
    from datetime import timezone
    whole = [int(datetime(2026, 12, d, tzinfo=timezone.utc).timestamp() * 1000) for d in (27, 28, 29, 30)]
    android.week = [["Yesterday's holiday", whole[0], whole[1], True], ["Holiday", whole[1], whole[2], True],
                    ["Dentist", ms(2026, 12, 28, 16), ms(2026, 12, 28, 17), False], ["", ms(2026, 12, 28, 18), ms(2026, 12, 28, 19), False]]
    found = PhoneDevice(android).events(date(2026, 12, 28), date(2026, 12, 28))
    assert found == [("Holiday", date(2026, 12, 28), date(2026, 12, 28)),
                     ("Dentist", datetime(2026, 12, 28, 16), datetime(2026, 12, 28, 17)),
                     ("Untitled event", datetime(2026, 12, 28, 18), datetime(2026, 12, 28, 19))]
    assert android.did == [("events", ms(2026, 12, 28), ms(2026, 12, 29) - 1)]


def test_adding_to_the_calendar(android):
    d = PhoneDevice(android)
    d.add_event("Dentist", datetime(2026, 12, 28, 16), datetime(2026, 12, 28, 17))
    assert android.did == [("addEvent", "Dentist", ms(2026, 12, 28, 16), ms(2026, 12, 28, 17))]
    android.works = False
    with pytest.raises(OSError, match="calendar"):
        d.add_event("Dentist", datetime(2026, 12, 28, 16), datetime(2026, 12, 28, 17))


def test_other_apps(android):
    d = PhoneDevice(android)
    d.call("017"), d.message("017", "late", "sms")
    assert d.open_app("youtube") == "YouTube" and android.did == [("call", "017"), ("message", "017", "late", "sms"), ("openApp", "youtube")]
    android.works = False
    with pytest.raises(OSError):
        d.message("017", "late", "whatsapp")


def test_the_helper_does_not_load_the_screens():
    code = "import sys, taskmanager.phone, taskmanager.quick; print([m for m in sys.modules if m.split('.')[0] == 'kivy'])"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=Path(__file__).resolve().parents[1])
    assert done.stdout.strip() == "[]", done.stderr


def test_every_message_here_is_ready_in_bangla(android):
    android.allowed.clear()
    lang.use("bn")
    with pytest.raises(PermissionError) as problem:
        PhoneDevice(android).contacts("x")
    assert lang.of(str(problem.value)) == "bn"


# ---------------------------------------------------------------- opening the app

def test_what_comes_next_waits_for_the_answer_about_notifications(tmp_path):
    android, done = Android(), []
    Phone(tmp_path, android).ask_first(lambda: done.append(1))
    assert android.asked == [("POST_NOTIFICATIONS", "RECORD_AUDIO")] and not done
    android.then(False)
    assert done == [1]
    Phone(tmp_path, Android(["POST_NOTIFICATIONS", "RECORD_AUDIO"])).ask_first(lambda: done.append(2))
    assert done == [1, 2]


def test_it_knows_when_the_phone_is_on_silent(tmp_path):
    android = Android()
    assert Phone(tmp_path, android).is_quiet() and android.did == [("isQuiet",)]
    android.works = False
    assert not Phone(tmp_path, android).is_quiet()


def test_the_home_screen_microphone_can_see_that_the_app_was_updated(tmp_path, store, now):
    Phone(tmp_path, Android()).update(store, now, {})
    built = re.search(r"^version = (.+)$", (Path(__file__).parent.parent / "buildozer.spec").read_text("utf-8"), re.M)[1]
    assert json.loads((tmp_path / "widget.json").read_text("utf-8"))["version"] == about.VERSION == built


def setup_of(tmp_path):
    return json.loads((tmp_path / "widget.json").read_text("utf-8"))


def test_the_home_screen_microphone_waits_as_long_as_was_chosen(tmp_path, store, now):
    phone = Phone(tmp_path, Android())
    phone.update(store, now, {})
    assert setup_of(tmp_path)["patience"] == 3
    store.set("patience", 10)
    phone.update(store, now, {})
    assert setup_of(tmp_path)["patience"] == 10


def test_hey_bolt_is_on_from_the_start_and_follows_its_switch(tmp_path, store, now):
    android = Android()
    phone = Phone(tmp_path, android)
    phone.update(store, now, {})
    assert setup_of(tmp_path)["wake"] is True and setup_of(tmp_path)["wake_locked"] is True and android.followed == 1
    phone.update(store, now, {})
    assert android.followed == 1
    store.set("wake", False), store.set("wake_locked", False)
    phone.update(store, now, {})
    assert setup_of(tmp_path)["wake"] is False and setup_of(tmp_path)["wake_locked"] is False and android.followed == 2


@pytest.mark.parametrize("language, name, yes", [("en", "Hey Bolt", "Yes?"), ("bn", "হেই বোল্ট", "জি?")])
def test_what_it_says_outside_the_app_is_ready(tmp_path, store, now, language, name, yes):
    lang.use(language)
    phone = Phone(tmp_path, Android())
    phone.often.voice = Voice()
    phone.update(store, now, {})
    assert until(lambda: all("wav" in p for p in setup_of(tmp_path)["aloud"]["yes"] if p["lang"] == "bn"))
    setup = setup_of(tmp_path)
    assert setup["yes"] == yes and "".join(p["text"] for p in setup["aloud"]["yes"]) == yes and setup["aloud"]["trouble"] and setup["aloud"]["no_ears"]
    assert name in setup["wake_on"] and setup["wake_off"] and setup["wake_busy"] and setup["wake_back"]
    for part in setup["aloud"]["yes"]:
        assert language == "en" or Path(part["wav"]).exists()


def test_the_first_words_with_the_microphone_wake_the_ear_too(tmp_path):
    android, got = Android(), []
    listener = with_files(PhoneListener(tmp_path, android))
    listener.write_down = lambda samples: "buy milk"
    listener.listen(lambda level: None, got.append, got.append)
    assert not android.followed
    android.then(True)
    assert android.followed == 1 and until(lambda: got == ["buy milk"])


def test_what_android_still_has_to_allow_for_hey_bolt(tmp_path):
    android = Android()
    phone = Phone(tmp_path, android)
    assert phone.missing_for_wake() == ["microphone", "show", "awake"]
    android.allowed.add("RECORD_AUDIO")
    android.may_show = android.stays_awake = True
    assert phone.missing_for_wake() == []
    phone.allow_for_wake("microphone"), phone.allow_for_wake("show"), phone.allow_for_wake("awake"), phone.allow_for_wake("start")
    assert android.asked == [("RECORD_AUDIO",)] and [d[0] for d in android.did if d[0].startswith("allow")] == ["allowShow", "allowAwake", "allowStart"]


@pytest.mark.parametrize("what", [lambda d: d.call("017"), lambda d: d.show("https://example.com"), lambda d: d.message("017", "hi", ""), lambda d: d.open_app("YouTube")])
def test_it_does_not_say_that_it_opens_something_when_android_will_not_let_it(what):
    android = Android(in_app=False)
    with pytest.raises(PermissionError) as problem:
        what(PhoneDevice(android))
    assert "Hey Bolt" in str(problem.value) and [d[0] for d in android.did] == ["mayOpen"]
    android.may_show = True
    what(PhoneDevice(android))
    in_the_app = Android()
    what(PhoneDevice(in_the_app))
    assert "mayOpen" not in [d[0] for d in in_the_app.did]


def test_after_switching_accounts_only_the_new_persons_reminders_are_left(tmp_path, alarms, store, now):
    store.add_task("From A", day=now.date(), time=time(20, 0), now=now)
    alarms.update(store, now)
    other = Store(tmp_path / "b.db")
    other.add_task("From B", day=now.date(), time=time(21, 0), now=now)
    alarms.update(other, now)
    said = (tmp_path / "reminders.json").read_text("utf-8")
    assert "From B" in said and "From A" not in said
    empty = Store(tmp_path / "c.db")
    alarms.update(empty, now)
    assert json.loads((tmp_path / "reminders.json").read_text("utf-8"))["items"] == []


# ------------------------------------------------ the language model, which the app fetches when it is asked to

def test_finds_the_brain_as_soon_as_it_is_fetched(tmp_path, android, monkeypatch):
    monkeypatch.setattr("taskmanager.phone.on_this_phone", lambda libraries, model, cache: f"talks with {model}" if model.is_file() else None)
    monkeypatch.setattr("taskmanager.phone.strong_enough", lambda: True)
    android.files = tmp_path
    phone = Phone(tmp_path, android)
    assert phone.talker is None and not phone.find_brain() and phone.missing_brain() == {tmp_path / "brain": BRAIN}
    (tmp_path / "brain").mkdir(), (tmp_path / "brain" / "model.gguf").write_text("x")
    assert phone.find_brain() and phone.talker == f"talks with {tmp_path / 'brain' / 'model.gguf'}" and phone.missing_brain() == {}
    assert not phone.find_brain()  # nothing new


def test_a_weak_phone_is_not_offered_the_brain(tmp_path, android, monkeypatch):
    monkeypatch.setattr("taskmanager.phone.strong_enough", lambda: False)
    assert Phone(tmp_path, android).missing_brain() == {}
