"""Settings: account, background, language, the assistant, voice and sections."""

import threading
from datetime import time

from kivy.clock import Clock
from kivy.metrics import dp

from .. import about, lang
from ..backgrounds import DARK, LIGHT, NAMES
from ..lang import group_name, t
from ..conversation import keep_key, verdict
from ..reminders import day_only_time, spoken_text, switch_morning, this_morning
from ..services import SERVICES, Trouble, chosen, good_address, key_setting, models, really_works
from ..when import say_time
from .account import Learned, learn_switch
from .complete import Files
from .kit import (BEHIND_BAR, BackgroundChoice, Button, Card, Column, Field, Header, IconButton, Pill, Row, Scroll, Toggle,
                  Text, Wrap, section_badge)
from .look import color_of, colors, look, rgb
from .wake import settings_card

MORNINGS = [time(h, 0) for h in (6, 7, 8, 9, 10)]
PATIENCE = 3, 6, 10

def name_of(service_id):
    return SERVICES[service_id].name or t("Another")


class SettingsScreen:
    name = "settings"

    def __init__(self, app):
        self.app = app
        self.notes, self.models = {}, {}  # what we found out about each online service

    def build(self):
        wake, home = (settings_card(self.app), self._home_screen()) if self.app.phone else (None, None)
        body = Column(*filter(None, (self._account(), self._background(), self._language(), self._assistant(), wake, self._learning(), self._morning(), self._speaking(),
                                     self._listening(), home)),
                      self._sections(), self._about(), gap=14, padding=(14, 2, 14, BEHIND_BAR))
        return Header(t("Settings")), Scroll(body)

    def _set(self, key, value):
        self.app.store.set(key, value)
        self.app.refresh()

    # ------------------------------------------------ who is using the app

    def _account(self):
        app, accounts = self.app, self.app.accounts
        if not accounts.email:
            return Card(Text(t("Do you share this phone? With an account, everyone gets their own tasks, settings and assistant."),
                             15, color=look.soft),
                        Button(t("Sign in or create an account"), app.open_sign_in, icon="user"), title=t("Account"), icon="user")
        return Card(Column(Text(accounts.email, 17, "SemiBold"), Text(t("Signed in. Only your reminders come, until you sign out."), 15, color=look.soft), gap=1),
                    Wrap(Pill(t("Switch account"), app.open_sign_in, icon="people"), Pill(t("Sign out"), self._sign_out, icon="close"),
                         Pill(t("Change password"), self._change_password, icon="key"), Pill(t("New code"), self._new_code, icon="repeat"),
                         Pill(t("Delete account"), self._delete_account, icon="trash")), title=t("Account"), icon="user")

    def _sign_out(self):
        self.app.change_person(self.app.accounts.sign_out)
        self.app.open_sign_in()

    def _change_password(self):
        old = Field("", t("The password you have now"), password=True)
        self.app.ask_name(t("Change password"), "", lambda new: self.app.accounts.change_password(old.text, new),
                          hint=t("New password"), secret=True, height=.6, extra=(old,))

    def _new_code(self):
        def save(password):
            code = self.app.accounts.new_code(password)
            Clock.schedule_once(lambda _: self.app.open_sign_in().show_code(code), .3)

        self.app.ask_name(t("New code"), "", save, hint=t("Password"), secret=True, height=.6, extra=(
            Text(t("The code lets you in if you forget your password. A new one replaces the old one."), 15, color=look.soft),))

    def _delete_account(self):
        def save(password):
            self.app.change_person(lambda: self.app.accounts.delete(password), throw_away=True)

        self.app.ask_name(t("Delete account"), "", save, hint=t("Password"), secret=True, height=.6, yes=t("Delete account"), extra=(
            Text(t("All tasks and settings of {name} will be gone. This can't be undone.", name=self.app.accounts.email), 15,
                 color=look.soft),))

    # ------------------------------------------------ how it looks

    def _background(self):
        now = self.app.store.get("background")
        rows = [Row(*[BackgroundChoice(name, t(NAMES[name]), name == now, lambda name=name: self._set("background", name),
                                       rgb(colors(name)["plain"])) for name in names], gap=8)
                for names in (LIGHT[:4], LIGHT[4:], DARK[:4], DARK[4:])]
        return Card(*rows, title=t("Background"), icon="palette", gap=8)

    def _language(self):
        now = self.app.store.get("language")
        return Card(Wrap(*[Pill(name, lambda key=key: self._set("language", key), key == now, label=name)
                           for key, name in lang.LANGUAGES.items()]),
                    Text(t("You can speak to the assistant in either one, whichever you pick here."), 15, color=look.soft),
                    title=t("Language"), icon="language")

    # ------------------------------------------------ the assistant: offline or online

    def _assistant(self):
        """The offline assistant is always there. The online one is a choice, and so is whose AI it is."""
        store = self.app.store
        online, service = store.get("smart"), chosen(store)
        card = self.assistant_card = Card(Wrap(
            Pill(t("Offline"), lambda: self._set("smart", False), not online, icon="offline"),
            Pill(t("Online"), lambda: self._set("smart", True), online, icon="globe"), gap=8), title=t("Assistant"), icon="sparkle")
        if not online:
            card.add_widget(Text(t("The assistant works inside this device. It is free and needs no internet."), 15, color=look.soft))
            if self.app.phone and (self.app.phone.talker or self.app.downloads.left("brain")):
                card.add_widget(Files(self.app, "brain"))
            return card
        card.add_widget(Text(t("An AI on the internet answers. It understands anything you say, and can use your calendar, "
                               "contacts and Google. When there is no internet, the offline assistant answers."), 15, color=look.soft))
        card.add_widget(Column(Text(t("Whose AI?"), 17, "SemiBold"), Wrap(
            *[Pill(name_of(s), lambda s=s: self._set("service", s), s == service.id) for s in SERVICES]), gap=7))
        name = service.name or t("Another AI")
        if not service.ready:
            card.add_widget(Button(t("Add your {name} key", name=name) if service.id != "other" else t("Connect another AI"),
                                   self._ask_key, icon="key"))
            card.add_widget(Text(t("Until you do, the offline assistant answers."), 15, color=look.soft))
            return card
        card.add_widget(Column(Text(t("Model: {name}", name=service.model or t("the best one")), 16, "SemiBold"),
                               Text(self.notes.get(service.id, ""), 15, color=look.soft), gap=1))
        card.add_widget(Wrap(Pill(t("Try it now"), self._check, icon="repeat"), Pill(t("Change the model"), self._ask_model, icon="sparkle"),
                             Pill(t("Change the key") if service.id != "other" else t("Change"), self._ask_key, icon="key"),
                             Pill(t("Remove the key") if service.id != "other" else t("Remove"), self._forget, icon="trash")))
        card.add_widget(Text(t("Each question goes to {name}, with the tasks needed to answer it. {name} may charge you a little.",
                               name=name), 14, color=look.soft))
        return card

    def show_assistant(self, page):
        """Bring the assistant's card into view."""
        page.scroll_to(self.assistant_card, padding=dp(90), animate=False)

    def _learning(self):
        return Card(learn_switch(self.app, lambda on: self._set("learn", on)),
                    Text(t("The offline assistant gets to know you, and only on this device."), 15, color=look.soft),
                    Button(t("What I've learned"), lambda: self.app.open_panel(Learned(self.app)), icon="star", kind="quiet"),
                    title=t("Learning"), icon="book")

    def _forget(self):
        store, service = self.app.store, chosen(self.app.store)
        store.set(key_setting(service.id), "")
        if service.id == "other":
            store.set("address_other", "")
        self.notes.pop(service.id, None)
        self.app.refresh()

    def _ask_key(self):
        service = chosen(self.app.store)

        def save(key):
            keep_key(self.app.store, key)
            self._check()

        if service.id == "other":
            self._ask_other()
            return
        self.app.ask_name(t("Your {name} key", name=service.name), "", save, hint=t("Key"), secret=True, height=.75,
                          extra=(Text(t("Sign in on the page of {name}, make an API key, and paste it here. Add a little credit there too: "
                                        "a monthly plan does not count for apps. The key is kept on this device only.", name=service.name),
                                      15, color=look.soft),
                                 Button(t("Open the page of {name}", name=service.name),
                                        lambda: self.app.device.show(service.keys_page), kind="quiet")))

    def _ask_other(self):
        """Any service that understands the same way of asking as ChatGPT, which is most of them."""
        store = self.app.store
        name = Field(store.get("name_other"), t("Name, for example Groq"))
        address = Field(store.get("address_other"), t("Address, https://…/v1"), input_type="url")
        model = Field(store.get("model_other"), t("Model"))

        def save(key):
            if not name.text.strip() or not model.text.strip():
                raise ValueError(t("Please fill in the name, the address and the model."))
            try:
                where = good_address(address.text)
            except ValueError:
                raise ValueError(t("That address doesn't look right. It starts with https://."))
            for what, value in (("name", name.text.strip()), ("address", where), ("model", model.text.strip()),
                                ("key", "".join(key.split()))):
                store.set(f"{what}_other", value)
            self._check()

        self.app.ask_name(t("Connect another AI"), store.get("key_other"), save, hint=t("Key"), secret=True, height=.92, extra=(
            Text(t("For example Groq, DeepSeek, Mistral, OpenRouter, or an AI on your own computer. Their website shows the "
                   "address for “OpenAI compatible” use, and the names of their models."), 15, color=look.soft), name, address, model))

    def _check(self):
        """Ask the service a real question, in the way the assistant does. Its list of models alone says nothing about credit."""
        store, service = self.app.store, chosen(self.app.store)
        self.notes[service.id] = t("Asking {name} a question to try the key…", name=service.name)

        def done(model, problem):
            if model and model != service.model and store is self.app.store and service.id != "other":
                store.set(f"model_{service.id}", model)  # the key does not have the usual one
            self.notes[service.id] = verdict(service, problem, model)
            if self.app.current == "settings" and not self.app.sheets:
                self.app.refresh()

        self._away(lambda: really_works(service), done)
        if not self.app.sheets:
            self.app.refresh()

    @staticmethod
    def _away(job, then):
        """Do something slow without stopping the screen. then(its result, None), or then(None, the Trouble)."""
        def work():
            try:
                came, problem = job(), None
            except Trouble as trouble:
                came, problem = None, trouble
            Clock.schedule_once(lambda _: then(came, problem), 0)

        threading.Thread(target=work, daemon=True).start()

    def _ask_model(self):
        store, service = self.app.store, chosen(self.app.store)
        listed = Wrap(gap=8)

        def save(name):
            if name.strip() or service.id != "other":  # empty is the usual one again
                store.set(f"model_{service.id}", name.strip())
                self.notes.pop(service.id, None)

        def show(found, _=None):
            self.models[service.id] = found = found or []
            listed.clear_widgets()
            for name in found:
                listed.add_widget(Pill(name, lambda name=name: (save(name), self.app.close()), name == service.model))

        self.app.ask_name(t("Change the model"), service.model, save, hint=t("Model"), height=.85,
                          under=Scroll(Column(listed, padding=(20, 0, 20, 20))))
        if self.models.get(service.id):
            show(self.models[service.id])
        else:
            self._away(lambda: models(service), show)

    # ------------------------------------------------ voice

    def _speaking(self):
        store = self.app.store
        out_loud = Row(Column(Text(t("Speak out loud"), 17, "SemiBold"),
                              Text(t("Says reminders 1 hour before and when a task is due."), 15, color=look.soft), gap=1),
                       Toggle(store.get("speak"), lambda on: self._set("speak", on), t("Speak out loud")), gap=14)
        hello = Row(Column(Text(t("Say hello"), 17, "SemiBold"),
                           Text(t("Tells you about your day when you open the app for the first time each day."), 15, color=look.soft), gap=1),
                    Toggle(store.get("hello"), lambda on: self._set("hello", on), t("Say hello")), gap=14)
        card = Card(out_loud, hello, title=t("Voice"), icon="speaker")
        if self.app.speaker.problem:
            card.add_widget(Text(self.app.speaker.problem, 15, "SemiBold", look.late))
        card.add_widget(Wrap(
            Pill(t("Hear it in English"), lambda: self.app.speak("Hello. I'll tell you when something is due.", always=True), icon="speaker"),
            Pill(t("Hear it in Bangla"), lambda: self.app.speak("হ্যালো। কোনো কাজের সময় হলে আমি আপনাকে বলে দেব।", always=True), icon="speaker")))
        return card

    def _morning(self):
        """Reading out all tasks of the day every morning: on or off, and when."""
        app, store = self.app, self.app.store

        def change(**what):
            switch_morning(store, app.clock(), **what)
            app.refresh()

        name, on, chosen = t("Read out my day every morning"), store.get("morning"), day_only_time(store)
        times = Wrap(*[Pill(say_time(at), lambda at=at: change(at=at), chosen=at == chosen) for at in sorted({*MORNINGS, chosen})])
        card = Card(Row(Column(Text(name, 17, "SemiBold"),
                               Text(t("Bolt reads all your tasks of the day by itself, also when the app is closed."), 15, color=look.soft), gap=1),
                        Toggle(on, lambda on: change(on=on), name), gap=14), title=t("Every morning"), icon="calendar")
        if on:
            card.add_widget(Column(Text(t("Every day at"), 15, color=look.soft), times, gap=7))
            card.add_widget(Wrap(Pill(t("Hear it now"), lambda: app.speak(spoken_text(this_morning(store, app.clock()), app.clock()), always=True), icon="speaker")))
        else:
            card.add_widget(Column(Text(t("Tasks with a day but no time"), 17, "SemiBold"),
                                   Text(t("Mention them in the morning at"), 15, color=look.soft), times, gap=7))
        return card

    def _listening(self):
        app, store = self.app, self.app.store
        if not (app.phone and app.phone.can_hear):
            return Card(Files(app, "voices"), self._patience(), title=t("Listening with no internet"), icon="microphone")
        if app.conversation.ears == "online":
            return Card(Text(t("{name} listens to you too, in any language. Your voice goes there when you talk. With no internet, I listen on my own.",
                               name=app.conversation.smart.name), 15, color=look.soft), self._patience(), Files(app, "voices"), title=t("Listening"), icon="microphone")
        name, on = t("Use the phone's own speech service"), store.get("phone_ears")
        card = Card(Row(Column(Text(name, 17, "SemiBold"),
                               Text(t("It understands free speech much better. Your voice goes to its maker, usually Google. Switch it off to keep "
                                      "your voice on this device; I then understand less."), 15, color=look.soft), gap=1),
                        Toggle(on, lambda on: self._set("phone_ears", on), name), gap=14), title=t("Listening"), icon="microphone")
        if on:
            card.add_widget(Column(Text(t("I listen for"), 17, "SemiBold"), Wrap(
                *[Pill(label, lambda key=key: self._set("ear_language", key), key == app.ear_language, label=label)
                  for key, label in lang.LANGUAGES.items()]), gap=7))
        card.add_widget(self._patience())
        card.add_widget(Files(app, "voices"))
        return card

    def _patience(self):
        """How long it waits when somebody stops to think."""
        now = self.app.store.get("patience")
        return Column(Text(t("When you pause, I wait"), 17, "SemiBold"),
                      Text(t("Tap the microphone when you have finished, and I answer at once."), 15, color=look.soft),
                      Wrap(*[Pill(t("{n} seconds", n=lang.digits(n)), lambda n=n: self._set("patience", n), n == now) for n in PATIENCE]), gap=7)

    def _home_screen(self):
        def add():
            if not self.app.phone.add_widget():
                self.app.tell(t("Hold a finger on the home screen, choose Widgets, and pick Task Manager."))

        return Card(Text(t("Put a microphone on the home screen and add tasks without opening the app."), 15, color=look.soft),
                    Button(t("Add the microphone"), add, icon="microphone"), title=t("Home screen"), icon="house")

    # ------------------------------------------------ sections

    def _sections(self):
        app = self.app
        card = Card(title=t("Sections"), icon="tag", gap=8)
        for s in app.store.sections():
            card.add_widget(Row(
                section_badge(s, color_of(s), 36), Text(group_name(s), 17, "SemiBold"),
                IconButton("pencil", lambda s=s: app.ask_name(
                    t("Rename section"), group_name(s), lambda name: app.store.rename_section(s.id, name)),
                    t("Rename {name}", name=group_name(s)), icon_size=20, color=look.soft),
                IconButton("trash", lambda s=s: self._delete(s), t("Delete {title}", title=group_name(s)), icon_size=20, color=look.soft),
                gap=8))
        card.add_widget(Button(t("New section"), lambda: app.ask_name(t("New section"), "", app.store.add_section),
                               icon="plus", kind="quiet"))
        return card

    def _delete(self, section):
        others = [s for s in self.app.store.sections() if s.id != section.id]
        if not others:
            self.app.tell(t("Keep at least one section."))
            return
        self.app.ask_yes(t("Delete {title}?", title=group_name(section)),
                         t("Its tasks will move to {name}.", name=group_name(others[0])), t("Delete section"),
                         lambda: self.app.store.delete_section(section.id))

    def _about(self):
        talks = [Text(t("Talks without internet with Gemma, a language model by Google that was changed for this app. "
                        "Gemma Terms of Use: ai.google.dev/gemma/terms"), 13, color=look.soft)] if self.app.conversation.talker else []
        return Card(Column(Text(t("Task Manager"), 17, "SemiBold"),
                           Text(t("Version {n}", n=lang.digits(about.VERSION)), 15, color=look.soft), gap=0),
                    Column(Text(t("Developed by"), 15, color=look.soft), Text(about.DEVELOPER, 17, "SemiBold"), gap=0),
                    Text(t("Your tasks are kept on this device."), 15, color=look.soft), *talks, title=t("About"), icon="info", gap=12)
