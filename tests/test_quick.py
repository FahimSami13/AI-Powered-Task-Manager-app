"""The microphone on the home screen: sound goes in, an answer comes out, and the app stays closed."""
import json
import os
import threading
import time
from datetime import timedelta

import numpy as np
import pytest

from taskmanager.accounts import Accounts
from taskmanager.phone import Alarms, Sounds
from taskmanager.quick import Helper
from taskmanager.store import Store
from taskmanager.voice.listener import NO_EARS, NoEars
from test_conversation import Line, adds, says
from test_phone import Android, Voice


class Ears:
    """Writes down whatever the test says was spoken."""
    ready, said, warm = True, "", False

    def write_down(self, samples):
        self.length = len(samples)
        return self.said

    def warm_up(self):
        self.warm = True


@pytest.fixture
def helper(tmp_path, now):
    Store(tmp_path / "tasks.db").close()
    sounds, android = Sounds(tmp_path / "spoken", Voice()), Android()
    h = Helper(tmp_path, Ears(), sounds, Alarms(tmp_path, sounds, android.set_alarms, work=lambda job: job()), clock=lambda: now)
    h.android = android
    yield h
    h.close()


def speak(helper, words, name="100"):
    helper.listener.said = words
    np.zeros(16000, "<i2").tofile(helper.box / f"{name}.part")
    (helper.box / f"{name}.part").rename(helper.box / f"{name}.pcm")
    assert helper.work()
    return answer(helper, name)


def answer(helper, name):
    file = helper.box / f"{name}.json"
    came = json.loads(file.read_text("utf-8"))
    file.unlink()
    pieces = [helper.box / f"{name}-{n}.json" for n in range(came.pop("pieces"))]
    came["said"] = [json.loads(p.read_text("utf-8")) for p in pieces]
    came["parts"] = sum(came["said"], [])
    for p in pieces:
        p.unlink()
    assert not list(helper.box.iterdir()), "nothing is left behind"
    return came


def test_adds_a_task_and_its_alarm(helper, tmp_path):
    came = speak(helper, "Add call mum today at 5 PM")
    assert came["text"].startswith("Added Call mum") and came["parts"][0]["lang"] == "en" and not came["waiting"]
    assert [x.title for x in Store(tmp_path / "tasks.db").tasks()] == ["Call mum"]
    assert helper.android.alarms_set == 1 and helper.listener.length == 16000


def test_answers_bangla_in_bangla_with_the_voice(helper):
    helper.store.set("language", "en")
    came = speak(helper, "কাল বিকেল ৫টায় মাকে ফোন করা যোগ করো")
    assert "মাকে ফোন করা" in came["text"] and came["parts"][0]["lang"] == "bn" and came["parts"][0]["wav"]


def test_the_words_are_shown_before_the_voice_is_ready(helper):
    seen, plain = [], helper.sounds.voice.sound

    def sound(text):
        seen.append(sorted(f.name for f in helper.box.glob("*.json")))
        return plain(text)
    helper.sounds.voice.sound = sound
    helper.store.add_task("ওষুধ খাওয়া", now=helper.clock())
    came = speak(helper, "আমার কী কী কাজ বাকি আছে")
    assert seen[0] == ["100.json"] and seen[1] == ["100-0.json", "100.json"] and len(came["said"]) == 2


def test_stops_making_sounds_when_the_person_moves_on(helper):
    plain = helper.sounds.voice.sound

    def sound(text):
        (helper.box / "101.part").write_bytes(b"")  # the microphone was tapped again
        return plain(text)
    helper.sounds.voice.sound = sound
    helper.store.add_task("ওষুধ খাওয়া", now=helper.clock())
    helper.listener.said = "আমার কী কী কাজ বাকি আছে"
    np.zeros(10, "<i2").tofile(helper.box / "100.pcm")
    helper.work()
    assert not (helper.box / "100-1.json").exists()


def test_old_pieces_are_cleared_by_the_next_question(helper):
    (helper.box / "99-0.json").write_text("[]")
    assert speak(helper, "what are my dues")["text"]  # speak() checks that nothing is left


def test_a_question_waits_for_the_answer(helper):
    helper.store.add_task("Gym")
    came = speak(helper, "delete gym")
    assert came["waiting"] and came["choices"] == ["Yes", "No"]
    (helper.box / "200.txt").write_text("Yes", "utf-8")  # tapped, not said
    helper.work()
    assert answer(helper, "200")["text"] == "Deleted Gym." and not helper.store.tasks()


def test_can_open_a_screen_of_the_app(helper):
    assert speak(helper, "open the calendar")["open"] == "calendar"


def test_opens_one_project_from_the_home_screen(helper):
    move = helper.store.add_project("House move")
    helper.store.add_task("Rent a van", project_id=move.id)
    assert speak(helper, "open the house move project")["open"] == f"projects/{move.id}"
    helper.device.can_open = lambda: False
    came = speak(helper, "open the house move project")
    assert came["open"] == "" and "Rent a van" in came["text"] and "Hey Bolt" in came["text"]


def test_adds_to_a_project_from_the_home_screen(helper):
    move = helper.store.add_project("House move")
    assert "House move" in speak(helper, "assign buy boxes to the house move project tomorrow")["text"]
    assert [x.title for x in helper.store.tasks(project_id=move.id)] == ["Buy boxes"]


def test_says_so_when_the_app_may_not_open(helper):
    helper.device.can_open = lambda: False  # after "Hey Bolt", without a window
    came = speak(helper, "open the calendar")
    assert came["open"] == "" and "Hey Bolt" in came["text"]


def test_silent_when_voice_is_off(helper):
    helper.store.set("speak", False)
    came = speak(helper, "what are my dues")
    assert came["parts"] == [] and came["text"]


def test_without_internet_and_without_its_own_ears_it_says_so(helper):
    def deaf(samples):
        raise NoEars

    helper.listener.write_down = deaf
    assert speak(helper, "")["text"] == NO_EARS


def test_nothing_understood_in_the_sound(helper):
    assert speak(helper, "")["text"]


def test_uses_claude_when_there_is_a_key(tmp_path, now):
    line = Line(adds("Buy cake"), says("Done, cake is on the list."))
    h = Helper(tmp_path, Ears(), Sounds(tmp_path / "spoken", Voice()), clock=lambda: now, connect=lambda key: line)
    h.store.set("key", "sk-x"), h.store.set("smart", True)
    assert speak(h, "we need a cake for the party")["text"] == "Done, cake is on the list."
    assert [x.title for x in h.store.tasks()] == ["Buy cake"]
    h.close()


def test_sees_what_the_app_changed_meanwhile(helper, tmp_path):
    other = Store(tmp_path / "tasks.db")
    other.add_task("From the app"), other.set("language", "bn"), other.close()
    assert "From the app" in speak(helper, "what are my dues")["text"]


def test_a_failure_still_gets_an_answer(helper):
    helper.listener.write_down = lambda samples: 1 / 0
    helper.listener.said = ""
    np.zeros(10, "<i2").tofile(helper.box / "7.pcm")
    helper.work()
    assert answer(helper, "7")["text"]


def test_goes_away_when_nobody_needs_it(helper):
    clock = iter(range(1000))
    slept = []
    helper.run(rest=30, now=lambda: next(clock), sleep=slept.append)
    assert 25 <= len(slept) <= 31


@pytest.mark.parametrize("recording, phone_ears, key, warm", [(True, True, "", True), (True, False, "", True), (False, True, "", False), (True, True, "k", False)])
def test_the_big_ears_are_loaded_only_when_they_are_needed(recording, phone_ears, key, warm, helper):
    """Loading them takes long. While the phone's own service or the online AI listens, words come instead of sound."""
    helper.store.set("phone_ears", phone_ears), helper.store.set("service", "openai"), helper.store.set("key_openai", key), helper.store.set("smart", True)
    if recording:
        (helper.box / "5.part").write_bytes(b"")
    clock, slept = iter(range(1000)), []

    def sleep(_):
        slept.append(1)
        if len(slept) == 3:
            (helper.box / "5.part").unlink(missing_ok=True)
    helper.run(rest=5, now=lambda: next(clock), sleep=sleep)
    assert helper.listener.warm is warm


def test_ears_that_do_not_load_do_not_stop_it(helper):
    """It used to die here, and the panel said "Thinking" for ever."""
    def broken():
        raise ImportError("dlopen failed")
    helper.listener.warm_up = broken
    (helper.box / "5.part").write_bytes(b"")
    clock = iter(range(1000))

    def sleep(_):
        if (helper.box / "5.part").exists():
            (helper.box / "5.part").unlink()
            (helper.box / "6.txt").write_text("what are my dues", "utf-8")
    helper.run(rest=5, now=lambda: next(clock), sleep=sleep)
    assert answer(helper, "6")["text"]


def test_it_chooses_between_the_guesses_of_the_phone(helper):
    (helper.box / "6.txt").write_text("ad by milk to morrow\nadd buy milk tomorrow", "utf-8")
    helper.work()
    came = answer(helper, "6")
    assert came["text"].startswith("Added Buy milk") and came["heard"] == "add buy milk tomorrow"


def test_what_was_heard_is_shown(helper):
    assert speak(helper, "what are my dues")["heard"] == "what are my dues"


def test_a_question_is_taken_so_that_the_app_does_not_answer_it_too(helper):
    """The panel takes a file back when nobody came for it, and hands it to the app. Only one of them can have it."""
    seen, plain = [], helper.talk.hear

    def hear(words, answer):
        seen.append(sorted(f.name for f in helper.box.iterdir()))
        plain(words, answer)
    helper.talk.hear = hear
    (helper.box / "6.txt").write_text("add buy milk tomorrow", "utf-8"), (helper.box / "7.text.app").write_text("add buy eggs tomorrow", "utf-8")
    helper.work()
    assert seen == [["6.sure", "7.text.app"]] and [x.title for x in helper.store.tasks()] == ["Buy milk"]


def test_it_takes_the_sound_while_its_ears_are_still_loading(helper):
    """That takes some seconds on a phone, and the panel must not think meanwhile that nobody is there."""
    loaded, warm, seen = threading.Event(), [], []

    def write_down(samples):
        seen.append((warm[:], sorted(f.name for f in helper.box.iterdir())))
        loaded.wait(3)
        return "add buy milk tomorrow"
    helper.listener.warm_up, helper.listener.write_down = lambda: warm.append(loaded.wait(3)), write_down
    (helper.box / "5.part").write_bytes(b"")
    clock = iter(range(1000))

    def sleep(_):
        if (helper.box / "5.part").exists():
            np.zeros(16000, "<i2").tofile(helper.box / "5.part")
            (helper.box / "5.part").rename(helper.box / "5.pcm")
            threading.Timer(.2, loaded.set).start()
    helper.run(rest=5, now=lambda: next(clock), sleep=sleep)
    assert seen == [([], ["5.now"])] and answer(helper, "5")["text"].startswith("Added Buy milk")


@pytest.mark.parametrize("while_", ["hearing", "thinking"])
def test_it_shows_that_it_is_alive_while_it_works(helper, while_):
    """It touches the file again and again. When that stops, the panel knows that Android has stopped the helper."""
    seen, plain = set(), helper.talk.hear

    def look(name):
        for _ in range(30):
            seen.add((helper.box / name).stat().st_mtime_ns)
            time.sleep(.01)

    def write_down(samples):
        if while_ == "hearing":
            look("5.now")
        return "add buy milk tomorrow"

    def hear(words, answer):
        if while_ == "thinking":
            look("5.sure")
        plain(words, answer)
    helper.listener.write_down, helper.talk.hear, helper.sign = write_down, hear, .02
    np.zeros(16000, "<i2").tofile(helper.box / "5.pcm")
    clock = iter(range(1000))
    helper.run(rest=5, now=lambda: next(clock), sleep=lambda _: None)
    assert len(seen) > 4


def test_what_the_app_took_back_is_not_done_twice(helper):
    """Android can stop the helper for a while, and let it go on when the app has answered already."""
    def write_down(samples):
        (helper.box / "5.now").rename(helper.box / "5.sound.app")
        return "add buy milk tomorrow"
    helper.listener.write_down = write_down
    np.zeros(16000, "<i2").tofile(helper.box / "5.pcm")
    helper.work()
    assert not helper.store.tasks() and [f.name for f in helper.box.iterdir()] == ["5.sound.app"]


def test_the_language_to_listen_for_can_be_changed_there(helper, tmp_path):
    (tmp_path / "widget.json").write_text(json.dumps({"ready": True, "ears": "en"}), "utf-8")
    (helper.box / "8.ears").write_text("bn", "utf-8")
    helper.work()
    assert helper.store.get("ear_language") == "bn" and not list(helper.box.iterdir())
    assert json.loads((tmp_path / "widget.json").read_text("utf-8")) == {"ready": True, "ears": "bn"}


def test_the_online_ai_listens_to_the_recording(helper):
    helper.store.set("service", "gemini"), helper.store.set("key_gemini", "k"), helper.store.set("smart", True)
    helper.talk._connect = lambda service: Line(says("Hello."))
    speak(helper, "hello there")
    assert helper.listener.online == helper.talk.write_down
    helper.store.set("smart", False)
    speak(helper, "what are my dues")
    assert helper.listener.online is None


def test_finishes_the_reminder_sounds_before_it_goes(helper, tmp_path):
    from taskmanager.phone import in_background
    helper.alarms._work = in_background
    helper.store.add_task("ওষুধ খাওয়া", day=helper.clock().date() + timedelta(days=1), now=helper.clock())
    speak(helper, "what are my dues")
    clock = iter(range(1000))
    helper.run(rest=5, now=lambda: next(clock), sleep=lambda _: None)
    items = json.loads((tmp_path / "reminders.json").read_text("utf-8"))["items"]
    assert items and all("wav" in p for i in items for p in i["parts"] if p["lang"] == "bn")


def test_stays_while_someone_is_talking(helper):
    (helper.box / "5.part").write_bytes(b"")
    clock = iter(range(1000))
    slept = []

    def sleep(_):
        slept.append(1)
        if len(slept) == 100:
            (helper.box / "5.part").unlink()
    helper.run(rest=30, now=lambda: next(clock), sleep=sleep)
    assert 125 <= len(slept) <= 131


def test_leftovers_from_a_crash_are_cleared(helper):
    for name in ("1.part", "2.pcm", "3.json"):
        (helper.box / name).write_bytes(b"")
        os.utime(helper.box / name, (1, 1))
    clock = iter(range(1000))
    helper.run(rest=5, now=lambda: next(clock), sleep=lambda _: None)
    assert not list(helper.box.iterdir())


def test_follows_whoever_is_signed_in(helper, tmp_path):
    speak(helper, "Add call mum today at 5 PM")
    accounts = Accounts(tmp_path)  # the app, which runs beside it
    accounts.create("a@example.com", "secret1")
    speak(helper, "Add from A today at 5 PM")
    accounts.create("b@example.com", "secret1")
    speak(helper, "Add from B")
    came = speak(helper, "Tomorrow")
    assert "tomorrow" in came["text"].lower(), "the question before it is still open"
    titles = {}
    for who in accounts.emails:
        accounts.sign_in(who, "secret1")
        store = Store(accounts.database)
        titles[who[0]] = [x.title for x in store.tasks()]
        store.close()
    assert titles == {"a": ["Call mum", "From A"], "b": ["From B"]}


def test_an_open_question_is_not_asked_to_someone_else(helper, tmp_path):
    accounts = Accounts(tmp_path)
    accounts.create("a@example.com", "secret1")
    assert speak(helper, "Add call mum")["waiting"]
    accounts.create("b@example.com", "secret1")
    assert "Call mum" not in speak(helper, "Tomorrow")["text"]


def test_learns_like_the_app(helper):
    speak(helper, "add buy milk tomorrow in personal")
    assert "to Personal" in speak(helper, "add buy eggs tomorrow")["text"]


def test_talks_with_the_language_model_and_shows_its_words_as_they_come(tmp_path, now):
    from test_talker import Pretend
    from taskmanager.talker import Talker
    shown = []

    class Watched(Helper):
        def _put(self, name, what, where=None):
            super()._put(name, what, where)
            if name.endswith(".sofar"):
                shown.append((self.box / name).read_text("utf-8"))
    h = Watched(tmp_path, Ears(), Sounds(tmp_path / "spoken", Voice()), clock=lambda: now, talker=Talker(lambda: Pretend("Oh no. Why is that?", "I see."), tmp_path / "talker"))
    came = speak(h, "my boss shouted at me")
    assert came["text"] == "Oh no. Why is that?" and came["waiting"] and shown[-1] == came["text"] and len(shown) > 3
    assert not list(h.box.glob("*.sofar"))
    assert not speak(h, "he was in a bad mood", "101")["waiting"]
    h.close()
