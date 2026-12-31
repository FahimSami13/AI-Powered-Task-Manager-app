"""An order has a task's name in it, and words around the name. Only the name may become the task."""

from datetime import date, time, timedelta

import pytest

from taskmanager.assistant import Assistant

TODAY, TOMORROW = date(2026, 12, 28), date(2026, 12, 29)


@pytest.fixture
def bolt(store, now):
    office, personal = store.sections()
    move, web = store.add_project("House move"), store.add_project("Website")
    for title, section, project in (("Call the bank", office, None), ("Buy milk", personal, None), ("Pack the plates", personal, move), ("Write the home page", office, web)):
        store.add_task(title, section_id=section.id, project_id=project and project.id, now=now)
    return Assistant(store, clock=lambda: now)


def say(bolt, *parts):
    """The tasks that are new afterwards, as (title, section, project), and the last answer."""
    store = bolt.store
    before = {x.id for x in store.tasks()}
    for part in parts:
        reply = bolt.hear(part)
    sections, projects = {s.id: s.name for s in store.sections()}, {p.id: p.name for p in store.projects()}
    return [(x.title, sections[x.section_id], projects.get(x.project_id)) for x in sorted(store.tasks(), key=lambda x: x.id) if x.id not in before], reply


# ---------------------------------------------------------------- the name, and not the words around it

@pytest.mark.parametrize("said", """add a task Talk to CO
add a task. Talk to CO
add a task, talk to CO
add a task: talk to CO
add task talk to CO
add the task talk to CO
add one more task talk to CO
add another task talk to CO
add a new task named talk to CO
add a task name talk to CO
add a task by the name talk to CO
add a task by the name of talk to CO
add a task with the name talk to CO
add a task that is talk to CO
add a task which is talk to CO
add a task that says talk to CO
add a task and the name is talk to CO
add a task and call it talk to CO
add a task the name of the task is talk to CO
add a task the task is talk to CO
add a task to my list talk to CO
add a task for me talk to CO
add a task that I have to talk to CO
add a task and remind me to talk to CO
let's add a task talk to CO
so bolt can you add a task talk to CO
insert a task talk to CO
write a task talk to CO
save a task talk to CO
give me a task talk to CO
task talk to CO
new task talk to CO
add tasks talk to CO
add to do talk to CO
add talk to CO as a task
add talk to CO as a new task
add talk to CO to my task list
talk to CO add this task
talk to CO add it as a task
talk to CO add this as a task
I have a task talk to CO
talk to CO""".splitlines())
def test_only_the_name_becomes_the_task(bolt, said):
    added, reply = say(bolt, said)
    assert added == [("Talk to CO", "Office", None)], reply.text


@pytest.mark.parametrize("said", """at a task talk to CO
and a task talk to CO
had a task talk to CO
ad a task talk to CO
added a task talk to CO
adding a task talk to CO
app a task talk to CO
at task talk to CO
at the task talk to CO
at a new task talk to CO
a task talk to CO
a new task talk to CO
edit a task talk to CO
add a tusk talk to CO
add a desk talk to CO
bold add a task talk to CO
bold at a task talk to CO
hey bold and a task talk to CO""".splitlines())
def test_what_the_ears_get_wrong_in_an_order_is_put_right(bolt, said):
    added, reply = say(bolt, said)
    assert added == [("Talk to CO", "Office", None)], reply.text


@pytest.mark.parametrize("said, title", [
    ("add a task called add a user to the group", "Add a user to the group"), ("add a task go to office", "Go to office"), ("add a task call the office", "Call the office"),
    ("add a task by milk and eggs", "Buy milk and eggs"), ("add a task clean the desk", "Clean the desk"), ("add a task name the kitten", "Name the kitten"), ("add a new desk for my room", "New desk for my room"),
    ("add a task finish the task list", "Finish the task list"), ("add a task I have to call mum", "Call mum"), ("add an urgent task talk to CO", "Urgent: talk to CO"),
    ("add a task take the files to office", "Take the files to office"), ("add a task work on website", "Work on website"), ("remind me to delete the last task of the exam", "Delete the last task of the exam"),
    ("add a task delete the old photos", "Delete the old photos"), ("add a task mark the exam papers", "Mark the exam papers"), ("add a task show the plan to CO", "Show the plan to CO"),
    ("add a task prepare the report on personal growth", "Prepare the report on personal growth"),
])
def test_the_name_keeps_all_its_own_words(bolt, said, title):
    added, reply = say(bolt, said)
    assert [x[0] for x in added] == [title], reply.text


@pytest.mark.parametrize("said, day, at", [
    ("add a task tomorrow in office talk to CO at 5 pm", TOMORROW, time(17)), ("at a task talk to CO tomorrow", TOMORROW, None), ("add a task in office for tomorrow talk to CO", TOMORROW, None),
    ("add a task for tomorrow in the office section called talk to CO", TOMORROW, None), ("add a task talk to CO tomorrow at 5 pm in the office section", TOMORROW, time(17)),
    ("in the office section add a task for today talk to CO", TODAY, None),
])
def test_the_time_may_stand_anywhere(bolt, store, said, day, at):
    added, reply = say(bolt, said)
    assert added == [("Talk to CO", "Office", None)], reply.text
    task = max(store.tasks(), key=lambda x: x.id)
    assert (task.day, task.time) == (day, at)


@pytest.mark.parametrize("answer", ["talk to CO", "the name is talk to CO", "call it talk to CO", "it is talk to CO", "talk to CO in office", "in the office section talk to CO", "add talk to CO", "add a task talk to CO"])
def test_the_name_that_is_asked_for(bolt, answer):
    added, reply = say(bolt, "add a task", answer)
    assert added == [("Talk to CO", "Office", None)], reply.text


@pytest.mark.parametrize("answer, title", [("change the oil", "Change the oil"), ("show the plan to CO", "Show the plan to CO"), ("finish the report", "Finish the report"), ("open a bank account", "Open a bank account")])
def test_a_name_that_sounds_like_an_order_is_still_a_name(bolt, answer, title):
    added, reply = say(bolt, "add a task", answer)
    assert [x[0] for x in added] == [title], reply.text


# ---------------------------------------------------------------- the right place

@pytest.mark.parametrize("said, section, project", [(line.rsplit(" | ", 2)[0], *(x if x != "-" else None for x in line.rsplit(" | ", 2)[1:])) for line in """add a task talk to CO in the office section | Office | -
add a task talk to CO in personal section | Personal | -
add a task talk to CO in the section personal | Personal | -
add a task talk to CO under my personal section | Personal | -
add a task in office talk to CO | Office | -
add a task in the personal section talk to CO | Personal | -
add a task in the personal section called talk to CO | Personal | -
add a task to personal talk to CO | Personal | -
add a task under personal talk to CO | Personal | -
add a task for personal talk to CO | Personal | -
add a personal task talk to CO | Personal | -
add an office task talk to CO | Office | -
at a personal task talk to CO | Personal | -
in personal add a task talk to CO | Personal | -
in the personal section add a task talk to CO | Personal | -
personal section add task talk to CO | Personal | -
section personal task talk to CO | Personal | -
add talk to CO in the personal section | Personal | -
add talk to CO to personal | Personal | -
add a task in the website project talk to CO | Office | Website
add a task in project website talk to CO | Office | Website
add a task to the website talk to CO | Office | Website
add a website task talk to CO | Office | Website
add a website project task talk to CO | Office | Website
add a task talk to CO in the project website | Office | Website
add a task talk to CO in website | Office | Website
project website task talk to CO | Office | Website
project website add task talk to CO | Office | Website
go to website project and add a task talk to CO | Office | Website
open the website project and add a task talk to CO | Office | Website
add a task talk to CO in the personal section of the website project | Personal | Website
add a task talk to CO in the website project in personal section | Personal | Website
add a task talk to CO under personal in website project | Personal | Website
add a task talk to CO in house move project personal section | Personal | House move
in the house project add a task talk to CO | Office | House move
add a task in the website section talk to CO | Office | Website""".splitlines()])
def test_goes_where_they_say(bolt, said, section, project):
    added, reply = say(bolt, said)
    assert added == [("Talk to CO", section, project)], reply.text
    assert (project or section) in reply.text


@pytest.mark.parametrize("parts, wanted", [
    (["add talk to CO in office and buy eggs in personal"], [("Talk to CO", "Office", None), ("Buy eggs", "Personal", None)]),
    (["add a task talk to CO in office section and another task buy eggs in personal section"], [("Talk to CO", "Office", None), ("Buy eggs", "Personal", None)]),
    (["add two tasks in personal talk to CO and check the mail"], [("Talk to CO", "Personal", None), ("Check the mail", "Personal", None)]),
    (["add a task in the website project talk to CO and check the links"], [("Talk to CO", "Office", "Website"), ("Check the links", "Office", "Website")]),
    (["create a section called gym and add a task leg day"], [("Leg day", "Gym", None)]),
    (["create a section gym and add leg day in it"], [("Leg day", "Gym", None)]),
    (["create a project wedding and add a task book the hall"], [("Book the hall", "Office", "Wedding")]),
    (["create a new project wedding", "add a task book the hall"], [("Book the hall", "Office", "Wedding")]),
    (["create a new section gym", "add leg day"], [("Leg day", "Gym", None)]),
    (["open the website project", "add a task fix the menu"], [("Fix the menu", "Office", "Website")]),
    (["open the website project", "add a task fix the menu", "and check the links"], [("Fix the menu", "Office", "Website"), ("Check the links", "Office", "Website")]),
    (["open the website project", "what are my tasks today", "add a task talk to CO"], [("Talk to CO", "Office", None)]),
    (["add a task in personal", "talk to CO"], [("Talk to CO", "Personal", None)]),
    (["add a task in the website project", "talk to CO"], [("Talk to CO", "Office", "Website")]),
    (["add a task", "talk to CO in the website project"], [("Talk to CO", "Office", "Website")]),
    (["add a task in gym section leg day", "yes"], [("Leg day", "Gym", None)]),
    (["add a task leg day in the gym section", "yes"], [("Leg day", "Gym", None)]),
    (["add a task in the wedding project book the hall", "yes"], [("Book the hall", "Office", "Wedding")]),
])
def test_places_are_not_mixed_up(bolt, parts, wanted):
    added, reply = say(bolt, *parts)
    assert added == wanted, reply.text


def test_says_both_places_when_both_were_named(bolt):
    assert "Added Talk to CO to Website (Personal)" in say(bolt, "add a task talk to CO in the personal section of the website project")[1].text


@pytest.mark.parametrize("said, section", [
    ("add a task buy eggs", "Personal"), ("add a task call mum", "Personal"), ("add a task prepare the parade report", "Office"), ("add a task meeting with the client", "Office"), ("add a task take medicine", "Personal"),
    ("add a task brief the adjutant", "Office"), ("remind me to buy a gift for my wife", "Personal"), ("add a task something else", "Office"), ("ডিম কেনা যোগ করো", "Personal"), ("মাকে ফোন করা যোগ করো", "Personal"),
    ("রিপোর্ট জমা দেওয়া যোগ করো", "Office"),
])
def test_guesses_the_section_when_none_was_named(bolt, said, section):
    assert say(bolt, said)[0][0][1] == section


def test_guesses_among_their_own_sections(store, now):
    bolt = Assistant(store, clock=lambda: now)
    for name in ("Gym", "Shopping", "Study"):
        store.add_section(name)
    assert [say(bolt, x)[0][0][1] for x in ("add leg day", "add buy rice", "add finish the math homework", "add call the client")] == ["Gym", "Shopping", "Study", "Office"]


def test_what_they_did_before_counts_more_than_a_guess(bolt, store):
    say(bolt, "add buy pens in the office section", "tomorrow")
    assert say(bolt, "add buy pens")[0][0][1] == "Office"


def test_asks_if_it_is_for_the_project_that_it_names(bolt, store):
    added, reply = say(bolt, "add a task update the website")
    assert added == [("Update the website", "Office", None)] and reply.text == "Added Update the website to Office. Is it for the Website project?" and reply.choices == ("Yes", "No")
    assert "Update the website is in Website now. When is it due?" in bolt.hear("yes").text
    assert bolt.hear("tomorrow at 5 pm").tasks[0].day == TOMORROW


def test_a_no_or_a_date_to_that_question_is_fine_too(bolt, store):
    assert "When is it due?" in say(bolt, "add a task update the website", "no")[1].text
    added, reply = say(bolt, "add a task check the website", "tomorrow at 5 pm")
    assert added[0][2] is None and reply.tasks[0].time == time(17)


# ---------------------------------------------------------------- the last one

DELETED = """delete the last added task
delete the last task
delete last added task
delete the last task you added
delete the last task I added
delete the task you just added
delete the task that I just added
delete the last one you added
remove the last added task
remove the recently added task
delete the most recent task
delete the newest task
delete the latest task
delete the previous task
cancel the last task
erase the last thing you added
please delete the last added task
can you delete the last added task
I want to delete the last added task
delete my last task
get rid of the last task
no delete the last added task
no no delete the last added task
the last added task delete it
the last task delete
last added task delete please
dilute the last added task
deleted the last added task
the lead the last added task
delete the last ad a task
delete the last edit task
delete the last at a task
delete the last added tasks
delete the lost added task
bolt delete the last added task
bold delete the last added task
undo the last task""".splitlines()


@pytest.mark.parametrize("said", DELETED)
def test_deletes_the_last_added_task(bolt, store, said):
    titles = {x.title for x in store.tasks()}
    added, reply = say(bolt, "add a task talk to CO", said)
    assert {x.title for x in store.tasks()} == titles, reply.text
    assert "Talk to CO" in reply.text or "took that back" in reply.text


def test_a_task_that_is_gone_can_come_back(bolt, store):
    added, reply = say(bolt, "add a task talk to CO", "delete the last added task")
    assert reply.text == "Deleted Talk to CO. Say “undo” to get it back."
    bolt.hear("undo")
    assert "Talk to CO" in {x.title for x in store.tasks()}


def test_the_last_one_means_the_newest_also_after_other_talk(bolt, store):
    say(bolt, "add a task talk to CO", "tomorrow", "what are my tasks today", "how are you", "delete the last added task")
    assert "Talk to CO" not in {x.title for x in store.tasks()} and len(store.tasks()) == 4


def test_the_last_one_is_asked_about_when_it_is_from_another_day(bolt, store):
    assert bolt.hear("delete the last added task").text == "Delete Write the home page?"
    bolt.hear("yes")
    assert len(store.tasks()) == 3


def test_the_last_two(bolt, store):
    added, reply = say(bolt, "add a task talk to CO", "tomorrow", "add a task call Rahim", "tomorrow", "delete the last two tasks")
    assert "Talk to CO" in reply.text and "Call Rahim" in reply.text and reply.choices
    bolt.hear("yes")
    assert len(store.tasks()) == 4


def test_nothing_there_to_delete(store, now):
    bolt = Assistant(store, clock=lambda: now)
    assert bolt.hear("delete the last added task").text == "Nothing on your list." and not store.tasks()


@pytest.mark.parametrize("said, title, section, day, at", [
    ("move the last added task to personal", "Talk to CO", "Personal", None, None), ("move the last task to tomorrow", "Talk to CO", "Office", TOMORROW, None), ("change the last task to tomorrow at 5 pm", "Talk to CO", "Office", TOMORROW, time(17)),
    ("rename the last task to talk to the CEO", "Talk to the CEO", "Office", None, None), ("put the last added task in the personal section", "Talk to CO", "Personal", None, None),
])
def test_other_deeds_with_the_last_one(bolt, store, said, title, section, day, at):
    say(bolt, "add a task talk to CO", said)
    task = max(store.tasks(), key=lambda x: x.id)
    assert (task.title, {s.id: s.name for s in store.sections()}[task.section_id], task.day, task.time) == (title, section, day, at)


def test_ticks_off_the_last_one(bolt, store):
    say(bolt, "add a task talk to CO", "mark the last task as done")
    assert [x.title for x in store.tasks(done=True)] == ["Talk to CO"]


@pytest.mark.parametrize("said", ["what was the last task I added", "what did I add last", "which task did I add last", "what is the last added task", "tell me the last task", "what was the last one"])
def test_tells_which_was_the_last_one(bolt, said):
    added, reply = say(bolt, "add a task talk to CO", "tomorrow at 5 pm", said)
    assert reply.text == "The last one you added is Talk to CO, tomorrow at 5 PM." and len(added) == 1


@pytest.mark.parametrize("said", ["I added that by mistake", "that was a mistake", "you added it wrong", "that is the wrong task", "I did not mean to add that"])
def test_a_mistake_is_offered_to_be_undone(bolt, store, said):
    added, reply = say(bolt, "add a task talk to CO", said)
    assert "undo" in reply.text and reply.choices
    bolt.hear("yes")
    assert len(store.tasks()) == 4


def test_no_order_is_ever_offered_as_a_task(bolt, store):
    """"Should I add it as a task?" and a yes made a task that is called "deleted the last added task"."""
    for said in (*DELETED, "delete the lasted task", "remove that added task", "the last task remove from my list"):
        assert "add it as a task" not in bolt.hear(said).text, said
        bolt.hear("no")


def test_deletes_all_in_one_section(bolt, store):
    reply = bolt.hear("delete all the tasks in office")
    assert reply.text == "Delete 1 task: Call the bank?"


def test_asks_which_one_in_a_project(bolt, store):
    assert bolt.hear("delete the task from the website project").text == "Delete Write the home page?"


# ---------------------------------------------------------------- the same in Bangla, also with English letters

@pytest.mark.parametrize("said, title, section, project", [
    ("অফিস সেকশনে একটা কাজ যোগ করো সিও এর সাথে কথা বলা", "সিও এর সাথে কথা বলা", "Office", None), ("ব্যক্তিগত তালিকায় সিও এর সাথে কথা বলা যোগ করো", "সিও এর সাথে কথা বলা", "Personal", None),
    ("ব্যক্তিগত সেকশনে একটা টাস্ক যোগ করো সিও এর সাথে কথা বলা", "সিও এর সাথে কথা বলা", "Personal", None), ("একটা কাজ যোগ করো ব্যক্তিগত তালিকায় সিও এর সাথে কথা বলা", "সিও এর সাথে কথা বলা", "Personal", None),
    ("ওয়েবসাইট প্রজেক্টে একটা কাজ যোগ করো মেনু ঠিক করা", "মেনু ঠিক করা", "Office", "Website"), ("personal section e ekta task add koro CO er sathe kotha bola", "CO er sathe kotha bola", "Personal", None),
    ("office e ekta task add koro CO er sathe kotha bola", "CO er sathe kotha bola", "Office", None), ("CO er sathe kotha bola task add koro personal section e", "CO er sathe kotha bola", "Personal", None),
])
def test_the_right_place_in_bangla(bolt, said, title, section, project):
    added, reply = say(bolt, said)
    assert added == [(title, section, project)], reply.text


@pytest.mark.parametrize("said", ["শেষ কাজটা মুছে দাও", "সর্বশেষ যোগ করা কাজটা ডিলিট করো", "শেষ যোগ করা টাস্কটা মুছে ফেলো", "এইমাত্র যেটা যোগ করলে সেটা মুছে দাও", "লাস্ট টাস্কটা ডিলিট করো", "শেষেরটা মুছে দাও",
                                  "একটু আগে যোগ করা কাজটা বাদ দাও", "লাস্ট অ্যাড করা টাস্ক ডিলিট করে দাও", "last task ta delete koro", "last added task delete koro", "shesh kaj ta muche dao"])
def test_deletes_the_last_one_in_bangla(bolt, store, said):
    added, reply = say(bolt, "সিও এর সাথে কথা বলা যোগ করো", said)
    assert not added and len(store.tasks()) == 4, reply.text
    assert "সিও এর সাথে কথা বলা" in reply.text


def test_the_last_one_in_bangla(bolt, store):
    say(bolt, "সিও এর সাথে কথা বলা যোগ করো", "শেষ কাজটা কাল বিকাল পাঁচটায় দাও")
    task = max(store.tasks(), key=lambda x: x.id)
    assert (task.day, task.time) == (TOMORROW, time(17))
    assert bolt.hear("শেষ কোন কাজটা যোগ করেছি").text.startswith("সবশেষে যোগ করা কাজ")


# ---------------------------------------------------------------- what is no order for a new task

@pytest.mark.parametrize("said", ["I have some tasks left", "task call the bank is done", "task buy milk done", "I like this task", "do I have any office tasks", "how do I add a task", "did I add a task today", "at a meeting now",
                                  "office tasks", "personal tasks", "website tasks today", "personal task list", "office task", "start a task", "I have two tasks today", "I have a task for you", "rename the task", "cancel that"])
def test_nothing_is_added(bolt, said):
    added, reply = say(bolt, said)
    assert not added, reply.text


@pytest.mark.parametrize("said, answer", [
    ("office tasks", "You have 2 tasks in Office. Not in a project: Call the bank."), ("personal task list", "Buy milk"), ("my office tasks", "Call the bank"), ("website tasks", "Write the home page"),
    ("task call the bank is done", "Call the bank is done."), ("task buy milk done", "Buy milk is done."), ("rename the task", "Which task? Say its name too."), ("cancel that", "Which task? Say its name too."),
    ("I have a task for tomorrow", "What should I call it?"), ("at a meeting now", "I heard “at a meeting now”. Should I add it as a task?"), ("make the office section", "You already have a section called Office."),
])
def test_what_it_says_instead(bolt, said, answer):
    assert answer in bolt.hear(said).text


def test_finish_today_is_not_a_name(bolt):
    assert say(bolt, "I have a task to finish today")[0] != [("Finish", "Office", None)]


def test_asks_before_it_ticks_off_an_older_one(bolt, store):
    assert bolt.hear("I finished the last task").text == "Do you mean Write the home page?"
    assert len(store.tasks()) == 4
    assert "Write the home page is done." in bolt.hear("yes").text and len(store.tasks()) == 3


@pytest.mark.parametrize("said", ["make it a personal task", "it is a personal task", "that's for personal", "this should be a personal task", "it belongs to the personal section"])
def test_says_where_it_belongs_afterwards(bolt, said):
    assert say(bolt, "add a task talk to CO", said)[0] == [("Talk to CO", "Personal", None)]


@pytest.mark.parametrize("said, sections, projects", [("create a gym section", ["Gym"], []), ("make a new shopping section", ["Shopping"], []), ("add a wedding project", [], ["Wedding"]), ("make a section for gym", ["Gym"], []), ("create a project for the wedding", [], ["Wedding"])])
def test_makes_a_place_that_is_named_first(bolt, store, said, sections, projects):
    bolt.hear(said)
    assert [s.name for s in store.sections()[2:]] == sections and [p.name for p in store.projects()[2:]] == projects


@pytest.mark.parametrize("said, section", [("dudh kena add koro", "Personal"), ("ma ke phone kora add koro", "Personal"), ("oshudh kena add koro", "Personal"), ("report joma deya add koro", "Office"), ("ranna kora add koro", "Personal")])
def test_predicts_the_section_in_banglish(bolt, said, section):
    assert [x[1] for x in say(bolt, said)[0]] == [section]


def test_a_project_that_left_the_screen_gets_no_more_tasks(bolt, store):
    website = next(p for p in store.projects() if p.name == "Website")
    bolt.hear("open website")
    bolt.look_at(website.id)
    assert say(bolt, "add write the menu")[0] == [("Write the menu", "Office", "Website")]
    bolt.look_at(None)  # they went to another page
    assert say(bolt, "add talk to CO")[0] == [("Talk to CO", "Office", None)]


# ---------------------------------------------------------------- "no, I said ..."

@pytest.mark.parametrize("said", ["no I said talk to CEO", "I said talk to CEO", "no I meant talk to CEO", "no, talk to CEO", "change it to talk to CEO", "it should be talk to CEO", "no the name is talk to CEO", "I said add a task talk to CEO",
                                  "sorry I meant talk to CEO", "that's wrong I said talk to CEO", "rename it to talk to CEO", "change the name to talk to CEO", "no it's talk to CEO"])
def test_puts_the_name_right(bolt, said):
    added, reply = say(bolt, "add a task talk to CO", said)
    assert added == [("Talk to CEO", "Office", None)], reply.text


@pytest.mark.parametrize("said", ["wrong section, personal", "not office, personal", "not in office, in personal", "no personal section", "I said personal", "I said in the personal section", "not office but personal", "wrong section it should be personal",
                                  "no it goes to personal", "wrong place put it in personal"])
def test_puts_the_section_right(bolt, said):
    added, reply = say(bolt, "add a task talk to CO", said)
    assert added == [("Talk to CO", "Personal", None)], reply.text


def test_puts_the_project_right(bolt):
    assert say(bolt, "add a task talk to CO", "no I said in the website project")[0] == [("Talk to CO", "Office", "Website")]


@pytest.mark.parametrize("said", ["wrong section", "wrong place", "that's the wrong section", "not in office"])
def test_asks_where_it_should_go(bolt, said):
    bolt.hear("add a task talk to CO")
    reply = bolt.hear(said)
    assert reply.text == "Where should it go?" and "Personal" in reply.choices
    assert say(bolt, "personal")[1].tasks[0].title == "Talk to CO"


@pytest.mark.parametrize("said", ["I said hello", "I said tomorrow", "no it's hard", "I said thank you", "no, what are my tasks today", "I said no", "no", "it's fine"])
def test_other_words_after_a_task_do_not_rename_it(bolt, said):
    assert say(bolt, "add a task talk to CO", said)[0][0][0] == "Talk to CO"


def test_said_again_as_an_order_is_an_order(bolt):
    assert say(bolt, "add a task talk to CO", "I said delete the last added task")[0] == []


@pytest.mark.parametrize("said, titles", [
    ("add three tasks buy eggs call mum and send the report", ["Buy eggs", "Call mum", "Send the report"]), ("add these tasks buy eggs call mum", ["Buy eggs", "Call mum"]), ("add two tasks buy eggs call mum", ["Buy eggs", "Call mum"]),
    ("add tasks in office talk to CO send the report", ["Talk to CO", "Send the report"]), ("add tasks buy eggs and call mum", ["Buy eggs", "Call mum"]), ("first add buy eggs then add call mum", ["Buy eggs", "Call mum"]),
    ("add tasks read the sales report", ["Read the sales report"]), ("add two tasks write a book review call mum", ["Write a book review", "Call mum"]), ("add a task buy eggs call mum", ["Buy eggs call mum"]),
])
def test_several_without_a_comma(bolt, said, titles):
    added, reply = say(bolt, said)
    assert [x[0] for x in added] == titles, reply.text


@pytest.mark.parametrize("said, expected", [
    ("add a task um buy eggs", "Buy eggs"), ("add a task okay buy eggs", "Buy eggs"), ("add a task quickly buy eggs", "Buy eggs"), ("add task number one buy eggs", "Buy eggs"), ("add a task buy eggs that's it", "Buy eggs"),
    ("add a task buy eggs that's all", "Buy eggs"), ("um add a task buy eggs", "Buy eggs"), ("add a task uh talk to CO", "Talk to CO"), ("add a task well done card for mum", "Well done card for mum"),
])
def test_leaves_out_what_people_say_while_they_think(bolt, said, expected):
    added, reply = say(bolt, said)
    assert [x[0] for x in added] == [expected], reply.text


@pytest.mark.parametrize("said, expected", [
    ("put talk to CO in office for tomorrow", ("Talk to CO", "Office", None)), ("schedule talk to CO tomorrow at 11 in office", ("Talk to CO", "Office", None)), ("schedule a meeting with CO in office tomorrow at 11", ("Meeting with CO", "Office", None)),
    ("website project fix the logo", ("Fix the logo", "Office", "Website")), ("personal section read ten pages", ("Read ten pages", "Personal", None)), ("make a work task finish the slides", ("Finish the slides", "Office", None)),
    ("add a work task finish the slides", ("Finish the slides", "Office", None)), ("add a private task finish the slides", ("Finish the slides", "Personal", None)),
    ("add buy a domain to website project and personal section", ("Buy a domain", "Personal", "Website")), ("add buy a domain in personal section and website project", ("Buy a domain", "Personal", "Website")),
])
def test_more_ways_to_say_where(bolt, said, expected):
    added, reply = say(bolt, said)
    assert added == [expected], reply.text


@pytest.mark.parametrize("said", ["put call the bank in personal", "schedule call the bank tomorrow at 11", "website project tell me the tasks", "office section show the tasks", "show my work tasks"])
def test_what_is_there_already_is_not_added_again(bolt, said):
    assert say(bolt, said)[0] == []


@pytest.mark.parametrize("said", ["clear the last task", "clear the last added task", "no delete that last task"])
def test_more_ways_to_delete_the_last_one(bolt, said):
    assert say(bolt, "add a task talk to CO", said)[0] == []


@pytest.mark.parametrize("said", ["what was that task", "which task was that", "what was the task called"])
def test_says_which_one_that_was(bolt, said):
    assert say(bolt, "add a task talk to CO", said)[1].text == "The last one you added is Talk to CO."


# ---------------------------------------------------------------- the same in Bangla

BN_ADD = "একটা টাস্ক যোগ করো সিওর সাথে কথা বলা"


@pytest.mark.parametrize("said", ["না আমি বলেছি ওসির সাথে কথা বলা", "না, ওসির সাথে কথা বলা", "নাম হবে ওসির সাথে কথা বলা", "এটার নাম বদলে ওসির সাথে কথা বলা রাখো", "আমি বলেছি ওসির সাথে কথা বলা", "ভুল হয়েছে, আমি বলেছি ওসির সাথে কথা বলা"])
def test_puts_the_name_right_in_bangla(bolt, said):
    added, reply = say(bolt, BN_ADD, said)
    assert added == [("ওসির সাথে কথা বলা", "Office", None)], reply.text


@pytest.mark.parametrize("said", ["ভুল সেকশন, ব্যক্তিগত", "অফিসে না, ব্যক্তিগত সেকশনে", "না ব্যক্তিগত", "আমি বলেছি ব্যক্তিগত সেকশনে", "না আমি বলেছি ব্যক্তিগত সেকশনে", "অফিসে না ব্যক্তিগত তালিকায় দাও"])
def test_puts_the_section_right_in_bangla(bolt, said):
    added, reply = say(bolt, BN_ADD, said)
    assert added == [("সিওর সাথে কথা বলা", "Personal", None)], reply.text


def test_puts_it_right_in_banglish(bolt):
    assert say(bolt, "CO er sathe kotha bola add koro", "na ami bolechi OC er sathe kotha bola")[0] == [("OC er sathe kotha bola", "Office", None)]
    assert say(bolt, "OC er sathe kotha bola add koro", "na personal e")[0] == [("OC er sathe kotha bola", "Personal", None)]
    assert say(bolt, "CO er sathe kotha bola add koro", "na personal section e")[0] == [("CO er sathe kotha bola", "Personal", None)]


@pytest.mark.parametrize("said", ["না", "আমি বলেছি ধন্যবাদ", "না, আজকে আমার কী কাজ আছে", "এটা কঠিন"])
def test_other_words_in_bangla_do_not_rename_it(bolt, said):
    assert say(bolt, BN_ADD, said)[0][0][0] == "সিওর সাথে কথা বলা"


@pytest.mark.parametrize("said, title", [
    ("আমাকে একটা টাস্ক যোগ করে দাও ফাইল জমা দেওয়া", "ফাইল জমা দেওয়া"), ("একটা টাস্ক এড করো নাম হলো ফাইল জমা দেওয়া", "ফাইল জমা দেওয়া"), ("একটা টাস্ক এড করো যার নাম ফাইল জমা দেওয়া", "ফাইল জমা দেওয়া"),
    ("একটা নতুন কাজ যোগ করো, কাজটার নাম হবে ফাইল জমা দেওয়া", "ফাইল জমা দেওয়া"), ("একটা টাস্ক তৈরি করো ফাইল জমা দেওয়া", "ফাইল জমা দেওয়া"), ("আরেকটা কাজ যোগ করুন ফাইল জমা দেওয়া", "ফাইল জমা দেওয়া"),
    ("ফাইল জমা দেওয়া নামে একটা টাস্ক যোগ করো", "ফাইল জমা দেওয়া"), ("অফিস সেকশনে একটা টাস্ক যোগ করে দাও নাম ফাইল জমা দেওয়া", "ফাইল জমা দেওয়া"),
])
def test_only_the_name_in_bangla(bolt, said, title):
    added, reply = say(bolt, said)
    assert added == [(title, "Office", None)], reply.text


def test_several_in_bangla(bolt):
    assert [x[0] for x in say(bolt, "তিনটা টাস্ক যোগ করো দুধ কেনা, মাকে ফোন করা আর রিপোর্ট পাঠানো")[0]] == ["দুধ কেনা", "মাকে ফোন করা", "রিপোর্ট পাঠানো"]


def test_says_sorry_for_what_was_not_said(bolt):
    assert say(bolt, BN_ADD, "এটা আমি বলিনি")[1].text == say(bolt, BN_ADD, "এটা ভুল হয়েছে")[1].text


# ---------------------------------------------------------------- the app and the microphone on the home screen are two programs

def other_ear(store, now, **later):
    return Assistant(store, clock=lambda: now + timedelta(**later))


@pytest.mark.parametrize("said, left", [("delete the last added task", []), ("no I said talk to CEO", ["Talk to CEO"]), ("wrong section, personal", ["Talk to CO"]), ("move it to tomorrow", ["Talk to CO"]), ("শেষ কাজটা মুছে দাও", [])])
def test_the_other_program_knows_what_was_just_added(bolt, store, now, said, left):
    before = {x.id for x in store.tasks()}
    bolt.hear("add a task talk to CO")
    reply = other_ear(store, now, seconds=80).hear(said)
    assert [x.title for x in store.tasks() if x.id not in before] == left, reply.text
    assert "?" not in reply.text or left, reply.text


def test_the_other_program_asks_when_it_was_long_ago(bolt, store, now):
    bolt.hear("add a task talk to CO")
    assert "Delete Talk to CO?" in other_ear(store, now, minutes=20).hear("delete the last added task").text


def test_what_was_added_by_hand_is_not_just_added_by_talking(bolt, store, now):
    bolt.hear("add a task talk to CO")
    store.add_task("Send the file", now=now)
    assert "Delete Send the file?" in other_ear(store, now, seconds=30).hear("delete the last added task").text


# ---------------------------------------------------------------- "X nامে একটা কাজ"

@pytest.mark.parametrize("said", """রিপোর্ট নামে একটা কাজ যোগ করো
রিপোর্ট নামের একটা টাস্ক যোগ করো
রিপোর্ট নামে একটা টাস্ক অ্যাড করো
রিপোর্ট নামে নতুন একটা টাস্ক বানাও
একটা কাজ যোগ করো রিপোর্ট নামে
একটা কাজ যোগ করো যার নাম রিপোর্ট
একটা কাজ যোগ করো নাম রিপোর্ট
রিপোর্ট নামে অফিস সেকশনে একটা কাজ যোগ করো
অফিস সেকশনে রিপোর্ট নামে একটা কাজ যোগ করো
কাল বিকাল পাঁচটায় রিপোর্ট নামে একটা টাস্ক যোগ করো
রিপোর্ট নামে একটা টাস্ক যোগ করো কাল বিকাল পাঁচটায়""".splitlines())
def test_one_word_and_a_task_by_that_name_in_bangla(store, now, said):
    Assistant(store, clock=lambda: now).hear(said)
    task, = store.tasks()
    assert task.title == "রিপোর্ট"
    assert ("কাল" in said) == bool(task.time and task.time.hour == 17)


@pytest.mark.parametrize("said", ["report name ekta kaj add koro", "report name ekta task add koro", "report name ekta task add koro kal bikal 5 tay", "ekta task add koro report name", "talk to CO name ekta task add koro"])
def test_a_task_by_that_name_in_banglish(store, now, said):
    Assistant(store, clock=lambda: now).hear(said)
    task, = store.tasks()
    assert task.title.casefold() in ("report", "talk to co")
