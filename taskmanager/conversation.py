"""Decides who answers: the online AI when it is set up and there is internet, the offline assistant otherwise.

The offline assistant knows what to do. When somebody only talks, the language model on the phone (talker.py) finds
better words, if there is one.
"""

import traceback
from dataclasses import replace

from . import banglish, lang
from .assistant import Reply
from .lang import t
from .services import Trouble, chosen, connect as to_service, hear as to_ears, key_setting, whose
from .talker import about_them
from .voice.listener import as_wav


class Conversation:
    def __init__(self, store, offline, brain, connect=to_service, work=None, back=None, talker=None):
        """work runs a job in the background. back runs one where the store and screens are safe to touch."""
        self.store, self.offline, self.brain = store, offline, brain
        self._connect, self._work, self._back = connect, work, back
        self.busy = False
        self._waiting = []
        self._thinks = None  # the language model on the phone, while it looks for an answer
        self._with = None  # the service this conversation is with
        self._told = None  # the last problem that was explained in full
        self.lend(talker)
        self._turns = []   # [(what they said, what was answered)], for the language model
        self.partly = lambda words: None  # gets the words of a long answer as they come

    @property
    def smart(self):
        """The online service that answers, or None."""
        service = chosen(self.store)
        return service if self.store.get("smart") and service.ready else None

    @property
    def ears(self):
        """Who writes down what is said: "online" (the AI), "phone" (its speech service, live) or "own" (the ears of the app)."""
        if self.smart and self.smart.has_ears:
            return "online"
        return "phone" if self.store.get("phone_ears") else "own"

    def write_down(self, samples, rate):
        """Have the online AI write down a recording. Trouble if it can't."""
        return to_ears(self.smart, as_wav(samples, rate), self.offline.hints().names)

    @property
    def is_waiting(self):
        return self.brain.is_waiting or self.offline.is_waiting

    def hear(self, words, answer):
        """Something was said. answer(Reply) is called when there is one, perhaps a few seconds later."""
        if self.busy:
            self._waiting.append((words, answer))
            if self._thinks:
                self._thinks.stop()  # they went on, so it need not think about that any longer
            return
        service = self.smart
        if service != self._with:  # another one knows nothing of what was said before
            self.brain.forget()
            self._with = service
        if not words.strip() or self.offline.is_waiting or not service or self.offline.is_about_learning(words):
            self.brain.forget()
            self._alone(words, answer)
        else:
            self._next(self.brain.begin(words), words, answer)

    def look_at(self, project_id):
        """This project is open on the screen now, or None."""
        self.brain.here = project_id
        self.offline.look_at(project_id)

    def lend(self, talker):
        self._talker = talker

    @property
    def talker(self):
        """The language model on the phone, or None."""
        return self._talker if self._talker and self._talker.works else None

    def _alone(self, words, answer, more=lambda reply: reply):
        """Answer without the internet. more(reply) may add something to it."""
        said, reply, talker = banglish.read(words)[0], self.offline.hear(words), self.talker
        if not reply.chat or reply.ours or not talker:
            self._keep(words, reply)
            self._finish(more(reply), answer)
            return
        self.busy, self._thinks = True, talker
        bangla = lang.of(said) == "bn"
        turns, about = [*self._turns, (said, None)], about_them(self.store, self.offline.clock(), bangla)

        def job():
            try:
                text = talker.answer(turns, about, bangla, lambda part: self._back(lambda: self.partly(part)))
            except Exception:  # what the rules answered is still good
                traceback.print_exc()
                text = ""
            self._back(lambda: done(text))

        def done(text):
            better = self.offline.talked(text) if text else reply
            self._keep(words, better)
            self._finish(more(better), answer)

        self._work(job)

    def _keep(self, words, reply):
        if words.strip():
            self._turns.append((banglish.read(words)[0], reply.text))

    def get_ready(self):
        """Let the language model read what was said so far, so that its next answer comes sooner."""
        talker = self.talker
        if not talker or self.smart or self.busy:
            return
        bangla = lang.of(self._turns[-1][0]) == "bn" if self._turns else self.store.get("language") == "bn"
        turns, about = [*self._turns], about_them(self.store, self.offline.clock(), bangla)

        def job():
            try:
                talker.get_ready(turns, about, bangla)
            except Exception:
                if talker.works:
                    traceback.print_exc()

        self._work(job)

    def _next(self, step, words, answer):
        if isinstance(step, Reply):
            self.offline.remember(words)
            self._keep(words, step)
            self._finish(replace(step, rest=not self.is_waiting and self.offline.is_over(words)), answer)
            return
        self.busy = True
        service = self._with

        def job():
            try:
                came = self._connect(service).send(step)
            except Trouble as trouble:
                problem = trouble  # Python forgets "trouble" after this block, and the next line runs later
                self._back(lambda: self._without_it(problem, service, words, answer))
            else:
                self._told = None
                self._back(lambda: self._next(self.brain.take(came), words, answer))

        self._work(job)

    def _finish(self, reply, answer):
        self.busy, self._thinks = False, None
        answer(reply)
        if self._waiting:
            self.hear(*self._waiting.pop(0))

    def _without_it(self, problem, service, words, answer):
        changed = self.brain.changed
        self.brain.forget()
        if changed:
            with lang.talking(lang.of(banglish.read(words)[0])):
                self._finish(Reply(t("I lost the connection part way. What I had done so far is saved."), tasks=self.offline.latest()), answer)
        else:
            self._alone(words, answer, lambda reply: self._with_reason(reply, problem, service, words))

    def _with_reason(self, reply, problem, service, words):
        """Say why the online AI did not answer."""
        with lang.talking(lang.of(banglish.read(words)[0])):
            name = service.name
            note = {"key": t("{name} didn't accept your key. Please check it in Settings.", name=name),
                    "money": t("Your {name} account has no credit or free use left.", name=name),
                    "model": t("{name} doesn't know the model that is set. Please choose another in Settings.", name=name),
                    "tools": t("{name} cannot use this app with the model that is set. Please choose another in Settings.", name=name),
                    "busy": t("{name} is too busy right now, so I answered on my own.", name=name),
                    "slow": t("{name} took too long, so I answered on my own.", name=name),
                    "other": t("{name} had a problem, so I answered on my own.", name=name)}.get(problem.kind)
            if note:
                about, new = exact(problem, service), (problem.kind, problem.words) != self._told
                self._told = problem.kind, problem.words
                return replace(reply, text=f"{reply.text} {note}" + (f" {about}" if about and new else ""))
            if self.offline.did_not_understand:
                return replace(reply, text=f"{t('I cannot reach the internet, so I answer on my own.')} {reply.text}")
            return reply


def exact(problem, service):
    """What the service itself said, short enough to read. "" if it said nothing."""
    words = " ".join(problem.words.replace(service.key or "\0", "…").split())
    return t("Its own words: “{words}”", words=words if len(words) < 200 else words[:180].rsplit(" ", 1)[0] + "…") if words else ""


# ---------------------------------------------------------------- a new key

def keep_key(store, key):
    """Keep a key that was pasted, and use it from now on. Returns its service, which may not be the one that was asked for:
    most keys show whose they are. ValueError if it can't be a key."""
    key, service = "".join(key.split()), chosen(store)
    if not key:
        raise ValueError(t("Please paste the key first."))
    owner = whose(key)
    if owner is None and service.id in ("claude", "gemini"):  # what the others look like is not so certain
        raise ValueError(t("That doesn't look like a {name} key. It starts with {start}.", name=service.name, start=service.starts[0]))
    if key.startswith(("sk-ant-oat", "sk-ant-admin", "sk-ant-sid")):
        raise ValueError(t("This one is from Claude, but it is not an API key. An API key starts with {start}.", start="sk-ant-api"))
    store.set(key_setting(owner or service.id), key), store.set("service", owner or service.id), store.set("smart", True)
    return chosen(store)


def verdict(service, problem, model=""):
    """What to tell someone after their key was tried with a real question."""
    name = service.name
    if not problem:
        return t("It works. {name} answered, with the model {model}. You can start talking.", name=name, model=model)
    said = {"key": t("{name} didn't accept this key.", name=name),
            "money": t("{name} accepted the key, but it has no credit. A monthly plan such as ChatGPT Plus, Claude Pro or Google AI Pro does not "
                       "count here: apps use a separate credit, which you add on the page where you made the key.", name=name),
            "model": t("{name} doesn't know the model that is set. Please choose another in Settings.", name=name),
            "tools": t("{name} cannot use this app with the model that is set. Please choose another in Settings.", name=name),
            "offline": t("There is no internet right now, so the key is not checked yet."),
            "busy": t("{name} is too busy right now. Please try again in a minute.", name=name),
            "slow": t("{name} took too long. Please try again in a minute.", name=name)}.get(problem.kind, t("{name} had a problem.", name=name))
    return " ".join(filter(None, (said, exact(problem, service))))
