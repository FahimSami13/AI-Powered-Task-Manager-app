"""Signing in with an email, and seeing what the assistant has learned."""

from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout

from ..lang import t
from .kit import Badge, Button, Column, Field, IconButton, Pill, Row, Scroll, Text, Toggle, Wrap
from .look import look


class _Panel(BoxLayout):
    """A title with a cross, and room below that scrolls."""

    def __init__(self, app):
        super().__init__(orientation="vertical")
        self.app = app

    def draw(self, title, *parts):
        self.clear_widgets()
        self.add_widget(Row(Text(title, 24, "ExtraBold"), IconButton("close", self.app.close, t("Close")), gap=8, padding=(20, 16, 10, 6)))
        self.add_widget(Scroll(Column(*parts, gap=14, padding=(20, 6, 20, 28))))


class SignIn(_Panel):
    """mode: "in" to sign in, "new" for a new account, "forgot" for a lost password, "code" to show the code once."""

    def __init__(self, app, mode=None):
        super().__init__(app)
        self.accounts, self.code = app.accounts, ""
        self.email = Field("", t("Email"), input_type="mail")
        self.password = Field("", t("Password"), password=True, on_enter=self._go)
        self.typed_code = Field("", t("Code"))
        self.problem = Text("", 15, "SemiBold", look.late)
        self._show(mode or ("in" if app.accounts.emails else "new"))

    def _show(self, mode):
        self.mode, self.problem.text = mode, ""
        for part in (self.email, self.password, self.typed_code, self.problem):
            if part.parent:
                part.parent.remove_widget(part)
        getattr(self, "_draw_" + mode)()

    def _turn(self, mode):
        self.app.softly(lambda: self._show(mode))

    def _secret(self):
        """The password, with a way to see what was typed."""
        def flip():
            self.password.password = not self.password.password
            self._turn(self.mode)

        return Row(self.password, Pill(t("Show") if self.password.password else t("Hide"), flip), gap=8)

    def _known(self):
        """The emails on this phone, so nobody has to type theirs again."""
        def choose(email):
            self.email.text = email
            self._turn(self.mode)
            Clock.schedule_once(lambda _: setattr(self.password, "focus", True), .3)

        others = [e for e in self.accounts.emails if e != self.accounts.email]
        return [Wrap(*[Pill(e, lambda e=e: choose(e), e == self.email.text, icon="user") for e in others], gap=8)] if others else []

    def _draw_in(self):
        without = [Button(t("Go on without an account"), self.app.close, kind="quiet")] if not self.accounts.email else []
        self.draw(t("Sign in"), *self._known(), self.email, self._secret(), self.problem, Button(t("Sign in"), self._go, icon="user"),
                  *without, Wrap(Pill(t("Create an account"), lambda: self._turn("new"), icon="plus"),
                                 Pill(t("I forgot my password"), lambda: self._turn("forgot"), icon="key"), gap=8))

    def _draw_new(self):
        words = [t("Everyone gets their own tasks, settings and assistant. All of it stays on this device, and no email is sent.")]
        if not self.accounts.email:
            words.append(t("The tasks you have now go into this account."))
        have = [Wrap(Pill(t("I have an account"), lambda: self._turn("in"), icon="user"))] if self.accounts.emails else []
        self.draw(t("Create an account"), Text(" ".join(words), 15, color=look.soft), self.email, self._secret(), self.problem,
                  Button(t("Create an account"), self._go, icon="plus"), *have)

    def _draw_forgot(self):
        self.draw(t("I forgot my password"),
                  Text(t("Type the code you wrote down when you made the account, and choose a new password."), 15, color=look.soft),
                  *self._known(), self.email, self.typed_code, self._secret(), self.problem,
                  Button(t("Save the new password"), self._go, icon="key"), Wrap(Pill(t("Back"), lambda: self._turn("in"), icon="left")))

    def _draw_code(self):
        self.draw(t("Write this code down"),
                  Column(Text(self.code, 40, "ExtraBold", look.on_voice_soft, "center"), padding=(10, 22), color=look.voice_soft, radius=18),
                  Text(t("It lets you in if you forget your password. Nobody can send it to you later, so keep it somewhere safe."),
                       16, color=look.soft),
                  Button(t("I have written it down"), self.app.welcome, icon="check"))

    def _go(self):
        """The big button, or Enter."""
        do = {"in": lambda: self.accounts.sign_in(self.email.text, self.password.text),
              "new": lambda: self.accounts.create(self.email.text, self.password.text),
              "forgot": lambda: self.accounts.new_password(self.email.text, self.typed_code.text, self.password.text)}[self.mode]
        try:
            code = self.app.change_person(do)
        except ValueError as problem:
            wrong = str(problem)  # Python forgets "problem" after this block, and the next line runs later
            self.app.softly(lambda: setattr(self.problem, "text", wrong))
            return
        if code:
            self.show_code(code)
        else:
            self.app.welcome()

    def show_code(self, code):
        self.code = code
        self._turn("code")


class Learned(_Panel):
    """Everything the assistant has learned, each with a way to make it forget."""

    def __init__(self, app):
        super().__init__(app)
        self._draw()

    def _draw(self):
        store, memory = self.app.store, self.app.assistant.memory
        facts = memory.facts()
        rows = [Row(Badge("sparkle", look.action, 34), Text(fact.text, 16, "SemiBold"),
                    IconButton("trash", lambda fact=fact: self._change(fact.forget), t("Forget: {words}", words=fact.text), icon_size=20,
                               color=look.soft), gap=10, padding=(12, 8, 4, 8), color=look.card_strong, radius=16) for fact in facts]
        if not rows:
            rows = [Text(t("Nothing yet. Keep using the app, and I'll learn where your tasks go, your usual times and your words."),
                         16, color=look.soft)]
        more = [Button(t("Forget everything"), self._ask, icon="trash", kind="danger")] if facts else []
        self.draw(t("What I've learned"), learn_switch(self.app, lambda on: self._change(lambda: store.set("learn", on))),
                  Column(*rows, gap=8), Text(t("You can teach me too. Say “When I say chill time, turn on dark mode”, or “Mum means Ayesha”."),
                                             15, color=look.soft), *more)

    def _change(self, do):
        do()
        self.app.softly(self._draw)

    def _ask(self):
        self.app.ask_yes(t("Forget everything?"), t("I'll start learning from the beginning. Your tasks will stay."), t("Forget everything"),
                         self.app.assistant.memory.forget_everything)


def learn_switch(app, change):
    return Row(Column(Text(t("Learn from me"), 17, "SemiBold"),
                      Text(t("Where your tasks go, your usual times, and what you ask."), 15, color=look.soft), gap=1),
               Toggle(app.store.get("learn"), change, t("Learn from me")), gap=14)
