"""The app on an Android phone: its microphone, voice, alarms, contacts, calendar and other apps.

The work that only Java can do is in android/src. This file connects it to the rest of the app.
"""

import hashlib
import json
import os
import queue
import re
import threading
import time
import wave
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .device import Device
from . import about, lang
from .lang import t
from .reminders import spoken_text, upcoming
from .talker import on_this_phone, strong_enough
from .voice.later import np
from .voice.listener import NO_ANSWER, NO_EARS, Listener, read_sound
from .voice.packs import BRAIN, MODEL, brain_in, megabytes, missing
from .voice.speaker import BanglaVoice, by_language, speakable

PACKAGE = "app.mytasks.taskmanager"
CANNOT_OPEN = "Android doesn't let me open anything while the app is closed. Allow “Show over other apps” under Hey Bolt in the settings of this app."
NO_BANGLA = "I have something to tell you in Bangla, but this phone has no Bangla voice yet. Please look at the screen."


class Android:
    """The Java classes. Make it on the main thread, because Android finds them only from there."""

    def __init__(self):
        from jnius import autoclass
        self._phone, self._speech, self._reminders, self.Recorder = (
            autoclass(f"{PACKAGE}.{name}") for name in ("Phone", "Speech", "Reminders", "Recorder"))
        self._widget, self._ears = autoclass(f"{PACKAGE}.MicWidget"), autoclass(f"{PACKAGE}.Ears")
        self._wake = autoclass(f"{PACKAGE}.WakeService")
        self._screen = autoclass("org.kivy.android.PythonActivity").mActivity  # None in the helper
        self.in_app = self._screen is not None
        self._context = self._screen or autoclass("org.kivy.android.PythonService").mService
        self.files = Path(self._context.getFilesDir().getAbsolutePath())
        self.libraries = Path(self._context.getApplicationInfo().nativeLibraryDir)

    def may(self, name):
        return self._context.checkSelfPermission(f"android.permission.{name}") == 0

    def ask(self, names, then=None):
        """Show Android's own question. then(True or False) is called with the answer."""
        from android.permissions import request_permissions
        request_permissions([f"android.permission.{name}" for name in names],
                            (lambda _, given: then(all(given))) if then else None)

    def speech(self):
        return self._speech(self._context, False)

    def can_hear(self):
        """Does this phone have a speech service of its own?"""
        return self._ears.possible(self._context)

    def is_online(self):
        return self._ears.online(self._context)

    def Ears(self, language, names, patience):
        return self._ears(self._context, language, names, patience)

    def set_alarms(self):
        self._reminders.schedule(self._context)

    def phone(self, what, *details):
        return getattr(self._phone, what)(self._context, *details)

    def add_widget(self):
        return self._widget.add(self._context)

    def follow_wake(self):
        """Start or stop listening for "Hey Bolt", as widget.json says. Android allows it only while the app is on the screen."""
        self._wake.follow(self._context)

    def on_screen_asked(self, go):
        """go(name, file) is called when a reminder or the home screen microphone wants a certain screen open.
        file: the name of what the microphone heard, when its helper could not answer. "" for nothing."""
        from android import activity

        def look(intent):
            name = intent.getStringExtra("screen") if intent else None
            if name:
                file = intent.getStringExtra("file") or ""
                intent.removeExtra("screen"), intent.removeExtra("file")
                go(name, file)

        activity.bind(on_new_intent=look)
        look(self._screen.getIntent())


# ---------------------------------------------------------------- speaking

def sentences(text):
    """Cut after each Bangla sentence. English is spoken by the phone itself, so it has no wait to save."""
    return [s for s in re.split(r"(?<=[।?!])\s+|\n+", text) if s.strip()]


class Sounds:
    """Cuts sentences into parts for Speech.java, with the Bangla ones already spoken into sound files."""

    def __init__(self, folder, voice):
        self.folder, self.voice = Path(folder), voice
        self._free, self._busy, self._answers = threading.Condition(), False, 0  # _answers: how many wait to be spoken

    @contextmanager
    def _turn(self, later):
        """One sound at a time, and an answer goes before the reminders for tomorrow."""
        with self._free:
            self._answers += not later
            self._free.wait_for(lambda: not self._busy and not (later and self._answers))
            self._answers -= not later
            self._busy = True
        try:
            yield
        finally:
            with self._free:
                self._busy = False
                self._free.notify_all()

    def parts(self, text, make=True, later=False):
        """make=False uses only the sound files that are there already, which takes no time. later: nobody waits for it."""
        parts, told = [], False
        for language, words in [piece for line in text.split("\n") for piece in by_language(line)]:
            part = {"lang": language, "text": words}
            if language == "bn":
                sound = self._sound(words, make, later)
                if sound:
                    part["wav"] = str(sound)
                elif not told:  # said only if the phone has no Bangla voice of its own either
                    part["else"], told = NO_BANGLA, True
            parts.append(part)
        return parts

    def one_by_one(self, text):
        """The parts of each sentence as soon as its sound is ready, so nobody waits for the last one."""
        told = False
        for sentence in sentences(text):
            parts = self.parts(sentence)
            for part in parts:
                if "else" in part:
                    if told:
                        del part["else"]
                    told = True
            yield parts

    def _sound(self, words, make, later):
        file = self.folder / (hashlib.sha256(words.encode("utf-8")).hexdigest()[:24] + ".wav")
        if file.exists():
            file.touch()
            return file
        if not make or not self.voice.ready or not speakable(words):
            return None
        try:
            with self._turn(later):
                samples, rate = self.voice.sound(words)
            self.folder.mkdir(parents=True, exist_ok=True)
            new = file.with_suffix(f".{threading.get_ident()}")
            with wave.open(str(new), "wb") as out:
                out.setnchannels(1), out.setsampwidth(2), out.setframerate(rate)
                out.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
            new.replace(file)
            return file
        except Exception as problem:  # the phone's own voice will read it instead
            print("The Bangla voice did not work:", problem)

    def keep_only(self, files):
        """Throw away sounds that no reminder needs any more. New ones stay, they may be playing right now."""
        for old in self.folder.glob("*.wav") if self.folder.exists() else ():
            if str(old) not in files and time.time() - old.stat().st_mtime > 3600:
                old.unlink(missing_ok=True)


class PhoneSpeaker:
    """The same as voice.speaker.Speaker, but with the phone's voices."""

    problem = None

    def __init__(self, android, sounds):
        self.bangla, self._sounds = sounds.voice, sounds
        self._speech = android.speech()
        self._waiting, self._pending, self._turn = queue.Queue(), 0, 0
        threading.Thread(target=self._work, daemon=True).start()

    @property
    def speaking(self):
        return self._pending > 0 or bool(self._speech.isSpeaking())

    def say(self, text):
        if text:
            self._pending += 1
            self._waiting.put((self._turn, text))

    def stop(self):
        self._turn += 1
        self._speech.stop()

    def close(self):
        self._turn += 1
        self._waiting.put(None)
        self._speech.close()

    def _work(self):
        while (job := self._waiting.get()) is not None:
            turn, text = job
            if turn == self._turn:
                for parts in self._sounds.one_by_one(text):  # each can take a second
                    if turn != self._turn:
                        break
                    self._speech.say(json.dumps(parts))
            self._pending -= 1


# ---------------------------------------------------------------- listening

class PhoneListener(Listener):
    """The same as voice.listener.Listener, but with the phone's microphone."""

    def __init__(self, folder, android):
        super().__init__(folder)
        self._android, self._file = android, Path(folder) / "heard.pcm"

    def listen(self, on_level, on_text, on_problem):
        def answered(yes):
            if yes:
                if asked:
                    self._android.follow_wake()
                super(PhoneListener, self).listen(on_level, on_text, on_problem)
            else:
                on_problem(t("please allow the microphone for this app in the phone's settings."))

        asked = not self._android.may("RECORD_AUDIO")
        if not asked:
            answered(True)
        else:
            self._android.ask(["RECORD_AUDIO"], answered)

    def _listen(self, on_level, on_text, on_problem):
        words, is_online = None, self._android.is_online()
        if self.live and not self.online and self._android.can_hear() and (is_online or not self.has_files):
            for again in (False, True):
                try:
                    if again:
                        self.on_part(t("Please say that once more.") if self._ask_again else "")
                    words = self._live(on_level)
                except Exception as problem:  # whatever is wrong with it, the app can still listen itself
                    print("The phone's speech service did not work:", problem)
                if words is not None or self.has_files or not is_online or self._stop.is_set():
                    break  # else once more: it may only have been the line, or it was still waking up
        if words is None and not self.online and not self.has_files:
            self._done(on_problem, t(NO_ANSWER if self.live and is_online else NO_EARS))
        elif words is None:
            super()._listen(on_level, on_text, on_problem)
        else:
            self._done(on_text, words)

    def _live(self, on_level):
        """What was said, written down by the phone's own speech service while the person talks. None if it can't."""
        for again in (False, True):
            ears = self._android.Ears(self.live, "\n".join(self.hints.listen_for(self.live)), round(1000 * self.patience))
            ears.start()
            shown, stopped = None, False
            while not ears.finished:
                if self._then:
                    ears.cancel()
                    return ""
                if self._stop.is_set() and not stopped:
                    ears.finish()
                    stopped = True
                now = ears.words if ears.ready else None
                if now != shown and now is not None:
                    self.on_part(now)
                    shown = now
                on_level(ears.level)
                time.sleep(.05)
            if ears.failed:
                break
            words, spoken = self.hints.choose(ears.guesses.split("\n")), ears.spoken
            if again or stopped or spoken not in ("en", "bn") or spoken == self.live or words and self.hints.makes_sense(words):
                return words
            self.live = spoken
            self.on_language(spoken)
            self.on_part(t("That was Bangla. Please say it once more.") if spoken == "bn" else t("That was English. Please say it once more."))
        self._ask_again = ears.began
        return None

    _ask_again = False

    def _record(self, on_level):
        self.on_part(t("Please say that once more.") if self._ask_again else "")
        self._ask_again = False
        self._file.parent.mkdir(parents=True, exist_ok=True)
        recorder = self._android.Recorder(str(self._file), round(1000 * self.patience))
        recorder.start()
        while not recorder.finished:
            if self._stop.is_set():
                recorder.finish()
            on_level(recorder.level)
            time.sleep(.05)
        try:
            if recorder.problem:
                raise OSError(recorder.problem)
            return read_sound(self._file) if recorder.heard else None
        finally:
            self._file.unlink(missing_ok=True)


# ---------------------------------------------------------------- reminders when the app is closed

def in_background(job):
    """The screen and the assistant go first."""
    def gently():
        os.setpriority(os.PRIO_PROCESS, 0, 10)  # for this thread only, and the ones it starts
        job()

    thread = threading.Thread(target=gently, daemon=True)
    thread.start()
    return thread


JUST_NOW = timedelta(minutes=2)  # a change in this time does not take away what the phone is just about to say


class Alarms:
    """Writes every coming reminder down for Reminders.java, which wakes the phone and says it."""

    def __init__(self, folder, sounds, set_alarms, work=in_background):
        self._file, self._sounds, self._set, self._work = Path(folder) / "reminders.json", sounds, set_alarms, work
        self._last, self._text, self._thread, self._one_at_a_time, self._of = None, None, None, threading.Lock(), None
        self._making, self._deciding = False, threading.Lock()

    def update(self, store, now):
        """Call after every change."""
        of = store, store.version(), now.date()
        if of == self._of:
            return
        self._of = of
        what = bool(store.get("speak")), [self._item(r) for r in upcoming(store, now, just=JUST_NOW)]
        if what == self._last:
            return
        self._last = what
        self._write(what, make=False)  # first the alarms, so nothing is missed. The sounds can take a while
        with self._deciding:
            start, self._making = not self._making, True
        if start:
            self._thread = self._work(self._make)

    def _make(self):
        """The sounds for the newest reminders, also when they change meanwhile."""
        try:
            while True:
                what = self._last
                self._write(what, make=True)
                with self._deciding:
                    if what is self._last:
                        self._making = False
                        return
        except Exception:
            self._making = False  # the next change tries again
            raise

    def wait(self):
        """Until the sounds are ready too."""
        if self._thread:
            self._thread.join()

    @staticmethod
    def _item(r):
        item = {"at": f"{r.at:%Y-%m-%dT%H:%M}", "until": f"{r.until:%Y-%m-%dT%H:%M}", "text": spoken_text(r, r.at)}
        if r.kind == "hour":  # "in 1 hour" is wrong if the phone was off and says it later
            item["late"] = spoken_text(r, r.at, late=True)
        return item

    def _write(self, what, make):
        done, items = {}, []

        def said(text):
            if text not in done:
                done[text] = self._sounds.parts(text, make, later=True)
            return {"text": text, "parts": done[text]}

        for item in what[1]:
            if what is not self._last:
                return  # something changed meanwhile, and that is being written instead
            items.append({**item, **said(item["text"]), **({"late": said(item["late"])} if "late" in item else {})})
        text = json.dumps({"speak": what[0], "items": items}, ensure_ascii=False)
        with self._one_at_a_time:
            if what is not self._last:
                return
            if text != self._text:
                new = self._file.with_suffix(f".{os.getpid()}")  # the app and the helper can both be writing
                new.write_text(text, "utf-8")
                new.replace(self._file)
                self._text = text
                self._set()
        if make:
            self._sounds.keep_only({p["wav"] for parts in done.values() for p in parts if "wav" in p})


# ---------------------------------------------------------------- contacts, calendar, other apps

def _midnight(day):
    return datetime(day.year, day.month, day.day)


def _ms(moment):
    return int(moment.timestamp() * 1000)


class PhoneDevice(Device):
    can = {"google", "maps", "contacts", "call", "message", "calendar", "apps"}

    def __init__(self, android):
        self._android = android

    def _need(self, *names):
        """Make sure the person has allowed this. If not, ask, and stop here for now."""
        if self._android.may(names[0]):
            return
        if not self._android.in_app:
            raise PermissionError(t("Please open the app and ask me there, so the phone can ask your permission."))
        self._android.ask(names)
        raise PermissionError(t("Please allow it on the screen, then ask me again."))

    def _done(self, worked):
        if not worked:
            raise OSError(t("No app on this phone can do that."))

    def can_open(self):
        """After "Hey Bolt" there may be no window of ours. Android then ignores what we open, without a word."""
        return self._android.in_app or bool(self._android.phone("mayOpen"))

    def _need_window(self):
        if not self.can_open():
            raise PermissionError(t(CANNOT_OPEN))

    def show(self, page):
        self._need_window()
        self._done(self._android.phone("web", page))

    def contacts(self, name):
        self._need("READ_CONTACTS", "CALL_PHONE")
        return list(dict.fromkeys((n, number) for n, number in json.loads(self._android.phone("contacts", name))))

    def call(self, number):
        self._need_window()
        self._android.phone("call", number)

    def message(self, number, text, app):
        self._need_window()
        self._done(self._android.phone("message", number, text, app))

    def events(self, first, last):
        self._need("READ_CALENDAR", "WRITE_CALENDAR")
        start, end = _midnight(first), _midnight(last) + timedelta(days=1)
        found = []
        for title, begins, ends, whole_day in json.loads(self._android.phone("events", _ms(start), _ms(end) - 1)):
            title = title or t("Untitled event")
            if whole_day:  # these are kept in world time, and end at the next midnight
                a, b = (datetime.fromtimestamp(m / 1000, timezone.utc).date() for m in (begins, ends - 1))
                if a <= last and b >= first:
                    found.append((title, a, b))
            else:
                found.append((title, datetime.fromtimestamp(begins / 1000), datetime.fromtimestamp(ends / 1000)))
        return found

    def add_event(self, title, start, end):
        self._need("WRITE_CALENDAR", "READ_CALENDAR")
        if not self._android.phone("addEvent", title, _ms(start), _ms(end)):
            raise OSError(t("There is no calendar on this phone to write in."))

    def open_app(self, name):
        self._need_window()
        return self._android.phone("openApp", name)


# ---------------------------------------------------------------- the microphone on the home screen

class Phone:
    """Everything the app uses on a phone in place of its computer parts."""

    def __init__(self, folder, android=None):
        self._android, self._folder = android or Android(), Path(folder)
        sounds = Sounds(self._folder / "spoken", BanglaVoice(self._folder / "voice" / "speaks-bangla"))
        self.device = PhoneDevice(self._android)
        self.listener = PhoneListener(self._folder / "voice", self._android)
        self.can_hear = bool(self._android.can_hear())
        self.speaker = PhoneSpeaker(self._android, sounds)
        self.alarms = Alarms(self._folder, sounds, self._android.set_alarms)
        self.add_widget = self._android.add_widget
        self.talker = None
        self.find_brain()
        self.often = Sounds(self._folder / "often", sounds.voice)  # what is said again and again, so nobody clears it away
        self._setup, self._said, self._saving = None, None, threading.Lock()

    def is_online(self):
        return self._android.is_online()

    def missing_voice_packs(self):
        """{folder: pack} still to download, for listening and for speaking Bangla."""
        return missing({**self.listener.packs, **self.often.voice.packs})

    def find_brain(self):
        """The language model is fetched only when somebody asks for it. True if it is there now and was not before."""
        if self.talker:
            return False
        self.talker = on_this_phone(self._android.libraries, brain_in(self._android.files) / MODEL, self._android.files / "talker")
        return bool(self.talker)

    def missing_brain(self):
        """{folder: pack} still to download, for talking about anything. Nothing on a phone that is too weak for it."""
        return missing({brain_in(self._android.files): BRAIN}) if strong_enough() else {}

    def ask_first(self, then=lambda: None):
        """Without the first permission, Android 13 and newer hide every reminder. Bolt needs the second to hear its name.
        then() is called after the answer."""
        def answered(_):
            self.follow_wake()
            then()

        names = ["POST_NOTIFICATIONS", "RECORD_AUDIO"]
        if all(self._android.may(name) for name in names):
            then()
        else:
            self._android.ask(names, answered)

    # ------------------------------------------------ "Hey Bolt"

    def follow_wake(self):
        """Call when the app comes to the screen: Android may have stopped the ear for "Hey Bolt", and only now it can start."""
        self._android.follow_wake()

    def missing_for_wake(self):
        """What Android still has to allow, so that "Hey Bolt" works well."""
        needed = {"microphone": self._android.may("RECORD_AUDIO"), "show": self._android.phone("mayShow"), "awake": self._android.phone("staysAwake")}
        return [name for name, given in needed.items() if not given]

    def allow_for_wake(self, what):
        """Open the place where the person can allow it. "start": the list of apps that may start by themselves, on phones that have one."""
        if what == "microphone":
            self._android.ask(["RECORD_AUDIO"], lambda _: self.follow_wake())
        else:
            self._android.phone({"show": "allowShow", "awake": "allowAwake", "start": "allowStart"}[what])

    def is_free(self):
        """Is there internet that is not paid by the megabyte, such as Wi-Fi?"""
        return bool(self._android.phone("isFree"))

    def is_quiet(self):
        """Is the phone on silent? Then the app only speaks when it is spoken to."""
        return bool(self._android.phone("isQuiet"))

    def on_screen_asked(self, go):
        """go(name, heard) is called when a reminder or the home screen microphone wants a certain screen open. heard: what
        that microphone heard but could not get answered, as a list of guesses or as sound. None for nothing."""
        self._android.on_screen_asked(lambda name, file="": go(name, self._take(file)))

    def _take(self, file):
        file = self._folder / "quick" / Path(file).name if file else None
        if not file or not file.is_file():
            return None
        try:
            return read_sound(file) if file.name.endswith(".sound.app") else file.read_text("utf-8").split("\n")
        finally:
            file.unlink()

    def update(self, store, now, colors, ears="", names=()):
        """Call after every change: the alarms and the home screen microphone follow the app.
        ears: the language the phone's speech service listens for, "" to let the app listen. names: words to expect."""
        self.alarms.update(store, now)
        setup = {**widget_setup(self.listener.ready, colors, ears, names), "own": self.listener.has_files,
                 "get_ears": t("Get Bolt's ears ({n} MB)", n=megabytes(self.missing_voice_packs().values())),
                 "patience": store.get("patience"), "wake": store.get("wake"), "wake_locked": store.get("wake_locked")}
        setup["aloud"] = {name: self.often.parts(setup[name], make=False) for name in ALOUD}
        self._save(setup)
        words = [setup[name] for name in ALOUD]
        if self.often.voice.ready and words != self._said and any("wav" not in p for parts in setup["aloud"].values() for p in parts if p["lang"] == "bn"):
            self._said = words
            in_background(lambda: self._say_often(words))

    def _save(self, setup):
        with self._saving:
            if setup == self._setup:
                return
            new = self._folder / "widget.new"
            new.write_text(json.dumps(setup, ensure_ascii=False), "utf-8")
            new.replace(self._folder / "widget.json")
            self._setup = setup
        self.follow_wake()

    def _say_often(self, words):
        """Bolt says these at once, so their sounds are made before."""
        aloud = {name: self.often.parts(text) for name, text in zip(ALOUD, words)}
        if words == [self._setup[name] for name in ALOUD]:  # else the language has changed meanwhile
            self._save({**self._setup, "aloud": aloud})


ALOUD = "yes", "trouble", "no_ears", "no_answer"  # what Bolt says by itself after "Hey Bolt"


def widget_setup(ready, colors, ears="", names=()):
    """What MicActivity.java needs to know: its words, and the app's colours."""
    def code(color):
        return "#FF" + "".join(f"{round(part * 255):02X}" for part in color[:3])

    return {"version": about.VERSION, "ready": ready, "listening": t("Listening…"), "thinking": t("Thinking…"),
            "not_ready": t("Open the app once and get the listening files. After that I can hear you here."),
            "open": t("Open the app"), "nothing_heard": t("I didn't hear anything. Tap the microphone and try again."),
            "no_microphone": t("Please allow the microphone for this app in the phone's settings."),
            "trouble": t("That didn't work. Please try again."), "no_ears": t(NO_EARS), "no_answer": t(NO_ANSWER),
            "still": t("Still thinking…"), "one_moment": t("One moment…"), "say_again": t("Please say that once more."),
            "said_bn": t("That was Bangla. Please say it once more."), "said_en": t("That was English. Please say it once more."),
            "yes": t("Yes?"), "wake_on": t("Say “Hey Bolt” when you need me."), "wake_off": t("Tap here so that I hear “Hey Bolt” again."),
            "wake_busy": t("Another app is using the microphone. I listen again when it is done."), "wake_back": t("I'm back. Say “Hey Bolt” when you need me."),
            "ears": ears, "names": "\n".join(names), "languages": lang.LANGUAGES,
            **{name: code(color) for name, color in colors.items()}}
