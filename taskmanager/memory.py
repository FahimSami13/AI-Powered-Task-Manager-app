"""What the offline assistant has learned about the person who uses it.

    memory.place("Buy eggs")       -> (Personal, "Buy milk"), because Buy milk went there
    memory.usual_time("Gym")       -> 18:00, after two of the last three were at six
    memory.meaning("chill time")   -> "turn on dark mode", because they said so once

Nearly all of it is counted from the tasks themselves, each time it is needed. So there is nothing to train,
putting a task right also puts right what was learned from it, and a new habit soon beats an old one.
All of it stays in the same file as the tasks, on the device.
"""

import re
from collections import Counter, namedtuple
from datetime import datetime, timedelta
from difflib import SequenceMatcher, get_close_matches
from functools import lru_cache

from . import facts, lang
from .bangla import plain
from .lang import group_name, t
from .repeat import Repeat
from .sense import VERBS
from .when import at_time

Fact = namedtuple("Fact", "text forget")  # one thing it knows, and what to call to make it forget that

NEVER = 2 ** 62          # "do not learn this again"
_FADES = .8              # each older example counts this much less than the one after it
_SURE = .3               # a section with a lower score than this is no more than a coincidence
_LATELY = timedelta(days=30)
_SMALL_WORDS = set("a an the to for of at in on with my our and or it is some this that about from by up "
                   "আমার একটা একটি জন্য ও এবং আর এই করা করতে কাজ".split())


@lru_cache(2000)
def key(text):
    """The same for "Chill time!" and "chill time"."""
    text = " ".join(re.sub(r"[^\w\s\u0980-\u09ff']", " ", plain(text)).split()).casefold()
    return re.sub(r"^(?:(?:my|the|our|আমার) )+(?=\S)", "", text)


@lru_cache(2000)
def _words(text):
    return frozenset(w for w in key(text).split() if w not in _SMALL_WORDS and not w.isdigit())


def _usually(values):
    """The one that two of the last three have in common."""
    newest = Counter(values[:3]).most_common(1)
    return newest[0][0] if newest and newest[0][1] >= 2 else None


class Memory:
    def __init__(self, store, clock=datetime.now):
        self.store, self.clock = store, clock

    @property
    def on(self):
        return self.store.get("learn")

    def _past(self, about=lambda task: ""):
        """Their tasks, newest first, without what they told us to forget. about(task) names what it is an example of."""
        if not self.on:
            return []
        gone = self.store.forgotten()
        return [x for x in self.store.past() if x.id > max(gone.get("tasks", 0), gone.get(about(x), 0))]

    # ------------------------------------------------ where a task goes

    def _placed(self):
        return [x for x in self._past(lambda x: f"place:{x.section_id}") if x.placed]

    def place(self, title):
        """(section, the title of the task that decided it), or (None, "") when it goes in the first one, like anything else."""
        found, because = self._usual_place(title)
        return (self._section(found), because) if found not in (None, self.store.sections()[0].id) else (None, "")

    def goes_first(self, title):
        """Did they put such things in the first section themselves?"""
        return self._usual_place(title)[0] == self.store.sections()[0].id

    def only_by_its_verb(self, title):
        """The task that decided it, when they have no more than a verb in common: "call the bank" says little about "call mum"."""
        because = self._usual_place(title)[1]
        return because if because and _words(title) & _words(because) <= VERBS else ""

    def _usual_place(self, title):
        """(number of the section, the title of the task that decided it), or (None, "")."""
        past, wanted = self._placed(), _words(title)
        same = next((x for x in past if key(x.title) == key(title)), None)
        if same:
            return same.section_id, ""
        score = Counter()
        for word in sorted(wanted):
            votes = Counter()
            for age, task in enumerate([x for x in past if word in _words(x.title)][:8]):
                votes[task.section_id] += _FADES ** age
            for section_id, vote in votes.items():
                score[section_id] += vote / (sum(votes.values()) + .5) * (.99 if word in VERBS else 1)  # one example is less sure than four, and a noun says more than a verb
        best = max(score, key=score.get, default=None)
        if best is None or score[best] < _SURE:
            return None, ""
        return best, next(x for x in past if x.section_id == best and _words(x.title) & wanted).title

    def _section(self, section_id):
        return next(s for s in self.store.sections() if s.id == section_id)

    # ------------------------------------------------ when it is done

    def _alike(self, title, past):
        """The tasks that are about the same thing: "Gym" and "Go to the gym"."""
        name, words = key(title), _words(title)
        return [x for x in past if x.day and (
            key(x.title) == name or words and len(words & _words(x.title)) / len(words | _words(x.title)) >= .5)]

    def usual_time(self, title):
        alike = self._alike(title, self._past(lambda x: f"time:{key(x.title)}"))
        return _usually([x.time for x in alike])

    def comes_round(self, task):
        """How to repeat a task that they keep adding by hand, or None."""
        name = key(task.title)
        same = [x for x in self._past(lambda x: f"repeat:{key(x.title)}") if x.day and key(x.title) == name]
        if len(same) < 3 or any(x.repeat for x in same):
            return None
        third, second, first = (x.day for x in same[:3])
        for repeat in (Repeat(), Repeat(1, "week", (third.weekday(),)), Repeat(1, "month")):
            if first < second < third and repeat.next_day(first, first) == second and repeat.next_day(first, second) == third:
                return repeat

    def leave_as_it_is(self, task):
        """They do not want this one repeated."""
        self.store.forget(f"repeat:{key(task.title)}", NEVER)

    # ------------------------------------------------ names it hears wrong

    def _corrections(self):
        """{word as it was heard: what they changed it to}"""
        became, gone = {}, self.store.forgotten()
        for task in self._past():
            heard, now = task.heard.split(), task.title.split()
            if len(heard) == len(now) and heard:
                for wrong, right in zip(heard, now):
                    if task.id > gone.get(f"word:{wrong.casefold()}", 0):
                        became.setdefault(wrong.casefold(), []).append(right)
        found = {}
        for wrong, rights in became.items():
            right = _usually(rights)
            if right and right.casefold() != wrong and SequenceMatcher(None, wrong, right.casefold()).ratio() >= .5:
                found[wrong] = right
        return found

    def correct(self, title):
        """The title with the names it always hears wrong put right."""
        known = self._corrections()
        return " ".join(known.get(w.casefold(), w) for w in title.split())

    # ------------------------------------------------ words they taught it

    def meaning(self, text):
        """What they said this stands for, or "". Nearly the same words will do, because ears make mistakes."""
        known, name = {key(said): means for said, means in self.store.taught()}, key(text)
        close = [name] if name in known else get_close_matches(name, known, n=1, cutoff=.87) if len(name) > 5 else []
        return known[close[0]] if close else ""

    def knows(self, said):
        return any(key(old) == key(said) for old, _ in self.store.taught())

    def teach(self, said, means):
        self.unteach(said)
        self.store.teach(said, means)

    def unteach(self, said):
        """True if there was something to forget."""
        same = [old for old, _ in self.store.taught() if key(old) == key(said)]
        for old in same:
            self.store.unteach(old)
        return bool(same)

    # ------------------------------------------------ what they told about themselves

    def tell(self, about, words):
        """Keep it. "I don't like tea" takes the place of "I like tea"."""
        kind, _, what = about.partition(" ")
        if other := {"like": "dislike", "dislike": "like"}.get(kind):
            self.store.untell(f"{other} {what}")
        self.store.tell(about, words)

    def who(self, words):
        """The name of "my wife", or the place of "home", to call or find on the map. "" if they did not say."""
        words = dict(self.store.told()).get(facts.whose(re.sub(plain(r"^(?:my|our|আমার)\s+"), "", plain(words), flags=re.I)), "")
        found = re.search(plain(r"(?:\bis (?:at|in|on|near)|\bis|\bin|\bat|নাম)\s+(\S.*)$"), words) if words else None
        return found[1] if found else ""

    def untell(self, words, now, really=True):
        """Forget "where I live" or "that I live in Dhaka". Returns the sentences that are gone, or would be gone if not really."""
        words = re.sub(r"^(?:that|the fact that|about)\s+", "", words, flags=re.I)
        read = facts.read(words, now)
        if read and read.kind in ("my_name", "call_me") and self.store.get("call_me"):
            gone = [facts.to_you(t("my name is {name}", name=self.store.get("real_name") or self.store.get("call_me")))]
            if really:
                facts.keep_name(self.store, "")
            return gone
        told = self.store.told()
        if read and read.kind == "tell":
            found = [w for about, w in told if about == read.means]
        else:
            found = facts.find(read if read and read.kind == "recall" else facts.about(words), told)
        for about, w in told:
            if w in found and really:
                self.store.untell(about)
        return [facts.to_you(w) for w in found]

    # ------------------------------------------------ what they ask

    def note_question(self, words):
        if self.on:
            self.store.note_question(words, self.clock())

    def _asked(self):
        """(number, moment, words) of their latest questions, newest first."""
        if not self.on:
            return []
        after, since = self.store.forgotten().get("asked", 0), self.clock() - _LATELY
        return [q for q in self.store.asked() if q[0] > after and q[1] >= since]

    def favourites(self):
        """What they ask again and again, most often first."""
        found, gone = {}, self.store.forgotten()
        for number, _, words in self._asked():
            found.setdefault(key(words), []).append((number, words))
        found = {name: uses for name, uses in found.items()
                 if len(uses) >= 2 and uses[0][0] > gone.get(f"ask:{name}", 0)}
        return [uses[0][1] for uses in sorted(found.values(), key=len, reverse=True)[:3]]

    def first_question(self):
        """What they ask first on most days, unless they have asked something today already."""
        days = {}
        for number, at, words in self._asked():
            days[at.date()] = number, words  # the oldest one of each day stays
        firsts = [days[d] for d in sorted(days, reverse=True)[:5]]
        most = Counter(key(words) for _, words in firsts).most_common(1)
        if not most or most[0][1] < 3 or firsts[0][0] <= self.store.forgotten().get(f"ask:{most[0][0]}", 0):
            return ""
        return next(words for _, words in firsts if key(words) == most[0][0])

    def asked_today(self):
        return any(at.date() == self.clock().date() for _, at, _ in self._asked())

    # ------------------------------------------------ showing it, and forgetting it

    def facts(self):
        """Everything it has learned, as sentences."""
        store, found = self.store, []

        def forget(about, number):
            return lambda: store.forget(about, number)

        if store.get("call_me"):
            found.append(Fact(facts.name_told(store), lambda: facts.keep_name(store, "")))
        for about, words in store.told():
            found.append(Fact(facts.to_you(words), lambda about=about: store.untell(about)))
        if store.get("short"):
            found.append(Fact(t("You like short answers."), lambda: store.set("short", False)))
        for said, means in store.taught():
            found.append(Fact(t("“{said}” means “{means}”.", said=said, means=means), lambda said=said: store.unteach(said)))
        newest_task, newest_question = store.newest_ids()
        placed = self._placed()
        for section in store.sections():
            titles = list(dict.fromkeys(x.title for x in placed if x.section_id == section.id))[:3]
            if titles:
                found.append(Fact(t("Things like {items} go in {place}.", items=", ".join(titles), place=group_name(section)),
                                  forget(f"place:{section.id}", newest_task)))
        past, told = self._past(lambda x: f"time:{key(x.title)}"), set()
        for task in past:
            alike = {x.id: x for x in self._alike(task.title, past)}
            usual = _usually([x.time for x in alike.values()])
            if usual and not told & set(alike):
                found.append(Fact(t("{title} is usually {time}.", title=task.title, time=at_time(usual)),
                                  lambda names={key(x.title) for x in alike.values()}: [
                                      store.forget(f"time:{name}", newest_task) for name in names]))
            told |= set(alike)
        for wrong, right in self._corrections().items():
            found.append(Fact(t("When I hear “{wrong}”, I write “{right}”.", wrong=wrong, right=right),
                              forget(f"word:{wrong}", newest_task)))
        first = self.first_question()
        for words in dict.fromkeys(filter(None, [first, *(w for w in self.favourites() if key(w) != key(first))])):
            said = words[:1].upper() + words[1:]
            found.append(Fact(t("You ask “{words}” first on most days, so I answer it when I say hello.", words=said) if words == first
                              else t("You often ask “{words}”.", words=said), forget(f"ask:{key(words)}", newest_question)))
        return found

    def forget_everything(self):
        """The tasks stay. Only what it made of them goes."""
        newest_task, newest_question = self.store.newest_ids()
        self.store.forget("tasks", newest_task)
        self.store.forget("asked", newest_question)
        for said, _ in self.store.taught():
            self.store.unteach(said)
        for about, _ in self.store.told():
            self.store.untell(about)
        facts.keep_name(self.store, "")
        self.store.set("short", False)


def suggestions(memory, examples):
    """The examples to show: first what this person really asks, in their own words."""
    own = [w[:1].upper() + w[1:] for w in memory.favourites() if lang.of(w) == lang.current()]
    known = {key(w) for w in own}
    return (own + [e for e in examples if key(e) not in known])[:len(examples)]
