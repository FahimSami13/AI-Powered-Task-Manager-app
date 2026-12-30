"""Listens to the microphone and writes down what was said, with no internet.

It understands English and Bangla, whichever language the app is set to. Two small
models listen, one for each language, and the words that make sense are believed.
"""

import io
import re
import threading
import wave
from collections import deque
from pathlib import Path

from ..lang import t
from ..services import Trouble
from .hints import Hints
from .later import np
from .packs import BANGLA, ENGLISH, place

RATE = 16000


# ---------------------------------------------------------------- knowing when to stop

class EndOfSpeech:
    """Decides when the person has finished, by comparing loudness with the room's own noise.

    The same rules are in EndOfSpeech.java for the phone. People think before they begin, and in the middle of a sentence.
    """

    LITTLE, AFTER_LITTLE = .25, 5.0  # so little sound may only have been the click of the tap, and nobody has begun yet

    def __init__(self, rate, pause=3.0, give_up=15.0, longest=60.0):
        self.rate, self.pause, self.give_up, self.longest = rate, pause, give_up, longest
        self.heard = False
        self.level = 0.0  # 0 to 1, for drawing the moving bars
        self._lately = deque(maxlen=60)  # how loud the last three seconds were; the quietest moment is the room itself
        self._time = self._silent = self._loud = 0.0

    def feed(self, samples):
        """Add a bit of sound. Returns True when it is time to stop recording."""
        seconds = len(samples) / self.rate
        loudness = float(np.sqrt(np.mean(np.square(samples)))) if len(samples) else 0.0
        self._time += seconds
        self._lately.append(loudness)
        room = min(min(self._lately), 0.04 if len(self._lately) > 3 else 0.02)
        is_loud = loudness > max(0.004, room * 2)
        self.level = min(1.0, loudness / 0.15)
        if is_loud:
            self._loud += seconds
            self._silent = 0.0
            self.heard = self.heard or self._loud >= 0.1
        else:
            self._silent += seconds
            if not self.heard:
                self._loud = 0.0
        if self._time >= self.longest:
            return True
        if not self.heard:
            return self._time >= self.give_up
        return self._silent >= (max(self.pause, self.AFTER_LITTLE) if self._loud < self.LITTLE - 1e-9 else self.pause)


# ---------------------------------------------------------------- hearing

def read_sound(file):
    """Plain recorded sound (16 bit) as numbers from -1 to 1."""
    return np.fromfile(file, dtype="<i2").astype(np.float32) / 32768


def as_wav(samples, rate=RATE):
    """The sound as a file in memory, the way other programs like it."""
    file = io.BytesIO()
    with wave.open(file, "wb") as out:
        out.setnchannels(1), out.setsampwidth(2), out.setframerate(rate)
        out.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return file.getvalue()


def clean(text):
    """Some models write noises as [BLANK_AUDIO] or (wind blowing). Those are not words."""
    return " ".join(re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", text).split())


def heard_bangla(text):
    """The Bangla model often hears "ten o'clock" as "the fault". After morning or night it can only be the hour."""
    return re.sub(r"(?<!\S)(সকাল|সকালে|রাত|রাতে) দোষটা[ইয়]+(?!\S)", r"\1 দশটায়", text)


def heard_english(text):
    """The most important word of this app is sometimes written down as "to morrow" or "toomorom"."""
    return re.sub(r"\bto{1,2}[- ]?mor+o[wm]\b", "tomorrow", text, flags=re.I)


NO_EARS = "To hear you without internet I need my own ears. Get them once, on Wi-Fi, and I always hear you. You can also type."
NO_ANSWER = "Your phone didn't catch that. Please try once more. With my own ears I won't need its help."  # there is internet, but the phone's speech service failed


class NoEars(Exception):
    """Nobody else can write down what was said, and the files to do it here have not been fetched."""

    def __str__(self):
        return t(NO_EARS)


class Listener:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.packs = {place(folder, "english", ENGLISH): ENGLISH, place(folder, "bangla", BANGLA): BANGLA}
        self.hints = Hints()  # what can be expected: Assistant.hints(), just before listening
        self.online = None  # online(samples, rate) -> words. The online AI, when it can listen
        self.helped = lambda: False  # can someone else hear for it: the online AI, or the phone's speech service?
        self.live = None  # "en" or "bn": have the phone's own speech service listen for it (see PhoneListener)
        self.patience = 3  # so many seconds it may be quiet after some words, before the person has finished
        self.on_part = lambda words: None  # called with "" when it really listens, and then with the words so far
        self.on_language = lambda language: None  # the other language was spoken
        self._models, self._loading = None, threading.Lock()
        self._stop = threading.Event()
        self._then = None  # set: forget what was said, and call this instead
        self.listening = False

    @property
    def has_files(self):
        """Can it write down speech by itself, without internet?"""
        return all(pack.ready(folder) for folder, pack in self.packs.items())

    @property
    def ready(self):
        return self.has_files or self.helped()

    def _load(self):
        with self._loading:
            if self._models is None:
                import sherpa_onnx as so
                english, bangla = self.packs
                self._models = (
                    so.OfflineRecognizer.from_nemo_ctc(
                        model=str(english / "model.int8.onnx"), tokens=str(english / "tokens.txt"), num_threads=2),
                    so.OnlineRecognizer.from_transducer(
                        decoding_method="modified_beam_search", hotwords_score=2.2, modeling_unit="bpe", bpe_vocab=self._pieces(bangla),
                        encoder=str(bangla / "encoder.onnx"), decoder=str(bangla / "decoder.onnx"),
                        joiner=str(bangla / "joiner.onnx"), tokens=str(bangla / "tokens.txt"), num_threads=2))
            return self._models

    def _pieces(self, bangla):
        """The list of word pieces the model knows. One line of it has no name, and then no words can be expected."""
        tokens = [line.rsplit(" ", 1)[0] for line in (bangla / "tokens.txt").read_text("utf-8").splitlines()]
        points = [line.split("\t")[1] for line in (bangla / "unigram_500.vocab").read_text("utf-8").splitlines() if "\t" in line]
        file = self.folder / "pieces.txt"
        self.folder.mkdir(parents=True, exist_ok=True)
        file.write_text("".join(f"{a}\t{b}\n" for a, b in zip(tokens, points)), "utf-8")
        return str(file)

    def warm_up(self):
        """Get ready now, so the first answer comes faster."""
        if self.has_files:
            self._load()

    def write_down(self, samples, rate=RATE):
        """Turn recorded sound into text, in the language that was spoken."""
        loudest = float(np.max(np.abs(samples))) if len(samples) else 0
        if not loudest:
            return ""
        samples = samples * min(.6 / loudest, 40)  # someone may speak softly, or be far from the phone
        if self.online:
            try:
                return self.online(samples, rate)
            except Trouble as trouble:
                print("The online AI did not listen:", trouble)
        if not self.has_files:
            raise NoEars
        return self.hints.best(self._english(samples, rate), *self._bangla(samples, rate))

    def _english(self, samples, rate):
        english, edge = self._load()[0], np.zeros(rate // 3, np.float32)
        stream = english.create_stream()
        stream.accept_waveform(rate, np.concatenate([edge, samples, edge]))
        english.decode_stream(stream)
        return heard_english(clean(stream.result.text))

    def _bangla(self, samples, rate):
        """The words, and how sure the model is of them: 0 is certain, -2 is a guess."""
        bangla = self._load()[1]
        stream = bangla.create_stream(self.hints.expected())
        stream.accept_waveform(rate, np.concatenate([np.zeros(rate // 3, np.float32), samples, np.zeros(rate, np.float32)]))
        stream.input_finished()
        while bangla.is_ready(stream):
            bangla.decode_stream(stream)
        found = bangla.get_result_all(stream)
        return heard_bangla(clean(found.text)), float(np.mean(found.ys_probs)) if found.ys_probs else -9.0

    def listen(self, on_level, on_text, on_problem):
        """Record in the background until the person stops talking, then call on_text.

        The three functions are called from another thread.
        """
        if self.listening:
            return
        self.listening, self._then = True, None
        self._stop.clear()
        threading.Thread(target=self._listen, args=(on_level, on_text, on_problem), daemon=True).start()

    def finish(self):
        """Stop recording now and use what was heard so far."""
        self._stop.set()

    def drop(self, then):
        """Stop listening and forget what was said. then() is called, from another thread, when the microphone is free again."""
        if self.listening:
            self._then = then
            self._stop.set()
        else:
            then()

    def _done(self, tell, what):
        self.listening = False
        self._then() if self._then else tell(what)

    def _record(self, on_level):
        """The sound until the person stops talking. None if nobody spoke. The phone has its own way (phone.py)."""
        import sounddevice
        end, pieces = EndOfSpeech(RATE, self.patience), []
        with sounddevice.InputStream(samplerate=RATE, channels=1, dtype="float32") as mic:
            self.on_part("")
            while not self._stop.is_set():
                block, _ = mic.read(RATE // 20)
                pieces.append(block[:, 0].copy())
                done = end.feed(pieces[-1])
                on_level(end.level)
                if done:
                    break
        return np.concatenate(pieces) if end.heard else None

    def _listen(self, on_level, on_text, on_problem):
        try:
            sound = self._record(on_level)
            text = "" if sound is None or self._then else self.write_down(sound)
        except Exception as problem:  # no microphone, no permission, missing library...
            self._done(on_problem, str(problem))
        else:
            self._done(on_text, text)
