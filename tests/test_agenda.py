from datetime import date, time

from taskmanager.agenda import groups


def test_tasks_are_grouped_by_how_soon_they_are(store, now):
    def add(title, day=None, at=None):
        store.add_task(title, day=day, time=at, now=now)

    add("late day", date(2026, 12, 27))
    add("late today", date(2026, 12, 28), time(9, 0))
    add("today", date(2026, 12, 28), time(15, 0))
    add("tomorrow", date(2026, 12, 29))
    add("this week", date(2027, 1, 3))
    add("later", date(2027, 1, 4))
    add("someday")
    assert [(name, [t.title for t in tasks]) for name, tasks in groups(store.tasks(), now)] == [
        ("Overdue", ["late day", "late today"]),
        ("Today", ["today"]),
        ("Tomorrow", ["tomorrow"]),
        ("Next 7 days", ["this week"]),
        ("Later", ["later"]),
        ("No date specified", ["someday"]),
    ]


def test_empty_groups_are_left_out(store, now):
    store.add_task("someday", now=now)
    assert [name for name, _ in groups(store.tasks(), now)] == ["No date specified"]
