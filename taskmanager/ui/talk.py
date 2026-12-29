"""The assistant's panel: talk or type, and see the answer."""

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget

from .. import about
from ..downloads import KINDS
from ..lang import LANGUAGES, t
from .complete import Files
from .kit import Badge, Column, Field, IconButton, Orb, Pill, Row, Scroll, Text, Wrap, centred, together
from .look import look
from .tasks import task_list

MOST_CARDS = 20
LATEST = 30  # so many messages of a long talk are drawn, and more with a tap


class Talk(BoxLayout):
    def __init__(self, app):
        super().__init__(orientation="vertical")
        self.app = app
        self._shown, self._below = LATEST, None
        self.state = ""  # "listening", "thinking" or ""
        self.talk = Column(gap=12, padding=(18, 4, 18, 14))
        self.scroll = Scroll(self.talk)
        self.typing = Field(hint=t("Type here"), on_enter=self._send)
        self.mic = IconButton("microphone", app.listen, t("Talk"), size=58, icon_size=29,
                              color=look.on_voice, back=look.voice, fill=True)
        self.send = IconButton("send", self._send, t("Send"), color=look.action, fill=True)
        self.orb = None
        self.head = Column()
        self.add_widget(self.head)
        self.add_widget(self.scroll)
        self.bottom = BoxLayout(size_hint_y=None)
        self.add_widget(self.bottom)
        self.show("")
        self.draw()

    def _draw_head(self):
        online = self.app.conversation.smart
        self.head.clear_widgets()
        self.head.add_widget(Row(Badge("sparkle", look.action), Column(
            Text(t(about.ASSISTANT), 19, "ExtraBold"),
            Text(t("With {name}", name=online.name) if online else t("Works with no internet"), 13, "SemiBold", look.soft), gap=0),
            Pill(t("Online") if online else t("Offline"), self.app.switch_assistant, icon="globe" if online else "offline",
                 label=t("Go offline") if online else t("Go online")),
            IconButton("close", self.app.close, t("Close")), gap=10, padding=(18, 14, 8, 8)))

    def draw(self):
        self._draw_head()
        self._coming = None  # the words of an answer that is still coming
        self.talk.clear_widgets()
        self._newest = None
        chat = self.app.chat
        first = max(0, len(chat) - self._shown)
        if first:
            self.talk.add_widget(Wrap(Pill(t("Earlier messages"), self._show_earlier, icon="clock")))
        for n, (who, words, reply) in enumerate(chat[first:], first):
            if who == "you":
                self._newest = Row(Widget(size_hint_x=.18), Column(
                    Text(words, 16, color=look.on_action), padding=(15, 10), color=look.action, radius=18))
                self.talk.add_widget(self._newest)
            else:
                self.talk.add_widget(Column(Text(words, 17, "SemiBold", look.on_voice_soft),
                                            padding=(16, 12), color=look.voice_soft, radius=18))
                if reply and n == len(chat) - 1:
                    still_there = [x for x in map(self.app.task, (x.id for x in reply.tasks)) if x]
                    if still_there:
                        self.talk.add_widget(task_list(self.app, still_there[:MOST_CARDS], on_page=True))
                    if reply.choices:
                        self.talk.add_widget(Wrap(*[Pill(c, lambda c=c: self.app.hear(c)) for c in reply.choices]))
        if not chat:
            if not self.state:
                self.talk.add_widget(centred(Orb(150, "sparkle")))
            self.talk.add_widget(Text(t("What can I do for you?"), 25, "ExtraBold", align="center"))
            self.talk.add_widget(Text(t("Speak or type, in English or Bangla."), 16, color=look.soft, align="center"))
            self.talk.add_widget(Wrap(*[Pill(e, lambda e=e: self.app.hear(e)) for e in self.app.assistant.suggestions()]))
        offers = [kind for kind in KINDS if kind in self.app.offers and self.app.downloads.left(kind)]
        if offers:
            self.talk.add_widget(Column(Files(self.app, *offers), padding=16, outline=look.line, radius=16))
        Clock.schedule_once(self._to_newest, .05)

    def _show_earlier(self):
        self._shown += LATEST
        self._below = self.scroll.scroll_y * (self.talk.height - self.scroll.height)
        self.draw()

    def _to_newest(self, *_):
        """Show the last thing said to the assistant at the top, with its answer below."""
        hidden = self.talk.height - self.scroll.height
        below, self._below = self._below, None
        if below and hidden > 0:  # earlier messages came in above: stay with the words that were on the screen
            self.scroll.scroll_y = min(1, below / hidden)
            return
        if hidden <= 0 or not self._newest:
            self.scroll.scroll_y = 1
            return
        above = self.talk.top - self._newest.top - self.talk.padding[1]
        self.scroll.scroll_y = 1 - min(1, max(0, above / hidden))

    def _send(self):
        words, self.typing.text = self.typing.text.strip(), ""
        if words:
            self.app.hear(words)

    def show(self, state):
        """Swap the bottom part: typing, or the moving orb while it listens or thinks."""
        changed, self.state = state != self.state, state
        if changed and not self.app.chat:
            self.draw()
        self.bottom.clear_widgets()
        for widget in (self.typing, self.send, self.mic):
            if widget.parent:
                widget.parent.remove_widget(widget)
        if state:
            self.orb = Orb(124, "stop" if state == "listening" else "sparkle")
            self.orb.state = state
            self.words = Text(t("One moment…") if state == "listening" else t("Thinking…"), 16, "SemiBold", look.soft, "center")
            part = Column(centred(self.orb), self.words, gap=0, padding=(14, 0, 14, 18))
            if state == "listening":
                if self.app.listens_for:
                    part.add_widget(self._languages())
                self.orb.bind(on_touch_down=lambda orb, touch: orb.collide_point(*touch.pos) and self.app.listen())
        else:
            self.orb = None
            part = Row(self.typing, self.send, self.mic, gap=6, padding=(14, 8, 14, 16))
        self.bottom.add_widget(part)
        self.bottom.height = part.height
        part.bind(height=self.bottom.setter("height"))

    def _languages(self):
        """The phone's speech service listens for one language at a time. The other one is a tap away."""
        pills = [Pill(name, lambda key=key: self.app.listen_for(key), key == self.app.listens_for, label=name)
                 for key, name in LANGUAGES.items()]
        row = BoxLayout(spacing=dp(6), size_hint=(None, None), height=pills[0].height, width=sum(p.width for p in pills) + dp(6))
        for pill in pills:
            pill.bind(width=lambda *_: setattr(row, "width", sum(p.width for p in pills) + dp(6)))
            row.add_widget(pill)
        return Column(centred(row), padding=(0, 12, 0, 0))

    def heard(self, words):
        """What was said so far, while the person is still talking. Empty when it has just begun to listen."""
        if self.state == "listening":
            self.words.text = words or t("Listening…")

    def so_far(self, words):
        """The beginning of an answer that takes a while."""
        if self._coming:
            self._coming.text = together(words)
            return
        self._coming = Text(words, 17, "SemiBold", look.on_voice_soft)
        self.talk.add_widget(Column(self._coming, padding=(16, 12), color=look.voice_soft, radius=18))
        Clock.schedule_once(self._to_newest, .05)

    def level(self, level):
        if self.orb:
            self.orb.level = level
