"""Projects are not the normal tasks: what they are, what is in one, opening one, and putting a task in one."""

from datetime import date, time

import pytest

from taskmanager.assistant import Assistant
from taskmanager.device import Device

TODAY, TOMORROW = date(2026, 12, 28), date(2026, 12, 29)


class Phone(Device):
    can = frozenset({"google", "apps", "maps", "calendar", "contacts", "call"})

    def __init__(self):
        self.did = []

    def google(self, words):
        self.did.append(("google", words))

    def open_app(self, name):
        self.did.append(("app", name))
        return name.title()

    def events(self, first, last):
        return []

    def contacts(self, name):
        return []


@pytest.fixture
def phone():
    return Phone()


@pytest.fixture
def helper(store, now, phone):
    office, personal = store.sections()
    move, web = store.add_project("House move"), store.add_project("Website")
    for title, section, project, day, at in (
            ("Call the bank", office, None, TODAY, time(18)), ("Buy milk", personal, None, TOMORROW, time(17)), ("Read a book", personal, None, None, None),
            ("Pack the plates", personal, move, None, None), ("Rent a van", personal, move, TOMORROW, None), ("Write the home page", office, web, TODAY, time(15))):
        store.add_task(title, section_id=section.id, project_id=project and project.id, day=day, time=at, now=now)
    done = store.add_task("Find a flat", section_id=personal.id, project_id=move.id, now=now)
    store.set_done(done.id, True, now=now)
    return Assistant(store, clock=lambda: now, device=phone)


NORMAL, MOVE, WEB = {"Call the bank", "Buy milk", "Read a book"}, {"Pack the plates", "Rent a van"}, {"Write the home page"}


def titles(reply):
    return {x.title for x in reply.tasks}


def newest(store):
    return max(store.tasks(), key=lambda x: x.id)


def name_of(store, task):
    return next((p.name for p in store.projects() if p.id == task.project_id), None)


# ------------------------------------------------ which projects there are

ABOUT_ALL = """what are my projects|which projects do I have|what projects do I have|what projects are there|tell me about my projects|tell me my projects
list my projects|list all my projects|name my projects|do I have any projects|my projects|give me a list of my projects|read my projects to me|can you tell me what projects I have
what projects am I working on|how are my projects going|how are my projects|what's the status of my projects|give me an update on my projects|hey Bolt what are my projects
amar project gulo ki ki|amar ki ki project ache|amar projectgulo bolo|আমার প্রজেক্টগুলো কী কী|আমার কী কী প্রজেক্ট আছে|কোন কোন প্রজেক্ট আছে|আমার প্রজেক্টগুলো বলো|প্রজেক্টগুলোর কথা বলো
আমার প্রজেক্টগুলোর কী অবস্থা|আমার প্রকল্পগুলো কী কী""".replace("\n", "|").split("|")


@pytest.mark.parametrize("said", ABOUT_ALL)
def test_names_the_projects_and_not_the_normal_tasks(helper, said):
    reply = helper.hear(said)
    assert "House move" in reply.text and "Website" in reply.text
    assert not any(title in reply.text for title in NORMAL) and not titles(reply) & NORMAL


def test_says_how_far_each_project_is(helper):
    assert helper.hear("what are my projects").text == "You have 2 projects: House move, 1 of 3 done, and Website, 0 of 1 done."
    assert helper.hear("আমার প্রজেক্টগুলো কী কী").text == "আপনার ২টি প্রজেক্ট আছে: House move, ৩টির মধ্যে ১টি শেষ এবং Website, ১টির মধ্যে ০টি শেষ।"


def test_one_tap_opens_one_of_them(helper, store):
    move = store.projects()[0]
    reply = helper.hear("what are my projects")
    assert reply.choices == ("Open House move", "Open Website")
    assert helper.hear(reply.choices[0]).open == f"projects/{move.id}"
    reply = helper.hear("আমার প্রজেক্টগুলো কী কী")
    assert helper.hear(reply.choices[0]).open == f"projects/{move.id}"


@pytest.mark.parametrize("said", ["how many projects do I have", "how many projects are there", "what is the number of my projects", "amar koyta project ache", "আমার কয়টা প্রজেক্ট আছে",
                                  "মোট কতগুলো প্রজেক্ট"])
def test_counts_projects_and_not_tasks(helper, said):
    reply = helper.hear(said)
    assert ("2 projects" in reply.text or "২টি প্রজেক্ট" in reply.text) and not reply.tasks


@pytest.mark.parametrize("said", ["show my projects", "open my projects", "show me the projects", "go to projects", "open projects", "প্রজেক্টগুলো দেখাও", "amar project gulo dekhao"])
def test_shows_them_on_the_screen_and_says_which_they_are(helper, said):
    reply = helper.hear(said)
    assert reply.open == "projects" and "House move" in reply.text and "Website" in reply.text


@pytest.mark.parametrize("said, says", [("what are my projects", "You have no projects yet."), ("how many projects do I have", "You have no projects yet."),
                                        ("what are the tasks in my projects", "You have no projects yet."), ("আমার প্রজেক্টগুলো কী কী", "আপনার এখনো কোনো প্রজেক্ট নেই।")])
def test_without_a_project_it_offers_to_start_one(store, now, said, says):
    helper = Assistant(store, clock=lambda: now)
    reply = helper.hear(said)
    assert reply.text.startswith(says) and helper.is_waiting
    helper.hear("yes")
    helper.hear("House move")
    assert [p.name for p in store.projects()] == ["House move"]


# ------------------------------------------------ what is in all of them

@pytest.mark.parametrize("said", """what are the tasks in my projects|what are my project tasks|show the tasks of all my projects|what is left in my projects|what do I have to do for my projects
what is pending in my projects|which tasks are in my projects|tell me the tasks in each project|read the tasks listed in the projects|what tasks do I have in my projects|project tasks
amar project er kaj gulo ki ki|আমার প্রজেক্টের কাজগুলো কী কী|প্রজেক্টগুলোতে কী কী কাজ আছে|আমার প্রজেক্ট গুলোর মধ্যে কী কী কাজ আছে|প্রজেক্টে কী কী কাজ বাকি আছে|সব প্রজেক্টের কাজ দেখাও""".replace("\n", "|").split("|"))
def test_the_tasks_of_the_projects_and_no_others(helper, said):
    reply = helper.hear(said)
    assert titles(reply) == MOVE | WEB
    assert not any(title in reply.text for title in NORMAL)
    assert reply.text.index("House move") < reply.text.index("Rent a van") < reply.text.index("Website") < reply.text.index("Write the home page")


def test_the_tasks_of_the_projects_for_one_day(helper):
    assert titles(helper.hear("what do I have to do in my projects tomorrow")) == {"Rent a van"}
    assert titles(helper.hear("what project tasks are due today")) == WEB
    assert "Friday" in helper.hear("what project tasks do I have on Friday").text


# ------------------------------------------------ the normal tasks

@pytest.mark.parametrize("said", """what are my normal tasks|show my regular tasks|what tasks are not in a project|which tasks are not in any project|what are my tasks outside my projects
what are my tasks without the projects|tell me my normal tasks|list my ordinary tasks|what are my tasks other than projects|my normal tasks|show me the tasks that are not in a project|only my normal tasks|shudhu normal task gulo bolo
amar normal kaj gulo ki ki|আমার সাধারণ কাজগুলো কী কী|প্রজেক্ট ছাড়া আমার কী কী কাজ আছে|প্রজেক্টের বাইরে কী কী কাজ আছে|নরমাল কাজগুলো দেখাও""".replace("\n", "|").split("|"))
def test_the_normal_tasks_and_no_project(helper, said):
    reply = helper.hear(said)
    assert titles(reply) == NORMAL
    assert not any(title in reply.text for title in MOVE | WEB)


def test_the_normal_tasks_of_one_day(helper):
    assert titles(helper.hear("what are my normal tasks today")) == {"Call the bank"}
    assert titles(helper.hear("what normal tasks do I have tomorrow")) == {"Buy milk"}


def test_all_tasks_with_the_two_kinds_kept_apart(helper):
    reply = helper.hear("what are my tasks")
    assert reply.text == ("You have 6 pending tasks. Today: Call the bank at 6 PM. Coming up: Buy milk, tomorrow at 5 PM, and Read a book. "
                          "In House move: Rent a van, tomorrow, and Pack the plates. In Website: Write the home page, today at 3 PM.")
    assert titles(reply) == NORMAL | MOVE | WEB


def test_a_day_with_the_two_kinds_kept_apart(helper):
    assert helper.hear("what are my tasks today").text == "You have 2 tasks today. Not in a project: Call the bank at 6 PM. In Website: Write the home page at 3 PM."
    assert helper.hear("what do I have to do tomorrow").text == "You have 2 tasks tomorrow. Not in a project: Buy milk at 5 PM. In House move: Rent a van."


def test_what_is_pending_with_the_two_kinds_kept_apart(helper):
    text = helper.hear("what is pending").text
    assert text.startswith("You have 6 pending tasks.")
    assert "Today: Call the bank at 6 PM." in text and "In House move: Rent a van, tomorrow, and Pack the plates." in text
    assert "Coming up: Buy milk, tomorrow at 5 PM, and Read a book." in text


def test_when_the_day_has_nothing_but_project_tasks(helper, store, now):
    bank = next(x for x in store.tasks() if x.title == "Call the bank")
    store.set_done(bank.id, True, now=now)
    assert helper.hear("what are my tasks today").text == "You have 1 task today. In Website: Write the home page at 3 PM."


# ------------------------------------------------ one project

@pytest.mark.parametrize("said", """tell me about the house move project|tell me about house move|what about the house move project|how is the house move project going|how is house move going
what's the status of the house move project|give me an update on the house move project|how far is the house move project|house move project|what is the progress of house move
how much of the house move project is done|describe the house move project|house move project er ki obostha|House move প্রজেক্টের কী অবস্থা|House move প্রজেক্ট সম্পর্কে বলো
হাউস মুভ প্রজেক্টের কী অবস্থা|House move কেমন চলছে""".replace("\n", "|").split("|"))
def test_tells_about_one_project(helper, phone, said):
    reply = helper.hear(said)
    assert titles(reply) == MOVE and not phone.did
    assert "House move" in reply.text and "Rent a van" in reply.text and "Pack the plates" in reply.text and "Website" not in reply.text
    assert "1 of 3" in reply.text or "৩টির মধ্যে ১টি" in reply.text


@pytest.mark.parametrize("said", """what tasks are in the House move project|what is in house move|what is left in the house move project|what is my house move project missing|what do I have to do for house move|which tasks are pending in house move
what are the tasks in the house move project|show me the tasks in house move|read me the house move tasks|list the house move tasks|what should I do for the house move project|what are the tasks listed in the house move project
House move প্রজেক্টে কী কী কাজ আছে|House move এর কাজগুলো কী কী|House move প্রজেক্টে কী বাকি আছে|house move project e ki ki kaj ache""".replace("\n", "|").split("|"))
def test_the_tasks_of_one_project(helper, said):
    reply = helper.hear(said)
    assert titles(reply) == MOVE
    assert not any(title in reply.text for title in NORMAL | WEB)


def test_one_project_on_one_day_and_what_comes_first(helper):
    assert titles(helper.hear("what is due tomorrow in the house move project")) == {"Rent a van"}
    assert titles(helper.hear("what is next in the house move project")) == {"Rent a van"}
    assert titles(helper.hear("what is my next task in the website project")) == WEB


def test_a_project_with_nothing_left(helper, store, now):
    web = store.projects()[1]
    store.set_done(store.tasks(project_id=web.id)[0].id, True, now=now)
    assert helper.hear("how is the website project going").text == "Website is finished: 1 of 1 done."
    store.add_project("Garden")
    assert helper.hear("tell me about the garden project").text == "Garden has no tasks yet. Tell me what to add to it."


@pytest.mark.parametrize("said, title", [("which project is rent a van in", "Rent a van"), ("what project does write the home page belong to", "Write the home page"), ("which project is buy milk in", "Buy milk"),
                                         ("rent a van কোন প্রজেক্টে আছে", "Rent a van")])
def test_which_project_a_task_is_in(helper, store, said, title):
    reply = helper.hear(said)
    task = next(x for x in store.tasks() if x.title == title)
    assert titles(reply) == {title} and (name_of(store, task) or "not in a project") in reply.text


# ------------------------------------------------ opening one

@pytest.mark.parametrize("said", """open the house move project|open house move|open up the house move project|go to the house move project|go to house move|show me the house move project|show house move
can you open the house move project please|hey Bolt open the house move project|I want to see the house move project|take me to the house move project|open project house move|open the project called house move
open my house move project for me|open the house moving project|open the house project|open the move project|house move project kholo|House move প্রজেক্ট খোলো|House move প্রজেক্টটা দেখাও|House move খোলো
হাউস মুভ প্রজেক্ট খোলো|House move প্রজেক্টে যাও""".replace("\n", "|").split("|"))
def test_opens_the_project_itself(helper, store, phone, said):
    reply = helper.hear(said)
    assert reply.open == f"projects/{store.projects()[0].id}" and not phone.did
    assert "House move" in reply.text and not store.tasks(project_id=None) == []


def test_says_what_is_in_it_when_it_opens(helper):
    assert helper.hear("open the house move project").text == "Here is House move. 1 of 3 done. Still to do: Rent a van, tomorrow, and Pack the plates."


def test_an_app_is_still_opened(helper, phone):
    helper.hear("open YouTube")
    assert phone.did == [("app", "YouTube")]


@pytest.mark.parametrize("said, name", [("open the garden project", "Garden"), ("tell me about the garden project", "Garden"), ("what are the tasks in the garden project", "Garden"),
                                        ("বাগান প্রজেক্ট খোলো", "বাগান")])
def test_a_project_that_is_not_there(helper, store, phone, said, name):
    reply = helper.hear(said)
    assert name in reply.text and "House move" in reply.text and helper.is_waiting and not phone.did
    assert helper.hear("yes").open == f"projects/{store.projects()[-1].id}" and store.projects()[-1].name == name


def test_it_does_not_make_the_missing_project_after_a_no(helper, store):
    helper.hear("open the garden project")
    helper.hear("no")
    assert len(store.projects()) == 2


# ------------------------------------------------ putting a task in one

@pytest.mark.parametrize("said, title, day, at", [
    ("add buy boxes to the house move project", "Buy boxes", None, None),
    ("add buy boxes to house move tomorrow", "Buy boxes", TOMORROW, None),
    ("add buy boxes tomorrow at 4 pm to the house move project", "Buy boxes", TOMORROW, time(16)),
    ("add a task to house move: buy boxes", "Buy boxes", None, None),
    ("add a task to the house move project buy boxes", "Buy boxes", None, None),
    ("add a new task in the house move project called buy boxes", "Buy boxes", None, None),
    ("add a task in house move to buy boxes tomorrow", "Buy boxes", TOMORROW, None),
    ("in the house move project add buy boxes tomorrow at 4 pm", "Buy boxes", TOMORROW, time(16)),
    ("in house move, add buy boxes", "Buy boxes", None, None),
    ("to the house move project add buy boxes", "Buy boxes", None, None),
    ("for the house move project I need to buy boxes tomorrow", "Buy boxes", TOMORROW, None),
    ("I need to buy boxes for the house move project", "Buy boxes", None, None),
    ("assign buy boxes to house move", "Buy boxes", None, None),
    ("assign buy boxes to the house move project for tomorrow", "Buy boxes", TOMORROW, None),
    ("assign a task to the house move project: buy boxes", "Buy boxes", None, None),
    ("assign a task buy boxes in the house move project", "Buy boxes", None, None),
    ("put buy boxes in the house move project", "Buy boxes", None, None),
    ("put buy boxes under house move", "Buy boxes", None, None),
    ("create a task in house move to buy boxes", "Buy boxes", None, None),
    ("create a task buy boxes under the house move project", "Buy boxes", None, None),
    ("make a new task for the house move project, buy boxes", "Buy boxes", None, None),
    ("include buy boxes in the house move project", "Buy boxes", None, None),
    ("Hey Bolt, add buy boxes to my house move project tomorrow at 4 pm", "Buy boxes", TOMORROW, time(16)),
    ("remind me to buy boxes tomorrow at 4 pm in the house move project", "Buy boxes", TOMORROW, time(16)),
    ("house move project: buy boxes", "Buy boxes", None, None),
    ("house move project add buy boxes", "Buy boxes", None, None),
    ("house move add buy boxes tomorrow", "Buy boxes", TOMORROW, None),
    ("add to house move buy boxes", "Buy boxes", None, None),
    ("add to the house move project: buy boxes tomorrow", "Buy boxes", TOMORROW, None),
    ("work on the house move project tomorrow at 4 pm", "Work on House move", TOMORROW, time(16)),
    ("I have to finish the house move project by tomorrow", "Finish House move", TOMORROW, None),
    ("House move প্রজেক্টে বাক্স কেনা যোগ করো", "বাক্স কেনা", None, None),
    ("House move প্রজেক্টে কালকে বাক্স কেনা যোগ করো", "বাক্স কেনা", TOMORROW, None),
    ("House move এ বাক্স কেনা যোগ করো", "বাক্স কেনা", None, None),
    ("বাক্স কেনা House move প্রজেক্টে যোগ করো", "বাক্স কেনা", None, None),
    ("House move প্রজেক্টে একটা কাজ যোগ করো বাক্স কেনা", "বাক্স কেনা", None, None),
    ("হাউস মুভ প্রজেক্টে বাক্স কেনা যোগ করো", "বাক্স কেনা", None, None),
    ("House move প্রজেক্টের জন্য কালকে বাক্স কিনতে হবে", "বাক্স কেনা", TOMORROW, None),
    ("house move project e baksho kena jog koro", "Baksho kena", None, None),
])
def test_adds_it_to_the_project_that_was_named(helper, store, said, title, day, at):
    count = len(store.tasks())
    reply = helper.hear(said)
    task = newest(store)
    assert len(store.tasks()) == count + 1, reply.text
    assert (task.title, name_of(store, task), task.day, task.time) == (title, "House move", day, at)
    assert "House move" in reply.text


def test_asks_for_the_task_when_only_the_project_was_named(helper, store):
    for said in ("add a task to the house move project", "assign a task to house move", "I want to add a task in the house move project", "House move প্রজেক্টে একটা কাজ যোগ করো"):
        reply = helper.hear(said)
        assert helper.is_waiting and len(store.tasks()) == 6, (said, reply.text)
        helper.forget()
    helper.hear("add a task to the house move project")
    helper.hear("buy boxes tomorrow")
    assert (newest(store).title, name_of(store, newest(store)), newest(store).day) == ("Buy boxes", "House move", TOMORROW)


@pytest.mark.parametrize("said", ["assign read a book to the house move project", "put read a book in house move", "move read a book to the house move project", "add read a book to the house move project",
                                  "move the task read a book into house move", "shift read a book to the house move project", "read a book House move প্রজেক্টে নিয়ে যাও", "read a book House move প্রজেক্টে দাও", "read a book কে House move প্রজেক্টে দাও"])
def test_a_task_that_is_there_already_goes_into_the_project(helper, store, said):
    reply = helper.hear(said)
    book, = [x for x in store.tasks() if x.title == "Read a book"]
    assert name_of(store, book) == "House move" and "House move" in reply.text


def test_a_task_comes_out_of_its_project_again(helper, store):
    for said in ("take rent a van out of the house move project", "remove rent a van from the house move project", "rent a van House move প্রজেক্ট থেকে বের করো"):
        van = next(x for x in store.tasks() if x.title == "Rent a van")
        store.update_task(van.id, project_id=store.projects()[0].id)
        reply = helper.hear(said)
        van, = [x for x in store.tasks() if x.title == "Rent a van"]  # not deleted
        assert van.project_id is None and "House move" in reply.text


@pytest.mark.parametrize("said", ["add buy boxes and call the movers to the house move project", "in the house move project add buy boxes and call the movers",
                                  "add buy boxes and call the movers in house move", "add a task to house move: buy boxes and call the movers"])
def test_two_tasks_for_one_project(helper, store, said):
    helper.hear(said)
    assert {x.title for x in store.tasks(project_id=store.projects()[0].id)} == MOVE | {"Buy boxes", "Call the movers"}


def test_two_tasks_for_one_project_in_bangla(helper, store):
    helper.hear("House move প্রজেক্টে বাক্স কেনা আর টেপ কেনা যোগ করো")
    assert {x.title for x in store.tasks(project_id=store.projects()[0].id)} == MOVE | {"বাক্স কেনা", "টেপ কেনা"}


def test_the_other_one_of_two_is_no_part_of_the_project(helper, store):
    helper.hear("add buy boxes to house move and call the dentist tomorrow")
    dentist = next(x for x in store.tasks() if x.title == "Call the dentist")
    assert dentist.project_id is None and dentist.day == TOMORROW


@pytest.mark.parametrize("said", ["mark rent a van as done in the house move project", "I finished rent a van in the house move project", "rent a van in the house move project is done",
                                  "House move প্রজেক্টের rent a van শেষ"])
def test_ticks_off_one_task_of_a_project(helper, store, said):
    helper.hear(said)
    assert {x.title for x in store.tasks(project_id=store.projects()[0].id)} == {"Pack the plates"} and len(store.tasks()) == 5


def test_changes_one_task_of_a_project(helper, store):
    helper.hear("move rent a van in the house move project to Friday")
    assert next(x for x in store.tasks() if x.title == "Rent a van").day == date(2027, 1, 1)
    assert helper.hear("when is rent a van in the house move project").text == "Rent a van is due Friday."
    helper.hear("delete rent a van from the house move project")
    helper.hear("yes")
    assert "Rent a van" not in {x.title for x in store.tasks()}


# ------------------------------------------------ "it" and "this project"

def test_goes_on_about_the_project_they_spoke_about(helper, store):
    move = store.projects()[0].id
    helper.hear("open the house move project")
    helper.hear("add buy boxes to it")
    helper.hear("add call the movers to this project tomorrow")
    assert titles(helper.hear("what is in it")) == MOVE | {"Buy boxes", "Call the movers"}
    assert {x.title for x in store.tasks(project_id=move)} == MOVE | {"Buy boxes", "Call the movers"}
    assert titles(helper.hear("what is left in this project")) == MOVE | {"Buy boxes", "Call the movers"}
    helper.hear("House move প্রজেক্ট খোলো")
    helper.hear("এই প্রজেক্টে বাক্স কেনা যোগ করো")
    assert newest(store).project_id == move and newest(store).title == "বাক্স কেনা"


def test_a_new_project_is_the_one_they_speak_about(helper, store):
    helper.hear("create a new project named wedding and add book the hall to it")
    assert (newest(store).title, name_of(store, newest(store))) == ("Book the hall", "Wedding")
    helper.hear("add order the cake to this project")
    assert name_of(store, newest(store)) == "Wedding"


def test_a_project_on_the_screen_gets_the_new_task(helper, store):
    move = store.projects()[0].id
    helper.here = move
    reply = helper.hear("add buy boxes")
    assert newest(store).project_id == move and "House move" in reply.text
    helper.hear("remind me to call the dentist tomorrow in personal")
    assert newest(store).project_id is None
    helper.here = None
    helper.hear("add buy bread")
    assert newest(store).project_id is None


def test_one_project_needs_no_name(store, now):
    web = store.add_project("Website")
    helper = Assistant(store, clock=lambda: now)
    helper.hear("add write the texts to the project")
    assert newest(store).title == "Write the texts" and newest(store).project_id == web.id
    assert helper.hear("open my project").open == f"projects/{web.id}"


def test_asks_which_project_when_it_can_not_tell(helper, store):
    reply = helper.hear("add buy boxes to the project")
    assert reply.choices == ("House move", "Website") and helper.is_waiting and len(store.tasks()) == 6
    helper.hear("house move")
    assert (newest(store).title, name_of(store, newest(store))) == ("Buy boxes", "House move")


# ------------------------------------------------ the project as a whole

def test_ticks_off_a_whole_project_after_asking(helper, store):
    reply = helper.hear("the house move project is finished")
    assert helper.is_waiting and "2" in reply.text
    helper.hear("yes")
    assert {x.title for x in store.tasks()} == NORMAL | WEB


def test_there_is_nothing_to_delete(helper, store):
    reply = helper.hear("delete the garden project")
    assert reply.text == "There's no Garden project. You have House move, and Website." and not helper.is_waiting


@pytest.mark.parametrize("said, screen", [("close the project", "projects"), ("close the house move project", "projects"), ("go back to my tasks", "tasks"), ("go back to projects", "projects")])
def test_goes_back(helper, store, said, screen):
    helper.here = store.projects()[0].id
    assert helper.hear(said).open == screen


def test_which_project_comes_first(helper, store, now):
    assert helper.hear("which project should I work on").text == "In Website: Write the home page, today at 3 PM."
    assert helper.hear("which project is most urgent").text == "In Website: Write the home page, today at 3 PM."


def test_gives_a_project_another_name(helper, store):
    for said, name in (("rename the house move project to New flat", "New flat"), ("change the name of the new flat project to Moving day", "Moving day"),
                       ("Moving day প্রজেক্টের নাম বদলে বাসা বদল রাখো", "বাসা বদল")):
        helper.hear(said)
        assert store.projects()[0].name == name


def test_deletes_a_project_and_keeps_its_tasks(helper, store):
    helper.hear("delete the house move project")
    helper.hear("yes")
    assert [p.name for p in store.projects()] == ["Website"] and MOVE <= {x.title for x in store.tasks()}


# ------------------------------------------------ and what is no question about projects

@pytest.mark.parametrize("said, title", [("I have to finish my science project tomorrow", "Finish my science project"), ("remind me to submit the project report on Friday", "Submit the project report"),
                                         ("add review project budget", "Review project budget"), ("remind me about the house move project tomorrow", "House move project"),
                                         ("meeting about the website project on Friday at 3 pm", "Meeting about the website project"), ("discuss the project with Karim tomorrow", "Discuss the project with Karim")])
def test_a_task_with_the_word_project_in_it_stays_a_task(helper, store, said, title):
    helper.hear(said)
    assert newest(store).title == title and newest(store).project_id is None


def test_a_task_named_like_a_project_is_still_found(helper, store, now):
    store.add_task("School project", day=date(2027, 1, 1), now=now)
    assert "Friday" in helper.hear("when is the school project due").text
