"""The Claude-powered assistant, with Claude's side of the conversation written out by hand."""
import json
from datetime import date, time

import pytest

from taskmanager.ai import Brain
from taskmanager.device import Device
from taskmanager.repeat import Repeat

MON = date(2026, 12, 28)


class Phone(Device):
    can = {"contacts", "call", "message", "calendar", "google", "maps", "apps"}

    def __init__(self):
        self.did = []

    def contacts(self, name):
        return [("Karim Uddin", "+8801700000000")] if name.lower() in "karim uddin" else []

    def call(self, number):
        self.did.append(("call", number))

    def google(self, query):
        self.did.append(("google", query))

    def events(self, first, last):
        return [("Dentist", "2026-12-28 16:00", "2026-12-28 16:30")]


def says(*blocks, stop="end_turn", **more):
    content = [{"type": "text", "text": b} if isinstance(b, str) else b for b in blocks]
    return {"content": content, "stop_reason": stop, **more}


def uses(name, id="t1", /, **what):
    return {"type": "tool_use", "id": id, "name": name, "input": what}


@pytest.fixture
def phone():
    return Phone()


@pytest.fixture
def brain(store, now, phone):
    return Brain(store, lambda: now, phone)


def results(body):
    return {r["tool_use_id"]: r for r in body["messages"][-1]["content"]}


def test_the_question_goes_out_with_the_tasks_and_the_time(brain, store, now):
    store.add_task("Call mum", day=MON, time=time(17), repeat=Repeat(), now=now)
    body = brain.begin("আজকে আমার কী কাজ আছে?")
    assert body["max_tokens"] >= 8000
    said = json.dumps(body["messages"][-1], ensure_ascii=False)
    assert "Monday 2026-12-28 10:00" in said and "Call mum" in said and "every day" in said
    assert "আজকে আমার কী কাজ আছে?" in said
    json.dumps(body)


def test_a_plain_answer_shows_the_tasks_it_talks_about(brain, store, now):
    mum = store.add_task("Call mum", day=MON, time=time(17), now=now)
    store.add_task("Buy milk", now=now)
    brain.begin("what's on today?")
    reply = brain.take(says("Just one thing today: call mum at 5 PM."))
    assert reply.text == "Just one thing today: call mum at 5 PM."
    assert reply.tasks == [mum]


def test_adds_a_task_and_reports_back(brain, store, now):
    brain.begin("ma ke kal bikal 5 tay call dite hobe, protidin")
    body = brain.take(says(uses("add_task", title="Call Ma", day="2026-12-29", time="17:00", section="Personal",
                                repeat={"every": 1, "unit": "day"}), stop="tool_use"))
    task, = store.tasks()
    assert (task.title, task.day, task.time, task.repeat) == ("Call Ma", date(2026, 12, 29), time(17), Repeat())
    assert task.section_id == store.sections()[1].id
    answer = results(body)["t1"]
    assert "Call Ma" in answer["content"] and not answer.get("is_error")
    reply = brain.take(says("যোগ করেছি।"))
    assert (reply.text, reply.tasks) == ("যোগ করেছি।", [task])


def test_the_conversation_only_ever_grows(brain):
    first = json.dumps(brain.begin("hello")["messages"])
    thinking = {"type": "thinking", "thinking": "", "signature": "abc"}
    brain.take(says(thinking, "Hi."))
    second = brain.begin("and now?")["messages"]
    assert json.dumps(second).startswith(first[:-1])
    assert second[1] == {"role": "assistant", "content": [thinking, {"type": "text", "text": "Hi."}]}


def test_changes_finishes_and_makes_lists(brain, store, now):
    t = store.add_task("Report", day=MON, now=now)
    brain.begin("...")
    body = brain.take(says(uses("change_task", "a", id=t.id, day="none", project="Website"),
                           uses("add_task", "b", title="Buy domain", project="Website"),
                           uses("finish_task", "c", id=t.id), stop="tool_use"))
    assert set(results(body)) == {"a", "b", "c"}
    project, = store.projects()
    assert (project.name, store.progress(project.id)) == ("Website", (1, 2))


@pytest.mark.parametrize("name, what", [
    ("add_task", {"title": " "}), ("add_task", {"title": "x", "day": "tomorrow"}), ("add_task", {}),
    ("add_task", {"title": "x", "time": "09:00"}), ("change_task", {"id": 99}), ("finish_task", {"id": "x"}),
    ("no_such_tool", {}), ("change_setting", {"setting": "background", "value": "purple"}),
    ("add_task", {"title": "x", "day": "2026-12-28", "repeat": {"every": 0, "unit": "day"}})])
def test_a_wrong_tool_call_is_explained_not_crashed_on(name, what, brain, store):
    brain.begin("...")
    body = brain.take(says({"type": "tool_use", "id": "t1", "name": name, "input": what}, stop="tool_use"))
    assert results(body)["t1"]["is_error"] is True
    assert store.tasks() == []


# ---------------------------------------------------------------- it asks before anything that can't be undone

def test_asks_before_calling_and_calls_on_yes(brain, phone):
    brain.begin("call karim")
    found = brain.take(says(uses("find_contact", name="karim"), stop="tool_use"))
    assert "+8801700000000" in results(found)["t1"]["content"]
    asked = brain.take(says(uses("call", "t2", name="Karim Uddin", number="+8801700000000"), stop="tool_use"))
    assert asked.text == "Call Karim Uddin on +8801700000000?" and asked.choices == ("Yes", "No")
    assert phone.did == [] and brain.is_waiting
    body = brain.begin("yes")
    assert phone.did == [("call", "+8801700000000")]
    assert not results(body)["t2"].get("is_error")


def test_no_means_no_in_bangla_too(brain, store, now):
    t = store.add_task("মাকে ফোন করা", day=MON, now=now)
    brain.begin("মাকে ফোন করা মুছে দাও")
    asked = brain.take(says(uses("delete_task", id=t.id), stop="tool_use"))
    assert asked.text == "মাকে ফোন করা মুছে দেব?" and asked.choices == ("হ্যাঁ", "না")
    body = brain.begin("না")
    assert store.tasks() == [t]
    assert "said no" in results(body)["t1"]["content"]


def test_saying_something_else_instead_of_yes_cancels_and_passes_it_on(brain, store, now):
    t = store.add_task("Report", day=MON, now=now)
    brain.begin("delete the report")
    brain.take(says(uses("delete_task", id=t.id), stop="tool_use"))
    body = brain.begin("move it to friday instead")
    assert store.tasks() == [t]
    assert "move it to friday instead" in json.dumps(body["messages"][-1])


def test_quiet_jobs_run_first_and_every_call_gets_one_answer(brain, store, now):
    a, b = store.add_task("A", now=now), store.add_task("B", now=now)
    brain.begin("delete both and add C")
    asked = brain.take(says(uses("delete_task", "1", id=a.id), uses("add_task", "2", title="C"),
                            uses("delete_task", "3", id=b.id), stop="tool_use"))
    assert asked.text == "Delete A?"
    asked = brain.begin("yes")
    assert asked.text == "Delete B?"
    body = brain.begin("no")
    assert [r["tool_use_id"] for r in body["messages"][-1]["content"]] == ["1", "2", "3"]
    assert [x.title for x in store.tasks()] == ["B", "C"]


# ---------------------------------------------------------------- the phone and Google

def test_reads_the_calendar_and_opens_google(brain, phone):
    brain.begin("...")
    body = brain.take(says(uses("read_calendar", "a", first="2026-12-28", last="2026-12-28"),
                           uses("search_google", "b", query="weather Dhaka"), stop="tool_use"))
    assert "Dentist" in results(body)["a"]["content"]
    assert phone.did == [("google", "weather Dhaka")]


def test_a_computer_is_not_offered_what_it_cannot_do(store, now):
    names = {t["name"] for t in Brain(store, lambda: now, Device()).begin("hi")["tools"]}
    assert "call" not in names and "read_calendar" not in names and {"add_task", "web_search"} <= names


def test_settings_and_screens(brain, store):
    brain.begin("...")
    brain.take(says(uses("change_setting", "a", setting="background", value="aurora"),
                    uses("open_screen", "b", screen="calendar"), stop="tool_use"))
    assert store.get("background") == "aurora"
    assert brain.take(says("Here it is.")).open == "calendar"


# ---------------------------------------------------------------- when things go wrong

def test_a_paused_search_is_carried_on(brain):
    brain.begin("who won?")
    body = brain.take(says("Looking", stop="pause_turn", container={"id": "c1"}))
    assert body["messages"][-1]["role"] == "assistant" and body["container"] == "c1"


def test_a_refusal_is_said_kindly_and_forgotten(brain):
    brain.begin("...")
    assert "can't help" in brain.take(says(stop="refusal")).text
    assert len(brain.begin("hello")["messages"]) == 1


def test_it_cannot_go_round_forever(brain):
    step = brain.begin("...")
    for _ in range(40):
        step = brain.take(says(uses("open_screen", screen="tasks"), stop="tool_use"))
        if not isinstance(step, dict):
            break
    assert "try again" in step.text


def test_an_old_conversation_is_put_away(store, now, phone):
    from datetime import timedelta
    clock = [now]
    brain = Brain(store, lambda: clock[0], phone)
    brain.begin("hello"), brain.take(says("Hi."))
    clock[0] += timedelta(hours=1)
    assert len(brain.begin("hello again")["messages"]) == 1


# ---------------------------------------------------------------- projects are not the normal tasks

@pytest.fixture
def two_kinds(store, now):
    move, _ = store.add_project("House move"), store.add_project("Website")
    store.add_task("Call the bank", now=now), store.add_task("Rent a van", project_id=move.id, now=now)
    done = store.add_task("Find a flat", project_id=move.id, now=now)
    store.set_done(done.id, True, now=now)
    return move


def test_the_ai_sees_which_tasks_belong_to_which_project(brain, two_kinds):
    seen = brain.begin("what are my projects?")["messages"][-1]["content"][0]["text"]
    normal, _, projects = seen[seen.index("Normal tasks"):].partition("Open tasks in project House move (1 of 2 done):")
    assert "Normal tasks, in no project:\n1. Call the bank" in normal and "Rent a van" not in normal
    assert projects.startswith("\n2. Rent a van") and "Open tasks in project Website (no tasks yet):\nnone" in projects


def test_the_ai_is_told_to_keep_them_apart(brain):
    guide = brain.begin("hello")["system"]
    assert "normal tasks" in guide and "open_screen" in guide


def test_the_ai_opens_one_project(brain, two_kinds):
    brain.begin("open the house move project")
    brain.take(says(uses("open_screen", screen="projects", project="house move"), stop="tool_use"))
    assert brain.take(says("Here it is.")).open == f"projects/{two_kinds.id}"


def test_the_ai_does_not_make_a_project_by_opening_it(brain, store, two_kinds):
    brain.begin("open the garden project")
    body = brain.take(says(uses("open_screen", screen="projects", project="Garden"), stop="tool_use"))
    assert results(body)["t1"]["is_error"] and "House move, Website" in results(body)["t1"]["content"] and len(store.projects()) == 2


def test_the_ai_knows_what_is_on_the_screen(brain, two_kinds):
    brain.here = two_kinds.id
    assert "On the screen now: project House move" in brain.begin("add buy boxes")["messages"][-1]["content"][0]["text"]


def test_the_ai_is_told_which_task_was_added_last(brain, store, now):
    store.add_task("Call mum", now=now)
    store.add_task("Talk to CO", now=now)
    said = brain.begin("delete the last added task")["messages"][-1]["content"][0]["text"]
    assert "Added last: 2. Talk to CO" in said


def test_nothing_was_added_last_when_there_is_nothing(brain):
    assert "Added last: none" in brain.begin("hello")["messages"][-1]["content"][0]["text"]


def test_the_ai_is_told_to_take_only_the_name(brain):
    guide = brain.begin("hello")["system"]
    assert "“add a task talk to CO” is the task “Talk to CO”" in guide and "Added last" in guide and "never add a task" in guide


# ---------------------------------------------------------------- a task that is there already

def test_a_task_that_is_there_is_not_added_again(brain, store, now):
    there = store.add_task("Talk to CO", day=MON, time=time(18), now=now)
    brain.begin("there is a task named talk to CO. Reschedule it for tomorrow at 5 pm")
    body = brain.take(says(uses("add_task", title="talk to co", day="2026-12-29", time="17:00"), stop="tool_use"))
    answer = results(body)["t1"]
    assert answer["is_error"] and f"number {there.id}" in answer["content"] and "change_task" in answer["content"]
    assert [(x.title, x.day) for x in store.tasks()] == [("Talk to CO", MON)]
    brain.take(says(uses("change_task", "t2", id=there.id, day="2026-12-29", time="17:00"), stop="tool_use"))
    assert [(x.title, x.day, x.time) for x in store.tasks()] == [("Talk to CO", date(2026, 12, 29), time(17))]


def test_a_second_one_with_the_same_name_when_they_want_it(brain, store, now):
    store.add_task("Talk to CO", now=now)
    brain.begin("add another task talk to CO for Friday")
    body = brain.take(says(uses("add_task", title="Talk to CO", day="2027-01-01", another=True), stop="tool_use"))
    assert not results(body)["t1"].get("is_error") and len(store.tasks()) == 2


def test_a_finished_one_does_not_stand_in_the_way(brain, store, now):
    store.set_done(store.add_task("Talk to CO", now=now).id, True, now=now)
    brain.begin("add talk to CO")
    assert not results(brain.take(says(uses("add_task", title="Talk to CO"), stop="tool_use")))["t1"].get("is_error")


def test_the_same_name_in_another_project_is_another_task(brain, store, now):
    store.add_task("Write the plan", project_id=store.add_project("Website").id, now=now)
    brain.begin("add write the plan to the project House")
    body = brain.take(says(uses("add_task", title="Write the plan", project="House"), stop="tool_use"))
    assert not results(body)["t1"].get("is_error") and len(store.tasks()) == 2


def test_the_rules_say_so(brain):
    guide = brain.begin("hello")["system"]
    assert "There is a task named" in guide and "never add" in guide
