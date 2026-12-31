"""The assistant that needs no internet: hears a sentence, does the job, and answers.

It only knows about the store and the clock, so the same code runs behind the
microphone, the text box, the home screen button and the tests. It answers in
the language it was spoken to in. What it learns about the person is in memory.py.
The online one, in ai.py, falls back to this.
"""

import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from functools import partial

from . import about, already, bangla, bangla_sense, banglish, chat, errands, facts, lang, morning, ordinary, orders, project_sense, sense
from .bangla import plain
from .agenda import is_overdue
from .backgrounds import DARK, partner
from .called import is_called, without_name
from .device import Device
from .lang import group_name, t, tn
from .match import best
from .memory import Memory, key, suggestions
from .reminders import day_only_time, greeting, reminders_for, switch_morning
from .store import Store
from .understand import Command, capital, correction, tidy, understand
from .voice.hints import Hints
from .when import When, at_time, pull_when, say_day, say_repeat

EXAMPLES = ("Add call mum tomorrow at 5 PM", "What are my dues?", "What do I have today?",
            "Take medicine every day at 9 PM", "Start a project called House move", "Turn on dark mode")

_WARM_UP = ("add buy milk tomorrow at 9", "what are my tasks today", "remind me to call my mother and buy eggs on friday", "yes",
            "start a project called shop", "what is left in the shop project", "i am so tired today", "who are you", "move milk to friday",
            "kalke bazar korte hobe", "কালকে সকাল নয়টায় ব্যাংকে যেতে হবে", "আজকে আমার কী কী কাজ আছে", "আমার মন ভালো নেই", "why is the sky blue")
_READ_ABOUT_THEM = 8
_READ_OUT, _READ_FEW = 5, 2  # how many tasks to read before "and 3 more", and for someone who likes it short
_QUESTIONS = ("list", "pending", "next", "overdue", "now", "projects")
_LEARNING = ("teach", "learned", "forget_all")  # what they tell about themselves goes to the online AI, and is kept as well: remember()
_ABOUT_THE_WORLD = r"(?:what if|why|who|whose|how (?:do|does|did|can|could|should|would|old|far|big|tall)|when (?:was|did|were)|should|shall|is|are|does|did|would|could|will|may)\b"
_SAYS_WHICH_HALF = re.compile(plain(r"\b(?:[ap]\.?m\b|morning|noon|midday|afternoon|evening|night|tonight|midnight|(?:1[3-9]|2[0-3]):\d\d|0\d:\d\d)|\d ?[ap]m\b|\b(?:in|after) \S+ (?:hour|minute)|সকাল|ভোর|দুপুর|বিকাল|বিকেল|সন্ধ্যা|রাত|পরে"), re.I)
_REMIND_ME = re.compile(r"\bremind\b|\bwake me\b|মনে করিয়ে", re.I)
_ONE_THING = sense.CERTAIN - {"add_section", "add_project"} | {"is_name", "tell", "recall", "talk", "wonder", "itself", "sum", "plan", "days", "dated", "remember", "morning"}
_TALK_LASTS = timedelta(minutes=5)  # after that, "yes" is no longer an answer to what was said
_TALK_GOES_ON = ("tell", "recall", "call_me", "my_name", "sum", "itself", "thanks", "again", "clock", "date")  # a talk is not over after these
_WAKING = re.compile(r"wake up\b|ঘুম থেকে ওঠা", re.I)  # nobody wants to be woken an hour before that
_IT = {"it", "that", "this", "that one", "this one", "the last one", "এটা", "ওটা", "সেটা", "এইটা", "ঐটা", "এটি", "ওটি", "এটাকে", "ওটাকে"}


_FIRST = {"first task", "first one", "first", "the first task", "the first one", "the first", "প্রথম কাজ", "প্রথম কাজটা", "প্রথমটা"}
_NO_NAME = {"task", "a task", "one", "some task", "one task", "another task", "the task", "this task", "that task", "one of my tasks", "something", "কাজ", "টাস্ক", "টাস্কটা", "একটা টাস্ক", "কাজটা", "কাজটি", "একটা কাজ"}


@dataclass
class Reply:
    text: str
    tasks: list = field(default_factory=list)  # shown as cards under the answer
    choices: tuple = ()                        # buttons to answer with
    open: str = ""                             # a screen to go to, or "projects/3" for one project
    rest: bool = False                         # the talk is over, so stop listening
    added: bool = False                        # it says no more than that the one task was added
    chat: bool = False                         # just talk: somebody who can really chat (talker.py) may answer it better
    ours: bool = False                         # but not this time

    @property
    def asks(self):
        """It ends with a question back, just to keep the talk going."""
        return self.chat and self.text.rstrip(" \"'”’").endswith("?")


def _sentences(*parts):
    return " ".join(p for p in parts if p)


from .company import Company  # noqa: E402  (they need Reply)
from .deeds import Deeds  # noqa: E402
from .project_deeds import Projects  # noqa: E402
from .thread import THEM, Thread  # noqa: E402


class Assistant(Thread, Company, Deeds, Projects):
    TALK_LASTS = _TALK_LASTS

    def __init__(self, store, clock=datetime.now, device=None):
        self.store = store
        self.clock = clock
        self.device = device or Device()
        self.memory = Memory(store, clock)
        self._waiting = None  # (what we asked, what we need to finish the job)
        self._it = None       # the number of the task we were just talking about
        self._guess = ""      # what we filled in ourselves for it: "time" or "place"
        self._missed = ""     # what they said when we did not understand
        self._changed = None  # the tasks before and after the last change, to undo it
        self._same_time = None  # when all of them are due
        self._same_place = None  # and where all of them go
        self._opened = None, 0  # the section or project they made or opened, and in which turn
        self._took_back = False  # just now
        self._changed_at = 0  # the turn of that last change
        self._several = False  # in the middle of a sentence with more than one command
        self._doing = None    # the command we are busy with
        self._chosen = None   # the task they picked when more than one fitted
        self._last = None     # our last answer, to say it again
        self._morning_turn = -1  # when they last asked to have the day read out every morning
        self._typed = None    # turns Bangla letters back into the English ones they typed (banglish.py)
        self.did_not_understand = False
        self._talked = None   # when we last just talked, or the language model did in our place
        self._person = "", None  # the last one of their people that they spoke about, and when
        self._wondered = ""   # the question that it answered, which Google may know better

    def warm_up(self):
        """Little steps that make it work out its rules now, so that the first sentence does not have to wait for that."""
        other = Assistant(Store(":memory:"), self.clock)  # one with nobody's tasks
        return [partial(other.hear, words) for words in _WARM_UP]

    @property
    def is_waiting(self):
        """True after the assistant has asked something and wants an answer."""
        return self._waiting is not None

    def forget(self):
        self._waiting = None

    def talked(self, text):
        """The language model has found better words than ours (conversation.py). The Reply to give."""
        self._wondered = self._doing.title if self._doing.kind == "wonder" or self._doing.means in ("opinion", "ideas") else ""
        self._waiting, self._missed, self._talked, self.did_not_understand = None, "", self.clock(), False
        with lang.talking(lang.of(text)):
            self._last = Reply(text, choices=(t("Look it up on Google"),) if self._wondered and "google" in self.device.can else (), chat=True)
        return self._last

    def _goes_on(self, text, command, now):
        """Is it part of the talk with the language model, and nothing for us?"""
        if not self._talked or now - self._talked > _TALK_LASTS or command.missing == ("google",):
            return False
        return (command.kind in ("yes", "no", "short", "brief") or command.kind == "unknown" and command.means != "question"
                or command.kind == "add" and (not command.title and not _REMIND_ME.search(text) or not (command.day or command.time) and chat.tells(text)) or chat.is_go_on(text)
                or command.kind == "done" and not command.everything and not best(command.title, self.store.tasks()))

    def latest(self, many=1):
        """The task that was added last, to show what was saved. Or the last few of them."""
        return sorted(self.store.tasks(), key=lambda x: x.id)[-many:]

    # ------------------------------------------------ hearing

    def hear(self, text):
        if is_called(text):
            return self._called(text)
        text, self._typed = banglish.read(without_name(text))
        with lang.talking(lang.of(text) if text.strip() else None):
            return self._hear(text)

    def _called(self, text):
        """Only "Hey Bolt". It says yes and listens on. Without a Bangla letter that can be either language."""
        with lang.talking("bn" if lang.of(text) == "bn" else None):
            self._last = self._question if self.is_waiting else Reply(t("Yes? What can I do for you?"), chat=True, ours=True)
        return self._last

    def _hear(self, text):
        before, count = self.store.picture(), self.store.db.total_changes
        split = bangla_sense.split if lang.of(text) == "bn" else sense.split
        now = self.clock()
        self._turn, self._step = self._turn + 1, False
        self._from_the_other()
        mine = self._mine(now)
        text, answer = self._there_already(orders.aliased(text, mine), now, mine)
        if answer:
            self._keep_the_thread(answer, text, now)
            self._last = answer
            return answer
        text = orders.apart(orders.aliased(orders.repaired(text), mine), mine)
        text = self._in_the_thread(self._with_the_person(text, now), now)
        for_all, those = project_sense.for_all(text, self.store.projects(), self._project_here(self.store.projects(), now))
        for_all, those = (orders.Place("project", for_all, ""), those) if for_all else orders.for_all(text, now, self._mine(now))
        first = self._understand(text, now)
        parts = [text] if self._goes_on(text, first, now) else facts.split(text, now, lambda words: self._understand(words, now).kind in ("hello", "how")) or ([text] if first.kind in _ONE_THING else split(text, self._stands_alone))
        if for_all and first.kind == "add":
            those = split(those, self._stands_alone)
            if len(those) == 1 or all(self._understand(x, now).kind == "add" for x in those):
                parts = those if len(those) > 1 else [text]
        reply = self._hear_one(text) if len(parts) == 1 else self._hear_several(parts, for_all)
        if self._took_back:
            self._changed, self._took_back = None, False
        elif self.store.db.total_changes != count and (after := self.store.picture()) != before:
            self._changed, self._changed_at = (before, after), self._turn
        self._keep_the_thread(reply, text, now)
        self._last = reply
        return reply

    def _with_the_person(self, text, now):
        """Who is meant by "her name is Rina"? The one they spoke about just before."""
        person, at = self._person
        if person and now - at < _TALK_LASTS and not facts.read(text, now):
            named = facts.name_the_person(text, person)
            if named != text and (facts.read(named, now) or facts.split(named, now)):
                text = named
        person = facts.person_in(text) or person
        self._person = person, now
        return text

    def remember(self, text):
        """The online AI has answered this. Keep what it tells about them, without a word."""
        now, text = self.clock(), self._with_the_person(banglish.read(without_name(text))[0], self.clock())
        for part in facts.split(text, now) or [text]:
            fact = self._understand(part, now)
            if fact.kind == "call_me":
                facts.keep_name(self.store, fact.title)
            elif fact.kind == "tell":
                self.memory.tell(fact.means, fact.title)

    def _stands_alone(self, part):
        command = self._understand(part, self.clock())
        if command.kind in ("add", "done", "delete", "move", "rename", "errand"):
            return bool(command.title or command.everything)
        return command.kind not in ("unknown", "yes", "no", "silence", "praise", "feeling", "again", "hearing", "talk", "wonder", "itself", "sum")

    def _hear_several(self, parts, place=None):
        """"Add milk and call Rahim": one after the other, without a question in between."""
        self._waiting, self._several, self._same_place = None, True, place
        timed = [c for c in (self._understand(p, self.clock()) for p in parts) if c.kind == "add" and (c.day or c.time)]
        self._same_time = timed[0] if len(timed) == 1 and len(parts) == 2 else None  # "call the plumber and pay the rent tomorrow"
        days, replies = self._days_of(parts, self.clock()), []
        try:
            for part, self._that_day in zip(parts, days):
                replies.append(self._hear_one(part))
        finally:
            self._several, self._same_place, self._that_day = False, None, None
        added = [r.tasks[0] for r in replies if r.added]
        texts = [r.text for r in replies if not r.added]
        noted = t("I'll remember that.")
        texts = [x.removeprefix(noted).strip() if any(noted in before for before in texts[:n]) else x for n, x in enumerate(texts)]
        for place in dict.fromkeys(x.project_id or -x.section_id for x in added):
            here = [x for x in added if (x.project_id or -x.section_id) == place]
            texts.append(t("Added {items} to {place}.", items=self._join([self._item(x, self.clock(), with_day=True) for x in here]),
                           place=group_name(self._place_of(here[0]))))
        last = next((r for r in replies if self.is_waiting and r is self._question), None)
        if added and self._planning(self.clock()) and not last:
            texts.append(t("What else?"))
        return Reply(_sentences(*texts), tasks=[x for r in replies for x in r.tasks], choices=last.choices if last else ())

    def _hear_one(self, text):
        now = self.clock()
        self._that_day, self._saying = self._day_meant(text, now), text
        command = self._understand(self._in_known_words(text, now), now)
        if self._wondered and chat.is_look_up(text):
            command = Command("errand", self._wondered, missing=("google",))
        elif self._goes_on(text, command, now):
            command = Command("talk", text, means="more" if chat.is_go_on(text) else "other")
        self._talked, self._wondered = self._talked if command.kind in _TALK_GOES_ON else None, ""
        self.did_not_understand = command.kind in ("unknown", "wonder")
        missed, self._missed = self._missed, text if self.did_not_understand else ""
        guess, self._guess = self._guess, ""
        reply = self._reply(command, text, now, guess)
        if self._missed and reply.tasks:  # it was a better time for the last task
            self.did_not_understand, self._missed = False, ""
        if reply.chat and not self.is_waiting:
            self._talked = now  # "yes" and "football" are answers to it now
        if self._doing.project and self._doing.project.id in {p.id for p in self.store.projects()}:
            self._about = self._doing.project.id, now
        if len(reply.tasks) == 1:
            self._it = reply.tasks[0].id
        elif command.kind not in ("yes", "no"):
            same = command.kind == "errand" and text.strip(" .!?।").casefold()  # "call the bank", which is a task of theirs too
            self._it = next((x.id for x in self.store.tasks() if x.title.casefold() == same), None) if same else None
        if command.kind in _QUESTIONS and not self.is_waiting:
            self.memory.note_question(text)
            reply = self._ask_if_that_was_it(reply, missed, text)
        return reply

    def _mine(self, now):
        lately = now - timedelta(days=30)
        ticked = [x for x, at in self.store.finished(50) if at >= lately]
        projects = self.store.projects()
        return sense.Mine(self.store.tasks(), self.store.sections(), projects, ticked, self._project_here(projects, now), self._there())

    def look_at(self, project_id):
        """This project is open on the screen now, or None."""
        if self.here and not project_id:  # they left it
            self._opened = None, 0
        self.here = project_id

    def _there(self):
        """The section or project they made or opened just before, where the next task goes."""
        place, turn = self._opened
        groups = place and turn >= self._turn - 1 and getattr(self.store, place.kind + "s")() or ()
        return next((orders.Place(place.kind, g, "") for g in groups if g.id == place.group.id), None)

    def hints(self):
        """What the ears may expect to hear now. The listener uses it in another thread, so it no longer needs the store."""
        now = self.clock()
        mine, taught = self._mine(now), {key(said) for said, _ in self.store.taught()}
        told = self.store.told()

        def makes_sense(text):
            if is_called(text):
                return 2
            text = banglish.read(without_name(text))[0]
            command = self._read(text, now, mine, told)
            if key(text) in taught or command.kind not in ("unknown", "talk", "wonder"):
                return 2
            return int(command.kind != "unknown" and command.means != "other" or command.means == "question")

        newest = sorted(mine.tasks, key=lambda x: -x.id)
        return Hints([about.ASSISTANT, *(x.title for x in newest)], makes_sense, [g.name for g in (*mine.sections, *mine.projects)])

    def _understand(self, text, now):
        return self._read(text, now, self._mine(now), self.store.told())

    def _read(self, text, now, mine, told):
        if every_morning := morning.read(text, now):
            return every_morning
        if re.match(r"read (?!(?:out|aloud|me|to|my|all|the task)\b)", text, re.I) and pull_when(text, now).repeat:  # "read the bible every morning"
            text = "add " + text
        text = orders.repaired(text)
        if last := orders.the_last(text):
            return self._about_the_last(last, now, mine, told)
        if order := orders.read(text, now, mine) or orders.all_in_a_place(text, mine) or orders.its_place(text, mine):
            return self._typed_again(order)
        command = understand(text, now, mine.sections, mine.projects)
        if command.kind not in ("add_section", "add_project") and (made := orders.new_place(text)):
            return self._typed_again(made)
        read = bangla_sense.read if lang.of(text) == "bn" else sense.read
        about = project_sense.read(text, now, command, mine) or ordinary.read(text, now, command, mine)
        asked = facts.read(text, now) if about and about.kind == "remember" else None
        if about and not (asked and (asked.kind == "my_name" or asked.means)):  # "do you know who I am"
            if about.kind == "talk" and about.means == "other":  # there may be a better answer than "tell me more"
                about = chat.read(text, now, Command("unknown", about.title), False) or about
            return self._typed_again(about)
        command = read(text, now, command, mine)
        errand = errands.find(text)
        if errand and errand.kind != "message" and command.kind not in ("unknown", "add", "list", "about", "when"):
            errand = None
        if errand and (command.kind == "unknown" or errand.sure and (not command.time or errand.words)):  # with a time it is a task
            command = Command("errand", errand.what, missing=(errand.kind,), means=errand.words)
            if errand.words:
                return self._typed_again(command)
        fact = facts.read(text, now)
        if fact and self._is_about_them(fact, command, mine, told):
            return fact
        theirs = command.kind in ("done", "delete", "move", "when", "about", "rename", "place") and (command.everything or bool(best(command.title, mine.tasks)))
        theirs = theirs or command.kind in ("done", "undone") and bool(best(command.title, mine.ticked, .75))
        command = chat.read(text, now, command, theirs) or command
        if (command.kind == "wonder" or command.kind == "unknown" and command.means == "question" or command.kind == "list" and ordinary.HOW_TO_START.match(text)) and (what := ordinary.opinion(text)):
            command = Command("talk", command.title or text, means=what)
        return self._typed_again(ordinary.without_article(command))

    def _about_the_last(self, last, now, mine, told):
        """"Delete the last added task": the same as "delete it", for the newest one."""
        if not last.text:
            return Command("newest")
        if not last.many:
            return Command("wrong")
        command = self._read(last.text, now, mine, told)
        if place := orders.place_for_it(last.text, mine):
            command = Command("place", "it", **{place.kind: place.group}, missing=() if place.group else (place.kind, place.name))
        if command.kind not in ("move", "delete", "done", "place") and (when := orders.time_for_it(last.text, now)):
            command = Command("move", "it", when.day, when.time, when.day_guessed)
        return replace(command, title=orders.newest(last.many)) if last.many > 0 and command.title.casefold() in {*_IT, *THEM} else command

    def _typed_again(self, command):
        """Names in the English letters that they typed."""
        if self._typed and command.title and command.kind in ("add", "unknown", "about", "add_section", "add_project", "errand"):
            command = replace(command, title=self._typed(command.title))
        if self._typed and command.kind == "rename":
            command = replace(command, means=self._typed(command.means))
        if self._typed and command.missing[:1] == ("project",):
            command = replace(command, missing=("project", capital(self._typed(command.missing[1]))))
        return command

    @staticmethod
    def _is_about_them(fact, command, mine, told):
        """Is it what they say or ask about themselves, or is the first reading right: something to do with their tasks?"""
        if fact.kind in ("call_me", "my_name"):
            return True
        if command.kind == "teach":  # "remember that chill time means turn on dark mode"
            return fact.kind == "tell" and not fact.means.startswith("note")
        if fact.kind == "recall" and fact.means and facts.find(fact, told):
            return True
        if command.kind in ("done", "delete", "move", "when", "rename", "place") and best(command.title, mine.tasks):
            return False
        if fact.kind == "recall":
            return bool(facts.find(fact, told)) or bool(fact.on) and not command.time and command.kind not in sense.CERTAIN
        return True

    def _in_known_words(self, text, now):
        """The command they taught us to hear in this, if they did."""
        means = self.memory.meaning(text)
        return means if means and self._understand(means, now).kind != "unknown" else text

    def _reply(self, command, text, now, guess):
        self._doing, self._chosen = command, None
        told, self._told = self._told, ""
        if told and self._is_one_more(text):
            return self._do_itself(Command("itself", means=told), now)
        if command.means == "unfunny":
            self._told = told
        if command.kind == "again" and self._last:
            return replace(self._last, chat=False)  # the same words, and no better ones
        waiting, self._waiting = self._waiting, None
        if waiting and command.kind == "undo" and (command.means or self._question.choices):  # "no, leave it"
            command = self._doing = Command("no")
        if waiting:
            answer = getattr(self, "_answer_" + waiting[0])(command, text, now, *waiting[1:])
            if answer:
                return answer
        if self._task_we_mean() and not orders.how_many(command.title):
            better = correction(text, now, self.store.sections(), self.store.projects())
            if better:
                reply = getattr(self, "_do_" + better.kind)(better, now)
                if waiting and waiting[0] == "when" and not reply.tasks[0].day:  # the day is still to come
                    return self._ask(_sentences(reply.text, t("When is it due?")), *waiting, tasks=reply.tasks)
                return reply
            if guess and command.kind == "no":
                return self._take_back(guess, now)
        if waiting and command.kind == "unknown" and self._question.choices and waiting[0] not in ("new", "google", "which"):
            self._waiting = waiting
            sorry = t("Sorry, was that yes or no?") if self._question.choices == (t("Yes"), t("No")) else ""
            return replace(self._question, text=_sentences(sorry, self._question.text))
        if not self._several and not waiting and self._planning(now) and (reply := self._in_the_plan(command, text, now)):
            return reply
        command = self._doing = self._it_in_the_deed(command)
        if command.kind in ("move", "delete", "done", "place", "untime") and not command.everything and (those := already.several(command.title, self.store.tasks())):  # "reschedule talk to CO and buy milk"
            self._lately = tuple(x.id for x in those), now, self._turn
            command = self._doing = replace(command, title="them")
        if (many := orders.how_many(command.title)) > 1:  # "the last two tasks"
            self._lately = tuple(x.id for x in self.latest(many)), now, self._turn
            command = self._doing = replace(command, title="them")
        if command.title.casefold() in THEM and command.kind in ("move", "delete", "done", "place", "untime"):
            if len(self._spoken_of()) > 1:
                return self._with_all(command, now)
            command = self._doing = replace(command, title="it")
        return getattr(self, "_do_" + command.kind)(command, now)

    def is_about_learning(self, text):
        """Is this something only this assistant can do: learn, forget, or follow words it was taught?"""
        now, text = self.clock(), without_name(text) or text
        command = self._understand(banglish.read(text)[0], now)
        return (command.kind in _LEARNING or self._in_known_words(text, now) != text
                or command.kind == "forget" and (self.memory.knows(command.title) or bool(self.memory.untell(command.title, now, really=False))))

    def _ask(self, text, question, *needed, yes_no=False, tasks=()):
        self._waiting = (question, *needed)
        self._question = Reply(text, tasks=list(tasks), choices=(t("Yes"), t("No")) if yes_no else ())
        return self._question

    # ------------------------------------------------ answers to our own questions

    def _answer_title(self, command, text, now, half_made):
        if command.kind == "no":
            return Reply(t("Okay, never mind."))
        if command.kind not in ("add", "unknown", "errand", "talk", "wonder", "again", "silence") and not command.kind.startswith("add_") and not self._may_be_a_name(command, text):
            return None  # they went on with something else
        given = command if command.kind == "add" else self._as_title(text, now)
        return self._do_add(replace(given, day=given.day or half_made.day, time=given.time or half_made.time,
                                    section=given.section or half_made.section, repeat=given.repeat or half_made.repeat,
                                    project=given.project or half_made.project), now)

    def _may_be_a_name(self, command, text):
        """"Finish the report" is a new task, when they have no report to finish."""
        return (command.kind in ("done", "undone", "delete", "move", "rename", "place", "when", "about", "repeat", "whether", "open", "list") and len(text.split()) > 1
                and not (command.everything or command.week or orders.how_many(command.title) or command.title.casefold() in _IT) and command.screen in ("", "projects")
                and text.split()[0].lower() in orders.VERBS and not best(command.title or text, self.store.tasks()))

    def _as_title(self, text, now):
        if named := orders.name_only(text, now, self._mine(now)):
            return named
        found = pull_when(self._tidy(text), now)
        return Command("add", capital(found.rest), found.day, found.time, found.day_guessed, repeat=found.repeat)

    @staticmethod
    def _tidy(text):
        return bangla.tidy(text) if lang.of(text) == "bn" else tidy(text)

    def _answer_when(self, command, text, now, task_id, found=None):
        if command.kind == "no":
            return Reply(t("Okay, no date."))
        found = found or pull_when(self._more_or_less(ordinary.part_of_their_day(self._tidy(text))), now)
        if getattr(found, "rest", "") or found.day is None:
            return None
        known = self.store.task(task_id)
        if known.day and known.day > now.date() and self._only_a_time(found, text, now):  # only its time was still to come
            found = When("", known.day, found.time, False, found.repeat)
        at, usual = self._time_for(known.title, found.day, found.time or (known.day and known.time), now)
        task = self.store.update_task(task_id, day=found.day, time=at, repeat=found.repeat, now=now)
        self._guess = "time" if usual else ""
        return self._offer_to_repeat(Reply(self._full(
            capital(self._when(task, now)) + t("."), usual, self._promise(task, now)), tasks=[task]), task, now)

    def _answer_delete(self, command, text, now, task):
        if command.kind not in ("yes", "no") and re.match(r"(?:(?:oh|wait|sorry)[\s,]+)*(?:no|don't|do not|keep it|leave it)\b", self._tidy(text), re.I) and len(text.split()) < 7:
            return Reply(t("Okay, I kept it."))
        if command.kind == "yes":
            self.store.delete_task(task.id)
            return Reply(t("Deleted {title}.", title=task.title))
        if command.kind == "no":
            return Reply(t("Okay, I kept it."))

    def _answer_missing(self, command, text, now, half_made):
        what, name = half_made.missing
        if command.kind == "yes":
            made = getattr(self.store, "add_" + what)(name)
            if what == "project" and half_made.kind not in ("add", "place"):  # they wanted to see it
                return replace(self._do_open(Command("open", project=made), now), text=t("Started a new project, {name}.", name=made.name))
            return getattr(self, "_do_" + half_made.kind)(replace(half_made, missing=(), **{what: made}), now)
        if command.kind == "no":
            return self._do_add(replace(half_made, missing=()), now) if half_made.kind == "add" else Reply(t("Okay, never mind."))

    def _answer_name(self, command, text, now, kind):
        if command.kind == "no":
            return Reply(t("Okay, never mind."))
        return getattr(self, "_do_" + kind)(Command(kind, capital(self._tidy(text))), now)

    def _answer_call(self, command, text, now, people, words=""):
        if command.kind == "no":
            return Reply(t("Okay, never mind."))
        said = self._tidy(text).lower()
        chosen = [p for p in people if p[0].lower() == said] or (people if command.kind == "yes" else [])
        if len(chosen) == 1 and words:
            self.device.message(chosen[0][1], words, "sms")
            return Reply(t("The message to {name} is ready. Tap send.", name=chosen[0][0]))
        if len(chosen) == 1:
            self.device.call(chosen[0][1])
            return Reply(t("Calling {name}.", name=chosen[0][0]))

    def _answer_repeat(self, command, text, now, task_id, repeat):
        task = self.store.task(task_id)
        if command.kind == "yes":
            return self._do_repeat(Command("repeat", "it", repeat=repeat, on=True), now)
        if command.kind == "no":
            self.memory.leave_as_it_is(task)
            return Reply(t("Okay, just this once."))

    def _answer_meant(self, command, text, now, said, means):
        if command.kind == "yes":
            self.memory.teach(said, means)
            return Reply(t("Good, I'll remember that."))
        if command.kind == "no":
            return Reply(t("Okay, never mind."))

    def _answer_place(self, command, text, now):
        if command.kind == "no":
            return Reply(t("Okay, I kept it."))
        wanted = key(text)
        section = next((s for s in self.store.sections() if key(s.name) in wanted or key(group_name(s)) in wanted), None)
        return section and self._do_place(Command("place", "it", section=section), now)

    def _answer_forget(self, command, text, now):
        if command.kind == "yes":
            self.memory.forget_everything()
            return Reply(t("I have forgotten all of it. Your tasks are still here."))
        if command.kind == "no":
            return Reply(t("Okay, I kept it."))

    # ------------------------------------------------ learning

    def _do_teach(self, c, now):
        if self._understand(c.title, now).kind not in ("unknown", "add"):
            return Reply(t("I already know what “{words}” means.", words=c.title))
        self.memory.teach(c.title, c.means)
        return Reply(t("Got it. “{said}” means “{means}”.", said=c.title, means=c.means))

    def _do_short(self, c, now):
        self.store.set("short", c.on)
        return Reply(t("Okay, I'll keep it short.") if c.on else t("Okay, I'll tell you more."))

    def _do_learned(self, c, now):
        known = [f.text for f in self.memory.facts()]
        if not known:
            return Reply(t("Nothing yet. Keep using the app, and I'll learn where your tasks go, your usual times and your words."))
        more = len(known) - _READ_ABOUT_THEM
        return Reply(_sentences(*known[:_READ_ABOUT_THEM], more > 0 and tn(
            more, "There is 1 more in Settings.", "There are {n} more in Settings.")))

    def _do_forget_all(self, c, now):
        return self._ask(t("Should I forget everything I learned about you? Your tasks will stay."), "forget", yes_no=True)

    def _ask_if_that_was_it(self, reply, missed, text):
        """They said it another way after we did not understand. Offer to know the first way next time."""
        if not missed or re.match(_ABOUT_THE_WORLD, missed, re.I) or not self.memory.on or lang.of(missed) != lang.of(text) or len(missed.split()) > 8:
            return reply
        ask = self._ask(t("Is that what you mean by “{words}”?", words=missed), "meant", missed, text, yes_no=True)
        return replace(reply, text=_sentences(reply.text, ask.text), choices=ask.choices)

    def _offer_to_repeat(self, reply, task, now):
        repeat = self.memory.comes_round(task)
        if not repeat:
            return reply
        ask = self._ask(t("You seem to do this {repeat}. Should I repeat it for you?", repeat=say_repeat(repeat)),
                        "repeat", task.id, repeat, yes_no=True)
        return replace(reply, text=_sentences(reply.text, ask.text), choices=ask.choices)

    def _time_for(self, title, day, time, now):
        """(the time, a sentence if it is our guess): their usual time when they said only a day."""
        usual = None if time or not day else self.memory.usual_time(title)
        if not usual or datetime.combine(day, usual) <= now:
            return time, ""
        return usual, t("That's your usual time for it.")

    def _take_back(self, guess, now):
        """They said no to something we filled in."""
        if guess == "time":
            return self._do_untime(Command("untime", "it"), now)
        task = self._task_we_mean()
        reply = self._ask(t("Where should it go?"), "place", tasks=[task])
        reply.choices = tuple(group_name(s) for s in self.store.sections() if s.id != task.section_id)
        return reply

    # ------------------------------------------------ jobs

    def _do_errand(self, c, now):
        """Something outside the app: Google, Maps, a call, another app or the phone's calendar."""
        kind = c.missing[0]
        c = replace(c, title=self.memory.meaning(c.title) or self.memory.who(c.title) or c.title)  # "mum" is Ayesha in the phone book
        need = {"way": "maps", "map": "maps", "app": "apps"}.get(kind, kind)
        if kind == "calendar":
            return self._calendar(c.title, now)
        if need not in self.device.can:
            return Reply(t("I can only do that on your phone."))
        try:
            return getattr(self, "_errand_" + kind)(c.title, *([c.means] if kind == "message" else []))
        except (OSError, NotImplementedError) as problem:  # also "not allowed yet"
            return Reply(str(problem))

    def _errand_google(self, what):
        self.device.google(what)
        return Reply(t("Here is Google with “{what}”.", what=what))

    def _errand_way(self, place):
        self.device.map(place, directions=True)
        return Reply(t("Here is the way to {place}.", place=place))

    def _errand_map(self, place):
        self.device.map(place)
        return Reply(t("Here is {place} on the map.", place=place))

    def _errand_app(self, name):
        found = self.device.open_app(name)
        return Reply(t("Opening {name}.", name=found) if found else t("I can't find an app called {name}.", name=name))

    def _errand_message(self, name, words):
        return self._errand_call(name, words)

    def _errand_call(self, name, words=""):
        """Call somebody, or open a message to them with these words."""
        people = self.device.contacts(re.sub(r"^my ", "", name, flags=re.I))[:3]
        if not people:
            return Reply(t("I can't find {name} in your contacts.", name=name))
        if len(people) == 1:
            ask = t("Text {name}: “{words}”?", name=people[0][0], words=words) if words else t("Call {name}?", name=people[0][0])
            return self._ask(ask, "call", people, words, yes_no=True)
        reply = self._ask(t("Who should get it?") if words else t("Which one should I call?"), "call", people, words)
        reply.choices = tuple(name for name, _ in people)
        return reply

    def _calendar(self, words, now):
        """What the phone's calendar and the task list say about one day."""
        day = pull_when(words, now).day or now.date()
        tasks = self._do_list(Command("list", day=day), now)
        if "calendar" not in self.device.can:
            return tasks
        try:
            events = self.device.events(day, day)
        except OSError as problem:
            return replace(tasks, text=_sentences(tasks.text, str(problem)))
        items = [f"{title} {at_time(start.time())}" if isinstance(start, datetime) else title for title, start, _ in events]
        return replace(tasks, text=_sentences(t("In your calendar: {items}.", items=self._join(items)) if items
                                              else t("Your calendar is empty then."), tasks.text))

    def _place_of(self, task):
        return (next((p for p in self.store.projects() if p.id == task.project_id), None)
                or next(s for s in self.store.sections() if s.id == task.section_id))

    def _do_again(self, c, now):
        return Reply(t("I haven't said anything yet."))

    def _do_add(self, c, now):
        c = replace(c, title="") if ordinary.is_only_it(c.title) else c
        if not c.title and not self._several and (c.time or c.repeat) and len(self._spoken_of()) == 1:  # "remind me every morning at 6"
            return self._answer_when(c, self._saying, now, self._spoken_of()[0].id, c)
        if not c.title:
            return self._ask(t("What should I call it?"), "title", c)
        if self._several and self._same_place and not (c.section or c.project):
            c = replace(c, **{self._same_place.kind: self._same_place.group})
        if self._step and not (c.section or c.project or c.missing):  # "then buy the paint"
            c = replace(c, project=self._steps_go_to())
        if not (c.section or c.project or c.missing or c.means == "own") and (there := self._there()):  # "create a section gym", "add leg day"
            c = replace(c, **{there.kind: there.group})
        if self.here and not (c.section or c.project or c.missing):  # it is open in front of them
            c = replace(c, project=next((p for p in self.store.projects() if p.id == self.here), None))
        if c.missing == ("project", "") or c.missing[:1] == ("project",) and not self._several:
            return self._which_project(c, now)
        if c.missing and not self._several:
            what, name = c.missing
            return self._ask(t(f"There's no {{name}} {what} yet. Should I make it?", name=name), "missing", c, yes_no=True)
        c, same = self._with_the_day_they_told(c, now), self._same_time
        if self._several and same and not (c.day or c.time or c.repeat):
            c = replace(c, day=same.day, time=same.time, day_guessed=same.day_guessed)
        c = self._on_that_day(c, now)
        title = self.memory.correct(c.title)
        section, because = (c.section, "") if c.section or c.project else self._where_it_belongs(title)
        at, usual = self._time_for(title, c.day, c.time, now)
        task = self.store.add_task(title, section_id=section and section.id, project_id=c.project and c.project.id, day=c.day,
                                   time=at, repeat=c.repeat, remind_hour=not _WAKING.match(title), now=now, placed=bool(c.section), heard=c.title)
        self._guess = "time" if usual else "place" if because else ""
        self._just_made(task, now)
        place = self._place_of(task)
        where = group_name(place) + (f" ({group_name(c.section)})" if c.project and c.section else "")
        if self._several:
            return Reply("", tasks=[task], added=True)
        about = orders.likely_project(task.title, self.store.projects()) if not (c.project or c.section or c.means == "own") else None
        if about:
            said = t("Added {title} to {place}, {when}.", title=task.title, place=where, when=self._when(task, now)) if task.day else t("Added {title} to {place}.", title=task.title, place=where)
            return self._ask(_sentences(said, t("Is it for the {name} project?", name=about.name)), "its_project", task.id, about, yes_no=True, tasks=[task])
        if task.day is None:
            return self._ask(t("Added {title} to {place}. When is it due?", title=task.title, place=where),
                             "when", task.id, tasks=[task])
        return self._offer_to_repeat(Reply(self._full(
            t("Added {title} to {place}, {when}.", title=task.title, place=where, when=self._when(task, now)),
            because and t("I chose {place} because of {title}.", place=group_name(place), title=because), usual,
            self._promise(task, now),
            c.strange_repeat and t("I can repeat things by the day, week, month or year, so this is just the one time.")),
            tasks=[task]), task, now)

    def _where_it_belongs(self, title):
        """(section, the title of the task that decided it): where they put such things before, or else what the words are about."""
        section, because = self.memory.place(title)
        about, alike = orders.topic(title), self.memory.only_by_its_verb(title)
        if self.memory.on and (alike and about and about != orders.topic(alike) or not section and not self.memory.goes_first(title)):
            if likely := orders.likely_section(title, self.store.sections()):
                return likely, ""
        return section, because

    def _answer_its_project(self, command, text, now, task_id, project):
        task = self.store.task(task_id)
        if command.kind == "yes":
            task = self.store.update_task(task_id, project_id=project.id, now=now)
            moved = t("{title} is in {place} now.", title=task.title, place=project.name)
            return Reply(moved, tasks=[task]) if task.day else self._ask(_sentences(moved, t("When is it due?")), "when", task_id, tasks=[task])
        if command.kind == "no":
            return Reply(t("Okay."), tasks=[task]) if task.day else self._ask(_sentences(t("Okay."), t("When is it due?")), "when", task_id, tasks=[task])
        return self._answer_when(command, text, now, task_id)

    def _is_new(self, task, now):
        """Was it added in this talk?"""
        return task.id in self._made[0] and self._still(self._made[1], now)

    def _answer_that_one(self, command, text, now, c, task):
        if command.kind == "yes":
            return self._do_it_to(task, c, now)
        return self._answer_its_name(command, text, now, c) or (self._ask_its_name(c) if command.kind == "no" else None)

    def _do_newest(self, c, now):
        """"What did I add last?\""""
        tasks = self.latest()
        return Reply(t("The last one you added is {item}.", item=self._item(tasks[0], now, with_day=True)), tasks=tasks) if tasks else Reply(t("Nothing on your list."))

    def _do_done(self, c, now):
        if c.everything:
            return self._done_all(c, now)
        task, sorry = self._find(c.title)
        if not task:
            ticked = not self.is_waiting and self._already_done(c.title)
            return Reply(t("{title} is already done.", title=ticked.title)) if ticked else sorry
        if orders.how_many(c.title) and not self._is_new(task, now):  # which one that is, they may not know
            return self._ask(t("Do you mean {title}?", title=task.title), "that_one", c, task, yes_no=True, tasks=[task])
        self.store.set_done(task.id, True, now=now)
        left = len(self.store.tasks(day=now.date()))
        after = tn(left, "1 left today.", "{n} left today.") if left else t("Nothing else due today.")
        if task.repeat:
            after = t("Next time is {when}.", when=self._day_and_time(self.store.task(task.id), now))
        return Reply(_sentences(t("{title} is done.", title=task.title), after))

    def _do_delete(self, c, now):
        if c.everything:
            return self._delete_all(c, now)
        if not c.title and (c.project or c.section):  # "delete the task from the website project"
            return self._one_of_those(c)
        task, sorry = self._find(c.title)
        if not task:
            return sorry
        if self._several:
            self.store.delete_task(task.id)
            return Reply(t("Deleted {title}.", title=task.title))
        if orders.how_many(c.title) and self._is_new(task, now):  # it is only just there, so there is no need to ask
            self.store.delete_task(task.id)
            return Reply(t("Deleted {title}. Say “undo” to get it back.", title=task.title))
        return self._ask(t("Delete {title}?", title=task.title), "delete", task, yes_no=True, tasks=[task])

    def _do_move(self, c, now):
        if c.everything:
            return self._move_all(c, now)
        task, sorry = self._find(c.title)
        if not task:
            return sorry
        if c.shift:
            return self._shift(task, c.shift, now)
        if c.day is None:
            return self._ask(t("When should I move {title} to?", title=task.title), "when", task.id, tasks=[task])
        keep_day = c.day_guessed and task.day and task.day > now.date()
        day = task.day if keep_day else c.day
        c = replace(c, time=self._same_half(task, c.time, day, now))
        task = self.store.update_task(task.id, day=day, time=c.time or task.time, now=now)
        return Reply(_sentences(t("Moved {title} to {when}.", title=task.title, when=self._day_and_time(task, now)),
                                self._promise(task, now)), tasks=[task])

    def _same_half(self, task, at, day, now):
        """"Move the meeting to 11", when it was at 10 in the morning, is 11 in the morning too."""
        if not at or not task.time or at.hour == 0 or _SAYS_WHICH_HALF.search(plain(self._saying)):
            return at
        far = lambda one: abs(one.hour * 60 + one.minute - task.time.hour * 60 - task.time.minute)
        ways = [one for one in (at, at.replace(hour=(at.hour + 12) % 24)) if day != now.date() or one > now.time()]
        return min(ways, key=far) if ways else at

    def _do_place(self, c, now):
        task, sorry = self._find(c.title)
        if not task:
            return sorry
        if c.means == "out":
            return self._take_out(task, c.project, now)
        if c.missing[:1] == ("project",):
            return self._which_project(c, now)
        if c.missing[:1] == ("where",):
            return self._take_back("place", now)
        if c.missing:
            what, name = c.missing
            return self._ask(t(f"There's no {{name}} {what} yet. Should I make it?", name=name), "missing", c, yes_no=True)
        where = {"project_id": c.project.id} if c.project else {"section_id": c.section.id}
        if c.day:
            where.update(day=c.day, time=c.time or task.time)
        task = self.store.update_task(task.id, **where, now=now)
        return Reply(t("{title} is in {place} now.", title=task.title, place=group_name(c.project or c.section)), tasks=[task])

    def _do_untime(self, c, now):
        task, sorry = self._find(c.title)
        if not task:
            return sorry
        task = self.store.update_task(task.id, time=None, now=now)
        return Reply(_sentences(t("Okay, no time."), task.day and capital(self._when(task, now)) + t(".")), tasks=[task])

    def _do_repeat(self, c, now):
        task, sorry = self._find(c.title)
        if not task:
            return sorry
        if not c.on:
            task = self.store.update_task(task.id, repeat=None, now=now)
            return Reply(t("{title} won't repeat any more.", title=task.title), tasks=[task])
        if not c.repeat:
            return Reply(t("How often? Say something like “repeat {title} every day”.", title=task.title), tasks=[task])
        task = self.store.update_task(task.id, day=task.day or c.day, time=c.time or task.time, repeat=c.repeat, now=now)
        return Reply(t("{title} now comes round {when}.", title=task.title, when=self._when(task, now)), tasks=[task])

    def _do_add_section(self, c, now):
        return self._new_group("section", c.title, "Made a new section, {name}.")

    def _do_add_project(self, c, now):
        return self._new_group("project", c.title, "Started a new project, {name}.")

    def _new_group(self, what, name, done):
        if not name:
            return self._ask(t(f"What should I call the {what}?"), "name", "add_" + what)
        try:
            made = getattr(self.store, "add_" + what)(name)
        except ValueError as problem:
            return Reply(str(problem))
        self._opened = orders.Place(what, made, ""), self._turn
        if what == "project":
            self._about = made.id, self.clock()
        return Reply(t(done, name=made.name))

    def _do_open(self, c, now):
        if c.project:
            return self._open_project(c.project, now)
        if c.missing:
            return self._which_project(c, now)
        return Reply(t(f"Here {'are your' if c.screen.endswith('s') else 'is the'} {c.screen}."), open=c.screen)

    def _do_theme(self, c, now):
        if c.screen == "next":
            return self._next_background()
        chosen = c.screen or partner(self.store.get("background"), dark=c.on)
        self.store.set("background", chosen)
        if c.screen:
            return Reply(t("I changed the background."))
        return Reply(t("Dark background on.") if chosen in DARK else t("Light background on."))

    def _do_language(self, c, now):
        self.store.set("language", c.screen)
        lang.use(c.screen)
        return Reply(t("The app is in English now."))

    def _do_speak(self, c, now):
        if c.on and self.store.get("speak"):  # "talk to me"
            return self._do_talk(Command("talk", means="chatty"), now)
        self.store.set("speak", c.on)
        return Reply(t("I'm talking again.") if c.on else t("Okay, I'll stay quiet. Reminders will only show on screen."))

    def _do_morning(self, c, now):
        self._morning_turn = self._turn
        switch_morning(self.store, now, c.on, c.time)
        if not c.on:
            return Reply(t("Okay, I won't read out your day in the morning any more. The other reminders stay as they are."))
        at = day_only_time(self.store)
        return Reply(_sentences(t("Okay. I'll read out all your tasks of the day every day {time}, also when the app is closed.", time=at_time(at)),
                                "" if self.store.get("speak") else t("My voice is off now, so I can only show them. Say: start talking.")))

    # ------------------------------------------------ questions

    def _do_list(self, c, now):
        if c.missing:
            return self._which_project(c, now)
        today = now.date()
        place = c.project or c.section
        wide = place or c.week or c.everything  # not about one single day
        day = c.day or (None if wide else today)
        tasks = self._chosen_days(replace(c, day=day), now)
        if c.project:
            tasks = [x for x in tasks if x.project_id == c.project.id]
        elif c.section:
            tasks = [x for x in tasks if x.section_id == c.section.id]
        elif c.means == "own":
            tasks = [x for x in tasks if not x.project_id]
        scope = _sentences(place and t("in {place}", place=group_name(place)), c.means == "own" and t("outside your projects"), self._scope(replace(c, day=day), now))
        late = self._late_words(now) if day == today and not place else ""
        if not tasks:
            return Reply(_sentences(t("Nothing {scope}.", scope=scope) if scope else t("Nothing on your list."), late))
        if not c.project and any(x.project_id for x in tasks):
            tasks = self._in_order(tasks)
            count = (tn(len(tasks), "You have 1 task {scope}.", "You have {n} tasks {scope}.", scope=scope) if scope else tn(len(tasks), "You have 1 task.", "You have {n} tasks."))
            return Reply(_sentences(count, self._apart(tasks, now, with_day=bool(wide and not c.day)), late), tasks=tasks + ([x for x in self.overdue() if x not in tasks] if late else []))
        items = [self._item(x, now, with_day=wide and not c.day) for x in tasks]
        said = (tn(len(tasks), "You have 1 task {scope}: {items}.", "You have {n} tasks {scope}: {items}.",
                   scope=scope, items=self._join(items)) if scope else
                tn(len(tasks), "You have 1 task: {items}.", "You have {n} tasks: {items}.", items=self._join(items)))
        return Reply(_sentences(said, late), tasks=tasks + ([x for x in self.overdue() if x not in tasks] if late else []))

    def _chosen_days(self, c, now):
        """The open tasks of one day, of the week, or all of them."""
        tasks, today = self.store.tasks_on(c.day) if c.day else self.store.tasks(), now.date()
        return [x for x in tasks if x.day and today <= x.day < today + timedelta(days=7)] if c.week else tasks

    def _scope(self, c, now):
        return t("in the next 7 days") if c.week else c.day and self._on(c.day, now.date()) or ""

    def _late_words(self, now):
        late = [x for x in self.overdue() if x.day < now.date()]
        return late and tn(len(late), "1 is late: {items}.", "{n} are late: {items}.",
                           items=self._join([self._item(x, now, with_day=True) for x in late]))

    def _do_pending(self, c, now):
        """Every open task: late ones first, then today's, then the rest."""
        tasks = self.store.tasks(section_id=c.section.id if c.section and not c.project else None,
                                 project_id=c.project and c.project.id)
        if not tasks:
            return Reply(t("That sounds like a lot. Tell me one by one, and I keep it all for you.") if c.means == "busy" else t("Nothing is pending. You're all caught up."))
        in_projects = [] if c.project else self._in_order([x for x in tasks if x.project_id])  # they come after the normal ones
        own = [x for x in tasks if x not in in_projects]
        late = [x for x in own if is_overdue(x, now)]
        today = [x for x in own if x.day == now.date() and x not in late]
        later = [x for x in own if x not in late and x not in today]
        parts = [tn(len(tasks), "You have 1 pending task.", "You have {n} pending tasks.")]
        if late:
            parts.append(t("Late: {items}.", items=self._join([self._item(x, now, with_day=True) for x in late])))
        if today:
            parts.append(t("Today: {items}.", items=self._join([self._item(x, now) for x in today])))
        if later:
            parts.append(t("Coming up: {items}.", items=self._join([self._item(x, now, with_day=True) for x in later])))
        if in_projects:
            parts.append(self._by_project(in_projects, now, with_day=True))
        return Reply(" ".join(parts), tasks=late + today + later + in_projects)

    def _do_brief(self, c, now):
        reply = self._do_list(Command("list"), now)
        return replace(reply, text=f"{self.greeting()}. {reply.text}")

    def _do_next(self, c, now):
        if c.means == "projects":
            tasks = [x for x in self.store.tasks() if x.project_id]
            return Reply(self._by_project(tasks[:1], now, with_day=True), tasks=tasks[:1]) if tasks else Reply(t("Nothing {scope}.", scope=t("in your projects")))
        task = next((x for x in self.store.tasks(project_id=c.project and c.project.id) if (x.day or c.project) and not is_overdue(x, now)), None)
        if not task:
            return Reply(t("Nothing is coming up."))
        if not task.day:
            return Reply(t("Next is {title}.", title=task.title), tasks=[task])
        return Reply(t("Next is {title}, {when}.", title=task.title, when=self._day_and_time(task, now)), tasks=[task])

    def _do_when(self, c, now):
        task, sorry = self._find(c.title)
        if not task:
            return sorry
        if not task.day:
            return self._ask(t("{title} has no date yet. When is it due?", title=task.title), "when", task.id, tasks=[task])
        return Reply(t("{title} is due {when}.", title=task.title, when=self._day_and_time(task, now)), tasks=[task])

    def _do_overdue(self, c, now):
        tasks = self.overdue()
        if not tasks:
            return Reply(t("Nothing is late."))
        items = [t("{title}, from {when}", title=x.title, when=self._day_and_time(x, now)) for x in tasks]
        return Reply(tn(len(tasks), "1 task is late: {items}.", "{n} tasks are late: {items}.", items=self._join(items)),
                     tasks=tasks)

    def _do_help(self, c, now):
        examples = self.suggestions()
        return Reply(t("You can say things like: {examples}.", examples="; ".join(examples[:4])), choices=tuple(examples[:3]))

    def _do_yes(self, c, now):
        return Reply(t("Okay. What would you like to do?"))

    def _do_no(self, c, now):
        return Reply(t("Okay."), rest=True)

    # ------------------------------------------------ small talk

    def _do_name(self, c, now):
        return Reply(t("I'm {name}, the assistant of {app}. I look after your tasks.", name=t(about.ASSISTANT), app=t(about.NAME)))

    def _do_thanks(self, c, now):
        return Reply(t("You're welcome!"), rest=True)

    def _do_bye(self, c, now):
        return Reply(t("Goodbye! I'll speak up when something is due."), rest=True)

    def hello(self, now=None):
        """The first words of the day. If they always ask the same thing first, that is answered right away."""
        self._greeted = True
        words = "" if self.memory.asked_today() else self.memory.first_question()
        command = words and self._understand(words, self.clock())
        if command and command.kind in _QUESTIONS and lang.of(words) == lang.current():
            self.memory.note_question(words)
            reply = getattr(self, "_do_" + command.kind)(command, self.clock())
            return replace(reply, text=_sentences(self.greeting() + t("!"), t("Here is what you usually ask first."), reply.text))
        return Reply(_sentences(self.greeting() + t("!"), self.headline(), t("What can I do for you?")))

    def introduction(self):
        """The very first words, when the app is new."""
        examples = tuple(t(e) for e in EXAMPLES[:3])
        return Reply(_sentences(self.greeting() + t("!"), t(
            "I'm {name}, your assistant. Tell me what you have to do, and I'll remember it and speak up when it is due. "
            "You can talk to me in English or Bangla.", name=t(about.ASSISTANT)), t("What can I do for you?")), choices=examples)

    @staticmethod
    def is_over(text):
        """Did they say goodbye, thanks or no?"""
        return understand(text, datetime.now()).kind in ("no", "thanks", "bye")

    def _do_silence(self, c, now):
        return Reply(t("I didn't hear anything. Tap the microphone and try again."))

    def suggestions(self):
        """Things to say. The ones this person really says come first."""
        return suggestions(self.memory, [t(e) for e in EXAMPLES])

    # ------------------------------------------------ shared with the screens

    def overdue(self):
        now = self.clock()
        return [x for x in self.store.tasks() if is_overdue(x, now)]

    def greeting(self):
        return greeting(self.clock().hour, self.store.get("call_me"))

    def headline(self):
        """The sentence at the top of the app, which can also be read out."""
        now = self.clock()
        today = [x for x in self.store.tasks(day=now.date()) if not is_overdue(x, now)]
        late = len(self.overdue())
        if not today:
            text = t("Nothing due today.")
        elif len(today) == 1:
            text = t("You have 1 task today: {item}.", item=self._item(today[0], now))
        else:
            text = t("You have {n} tasks today. First is {item}.", n=len(today), item=self._item(today[0], now))
        return _sentences(text, late and tn(late, "1 task is late.", "{n} tasks are late."))

    # ------------------------------------------------ small helpers

    def _join(self, items):
        most = _READ_FEW if self.store.get("short") else _READ_OUT
        extra = len(items) - most
        if extra > 0:
            items = items[:most] + [t("{n} more", n=extra)]
        return items[0] if len(items) == 1 else t("{some}, and {last}", some=", ".join(items[:-1]), last=items[-1])

    def _full(self, first, *more):
        """The answer, and the rest of what there is to say unless they like it short."""
        return first if self.store.get("short") else _sentences(first, *more)

    @staticmethod
    def _on(day, today):
        said = say_day(day, today)
        return said if -1 <= (day - today).days <= 1 else t("on {day}", day=said)

    @staticmethod
    def _day_and_time(task, now):
        return _sentences(say_day(task.day, now.date()), task.time and at_time(task.time))

    def _when(self, task, now):
        if not task.repeat:
            return self._day_and_time(task, now)
        return t("{repeat}, starting {day}", repeat=_sentences(say_repeat(task.repeat), task.time and at_time(task.time)),
                 day=say_day(task.day, now.date()))

    def _item(self, task, now, with_day=False):
        when = (self._day_and_time(task, now) if with_day and task.day else task.time and at_time(task.time)) or ""
        if with_day and when:
            return t("{title}, {when}", title=task.title, when=when)
        return t("{title} {time}", title=task.title, time=when) if when else task.title

    def _promise(self, task, now):
        """Say when the reminders will come, counting only the ones that will."""
        coming = [r for r in reminders_for(task, day_only_time(self.store)) if r.at > now]
        if not coming:
            return ""
        times = [at_time(r.at.time()) for r in coming]
        if coming[0].kind == "day":
            return t("I'll remind you that day {time}.", time=times[0])
        if len(times) == 1:
            return t("I'll remind you {time}.", time=times[0])
        return t("I'll remind you {first} and again {second}.", first=times[0], second=times[1])

    def _task_we_mean(self):
        return next((x for x in self.store.tasks() if x.id == self._it), None)

    def _find(self, wanted):
        """The open task that is meant, and what to say if there is none or more than one."""
        if self._chosen:
            return self._chosen, None
        if orders.how_many(wanted) or wanted.casefold() in _FIRST:
            tasks = self.latest() if orders.how_many(wanted) else self.store.tasks()
            return (tasks[0], None) if tasks else (None, Reply(t("Nothing on your list.")))
        if wanted.casefold() in _IT:
            if self._task_we_mean():
                return self._task_we_mean(), None
            if lately := self._spoken_of():
                return (lately[0], None) if len(lately) == 1 else (None, self._ask_which(lately))
            return None, self._ask_its_name()
        if not key(wanted) or key(wanted) in _NO_NAME:
            return None, self._ask_its_name()
        found = best(self.memory.meaning(wanted) or wanted, self.store.tasks())
        if len(found) == 1 or found and len({x.title.casefold() for x in found}) == 1 and not found[1].day:
            return found[0], None
        if found and len({(x.title.casefold(), x.day) for x in found}) == 1 and self._doing.kind in ("done", "about", "when"):  # the medicine at 11 comes before the one at 10 PM
            return min(found, key=lambda x: (x.time is None, x.time)), None
        return None, self._ask_which(found) if found else self._not_there(wanted, now=self.clock())
