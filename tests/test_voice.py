import io
import subprocess
import sys
import tarfile
import threading
import time
import types
import unicodedata
from pathlib import Path

import numpy as np
import pytest

from taskmanager.bangla_numbers import WORDS
from taskmanager.assistant import Assistant
from taskmanager.services import Trouble
from taskmanager.store import Store
from taskmanager.voice.listener import EndOfSpeech, Listener, clean, heard_bangla, heard_english
from taskmanager.voice.packs import Pack, download
from test_packs import with_files
from taskmanager.voice.speaker import NO_BANGLA, Speaker, speakable, voice_command


# ---------------------------------------------------------------- speaking

def test_each_computer_uses_its_own_built_in_voice():
    have = lambda name: "/usr/bin/" + name
    assert voice_command("en", "Windows", have)[0] == "powershell"
    assert "bn*" in voice_command("bn", "Windows", have)[-1] and "{{" not in voice_command("bn", "Windows", have)[-1]
    assert voice_command("en", "Darwin", have)[0] == "say"
    assert voice_command("bn", "Linux", have)[:4] == ["/usr/bin/espeak-ng", "--stdin", "-v", "bn"]
    assert voice_command("en", "Linux", lambda name: None) is None


def writer(path, wait=0, language=""):
    """A stand-in voice that writes what it was asked to say into a file."""
    code = (f"import sys,time; t=sys.stdin.buffer.read().decode('utf-8'); time.sleep({wait}); "
            f"open({str(path)!r},'a',encoding='utf-8').write({language!r}+t+'|')")
    return [sys.executable, "-c", code]


def wait_until(check, seconds=5):
    end = time.time() + seconds
    while not check() and time.time() < end:
        time.sleep(0.02)
    assert check()


def said(path, commands, *texts, **kw):
    speaker = Speaker(commands, **kw)
    for text in texts:
        speaker.say(text)
    wait_until(lambda: not speaker.speaking)
    speaker.close()
    return path.read_text("utf-8") if path.exists() else ""


def test_says_things_one_after_another(tmp_path):
    out = tmp_path / "said.txt"
    assert said(out, {"en": writer(out)}, "One “quoted” thing; rm -rf", "Two") == "One “quoted” thing; rm -rf|Two|"


def test_each_language_gets_its_own_voice(tmp_path):
    out = tmp_path / "said.txt"
    voices = {"en": writer(out, language="EN:"), "bn": writer(out, language="BN:")}
    assert said(out, voices, "এখন সময় হয়েছে: Send report, বসকে।") == (
        "BN:এখন সময় হয়েছে:|EN:Send report,|BN:বসকে।|")


def test_bangla_is_never_silent_even_with_no_bangla_voice(tmp_path):
    out = tmp_path / "said.txt"
    assert said(out, {"en": writer(out)}, "মাকে ফোন") == NO_BANGLA + "|"
    out = tmp_path / "said2.txt"
    no_voice = [sys.executable, "-c", "import sys; sys.exit(3)"]
    assert said(out, {"en": writer(out), "bn": no_voice}, "মাকে ফোন", "বাজার") == (NO_BANGLA + "|") * 2


def test_the_downloaded_bangla_voice_is_used_when_it_is_there(tmp_path):
    class Voice:
        ready = True

        def sound(self, text):
            return text, 22050

    out, played = tmp_path / "said.txt", []
    said(out, {"en": writer(out)}, "আজ Report জমা", bangla=Voice(), player=lambda s, rate, stop: played.append(s))
    assert played == ["আজ", "জমা"] and out.read_text() == "Report|"


@pytest.mark.parametrize("text, words", [
    ("বিকেল ৫টায়", "বিকেল পাঁচটাএ"), ("রাত ৯:৩০", "রাত নএ, ত্রিশ"), ("১২০ টাকা", "একশো বিশ টাকা"), ("২০২৬", "দুই হাজার ছাব্বিশ"),
    ("“মাকে ফোন” & (জরুরি)।", "মাকে ফোন জরুরি ।"), ("০১৭১", "শূন্য এক সাত এক"), ("✨", "")])
def test_numbers_become_words_for_the_bangla_voice(text, words):
    assert unicodedata.normalize("NFC", speakable(text)) == words


def test_letters_the_bangla_voice_would_say_wrong_are_joined():
    assert speakable("\u09af\u09bc \u09a1\u09bc \u09a2\u09bc") == "এ \u09dc \u09dd"


def test_there_is_a_word_for_every_number_to_99():
    assert len(WORDS) == len(set(WORDS)) == 100


def test_stop_cuts_off_what_is_being_said_and_what_was_waiting(tmp_path):
    out = tmp_path / "said.txt"
    speaker = Speaker({"en": writer(out, wait=1)})
    speaker.say("long story")
    speaker.say("another")
    wait_until(lambda: speaker.speaking)
    speaker.stop()
    wait_until(lambda: not speaker.speaking)
    time.sleep(1.2)
    assert not out.exists()
    speaker.close()


def test_a_missing_voice_is_reported_not_crashed():
    speaker = Speaker({"en": None, "bn": None})
    speaker.say("hello")
    speaker.say("মাকে ফোন")
    wait_until(lambda: not speaker.speaking)
    assert "espeak-ng" in speaker.problem
    speaker.close()


# ---------------------------------------------------------------- listening

RATE = 16000


def quiet(seconds, level=0.002):
    return np.random.default_rng(1).normal(0, level, int(RATE * seconds)).astype(np.float32)


def talk(seconds):
    return (0.2 * np.sin(np.arange(int(RATE * seconds)) * 0.1)).astype(np.float32)


def run(sound, **kw):
    """Feed sound in small pieces; return (seconds until it stopped, whether speech was heard)."""
    end = EndOfSpeech(RATE, **kw)
    step = RATE // 20
    for i in range(0, len(sound), step):
        if end.feed(sound[i:i + step]):
            return (i + step) / RATE, end.heard
    return None, end.heard


def test_stops_soon_after_the_person_stops_talking():
    seconds, heard = run(np.concatenate([quiet(1), talk(2), quiet(5)]))
    assert heard and 5.7 <= seconds <= 6.3


@pytest.mark.parametrize("pause", [.5, 1.0, 1.8, 2.4, 2.8])
def test_a_moment_to_think_does_not_cut_the_person_off(pause):
    seconds, _ = run(np.concatenate([quiet(.5), talk(1), quiet(pause), talk(1), quiet(5)]))
    assert seconds > 2.5 + pause


def test_someone_who_starts_at_once_is_heard_even_in_a_loud_room():
    seconds, heard = run(np.concatenate([talk(1.5) * .5 + quiet(1.5, .025), quiet(5, .025)]))
    assert heard and seconds < 5.5


def test_a_soft_voice_is_heard():
    seconds, heard = run(np.concatenate([quiet(1, .0005), talk(2) * .06, quiet(5, .0005)]))
    assert heard and 5.7 <= seconds <= 6.3


def test_works_in_a_noisy_room():
    seconds, heard = run(np.concatenate([quiet(1, .02), talk(2) + quiet(2, .02), quiet(5, .02)]))
    assert heard and 5.7 <= seconds <= 6.3


def test_gives_up_when_nobody_talks():
    seconds, heard = run(quiet(20))
    assert not heard and 14 <= seconds <= 16


def test_someone_who_thinks_first_is_waited_for():
    seconds, heard = run(np.concatenate([quiet(12), talk(2), quiet(5)]))
    assert heard and seconds > 16


def test_the_click_of_the_tap_is_not_the_whole_sentence():
    seconds, _ = run(np.concatenate([quiet(.3), talk(.15), quiet(4), talk(2), quiet(5)]))
    assert seconds > 9


def test_a_short_answer_is_not_waited_on_for_long():
    seconds, heard = run(np.concatenate([quiet(1), talk(.3), quiet(8)]))
    assert heard and seconds < 4.6


def test_the_patience_can_be_chosen():
    seconds, _ = run(np.concatenate([quiet(1), talk(1), quiet(5), talk(1), quiet(9)]), pause=6)
    assert 13.7 <= seconds <= 14.3


def test_never_records_for_ever():
    seconds, _ = run(talk(90))
    assert 45 <= seconds <= 61  # but a long story has its time


@pytest.mark.parametrize("heard, meant", [
    ("Push leg day to morrow", "Push leg day tomorrow"), ("remind me to-morrow", "remind me tomorrow"), ("call the doctor toomorom", "call the doctor tomorrow"),
    ("one tumor more", "one tumor more"), ("go to more shops", "go to more shops")])
def test_tomorrow_is_one_word(heard, meant):
    assert heard_english(heard) == meant


class Ears(Listener):
    """The listener with its two models replaced by what they would have written down."""

    def __init__(self, folder, english, bangla, sure):
        super().__init__(folder)
        self._english, self._bangla = lambda *_: english, lambda *_: (bangla, sure)


def hints():
    store = Store(":memory:")
    store.add_task("Call the bank")
    return Assistant(store).hints()


def test_the_online_ai_listens_when_it_can(tmp_path):
    ears = with_files(Ears(tmp_path, "I called the bang", "আই কোল্ডুদে", -2))
    ears.hints = hints()
    assert ears.write_down(talk(1)) == "I called the bang"
    ears.online = lambda sound, rate: f"I called the bank, {rate}"
    assert ears.write_down(talk(1)) == "I called the bank, 16000"


def test_the_apps_own_ears_help_out_when_the_online_ai_does_not_answer(tmp_path):
    ears = with_files(Ears(tmp_path, "what do I have today", "", -2))

    def broken(sound, rate):
        raise Trouble("offline")
    ears.online = broken
    assert ears.write_down(talk(1)) == "what do I have today"


def test_silence_is_not_sent_anywhere(tmp_path):
    ears = Ears(tmp_path, "", "", -9)
    ears.online = lambda *_: pytest.fail("sent")
    assert ears.write_down(np.zeros(16000, np.float32)) == ""


def test_the_big_libraries_are_loaded_only_when_there_is_sound():
    """The helper of the home screen microphone must answer words at once, and loading these takes a while on a phone."""
    code = "import sys, taskmanager.quick, taskmanager.phone, taskmanager.voice.speaker; print([m for m in ('numpy', 'sherpa_onnx') if m in sys.modules])"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=Path(__file__).parents[1]).stdout.strip() == "[]"


def test_the_ears_are_loaded_once_even_when_two_ask_at_the_same_time(tmp_path, monkeypatch):
    made = []

    def make(**_):
        made.append(1)
        time.sleep(.05)
        return object()
    monkeypatch.setitem(sys.modules, "sherpa_onnx", types.SimpleNamespace(
        OfflineRecognizer=types.SimpleNamespace(from_nemo_ctc=make), OnlineRecognizer=types.SimpleNamespace(from_transducer=make)))
    ears = with_files(Listener(tmp_path))
    ears._pieces = lambda bangla: ""
    both = [threading.Thread(target=ears.warm_up) for _ in range(2)]
    [x.start() for x in both], [x.join() for x in both]
    assert len(made) == 2  # one English, one Bangla


def test_drops_noises_the_model_writes_down():
    assert clean(" [BLANK_AUDIO]") == ""
    assert clean("(wind blowing) Add milk.") == "Add milk."


def make_pack(tmp_path, content=b"model data"):
    import hashlib
    box = io.BytesIO()
    with tarfile.open(fileobj=box, mode="w:bz2") as tar:
        for name in ["a.onnx", "b.txt", "../evil.txt", "big-file-we-do-not-need.onnx"]:
            info = tarfile.TarInfo("model/" + name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
    path = tmp_path / "model.tar.bz2"
    path.write_bytes(box.getvalue())
    right = hashlib.sha256(b"model data").hexdigest()
    return Pack(path.as_uri(), len(box.getvalue()), {"a.onnx": right, "b.txt": right})


def test_downloads_only_the_files_it_needs(tmp_path):
    pack, seen = make_pack(tmp_path), []
    one, two = tmp_path / "data" / "one", tmp_path / "data" / "two"
    assert not pack.ready(one)
    download({one: pack, two: pack}, seen.append)
    assert pack.ready(one) and pack.ready(two)
    assert sorted(p.name for p in one.iterdir()) == ["a.onnx", "b.txt"]
    assert seen[-1] == 1.0 and seen == sorted(seen) and any(.3 < part < .7 for part in seen)


def test_a_damaged_download_is_thrown_away(tmp_path):
    pack = make_pack(tmp_path, content=b"wrong data")
    with pytest.raises(OSError, match="damaged"):
        download({tmp_path / "voice": pack}, lambda part: None)
    assert not pack.ready(tmp_path / "voice") and not list(tmp_path.glob("*.part"))


@pytest.mark.parametrize("heard, meant", [
    ("শুক্রবার সকাল দোষটাই বাজার করা", "শুক্রবার সকাল দশটায় বাজার করা"),
    ("রাত দোষটায় ওষুধ", "রাত দশটায় ওষুধ"),
    ("দোষটাই আমার", "দোষটাই আমার"),  # here it is the word for "fault"
])
def test_ten_oclock_in_bangla_is_not_lost(heard, meant):
    assert heard_bangla(heard) == meant
