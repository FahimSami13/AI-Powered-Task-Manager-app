"""The downloads that make Bolt complete: how far they are, and the buttons that start them."""

from kivy.clock import Clock

from ..downloads import KINDS
from ..lang import t
from .kit import Bar, Button, Card, Column, Pill, Text, Wrap
from .look import look


class Files(Column):
    """kinds: "voices" (its own ears and Bangla voice) and "brain", or one of them."""

    def __init__(self, app, *kinds):
        super().__init__(gap=10)
        self.app, self.kinds, self._shown = app, kinds, None
        self._look()
        self._timer = Clock.schedule_interval(self._look, .2)
        self.bind(parent=lambda _, parent: None if parent else self._timer.cancel())

    def _look(self, *_):
        files = self.app.downloads
        missing = [kind for kind in self.kinds if files.left(kind)]
        now = "busy" if any(files.is_getting(kind) for kind in missing) else (*missing, files.problem)
        if now != self._shown:
            self._shown = now
            self.clear_widgets()
            if now == "busy":
                self.bar = Bar(0, look.action)
                self.add_widget(Text(t("Getting Bolt's files…"), 16, "SemiBold"))
                self.add_widget(self.bar)
                self.add_widget(Text(t("Please keep this app open. If it breaks off, it goes on from there the next time."), 15, color=look.soft))
            elif missing:
                self._offer(missing)
            else:
                self.add_widget(Text(t("Ready. Bolt can talk with you about anything, with no internet.") if self.kinds == ("brain",) else
                                     t("Ready. It understands and speaks English and Bangla with no internet."), 16, color=look.soft))
        if now == "busy":
            self.bar.part = files.part
            self.bar.draw()

    def _offer(self, missing):
        files, size = self.app.downloads, self.app.downloads.size(*missing)
        if len(missing) > 1:
            why = t("This app is small, so that you can share it easily. One download makes Bolt complete: a brain to talk with you about "
                    "anything, and its own ears and voice. All of it works without internet afterwards.")
            button = t("Get it all ({n})", n=size)
        elif missing == ["brain"]:
            why = t("With its own brain, Bolt talks with you about anything, without internet. One download of {n}, best on Wi-Fi.", n=size)
            button = t("Get Bolt's brain")
        elif self.app.listener.ready:
            why = t("I hear you already, with internet. One download of {n}, best on Wi-Fi, and I hear and speak English and "
                    "Bangla without internet too.", n=size)
            button = t("Get the voice files")
        else:
            why = t("To understand and speak English and Bangla, the app needs one download of {n}. After that "
                    "it works with no internet. Typing works right away.", n=size)
            button = t("Get the voice files")
        self.add_widget(Text(why, 16, color=look.soft))
        if files.problem:
            self.add_widget(Text(files.problem, 15, "SemiBold", look.late))
        self.add_widget(Button(button, lambda: files.get(*missing), icon="download"))
        if len(missing) > 1:
            self.add_widget(Wrap(Pill(t("Only ears and voice ({n})", n=files.size("voices")), lambda: files.get("voices"), icon="microphone")))


def complete_card(app):
    """On the first page of the phone app, until all is there or they don't want it."""
    files = app.downloads
    if not app.phone or app.store.get("complete_told") or not files.left(*KINDS):
        return None

    def told():
        app.store.set("complete_told", True)
        app.refresh()

    return Card(Files(app, *KINDS), Wrap(Pill(t("Okay") if files.busy else t("Later"), told)), title=t("Make Bolt complete"), icon="download")
