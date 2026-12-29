"""What people say about themselves is kept, and they can ask for it at any time, without internet."""

from datetime import date, time

import pytest

from taskmanager.assistant import Assistant
from taskmanager.facts import to_you


@pytest.fixture
def helper(store, now):
    store.add_task("Call the bank", day=date(2026, 12, 28), time=time(15), now=now)
    return Assistant(store, clock=lambda: now)


@pytest.fixture
def ask(helper):
    def say(*lines):
        for line in lines:
            reply = helper.hear(line)
        return reply.text
    return say


@pytest.mark.parametrize("said, name", [
    ("my name is Fahim", "Fahim"), ("hello my name is Fahim", "Fahim"), ("hi, I'm Fahim", "Fahim"), ("I am Fahim", "Fahim"), ("this is Fahim", "Fahim"),
    ("my name's Fahim Al Azad", "Fahim Al Azad"), ("my name is Lt Md Fahim Al Azad", "Lt Md Fahim Al Azad"), ("you can call me Sami", "Sami"),
    ("please call me Sami", "Sami"), ("everyone calls me Sami", "Sami"), ("remember my name is Fahim", "Fahim"), ("remember that my name is fahim", "Fahim"),
    ("I told you my name is Fahim", "Fahim"), ("no my name is Fahim", "Fahim"), ("it's Fahim here", "Fahim"), ("Fahim is my name", "Fahim"),
    ("my full name is Fahim Al Azad", "Fahim Al Azad"), ("change my name to Sami", "Sami"),
    ("আমার নাম ফাহিম", "ফাহিম"), ("হ্যালো আমার নাম ফাহিম", "ফাহিম"), ("আমার নাম হচ্ছে ফাহিম আল আজাদ", "ফাহিম আল আজাদ"), ("আমার নাম লেফটেন্যান্ট মোঃ ফাহিম আল আজাদ", "লেফটেন্যান্ট মোঃ ফাহিম আল আজাদ"),
    ("আমাকে সামি বলে ডাকো", "সামি"), ("amar nam Fahim", "Fahim"), ("amar naam Fahim", "Fahim"), ("hello amar nam holo Fahim", "Fahim"),
])
def test_keeps_the_name(ask, store, said, name):
    answer = ask(said)
    assert store.get("call_me") == name and name in answer, answer
    assert len(store.tasks()) == 1


@pytest.mark.parametrize("question", ["what is my name", "what's my name?", "do you know my name", "do you remember my name", "who am I", "tell me my name", "say my name", "can you tell me what my name is",
                                      "আমার নাম কী", "আমার নাম কি মনে আছে", "আমার নাম বলো", "তুমি কি আমার নাম জানো", "amar nam ki", "amar nam bolo", "tumi ki amar nam jano"])
def test_says_the_name(ask, question):
    ask("my name is Fahim")
    assert "Fahim" in ask(question)


def test_asks_for_the_name_when_it_is_not_known_and_keeps_the_answer(ask, store):
    assert ask("what is my name").endswith("What is your name?")
    ask("Fahim")
    assert store.get("call_me") == "Fahim"
    store.set("call_me", "")
    ask("আমার নাম কী", "ফাহিম")
    assert store.get("call_me") == "ফাহিম"


def test_is_not_sure_about_a_name_in_small_letters(helper, store):
    reply = helper.hear("i am fahim")
    assert reply.text == "Is Fahim your name?" and reply.choices == ("Yes", "No")
    helper.hear("yes")
    assert store.get("call_me") == "Fahim"


@pytest.mark.parametrize("said", ["I am tired", "I am busy", "I'm home", "I am hungry", "I am late", "this is great", "this is important", "I am here", "I am going to the market", "I'm ready", "I am Bangladeshi", "I am Muslim",
                                  "call me later", "call me a taxi", "my name is not important", "আমি ক্লান্ত", "আমি বাসায়", "আমি ভালো", "ami busy", "I'm so happy", "I am back", "I am not Fahim"])
def test_not_everything_is_a_name(helper, store, said):
    reply = helper.hear(said)
    assert store.get("call_me") == "" and "your name?" not in reply.text, reply.text


@pytest.mark.parametrize("said, question, answer", [
    ("I live in Dhaka", "where do I live", "You live in Dhaka."),
    ("I'm living in Mirpur with my parents", "do you know where I live?", "You are living in Mirpur with your parents."),
    ("my home is in Khulna", "where is my home", "Your home is in Khulna."),
    ("I am from Rajshahi", "where am I from", "You are from Rajshahi."),
    ("my wife's name is Rina", "what is my wife's name", "Your wife's name is Rina."),
    ("my wife name is Rina", "what's my wife name", "Your wife's name is Rina."),
    ("my wife is Rina", "who is my wife", "Your wife's name is Rina."),
    ("my wife's name is Rina", "who is Rina", "Your wife's name is Rina."),
    ("my boss is called Karim", "do you remember my boss's name", "Your boss's name is Karim."),
    ("I have a son named Arif", "what is my son's name", "You have a son named Arif."),
    ("I have two daughters", "how many daughters do I have", "You have two daughters."),
    ("I am an army officer", "what do I do", "You are an army officer."),
    ("I'm a teacher", "what is my job", "You are a teacher."),
    ("I work at the army headquarters", "where do I work", "You work at the army headquarters."),
    ("I am 29 years old", "how old am I", "You are 29 years old."),
    ("I'm 29", "what is my age", "You are 29."),
    ("I like tea in the morning", "what do I like", "You like tea in the morning."),
    ("I love football", "do I like football", "You love football."),
    ("I don't like coffee", "what don't I like", "You do not like coffee."),
    ("my favourite colour is blue", "what is my favourite colour", "Your favourite colour is blue."),
    ("my favorite food is biryani", "what's my favorite food?", "Your favorite food is biryani."),
    ("my blood group is O positive", "what is my blood group", "Your blood group is O positive."),
    ("my car number is Dhaka Metro 1234", "tell me my car number", "Your car number is Dhaka Metro 1234."),
    ("I am allergic to prawns", "what am I allergic to", "You are allergic to prawns."),
    ("I am married", "am I married", "You are married."),
    ("I put the car key in the drawer", "where is the car key", "You put the car key in the drawer."),
    ("remember that the wifi password is mango77", "what is the wifi password", "The wifi password is mango77."),
    ("remember I parked on level 3", "where did I park", "You parked on level 3."),
    ("আমি ঢাকায় থাকি", "আমি কোথায় থাকি", "আপনি ঢাকায় থাকেন।"),
    ("আমার বাসা মিরপুরে", "আমার বাসা কোথায়", "আপনার বাসা মিরপুরে।"),
    ("আমার বউয়ের নাম রিনা", "আমার বউয়ের নাম কী", "আপনার বউয়ের নাম রিনা।"),
    ("আমার স্ত্রীর নাম রিনা", "আমার বউয়ের নাম কি", "আপনার স্ত্রীর নাম রিনা।"),
    ("আমার বউয়ের নাম রিনা", "রিনা কে", "আপনার বউয়ের নাম রিনা।"),
    ("আমি একজন আর্মি অফিসার", "আমি কী করি", "আপনি একজন আর্মি অফিসার।"),
    ("আমি আর্মিতে চাকরি করি", "আমি কোথায় চাকরি করি", "আপনি আর্মিতে চাকরি করেন।"),
    ("আমার বয়স ২৯", "আমার বয়স কত", "আপনার বয়স ২৯।"),
    ("আমি চা পছন্দ করি", "আমি কী পছন্দ করি", "আপনি চা পছন্দ করেন।"),
    ("আমার ফুটবল ভালো লাগে", "আমার কী ভালো লাগে", "আপনার ফুটবল ভালো লাগে।"),
    ("আমার প্রিয় রং নীল", "আমার প্রিয় রং কী", "আপনার প্রিয় রং নীল।"),
    ("আমার দুইটা মেয়ে আছে", "আমার কয়টা মেয়ে", "আপনার দুইটা মেয়ে আছে।"),
    ("মনে রেখো গাড়ির চাবি ড্রয়ারে আছে", "গাড়ির চাবি কোথায়", "গাড়ির চাবি ড্রয়ারে আছে।"),
    ("ami Dhakay thaki", "ami kothay thaki", "আপনি Dhakay থাকেন।"),
    ("amar bou er nam Rina", "amar bou er nam ki", "আপনার বউয়ের নাম Rina।"),
])
def test_remembers_and_answers(ask, store, said, question, answer):
    told = ask(said)
    assert answer in told and len(store.tasks()) == 1, told
    assert ask(question) == answer
    assert len(store.tasks()) == 1


def test_a_new_answer_takes_the_place_of_the_old_one(ask, store):
    ask("I live in Dhaka", "now I live in Khulna")
    assert ask("where do I live") == "You live in Khulna." and len(store.told()) == 1
    ask("my wife's name is Rina", "my wife's name is Rima")
    assert ask("what is my wife's name") == "Your wife's name is Rima."


def test_can_like_more_than_one_thing(ask):
    ask("I like tea", "I love football", "I don't like coffee")
    assert ask("what do I like") == "You like tea. You love football."


def test_answers_in_the_other_language_with_their_own_words(ask):
    ask("my wife's name is Rina", "আমি ঢাকায় থাকি")
    assert "Rina" in ask("আমার বউয়ের নাম কী")
    assert "ঢাকায়" in ask("where do I live")


def test_asks_when_it_does_not_know_and_keeps_the_answer(ask, store):
    assert ask("what is my wife's name") == "You haven't told me yet. What is your wife's name?"
    assert ask("Rina") == "I'll remember that. Your wife's name is Rina."
    assert ask("what is my wife's name") == "Your wife's name is Rina."
    assert ask("where do I live") == "You haven't told me yet. Where do you live?"
    assert ask("in Dhaka") == "I'll remember that. You live in Dhaka."
    assert ask("আমার বয়স কত").endswith("আপনার বয়স কত?")
    ask("২৯")
    assert ask("আমার বয়স কত") == "আপনার বয়স ২৯।"


def test_never_mind_when_they_do_not_want_to_say(ask, store):
    ask("what is my wife's name", "no")
    assert not store.told()
    ask("where do I live", "what do I have today")
    assert not store.told()


def test_a_command_after_our_question_is_still_a_command(ask, store):
    ask("what is my wife's name", "add buy milk")
    assert not store.told() and len(store.tasks()) == 2


@pytest.mark.parametrize("said", ["what do you know about me", "tell me about myself", "what have you learned about me", "আমার সম্পর্কে কী জানো", "tumi amar somporke ki jano"])
def test_says_what_it_knows(ask, said):
    ask("my name is Fahim", "I live in Dhaka", "I like tea")
    answer = ask(said)
    assert "Fahim" in answer and "Dhaka" in answer and "tea" in answer


@pytest.mark.parametrize("said, question", [("forget where I live", "where do I live"), ("forget that I live in Dhaka", "where do I live"), ("forget my wife's name", "what is my wife's name"),
                                            ("forget everything about me", "where do I live")])
def test_forgets_when_told_to(ask, store, said, question):
    ask("I live in Dhaka", "my wife's name is Rina", said, "yes")
    assert ask(question).startswith("You haven't told me yet.")


def test_what_was_told_is_shown_with_what_was_learned(ask, helper):
    ask("I live in Dhaka")
    fact = next(f for f in helper.memory.facts() if "Dhaka" in f.text)
    assert fact.text == "You live in Dhaka."
    fact.forget()
    assert not [f for f in helper.memory.facts() if "Dhaka" in f.text]


def test_two_things_in_one_breath(ask, store):
    answer = ask("my name is Fahim and I live in Dhaka")
    assert store.get("call_me") == "Fahim" and ask("where do I live") == "You live in Dhaka.", answer
    ask("I like tea and football")
    assert "tea and football" in ask("what do I like")


def test_a_birthday_is_kept_and_can_be_reminded_every_year(ask, store):
    answer = ask("my wife's birthday is 5 March")
    assert answer == "I'll remember that. Your wife's birthday is 5 March. Should I remind you every year?" and len(store.tasks()) == 1
    ask("yes")
    task = store.tasks()[-1]
    assert (task.title, task.day, str(task.repeat)) == ("My wife's birthday", date(2027, 3, 5), "1 year")
    assert ask("when is my wife's birthday") == "Your wife's birthday is 5 March."
    ask("আমার জন্মদিন ১০ জানুয়ারি", "না")
    assert ask("আমার জন্মদিন কবে") == "আপনার জন্মদিন ১০ জানুয়ারি।" and len(store.tasks()) == 2


@pytest.mark.parametrize("said, tasks", [
    ("I have a meeting tomorrow at 5", 2), ("I like to call mum tomorrow at 5", 2), ("my report is due on Friday", 2), ("I have to buy a gift for my wife", 2), ("remember to call my son tomorrow", 2),
    ("don't forget that I have to pay the rent tomorrow", 2), ("my son has a football match on Friday at 4", 2), ("I live in fear", 1), ("my boss is late", 1), ("my phone is broken", 1),
    ("I like it", 1), ("I love you", 1), ("I am in a meeting", 1), ("I am a bit tired", 1), ("I have two tasks", 1), ("কাল আমার ছেলের পরীক্ষা", 2), ("আমার আজকে মন খারাপ", 1), ("আমি তোমাকে ভালোবাসি", 1)])
def test_tasks_and_moods_are_not_facts(ask, store, said, tasks):
    answer = ask(said)
    assert not store.told() and len(store.tasks()) == tasks, answer


@pytest.mark.parametrize("question", ["what do I have today", "where is my meeting", "what should I do now", "who should I call", "when is my call with the bank", "আজ আমার কী কাজ আছে"])
def test_questions_about_tasks_stay_that(ask, question):
    ask("I live in Dhaka", "I like tea")
    assert "Dhaka" not in ask(question) and "tea" not in ask(question) and "told me" not in ask(question)


@pytest.mark.parametrize("mine, yours", [
    ("I am at my best when I sleep", "You are at your best when you sleep."), ("my wife loves me", "Your wife loves you."), ("the blue bag is mine", "The blue bag is yours."), ("I was born in 1997", "You were born in 1997."),
    ("আমি ভাত খাই", "আপনি ভাত খান।"), ("আমি গান গাই না", "আপনি গান গান না।"), ("আমার ছেলে আমাকে ভালোবাসে", "আপনার ছেলে আপনাকে ভালোবাসে।"), ("আমি চা খেতে ভালোবাসি", "আপনি চা খেতে ভালোবাসেন।")])
def test_turns_i_into_you(mine, yours):
    assert to_you(mine) == yours


def test_the_store_keeps_it_after_a_restart(store, tmp_path, ask):
    from taskmanager.store import Store
    ask("I live in Dhaka")
    again = Store(tmp_path / "test.db")
    assert [words for _, words in again.told()] == ["I live in Dhaka"]
    again.close()


@pytest.mark.parametrize("said, question, answer", [
    ("my name is Fahim", "do you know who I am", "Your name is Fahim."), ("my name is Fahim", "you forgot my name", "Your name is Fahim."), ("my name is Fahim", "তুমি কি আমাকে চেনো", "আপনার নাম Fahim।"),
    ("my name is Fahim", "ami ke", "আপনার নাম Fahim।"),
    ("my favourite team is Argentina", "which team do I like", "Your favourite team is Argentina."),
    ("I usually wake up at 5", "when do I wake up", "You usually wake up at 5."),
    ("remember I lent 500 taka to Rahim", "what did I lend to Rahim", "You lent 500 taka to Rahim."),
    ("my mother lives in Rajshahi", "where does my mother live", "Your mother lives in Rajshahi."),
    ("I live in Dhaka", "what did I tell you", "You live in Dhaka."),
    ("আমার মা রাজশাহীতে থাকে", "আমার মা কোথায় থাকে", "আপনার মা রাজশাহীতে থাকে।"),
    ("আমার ছেলে ক্লাস টুতে পড়ে", "আমার ছেলে কীসে পড়ে", "আপনার ছেলে ক্লাস টুতে পড়ে।"),
    ("আমার বউ একজন ডাক্তার", "আমার বউ কী করে", "আপনার বউ একজন ডাক্তার।"),
    ("ami armyte kaj kori", "ami kothay kaj kori", "আপনি armyte কাজ করেন।"),
    ("amar boss er nam Karim", "amar boss ke", "আপনার bossের নাম Karim।")])
def test_other_ways_to_say_it(ask, store, said, question, answer):
    told = ask(said)
    assert len(store.tasks()) == 1, told
    assert ask(question) == answer


def test_a_name_with_a_greeting_beside_it(ask, store):
    answer = ask("hello I am Fahim, how are you")
    assert store.get("call_me") == "Fahim" and "Nice to meet you, Fahim" in answer and "I'm well" in answer


def test_asks_where_the_family_lives(ask):
    assert ask("where does my mother live") == "You haven't told me yet. Where does your mother live?"
    assert ask("Rajshahi") == "I'll remember that. Your mother lives in Rajshahi."


@pytest.mark.parametrize("lines, answer", [
    (("my wife cooked rice", "her name is Rina", "what is my wife's name"), "Your wife's name is Rina."),
    (("my son has an exam next month", "he is 9 years old", "how old is my son"), "Your son is 9 years old."),
    (("my wife's name is Rina", "what is her name"), "Your wife's name is Rina."),
    (("my sister called me", "his name is Karim", "what is my sister's name"), "You haven't told me yet. What is your sister's name?"),
    (("my friend is ill", "his name is Karim", "what is my friend's name"), "Your friend's name is Karim."),
    (("আমার বউ রান্না করেছে", "তার নাম রিনা", "আমার বউয়ের নাম কী"), "আপনার বউয়ের নাম রিনা।"),
])
def test_knows_who_is_meant_by_her_and_his(ask, lines, answer):
    assert ask(*lines) == answer


@pytest.mark.parametrize("line, answer, question, later", [
    ("today is my birthday", "Happy birthday! I'll remember that. Your birthday is December 28.", "when is my birthday", "Your birthday is December 28."),
    ("it is my wife's birthday tomorrow", "I'll remember that. Your wife's birthday is December 29.", "when is my wife's birthday", "Your wife's birthday is December 29."),
    ("আজ আমার জন্মদিন", "শুভ জন্মদিন! মনে রাখব। আপনার জন্মদিন ২৮ ডিসেম্বর।", "আমার জন্মদিন কবে", "আপনার জন্মদিন ২৮ ডিসেম্বর।"),
])
def test_a_birthday_that_is_today(ask, store, line, answer, question, later):
    assert ask(line).startswith(answer) and len(store.tasks()) == 1
    ask("no" if line.isascii() else "না")
    assert ask(question) == later


@pytest.mark.parametrize("told, asked, answer", [
    (["I have a son", "his name is Rafi"], "what is my son's name", "Rafi"),
    (["I have a little sister", "her name is Mim"], "what is my little sister's name", "Mim"),
    (["I have two sons", "their names are Rafi and Sami"], "what are my sons' names", "Rafi and Sami"),
    (["I have two sons", "their names are Rafi and Sami"], "what are my sons called", "Rafi and Sami"),
    (["my sons are Rafi and Sami"], "what are the names of my sons", "Rafi and Sami"),
    (["my children are called Rafi, Sami and Mim"], "what are my children's names", "Rafi, Sami and Mim"),
    (["my daughters names are Mim and Rina"], "what are my daughters' names", "Mim and Rina"),
    (["I have two sons, Rafi and Sami"], "what are my sons' names", "Rafi and Sami"),
    (["I have a son named Arif"], "what is my son's name", "Arif"),
    (["আমার একটা ছেলে আছে", "তার নাম রাফি"], "আমার ছেলের নাম কী", "রাফি"),
    (["আমার দুই ছেলে", "তাদের নাম রাফি আর সামি"], "আমার ছেলেদের নাম কী", "রাফি আর সামি"),
    (["আমার ছেলেদের নাম রাফি আর সামি"], "আমার ছেলেদের নাম কী", "রাফি আর সামি"),
])
def test_the_names_of_the_family_stay(ask, store, told, asked, answer):
    assert answer in ask(*told, asked)
    assert len(store.tasks()) == 1


def test_the_name_of_a_son_is_not_their_name(ask, store):
    ask("my name is Fahim", "I have two sons, Rafi and Sami")
    assert store.get("call_me") == "Fahim"


@pytest.mark.parametrize("words, name", [
    ("call me sir", "Sir"), ("please call me madam", "Madam"), ("you can call me boss", "Boss"), ("call me Captain Fahim", "Captain Fahim")])
def test_call_me(ask, store, words, name):
    ask(words)
    assert store.get("call_me") == name


@pytest.mark.parametrize("words", [
    "what did I tell you about my wife", "what do you know about my wife", "tell me what you know about my wife", "do you remember anything about my wife"])
def test_all_about_one_person(ask, words):
    assert "haven't told me" in ask(words)
    for said in ("my wife's name is Rina", "my wife likes tea", "I live in Dhaka"):
        ask(said)
    text = ask(words)
    assert "Rina" in text and "tea" in text and "Dhaka" not in text


def test_all_about_one_person_in_bangla(ask):
    ask("আমার বউয়ের নাম রিনা")
    ask("আমি ঢাকায় থাকি")
    for words in ("আমার বউ সম্পর্কে কী জানো", "আমার বউয়ের কথা কী বলেছিলাম"):
        text = ask(words)
        assert "রিনা" in text and "ঢাকা" not in text


@pytest.mark.parametrize("words", ["tell me about yourself", "tell me something about you", "introduce yourself", "can you introduce yourself",
                                   "তোমার সম্পর্কে বলো", "নিজের সম্পর্কে কিছু বলো", "তোমার পরিচয় দাও"])
def test_it_can_say_who_it_is(ask, words):
    answer = ask(words)
    assert "Task Manager" in answer or "টাস্ক ম্যানেজার" in answer


def test_the_real_name_is_not_lost_with_call_me_sir(ask, store):
    ask("my name is Fahim", "call me sir")
    assert store.get("call_me") == "Sir"
    assert "Fahim" in ask("what is my name") and "Sir" in ask("what is my name")
    assert "Fahim" in ask("what do you know about me")
    assert ask("no, call me Fahim", "what is my name") == "Your name is Fahim."


@pytest.mark.parametrize("told, words, day, yearly", [
    ([], "remind me about my wife's birthday tomorrow", date(2026, 12, 29), False),
    ([], "remind me of my dentist", None, False),
    (["my wife's birthday is 5 March"], "remind me about my wife's birthday", date(2027, 3, 5), True),
    (["my wife's birthday is 5 March"], "add my wife's birthday", date(2027, 3, 5), True),
])
def test_remind_me_about_someone(ask, store, told, words, day, yearly):
    ask(*told, words)
    task = store.tasks()[-1] if not day else next(x for x in store.tasks() if x.day == day)
    assert len(store.tasks()) == 2 and bool(task.repeat) == yearly


def test_remind_me_about_my_tasks_is_still_a_question(ask, store):
    assert "bank" in ask("remind me about my tasks") and "bank" in ask("remind me of my schedule") and len(store.tasks()) == 1


def test_a_daughter_is_not_a_job(ask):
    assert "You have a daughter" in ask("I have two sons and a daughter")
    assert ask("how many daughters do I have") == "You have a daughter."
    assert "two sons" in ask("how many children do I have")
