from datetime import date, time

import pytest

from taskmanager.store import Store


def test_starts_with_office_and_personal_sections(store):
    assert [s.name for s in store.sections()] == ["Office", "Personal"]


def test_deleted_starter_sections_do_not_come_back(tmp_path):
    first = Store(tmp_path / "a.db")
    first.delete_section(first.sections()[0].id)
    first.close()
    again = Store(tmp_path / "a.db")
    assert [s.name for s in again.sections()] == ["Personal"]
    again.close()


def test_user_can_add_any_section(store):
    gym = store.add_section("Gym")
    assert store.sections()[-1].name == "Gym"
    assert gym.color != store.sections()[0].color


def test_section_names_must_be_unique_and_not_empty(store):
    with pytest.raises(ValueError, match="already"):
        store.add_section(" office ")
    with pytest.raises(ValueError, match="name"):
        store.add_section("   ")


def test_a_section_can_be_renamed(store):
    office = store.sections()[0]
    store.rename_section(office.id, "Work")
    assert store.sections()[0].name == "Work"


def test_deleting_a_section_moves_its_tasks_to_another_section(store):
    office, personal = store.sections()
    task = store.add_task("Email boss", section_id=office.id)
    store.delete_section(office.id)
    assert store.task(task.id).section_id == personal.id


def test_the_last_section_cannot_be_deleted(store):
    office, personal = store.sections()
    store.delete_section(office.id)
    with pytest.raises(ValueError, match="at least one"):
        store.delete_section(personal.id)


def test_task_is_saved_with_everything_the_user_set(tmp_path):
    s = Store(tmp_path / "b.db")
    project = s.add_project("Website launch")
    made = s.add_task("Write copy", notes="Two pages", project_id=project.id,
                      day=date(2027, 1, 5), time=time(15, 30), remind_hour=False)
    s.close()
    s = Store(tmp_path / "b.db")
    task = s.task(made.id)
    assert (task.title, task.notes, task.project_id) == ("Write copy", "Two pages", project.id)
    assert (task.day, task.time) == (date(2027, 1, 5), time(15, 30))
    assert (task.remind_hour, task.remind_due) == (False, True)
    s.close()


def test_task_needs_a_title(store):
    with pytest.raises(ValueError, match="title"):
        store.add_task("  ")


def test_a_time_without_a_day_is_refused(store):
    with pytest.raises(ValueError, match="day"):
        store.add_task("Call", time=time(9, 0))


def test_new_task_goes_to_the_first_section_by_default(store):
    assert store.add_task("Call").section_id == store.sections()[0].id


def test_editing_a_task(store):
    task = store.add_task("Cal bank")
    store.update_task(task.id, title="Call bank", day=date(2027, 1, 1))
    assert store.task(task.id).title == "Call bank"
    assert store.task(task.id).day == date(2027, 1, 1)


def test_done_tasks_leave_the_open_list_and_can_come_back(store):
    task = store.add_task("Call")
    store.set_done(task.id, True)
    assert store.tasks() == []
    assert [t.id for t in store.tasks(done=True)] == [task.id]
    store.set_done(task.id, False)
    assert [t.id for t in store.tasks()] == [task.id]


def test_open_tasks_are_sorted_by_when_they_are_due(store):
    store.add_task("no date")
    store.add_task("later", day=date(2027, 1, 2))
    store.add_task("evening", day=date(2026, 12, 28), time=time(18, 0))
    store.add_task("morning", day=date(2026, 12, 28), time=time(9, 0))
    assert [t.title for t in store.tasks()] == ["morning", "evening", "later", "no date"]


def test_tasks_can_be_filtered(store):
    office, personal = store.sections()
    site = store.add_project("Site")
    store.add_task("a", section_id=office.id, day=date(2027, 1, 1))
    store.add_task("b", section_id=personal.id, project_id=site.id)
    assert [t.title for t in store.tasks(section_id=personal.id)] == ["b"]
    assert [t.title for t in store.tasks(project_id=site.id)] == ["b"]
    assert [t.title for t in store.tasks(day=date(2027, 1, 1))] == ["a"]


def test_calendar_knows_which_days_have_tasks(store):
    office, personal = store.sections()
    store.add_task("a", section_id=office.id, day=date(2027, 1, 1))
    store.add_task("b", section_id=personal.id, day=date(2027, 1, 1))
    store.add_task("c", section_id=office.id, day=date(2027, 2, 1))
    assert store.colors_by_day(2027, 1) == {date(2027, 1, 1): [office.color, personal.color]}


def test_project_progress_counts_done_and_total(store):
    site = store.add_project("Site")
    first = store.add_task("a", project_id=site.id)
    store.add_task("b", project_id=site.id)
    store.set_done(first.id, True)
    assert store.progress(site.id) == (1, 2)


def test_deleting_a_project_keeps_its_tasks(store):
    site = store.add_project("Site")
    task = store.add_task("a", project_id=site.id)
    store.delete_project(site.id)
    assert store.projects() == []
    assert store.task(task.id).project_id is None


def test_settings_have_defaults_and_are_remembered(tmp_path):
    s = Store(tmp_path / "c.db")
    assert s.get("background") == "mist"
    assert s.get("speak") is True
    s.set("background", "dark")
    s.close()
    s = Store(tmp_path / "c.db")
    assert s.get("background") == "dark"
    s.close()


def test_unknown_settings_are_refused(store):
    with pytest.raises(KeyError):
        store.set("colour", "x")
