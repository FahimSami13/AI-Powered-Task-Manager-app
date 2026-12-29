"""Speaks through the speaker, in English and Bangla, with no internet.

English uses the voice that comes with the computer. For Bangla it uses, in this
order: the downloaded Bangla voice, then the computer's own Bangla voice if there
is one. A sentence with both languages in it is spoken part by part, each part by
the right voice. The phone uses Android's voices instead (see phone.py).
"""

import os
import platform
import queue
import re
import shutil
import subprocess
import threading
from pathlib import Path

from .. import lang
from ..bangla_numbers import in_words
from .packs import BANGLA_VOICE, place

_WINDOWS = ("[Console]::InputEncoding = [Text.Encoding]::UTF8; Add-Type -AssemblyName System.Speech; "
            "$v = New-Object System.Speech.Synthesis.SpeechSynthesizer; {pick}$v.Speak([Console]::In.ReadToEnd())")
_WINDOWS_BANGLA = ("$b = $v.GetInstalledVoices() | Where-Object {{ $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'bn*' }}; "
                   "if (-not $b) {{ exit 3 }}; $v.SelectVoice(@($b)[0].VoiceInfo.Name); ").format()
NO_BANGLA = "I have something to tell you in Bangla, but this computer has no Bangla voice yet. Please look at the screen."


def voice_command(language="en", system=None, which=shutil.which):
    """The program that says whatever text it is given. None if there is no voice.

    It ends with an error if it has no voice for the language.
    """
    system = system or platform.system()
    if system == "Windows":
        return ["powershell", "-NoProfile", "-Command",
                _WINDOWS.format(pick=_WINDOWS_BANGLA if language == "bn" else "")]
    if system == "Darwin":
        return ["say", "-v", "Piya", "-f", "-"] if language == "bn" else ["say", "-f", "-"]
    program = which("espeak-ng") or which("espeak")
    return [program, "--stdin", "-v", language, "-s", "150"] if program else None


def by_language(text):
    """Cut a sentence where the language changes: [("bn", "আজ"), ("en", "Report"), ...]."""
    pieces = []
    for word in re.findall(r"\S+\s*", text):
        language = ("bn" if lang.of(word) == "bn" else "en" if re.search("[A-Za-z]", word)
                    else pieces[-1][0] if pieces else lang.of(text))  # numbers and dashes go with what is before
        if pieces and pieces[-1][0] == language:
            pieces[-1][1] += word
        else:
            pieces.append([language, word])
    return [(language, words.strip()) for language, words in pieces]


class BanglaVoice:
    """A natural Bangla voice that runs on this computer."""

    def __init__(self, folder):
        folder = Path(folder)
        self._folder, self._model = place(folder.parent, folder.name, BANGLA_VOICE), None
        self.packs = {self._folder: BANGLA_VOICE}

    @property
    def ready(self):
        return BANGLA_VOICE.ready(self._folder)

    def sound(self, text):
        """(samples, rate) of someone saying the text."""
        if self._model is None:
            import sherpa_onnx as so
            self._model = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(
                vits=so.OfflineTtsVitsModelConfig(model=str(self._folder / "model.onnx"), lexicon="",
                                                  tokens=str(self._folder / "tokens.txt")), num_threads=2)))
        made = self._model.generate(speakable(text), speed=1.0)
        return made.samples, made.sample_rate


def speakable(text):
    """Only what the Bangla voice can pronounce: numbers become words, a colon becomes a pause."""
    text = in_words(text.replace(":", ", ").replace(";", ", "))
    # This voice reads য় as জ, and only knows ড় and ঢ় as one letter each. An এ in place of য় sounds right.
    for two, one in (("\u09a1\u09bc", "\u09dc"), ("\u09a2\u09bc", "\u09dd"), ("\u09af\u09bc", "এ"), ("\u09df", "এ")):
        text = text.replace(two, one)
    return " ".join(re.sub(r"[^\u0980-\u09ff\u0964 ,.?!-]", " ", text).split())


def play(samples, rate, stop):
    import sounddevice
    sounddevice.play(samples, rate)
    while sounddevice.get_stream().active:
        if stop.wait(.05):
            sounddevice.stop()
            return


class Speaker:
    """Say things one at a time, in the background, and stop when told."""

    def __init__(self, commands, bangla=None, player=play):
        """commands: {"en": command, "bn": command}, from voice_command."""
        self._commands, self.bangla, self._player = commands, bangla, player
        self._waiting = queue.Queue()
        self._lock = threading.Lock()
        self._process = None
        self._cut = threading.Event()
        self._pending = 0
        self.no_bangla = False  # found out the first time it tried
        self.problem = None if commands.get("en") else "No voice found on this computer. On Linux, install espeak-ng."
        threading.Thread(target=self._work, daemon=True).start()

    @property
    def speaking(self):
        return self._pending > 0

    def say(self, text):
        if text:
            with self._lock:
                self._pending += 1
            self._waiting.put(text)

    def stop(self):
        with self._lock:
            while True:
                try:
                    if self._waiting.get_nowait() is None:
                        self._waiting.put(None)
                        break
                    self._pending -= 1
                except queue.Empty:
                    break
            self._cut.set()
            if self._process:
                self._process.kill()

    def close(self):
        self.stop()
        self._waiting.put(None)

    def _work(self):
        while True:
            text = self._waiting.get()
            if text is None:
                return
            with self._lock:
                self._cut.clear()
            try:
                self._speak(text)
            except Exception as problem:  # no speaker plugged in, a voice that won't start...
                self.problem = f"The voice did not start: {problem}"
            finally:
                with self._lock:
                    self._process = None
                    self._pending -= 1

    def _speak(self, text):
        if lang.of(text) == "bn" and not self._can_speak_bangla():
            self._run("en", NO_BANGLA)
            return
        for language, words in by_language(text):
            if self._cut.is_set():
                return
            if language == "bn" and self.bangla and self.bangla.ready:
                if speakable(words):
                    self._player(*self.bangla.sound(words), self._cut)
            elif not self._run(language, words) and language == "bn":
                self.no_bangla = True
                self._run("en", NO_BANGLA)
                return

    def _can_speak_bangla(self):
        return bool(self.bangla and self.bangla.ready) or bool(self._commands.get("bn")) and not self.no_bangla

    def _run(self, language, text):
        """Run the computer's own voice. False if it has none for this language."""
        command = self._commands.get(language)
        if not command:
            return False
        hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        with self._lock:
            if self._cut.is_set():
                return True
            process = self._process = subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **hidden)
        try:
            process.communicate(text.encode("utf-8"))
        except BrokenPipeError:
            pass  # stopped before it had read the text
        return process.wait() == 0 or self._cut.is_set()
