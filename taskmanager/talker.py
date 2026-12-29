"""A small language model that runs in the phone itself, so that the assistant can chat about anything without internet.

It only talks. What must be right (names, tasks, dates, sums) is answered by the rules in assistant.py, which hand over a
sentence only when it is just talk. When there is no model, or it fails, the answer of the rules stays.

The model is Google's Gemma 3 with one billion numbers, run by llama.cpp behind a small door of our own (android/talker).
Reading is what takes a phone the longest, and it never reads the same beginning twice. So every text starts with the same
instructions, which are also kept in a file, then what it should know about the person, and then the talk so far.
"""

import ctypes
import os
import random
import re
import sys
import threading
import time
import zlib
from pathlib import Path

from . import lang
from .lang import t
from .when import at_time, long_date

TOO_MUCH = -2        # what Engine.read says when a text is too long for its head
ROOM = 2048          # how many pieces of words it can have in its head
MOST, MANY = 110, 200          # and in one answer, or in one that is a story or explains something
SENTENCES, MANY_SENTENCES = 3, 5
MOST_LETTERS = 600   # of one thing that somebody says
PATIENCE = 25        # seconds for one answer
TO_THE_END = 90
WAIT_TO_START = 8    # seconds to open it. The very first time takes longer, and nobody waits for that
TOO_SLOW = 3         # answers in a row that took longer: this phone can't do it
_MANY_TURNS, _SOME_TURNS = 10, 4

_RULES = {
    "en": """Your name is Bolt. You are the voice assistant in the app "Task Manager" on my phone, and you chat with me like a warm, clever friend.
Answer in one or two short sentences of plain spoken words. No lists. Be kind and useful, and give a real answer or idea.
You have no internet, so you do not know news, weather or prices. If you are not sure of a fact, say so. You can't add or change my tasks in this chat.""",
    "bn": """আপনার নাম বোল্ট। আপনি আমার ফোনের "Task Manager" অ্যাপের সহকারী, আর একজন বন্ধুর মতো। আমার সাথে বাংলায় আন্তরিকভাবে গল্প করুন।
এক বা দুইটি ছোট, সহজ বাক্যে উত্তর দিন। সরাসরি উত্তর বা ভালো বুদ্ধি দিন, আমার কথাটা আবার বলবেন না। আমাকে "আপনি" বলুন।
ইন্টারনেট নেই, তাই খবর, আবহাওয়া বা দাম জানেন না। নিশ্চিত না হলে সেটা বলুন।"""}
_FIRST = {
    "en": [("I failed my driving test today", "Oh no, I'm sorry to hear that. Many people need a second try, so what part was hard for you?"),
           ("why does it rain", "Warm water rises from the sea and makes clouds. When the clouds get heavy, the water falls down as rain.")],
    "bn": [("বৃষ্টি কেন হয়", "সমুদ্রের পানি গরম হয়ে মেঘ হয়, আর মেঘ ভারী হলে বৃষ্টি হয়ে নামে।"),
           ("আমার আজ কিছুই ভালো লাগছে না", "শুনে খারাপ লাগল। কী হয়েছে, আমাকে বলবেন? চাইলে একটু হেঁটে আসুন, মন হালকা হবে।"),
           ("দুপুরে কী খাব", "গরম ভাত, ডাল আর মাছ ভাজা কেমন হয়? হালকা কিছু চাইলে খিচুড়ি খেতে পারেন।")]}
_KNOW = {"en": "This is good to know about me:\n{about}", "bn": "আমার সম্পর্কে জেনে রাখুন:\n{about}"}
_KNOWN = {"en": "Thank you, I'll keep it in mind.", "bn": "ধন্যবাদ, মনে রাখব।"}
_HEAT = {"en": .6, "bn": .4}
_END = re.compile(r"(?<![\s\n]\d)(?<!^\d)[.!?।…]+[\"'’”)]*(?=\s|$)")  # not after the number of a list
_LONG = re.compile(r"\b(?:story|stories|poem|song|explain|advice|tips?|ideas?|suggest|more|go on|continue|tell me about|how (?:do|can|to|should|does|did))\b|গল্প|কবিতা|বুঝিয়ে|পরামর্শ|উপদেশ|বুদ্ধি|আরও|আরো|তারপর|সম্পর্কে|কীভাবে|কিভাবে", re.I)


def _plain(words):
    """Without the marks of a list, and in one line."""
    words = re.sub(r"(?m)^\s*(?:\d\d?[.)]|-|[১-৯][.)])(?=\s|$)", " ", words)
    return " ".join(re.sub(r"(?<=[^\s.!?।…:;,])\s*\n\s*(?=\S)", ", ", words).split())


def _clean(words):
    return re.sub(r"[<>]+", " ", words)[:MOST_LETTERS].strip()


def _user(words):
    return f"<start_of_turn>user\n{_clean(words)}<end_of_turn>\n<start_of_turn>model\n"


def beginning(language):
    """The part that is always the same."""
    text = ""
    for n, (words, answer) in enumerate(_FIRST[language]):
        text += f"<start_of_turn>user\n{_RULES[language]}\n\n{words}<end_of_turn>\n<start_of_turn>model\n" if not n else _user(words)
        text += f"{answer}<end_of_turn>\n"
    return text


def _with(about, language):
    if not about:
        return beginning(language)
    return f"{beginning(language)}<start_of_turn>user\n{_KNOW[language].format(about=_clean(about))}<end_of_turn>\n<start_of_turn>model\n{_KNOWN[language]}<end_of_turn>\n"


def _lately(turns):
    """The newest turns. Old ones go a few at a time, because all of it has to be read again when the first one changes."""
    drop = max(0, len(turns) - _MANY_TURNS)
    step = _MANY_TURNS - _SOME_TURNS
    return turns[-(-drop // step) * step:]


def about_them(store, now, bangla):
    """What they told, what day it is, and what they have to do today."""
    with lang.talking("bn" if bangla else "en"):
        stop, name = t("."), store.get("call_me")
        part = (t("It is {day}, in the morning") if 4 <= now.hour < 12 else t("It is {day}, in the afternoon") if 12 <= now.hour < 17
                else t("It is {day}, in the evening") if 17 <= now.hour < 21 else t("It is {day}, at night"))
        facts = [t("My name is {name}", name=name)] if name else []
        facts += [words[:1].upper() + words[1:] for _, words in store.told()[-12:]]
        tasks = [f"{x.title} {at_time(x.time)}" if x.time else x.title for x in store.tasks(day=now.date())[:5]]
        lines = [part.format(day=long_date(now.date())), *facts,
                 t("I have to do this today: {items}", items=", ".join(tasks)) if tasks else t("I have nothing to do today")]
        for p in store.projects()[:4]:
            left = [x.title for x in store.tasks(project_id=p.id)[:4]]
            lines.append(t("My project {name} still needs: {items}", name=p.name, items=", ".join(left)) if left else t("My project {name} has no open tasks", name=p.name))
        return " ".join(line + stop for line in lines)


def _gently():
    """The screen goes first. Only for this thread, which ends when it has read, and those it starts."""
    if sys.platform in ("linux", "android") and threading.current_thread() is not threading.main_thread():
        os.setpriority(os.PRIO_PROCESS, 0, 10)


def whole_sentences(text):
    """The part of an unfinished answer that will not change any more, so that it can be spoken already."""
    ends = [m.end() for m in _END.finditer(text) if m.end() < len(text)]
    return text[:ends[-1]] if ends else ""


class Talker:
    """One mind to talk with. Only one thing at a time: who comes second waits."""

    def __init__(self, open_engine, cache):
        """open_engine() gives something like Engine, or an OSError."""
        self._open, self._cache, self._engine, self._busy = open_engine, Path(cache), None, threading.Lock()
        self._plan = threading.Lock()
        self._door = threading.Lock()  # whoever stops it must not find it half gone
        self._stopped, self._slow = False, 0
        self._knows = None  # the language of the beginning that it has in its head
        self._learning, self._since, self._fault = None, 0, None
        self.works = True  # until it turns out that it can't, or takes too long, on this phone

    @property
    def is_open(self):
        return self._engine is not None

    def _is_ready(self, language, wait):
        """Has it the beginning in its head? Opening it takes a second or two, but the very first time it has to read all of it."""
        with self._plan:
            if self._knows == language:
                return True
            if not self._learning or not self._learning.is_alive():
                self._learning, self._since, self._fault = threading.Thread(target=self._learn, args=(language,), daemon=True), time.monotonic(), None
                self._learning.start()
            learning = self._learning
        learning.join(None if wait is None else max(0, self._since + wait - time.monotonic()))
        if self._fault and not learning.is_alive():
            raise self._fault
        return self._knows == language

    def _learn(self, language):
        with self._busy:
            try:
                self._start(language)
            except Exception as fault:
                self._fault = fault

    def _start(self, language):
        """Open it, with the beginning in its head."""
        if not self.works:
            raise OSError("no talking any more")
        if not self._engine:
            try:
                engine = self._open()
            except Exception:
                self.works = False
                raise
            with self._door:
                self._engine = engine
        engine, self._knows = self._engine, None
        text = beginning(language)
        kept = self._cache / f"{language}-{zlib.crc32((text + getattr(engine, 'name', '')).encode()):08x}.kept"
        if not (kept.is_file() and engine.recall(kept)):
            if engine.read(text, 1, 0, 0, language == "bn") < 0:
                return  # the app goes away. What it has read is not lost if it comes back soon
            self._cache.mkdir(parents=True, exist_ok=True)
            for old in self._cache.glob(f"{language}-*"):
                old.unlink(missing_ok=True)
            new = kept.with_suffix(".new")
            if engine.keep(new):
                new.replace(kept)
        self._knows = language

    def _read(self, turns, about, limit, bangla):
        """Have it read all that was said. When that is too much, without the oldest turns."""
        language, turns = "bn" if bangla else "en", _lately(turns)
        while True:
            text = _with(about, language)
            for words, answer in turns:
                text += _user(words) + (f"{_clean(answer)}<end_of_turn>\n" if answer is not None else "")
            done = self._engine.read(text, limit, _HEAT[language], random.randrange(1 << 30), bangla)
            if done != TOO_MUCH or len(turns) < 2:
                return done >= 0
            turns = turns[len(turns) // 2:]

    def get_ready(self, turns, about, bangla):
        """Read all that can be read before the next question comes. Call it in a thread of its own."""
        _gently()
        self._stopped = False
        if self._is_ready("bn" if bangla else "en", None):
            with self._busy:
                self._read(turns, about, 1, bangla)

    def answer(self, turns, about, bangla, partly=None):
        """turns: [(what they said, what was answered)], the last one still without an answer. partly(words) shows what there is so far."""
        self._stopped = False
        if not self._is_ready("bn" if bangla else "en", WAIT_TO_START) or self._stopped:
            return ""
        began, enough = time.monotonic(), threading.Timer(PATIENCE, self.stop)
        enough.daemon = True
        enough.start()
        with self._busy:
            try:
                said = "" if self._stopped else self._talk(turns, about, bangla, partly)
            finally:
                enough.cancel()
            self._slow = self._slow + 1 if not said and time.monotonic() - began >= PATIENCE else 0
            self.works = self.works and self._slow < TOO_SLOW
            return said

    def _talk(self, turns, about, bangla, partly):
        long = _LONG.search(turns[-1][0])
        most = MANY_SENTENCES if long else SENTENCES
        if not self._read(turns, about, MANY if long else MOST, bangla):
            if self._stopped:
                return ""
            raise OSError("it cannot read this")
        came, said = b"", ""
        while not self._stopped and (piece := self._engine.next()):
            came += piece
            said = _plain(came.decode("utf-8", "ignore"))  # half a letter comes later
            ends = [m.end() for m in _END.finditer(said)]
            if len(ends) > most or len(ends) == most and ends[-1] < len(said):
                said = said[:ends[most - 1]]
                break
            if partly:
                partly(said)
        ends = [m.end() for m in _END.finditer(said)]
        return said[:ends[-1]] if ends else "" if self._stopped else said

    def stop(self):
        """From any thread: enough of this answer. What it has read stays in its head."""
        self._stopped = True
        if not self._learning or not self._learning.is_alive():
            self._halt()

    def _halt(self):
        with self._door:
            if self._engine:
                self._engine.stop()

    def close(self):
        """Give the memory back. What it reads for the first time it may read to the end, or it would have to begin again."""
        if self.works and self._learning:
            self._learning.join(TO_THE_END)
        self._stopped = True
        self._halt()
        with self._busy, self._door:
            if self._engine:
                self._engine.close()
                self._engine = self._knows = None

    def end(self):
        """Close it for good. An app that ends while it still thinks would crash."""
        self.works = False
        self.close()


# ---------------------------------------------------------------- the real one

LEAST_MEMORY, FAST_MEMORY = 2.7, 5.2  # gigabytes: to work at all, and to keep a second copy that is quicker to read
_CPU = "/sys/devices/system/cpu"


def _read(file):
    try:
        return Path(file).read_text("utf-8", "replace")
    except OSError:
        return ""


def _room(memory):
    total = re.search(r"MemTotal:\s*(\d+)", _read(memory))
    return int(total[1]) / 1e6 if total else 0


def strong_enough(memory="/proc/meminfo"):
    """Has this phone the memory to think?"""
    return _room(memory) >= LEAST_MEMORY


def found(libraries, model, cpu="/proc/cpuinfo", memory="/proc/meminfo", cores=_CPU):
    """(library, model, how many cores, fast) for Engine, or None if this phone can't have it. model is "" if there is none."""
    usual, quick = (Path(libraries) / f"lib{name}.so" for name in ("talker", "talkerfast"))
    if not model or not Path(model).is_file() or not usual.is_file() or not strong_enough(memory):
        return None
    strong = [int(size) for file in Path(cores).glob("cpu[0-9]*/cpu_capacity") if (size := _read(file).strip()).isdigit()]
    big = sum(size > max(strong) * .6 for size in strong) if strong else len([*Path(cores).glob("cpu[0-9]*")]) // 2
    can = re.search(r"Features\s*:(.*)", _read(cpu))
    new = quick.is_file() and bool(can) and {"asimddp", "asimdhp"} <= set(can[1].split())
    return quick if new else usual, Path(model), min(4, max(2, big)), _room(memory) >= FAST_MEMORY


def on_this_phone(libraries, model, cache):
    """The Talker of this phone, or None."""
    parts = found(libraries, model)
    return Talker(lambda: Engine(*parts), cache) if parts else None


class Engine:
    """llama.cpp, through android/talker/talker.cpp."""

    def __init__(self, library, model, threads, fast):
        self.name = f"{Path(model).stat().st_size}"
        c = self._c = ctypes.CDLL(str(library))
        c.talker_open.restype = ctypes.c_void_p
        c.talker_open.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        c.talker_read.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_float, ctypes.c_uint, ctypes.c_int]
        c.talker_next.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        for name in ("keep", "recall"):
            getattr(c, f"talker_{name}").argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        for name in ("stop", "close"):
            getattr(c, f"talker_{name}").argtypes, getattr(c, f"talker_{name}").restype = [ctypes.c_void_p], None
        self._it = c.talker_open(os.fsencode(str(model)), threads, ROOM, int(fast))
        self._out = ctypes.create_string_buffer(512)
        if not self._it:
            raise OSError(f"cannot open {model}")

    def read(self, text, limit, heat, seed, bangla):
        return self._c.talker_read(self._it, text.encode(), limit, heat, seed, int(bangla))

    def next(self):
        n = self._c.talker_next(self._it, self._out, len(self._out))
        if n < 0:
            raise OSError("the model stopped")
        return self._out.raw[:n]

    def keep(self, file):
        return self._c.talker_keep(self._it, os.fsencode(str(file))) == 1

    def recall(self, file):
        return self._c.talker_recall(self._it, os.fsencode(str(file))) > 0

    def stop(self):
        self._c.talker_stop(self._it)

    def close(self):
        it, self._it = self._it, None
        self._c.talker_close(it)
