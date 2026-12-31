"""A task that is on the list already: "there is a task named xyz, reschedule it for tomorrow at 5 pm" changes that one and adds nothing."""

from datetime import date, time, timedelta

import pytest

from taskmanager.assistant import Assistant

TODAY, TOMORROW = date(2026, 12, 28), date(2026, 12, 29)


@pytest.fixture
def bolt(store, now):
    office, personal = store.sections()
    web = store.add_project("Website")
    for title, section, project, day, at in (("Talk to CO", office, None, TODAY, time(18)), ("Buy milk", personal, None, TODAY, None), ("Read a book", personal, None, None, None),
                                             ("Write the home page", office, web, None, None), ("Call the bank", office, None, TODAY, time(18))):
        store.add_task(title, section_id=section.id, project_id=project and project.id, day=day, time=at, now=now)
    return Assistant(store, clock=lambda: now)


def talk(bolt, *parts):
    """(what is new, {title: (day, time)} of what changed, what is gone, the last answer)"""
    picture = lambda: {x.id: x for x in bolt.store.tasks()}
    before = picture()
    for part in parts:
        reply = bolt.hear(part)
    after = picture()
    return [x.title for i, x in after.items() if i not in before], {x.title: (x.day, x.time) for i, x in after.items() if i in before and before[i] != x}, [x.title for i, x in before.items() if i not in after], reply


def moved(bolt, title, *parts, day=TOMORROW, at=time(17)):
    new, changed, gone, reply = talk(bolt, *parts)
    assert (new, changed, gone) == ([], {title: (day, at)}, []), reply.text


# ---------------------------------------------------------------- in one breath

@pytest.mark.parametrize("said", """there is a task named talk to CO. Reschedule it for tomorrow at 5 pm
there is a task named talk to CO reschedule it for tomorrow at 5 pm
There is a task named talk to CO, reschedule it to tomorrow at 5 PM.
there is a task name talk to CO reschedule it for tomorrow at 5 pm
there's a task called talk to CO can you reschedule it for tomorrow at five pm
there is a task called talk to CO please reschedule it to tomorrow at 5 pm
there is a task talk to CO reschedule it for tomorrow 5 pm
there is a task by the name talk to CO, reschedule it for tomorrow at 5 pm
there is a task with the name of talk to CO and I want you to reschedule it for tomorrow at 5 pm
there is a task named talk to CO I want to reschedule it for tomorrow at 5 pm
there is a task named talk to CO so reschedule that for tomorrow at 5 pm
there is a task named talk to CO reschedule that task for tomorrow at 5 pm
there is a task named talk to CO reschedule the task for tomorrow at 5 pm
there is a task named talk to CO re-schedule it for tomorrow at 5 pm
there is a task named talk to CO re schedule it for tomorrow at 5 pm
there is a task named talk to CO we schedule it for tomorrow at 5 pm
there is a task named talk to CO rescheduled it for tomorrow at 5 pm
there is a task named talk to CO schedule it for tomorrow at 5 pm
there is a task named talk to CO reschedule for tomorrow at 5 pm
there is a task named talk to CO reschedule tomorrow at 5 pm
there is a task named talk to CO move it to tomorrow at 5 pm
there is a task named talk to CO shift it to tomorrow at 5 pm
there is a task named talk to CO postpone it to tomorrow at 5 pm
there is a task named talk to CO change it to tomorrow at 5 pm
there is a task named talk to CO make it tomorrow at 5 pm
there is a task named talk to CO set it for tomorrow at 5 pm
there is a task named talk to CO change the time to tomorrow at 5 pm
there is a task named talk to CO change its time to tomorrow at 5 pm
there is a task named talk to CO change the date and time to tomorrow at 5 pm
there is a task named talk to CO update the reminder to tomorrow at 5 pm
there is a task named talk to CO it should be tomorrow at 5 pm
there is a task named talk to CO I will do it tomorrow at 5 pm
there is a task named talk to CO remind me tomorrow at 5 pm instead
there is a task named talk to CO that needs to be rescheduled for tomorrow at 5 pm
there is a task named talk to CO which I want to reschedule for tomorrow at 5 pm
there is a task named talk to CO for today at 6 pm reschedule it for tomorrow at 5 pm
there is a task named talk to CO which is due today reschedule it for tomorrow at 5 pm
there is a task named talk to CO on my list reschedule it for tomorrow at 5 pm
there is a task in office named talk to CO reschedule it for tomorrow at 5 pm
there is a task in the office section named talk to CO reschedule it for tomorrow at 5 pm
there is a task named talk to CO in office reschedule it for tomorrow at 5 pm
there is already a task named talk to CO reschedule it for tomorrow at 5 pm
there was a task named talk to CO please reschedule it for tomorrow at 5 pm
there is an office task named talk to CO reschedule it for tomorrow at 5 pm
I have a task named talk to CO reschedule it for tomorrow at 5 pm
I have a task called talk to CO. Move it to tomorrow at 5 pm
I had a task named talk to CO reschedule it for tomorrow at 5 pm
I added a task named talk to CO reschedule it for tomorrow at 5 pm
you have a task named talk to CO reschedule it for tomorrow at 5 pm
the task named talk to CO reschedule it for tomorrow at 5 pm
the task talk to CO, reschedule it for tomorrow at 5 pm
my task talk to CO reschedule it for tomorrow at 5 pm
task talk to CO reschedule it for tomorrow at 5 pm
you know the task talk to CO, reschedule it to tomorrow at 5 pm
find the task talk to CO and reschedule it for tomorrow at 5 pm
look for the task named talk to CO and move it to tomorrow at 5 pm
open the task talk to CO and reschedule it for tomorrow at 5 pm
talk to CO reschedule it for tomorrow at 5 pm
talk to CO, reschedule to tomorrow 5 pm
talk to CO task reschedule for tomorrow at 5 pm
re schedule talk to CO for tomorrow at 5 pm
rescheduled talk to CO for tomorrow at 5 pm
reschedule it talk to CO for tomorrow at 5 pm
reschedule a task named talk to CO for tomorrow at 5 pm
reschedule the task named talk to CO for tomorrow at 5 pm
reschedule talk to CO for tomorrow at 5 pm
I want to reschedule a task named talk to CO for tomorrow at 5 pm
I want to reschedule a task. The task is talk to CO. For tomorrow at 5 pm
can you reschedule the task talk to CO to tomorrow at 5 pm
talk to CO needs to be rescheduled to tomorrow at 5 pm
hey bolt there is a task named talk to CO reschedule it for tomorrow at 5 pm
okay so there is a task named talk to CO reschedule it for tomorrow at 5 pm
bolt I am saying there is a task named talk to CO reschedule it for tomorrow at 5 pm""".splitlines())
def test_reschedules_the_one_that_is_there(bolt, said):
    moved(bolt, "Talk to CO", said)


@pytest.mark.parametrize("said, title", [
    ("there is a task named buy milk reschedule it for tomorrow at 5 pm", "Buy milk"), ("I have a task to buy milk reschedule it for tomorrow at 5 pm", "Buy milk"),
    ("there is a task in website project named write the home page reschedule it for tomorrow at 5 pm", "Write the home page"),
    ("there is a task named write the home page in the website project, move it to tomorrow at 5 pm", "Write the home page"),
    ("there is a task named reed a book reschedule it for tomorrow at 5 pm", "Read a book"), ("there is a task named call bank reschedule it for tomorrow at 5 pm", "Call the bank"),
    ("there is a task named calling the bank reschedule it for tomorrow at 5 pm", "Call the bank"), ("there is a task named call the banks reschedule it for tomorrow at 5 pm", "Call the bank")])
def test_knows_it_by_other_words_too(bolt, said, title):
    moved(bolt, title, said)


@pytest.mark.parametrize("said, day, at", [
    ("there is a task named talk to CO reschedule it to tomorrow", TOMORROW, time(18)), ("there is a task named talk to CO change the time to 8 pm", TODAY, time(20)),
    ("there is a task named talk to CO postpone it by one day", TOMORROW, time(18)), ("there is a task named talk to CO delay it by one hour", TODAY, time(19)),
    ("there is a task named talk to CO reschedule it for Friday at 9 am", date(2027, 1, 1), time(9))])
def test_every_kind_of_other_time(bolt, said, day, at):
    moved(bolt, "Talk to CO", said, day=day, at=at)


@pytest.mark.parametrize("said", """there is a task named talk to CO. I can not do it today. Reschedule it for tomorrow at 5 pm
there is a task named talk to CO I can't do it today so reschedule it for tomorrow at 5 pm
there is a task named talk to CO but I don't have time today can you please reschedule it for tomorrow at 5 pm
there is a task named talk to CO because I am busy reschedule it for tomorrow at 5 pm
there is a task named talk to C O reschedule it for tomorrow at 5 pm
reschedule talk to c o for tomorrow at 5 pm
there is a task named talk to CO reschedule it for tomorrow at 5 pm not today
there is a task named talk to CO change the date to tomorrow and the time to 5 pm
there is a task named talk to CO can you change the date to tomorrow and time to 5 pm
there is a task named talk to CO change the time to 5 pm and the date to tomorrow
there is a task named talk to CO set a reminder for tomorrow at 5 pm
there is a task named talk to CO reschedule it for tomorrow at 5 pm and remind me one hour before
is there any task named talk to CO reschedule it for tomorrow at 5 pm
no reschedule talk to CO for tomorrow at 5 pm""".splitlines())
def test_with_more_words_around_it(bolt, said):
    moved(bolt, "Talk to CO", said)


@pytest.mark.parametrize("said", ["there is a meeting with Karim reschedule it for tomorrow at 5 pm", "there is a meeting with Karim today reschedule it for tomorrow at 5 pm", "I have a meeting with Karim reschedule it for tomorrow at 5 pm", "the meeting with Karim, reschedule it for tomorrow at 5 pm"])
def test_without_the_word_task(bolt, store, now, said):
    store.add_task("Meeting with Karim", day=TODAY, time=time(14), now=now)
    moved(bolt, "Meeting with Karim", said)


@pytest.mark.parametrize("said", ["reschedule talk to CO and buy milk for tomorrow at 5 pm", "there are two tasks named talk to CO and buy milk reschedule them for tomorrow at 5 pm", "there is a task named talk to CO and another task named buy milk reschedule both for tomorrow at 5 pm",
                                  "move buy milk and talk to CO to tomorrow at 5 pm"])
def test_two_at_once(bolt, said):
    new, changed, gone, reply = talk(bolt, said)
    assert (new, changed, gone) == ([], {"Talk to CO": (TOMORROW, time(17)), "Buy milk": (TOMORROW, time(17))}, []), reply.text


@pytest.mark.parametrize("said", ["the task you just added reschedule it for tomorrow at 5 pm", "the last task reschedule it for tomorrow at 5 pm", "there is a task I just added reschedule it for tomorrow at 5 pm", "the task I added last, move it to tomorrow at 5 pm"])
def test_the_one_that_was_just_added(bolt, said):
    bolt.hear("add a task feed the cat")
    moved(bolt, "Feed the cat", said)


def test_what_the_old_mistake_left_behind(bolt, store, now):
    """Version 7.2 made a second task of the order. The right one is moved, and the wrong one can be deleted."""
    store.add_task("Talk to CO reschedule it", day=TOMORROW, time=time(17), now=now)
    moved(bolt, "Talk to CO", "there is a task named talk to CO reschedule it for tomorrow at 5 pm")
    assert "Delete Talk to CO reschedule it?" in talk(bolt, "delete the task talk to CO reschedule it")[3].text
    assert talk(bolt, "yes")[2] == ["Talk to CO reschedule it"]


def test_says_which_ones_there_are_when_two_have_the_same_name(bolt, store, now):
    store.add_task("Talk to CO", day=TOMORROW, time=time(9), now=now)
    reply = talk(bolt, "there is a task named talk to CO reschedule it for tomorrow at 5 pm")[3]
    assert "Which one do you mean?" in reply.text and "today at 6 PM" in reply.text and "tomorrow at 9 AM" in reply.text
    moved(bolt, "Talk to CO", "the one today")


# ---------------------------------------------------------------- the rest that can be done to it

def test_deletes_the_one_that_is_there(bolt):
    new, changed, gone, reply = talk(bolt, "there is a task named talk to CO delete it")
    assert (new, changed, gone) == ([], {}, []) and "Delete Talk to CO?" in reply.text
    assert talk(bolt, "yes")[2] == ["Talk to CO"]


@pytest.mark.parametrize("said", ["there is a task named talk to CO mark it as done", "there is a task named talk to CO it is done", "there is a task named talk to CO I have done it", "there is a task named talk to CO. It's finished"])
def test_ticks_off_the_one_that_is_there(bolt, said):
    new, changed, gone, reply = talk(bolt, said)
    assert (new, changed, gone) == ([], {}, ["Talk to CO"]), reply.text


@pytest.mark.parametrize("said", ["there is a task named talk to CO rename it to talk to CEO", "there is a task named talk to CO change its name to talk to CEO", "there is a task named talk to CO. Rename it to talk to CEO"])
def test_renames_the_one_that_is_there(bolt, said):
    new, changed, gone, reply = talk(bolt, said)
    assert (new, list(changed), gone) == ([], ["Talk to CEO"], []), reply.text


@pytest.mark.parametrize("said", ["there is a task named talk to CO move it to personal", "there is a task named talk to CO put it in the personal section", "there is a task named talk to CO. Move it to the personal section"])
def test_moves_the_one_that_is_there_to_another_section(bolt, store, said):
    new, changed, gone, reply = talk(bolt, said)
    assert (new, list(changed), gone) == ([], ["Talk to CO"], []), reply.text
    assert next(x for x in store.tasks() if x.title == "Talk to CO").section_id == store.sections()[1].id


THERE = "there is a task named talk to CO"


@pytest.mark.parametrize("join", [(THERE + " ", ""), (THERE, "")])
@pytest.mark.parametrize("said, at", [("bring it forward by one hour", time(17)), ("prepone it to 4 pm", time(16)), ("prepone it by one hour", time(17)), ("snooze it for one hour", time(19)), ("remove its time", None), ("remove the time", None)])
def test_a_little_earlier_or_later(bolt, join, said, at):
    parts = (join[0] + said,) if join[0].endswith(" ") else (join[0], said)
    moved(bolt, "Talk to CO", *parts, day=TODAY, at=at)


@pytest.mark.parametrize("parts", [(THERE + " add it to the website project",), (THERE + " assign it to the website project",), (THERE, "add it to the website project"), (THERE, "assign it to the website project")])
def test_puts_it_in_a_project(bolt, store, parts):
    assert talk(bolt, *parts)[0] == []
    assert next(x for x in store.tasks() if x.title == "Talk to CO").project_id == store.projects()[0].id


@pytest.mark.parametrize("parts", [(THERE + " change it to call the manager",), (THERE, "change it to call the manager")])
def test_changes_it_to_another_name(bolt, parts):
    new, changed, gone, reply = talk(bolt, *parts)
    assert (new, list(changed), gone) == ([], ["Call the manager"], []), reply.text


@pytest.mark.parametrize("parts", [(THERE + " change its section to personal",), (THERE, "change the section to personal")])
def test_changes_its_section(bolt, store, parts):
    assert talk(bolt, *parts)[0] == []
    assert next(x for x in store.tasks() if x.title == "Talk to CO").section_id == store.sections()[1].id


@pytest.mark.parametrize("parts", [(THERE + " which I don't need anymore",), (THERE + " I don't need it anymore",), (THERE + " it is not needed",), (THERE, "I don't need it anymore"), (THERE, "it is no longer needed")])
def test_asks_before_it_deletes_what_they_do_not_need(bolt, parts):
    assert "Delete Talk to CO?" in talk(bolt, *parts)[3].text


def test_deletes_two_that_are_there(bolt):
    assert "Delete 2 tasks" in talk(bolt, THERE + " and there is a task named buy milk delete both")[3].text
    assert talk(bolt, "yes")[2] == ["Talk to CO", "Buy milk"]


# ---------------------------------------------------------------- over more than one turn

@pytest.mark.parametrize("parts", [
    ("there is a task named talk to CO", "reschedule it for tomorrow at 5 pm"), ("I have a task named talk to CO", "move it to tomorrow at 5 pm"),
    ("do I have a task named talk to CO", "reschedule it for tomorrow at 5 pm"), ("is there a task named talk to CO", "reschedule it for tomorrow at 5 pm"),
    ("there is a task named talk to CO", "reschedule it", "tomorrow at 5 pm"), ("there is a task named talk to CO reschedule it", "tomorrow at 5 pm"),
    ("I want to reschedule talk to CO", "tomorrow at 5 pm"), ("reschedule a task", "talk to CO", "tomorrow at 5 pm"), ("reschedule a task", "talk to CO for tomorrow at 5 pm"),
    ("I want to reschedule a task", "the task is talk to CO", "for tomorrow at 5 pm"), ("I want to reschedule a task", "it's called talk to CO", "tomorrow at 5 pm"),
    ("can you reschedule my task", "the one named talk to CO", "tomorrow at 5 pm"), ("reschedule a task for tomorrow at 5 pm", "talk to CO"), ("reschedule it for tomorrow at 5 pm", "talk to CO"),
    ("I want to reschedule a task", "there is a task named talk to CO", "tomorrow at 5 pm"), ("talk to CO", "reschedule it for tomorrow at 5 pm")])
def test_over_more_than_one_turn(bolt, parts):
    moved(bolt, "Talk to CO", *parts)


def test_says_that_it_is_there_already(bolt):
    new, changed, gone, reply = talk(bolt, "there is a task named talk to CO")
    assert (new, changed, gone) == ([], {}, []) and "Talk to CO" in reply.text and "6 PM" in reply.text


@pytest.mark.parametrize("parts, title", [(("delete a task", "buy milk"), "Buy milk"), (("I want to delete a task", "it is called buy milk"), "Buy milk")])
def test_keeps_in_mind_what_to_do_with_it(bolt, parts, title):
    reply = talk(bolt, *parts)[3]
    assert f"Delete {title}?" in reply.text


@pytest.mark.parametrize("said", ["never mind", "no", "forget it"])
def test_lets_go_when_they_do_not_want_to(bolt, said):
    assert talk(bolt, "reschedule a task", said)[:3] == ([], {}, []) and not bolt.is_waiting


def test_goes_on_with_something_else(bolt):
    assert talk(bolt, "reschedule a task", "add a task feed the cat")[:3] == (["Feed the cat"], {}, [])


def test_other_questions_and_orders_about_it(bolt, store):
    there = "there is a task named talk to CO"
    assert "6 PM" in talk(bolt, there, "when is it due")[3].text and "milk" not in talk(bolt, there, "when is it due")[3].text
    talk(bolt, there, "make it repeat every day")
    assert next(x for x in store.tasks() if x.title == "Talk to CO").repeat
    assert talk(bolt, "there is a task named buy milk", "it's finished")[2] == ["Buy milk"]


@pytest.mark.parametrize("parts", [("there is a task I want to reschedule", "talk to CO", "tomorrow at 5 pm"), ("there is a task that I need to reschedule for tomorrow at 5 pm", "talk to CO"), ("I have a task that I want to move", "it is talk to CO", "tomorrow at 5 pm")])
def test_the_name_comes_later(bolt, parts):
    moved(bolt, "Talk to CO", *parts)


# ---------------------------------------------------------------- one that is not there

@pytest.mark.parametrize("said", ["there is a task named fly to mars reschedule it for tomorrow at 5 pm", "there is a task named fly to mars. Reschedule it for tomorrow at 5 pm", "reschedule fly to mars for tomorrow at 5 pm"])
def test_says_so_when_it_is_not_there_and_offers_to_add_it(bolt, store, said):
    new, changed, gone, reply = talk(bolt, said)
    assert (new, changed, gone) == ([], {}, []) and "can't find" in reply.text and "ly to mars" in reply.text and reply.text.endswith("?"), reply.text
    assert talk(bolt, "yes")[0] == ["Fly to mars"]
    task = max(store.tasks(), key=lambda x: x.id)
    assert (task.day, task.time) == (TOMORROW, time(17))


def test_the_offer_can_be_turned_down_or_put_right(bolt):
    said = "there is a task named fly to mars reschedule it for tomorrow at 5 pm"
    assert talk(bolt, said, "no")[:3] == ([], {}, [])
    moved(bolt, "Talk to CO", said, "no I said talk to CO")


@pytest.mark.parametrize("heard", ["talk to see you", "talk to seal", "talk to C"])
def test_asks_about_the_nearest_one_when_the_name_was_heard_wrong(bolt, heard):
    new, changed, gone, reply = talk(bolt, f"there is a task named {heard} reschedule it for tomorrow at 5 pm")
    assert (new, changed, gone) == ([], {}, []) and "Do you mean Talk to CO?" in reply.text, reply.text
    moved(bolt, "Talk to CO", "yes")


# ---------------------------------------------------------------- new tasks are still added

@pytest.mark.parametrize("said, title", [
    ("there is a task named meet the CO tomorrow at 10", "Meet the CO"), ("I have a task named feed the cat", "Feed the cat"), ("there is a new task named feed the cat for tomorrow", "Feed the cat"),
    ("add a task named talk to the manager", "Talk to the manager"), ("add a task reschedule the meeting", "Reschedule the meeting"), ("I have a task to call mum and move the car tomorrow", None),
    ("add a task named move it to the garage", "Move it to the garage"), ("I have a task to wash the car and move it to the garage", None), ("add a task feed the cat tomorrow at 5 pm and remind me one hour before", "Feed the cat"), ("remind me to fix the door and paint it tomorrow", None), ("add talk to CO again as a new task", None)])
def test_new_ones_are_still_added(bolt, said, title):
    new, changed, gone, reply = talk(bolt, said)
    assert new and (changed, gone) == ({}, []) and (title is None or new == [title]), reply.text


# ---------------------------------------------------------------- the same in Bangla, and in Bangla with English letters

@pytest.mark.parametrize("said", """ব্যাংকে ফোন করা নামে একটা টাস্ক আছে, ওটা কাল বিকেল পাঁচটায় রিশিডিউল করো
ব্যাংকে ফোন করা নামে একটা টাস্ক আছে। ওটা কাল বিকেল পাঁচটায় রিশিডিউল করো
ব্যাংকে ফোন করা নামে একটা কাজ আছে ওটাকে কাল বিকেল পাঁচটায় সরিয়ে দাও
ব্যাংকে ফোন করা নামে একটা টাস্ক আছে সেটা কাল বিকেল পাঁচটায় দাও
ব্যাংকে ফোন করা নামের একটা কাজ আছে ওটা কাল বিকেল পাঁচটায় করো
একটা টাস্ক আছে ব্যাংকে ফোন করা, ওটা কাল বিকেল পাঁচটায় দাও
একটা টাস্ক আছে ব্যাংকে ফোন করা ওটা কাল বিকেল পাঁচটায় রিশিডিউল করো
একটা টাস্ক আছে নাম ব্যাংকে ফোন করা ওটাকে কাল বিকেল পাঁচটায় সরিয়ে দাও
একটা টাস্ক আছে যার নাম ব্যাংকে ফোন করা, সেটাকে কাল বিকেল পাঁচটায় রিশিডিউল করে দাও
আমার একটা কাজ আছে ব্যাংকে ফোন করা, ওটার সময় বদলে কাল বিকেল পাঁচটা করো
ব্যাংকে ফোন করা কাজটা কাল বিকেল পাঁচটায় রিশিডিউল করো
ব্যাংকে ফোন করা রিশিডিউল করো কাল বিকেল পাঁচটায়
ব্যাংকে ফোন করা টাস্কটা রিসিডিউল করে কাল বিকেল পাঁচটায় দাও
রিশিডিউল করো ব্যাংকে ফোন করা কাল বিকেল পাঁচটায়
bank e phone kora name ekta task ache ota kal bikel 5 tay reschedule koro
ekta task ache bank e phone kora, ota kal bikel 5 tay reschedule koro
ekta task ache naam bank e phone kora otake kal bikel 5 tay shoriye dao
bank e phone kora task ta kal bikel 5 tay reschedule koro""".splitlines())
def test_reschedules_the_one_that_is_there_in_bangla(bolt, store, now, said):
    store.add_task("ব্যাংকে ফোন করা", section_id=store.sections()[0].id, now=now)
    store.delete_task(next(x.id for x in store.tasks() if x.title == "Call the bank"))
    moved(bolt, "ব্যাংকে ফোন করা", said)


@pytest.mark.parametrize("said", ["ekta task ache talk to CO name ota kal bikel 5 tay reschedule koro", "talk to CO name ekta task ache ota kal bikel 5 tay reschedule koro", "talk to CO task ta kal bikel 5 tay reschedule koro",
                                  "একটা টাস্ক আছে talk to CO নামে ওটা কাল বিকেল পাঁচটায় রিশিডিউল করো", "talk to CO নামে একটা টাস্ক আছে ওটা কাল বিকেল পাঁচটায় রিশিডিউল করো", "talk to CO reschedule koro kal bikel 5 tay"])
def test_an_english_name_in_a_bangla_sentence(bolt, said):
    moved(bolt, "Talk to CO", said)


def test_the_rest_in_bangla(bolt, store, now):
    store.add_task("গাছে পানি দেওয়া", section_id=store.sections()[1].id, now=now)
    there = "গাছে পানি দেওয়া নামে একটা টাস্ক আছে"
    assert talk(bolt, there)[:3] == ([], {}, [])
    moved(bolt, "গাছে পানি দেওয়া", there, "ওটা কাল বিকেল পাঁচটায় দাও")
    assert "মুছে দেব?" in talk(bolt, there + " ওটা মুছে দাও")[3].text
    assert talk(bolt, "না")[:3] == ([], {}, [])
    assert talk(bolt, there + " ওটা হয়ে গেছে")[2] == ["গাছে পানি দেওয়া"]


def test_one_that_is_not_there_in_bangla(bolt):
    new, changed, gone, reply = talk(bolt, "মঙ্গল গ্রহে যাওয়া নামে একটা টাস্ক আছে, ওটা কাল বিকেল পাঁচটায় রিশিডিউল করো")
    assert (new, changed, gone) == ([], {}, []) and "খুঁজে পাইনি" in reply.text and "যোগ করব?" in reply.text
    assert talk(bolt, "হ্যাঁ")[0] == ["মঙ্গল গ্রহে যাওয়া"]


# ---------------------------------------------------------------- the microphone on the home screen is another program

def test_the_other_program_knows_what_was_spoken_about(bolt, store, now):
    bolt.hear("there is a task named talk to CO")
    moved(Assistant(store, clock=lambda: now + timedelta(seconds=60)), "Talk to CO", "reschedule it for tomorrow at 5 pm")


# ---------------------------------------------------------------- talk is no task

@pytest.mark.parametrize("said", ["there is a problem with the app", "there is a lot of work today", "there is a mistake", "there is something I want to tell you", "there's an issue with my phone"])
def test_there_is_a_problem_is_only_talk(bolt, said):
    assert talk(bolt, said)[:3] == ([], {}, [])


@pytest.mark.parametrize("said", ["there is a lot of work today", "I have a lot of work today", "I have so much work", "there are many things to do today"])
def test_a_lot_of_work_is_what_is_on_the_list(bolt, said):
    new, changed, gone, reply = talk(bolt, said)
    assert (new, changed, gone) == ([], {}, []) and "Talk to CO" in reply.text


def test_there_is_something_to_do_is_still_a_task(bolt):
    assert talk(bolt, "there is a meeting with the client tomorrow at 10")[0] == ["Meeting with the client"]


@pytest.mark.parametrize("said", ["I want to change a task", "edit a task", "there is a task I forgot", "there is a task I want to change", "can you change one of my tasks"])
def test_asks_which_one_and_then_what(bolt, said):
    assert talk(bolt, said)[3].text == "Which task? Say its name too."
    assert "What should I do with it?" in talk(bolt, "talk to CO")[3].text
    moved(bolt, "Talk to CO", "reschedule it for tomorrow at 5 pm")


def test_only_the_hour_before(bolt):
    new, changed, gone, reply = talk(bolt, "there is a task named talk to CO", "remind me one hour before")
    assert (new, changed, gone) == ([], {}, []) and "one hour before" in reply.text
    assert "এক ঘণ্টা আগে" in talk(bolt, "এক ঘণ্টা আগে মনে করিয়ে দিও")[3].text


# ---------------------------------------------------------------- said another way, or heard a little wrong

@pytest.mark.parametrize("said", """their is a task named talk to CO reschedule it for tomorrow at 5 pm
there is at ask named talk to CO reschedule it for tomorrow at 5 pm
there is a tusk named talk to CO reschedule it for tomorrow at 5 pm
the is a task named talk to CO reschedule it for tomorrow at 5 pm
I am trying to reschedule the task talk to CO for tomorrow at 5 pm
I was trying to reschedule talk to CO for tomorrow at 5 pm
you added a new task again, I said reschedule talk to CO for tomorrow at 5 pm
I didn't ask for a new task, I asked you to reschedule talk to CO for tomorrow at 5 pm
don't add a new task, reschedule talk to CO for tomorrow at 5 pm
don't add a new task reschedule the old one talk to CO for tomorrow at 5 pm
do not create a new task just reschedule talk to CO for tomorrow at 5 pm
not a new task reschedule talk to CO for tomorrow at 5 pm
the task is already there. reschedule talk to CO for tomorrow at 5 pm
talk to CO is already there just reschedule it for tomorrow at 5 pm
talk to CO is already on my list, move it to tomorrow at 5 pm
talk to CO is already added please shift it to tomorrow at 5 pm
the task talk to CO already exists, reschedule it for tomorrow at 5 pm
there is already a task talk to CO don't make a new one just move it to tomorrow at 5 pm
no no reschedule talk to CO for tomorrow at 5 pm
listen, reschedule talk to CO for tomorrow at 5 pm
talk to CO naam e ekta task ache, oita kal bikal 5 tay reschedule koro
talk to CO name ekta task ache, notun task add koro na, otake kal bikal 5 tay shorao""".splitlines())
def test_never_a_new_one_when_they_say_so(bolt, said):
    moved(bolt, "Talk to CO", said)


@pytest.mark.parametrize("parts", [(THERE, "reschedule", "tomorrow at 5 pm"), (THERE, "reschedule please", "tomorrow at 5 pm"), ("reschedule", "talk to CO", "tomorrow at 5 pm"), ("I want to reschedule", "talk to CO", "tomorrow at 5 pm")])
def test_only_reschedule(bolt, parts):
    assert talk(bolt, *parts[:-1])[3].text == "When should I move Talk to CO to?"
    moved(bolt, "Talk to CO", parts[-1])


@pytest.mark.parametrize("said, title", [
    ("remind me to reschedule talk to CO with the client", None), ("add a task reschedule the flight for tomorrow", "Reschedule the flight"),
    ("I have to ask the doctor to reschedule my appointment tomorrow", None), ("add a task don't forget the keys", None)])
def test_a_new_one_when_they_ask_for_it(bolt, said, title):
    new, changed, gone, reply = talk(bolt, said)
    assert len(new) == 1 and (not title or new == [title]) and (changed, gone) == ({}, []), reply.text
