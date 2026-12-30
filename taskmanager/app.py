"""Puts everything together: screens, reminders, voice."""

import os
import threading
from datetime import datetime
from pathlib import Path
from time import monotonic

from kivy.animation import Animation
from kivy.app import App
from kivy.clock import Clock, mainthread
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.utils import platform

from . import about, lang
from .accounts import Accounts
from .ai import Brain
from .assistant import Assistant, Reply
from .conversation import Conversation
from .device import Device
from .downloads import KINDS, Downloads
from .lang import t
from .project_deeds import place
from .reminders import due_now, spoken_text
from .store import Store
from .talker import whole_sentences
from .ui.account import SignIn
from .ui.calm import LOOK_EVERY, Calm
from .ui.editor import Editor
from .ui.kit import (Backdrop, Button, Column, Field, Icon, IconButton, Page, Row, Scroll, Sheet, Stage, TapColumn, TapRow, Text,
                     Word, centred, soon)
from .ui.look import load_fonts, look
from .ui.month import CalendarScreen
from .ui.projects import ProjectsScreen
from .ui.settings import SettingsScreen
from .ui.talk import Talk
from .ui.tasks import TasksScreen
from .voice.listener import NO_ANSWER, NO_EARS, Listener
from .voice.packs import missing
from .voice.speaker import BanglaVoice, Speaker, voice_command

CHECK_EVERY = 2      # seconds between looks at the clock
SHOW_REMINDER = 45   # seconds a reminder stays on screen if nobody taps it
SHOW_TASKS = 6       # so many of a morning's tasks fit on its note
MOST_NOTES = 2       # reminders on screen at once; all of them are still spoken
TABS = ("tasks", "calendar", "projects", "settings")  # from left to right


class TaskManagerApp(App):
    title = about.NAME

    def __init__(self, folder=None, clock=datetime.now, speaker=None, listener=None, device=None, connect=None,
                 phone=None, talker=None, **kw):
        super().__init__(**kw)
        self.clock = clock
        self._folder = folder
        self._speaker, self._listener, self._device, self._connect = speaker, listener, device, connect
        self.phone = phone  # only on Android, or in a test
        self._talker = talker  # the language model, for talking without internet
        self._said = ""     # what has been spoken already of an answer that is still coming
        self.chat = []  # (who, words, reply)
        self.offers = set()  # the downloads that would help with what was just said (see downloads.py)
        self.downloads = Downloads(self._missing, lambda: not self.phone or self.phone.is_online(), self._files_came, self._keep_asked)
        self.banners = []
        self._listen_next, self._by_itself = None, False  # listening again after an answer, without a tap
        self._hears = 0  # since when the microphone is on, and 0 while it still wakes up

    # ------------------------------------------------ starting and stopping

    def build(self):
        if platform == "linux":  # Kivy expects this folder to exist, and a new account has none
            Path(os.environ.get("XDG_CONFIG_HOME") or "~/.config").expanduser().mkdir(parents=True, exist_ok=True)
        folder = Path(self._folder or self.user_data_dir)
        folder.mkdir(parents=True, exist_ok=True)
        load_fonts()
        if platform == "android" and not self.phone:
            from .phone import Phone
            self.phone = Phone(folder)
        self.device = self._device or (self.phone.device if self.phone else Device())
        self._talker = self._talker or (self.phone.talker if self.phone else None)
        self.accounts, self._asked_who = Accounts(folder), False
        self._open_store()
        self.speaker = self._speaker or (self.phone.speaker if self.phone else Speaker(
            {"en": voice_command("en"), "bn": voice_command("bn")}, BanglaVoice(folder / "voice" / "speaks-bangla")))
        self.listener = self._listener or (self.phone.listener if self.phone else Listener(folder / "voice"))
        self.listener.helped = lambda: self.conversation.ears == "online" or bool(self.listens_for)
        self.sheets = []
        self.icon = str(Path(__file__).resolve().parents[1] / "assets" / "icon.png")  # of the window, on a computer
        self.root_box = FloatLayout()
        self.backdrop, self.page, self.bar = Backdrop(), Page(orientation="vertical"), FloatLayout()
        self.stage = Stage(self.backdrop, self.page, self.bar)
        self.root_box.add_widget(self.stage)
        self.root_box.bind(size=lambda *_: self._raise_banners())
        Window.softinput_mode = "below_target"
        Window.bind(on_keyboard=self._key)
        self.refresh()
        self.bar.bind(size=self._fit_bar)  # once: whatever is bound to something that stays, stays too
        Clock.schedule_interval(self._tick, CHECK_EVERY)
        self._stay_calm()
        self._go_on_fetching()
        hello = lambda: Clock.schedule_once(self._say_hello, 1)  # after the first screen is there
        if self.phone:
            self.phone.on_screen_asked(self._screen_asked)
            self.phone.ask_first(hello)
        else:
            hello()
        return self.root_box

    def _stay_calm(self):
        """Leave what can wait for moments when nobody waits."""
        self.calm = calm = Calm(self._is_moving)
        Window.bind(on_touch_down=calm.down, on_touch_up=calm.up, on_touch_move=calm.touched, on_textinput=calm.touched, on_key_down=calm.touched)
        soon(calm.begin)
        Clock.schedule_interval(calm.look, LOOK_EVERY)
        calm.later(self.assistant.warm_up())

    def _is_moving(self):
        stages = [self.stage, *(sheet.stage for sheet in self.sheets)]
        lists = [w for w in (*self.page.children, *(s.content.scroll for s in self.sheets if isinstance(s.content, Talk))) if isinstance(w, Scroll)]
        return (self.conversation.busy or self.listener.listening or any(stage.is_changing for stage in stages)
                or any(abs(w.effect_y.velocity) > 5 for w in lists))

    def _open_store(self, like=()):
        """Open the tasks of whoever is signed in, with an assistant that knows only them. like: settings for a new file."""
        file = self.accounts.database
        is_new = not file.exists()
        self.store, self.chat, self.current = Store(file), [], "tasks"
        for name, value in dict(like).items() if is_new else ():
            self.store.set(name, value)
        self.assistant = Assistant(self.store, self.clock, self.device)

        @mainthread
        def back(job):
            if self.conversation is talk:  # else the answer is for someone who has signed out
                job()

        talk = self.conversation = Conversation(
            self.store, self.assistant, Brain(self.store, self.clock, self.device),
            work=lambda job: threading.Thread(target=job, daemon=True).start(), back=back, talker=self._talker,
            **({"connect": self._connect} if self._connect else {}))
        talk.partly = self._partly
        self.screens = {s.name: s for s in (TasksScreen(self), CalendarScreen(self), ProjectsScreen(self), SettingsScreen(self))}

    def change_person(self, change, throw_away=False):
        """change() signs someone in or out, or raises ValueError. After it, every screen belongs to the new person."""
        came = change()
        self._stop_listening()
        self.speaker.stop()
        while self.banners:
            self.banners[0].gone()
        looks = {name: self.store.get(name) for name in ("language", "background", "speak")}
        self.store.close()
        if throw_away:
            came.unlink(missing_ok=True)
        self._open_store(looks)
        self.refresh()
        return came

    def open_sign_in(self):
        """The panel to sign in, create an account or switch."""
        self._asked_who = True
        return self.open_panel(SignIn(self))

    def welcome(self):
        """Someone has just signed in."""
        self.close_all()
        Clock.schedule_once(self._say_hello, 1)

    def _screen_asked(self, name, heard=None):
        """The home screen microphone wants this screen. heard: guesses or sound that it could not get answered."""
        def show(_):
            self.close_all()
            if name == "ears":  # it could not hear without them, and the button said how big they are
                self.store.set("complete_told", False)  # the card shows how far it is
                self.go("tasks")
                self.downloads.get("voices")
            elif name != "talk":
                self.screens["projects"].open_id = None
                self.go(name if place(name)[0] in self.screens else "tasks")
            elif heard is None:
                self.open_talk()
            else:
                self._open(Talk(self), .82)
                self._answer_heard(heard)

        Clock.schedule_once(show, 0)

    def _answer_heard(self, heard):
        self._set_up_ears()
        if isinstance(heard, list):
            self.hear(self.listener.hints.choose(heard), spoken=True)
            return
        self._talk.show("thinking")

        def work():
            try:
                self._on_words(self.listener.write_down(heard))
            except Exception as problem:
                self._on_mic_problem(str(problem))

        threading.Thread(target=work, daemon=True).start()

    def on_stop(self):
        self.calm.end()
        if self._talker:
            self._talker.end()
        self.speaker.close()
        self.store.close()

    def on_pause(self):
        self._stop_listening()
        if self._talker and self._talker.is_open:  # it needs a lot of memory, and opens again in a second or two
            threading.Thread(target=self._talker.close, daemon=True).start()
        return True

    def on_resume(self):
        Clock.schedule_once(self._back_again, 0)  # Android gives the surface to draw on back just after this. Drawing now would crash
        Clock.schedule_once(self._say_hello, 1)

    def _back_again(self, _):
        if self.phone:
            self.phone.follow_wake()
        self._go_on_fetching()
        self._draw_screen()  # the home screen microphone may have changed something
        if self._talk:
            self.conversation.get_ready()

    def open_settings(self, *_):
        return False  # F1 would open Kivy's own settings page

    def _key(self, window, key, *_):
        if key != 27:  # Escape, or Back on a phone
            return False
        if self.sheets:
            self.close()
        elif self.current == "projects" and self.screens["projects"].open_id:
            self.screens["projects"].show(None)
        elif self.current != "tasks":
            self.go("tasks")
        else:
            return False
        return True

    # ------------------------------------------------ screens

    def refresh(self, slide=0):
        """Draw the current screen again from what is stored, softly. slide: it comes in from the left (-1) or right (1)."""
        if self._talk and self._drawn_with == self._style():  # it covers the screen, which is drawn when it closes
            self._use_style()
            self.softly(self._talk.draw)
            self._tell_phone()
            return
        draw = self._draw_screen
        if self.sheets:  # something of it may be on the panel on top too
            draw = lambda: self.softly(self._draw_screen)
        self.stage.change(draw, self.page, slide)

    def softly(self, do):
        """Call do(), which changes something on the panel on top, and blend from the old look to the new."""
        (self.sheets[-1].stage if self.sheets else self.stage).change(do)

    def _style(self):
        return self.store.get("language"), self.store.get("background")

    def _use_style(self):
        self._drawn_with = language, background = self._style()
        lang.use(language)
        look.use(background)

    def _draw_screen(self):
        self._use_style()
        self.store.roll_repeats(self.clock().date())
        self._seen = self._looks_like()
        Window.clearcolor = look.page
        self.backdrop.draw()
        self.conversation.look_at(self.screens["projects"].open_id if self.current == "projects" else None)
        old = self._scroll_place()
        self.made_before = self.page.children[0].made if old and old[0] == self.current and self.page.children else 0
        parts = [part for part in self.screens[self.current].build() if part]
        self.page.clear_widgets()
        for part in parts:
            self.page.add_widget(part)
        self.draw_bar()
        if old and old[0] == self.current:  # stay at the same place after a change
            self._going_back = old
            soon(lambda: self._scroll_back(parts[-1], old))
        if self._talk:
            self._talk.draw()
        self._tell_phone()

    def _tell_phone(self):
        if self.phone:
            self.phone.update(self.store, self.clock(), {n: getattr(look, n) for n in ("card", "ink", "action", "on_action")},
                              self.listens_for, self.assistant.hints().listen_for(self.listens_for))

    def _turn_to(self, name):
        """The next time it is drawn it is this screen. "projects/3" is one project, and "projects" all of them."""
        self.current, project = place(name)
        if self.current == "projects":
            self.screens["projects"].open_id = project

    def go(self, name):
        before, now = self.current, place(name)[0]
        if name == "projects" and before != "projects":
            self.current = name  # the project that was open there still is
        else:
            self._turn_to(name)
        self.refresh((TABS.index(now) > TABS.index(before)) - (TABS.index(now) < TABS.index(before)))

    def _scroll_place(self):
        """(screen, how far down it was scrolled), before it is drawn again."""
        if self._going_back and self._going_back[0] == self.current:
            return self._going_back  # drawn again before it could get there
        scroll = self.page.children[0] if self.page.children else None
        if scroll and self._drawn == self.current:
            return self.current, (1 - scroll.scroll_y) * max(0, scroll.children[0].height - scroll.height)
        self._drawn = self.current

    def _scroll_back(self, scroll, place):
        if self._going_back is not place or not scroll.parent:
            return
        self._going_back = None
        hidden = scroll.children[0].height - scroll.height if scroll.children else 0
        scroll.scroll_y = 1 - min(1, place[1] / hidden) if hidden > 0 else 1

    _drawn = _going_back = _drawn_with = None
    made_before = 0  # how much of a long page there was, before it is drawn again (see kit.Scroll)

    def draw_bar(self):
        self.bar.clear_widgets()
        self._tabs = self._bottom_bar()
        self.bar.add_widget(self._tabs)
        self.bar.add_widget(self._mic_button())
        self._fit_bar()

    def _fit_bar(self, *_):
        self._tabs.width = min(self.bar.width - dp(28), dp(520))

    def _bottom_bar(self):
        def tab(name, icon, words):
            on = self.current == name
            color = look.action if on else look.soft
            return TapColumn(centred(Icon(icon, 26, color, fill=on)), Text(words, 12, "SemiBold", color, "center"),
                             gap=1, padding=(0, 9, 0, 6), on_tap=lambda: self.go(name), label=words)

        bar = Row(tab("tasks", "tasks", t("Tasks")), tab("calendar", "calendar", t("Calendar")), Text("", size_hint_x=1.05),
                  tab("projects", "folder", t("Projects")), tab("settings", "gear", t("Settings")),
                  gap=2, padding=(8, 0), size_hint_x=None, width=0, pos_hint={"center_x": .5})
        bar.paint(look.card[:3] + [1], 26, shadow=True)
        bar.y = dp(14)
        return bar

    def _mic_button(self):
        mic = IconButton("microphone", self.open_talk, t("Talk to Bolt"), size=68, icon_size=33,
                         color=look.on_voice, back=look.voice, fill=True, shadow=True, pos_hint={"center_x": .5})
        mic.y = dp(34)
        return mic

    def show_day(self, day):
        """Open the calendar on this day."""
        slide = int(self.current != "calendar")
        self.current = "calendar"
        self.screens["calendar"].choose(day)
        self.refresh(slide)

    def section(self, section_id):
        return next(s for s in self.store.sections() if s.id == section_id)

    def project(self, project_id):
        return next((p for p in self.store.projects() if p.id == project_id), None)

    def task(self, task_id):
        try:
            return self.store.task(task_id)
        except KeyError:
            return None

    # ------------------------------------------------ panels on top

    def _open(self, content, height=1.0):
        sheet = Sheet(content, self.close, height)
        self.sheets.append(sheet)
        self.root_box.add_widget(sheet)
        self._raise_banners()
        sheet.slide_in()

    def open_panel(self, content, height=.92):
        self._open(content, height)
        return content

    def close(self):
        if self.sheets:
            self._put_away()
            self.refresh()

    def _put_away(self):
        sheet = self.sheets.pop()
        if isinstance(sheet.content, Talk):
            self._stop_listening()
        sheet.slide_out()

    def close_all(self):
        while self.sheets:
            self._put_away()
        self.refresh()

    def edit(self, task=None, **defaults):
        self._open(Editor(self, task, **defaults))

    def ask_name(self, title, name, on_save, hint="", secret=False, height=.55, extra=(), under=None, yes=""):
        """Ask for one line of text. on_save may raise ValueError with what is wrong. extra goes above it, under below it."""
        field = Field(name, hint or t("Name"), on_enter=lambda: save(), password=secret)
        problem = Text("", 15, "SemiBold", look.late)

        def save():
            try:
                on_save(field.text)
            except ValueError as wrong:
                problem.text = str(wrong)
                return
            self.close()

        self._open(self._question(title, *extra, field, problem, Button(yes or t("Save"), save, kind="delete" if yes else "main"),
                                  under=under), height)
        Clock.schedule_once(lambda _: setattr(field, "focus", True), .25)

    def ask_yes(self, title, words, yes, on_yes):
        def do():
            on_yes()
            self.close_all()

        self._open(self._question(title, Text(words, 16, color=look.soft), Button(yes, do, kind="delete"),
                                  Button(t("Keep it"), self.close, kind="quiet")), .38)

    def tell(self, words):
        self._open(self._question(words, Button(t("Okay"), self.close)), .28)

    @staticmethod
    def _question(title, *parts, under=None):
        box = BoxLayout(orientation="vertical")
        box.add_widget(Column(Text(title, 22, "ExtraBold"), *parts, gap=14, padding=(20, 22, 20, 20)))
        box.add_widget(under or FloatLayout())
        return box

    # ------------------------------------------------ talking

    def speak(self, words, always=False):
        if always or self.store.get("speak"):
            self.speaker.stop()
            self.speaker.say(words)

    def _say_hello(self, _=None):
        """The assistant speaks first: it introduces itself once, and after that says hello once a day."""
        today = self.clock().date().isoformat()
        if self.accounts.emails and not self.accounts.email and not self._asked_who and not self.sheets:
            self.open_sign_in()
            return
        if self.store.get("greeted") == today or not self.store.get("hello") or self.sheets:
            return
        self.store.set("greeted", today)
        quiet = self.phone and self.phone.is_quiet()
        if any(r.kind == "morning" for r in due_now(self.store, self.clock())):
            return  # which tells the same, and more, in a moment (see _tick)
        if self.store.get("met"):
            if not quiet:
                self.speak(self.assistant.hello().text)
            return
        self.store.set("met", True)
        reply = self.assistant.introduction()
        self.chat.append(("assistant", reply.text, reply))
        self.offers = set() if self.listener.ready else {"voices"}
        self._open(Talk(self), .82)
        if not quiet:
            self.speak(reply.text)
            if self.listener.ready:
                self._keep_listening()

    def open_talk(self):
        """The yellow microphone: open the panel and start listening. The first time, the assistant asks what it can do."""
        self._open(Talk(self), .82)
        self.conversation.get_ready()
        if self.listener.ready:
            if self.store.get("speak") and not self.chat:
                self.speak(t("What can I do for you?"))
                self._keep_listening()
            else:
                self.listen()

    def switch_assistant(self):
        """Offline or online, from the talk panel. Without a key yet, Settings shows how to get one."""
        self._stop_listening()
        online = not self.conversation.smart
        self.store.set("smart", online)
        if online and not self.conversation.smart:
            self.current = "settings"
            self.close_all()
            soon(lambda: self.screens["settings"].show_assistant(self.page.children[0]))
        else:
            self.softly(self._talk.draw)

    @property
    def _talk(self):
        return next((s.content for s in self.sheets if isinstance(s.content, Talk)), None)

    def hear(self, words, spoken=False):
        """Something was typed or said. Do it, show the answer, and say it."""
        self._forget_listening()
        if words:
            self.chat.append(("you", words, None))
        self.conversation.hear(words, lambda reply: self._answer(reply, spoken))
        if self.conversation.busy and self._talk:
            self.softly(lambda: (self._talk.draw(), self._talk.show("thinking")))

    def _partly(self, words):
        """The beginning of a long answer: show it, and speak each sentence as soon as it is whole."""
        if not self._talk:
            return
        self._talk.so_far(words)
        whole = whole_sentences(words)
        if self.store.get("speak") and whole.startswith(self._said) and whole != self._said:
            if not self._said:
                self.speaker.stop()
            self.speaker.say(whole[len(self._said):].strip())
            self._said = whole

    def _answer(self, reply, spoken):
        said, self._said = self._said, ""
        self.chat.append(("assistant", reply.text, reply))
        self.offers = {"brain"} if reply.chat and not reply.ours and not self.conversation.talker else set()
        if self._talk:
            self.softly(lambda: self._talk.show(""))
        if reply.open:
            self._turn_to(reply.open)
            self.close_all()
        else:
            self.refresh()
        if said and reply.text.startswith(said):
            self.speaker.say(reply.text[len(said):].strip())
        else:
            self.speak(reply.text)
        self.conversation.get_ready()
        if spoken and (self.conversation.is_waiting or reply.asks or self.store.get("speak") and not reply.rest):
            self._keep_listening()

    def _keep_listening(self):
        """Wait for the voice to finish, then listen, so a talk goes on without another tap."""
        self._forget_listening()
        silent = 0

        def look(_):
            nonlocal silent
            silent = 0 if self.speaker.speaking else silent + 1
            if silent < 3:  # the last word is still in the air
                return True
            self._listen_next = None
            if self._talk and not self.listener.listening and not self.conversation.busy:
                self.listen(by_itself=True)
            return False

        self._listen_next = Clock.schedule_interval(look, .1)

    def _forget_listening(self):
        if self._listen_next:
            self._listen_next.cancel()
            self._listen_next = None

    def _stop_listening(self):
        self._forget_listening()
        self.listener.finish()

    def listen(self, by_itself=False):
        self._forget_listening()
        if self.listener.listening:
            if self._hears and monotonic() - self._hears > .5:  # else a double tap, or they were not sure that the first one had worked
                self.listener.finish()
            return
        self._by_itself, self._hears = by_itself, 0
        self.speaker.stop()
        if not self.listener.ready:
            self.offers = {"voices"}
            if self._talk:
                self.softly(self._talk.draw)
            return
        if self._talk:
            self.softly(lambda: self._talk.show("listening"))
        self._set_up_ears()
        self.listener.listen(self._on_level, self._on_words, self._on_mic_problem)
        self._stay_awake()

    def _stay_awake(self):
        """A phone that goes to sleep stops the download, and closes the microphone in the middle of a sentence."""
        Window.allow_screensaver = not (self.downloads.busy or self.listener.listening)

    def _set_up_ears(self):
        ears = self.listener
        ears.hints, ears.live, ears.patience = self.assistant.hints(), self.listens_for or None, self.store.get("patience")
        ears.online = self.conversation.write_down if self.conversation.ears == "online" else None
        ears.on_part, ears.on_language = self._on_part, self._on_language

    @property
    def ear_language(self):
        """The language the phone's speech service listens for: it can do only one at a time."""
        return self.store.get("ear_language") or self.store.get("language")

    @property
    def listens_for(self):
        """The same, but "" when that service does not listen."""
        return self.ear_language if self.phone and self.phone.can_hear and self.conversation.ears == "phone" else ""

    def listen_for(self, language):
        """The other language was tapped while listening: start again with it."""
        self.store.set("ear_language", language)

        @mainthread
        def again():
            if self._talk:
                self.listen(self._by_itself)

        self.listener.drop(again)

    @mainthread
    def _on_part(self, words):
        self._hears = self._hears or monotonic()
        if self._talk:
            self._talk.heard(words)

    @mainthread
    def _on_language(self, language):
        self.store.set("ear_language", language)
        if self._talk:
            self._talk.show("listening")

    @mainthread
    def _on_level(self, level):
        if self._talk:
            self._talk.level(level)

    @mainthread
    def _on_words(self, words):
        self._stay_awake()
        if not self._talk:
            return
        if self._by_itself and not words.strip():  # nobody went on talking, so the talk is over
            self.softly(lambda: self._talk.show(""))
            return
        self.softly(lambda: self._talk.show(""))
        self.hear(words, spoken=True)

    @mainthread
    def _on_mic_problem(self, problem):
        self._stay_awake()
        if problem in (t(NO_EARS), t(NO_ANSWER)):
            words, self.offers = problem, {"voices"}
        else:
            words = t("I can't use the microphone: {problem}", problem=problem)
        self.chat.append(("assistant", words, Reply(words)))
        if self._talk:
            self.softly(lambda: (self._talk.show(""), self._talk.draw()))

    # ------------------------------------------------ Bolt's own ears, voice and brain

    def _missing(self, kind):
        """{folder: pack} still to download."""
        if kind == "brain":
            return self.phone.missing_brain() if self.phone else {}
        return missing({**self.listener.packs, **(self.speaker.bangla.packs if self.speaker.bangla else {})})

    def _keep_asked(self, kinds):
        for kind in kinds:
            self.store.set(f"get_{kind}", True)

    def _go_on_fetching(self):
        """The phone may have closed the app in the middle of a download. Only where it costs nothing, because nobody asked just now."""
        if self.phone and self.phone.is_free():
            self.downloads.go_on([kind for kind in KINDS if self.store.get(f"get_{kind}")])

    @mainthread
    def _files_came(self):
        """Some of it is there now, or broke off."""
        self._stay_awake()
        if self.phone and self.phone.find_brain():
            self._talker = self.phone.talker
            self.conversation.lend(self._talker)
            self.conversation.get_ready()  # the first time takes longest, so begin with it now
        Clock.schedule_once(lambda _: self.refresh(), .5)  # the home screen microphone has to know too

    # ------------------------------------------------ reminders

    def _looks_like(self):
        """Changes when time passing changes what the screen should say."""
        return self.assistant.headline(), self.clock().date()

    def _tick(self, _):
        now = self.clock()
        if self._looks_like() != self._seen and not self.sheets:
            self.refresh()
        if self.listener.listening:
            return  # do not talk over the person; the reminder waits a moment
        ready = due_now(self.store, now)
        if not ready:
            return
        words = [spoken_text(r, now) for r in ready]
        for r, text in zip(ready, words):
            self.store.mark_said(r)
            self._banner(r, text)
        if not self.phone:  # there the alarm speaks, whether the app is open or not (see phone.py)
            self.speak(" ".join(words))

    def _banner(self, reminder, words):
        """The yellow note that drops in with a reminder."""
        def gone(*_):
            if note not in self.banners:
                return
            self.banners.remove(note)
            self.root_box.remove_widget(note)
            self._raise_banners()

        def show():
            gone()
            self.close_all()
            self.go("tasks")

        def done():
            if self.task(reminder.task.id):
                self.store.set_done(reminder.task.id, True, now=self.clock())
            gone()
            self.refresh()

        first, *lines = words.split("\n")  # all tasks of a morning are a list
        if len(lines) > SHOW_TASKS + 1:
            lines = [*lines[:SHOW_TASKS], t("{n} more", n=len(lines) - SHOW_TASKS)]
        note = Column(
            Row(Icon("bell", 26, look.on_voice, fill=True), Text(first, 18, "ExtraBold", look.on_voice), gap=12),
            *([Column(*[Text(line, 16, color=look.on_voice) for line in lines], gap=3)] if lines else []),
            Row(_note_button(t("Mark done"), done, True) if reminder.task else _note_button(t("Show"), show, True), _note_button(t("Okay"), gone, False), gap=10),
            gap=14, padding=(16, 16, 16, 14), color=look.voice, radius=20,
            size_hint_x=None)
        note.gone = gone
        while len(self.banners) >= MOST_NOTES:
            self.banners[0].gone()
        self.banners.append(note)
        self.root_box.add_widget(note)
        note.bind(height=lambda *_: self._raise_banners())
        self._raise_banners()
        note.opacity = 0
        soon(lambda: Animation(opacity=1, d=.25).start(note))
        Clock.schedule_once(gone, SHOW_REMINDER)

    def _raise_banners(self):
        """Keep reminder notes above everything, one under the other."""
        y = self.root_box.height - dp(14)
        for note in self.banners:
            if self.root_box.children[0] is not note:
                self.root_box.remove_widget(note)
                self.root_box.add_widget(note)
            note.width = min(self.root_box.width - dp(24), dp(520))
            note.center_x = self.root_box.center_x
            y -= note.height
            note.y = y
            y -= dp(8)


def _note_button(words, on_tap, strong):
    holder = FloatLayout()
    ink = look.voice if strong else look.on_voice
    holder.add_widget(Word(words, 16, "SemiBold", ink, pos_hint={"center_x": .5, "center_y": .5}))
    return TapRow(holder, on_tap=on_tap, label=words, height=dp(46), radius=13,
                  color=look.on_voice if strong else None, outline=look.on_voice)
