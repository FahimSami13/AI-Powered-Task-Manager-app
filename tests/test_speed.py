"""Nothing the person waits for may take longer than it has to. Each test here is something that once made the app slow."""

import gc
import os
import re
import weakref
from datetime import timedelta

import pytest

os.environ.setdefault("KIVY_NO_ARGS", "1")

from taskmanager.assistant import Assistant  # noqa: E402

SAID = ["add buy milk tomorrow at 9", "what are my tasks today", "start a project called shop", "what is left in the shop project",
        "i am so tired today", "my mother is sick", "who are you", "what is 5 plus 7", "move milk to friday", "how many tasks do i have",
        "কালকে ব্যাংকে যেতে হবে", "আজকে আমার কী কী কাজ আছে", "kalke bazar korte hobe", "আমার মন ভালো নেই", "what is the capital of france"]


# ------------------------------------------------ Bolt's rules

def test_bolt_does_not_work_out_its_rules_again_for_every_sentence(store, now, monkeypatch):
    bolt = Assistant(store, clock=lambda: now)
    for _ in range(2):
        for words in SAID:
            bolt.hear(words)
    made, real = [], re._compiler.compile
    monkeypatch.setattr(re._compiler, "compile", lambda *a: made.append(a) or real(*a))
    for words in SAID[1::3]:  # nothing new is said
        bolt.hear(words)
    assert len(made) < 5


def test_bolt_can_read_its_rules_before_somebody_talks(store, now, monkeypatch):
    before, bolt = store.db.total_changes, Assistant(store, clock=lambda: now)
    steps = bolt.warm_up()
    assert len(steps) > 5
    for step in steps:
        step()
    made, real = [], re._compiler.compile
    monkeypatch.setattr(re._compiler, "compile", lambda *a: made.append(a) or real(*a))
    bolt.hear("what are my tasks tomorrow")
    assert len(made) < 40 and store.tasks() == [] and store.db.total_changes - before < 10


# ------------------------------------------------ the reminders for Android

def test_the_reminders_are_not_worked_out_again_when_nothing_changed(tmp_path, store, now, monkeypatch):
    from taskmanager import phone
    from test_phone import Voice
    alarms = phone.Alarms(tmp_path, phone.Sounds(tmp_path / "spoken", Voice()), lambda: None, work=lambda job: job())
    asked, real = [], phone.upcoming
    monkeypatch.setattr(phone, "upcoming", lambda *a, **k: asked.append(1) or real(*a, **k))
    store.add_task("Tea", day=now.date(), now=now)
    alarms.update(store, now)
    alarms.update(store, now + timedelta(minutes=5))
    assert len(asked) == 1
    store.add_task("Milk", day=now.date() + timedelta(1), now=now)
    alarms.update(store, now + timedelta(minutes=6))
    assert len(asked) == 2 and "Milk" in (tmp_path / "reminders.json").read_text()
    alarms.update(store, now + timedelta(days=1))  # the days go on
    assert len(asked) == 3


def test_what_the_home_screen_microphone_changed_is_noticed(tmp_path, store):
    from taskmanager.store import Store
    before = store.version()
    assert store.version() == before
    other = Store(tmp_path / "test.db")
    other.add_task("From the home screen")
    other.close()
    assert store.version() != before


# ------------------------------------------------ the brain

def test_the_brain_reads_ahead_only_with_what_the_screen_leaves_over(tmp_path):
    from taskmanager.talker import Talker

    class Engine:
        name = "x"
        def __init__(self): self.nice = []
        def recall(self, file): return False
        def keep(self, file): return False
        def read(self, *_): self.nice.append(os.getpriority(os.PRIO_PROCESS, 0)); return 1
        def next(self): self.nice.append(os.getpriority(os.PRIO_PROCESS, 0)); return b""
        def stop(self): pass
        def close(self): pass

    import threading
    engine, usual = Engine(), os.getpriority(os.PRIO_PROCESS, 0)
    talker = Talker(lambda: engine, tmp_path)

    def on_its_own(job):
        thread = threading.Thread(target=job)
        thread.start()
        thread.join()

    on_its_own(lambda: talker.get_ready([], "", False))
    assert len(engine.nice) == 2 and min(engine.nice) >= usual + 5
    engine.nice.clear()
    on_its_own(lambda: talker.answer([("hello", None)], "", False))  # now somebody waits
    assert set(engine.nice) == {usual}


# ------------------------------------------------ the screen

kivy = pytest.importorskip("kivy")


def test_a_moving_circle_stops_when_it_is_gone():
    from kivy.clock import Clock
    from taskmanager.ui.kit import Orb
    from taskmanager.ui.look import load_fonts
    load_fonts()
    orb, drawn = Orb(), []
    real, orb.draw = orb.draw, lambda *_: drawn.append(1)
    orb._move(.03)  # it hangs in no window
    assert not drawn and not orb._timer.is_triggered
    assert real and Clock


def things_in(make, times=20):
    """How many things Python has to look after for one of these."""
    make()
    gc.collect()
    gc.disable()
    try:
        before = gc.get_count()[0]
        kept = [make() for _ in range(times)]
        return (gc.get_count()[0] - before) / len(kept)
    finally:
        gc.enable()


def test_what_a_page_is_made_of_is_light(now):
    from taskmanager.ui.kit import Icon, Text, Word
    from taskmanager.ui.look import load_fonts
    from taskmanager.ui.month import DayCell
    load_fonts()
    assert things_in(lambda: Text("Tea with milk", 16)) < 150  # a page has a hundred of these
    assert things_in(lambda: Word("Tea")) < 150
    assert things_in(lambda: Icon("bell")) < 150
    assert things_in(lambda: DayCell(now.date(), False, True, False, ["#D9622B", "#2F9461"], print)) < 220  # and a month has 42


def test_words_know_their_size():
    from taskmanager.ui.kit import Text, Word
    from taskmanager.ui.look import load_fonts
    load_fonts()
    word = Word("Tea")
    word.texture_update()
    before = word.width
    word.text = "Tea with milk"
    word.texture_update()
    assert word.width > before > 0 and list(word.size) == list(word.texture_size)
    text = Text("Tea with milk and some more of it", 16, align="center")
    text.texture_update()
    line = text.height
    text.width = word.width
    text.texture_update()
    assert text.height > line * 1.5 and text.texture_size[0] <= word.width + 1
    text.text = ""
    text.texture_update()
    assert text.height == 0


def test_words_stay_in_the_middle_of_their_place():
    from taskmanager.ui.kit import Icon
    from taskmanager.ui.look import load_fonts
    load_fonts()
    icon = Icon("bell", 24)
    icon.texture_update()
    for place in ("x", 300), ("y", 200), ("center_x", 90), ("center", (700, 800)):
        setattr(icon, *place)
        for n in (0, 1):
            assert abs(icon._shape.pos[n] + icon._shape.size[n] / 2 - (icon.pos[n] + icon.size[n] / 2)) <= 1


def test_a_long_page_is_made_only_as_far_as_it_can_be_seen():
    from taskmanager.ui.kit import AT_ONCE, Column, Scroll, Space
    from taskmanager.ui.look import load_fonts
    load_fonts()
    body = Column()

    def rest():
        for _ in range(300):
            body.add_widget(Space(80))
            yield

    page = Scroll(body, rest())
    assert len(body.children) == AT_ONCE < 20
    page.height = 1000
    body.height = AT_ONCE * 80
    page.scroll_y = 0  # somebody goes to the end
    page.look_further()
    assert AT_ONCE < len(body.children) < 60
    again = Scroll(Column(), iter(range(300)), at_once=page.made)  # drawn again after a change: it is as long as it was
    assert again.made == page.made


class Collector:
    """What gc offers."""
    def __init__(self): self.count, self.did = 0, []
    def get_count(self): return self.count, 0, 0
    def collect(self): self.did.append("collect"); self.count = 0
    def freeze(self): self.did.append("freeze")
    def disable(self): self.did.append("disable")


def test_a_bar_that_was_drawn_again_leaves_nothing_behind(tmp_path):
    """Each tap once left the old bar in memory, and the app got slower the longer it was used."""
    from kivy.uix.floatlayout import FloatLayout
    from taskmanager.app import TaskManagerApp
    from taskmanager.ui.look import load_fonts
    load_fonts()
    app, old = TaskManagerApp(tmp_path), []
    app.current, app.bar = "tasks", FloatLayout(size=(400, 80))
    for _ in range(4):
        app.draw_bar()
        old.append(weakref.ref(app.bar.children[-1]))
    gc.collect()
    assert [bar() is not None for bar in old] == [False, False, False, True]


def test_python_tidies_up_only_while_nobody_waits():
    from taskmanager.ui.calm import QUIET, TOO_MUCH, WORTH_IT, Calm
    now, busy, bin_ = [100.0], [False], Collector()
    calm = Calm(lambda: busy[0], lambda: now[0], bin_)
    calm.begin()
    assert bin_.did == ["collect", "freeze", "disable"]
    bin_.did.clear()
    bin_.count = WORTH_IT + 1
    calm.touched()
    calm.look()
    assert not bin_.did  # a finger was here just now
    now[0] += QUIET + .1
    busy[0] = True
    calm.look()
    assert not bin_.did  # something moves on the screen
    busy[0] = False
    calm.look()
    assert bin_.did == ["collect"]
    now[0] += 10
    calm.look()
    assert bin_.did == ["collect"]  # nothing to do
    calm.touched()
    bin_.count = TOO_MUCH + 1
    calm.look()
    assert bin_.did == ["collect", "collect"]  # before the memory runs out


def test_tidying_up_starts_after_one_page_not_after_many():
    """All at once it takes so long that the next tap has to wait."""
    from taskmanager.ui.calm import TOO_MUCH, WORTH_IT
    assert WORTH_IT <= 15_000
    assert TOO_MUCH <= 200_000  # and somebody who taps on and on never waits for a big one


def test_of_a_long_chat_only_the_latest_part_is_drawn(store, now):
    from types import SimpleNamespace
    from taskmanager.ui import talk
    from taskmanager.ui.kit import Text
    from taskmanager.ui.look import load_fonts
    load_fonts()
    nothing = lambda *_: None
    app = SimpleNamespace(chat=[], offers=(), conversation=SimpleNamespace(smart=False), switch_assistant=nothing, close=nothing, listen=nothing,
                          assistant=Assistant(store, clock=lambda: now), hear=nothing, task=nothing, listens_for="")
    app.chat += [("you" if n % 2 == 0 else "assistant", f"words {n}", None) for n in range(100)]
    panel = talk.Talk(app)
    shown = lambda: [w.text for w in panel.talk.walk(restrict=True) if isinstance(w, Text) and w.text.startswith("words")]
    assert shown() == [f"words {n}" for n in range(100 - talk.LATEST, 100)]
    more = lambda: [w for w in panel.talk.walk(restrict=True) if getattr(w, "label", None) == "Earlier messages"]
    assert len(more()) == 1
    more()[0].dispatch("on_release")
    assert shown() == [f"words {n}" for n in range(100 - 2 * talk.LATEST, 100)]
    app.chat[:] = app.chat[:6]
    panel.draw()
    assert len(shown()) == 6 and not more()


def test_a_finger_that_rests_on_the_screen_is_still_there():
    from taskmanager.ui.calm import QUIET, WORTH_IT, Calm
    now, bin_ = [0.0], Collector()
    calm = Calm(lambda: False, lambda: now[0], bin_)
    bin_.count = WORTH_IT + 1
    calm.down()
    now[0] += QUIET * 5
    calm.look()
    assert not bin_.did
    calm.up()
    now[0] += QUIET * 2
    calm.look()
    assert bin_.did == ["collect"]


def test_what_can_wait_is_done_step_by_step_in_calm_moments():
    from taskmanager.ui.calm import QUIET, Calm
    now, did = [0.0], []
    calm = Calm(lambda: False, lambda: now[0], Collector())
    calm.later([lambda: did.append(1), lambda: 1 / 0, lambda: did.append(3)])
    calm.touched()
    calm.look()
    assert did == []
    now[0] += QUIET + .1
    for expected in ([1], [1], [1, 3], [1, 3]):  # one that goes wrong does not hold up the others
        calm.look()
        assert did == expected
    assert gc.isenabled()
