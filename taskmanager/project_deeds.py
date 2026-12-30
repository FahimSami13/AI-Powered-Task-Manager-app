"""What the assistant does with projects: names them, tells what is in one, opens one, and keeps them apart from the normal tasks.

What was said is understood in project_sense.py.
"""

from dataclasses import replace

from .agenda import is_overdue
from .lang import group_name, t, tn
from .orders import Place
from .project_sense import named
from .understand import Command

_BUTTONS = 3


def _and(*parts):
    return " ".join(p for p in parts if p)


def place(name):
    """("projects", 3) for "projects/3", which is one project, and ("tasks", None) for any other screen."""
    screen, _, number = name.partition("/")
    return screen, int(number) if number.isdigit() else None


class Projects:
    here = None      # the number of the project that is open on the screen
    _about = None    # (the number of the project they spoke about last, when)

    # ------------------------------------------------ which one

    def _project_here(self, projects, now):
        """The one that "this project" means."""
        spoken = self._about[0] if self._about and now - self._about[1] < self.TALK_LASTS else None
        return next((p for number in (self.here, spoken) for p in projects if p.id == number), None)

    def _which_project(self, c, now):
        """They have to say which one, or it is not there yet."""
        name, projects = c.missing[1], self.store.projects()
        if not projects and not name:
            return self._no_projects()
        if not name:
            ask = self._ask(t("Which project?"), "project", c)
            ask.choices = tuple(p.name for p in projects[:_BUTTONS])
            return ask
        have = projects and t("You have {projects}.", projects=self._join([p.name for p in projects]))
        if c.kind == "drop":
            return Reply(_and(t("There's no {name} project.", name=name), have))
        if not projects:
            return self._ask(t("There's no {name} project yet. Should I make it?", name=name), "missing", c, yes_no=True)
        return self._ask(_and(t("There's no {name} project.", name=name), have, t("Should I make a new one?")), "missing", c, yes_no=True)

    def _answer_project(self, command, text, now, c):
        project = named(text, self.store.projects())
        if project:
            return getattr(self, "_do_" + c.kind)(replace(c, missing=(), project=project, section=None), now)
        if command.kind == "no":
            return self._do_add(replace(c, missing=()), now) if c.kind == "add" else Reply(t("Okay, never mind."))

    def _no_projects(self):
        return self._ask(t("You have no projects yet. Should I start one?"), "start_project", yes_no=True)

    def _answer_start_project(self, command, text, now):
        if command.kind == "yes":
            return self._do_add_project(Command("add_project"), now)
        if command.kind == "no":
            return Reply(t("Okay."))

    # ------------------------------------------------ telling about them

    def _how_far(self, project):
        done, total = self.store.progress(project.id)
        return t("{done} of {total} done", done=done, total=total) if total else t("no tasks yet")

    def _do_projects(self, c, now):
        """All of them: their names, how many, or what is still to do in them."""
        projects = self.store.projects()
        if not projects:
            return Reply(t("No projects yet."), open=c.screen) if c.screen else self._no_projects()
        if c.means == "tasks":
            return self._tasks_of_all(c, now)
        names = self._join([p.name for p in projects])
        if c.means == "count":
            return Reply(tn(len(projects), "You have 1 project: {items}.", "You have {n} projects: {items}.", items=names))
        if c.screen:
            return Reply(t("Here are your projects: {names}.", names=names), open=c.screen)
        items = [t("{name}, {far}", name=p.name, far=self._how_far(p)) for p in projects]
        return Reply(tn(len(projects), "You have 1 project: {items}.", "You have {n} projects: {items}.", items=self._join(items)),
                     choices=tuple(t("Open {name}", name=p.name) for p in projects[:_BUTTONS]))

    def _tasks_of_all(self, c, now):
        tasks = [x for x in self._chosen_days(c, now) if x.project_id]
        scope = _and(t("in your projects"), self._scope(c, now))
        if not tasks:
            return Reply(t("Nothing {scope}.", scope=scope))
        return Reply(_and(tn(len(tasks), "You have 1 task {scope}.", "You have {n} tasks {scope}.", scope=scope), self._by_project(tasks, now, with_day=not c.day)),
                     tasks=self._in_order(tasks))

    def _in_order(self, tasks):
        """First the normal ones, then project after project."""
        places = [None, *(p.id for p in self.store.projects())]
        return sorted(tasks, key=lambda x: places.index(x.project_id))

    def _by_project(self, tasks, now, with_day):
        """"In House move: Rent a van. In Website: Write the home page.\""""
        return _and(*(t("In {place}: {items}.", place=p.name, items=self._join([self._item(x, now, with_day=with_day) for x in inside]))
                      for p in self.store.projects() if (inside := [x for x in tasks if x.project_id == p.id])))

    def _do_project(self, c, now):
        """One project: how far it is, and what is left."""
        if not c.project:
            return self._which_project(c, now)
        if c.means == "done":
            done = self.store.tasks(done=True, project_id=c.project.id)
            return Reply(t("Done in {name}: {items}.", name=c.project.name, items=self._names(done)) if done else t("Nothing in {name} is done yet.", name=c.project.name))
        done, total = self.store.progress(c.project.id)
        tasks = self.store.tasks(project_id=c.project.id)
        if not total:
            return Reply(t("{name} has no tasks yet. Tell me what to add to it.", name=c.project.name))
        if not tasks:
            return Reply(t("{name} is finished: {far}.", name=c.project.name, far=self._how_far(c.project)))
        return Reply(_and(t("{name}: {far}.", name=c.project.name, far=self._how_far(c.project)), self._still_to_do(tasks, now)), tasks=tasks)

    def _still_to_do(self, tasks, now):
        return t("Still to do: {items}.", items=self._join([self._item(x, now, with_day=True) for x in tasks]))

    def _open_project(self, project, now):
        tasks = self.store.tasks(project_id=project.id)
        self._about, self._opened = (project.id, now), (Place("project", project, ""), self._turn)
        far = self._how_far(project)
        return Reply(_and(t("Here is {name}.", name=project.name), far[:1].upper() + far[1:] + t("."), tasks and self._still_to_do(tasks, now)),
                     tasks=tasks, open=f"projects/{project.id}")

    def _do_whose(self, c, now):
        """"Which project is the van in?\""""
        task, sorry = self._find(c.title)
        if not task:
            return sorry
        place = self._place_of(task)
        if task.project_id:
            return Reply(t("{title} is in {place}.", title=task.title, place=place.name), tasks=[task])
        return Reply(t("{title} is not in a project. It is in {place}.", title=task.title, place=group_name(place)), tasks=[task])

    # ------------------------------------------------ changing one

    def _rename_project(self, c):
        old = c.project.name
        try:
            self.store.rename_project(c.project.id, c.means)
        except ValueError as problem:
            return Reply(str(problem))
        return Reply(t("“{old}” is now “{new}”.", old=old, new=c.means))

    def _take_out(self, task, project, now):
        if task.project_id != project.id:
            return Reply(t("{title} is not in {place}.", title=task.title, place=project.name), tasks=[task])
        task = self.store.update_task(task.id, project_id=None, now=now)
        return Reply(t("I took {title} out of {project}. It is a normal task in {place} now.", title=task.title, project=project.name, place=group_name(self._place_of(task))), tasks=[task])

    # ------------------------------------------------ the normal tasks beside them

    def _apart(self, tasks, now, with_day):
        """The normal tasks, and after them what is in each project."""
        own = [x for x in tasks if not x.project_id]
        return _and(own and t("Not in a project: {items}.", items=self._join([self._item(x, now, with_day=with_day) for x in own])), self._by_project(tasks, now, with_day))

    def _late_ones(self, tasks, now):
        return [x for x in tasks if is_overdue(x, now)]


from .assistant import Reply  # noqa: E402  (which needs this)
