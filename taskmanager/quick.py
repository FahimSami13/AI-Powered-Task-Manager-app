"""The helper behind the microphone on the home screen. It answers while the app stays closed.

MicActivity.java puts what it recorded in the folder "quick" as 12.pcm, or a tapped answer as 12.txt.
12.txt can also hold what the phone's own speech service heard, one guess on each line.
This reads it, does the job with the same assistant as the app, and puts the answer beside it as 12.json.
The spoken answer follows sentence by sentence as 12-0.json, 12-1.json and so on. While a long answer is being
found, 12.sofar has its first words.
Android starts it when the microphone is tapped. It goes away by itself after a while.

When nobody takes a file for some seconds, the panel hands it to the app instead. So the first thing to do with
a file is to give it another name: whoever does that has it. While the words are being found out it is 12.now, and
while the job is being done 12.sure. The file is touched every second. Without that sign the panel knows that Android
has stopped the helper: it then takes 12.now back for the app, and 12.sure not, so that nothing is done twice.
"""

import json
import os
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path

from . import lang
from .accounts import Accounts
from .ai import Brain
from .assistant import Assistant, Reply
from .conversation import Conversation
from .device import Device
from .lang import t
from .phone import CANNOT_OPEN, sentences
from .services import connect as to_service
from .store import Store
from .voice.listener import NoEars, read_sound

REST = 90        # seconds without work before it goes away
LEFTOVER = 120   # seconds after which a file was forgotten by a crash
SIGN = 1         # seconds between two signs of life


class Helper:
    def __init__(self, folder, listener, sounds, alarms=None, device=None, clock=datetime.now, connect=to_service, talker=None):
        folder = self._folder = Path(folder)
        self.box = folder / "quick"
        self.box.mkdir(parents=True, exist_ok=True)
        self.listener, self.sounds, self.alarms, self.clock = listener, sounds, alarms, clock
        self.sign, self._doing, self._talker = SIGN, None, talker
        self._accounts, self.device, self._connect, self._file, self.store = Accounts(folder), device or Device(), connect, None, None
        self._meet()

    def _meet(self):
        """Work for whoever is signed in now. The app may have changed that a moment ago."""
        self._accounts.load()
        if self._accounts.database == self._file:
            return
        if self.store:
            self.store.close()
        self._file = self._accounts.database
        self.store = Store(self._file)

        def now_please(job):  # one thing at a time is fine here
            job()

        self.talk = Conversation(self.store, Assistant(self.store, self.clock, self.device),
                                 Brain(self.store, self.clock, self.device), connect=self._connect, work=now_please, back=now_please, talker=self._talker)
        self.talk.partly = self._so_far

    def _so_far(self, words):
        """Show the beginning of a long answer already."""
        if self._doing:
            self._put(self._doing.stem + ".sofar", words)

    def close(self):
        self.store.close()

    def run(self, rest=REST, now=time.monotonic, sleep=time.sleep):
        for file in self.box.iterdir():
            if time.time() - file.stat().st_mtime > LEFTOVER:
                file.unlink(missing_ok=True)
        gone = threading.Event()
        threading.Thread(target=self._show_life, args=(gone,), daemon=True).start()
        last, warm, steps = now(), False, self.talk.offline.warm_up()
        while now() - last < rest:
            if self.work():
                last = now()
            elif any(self.box.glob("*.part")):  # someone is talking right now
                last = now()
                if not warm and self.talk.ears != "online":
                    warm = True  # beside the other work: it takes some seconds, and the sound may come before that
                    threading.Thread(target=self._warm_up, daemon=True).start()
            if steps:  # somebody has just tapped the microphone, so words will come soon
                steps.pop(0)()
            sleep(.05)
        gone.set()
        if self.alarms:
            self.alarms.wait()

    def _show_life(self, gone):
        while not gone.wait(self.sign):
            file = self._doing
            if file:
                try:
                    os.utime(file)
                except FileNotFoundError:  # finished just now
                    pass

    def _warm_up(self):
        try:
            self.listener.warm_up()
        except Exception:  # with words to work on, it can go on without ears
            traceback.print_exc()

    def _hear(self, file, kind):
        """The words of a file."""
        self.listener.hints = hints = self.talk.offline.hints()
        if kind == ".pcm":
            self.listener.online = self.talk.write_down if self.talk.ears == "online" else None
            return self.listener.write_down(read_sound(file))
        guesses = file.read_text("utf-8").split("\n")
        return hints.choose(guesses) if len(guesses) > 1 else guesses[0]

    def _listen_for(self, language):
        """The other language was tapped on the panel. The panel reads widget.json the next time it opens."""
        self.store.set("ear_language", language)
        setup = self._folder / "widget.json"
        if setup.exists():
            self._put("widget.json", {**json.loads(setup.read_text("utf-8")), "ears": language}, setup)

    def work(self):
        """Answer everything that is waiting. True if there was something."""
        files = sorted(f for f in self.box.iterdir() if f.suffix in (".pcm", ".txt", ".ears"))
        for old in self.box.glob("*-*.json") if files else ():  # of an answer that nobody listened to until the end
            old.unlink(missing_ok=True)
        if files:
            self._meet()
        for file in files:
            lang.use(self.store.get("language"))
            kind, mine, sure = file.suffix, file.with_suffix(".now"), file.with_suffix(".sure")
            if not self._take(file, mine):
                continue
            words = ""
            try:
                if kind == ".ears":
                    self._listen_for(mine.read_text("utf-8"))
                    continue
                words = self._hear(mine, kind)
                if not self._take(mine, sure):
                    continue
                came = []
                self.talk.hear(words, came.append)
                reply = came[0]
            except NoEars as problem:
                reply = Reply(str(problem))
            except Exception:  # the person must get an answer, whatever went wrong
                traceback.print_exc()
                reply = Reply(t("That didn't work. Please try again."))
            finally:
                self._doing = None
                mine.unlink(missing_ok=True), sure.unlink(missing_ok=True), file.with_suffix(".sofar").unlink(missing_ok=True)
            self._answer(file.stem, reply, words)
            if self.alarms:
                self.alarms.update(self.store, self.clock())
        return bool(files)

    def _take(self, file, name):
        """False if the app has it."""
        try:
            file.rename(name)
        except FileNotFoundError:
            return False
        self._doing = name
        return True

    def _answer(self, name, reply, words):
        if reply.open and not self.device.can_open():
            with lang.talking(lang.of(reply.text)):
                told = reply.text if reply.open.startswith("projects") else ""  # what is in it can be heard all the same
                reply = Reply(f"{told} {t(CANNOT_OPEN)}".strip())
        said = reply.text if self.store.get("speak") else ""
        self._put(f"{name}.json", {"text": reply.text, "heard": words, "waiting": self.talk.is_waiting or reply.asks, "open": reply.open,
                                   "choices": list(reply.choices),
                                   "pieces": len(sentences(said))})
        for n, parts in enumerate(self.sounds.one_by_one(said)):
            if any(f.suffix not in (".json", ".app") for f in self.box.iterdir()):
                break  # the person is already saying the next thing
            self._put(f"{name}-{n}.json", parts)

    def _put(self, name, what, where=None):
        new = self.box / f"{name}.new"  # so that nobody reads half a file
        new.write_text(what if isinstance(what, str) else json.dumps(what, ensure_ascii=False), "utf-8")
        new.replace(where or self.box / name)


def main():
    from .phone import Alarms, Android, PhoneDevice, Sounds
    from .talker import on_this_phone
    from .voice.listener import Listener
    from .voice.packs import MODEL, brain_in
    from .voice.speaker import BanglaVoice
    android = Android()
    sounds = Sounds(android.files / "spoken", BanglaVoice(android.files / "voice" / "speaks-bangla"))
    alarms = Alarms(android.files, sounds, android.set_alarms)
    helper = Helper(android.files, Listener(android.files / "voice"), sounds, alarms, PhoneDevice(android),
                    talker=on_this_phone(android.libraries, brain_in(android.files) / MODEL, android.files / "talker"))
    helper.run()
    helper.close()
