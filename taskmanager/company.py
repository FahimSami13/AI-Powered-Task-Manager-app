"""What the assistant answers when somebody just talks to it: about themselves (facts.py), or about anything else (chat.py)."""

import random
import re
from dataclasses import replace

from . import chat, facts, lang, ordinary
from .bangla import plain
from .lang import t
from .repeat import Repeat
from .understand import Command, capital
from .when import pull_when

_ONE_MORE = re.compile(plain(r"(?:tell me |say |give me )?(?:another|one more|more|next|a different)(?: one| joke| please)*|(?:আর|আরও|আরো) ?(?:একটা|একটি)(?: (?:বলো|শোনাও|হোক))?|আরেকটা(?: (?:বলো|শোনাও|হোক))?"), re.I)
_STARTS = r"(?:in|at|on|for|as|with|from|near|to)\b"


class Company:
    """Mixed into the assistant."""

    _said_lately = ()   # lines and jokes we used, so that we do not repeat ourselves
    _told = ""          # the joke, the story or the fact that came last
    _mood = ""          # what the last talk was about
    _greeted = False

    def _fresh(self, lines):
        """One that we did not say lately."""
        left = [line for line in lines if line not in self._said_lately] or [line for line in lines if line != self._said_lately[-1]] or list(lines)
        line = random.choice(left)
        self._said_lately = (*self._said_lately, line)[-16:]
        return line

    # ------------------------------------------------ about them

    def _do_tell(self, c, now):
        self.memory.tell(c.means, c.title)
        kept = t("I'll remember that.") + " " + facts.to_you(c.title)
        if self._several or not c.means.endswith(("birthday", "anniversary")):
            return Reply(kept)
        day, about = self._yearly(c.title, now)
        if c.means == "birthday" and day == now.date():
            kept = t("Happy birthday!") + " " + kept
        if not day or any(x.title == about for x in self.store.tasks()):
            return Reply(kept)
        ask = self._ask(t("Should I remind you every year?"), "every_year", about, day, yes_no=True)
        return replace(ask, text=f"{kept} {ask.text}")

    @staticmethod
    def _yearly(words, now):
        found = pull_when(words, now)
        about = re.split(r"(?:'s|\bis)?\s+(?:is|on)\b(?=[^']*$)", words)[0] if lang.of(words) != "bn" else found.rest
        return found.day, capital(about.strip())

    def _with_the_day_they_told(self, c, now):
        """"Remind me about my wife's birthday", when they have told us which day that is."""
        if c.day or c.repeat or not re.search(r"(?:birthday|anniversary|জন্মদিন|বার্ষিকী)$", c.title, re.I):
            return c
        for words in facts.find(facts.about(c.title), [x for x in self.store.told() if x[0].endswith(("birthday", "anniversary"))]):
            return replace(c, day=self._yearly(words, now)[0], repeat=Repeat(1, "year"))
        return c

    def _answer_every_year(self, command, text, now, about, day):
        if command.kind == "yes":
            return self._do_add(Command("add", about, day, repeat=Repeat(1, "year")), now)
        if command.kind == "no":
            return Reply(t("Okay."))

    def _do_recall(self, c, now):
        found = facts.find(c, self.store.told())
        if found:
            return Reply(" ".join(facts.to_you(words) for words in found[:5]))
        c = replace(c, means=re.sub("^all ", "name of ", c.means or ""))
        return self._ask(t("You haven't told me yet.") + " " + facts.to_you(c.title, "?"), "told", c)

    def _answer_told(self, command, text, now, asked):
        """They answer "What is your wife's name?" with "Rina"."""
        if command.kind == "no":
            return Reply(t("Okay, never mind."))
        if command.kind in ("call_me", "tell", "recall", "my_name"):
            return None
        said = self._tidy(text)
        dated = asked.means.endswith(("birthday", "anniversary")) and pull_when(said, now)
        if command.kind not in ("unknown", "is_name") and not (dated and dated.day and not dated.rest) and not re.fullmatch(r"[\d০-৯ -]+", said):
            return None
        if not said or len(said.split()) > 10 or command.means == "question":
            return None
        pattern = asked.missing[0]
        if re.match(_STARTS, said, re.I):  # "I live in {}", and they say "in Dhaka"
            pattern = re.sub(rf" {_STARTS} (?={{}})", " ", pattern)
        words = pattern.format(said)
        read = facts.read(words, now)
        return self._do_tell(read if read and read.kind == "tell" else Command("tell", words, means=asked.means), now)

    def _do_call_me(self, c, now):
        known = self.store.get("call_me")
        facts.keep_name(self.store, c.title)
        return Reply(t("Yes, I know. You are {name}.", name=c.title) if known == c.title else t("Nice to meet you, {name}. I'll remember your name.", name=c.title))

    def _do_is_name(self, c, now):
        return self._ask(t("Is {name} your name?", name=c.title), "is_name", c.title, yes_no=True)

    def _answer_is_name(self, command, text, now, name):
        if command.kind == "yes":
            return self._do_call_me(Command("call_me", name), now)
        if command.kind == "no":
            return self._ask(t("Sorry. What is your name?"), "my_name")

    def _do_my_name(self, c, now):
        if self.store.get("call_me"):
            return Reply(facts.name_told(self.store))
        return self._ask(t("You haven't told me yet.") + " " + t("What is your name?"), "my_name")

    def _answer_my_name(self, command, text, now):
        if command.kind == "no":
            return Reply(t("Okay, never mind."))
        said = self._tidy(text)
        if command.kind in ("unknown", "is_name") and command.means != "question":
            name = command.title if command.kind == "is_name" else facts.as_name(said)
            return self._do_call_me(Command("call_me", name), now) if name else None

    def _do_forget(self, c, now):
        if self.memory.unteach(c.title):
            return Reply(t("I have forgotten “{words}”.", words=c.title))
        if gone := self.memory.untell(c.title, now):
            return Reply(t("Okay, I have forgotten this: {words}", words=" ".join(gone)))
        return Reply(t("I haven't learned “{words}”. Settings shows everything I know.", words=c.title))

    # ------------------------------------------------ anything else

    def _do_talk(self, c, now):
        lines = chat.lines(c.means)
        # The language model is better in English than in Bangla. There our own words come first, as long as they are new.
        ours = lang.current() == "bn" and c.means not in ("other", "more", "agree", "opinion", "ideas", self._mood) and not set(lines) <= set(self._said_lately)
        self._mood = c.means
        if c.means == "other" and (about := ordinary.topic(c.title)):
            lines = [line.format(topic=re.sub(r"^(?:my|our)\b", "your", about)) for line in chat.lines("topic")]
        if c.means in ("opinion", "ideas") and "google" in self.device.can:
            self._wondered = c.title
            return Reply(self._fresh(lines), choices=(t("Look it up on Google"),), chat=True, ours=ours)
        return Reply(self._fresh(lines), chat=True, ours=ours or c.means == "unfunny")

    def _do_wonder(self, c, now):
        """A question about the world. A big model may know, and Google surely does."""
        if "google" not in self.device.can:
            return Reply(t("That is more than I know by myself. You can ask me about your tasks, or tell me about your day."), chat=True)
        ask = self._ask(t("That is more than I know by myself. Should I look up “{words}” on Google?", words=c.title), "google", c.title, yes_no=True)
        return replace(ask, chat=True)

    def _do_sum(self, c, now):
        return Reply(t("Nobody can divide by zero.") if c.title == "zero" else t("That makes {n}.", n=lang.digits(c.title)))

    def _do_itself(self, c, now):
        if c.means in chat.TOLD:
            self._told = c.means
            return Reply(self._fresh(chat.told(c.means)))
        return Reply(t(chat.ITSELF[c.means]))

    def _is_one_more(self, text):
        return _ONE_MORE.fullmatch(self._tidy(text)) is not None

    def _do_hello(self, c, now):
        if not self._greeted:
            return self.hello(now)
        return Reply(f"{self.greeting()}! {t('What can I do for you?')}")

    def _do_how(self, c, now):
        return Reply(t("I'm well, thank you. And how are you?"), chat=True)


from .assistant import Reply  # noqa: E402  (the two files need each other)
