from datetime import date, time

import pytest

from taskmanager.assistant import Assistant


@pytest.fixture
def helper(store, now):
    return Assistant(store, clock=lambda: now)


@pytest.fixture
def ask(helper):
    return helper.hear


def only_task(store):
    [task] = store.tasks()
    return task


def names(store):
    return {s.id: s.name for s in store.sections()} , {p.id: p.name for p in store.projects()}


# ---------------------------------------------------------------- adding

@pytest.mark.parametrize("said", [
    "Add call the bank tomorrow at three p m.",
    "add a task call the bank tomorrow at 3 PM",
    "Add task to call the bank tomorrow at 3pm",
    "remind me to call the bank tomorrow at 3 pm",
    "Tomorrow at 3 pm remind me to call the bank",
    "I need to call the bank tomorrow at 3 pm",
    "ADD CALL THE BANK TOMORROW AT THREE P M",
    "please add call the bank tomorrow at 3 pm",
    "call the bank tomorrow at 3 pm",
])
def test_adds_a_task_however_it_is_said(helper, store, said):
    helper.hear(said)
    task = only_task(store)
    assert (task.title, task.day, task.time) == ("Call the bank", date(2026, 12, 29), time(15, 0))


def test_says_back_what_it_added_and_when_it_will_remind(helper):
    reply = helper.hear("add call the bank tomorrow at 3 pm")
    assert reply.text == ("Added Call the bank to Office, tomorrow at 3 PM. "
                          "I'll remind you at 2 PM and again at 3 PM.")
    assert [t.title for t in reply.tasks] == ["Call the bank"]


def test_only_promises_reminders_that_will_really_happen(helper):
    assert "I'll remind you at 10:20 AM." in helper.hear("remind me to stretch in 20 minutes").text


@pytest.mark.parametrize("said, title, section", [
    ("Remind me to send the report on Friday at 10.30am in office.", "Send the report", "Office"),
    ("add buy milk to personal", "Buy milk", "Personal"),
    ("add buy milk in my personal section tomorrow", "Buy milk", "Personal"),
    ("add buy milk under personal at 5 pm", "Buy milk", "Personal"),
    ("remind me to go to office", "Go to office", "Office"),
    ("add talk to sara", "Talk to sara", "Office"),
])
def test_puts_the_task_in_the_section_that_was_named(helper, store, said, title, section):
    helper.hear(said)
    task = only_task(store)
    assert (task.title, names(store)[0][task.section_id]) == (title, section)


@pytest.mark.parametrize("said", [
    "add write copy to project website launch tomorrow",
    "add write copy to the website launch project tomorrow",
    "add write copy for website launch tomorrow",
    "add write copy in website launch tomorrow",
])
def test_puts_the_task_in_the_project_that_was_named(helper, store, said):
    store.add_project("Website launch")
    helper.hear(said)
    task = only_task(store)
    assert (task.title, names(store)[1].get(task.project_id)) == ("Write copy", "Website launch")


@pytest.mark.parametrize("said, title", [
    ("set a reminder for tomorrow at 7 am to go running", "Go running"),
    ("remind me about the dentist tomorrow at 9 am", "Dentist"),
    ("add a meeting tomorrow", "Meeting"),
    ("create slides tomorrow", "Create slides"),
    ("finish the report by friday", "Finish the report"),
])
def test_keeps_only_the_useful_words_in_the_title(helper, store, said, title):
    helper.hear(said)
    assert only_task(store).title == title


def test_repeating_tasks(ask, store):
    reply = ask("Remind me to take medicine every day at 9 pm")
    assert reply.text == ("Added Take medicine to Personal, every day at 9 PM, starting today. "
                          "I'll remind you at 8 PM and again at 9 PM.")
    assert ask("mark take medicine as done").text == "Take medicine is done. Next time is tomorrow at 9 PM."
    assert ask("stop repeating take medicine").text == "Take medicine won't repeat any more."
    assert ask("repeat take medicine every 2 weeks").text.startswith("Take medicine now comes round every 2 weeks at 9 PM")


def test_is_honest_about_repeats_it_cannot_do(ask):
    assert "just the one time" in ask("drink water every hour tomorrow").text


@pytest.mark.parametrize("words", [
    "what are the dues i have", "What are my dues?", "list down my pending tasks", "pending tasks", "show all my tasks",
    "what is pending", "my tasks", "what work is still pending", "tell me my pending work", "do I have any dues"])
def test_lists_everything_pending(words, ask, store):
    ask("add send invoice yesterday"), store.update_task(1, title="Send invoice", day=date(2026, 12, 27), time=None)
    ask("add call mum at 5 pm"), ask("add pay rent on friday")
    reply = ask(words)
    assert reply.text == ("You have 3 pending tasks. Late: Send invoice, yesterday. Today: Call mum at 5 PM. "
                          "Coming up: Pay rent, Friday.")
    assert [x.title for x in reply.tasks] == ["Send invoice", "Call mum", "Pay rent"]


@pytest.mark.parametrize("words", ["what are my today's tasks", "What is my task today", "good morning",
                                   "tell me about my day", "what do I have to do today", "what are today's tasks"])
def test_the_morning_question(words, ask, store):
    ask("add call mum at 5 pm"), ask("add buy milk today")
    assert ask(words).text.endswith("You have 2 tasks today: Call mum at 5 PM, and Buy milk.")


@pytest.mark.parametrize("words, language", [("switch to Bangla", "bn"), ("change the language to bengali", "bn"),
                                             ("speak in English", "en")])
def test_changes_the_language(words, language, ask, store):
    ask(words)
    assert store.get("language") == language


def test_picks_a_background_by_name(ask, store):
    ask("change the background to northern lights")
    assert store.get("background") == "aurora"


def test_hearing_by_milk_means_buy_milk(helper, store):
    helper.hear("Add by milk to personal.")
    assert only_task(store).title == "Buy milk"


def test_asks_for_the_title_when_there_is_none(helper, store):
    assert helper.hear("add a task tomorrow").text == "What should I call it?"
    helper.hear("Call mum")
    assert (only_task(store).title, only_task(store).day) == ("Call mum", date(2026, 12, 29))


def test_asks_when_if_no_day_was_said_and_uses_the_answer(helper, store):
    assert helper.hear("add buy milk").text.endswith("When is it due?")
    helper.hear("tomorrow at 6 pm")
    assert (only_task(store).day, only_task(store).time) == (date(2026, 12, 29), time(18, 0))


def test_the_when_question_can_be_declined(helper, store):
    helper.hear("add buy milk")
    assert helper.hear("no").text == "Okay, no date."
    assert only_task(store).day is None


def test_a_new_command_can_follow_a_question(helper, store):
    helper.hear("add buy milk")
    helper.hear("add call mum tomorrow at 5 pm")
    assert sorted(t.title for t in store.tasks()) == ["Buy milk", "Call mum"]


def test_offers_to_make_a_section_that_does_not_exist(helper, store):
    reply = helper.hear("add leg day in gym section tomorrow")
    assert reply.text == "There's no Gym section yet. Should I make it?"
    assert reply.choices == ("Yes", "No")
    assert store.tasks() == []
    helper.hear("yes")
    assert names(store)[0][only_task(store).section_id] == "Gym"


def test_saying_no_to_the_new_section_still_adds_the_task(helper, store):
    helper.hear("add leg day in gym section tomorrow")
    helper.hear("no thanks")
    assert only_task(store).title == "Leg day"
    assert len(store.sections()) == 2


# ---------------------------------------------------------------- asking

@pytest.fixture
def busy(store, now):
    store.add_task("Send invoice", day=date(2026, 12, 27), now=now)
    store.add_task("Call the bank", day=date(2026, 12, 28), time=time(15, 0), now=now)
    store.add_task("Water plants", day=date(2026, 12, 28), section_id=store.sections()[1].id, now=now)
    store.add_task("Dentist", day=date(2026, 12, 30), time=time(9, 30), now=now)
    return store


@pytest.mark.parametrize("said, reply", [
    ("What do I have today?", "You have 2 tasks today: Call the bank at 3 PM, and Water plants. "
     "1 is late: Send invoice, yesterday."),
    ("read my tasks for today", "You have 2 tasks today: Call the bank at 3 PM, and Water plants. "
     "1 is late: Send invoice, yesterday."),
    ("what's on wednesday", "You have 1 task on Wednesday: Dentist at 9:30 AM."),
    ("what do I have tomorrow", "Nothing tomorrow."),
    ("What's next?", "Next is Call the bank, today at 3 PM."),
    ("what is overdue", "1 task is late: Send invoice, from yesterday."),
    ("what do I have this week", "You have 3 tasks in the next 7 days: Call the bank, today at 3 PM, "
                                 "Water plants, today, and Dentist, Wednesday at 9:30 AM."),
    ("how many tasks do I have", "You have 4 tasks: Send invoice, yesterday, Call the bank, today at 3 PM, "
                                 "Water plants, today, and Dentist, Wednesday at 9:30 AM."),
    ("when is the dentist", "Dentist is due Wednesday at 9:30 AM."),
    ("what's in personal", "You have 1 task in Personal: Water plants, today."),
])
def test_answers_questions(helper, busy, said, reply):
    assert helper.hear(said).text == reply


def test_long_lists_are_cut_short_when_read_out(helper, store, now):
    for n in range(8):
        store.add_task(f"Task {n}", day=now.date(), now=now)
    text = helper.hear("what do I have today").text
    assert text.startswith("You have 8 tasks today: Task 0,") and text.endswith("and 3 more.")


def test_empty_answers(helper):
    assert helper.hear("what's next").text == "Nothing is coming up."
    assert helper.hear("what's overdue").text == "Nothing is late."


# ---------------------------------------------------------------- changing

@pytest.mark.parametrize("said", [
    "Mark call the bank as done.", "mark called the bank as done", "complete call the bank",
    "I finished call the bank", "call the bank is done", "bank done", "check off call the bank",
])
def test_marks_a_task_done(helper, busy, said):
    helper.hear(said)
    assert [t.title for t in busy.tasks(done=True)] == ["Call the bank"]


@pytest.mark.parametrize("said", ["delete", "mark done", "move to friday"])
def test_asks_for_the_task_name_when_it_is_missing(helper, busy, said):
    assert helper.hear(said).text.startswith("Which task?")
    assert len(busy.tasks()) == 4


def test_says_so_when_no_task_matches(helper, busy):
    assert helper.hear("mark fly to the moon as done").text == "I can't find a task called fly to the moon."
    assert busy.tasks(done=True) == []


def test_moves_a_task(helper, busy):
    reply = helper.hear("Move call the bank to Friday at five p m.")
    [task] = reply.tasks
    assert (task.day, task.time) == (date(2027, 1, 1), time(17, 0))
    assert reply.text.startswith("Moved Call the bank to Friday at 5 PM.")


def test_moving_only_the_day_keeps_the_time(helper, busy):
    [task] = helper.hear("reschedule dentist to thursday").tasks
    assert (task.day, task.time) == (date(2026, 12, 31), time(9, 30))


def test_moving_only_the_time_keeps_the_day(helper, busy):
    [task] = helper.hear("move dentist to 11 am").tasks
    assert (task.day, task.time) == (date(2026, 12, 30), time(11, 0))


def test_deleting_needs_a_yes(helper, busy):
    reply = helper.hear("Delete water plants")
    assert (reply.text, reply.choices) == ("Delete Water plants?", ("Yes", "No"))
    assert len(busy.tasks()) == 4
    assert helper.hear("yes").text == "Deleted Water plants."
    assert "Water plants" not in [t.title for t in busy.tasks()]


def test_deleting_can_be_refused(helper, busy):
    helper.hear("delete water plants")
    assert helper.hear("no").text == "Okay, I kept it."
    assert len(busy.tasks()) == 4


def test_a_misheard_yes_or_no_is_asked_again(helper, busy):
    helper.hear("delete water plants")
    reply = helper.hear("Dassa.")
    assert (reply.text, reply.choices) == ("Sorry, was that yes or no? Delete Water plants?", ("Yes", "No"))
    assert helper.hear("yes").text == "Deleted Water plants."


def test_yes_with_nothing_asked_does_nothing(helper, busy):
    helper.hear("yes")
    assert len(busy.tasks()) == 4


# ---------------------------------------------------------------- running the app

def test_makes_sections_and_projects(helper, store):
    assert helper.hear('Create a section called "Gym".').text == "Made a new section, Gym."
    assert helper.hear("create a project called website launch").text == "Started a new project, Website launch."
    assert store.sections()[-1].name == "Gym"
    assert store.projects()[-1].name == "Website launch"
    assert helper.hear("add new section gym").text == "You already have a section called Gym."


@pytest.mark.parametrize("said, screen", [
    ("Open the calendar.", "calendar"), ("go to projects", "projects"),
    ("show settings", "settings"), ("open my tasks", "tasks"), ("show me the calendar", "calendar"),
])
def test_opens_screens(helper, said, screen):
    assert helper.hear(said).open == screen


@pytest.mark.parametrize("said, theme", [
    ("Turn on dark mode", "dark"), ("switch to the light background", "light"),
    ("dark theme", "dark"), ("turn off dark mode", "light"),
])
def test_changes_the_background(helper, store, said, theme):
    store.set("background", "light" if theme == "dark" else "dark")
    helper.hear(said)
    assert store.get("background") == theme


def test_can_be_told_to_stop_and_start_talking(helper, store):
    helper.hear("stop talking")
    assert store.get("speak") is False
    helper.hear("start talking")
    assert store.get("speak") is True


def test_admits_when_it_does_not_understand(helper, store):
    assert helper.hear("purple monkey").text == "I heard “purple monkey”. Should I add it as a task?"
    assert store.tasks() == []
    assert helper.hear("no").text == "Okay, I won't add it. Please say it in other words."
    assert helper.hear("hm").text == "Sorry, I didn't catch that. Please say it once more."
    assert helper.hear("").text.startswith("I didn't hear anything.")
    assert store.tasks() == []


def test_does_not_pretend_to_know_about_other_things(helper):
    assert helper.hear("what's the weather today").text == "That is more than I know by myself. Should I look up “what is the weather today” on Google?"


def test_stop_does_not_switch_the_voice_off_for_good(helper, store):
    helper.hear("stop")
    assert store.get("speak") is True


def test_help_gives_examples(helper):
    assert "add" in helper.hear("what can you do").text.lower()


# ---------------------------------------------------------------- the headline

def test_headline(helper, store, now):
    assert helper.headline() == "Nothing due today."
    store.add_task("Send invoice", day=date(2026, 12, 27), now=now)
    assert helper.headline() == "Nothing due today. 1 task is late."
    store.add_task("Water plants", day=now.date(), now=now)
    assert helper.headline() == "You have 1 task today: Water plants. 1 task is late."
    store.add_task("Call the bank", day=now.date(), time=time(15, 0), now=now)
    assert helper.headline() == "You have 2 tasks today. First is Call the bank at 3 PM. 1 task is late."


# ---------------------------------------------------------------- talking like people do

@pytest.mark.parametrize("words, answer", [
    ("hello", "Good morning! Nothing due today. What can I do for you?"), ("Hi there!", "What can I do for you?"),
    ("how are you?", "I'm well, thank you."), ("what's your name?", "Task Manager"),
    ("হ্যালো", "সুপ্রভাত! আজ কোনো কাজ নেই। আপনার জন্য কী করতে পারি?"), ("তুমি কেমন আছো?", "আমি ভালো আছি"),
])
def test_small_talk(words, answer, store, now):
    reply = Assistant(store, lambda: now).hear(words)
    assert answer in reply.text and not reply.rest


@pytest.mark.parametrize("words", ["thank you", "thanks a lot", "bye", "good night", "that's all", "no", "stop",
                                   "ধন্যবাদ", "অনেক ধন্যবাদ", "আর কিছু না", "আল্লাহ হাফেজ", "না"])
def test_it_stops_listening_when_the_talk_is_over(words, store, now):
    assert Assistant(store, lambda: now).hear(words).rest


@pytest.mark.parametrize("words", ["add thank you card to Karim tomorrow", "say hello to Rahim tomorrow at 5 pm", "add buy goodbye gift"])
def test_a_task_with_a_friendly_word_in_it_is_still_a_task(words, store, now):
    Assistant(store, lambda: now).hear(words)
    assert len(store.tasks()) == 1


def test_it_introduces_itself(store, now):
    reply = Assistant(store, lambda: now).introduction()
    assert "assistant" in reply.text and reply.text.endswith("?") and reply.choices


def test_something_else_said_in_place_of_a_name_for_the_task_is_not_its_name(ask, store):
    ask("add a task")
    assert ask("my name is Fahim").text.startswith("Nice to meet you") and not store.tasks()
    ask("add a task")
    assert "Nothing" in ask("what are my dues").text and not store.tasks()
    ask("add a task")
    assert ask("call my mother").tasks[0].title == "Call my mother"


def test_maybe_is_no_name_for_a_task(ask, store):
    ask("maybe tomorrow")
    assert not store.tasks()
