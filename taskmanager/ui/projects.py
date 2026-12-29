"""Projects: a bigger piece of work with its own list of tasks."""

from ..lang import digits, t
from .kit import BEHIND_BAR, Button, Card, Column, Header, IconButton, Ring, Row, Scroll, TapRow, Text
from .look import color_of, look
from .tasks import one_by_one, when_words


def progress_words(done, total):
    return t("{done} of {total} done", done=done, total=total) if total else t("No tasks yet")


def progress_ring(project, done, total, size):
    part = done / total if total else 0
    return Ring(part, None if part == 1 else digits(round(part * 100)) + "%", color_of(project), look.card_strong, look.ink,
                size=size, thick=size / 11, word_size=size / 4.6)


class ProjectsScreen:
    name = "projects"

    def __init__(self, app):
        self.app = app
        self.open_id = None  # the project being looked at, or None for the list

    def build(self):
        project = self.app.project(self.open_id)
        return self._one(project) if project else self._all()

    def show(self, project_id):
        self.open_id = project_id
        self.app.refresh(slide=1 if project_id else -1)

    def _all(self):
        app = self.app
        body = Column(gap=12, padding=(16, 2, 16, BEHIND_BAR))
        projects = app.store.projects()
        for p in projects:
            done, total = app.store.progress(p.id)
            first = next(iter(app.store.tasks(project_id=p.id)), None)
            words = Column(Text(p.name, 19, "ExtraBold"), Text(progress_words(done, total), 15, "SemiBold", look.soft), gap=1)
            if first:
                when = when_words(first, app.clock().date())
                words.add_widget(Text(t("Next: {title}", title=first.title) + (f" · {when}" if when else ""), 15))
            body.add_widget(TapRow(progress_ring(p, done, total, 66), words, gap=16, padding=(16, 16), color=look.card,
                                   radius=20, on_tap=lambda p=p: self.show(p.id), label=t("Open {name}", name=p.name)))
        if not projects:
            body.add_widget(Card(Text(t("No projects yet."), 19, "ExtraBold"),
                                 Text(t("Use a project for anything that takes several tasks, like a house move or a website."),
                                      16, color=look.soft), gap=4))
        body.add_widget(Button(t("New project"), lambda: app.ask_name(t("New project"), "", self._add), icon="plus"))
        return Header(t("Projects")), Scroll(body)

    def _add(self, name):
        self.open_id = self.app.store.add_project(name).id

    def _one(self, p):
        app = self.app
        done, total = app.store.progress(p.id)
        back = IconButton("left", lambda: self.show(None), t("All projects"), color=look.ink, back=look.card)
        rename = IconButton("pencil", lambda: app.ask_name(
            t("Rename project"), p.name, lambda name: app.store.rename_project(p.id, name)),
            t("Rename project"), color=look.ink, back=look.card)
        body = Column(Card(Row(progress_ring(p, done, total, 84), Text(progress_words(done, total), 20, "ExtraBold"), gap=18)),
                      gap=14, padding=(16, 2, 16, BEHIND_BAR))
        body.add_widget(Button(t("Add a task to this project"), lambda: app.edit(project_id=p.id), icon="plus"))
        return Header(p.name, before=back, after=rename), Scroll(body, self._its_tasks(body, p), app.made_before)

    def _its_tasks(self, body, p):
        app = self.app
        yield from one_by_one(app, body, app.store.tasks(project_id=p.id))
        yield from one_by_one(app, body, app.store.tasks(done=True, project_id=p.id), t("Done"))
        body.add_widget(Card(Button(t("Delete project"), lambda: app.ask_yes(
            t("Delete {title}?", title=p.name), t("Its tasks will stay in your list."), t("Delete project"),
            lambda: self._delete(p)), icon="trash", kind="danger"), padding=2))

    def _delete(self, p):
        self.app.store.delete_project(p.id)
        self.open_id = None
