"""Ordinary talk: long sentences, several things at once, "it" and "that", and questions that are no commands."""

import re
from datetime import date, time, timedelta

import pytest

from taskmanager.assistant import Assistant
from taskmanager.match import plain

TODAY, TOMORROW, SUNDAY, THURSDAY = date(2026, 12, 28), date(2026, 12, 29), date(2027, 1, 3), date(2026, 12, 31)


@pytest.fixture
def helper(store, now):
    return Assistant(store, clock=lambda: now)


@pytest.fixture
def ask(helper):
    return helper.hear


def tasks(store):
    return {x.title: (x.day, x.time) for x in store.tasks()}


def talk(ask, *lines):
    for line in lines:
        reply = ask(line)
    return reply


# ---------------------------------------------------------------- several things in one breath

@pytest.mark.parametrize("said, expected", [
    ("I need to finish a report, go to the gym and meet my friend Rahim in the evening",
     {"Finish a report": (TODAY, None), "Go to the gym": (TODAY, None), "Meet my friend Rahim": (TODAY, time(18))}),
    ("tomorrow I have to visit the bank, buy some vegetables and call my brother",
     {"Visit the bank": (TOMORROW, None), "Buy some vegetables": (TOMORROW, None), "Call my brother": (TOMORROW, None)}),
    ("tomorrow office in the morning, market in the afternoon and dinner with Karim at 9 pm",
     {"Office": (TOMORROW, time(9)), "Market": (TOMORROW, time(15)), "Dinner with Karim": (TOMORROW, time(21))}),
    ("add find a supplier and make a Facebook page", {"Find a supplier": (None, None), "Make a Facebook page": (None, None)}),
    ("I have a meeting at 11 tomorrow and then I have to pick up my son at 2",
     {"Meeting": (TOMORROW, time(11)), "Pick up my son": (TOMORROW, time(14))}),
    ("আগামীকাল সকালে অফিস, বিকেলে বাজার, রাতে দাওয়াত",
     {"অফিস": (TOMORROW, time(9)), "বাজার": (TOMORROW, time(15)), "দাওয়াত": (TOMORROW, time(20))}),
])
def test_every_thing_is_its_own_task(ask, store, said, expected):
    reply = ask(said)
    assert tasks(store) == expected, reply.text


@pytest.mark.parametrize("said, title", [
    ("I have to go to the market and buy some fish", "Go to the market and buy some fish"),
    ("add milk and eggs", "Milk and eggs"),
    ("remind me to call mum and ask her about the wedding tomorrow", "Call mum and ask her about the wedding"),
])
def test_what_belongs_together_stays_one_task(ask, store, said, title):
    ask(said)
    assert list(tasks(store)) == [title]


# ---------------------------------------------------------------- the point of a long sentence

@pytest.mark.parametrize("said, title, day, at", [
    ("so basically I have this meeting thing with my boss on Thursday around 11 and I'm really worried I will forget it", "Meeting with my boss", THURSDAY, time(11)),
    ("also there's the electricity bill, I always forget that, it's due on the 5th", "Electricity bill", date(2027, 1, 5), None),
    ("listen, the thing is that I have to see the dentist on Sunday around 4 in the afternoon because my tooth hurts", "See the dentist", SUNDAY, time(16)),
    ("I have to submit the audit report by Thursday otherwise my boss will be angry", "Submit the audit report", THURSDAY, None),
    ("you know I have an interview tomorrow at 10 and I'm so nervous about it", "Interview", TOMORROW, time(10)),
    ("I almost forgot, I have to pay the school fees tomorrow", "Pay the school fees", TOMORROW, None),
    ("kalke amar ekta meeting ache 10 tay", "Meeting", TOMORROW, time(10)),
    ("কালকে আমার একটা মিটিং আছে সকাল ১০টায়", "মিটিং", TOMORROW, time(10)),
])
def test_finds_the_point_of_a_long_sentence(ask, store, said, title, day, at):
    reply = ask(said)
    assert tasks(store) == {title: (day, at)}, reply.text


@pytest.mark.parametrize("said", [
    "I have been thinking about starting a small business", "I've been thinking about my father a lot", "maybe selling shirts online",
    "I was thinking about our old house", "I'm not sure if I should take the new job", "that was not funny", "it was a long meeting with a lot of people",
    "I don't know what to do with my life", "my boss is never happy with my work", "she is 7 years old and she likes drawing",
    "people say that the new road will be finished next year", "ami ajke khub busy chilam",
])
def test_talk_never_becomes_a_task(ask, store, said):
    reply = ask(said)
    assert not store.tasks(), reply.text
    assert reply.chat and "Google" not in reply.text, reply.text


# ---------------------------------------------------------------- "it", "that" and "first"

def test_it_is_the_task_they_just_spoke_about(ask, store):
    talk(ask, "add finish the report tomorrow", "how are you", "put it at 9 in the morning")
    assert tasks(store) == {"Finish the report": (TOMORROW, time(9))}


@pytest.mark.parametrize("said, day, at", [
    ("no I mean put it at 9 in the morning", TOMORROW, time(9)), ("can you move it to Sunday", SUNDAY, time(11)), ("make it one hour later", TOMORROW, time(12)),
    ("it's on Sunday", SUNDAY, time(11)), ("actually it's at 4 pm", TOMORROW, time(16)), ("can we do that on Sunday instead", SUNDAY, time(11)),
    ("can you move the meeting one hour later", TOMORROW, time(12)),
])
def test_it_can_be_moved(ask, store, said, day, at):
    reply = talk(ask, "I have a meeting tomorrow at 11", said)
    assert tasks(store) == {"Meeting": (day, at)}, reply.text


def test_which_comes_first(ask, store):
    talk(ask, "I need to finish a report, go to the gym and call Rahim tomorrow")
    reply = ask("make the report first")
    assert "Finish a report" in reply.text and "time" in reply.text
    ask("no I mean put it at 9 in the morning")
    assert tasks(store)["Finish a report"] == (TOMORROW, time(9)) and len(tasks(store)) == 3


def test_them_is_all_that_were_just_added(ask, store):
    talk(ask, "add buy milk and call Rahim", "move them to tomorrow")
    assert tasks(store) == {"Buy milk": (TOMORROW, None), "Call Rahim": (TOMORROW, None)}


@pytest.mark.parametrize("said", ["no wait, leave it as it was", "no leave it", "put it back the way it was", "না থাক, আগের মতো রাখো"])
def test_as_it_was(ask, store, said):
    reply = talk(ask, "I have a meeting tomorrow at 11", "move it one hour later", said)
    assert tasks(store) == {"Meeting": (TOMORROW, time(11))}, reply.text


def test_what_they_were_talking_about_can_become_a_task(ask, store):
    reply = talk(ask, "I'm feeling stressed about my exam", "it's on Sunday")
    assert not store.tasks() and "Exam" in reply.text and reply.choices
    ask("yes")
    assert tasks(store) == {"Exam": (SUNDAY, None)}


def test_a_day_with_nothing_before_it_is_asked_about(ask, store):
    reply = ask("it's on Sunday")
    assert not store.tasks() and reply.text.endswith("?")
    ask("the wedding")
    assert tasks(store) == {"The wedding": (SUNDAY, None)}


def test_a_project_for_it(ask, store):
    talk(ask, "I have been thinking about starting a small business", "make a project for it called Shirt shop", "add find a supplier and make a Facebook page in it")
    assert [p.name for p in store.projects()] == ["Shirt shop"]
    assert sorted(x.title for x in store.tasks(project_id=store.projects()[0].id)) == ["Find a supplier", "Make a Facebook page"]


def test_a_list_for_that(ask, store):
    talk(ask, "I want to go to Cox's Bazar next month with my family", "can you make a list for that", "add sunscreen and hats to it")
    project = store.projects()[0]
    assert "Cox's Bazar" in project.name
    assert [x.title for x in store.tasks(project_id=project.id)] == ["Sunscreen and hats"]


def test_and_in_the_afternoon_is_the_same_day(ask, store):
    talk(ask, "kalke amar ekta meeting ache 10 tay", "ar bikele bazar korte hobe")
    assert tasks(store) == {"Meeting": (TOMORROW, time(10)), "Bazar kora": (TOMORROW, time(15))}


def test_and_then_is_the_same_day_in_english_too(ask, store):
    talk(ask, "I have a meeting on Thursday at 11", "and then lunch with Sadia at 2")
    assert tasks(store) == {"Meeting": (THURSDAY, time(11)), "Lunch with Sadia": (THURSDAY, time(14))}


# ---------------------------------------------------------------- planning a day together

@pytest.mark.parametrize("said", ["can you help me plan my day tomorrow", "let's plan tomorrow", "I have a lot of work tomorrow", "tomorrow is going to be a busy day",
                                  "কালকে আমার অনেক কাজ আছে", "kalke amar onek kaj ache", "কালকের দিনটা প্ল্যান করতে সাহায্য করো"])
def test_plans_a_day(ask, store, said):
    reply = ask(said)
    assert not store.tasks() and not re.search("Google|গুগল", reply.text), reply.text
    ask("call the bank and buy fish")
    assert tasks(store) == {"Call the bank": (TOMORROW, None), "Buy fish": (TOMORROW, None)}


def test_the_plan_can_be_told_in_bangla_too(ask, store):
    talk(ask, "কালকে আমার অনেক কাজ আছে", "সকালে অফিস, বিকেলে বাজার, রাতে দাওয়াত")
    assert tasks(store) == {"অফিস": (TOMORROW, time(9)), "বাজার": (TOMORROW, time(15)), "দাওয়াত": (TOMORROW, time(20))}


def test_a_plan_does_not_catch_what_is_no_task(ask, store):
    reply = talk(ask, "can you help me plan my day tomorrow", "nothing really")
    assert not store.tasks() and "Sorry" not in reply.text


# ---------------------------------------------------------------- questions

@pytest.mark.parametrize("said, answer", [
    ("how many days are left until January 15", "18 days"), ("how many days until Sunday", "6 days"), ("how long till January 28", "a month|31 days"),
    ("১৫ জানুয়ারির আর কত দিন বাকি", "১৮ দিন"), ("how many days left till tomorrow", "tomorrow"),
])
def test_counts_the_days(ask, said, answer):
    assert re.search(answer, ask(said).text), ask(said).text


def test_counts_the_days_to_what_it_knows(ask):
    talk(ask, "my daughter's birthday is on 5 January", "no", "I have an exam on Sunday")
    assert "8 days" in ask("how many days until my daughter's birthday").text
    assert "6 days" in ask("how many days are left until my exam").text


def test_days_before_something_it_knows(ask, store):
    talk(ask, "My daughter's birthday is on 5 January", "no", "what gift should I buy her", "okay remind me two days before her birthday to buy it")
    assert tasks(store) == {"Buy the gift": (SUNDAY, None)}
    talk(ask, "I have an exam on Thursday", "remind me one day before the exam to charge the laptop")
    assert tasks(store)["Charge the laptop"] == (date(2026, 12, 30), None)


def test_remembers_what_they_wanted(ask):
    talk(ask, "I want to go to Cox's Bazar next month with my family", "how are you")
    assert "Cox's Bazar" in ask("do you remember where I want to go").text


@pytest.mark.parametrize("said, answer", [
    ("what do you think I should do now", "Call the bank"), ("which one is more important", "Call the bank"), ("what should I do first", "Call the bank"),
    ("what am I forgetting", "Call the bank"), ("tumi ki amake help korte parba", "যোগ|বলতে পারেন"),
])
def test_questions_about_what_to_do(ask, store, now, said, answer):
    store.add_task("Call the bank", section_id=store.sections()[0].id, day=date(2026, 12, 27), now=now)
    assert re.search(answer, ask(said).text), ask(said).text


@pytest.mark.parametrize("said", ["is it a good idea", "should I take the new job", "what should I pack", "what gift should I buy her", "how do I prepare in four days",
                                  "do you think I can do it", "কোনটা ভালো হবে", "আমার কি চাকরিটা নেওয়া উচিত"])
def test_an_opinion_is_talked_about(ask, said):
    reply = ask(said)
    assert reply.chat and "more than I know" not in reply.text and "জানার বাইরে" not in reply.text and reply.text.endswith(("?", ".", "।")), reply.text


@pytest.mark.parametrize("said", ["tell me something interesting", "tell me a story", "motivate me", "give me some advice", "tell me a fact", "আমাকে একটা গল্প বলো", "একটা মজার তথ্য দাও"])
def test_has_something_to_tell(ask, said):
    reply = ask(said)
    assert len(reply.text) > 40 and not re.search("Google|গুগল|জানার বাইরে", reply.text), reply.text
    assert ask("another one" if said.isascii() else "আরেকটা").text != reply.text


@pytest.mark.parametrize("said, answer", [
    ("sounds good, thanks buddy", "welcome"), ("okay cool thank you so much bolt", "welcome"), ("great, thanks for your help", "welcome"), ("আচ্ছা ঠিক আছে ধন্যবাদ", "ধন্যবাদ"),
])
def test_thanks_in_their_own_words(ask, said, answer):
    assert answer in ask(said).text


def test_a_joke_that_was_not_funny(ask):
    talk(ask, "tell me a joke")
    assert re.search("sorry|better", ask("that was not funny").text, re.I)
    assert ask("another one").text


def test_tells_about_someone_with_she(ask, store):
    talk(ask, "my daughter's birthday is on 5 January", "no", "she is 7 years old and she likes drawing")
    assert "7" in ask("how old is my daughter").text


# ---------------------------------------------------------------- a second round of everyday sentences

def test_four_things_told_like_a_story(ask, store):
    ask("so tomorrow I have to wake up early, then take my mother to the hospital at 9, after that go to the bank and in the evening call my brother")
    assert tasks(store) == {"Wake up early": (TOMORROW, None), "Take my mother to the hospital": (TOMORROW, time(9)), "Go to the bank": (TOMORROW, None), "Call my brother": (TOMORROW, time(18))}


@pytest.mark.parametrize("said, title", [("anyway remind me to send him the files tomorrow morning", "Send him the files"), ("listen, remind me to pay the rent", "Pay the rent"), ("oh and one more thing, buy milk", "Buy milk")])
def test_words_to_begin_with_are_not_in_the_title(ask, store, said, title):
    ask(said)
    assert list(tasks(store)) == [title]


@pytest.mark.parametrize("said", [
    "listen I need you to remember something for me", "I will be late today because of traffic", "wish me luck", "can you do me a favour", "you are doing great", "sorry I was angry", "good luck to me",
    "শোনো আমাকে একটা কথা মনে রাখতে হবে", "দোয়া করো আমার জন্য", "amar mon ta valo na", "ami ki korbo bujhte parchi na", "আমার জন্য দোয়া করবেন"])
def test_more_talk_that_is_no_task(ask, store, said):
    reply = ask(said)
    assert reply.chat and not store.tasks() and not re.search("Google|গুগল", reply.text), reply.text


@pytest.mark.parametrize("said, answer", [("wish me luck", "luck|best"), ("sorry I was angry", "no problem|all right|worry"), ("you are doing great", "thank"), ("amar mon ta valo na", "খারাপ|মন"), ("can you do me a favour", "of course")])
def test_the_answer_fits_what_they_said(ask, said, answer):
    assert re.search(answer, ask(said).text, re.I)


@pytest.mark.parametrize("said", ["sing me a song", "sing a song for me", "gaan gao", "একটা গান শোনাও"])
def test_sings_in_its_own_way(ask, helper, said):
    reply = ask(said)
    assert helper._told == "song" and not re.search("Google|গুগল", reply.text), reply.text


@pytest.mark.parametrize("said", ["ektu hashao amake", "make me laugh"])
def test_makes_them_laugh(ask, helper, said):
    ask(said)
    assert helper._told == "joke"


@pytest.mark.parametrize("said", ["what's your favourite colour", "what is your favorite food", "তোমার প্রিয় রং কী"])
def test_has_a_favourite(ask, said):
    assert not re.search("Google|গুগল", ask(said).text)


@pytest.mark.parametrize("told, asked, answer", [
    ("I parked my car on the third floor", "where did I park my car", "third floor"), ("I left my keys at my mother's house", "where did I leave my keys", "mother"),
    ("I put the passport in the drawer", "where did I put the passport", "drawer"), ("Karim owes me 500 taka", "how much does Karim owe me", "500"),
    ("করিমের কাছে আমি ৫০০ টাকা পাই", "করিমের কাছে কত টাকা পাই", "৫০০")])
def test_keeps_what_they_put_somewhere(ask, store, told, asked, answer):
    ask(told)
    assert not store.tasks()
    assert answer in ask(asked).text


def test_a_note_about_it(ask, store):
    talk(ask, "my car number is 1234", "and I parked it on the third floor")
    assert not store.tasks() and "third floor" in ask("where did I park my car").text


def test_every_morning_is_for_what_they_just_said(ask, store):
    talk(ask, "I think I should start exercising", "maybe in the mornings")
    ask("remind me every morning at 6")
    task, = store.tasks()
    assert (task.title, task.time, bool(task.repeat)) == ("Start exercising", time(6), True)


def test_the_day_before(ask, store):
    talk(ask, "I have an interview on Sunday and I'm nervous", "remind me the day before")
    assert tasks(store) == {"Interview": (date(2027, 1, 3), None), "Get ready for the interview": (date(2027, 1, 2), None)}


def test_the_day_before_in_bangla(ask, store):
    talk(ask, "রবিবারে আমার ইন্টারভিউ আছে, খুব ভয় লাগছে", "আগের দিন মনে করিয়ে দিও")
    assert sorted(day for day, _ in tasks(store).values()) == [date(2027, 1, 2), date(2027, 1, 3)]


def test_again_before_sleeping(ask, store):
    talk(ask, "can you remind me about the medicine in 20 minutes", "and again before sleeping")
    assert [(x.title, x.time) for x in store.tasks()] == [("Medicine", time(10, 20)), ("Medicine", time(22))]


def test_yes_I_took_it(ask, store):
    talk(ask, "remind me to take my medicine at 11", "did I take my medicine", "yes I took it")
    assert not store.tasks()


@pytest.mark.parametrize("lines, titles", [
    (["create a project for my house renovation", "the first thing is to call the painter", "then buy the paint", "then clean the living room by Friday"], ["Call the painter", "Buy the paint", "Clean the living room"]),
    (["বাড়ির কাজের জন্য একটা প্রজেক্ট বানাও", "ওখানে রং মিস্ত্রিকে ফোন করা যোগ করো", "আর রং কেনা"], ["রং মিস্ত্রিকে ফোন করা", "রং কেনা"])])
def test_the_steps_of_a_new_project_go_into_it(ask, store, lines, titles):
    talk(ask, *lines)
    project, = store.projects()
    assert [x.title for x in sorted(store.tasks(), key=lambda x: x.id) if x.project_id == project.id] == titles


def test_another_task_later_does_not_go_into_the_project(ask, store):
    talk(ask, "create a project called Shop", "add rent a room to it", "what do I have today", "buy milk")
    assert [x.title for x in store.tasks() if not x.project_id] == ["Buy milk"]


def test_not_him(ask, helper):
    helper.device.can = {"call"}
    helper.device.contacts = lambda name: [(name, "1")]
    assert "Karim" in talk(ask, "call Rahim", "no not him, call Karim").text


def test_after_the_exam_is_on_the_day_of_the_exam(ask, store):
    talk(ask, "I have an exam tomorrow at 9", "remind me to call mum after the exam")
    assert tasks(store)["Call mum after the exam"][0] == TOMORROW


def test_after_the_exam_in_bangla_letters_too(ask, store):
    talk(ask, "kal sokale amar exam", "exam er por ammu ke phone korte mone koriye dio")
    assert [x.day for x in store.tasks()] == [TOMORROW, TOMORROW]


def test_of_two_with_the_same_name_the_next_one_is_meant(ask, store):
    talk(ask, "remind me to take my medicine at 11", "remind me to take my medicine at 22:00", "I took my medicine")
    assert [x.time for x in store.tasks()] == [time(22)]


def test_a_correction_is_not_a_new_wording_to_learn(ask):
    talk(ask, "আচ্ছা কালকে সকালে বসকে ফাইলটা পাঠাতে মনে করিয়ে দিও", "না সকাল আটটায় দাও")
    assert not ask("কালকে আর কী কী আছে").choices


def test_thanks_ends_the_planning(ask):
    talk(ask, "let's plan tomorrow", "call the bank and buy fish", "what do I have tomorrow then")
    assert "welcome" in ask("sounds good, thanks buddy").text


def test_the_same_words_are_not_said_twice(ask):
    talk(ask, "my daughter's birthday is on 5 January", "no")
    assert ask("she is 7 years old and she likes drawing").text.count("I'll remember that") == 1


@pytest.mark.parametrize("said", ["what do I need first", "what do I need for it", "কী পরে যাব"])
def test_what_they_need_is_thought_about_together(ask, said):
    talk(ask, "I have been thinking about starting a small business")
    assert ask(said).chat


def test_the_number_of_the_car_is_not_the_number_of_the_phone(ask):
    talk(ask, "my car number is 1234", "my phone number is 01700000000")
    assert "1234" in ask("what is my car number").text and "01700000000" in ask("what is my phone number").text


# ---------------------------------------------------------------- a third round

@pytest.mark.parametrize("said, expected", [
    ("I promised my son I'd take him to the zoo tomorrow", {"Take my son to the zoo": (TOMORROW, None)}),
    ("don't let me sleep past 6 tomorrow", {"Wake up": (TOMORROW, time(6))}),
    ("school reopens on Thursday, so I need to buy new shoes for the kids", {"Buy new shoes for the kids": (THURSDAY, None)}),
    ("I should probably call my dad, it's been a while", {"Call my dad": (None, None)}),
    ("there's a leak in the kitchen, somebody needs to fix it", {"Leak in the kitchen": (None, None)}),
    ("we are going to Sylhet on Sunday", {"Go to Sylhet": (SUNDAY, None)}),
    ("বৃহস্পতিবার থেকে বাচ্চাদের স্কুল, জুতা কিনতে হবে", {"জুতা কেনা": (THURSDAY, None)}),
    ("brihospotibar e dawat ache", {"Dawat": (THURSDAY, None)})])
def test_the_task_in_what_they_tell(ask, store, said, expected):
    ask(said)
    assert tasks(store) == expected


@pytest.mark.parametrize("said, title", [("I ran out of rice", "Buy rice"), ("we are out of milk", "Buy milk"), ("there is no sugar left at home", "Buy sugar"), ("বাসায় চাল শেষ হয়ে গেছে", "চাল কেনা"), ("চাল নেই বাসায়", "চাল কেনা")])
def test_what_has_run_out_can_be_bought(ask, store, said, title):
    reply = ask(said)
    assert title in reply.text and len(reply.choices) == 2 and not store.tasks()
    ask("yes" if said.isascii() else "হ্যাঁ")
    assert list(tasks(store)) == [title]


def test_what_was_I_supposed_to_do(ask, store):
    store.add_task("Visit the bank", day=TODAY, time=time(15))
    assert "Visit the bank" in ask("what was I supposed to do this afternoon").text


def test_time_for_a_coffee(ask, store):
    store.add_task("Meeting", day=TODAY, time=time(16))
    assert "Meeting" in ask("do I have time for a coffee at 4").text


@pytest.mark.parametrize("said, answer", [
    ("tomorrow is Friday right", "Tuesday"), ("is today Sunday", "Monday"), ("thank you, that's all for now", "welcome"), ("I'm back", "welcome back"), ("I'm going out now", "take care"), ("ami ekhon baire jacchi", "সাবধানে"),
    ("why are you not answering me", "sorry"), ("তুমি কথা বলছো না কেন", "দুঃখিত")])
def test_fitting_answers(ask, store, said, answer):
    assert re.search(answer, ask(said).text, re.I) and not store.tasks()


@pytest.mark.parametrize("said", ["I can't go to the meeting today", "আমি আজকে মিটিংয়ে যেতে পারব না"])
def test_cannot_go(ask, store, said):
    store.add_task("Meeting" if said.isascii() else "মিটিং", day=TODAY, time=time(16))
    reply = ask(said)
    assert re.search("Which day|কোন দিনে", reply.text), reply.text
    ask("Thursday" if said.isascii() else "বৃহস্পতিবার")
    assert list(tasks(store).values()) == [(THURSDAY, time(16))]


def test_will_it_rain_is_no_task(ask, store):
    assert ask("kalke bristi hobe naki") and not store.tasks()


# ---------------------------------------------------------------- a fourth round: long talks, the way people speak

def test_knows_what_they_do(ask):
    talk(ask, "I'm an army officer and I work in Dhaka")
    assert "army officer" in ask("do you know what I do").text


def test_the_night_before(ask, store):
    talk(ask, "tomorrow I have a parade at 6 am", "can you remind me the night before to iron my uniform")
    assert tasks(store)["Iron my uniform"] == (TODAY, time(21))


def test_agreeing_and_a_plan(ask, store):
    talk(ask, "my friend did not pick up my call the whole day", "yeah you are right I will call him tomorrow", "at 7 in the evening")
    assert tasks(store) == {"Call my friend": (TOMORROW, time(19))}


@pytest.mark.parametrize("said, day", [("actually not Thursday make it Wednesday", TOMORROW + timedelta(1)), ("no not Thursday, Wednesday", TOMORROW + timedelta(1)), ("not Thursday but Sunday", SUNDAY), ("sorry I meant Sunday", SUNDAY), ("I mean Sunday not Thursday", SUNDAY)])
def test_not_that_day_but_another(ask, store, said, day):
    talk(ask, "add go to the bank on Thursday", said)
    assert tasks(store) == {"Go to the bank": (day, None)}


@pytest.mark.parametrize("said", ["and set the time at 4:30", "set the time to 4:30 pm", "make the time 4:30", "change the time to 4:30 pm", "the time is 4:30", "put it at 4:30"])
def test_set_the_time(ask, store, said):
    talk(ask, "add go to the bank on Thursday afternoon", said)
    assert tasks(store) == {"Go to the bank": (THURSDAY, time(16, 30))}


@pytest.mark.parametrize("said", ["did you add it", "have you added it", "is it added", "did you save it", "did you note that down", "is it on my list"])
def test_did_you_add_it(ask, store, said):
    ask("add go to the bank on Thursday")
    assert re.match("Yes.*Go to the bank.*Thursday", ask(said).text) and len(store.tasks()) == 1


def test_did_you_add_it_when_nothing_was_added(ask, store):
    assert "Google" not in ask("did you add it").text


def test_a_daily_look_at_the_tasks(ask, store):
    ask("so basically what I need is that every morning at 7 you tell me what my tasks are for the day")
    assert store.get("morning") is True and store.get("day_only_time") == "07:00" and store.tasks() == []


def test_a_long_bangla_talk(ask, store):
    talk(ask, "বোল্ট আমার একটা কাজ আছে কালকে সকাল দশটায় অফিসে মিটিং তারপর দুপুরে মায়ের জন্য ওষুধ কিনতে হবে")
    assert tasks(store) == {"অফিসে মিটিং": (TOMORROW, time(10)), "মায়ের জন্য ওষুধ কেনা": (TOMORROW, time(13))}
    ask("মিটিংটা এগারোটায় করে দাও")
    assert tasks(store)["অফিসে মিটিং"] == (TOMORROW, time(11))


def test_a_clock_time_stays_in_the_same_half_of_the_day(ask, store):
    talk(ask, "add meeting tomorrow at 10 am", "move the meeting to 11")
    assert tasks(store) == {"Meeting": (TOMORROW, time(11))}
    talk(ask, "add dinner tomorrow at 8 pm", "move the dinner to 9")
    assert tasks(store)["Dinner"] == (TOMORROW, time(21))


def test_a_new_bangla_project_and_its_steps(ask, store):
    talk(ask, "একটা নতুন প্রজেক্ট খোলো নাম দাও বিয়ের আয়োজন", "সেখানে হল বুক করা আর কার্ড ছাপানো যোগ করো")
    project, = store.projects()
    assert project.name == "বিয়ের আয়োজন" and {(x.title, x.project_id) for x in store.tasks()} == {("হল বুক করা", project.id), ("কার্ড ছাপানো", project.id)}


def test_leaving_it_only_takes_back_what_was_done_just_now(ask, store):
    talk(ask, "add go to the bank on Thursday", "I had tea with my uncle", "no leave it")
    assert tasks(store) == {"Go to the bank": (THURSDAY, None)}


def test_an_evening_look_at_what_was_done(ask, store):
    talk(ask, "every morning at 7 tell me my tasks", "and at night at 10 ask me what I finished")
    assert {(x.title, x.time, bool(x.repeat)) for x in store.tasks()} == {("Look at what I finished", time(22), True)}
    assert store.get("day_only_time") == "07:00"


@pytest.mark.parametrize("said, title", [("add look for a night guard", "Look for a night guard"), ("add look after the baby every night", "Look after the baby"), ("I have to look at the night duty list", "Look at the night duty list")])
def test_looking_for_something_is_not_the_background(ask, store, said, title):
    ask(said)
    assert [x.title for x in store.tasks()] == [title]


def test_a_question_about_the_world_is_no_opinion(ask):
    assert "Google" in ask("why do people dream").text


def test_how_to_start_after_talking_about_a_plan(ask):
    talk(ask, "I have been thinking about starting a small business")
    assert "Nothing today" not in ask("how do I start").text


@pytest.mark.parametrize("said, at", [("make it 6", time(18)), ("actually make it 6", time(18)), ("no 6", time(18)), ("sorry 6", time(18)), ("no, make that 6 30", time(18, 30)), ("actually 6:30", time(18, 30)),
                                      ("make it six", time(18)), ("no not 5, 6", time(18)), ("I meant 6", time(18)), ("wait, make it 4", time(16)), ("no at 6 please", time(18)), ("make it 6 instead", time(18))])
def test_a_bare_number_changes_the_time_it_has(ask, store, said, at):
    talk(ask, "remind me to call my mother tomorrow at 5", said)
    assert tasks(store) == {"Call my mother": (date(2026, 12, 29), at)}


def test_a_bare_number_is_no_time_when_there_was_none(ask, store):
    talk(ask, "add buy eggs", "make it 6")
    assert [x.time for x in store.tasks()] == [None]


@pytest.mark.parametrize("said", ["no one", "no the", "well a", "oh no 50", "6 tasks"])
def test_words_that_only_look_like_a_time(ask, store, said):
    talk(ask, "remind me to call my mother tomorrow at 5", said)
    assert tasks(store)["Call my mother"] == (date(2026, 12, 29), time(17))


@pytest.mark.parametrize("said, at", [("make it eleven", time(11)), ("make it one", time(13)), ("no, eight thirty", time(20, 30)), ("actually make it half past 6", time(18, 30))])
def test_a_time_in_words(ask, store, said, at):
    talk(ask, "remind me to call my mother tomorrow at 5", said)
    assert tasks(store)["Call my mother"][1] == at


@pytest.mark.parametrize("said", ["yes 6 would be better", "6 is better", "hmm maybe 6", "please make that 6 pm not 5", "an hour later please", "one hour later", "make it an hour later", "not at 5, at 6"])
def test_more_ways_to_ask_for_another_time(ask, store, said):
    talk(ask, "remind me to call my mother tomorrow at 5", said)
    assert tasks(store) == {"Call my mother": (date(2026, 12, 29), time(18))}


def test_a_bit_earlier_after_a_task(ask, store):
    talk(ask, "remind me to call my mother tomorrow at 5", "half an hour earlier please")
    assert tasks(store) == {"Call my mother": (date(2026, 12, 29), time(16, 30))}


def test_adding_it_for_a_day_means_what_they_spoke_about(ask, store):
    talk(ask, "I need to buy a gift for my wife", "she likes books", "okay add it for Saturday", "make it Sunday instead")
    assert tasks(store) == {"Buy a gift for my wife": (date(2027, 1, 3), None)}


def test_it_is_the_car_they_spoke_about(ask, store):
    talk(ask, "my car is making a strange noise", "I should take it to the garage")
    assert tasks(store) == {"Take the car to the garage": (None, None)}


@pytest.mark.parametrize("said, at", [("tomorrow after work", time(18)), ("tomorrow after lunch", time(14)), ("tomorrow after dinner", time(21)), ("after work tomorrow", time(18)), ("tomorrow before bed", time(22))])
def test_when_may_be_a_part_of_their_day(ask, store, said, at):
    talk(ask, "I need to wash the car", said)
    assert tasks(store) == {"Wash the car": (date(2026, 12, 29), at)}


def test_after_work_can_be_corrected_too(ask, store):
    talk(ask, "I need to wash the car", "tomorrow after work", "no 7 is better")
    assert tasks(store) == {"Wash the car": (date(2026, 12, 29), time(19))}


def test_there_is_never_a_task_called_it(ask, store):
    assert "What should I call it?" in ask("add it for Saturday").text and store.tasks() == []
    ask("buy milk")
    assert [(x.title, x.day.day) for x in store.tasks()] == [("Buy milk", 2)]


@pytest.mark.parametrize("said, at", [("কাল অফিসের পরে", time(18)), ("কাল ঘুমানোর আগে", time(22)), ("কাল দুপুরের খাবারের পর", time(14))])
def test_a_part_of_their_day_in_bangla(ask, store, said, at):
    talk(ask, "গাড়িটা ধুতে হবে", said)
    assert [(x.day, x.time) for x in store.tasks()] == [(date(2026, 12, 29), at)]


def test_adding_it_in_bangla(ask, store):
    talk(ask, "বউয়ের জন্য উপহার কিনতে হবে", "আচ্ছা এটা শনিবারের জন্য যোগ করো")
    assert [x.day for x in store.tasks()] == [date(2027, 1, 2)]


def test_after_something_else_is_still_part_of_the_task(ask, store):
    ask("remind me to call Rahim after the meeting tomorrow")
    assert [x.title for x in store.tasks()] == ["Call Rahim after the meeting"]


# ---------------------------------------------------------------- one long talk about a day and a wedding

def test_first_this_then_that(ask, store):
    talk(ask, "first I have to send the report to my boss by tomorrow evening", "then I must pick up my son from school at 3")
    assert {x.title for x in store.tasks()} == {"Send the report to my boss", "Pick up my son from school"}


def test_too_much_to_do(ask, store):
    assert "one by one" in ask("I have too many things to do").text
    ask("add buy milk")
    assert "Buy milk" in ask("I have so much to do").text


@pytest.mark.parametrize("said, at", [("buy vegetables after work", time(18)), ("I have to buy vegetables after work", time(18)), ("after dinner I have to buy vegetables", time(21)), ("remind me to buy vegetables before work", time(8))])
def test_a_part_of_their_day_in_a_new_task(ask, store, said, at):
    ask(said)
    assert [(x.title, x.time) for x in store.tasks()] == [("Buy vegetables", at)]


@pytest.mark.parametrize("said", ["did you save all of that", "did you get all that", "did you write that down", "have you saved everything", "did you note it"])
def test_was_it_all_saved(ask, store, said):
    talk(ask, "add buy milk", "and call the bank tomorrow")
    words = ask(said).text
    assert "Google" not in words and "Call the bank" in words


@pytest.mark.parametrize("said", ["and the vegetables, make that a daily thing", "make it daily", "make it a daily thing", "make that every day", "the vegetables should be every day", "do that every day"])
def test_make_it_a_daily_thing(ask, store, said):
    talk(ask, "add buy vegetables tomorrow at 6 pm", said)
    x, = store.tasks()
    assert (x.title, x.time) == ("Buy vegetables", time(18)) and x.repeat and x.repeat.unit == "day", x


@pytest.mark.parametrize("said, name", [("let's make a new project for my brother's wedding", "My brother's wedding"), ("let us start a project for the new house", "New house"), ("I want to make a project for my shop", "My shop"),
                                        ("can we start a new project about learning guitar", "Learning guitar"), ("I am starting a project for the office party", "Office party")])
def test_a_project_for_something(ask, store, said, name):
    ask(said)
    assert [p.name.casefold().removeprefix("the ") for p in store.projects()] == [name.casefold()]


def test_a_wedding_from_beginning_to_end(ask, store):
    talk(ask, "let's make a new project for my brother's wedding", "for the wedding I need a hall, a cook and flowers")
    project, = store.projects()
    assert {(x.title, x.project_id) for x in store.tasks()} == {("Hall", project.id), ("Cook", project.id), ("Flowers", project.id)}
    words = ask("what is still open for the wedding").text
    assert "Hall" in words and "Flowers" in words
    ask("rename the flowers to order flowers")
    assert "Order flowers" in {x.title for x in store.tasks()}
    assert "wedding" in ask("which project am I working on").text


def test_which_project_without_one(ask):
    assert "project" in ask("which project am I working on").text


@pytest.mark.parametrize("said, title", [("the hall should be booked by january 10", "Book the hall"), ("the car needs to be washed tomorrow", "Wash the car"), ("the rent must be paid on Friday", "Pay the rent"), ("the report has to be sent by Thursday", "Send the report")])
def test_what_must_be_done_to_something(ask, store, said, title):
    ask(said)
    assert [x.title for x in store.tasks()] == [title] and store.tasks()[0].day


@pytest.mark.parametrize("said", ["okay that is all for now", "that is all for today", "ok that's it for now", "that will be all"])
def test_the_end_of_a_talk(ask, said):
    talk(ask, "add buy milk")
    assert "?" not in ask(said).text


def test_another_time_in_bangla_keeps_the_day(ask, store):
    talk(ask, "কালকে সকালে ব্যাংকে যেতে হবে", "না বিকেলে দাও")
    x, = store.tasks()
    assert x.day == date(2026, 12, 29) and 15 <= x.time.hour <= 17


def test_a_bangla_project_has_its_plain_name(ask, store):
    assert "“অফিস”" in ask("অফিসের প্রজেক্টে রিপোর্ট লেখা যোগ করো").text or "অফিস নামে" in ask("অফিসের প্রজেক্টে রিপোর্ট লেখা যোগ করো").text


def test_what_must_be_done_to_a_step_that_is_there(ask, store):
    talk(ask, "make a new project for the wedding", "for the wedding I need a hall and a cook", "the hall should be booked by january 10")
    assert tasks(store) == {"Hall": (date(2027, 1, 10), None), "Cook": (None, None)} and all(x.project_id for x in store.tasks())


def test_all_of_it_was_saved(ask, store):
    talk(ask, "add buy milk", "and call the bank tomorrow", "then wash the car")
    words = ask("did you save all of that").text
    assert words.startswith("Yes") and all(x in words for x in ("Buy milk", "Call the bank", "Wash the car"))
    talk(ask, "clear all my tasks", "yes")


@pytest.mark.parametrize("said", ["what is left there", "what is still open there", "what else is in it", "what is left in it"])
def test_what_is_left_there(ask, store, said):
    talk(ask, "add buy milk", "start a project called house painting", "add buy paint and find a painter to it", "the paint is done")
    words = ask(said).text
    assert "Find a painter" in words and "milk" not in words.lower()


def test_washing_the_car_is_not_the_garage(ask, store):
    talk(ask, "take the car to the garage on Friday", "the car needs to be washed tomorrow", "send the report to my boss tomorrow", "the report must be sent by Thursday")
    assert {k: v[0] for k, v in tasks(store).items()} == {"Take the car to the garage": date(2027, 1, 1), "Wash the car": date(2026, 12, 29), "Send the report to my boss": THURSDAY}


# ---------------------------------------------------------------- a talk about family and health

@pytest.mark.parametrize("said", ["my mother is sick", "my son is ill", "my father is in the hospital", "my wife is not feeling well", "my daughter has a fever"])
def test_somebody_is_ill(ask, store, said):
    words = ask(said).text
    assert ("sorry" in words or "hope" in words) and store.tasks() == []


@pytest.mark.parametrize("said, title", [("take medicine at 8 in the morning and 8 at night", "Take medicine"), ("remind me every day to give my mother her medicine at 8 am and 8 pm", "Give my mother her medicine"), ("take my pills at 8 am and at 8 pm", "Take my pills")])
def test_twice_on_a_day(ask, store, said, title):
    ask(said)
    assert sorted((x.title, x.time) for x in store.tasks()) == [(title, time(8)), (title, time(20))]


def test_three_times_a_day(ask, store):
    ask("remind me to take my tablets every day at 7 am, 2 pm and 9 pm")
    assert sorted(x.time for x in store.tasks()) == [time(7), time(14), time(21)] and all(x.repeat for x in store.tasks()) and {x.title for x in store.tasks()} == {"Take my tablets"}


def test_her_medicine(ask, store):
    talk(ask, "my mother is sick", "she has to take her medicine at 8 in the morning and 8 at night")
    assert sorted((x.title, x.time, bool(x.repeat)) for x in store.tasks()) == [("Give my mother her medicine", time(8), True), ("Give my mother her medicine", time(20), True)]
    assert "medicine" in ask("remind me of that").text and len(store.tasks()) == 2
    assert "medicine" in ask("which tasks are for my mother").text and len(store.tasks()) == 2


@pytest.mark.parametrize("said", ["not on fridays", "I can't walk on fridays", "but not on Friday", "except fridays", "skip fridays", "every day except friday"])
def test_every_day_but_one(ask, store, said):
    talk(ask, "remind me to walk every morning at 6", said)
    x, = store.tasks()
    assert x.time == time(6) and sorted(x.repeat.days) == [0, 1, 2, 3, 5, 6], x


@pytest.mark.parametrize("said", ["no sorry keep it", "no keep it", "no please don't", "no wait, leave it", "no I need it"])
def test_no_to_deleting(ask, store, said):
    talk(ask, "add walk every morning at 6", "delete the walk")
    assert "kept" in ask(said).text and [x.title for x in store.tasks()] == ["Walk"]


@pytest.mark.parametrize("said", ["put it in my list", "add it to my list", "add that as a task", "write it down", "note that down"])
def test_what_they_think_of_can_go_on_the_list(ask, store, said):
    talk(ask, "I am thinking of buying a new phone", "what do you think", said)
    assert [x.title for x in store.tasks()] == ["Buy a new phone"]


def test_a_question_about_the_world_is_not_another_word_for_a_command(ask, store):
    talk(ask, "add buy milk", "what if he does not answer")
    assert "Is that what you mean" not in ask("how many tasks do I have now").text


def test_remind_me_of_that_is_only_about_that(ask, store):
    talk(ask, "add buy milk", "call the bank tomorrow at 9")
    words = ask("remind me of that").text
    assert "Call the bank" in words and "milk" not in words


@pytest.mark.parametrize("said, title, repeats", [
    ("ওনাকে সকাল ৮টায় আর রাত ৮টায় ওষুধ দিতে হবে", "ওনাকে ওষুধ দেওয়া", True),
    ("প্রতিদিন সকাল ৮টায় আর রাত ৮টায় ওষুধ খাওয়ার কথা মনে করিয়ে দিও", "ওষুধ খাওয়া", True),
    ("সকাল ৮টা আর রাত ৮টায় ওষুধ খেতে হবে", "ওষুধ খাওয়া", True),
    ("সকাল আটটায় এবং রাত আটটায় ওষুধ খেতে হবে", "ওষুধ খাওয়া", True),
    ("protidin shokal 8 tay ar rat 8 tay oshudh khete hobe", "Oshudh khawa", True),
    ("কালকে সকাল ৮টায় আর রাত ৮টায় গাছে পানি দিতে হবে", "গাছে পানি দেওয়া", False)])
def test_twice_on_a_day_in_bangla(ask, store, said, title, repeats):
    ask(said)
    assert sorted((plain(x.title), x.time, bool(x.repeat)) for x in store.tasks()) == [(plain(title), time(8), repeats), (plain(title), time(20), repeats)]


@pytest.mark.parametrize("said", ["ওইটা পরশু করো", "oita porshu koro", "ঐটা পরশু দাও", "এইটা পরশু করো", "eita porshu dao", "না ওইটা পরশু হবে"])
def test_that_one_in_bangla(ask, store, said):
    talk(ask, "কালকে ব্যাংকে যেতে হবে ১১টায়", said)
    x, = store.tasks()
    assert (x.day, x.time) == (date(2026, 12, 30), time(11))


def test_two_things_at_two_times_in_bangla_stay_two_things(ask, store):
    ask("সকাল ৮টায় ওষুধ খেতে হবে আর রাত ৯টায় মাকে ফোন করতে হবে")
    assert sorted((plain(x.title), x.time) for x in store.tasks()) == [(plain("ওষুধ খাওয়া"), time(8)), (plain("মাকে ফোন করা"), time(21))]
