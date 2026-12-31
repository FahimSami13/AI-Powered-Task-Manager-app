"""More jobs of the assistant (assistant.py): undoing, renaming, many tasks at once, and answers about one task or about time.

sense.py and bangla_sense.py find these in freely worded sentences.
"""

import re
from dataclasses import replace
from datetime import datetime, timedelta

from . import already, bangla, orders
from .backgrounds import NAMES
from .lang import group_name, t, tn
from .match import best
from .understand import Command, capital
from .when import at_time, long_date, pull_when

_FIRST = r"(?:the )?(?:first|1st|number one|one)(?: one)?|প্রথম(?:টা|টি)?|এক নম্বর(?:টা)?|১ নম্বর(?:টা)?"
_SECOND = r"(?:the )?(?:second|2nd|number two|two|other)(?: one)?|দ্বিতীয়(?:টা|টি)?|দুই নম্বর(?:টা)?|২ নম্বর(?:টা)?|পরেরটা"
_THIRD = r"(?:the )?(?:third|3rd|number three|three)(?: one)?|তৃতীয়(?:টা|টি)?|তিন নম্বর(?:টা)?|৩ নম্বর(?:টা)?"
_LAST = r"(?:the )?last(?: one)?|শেষের(?:টা|টি)|শেষটা"


def _and(*parts):
    return " ".join(p for p in parts if p)


_CAN_BE_A_NAME = {"add", "unknown", "errand", "talk", "wonder", "about", "tell", "when", "whether", "spoken_of"}  # what the name of a task may look like
_CHANGES = {"move", "delete", "rename", "place", "spoken_of"}


class Deeds:
    # ------------------------------------------------ one that is there already

    def _there_already(self, text, now, mine):
        """"There is a task named talk to CO, reschedule it for tomorrow": (what to do with "it", None), or (text, our answer)."""
        if already.an_hour_before(text):
            return text, Reply(t("I always remind you one hour before, and again when it is due."))
        if already.without_a_name(text):
            self._doing = Command("spoken_of")
            return text, self._ask_its_name()
        if already.only_reschedule(text):
            return "reschedule it" if self.is_waiting and self._waiting[0] == "with_it" else "reschedule a task", None
        there = already.read(text, now, mine, self.is_waiting and self._waiting[0] not in ("with_it", "when"))
        if not there or not there.name:
            return there.order if there else text, None
        self._waiting, self._chosen, self._saying = None, None, there.order or text
        if there.order and len(those := already.several(there.name, mine.tasks)) > 1:
            self._it, self._lately = None, (tuple(x.id for x in those), now, self._turn - 1)
            return re.sub(r"\bit\b", "them", there.order, count=1).replace(bangla.plain("এটা "), bangla.plain("ওগুলো") + " ", 1), None
        self._doing = self._understand(there.order, now) if there.order else Command("spoken_of", there.name)
        task, sorry = self._find(there.name)
        if not task:
            return text, sorry
        self._it, self._lately = task.id, ((task.id,), now, self._turn - 1)
        return (there.order, None) if there.order else (text, self._do_spoken_of(self._doing, now, task))

    def _do_spoken_of(self, c, now, task=None):
        """They only said that it is there. What they want with it is still to come."""
        task = task or self._chosen
        self._it = task.id
        self.store.set("spoken_of", [task.id, now.isoformat()])
        when = task.day and self._day_and_time(task, now)
        return self._ask(_and(t("{title} is on your list, due {when}.", title=task.title, when=when) if when else t("{title} is on your list, with no date.", title=task.title), t("What should I do with it?")),
                         "with_it", task.id, tasks=[task])

    def _answer_with_it(self, command, text, now, task_id):
        if command.kind == "no":
            return Reply(t("Okay, never mind."))
        return self._answer_when(command, text, now, task_id)  # only a time. Anything else is an order of its own

    def _do_it_to(self, task, c, now):
        self._doing, self._chosen = c, task
        return getattr(self, "_do_" + c.kind)(replace(c, title=task.title), now)

    def _ask_its_name(self, c=None):
        return self._ask(t("Which task? Say its name too."), "its_name", c or self._doing)

    def _answer_its_name(self, command, text, now, c):
        """The name on its own, or "the task is talk to CO, for tomorrow at 5". None when they went on with something else."""
        if command.kind == "no" and len(text.split()) < 4:
            return Reply(t("Okay, never mind."))
        name, at = already.answer(text, now, self._mine(now))
        if not name or not best(name, self.store.tasks(), .85) and (command.kind not in _CAN_BE_A_NAME or already.is_new(text, self._mine(now))):
            return None
        if at and c.kind == "move" and not c.day:
            c = replace(c, day=at.day, time=at.time, day_guessed=at.day_guessed)
        self._doing, self._chosen = c, None
        task, sorry = self._find(name)
        return self._do_it_to(task, c, now) if task else sorry

    def _not_there(self, wanted, now):
        """Nothing is called like that. The nearest one may be what they mean, or it is still to be added."""
        c, name = self._doing, self._typed(wanted) if self._typed else wanted
        sorry = t("I can't find a task called {title}.", title=name)
        if self._several or c.kind not in _CHANGES:
            return Reply(sorry)
        if near := already.nearest(wanted, self.store.tasks()):
            return self._ask(_and(sorry, t("Do you mean {title}?", title=near.title)), "that_one", replace(c, title=wanted), near, yes_no=True, tasks=[near])
        if c.kind == "spoken_of" or c.kind == "move" and c.day and not c.shift:
            add = t("Should I add it for {when}?", when=self._day_and_time(c, now)) if c.day else t("Should I add it?")
            return self._ask(_and(sorry, add), "instead", c, name, yes_no=True)
        return Reply(sorry)

    def _answer_instead(self, command, text, now, c, name):
        if command.kind == "yes":
            given = self._as_title(name, now)
            return self._do_add(replace(given, day=given.day or c.day, time=given.time or c.time), now)
        return self._answer_its_name(command, text, now, c)

    # ------------------------------------------------ which one, and undoing

    def _ask_which(self, tasks):
        """Two of their tasks fit what they said."""
        shown = [self._item(x, self.clock(), with_day=True) for x in tasks[:4]]
        ask = self._ask(_and(t("Which one do you mean?"), f"{', '.join(shown[:-1])}, {t('or')} {shown[-1]}?"), "which", self._doing, tasks[:4], tasks=tasks[:4])
        ask.choices = tuple(shown)
        return ask

    def _answer_which(self, command, text, now, doing, tasks):
        if command.kind == "no":
            return Reply(t("Okay, never mind."))
        said = text.strip(" .!?।")
        place = next((n for n, pattern in ((0, _FIRST), (1, _SECOND), (2, _THIRD), (-1, _LAST)) if re.fullmatch(pattern, said, re.I)), None)
        shown = [self._item(x, now, with_day=True) for x in tasks]
        if said in shown:
            chosen = tasks[shown.index(said)]
        elif place is not None and place < len(tasks):
            chosen = tasks[place]
        else:
            fits = best(said, tasks, .4) or [x for x in tasks if x.day and x.day == pull_when(said, now).day]
            if len(fits) != 1:
                return None
            chosen = fits[0]
        self._chosen = chosen
        return getattr(self, "_do_" + doing.kind)(doing, now)

    def _do_undo(self, c, now):
        if not self._changed or c.means and self._turn - self._changed_at > 1:  # "no, leave it" is about what was said just now
            return Reply(t("Okay, I left it.") if c.means else t("There is nothing to undo."))
        self.store.put_back(*self._changed)
        self._took_back = True
        return Reply(t("Okay, I took that back."))

    def _do_wrong(self, c, now):
        if self._changed:
            return self._ask(t("Sorry about that. Should I undo it?"), "undo", yes_no=True)
        return Reply(t("Sorry about that. Please say it again in other words."))

    def _answer_undo(self, command, text, now):
        if command.kind == "yes":
            undone = self._do_undo(command, now)
            return replace(undone, text=_and(undone.text, t("What did you want me to do?")))
        if command.kind == "no":
            return Reply(t("Okay, I left it."))

    # ------------------------------------------------ one task

    def _do_rename(self, c, now):
        if c.project:
            return self._rename_project(c)
        task, sorry = self._find(c.title)
        if not task:
            return sorry
        new = self.store.update_task(task.id, title=c.means, now=now)
        return Reply(t("“{old}” is now “{new}”.", old=task.title, new=new.title), tasks=[new])

    def _do_undone(self, c, now):
        """They have not done it, so it must be on the list."""
        open_ones = best(self.memory.meaning(c.title) or c.title, self.store.tasks())
        if len(open_ones) == 1:
            task = open_ones[0]
            when = t("It is due {when}.", when=self._day_and_time(task, now)) if task.day else ""
            return Reply(_and(t("Okay, {title} is still on your list.", title=task.title), when), tasks=[task])
        ticked = best(c.title, [x for x, _ in self.store.finished(50)])
        if open_ones or not ticked:
            return self._find(c.title)[1] or Reply(t("Okay."))
        self.store.set_done(ticked[0].id, False, now=now)
        back = best(ticked[0].title, self.store.tasks())
        return Reply(t("Okay, {title} is back on your list.", title=ticked[0].title), tasks=back[:1])

    def _already_done(self, words):
        """Something they ticked off lately that fits these words."""
        lately = self.clock() - timedelta(days=30)
        return next(iter(best(words, [x for x, at in self.store.finished(50) if at >= lately], .75)), None)

    def _do_whether(self, c, now):
        """"Did I call the bank?", "Do I have to call the bank today?"."""
        ticked = self._already_done(c.title)
        task, sorry = self._find(c.title)
        if not task:
            return Reply(t("Yes, {title} is done.", title=ticked.title)) if ticked else sorry
        when = t("It is due {when}.", when=self._day_and_time(task, now)) if task.day else t("It has no date yet.")
        return Reply(_and(t("{title} is still open.", title=task.title), when), tasks=[task])

    def _shift(self, task, by, now):
        """"One hour later"."""
        if not task.day or by.seconds and not task.time:
            return self._ask(t("When should I move {title} to?", title=task.title), "when", task.id, tasks=[task])
        at = datetime.combine(task.day, task.time or datetime.min.time()) + by
        task = self.store.update_task(task.id, day=at.date(), time=task.time and at.time(), now=now)
        return Reply(_and(t("Moved {title} to {when}.", title=task.title, when=self._day_and_time(task, now)), self._promise(task, now)), tasks=[task])

    # ------------------------------------------------ many tasks at once

    def _those(self, c):
        found = self.store.tasks(day=c.from_day, project_id=c.project and c.project.id, section_id=c.section and c.section.id)
        return found if c.project or not c.section else [x for x in found if not x.project_id]

    def _one_of_those(self, c):
        """"Delete the task from the website project": the only one there, or they say which."""
        tasks = self._those(c)
        if not tasks:
            return Reply(t("Nothing {scope}.", scope=t("in {place}", place=group_name(c.project or c.section))))
        if len(tasks) > 1:
            return self._ask_which(tasks)
        return self._ask(t("Delete {title}?", title=tasks[0].title), "delete", tasks[0], yes_no=True, tasks=tasks)

    def _names(self, tasks):
        return self._join([x.title for x in tasks])

    def _done_all(self, c, now):
        tasks = self._those(c)
        if not tasks:
            return Reply(t("Nothing on your list."))
        if not c.from_day and len(tasks) > 1:
            return self._ask(t("Tick off all {n} tasks?", n=len(tasks)), "done_all", tasks, yes_no=True, tasks=tasks)
        return self._tick(tasks, now)

    def _tick(self, tasks, now):
        for task in tasks:
            self.store.set_done(task.id, True, now=now)
        return Reply(tn(len(tasks), "I ticked off 1 task: {items}.", "I ticked off {n} tasks: {items}.", items=self._names(tasks)))

    def _answer_done_all(self, command, text, now, tasks):
        if command.kind == "yes":
            return self._tick(tasks, now)
        if command.kind == "no":
            return Reply(t("Okay, I left it."))

    def _delete_all(self, c, now):
        tasks = self._those(c)
        if not tasks:
            return Reply(t("Nothing on your list."))
        return self._ask(tn(len(tasks), "Delete 1 task: {items}?", "Delete {n} tasks: {items}?", items=self._names(tasks)),
                         "delete_all", tasks, yes_no=True, tasks=tasks)

    def _answer_delete_all(self, command, text, now, tasks):
        if command.kind == "yes":
            for task in tasks:
                self.store.delete_task(task.id)
            return Reply(tn(len(tasks), "Deleted 1 task.", "Deleted {n} tasks."))
        if command.kind == "no":
            return Reply(t("Okay, I kept them."))

    def _do_clear_done(self, c, now):
        tasks = self.store.tasks(done=True)
        if not tasks:
            return Reply(t("There are no finished tasks to remove."))
        return self._ask(tn(len(tasks), "Remove 1 finished task for good?", "Remove {n} finished tasks for good?"), "delete_all", tasks, yes_no=True)

    def _move_all(self, c, now):
        tasks = self._those(c)
        moving = [x for x in tasks if not x.repeat]
        for task in moving:
            self.store.update_task(task.id, day=c.day, time=c.time or task.time, now=now)
        if not moving:
            return Reply(t("There is nothing to move."))
        moved = [self.store.task(x.id) for x in moving]
        return Reply(_and(tn(len(moving), "Moved 1 task to {when}: {items}.", "Moved {n} tasks to {when}: {items}.",
                             when=self._day_and_time(replace(moved[0], time=c.time), now), items=self._names(moving)),
                          len(moving) < len(tasks) and t("The ones that repeat stay as they are.")), tasks=moved)

    def _do_drop(self, c, now):
        if c.missing:
            return self._which_project(c, now)
        group = c.project or c.section
        if c.section and len(self.store.sections()) < 2:
            return Reply(t("Keep at least one section."))
        return self._ask(t("Delete {name}? Its tasks will stay.", name=group_name(group)), "drop", c, yes_no=True)

    def _answer_drop(self, command, text, now, c):
        if command.kind == "yes":
            if c.project:
                self.store.delete_project(c.project.id)
            else:
                self.store.delete_section(c.section.id)
            return Reply(t("Deleted {title}.", title=group_name(c.project or c.section)))
        if command.kind == "no":
            return Reply(t("Okay, I kept it."))

    # ------------------------------------------------ questions

    def _do_now(self, c, now):
        """"What should I do now?"."""
        late = self.overdue()
        coming = next((x for x in self.store.tasks() if x.day and x not in late), None)
        if late:
            return Reply(t("Start with {title}. It is late, it was due {when}.", title=late[0].title, when=self._day_and_time(late[0], now)), tasks=late[:1])
        if coming:
            return Reply(t("Nothing is late. Next is {title}, {when}.", title=coming.title, when=self._day_and_time(coming, now)), tasks=[coming])
        return Reply(t("Nothing is waiting for you. Enjoy your time."))

    def _do_finished(self, c, now):
        """"What have I done today?"."""
        day = c.day
        ticked = [x for x, at in self.store.finished(200) if not day or at.date() == day]
        scope = self._on(day, now.date()) if day else ""
        if not ticked:
            return Reply(_and(t("You have not ticked anything off {scope}.", scope=scope) if day else t("You have not ticked anything off yet.")))
        items = self._names(ticked)
        if day:
            return Reply(tn(len(ticked), "You finished 1 task {scope}: {items}.", "You finished {n} tasks {scope}: {items}.", scope=scope, items=items))
        return Reply(tn(len(ticked), "You finished 1 task: {items}.", "You finished {n} tasks: {items}.", items=items))

    def _do_about(self, c, now):
        """Their tasks with certain words in them: "do I have anything with Karim?"."""
        words = [w for w in c.title.split()]
        tasks = [x for x in (self.store.tasks_on(c.day) if c.day else self.store.tasks())
                 if best(" ".join(words), [x], .5) and (not c.section or x.section_id == c.section.id) and (not c.project or x.project_id == c.project.id)]
        if not tasks:
            return Reply(t("Nothing with “{words}” {scope}.", words=c.title, scope=self._on(c.day, now.date())) if c.day else
                         t("Nothing with “{words}”.", words=c.title))
        items = self._join([self._item(x, now, with_day=not c.day) for x in tasks])
        return Reply(tn(len(tasks), "You have 1 task with “{words}”: {items}.", "You have {n} tasks with “{words}”: {items}.", words=c.title, items=items),
                     tasks=tasks)

    def _do_clock(self, c, now):
        return Reply(capital(t("It is {time}.", time=at_time(now.time()).removeprefix("at ").removesuffix("-এ").removesuffix("য়"))))

    def _do_date(self, c, now):
        if c.day and c.day != now.date():
            return Reply(t("Tomorrow is {date}.", date=long_date(c.day)))
        return Reply(t("Today is {date}.", date=long_date(now.date())))

    # ------------------------------------------------ small talk

    def _do_hearing(self, c, now):
        return Reply(t("Yes, I can hear you. Tell me what you have to do."))

    def _next_background(self):
        names = list(NAMES)
        chosen = names[(names.index(self.store.get("background")) + 1) % len(names)]
        self.store.set("background", chosen)
        return Reply(t("I changed the background to {name}.", name=t(NAMES[chosen])))

    # ------------------------------------------------ something else

    def _do_unknown(self, c, now):
        """Say what was heard, and offer the nearest useful thing. Never do something they did not ask for."""
        if c.means == "question":
            return replace(self._do_wonder(c, now), chat=False)  # the news and the weather: only the internet knows
        if c.means == "thing" and orders.is_order(c.title):  # never a task called "delete the last added task"
            return Reply(t("Which task? Say its name too."))
        if c.means == "thing":
            return self._ask(t("I heard “{words}”. Should I add it as a task?", words=c.title), "new", c.title, yes_no=True)
        return Reply(t("Sorry, I didn't catch that. Please say it once more."))

    def _answer_google(self, command, text, now, words):
        if command.kind == "yes":
            return self._do_errand(Command("errand", words, missing=("google",)), now)
        if command.kind == "no":
            return Reply(t("Okay, never mind."))

    def _answer_new(self, command, text, now, words):
        if command.kind == "yes":
            return self._do_add(self._as_title(words, now), now)
        if command.kind == "no":
            return Reply(t("Okay, I won't add it. Please say it in other words."))


from .assistant import Reply  # noqa: E402  (the two files need each other)
