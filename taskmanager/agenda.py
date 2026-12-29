"""Which tasks are late, and how to group the rest by how soon they are."""

from datetime import datetime


def is_overdue(task, now):
    if task.done or task.day is None:
        return False
    if task.time is None:
        return task.day < now.date()
    return datetime.combine(task.day, task.time) < now


def groups(tasks, now):
    """[("Overdue", [...]), ("Today", [...]), ...] with the empty groups left out."""
    today = now.date()

    def group(task):
        if task.day is None:
            return "No date specified"
        if is_overdue(task, now):
            return "Overdue"
        days = (task.day - today).days
        return {0: "Today", 1: "Tomorrow"}.get(days, "Next 7 days" if days < 7 else "Later")

    found = {name: [] for name in ("Overdue", "Today", "Tomorrow", "Next 7 days", "Later", "No date specified")}
    for task in tasks:
        found[group(task)].append(task)
    return [(name, items) for name, items in found.items() if items]
