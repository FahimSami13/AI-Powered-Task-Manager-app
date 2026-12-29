"""Talking about anything at all, with no internet and before any big language model comes into it."""

from datetime import date, datetime, time

import pytest

from taskmanager.assistant import Assistant


@pytest.fixture
def helper(store, now):
    store.add_task("Call the bank", day=date(2026, 12, 28), time=time(15), now=now)
    return Assistant(store, clock=lambda: now)


@pytest.fixture
def ask(helper):
    return helper.hear


@pytest.mark.parametrize("said", [
    "I had a long day at work", "that was funny", "you are stupid", "let's talk", "can we talk", "talk to me", "I'm bored", "I'm sad", "I'm tired", "my boss shouted at me", "my head hurts", "it is raining outside",
    "he said the report was late", "she is my best friend", "nobody told me about it", "I can't sleep", "good idea", "I don't know", "you are my friend", "how was your day", "what are you doing", "haha", "really?", "I think you are right",
    "my son started school today", "we won the match", "I feel lonely sometimes", "I love you", "I miss my mother",
    "আজ অফিসে অনেক চাপ ছিল", "আমার মন খারাপ", "তোমার সাথে গল্প করতে চাই", "আমার ভালো লাগছে না", "তুমি বোকা", "আমি তোমাকে ভালোবাসি", "আমার মাথা ব্যথা করছে", "আজ খুব গরম", "কী করছো তুমি", "আমার ছেলে আজ প্রথম স্কুলে গেছে",
    "amar mon kharap", "ajke khub gorom", "tumi ki korcho", "amar bhalo lagche na", "cholo golpo kori",
])
def test_talk_is_answered_as_talk(ask, store, said):
    reply = ask(said)
    assert reply.chat, "somebody who can really chat may answer this better"
    assert len(store.tasks()) == 1 and reply.text
    for wrong in ("add it as a task", "Google", "only know about your tasks", "Call the bank", "didn't catch", "কাজ হিসেবে", "গুগলে", "ব্যাংক"):
        assert wrong not in reply.text, reply.text


@pytest.mark.parametrize("said, answer", [("I'm sad", "yes"), ("I'm bored", "football"), ("how are you", "very well"), ("আমার মন খারাপ", "হ্যাঁ"), ("আমি বোর হচ্ছি", "ফুটবল")])
def test_a_short_answer_goes_on_with_the_talk(ask, said, answer):
    ask(said)
    reply = ask(answer)
    assert reply.chat and "What would you like to do" not in reply.text, reply.text


def test_does_not_say_the_same_thing_every_time(ask):
    assert len({ask(said).text for said in ("I had a long day", "my boss shouted at me", "nobody told me about it")}) == 3


@pytest.mark.parametrize("said, words", [
    ("I'm sad", ("sorry",)), ("I'm tired", ("rest",)), ("I'm so happy today", ("good to hear",)), ("I'm bored", ("joke",)), ("you are stupid", ("sorry",)), ("আমার মন খারাপ", ("খারাপ লাগল",)), ("আমি ক্লান্ত", ("বিশ্রাম",))])
def test_the_answer_fits_the_mood(ask, said, words):
    assert all(w in ask(said).text for w in words)


@pytest.mark.parametrize("said", ["tell me a joke", "make me laugh", "do you know any jokes", "say something funny", "একটা কৌতুক বলো", "আমাকে হাসাও", "ekta koutuk bolo", "ekta joke bolo"])
def test_tells_a_joke(ask, said):
    first, second = ask(said), ask(said)
    assert len(first.text) > 25 and first.text != second.text and not first.chat


def test_another_joke(ask):
    first = ask("tell me a joke").text
    another = ask("another one").text
    assert another != first and len(another) > 25
    ask("একটা কৌতুক বলো")
    assert "?" in ask("আরেকটা").text or "।" in ask("আরেকটা").text


@pytest.mark.parametrize("said, answer", [
    ("what is 25 times 4", "100"), ("what's 12 plus 30", "42"), ("how much is 100 minus 37", "63"), ("25 x 4", "100"), ("calculate 144 divided by 12", "12"), ("what is 15 percent of 2000", "300"), ("what is 7 divided by 2", "3.5"),
    ("5+7", "12"), ("what is 2 plus 3 times 4", "14"), ("১২ আর ৩০ যোগ করলে কত", "৪২"), ("২৫ গুণ ৪ কত", "১০০"), ("১০০ থেকে ৩৭ বাদ দিলে কত", "৬৩"), ("২০০০ এর ১৫ শতাংশ কত", "৩০০"), ("২৫*৪", "১০০")])
def test_does_sums(ask, store, said, answer):
    reply = ask(said)
    assert answer in reply.text and not reply.chat and len(store.tasks()) == 1, reply.text


def test_a_sum_that_cannot_be_done(ask):
    assert ask("what is 5 divided by 0").text == "Nobody can divide by zero."


@pytest.mark.parametrize("said, words", [
    ("who made you", "Task Manager"), ("who created you", "Task Manager"), ("are you a robot", "assistant"), ("are you human", "assistant"), ("how old are you", "new"), ("do you understand bangla", "Bangla"), ("can you speak bangla", "Bangla"),
    ("where do you live", "phone"), ("do you need internet", "internet"), ("what can you do", "Add call mum"),
    ("তোমাকে কে বানিয়েছে", "টাস্ক ম্যানেজার"), ("তুমি কি রোবট", "সহকারী"), ("তুমি কি বাংলা বোঝো", "বাংলা"), ("তোমার বয়স কত", "নতুন"), ("তুমি কোথায় থাকো", "ফোনে")])
def test_knows_itself(ask, said, words):
    reply = ask(said)
    assert words.lower() in reply.text.lower() and not reply.chat, reply.text


def test_how_are_you_is_not_the_moment_for_a_list(ask):
    assert ask("how are you").text == "I'm well, thank you. And how are you?"
    assert ask("I'm fine").chat


def test_says_hello_in_full_only_once(ask):
    assert "Call the bank" in ask("hello").text
    again = ask("hello").text
    assert "Call the bank" not in again and "What can I do for you?" in again


@pytest.mark.parametrize("said", ["dentist", "car wash", "electricity bill", "purple monkey", "report for Karim", "birthday cake", "নতুন জুতা", "বিদ্যুৎ বিল"])
def test_a_thing_without_a_verb_can_still_be_a_task(ask, said):
    reply = ask(said)
    assert not reply.chat and (reply.choices == ("Yes", "No") or reply.choices == ("হ্যাঁ", "না") or "Sorry" in reply.text), reply.text


@pytest.mark.parametrize("said", ["why is the sky blue", "how far is the moon", "আকাশ নীল কেন", "akash nil keno"])
def test_a_question_about_the_world_can_be_talked_about_or_looked_up(ask, helper, said):
    helper.device.can = {"google"}
    reply = ask(said)
    assert reply.chat and "Google" in reply.text or "গুগলে" in reply.text, reply.text


@pytest.mark.parametrize("said", ["what should I cook tonight", "how can I sleep better", "do you believe in ghosts", "what do you think about football", "রাতে কী রান্না করা যায়"])
def test_an_opinion_is_talked_about_and_can_still_be_looked_up(ask, helper, said):
    helper.device.can = {"google"}
    reply = ask(said)
    assert reply.chat and reply.choices, reply.text
    opened = []
    helper.device.google = opened.append
    ask("look it up")
    assert opened == [said]


@pytest.mark.parametrize("said", ["what's the weather today", "who won the match yesterday", "what is the price of gold", "latest news", "আজকের আবহাওয়া কেমন", "সোনার দাম কত", "আজকের খবর কী"])
def test_news_and_weather_are_looked_up_and_never_made_up(ask, helper, said):
    helper.device.can = {"google"}
    reply = ask(said)
    assert not reply.chat and helper.is_waiting, reply.text


@pytest.mark.parametrize("typed, read", [
    ("amar ghum ashche na", "আমার ঘুম আসছে না"), ("ami bujhte parchi na ki korbo", "আমি বুঝতে পারছি না কী করব"), ("ami khub chintay achi", "আমি খুব চিন্তায় আছি"),
    ("ami bari jacchi", "আমি বাড়ি যাচ্ছি"), ("shobai amake niye hashe", "সবাই আমাকে নিয়ে হাসে"), ("amar sathe keu kotha bole na", "আমার সাথে কেউ কথা বলে না"),
    ("chinese dinner", "chinese dinner"), ("fix the cache", "fix the cache"), ("haste makes waste", "haste makes waste"), ("ask Sami about Tara", "ask Sami about Tara")])
def test_reads_talk_that_was_typed_with_english_letters(typed, read):
    from taskmanager import banglish
    assert banglish.read(typed)[0] == read


NEWS = [line for line in """আমার বস আজ রাগ করেছে
সে বলেছে রিপোর্ট দেরি হয়েছে
আজ সকালে আমি হাঁটতে গিয়েছিলাম
কাল রাতে ভালো ঘুম হয়েছে
আমার মা আজ বিরিয়ানি রান্না করেছে
আজ রাস্তায় অনেক জ্যাম ছিল
আমি নতুন গাড়ি কিনেছি
আমি ভাবছি চাকরি ছেড়ে দেব
আমি অনেক দিন বাড়ি যাইনি
আজকের দিনটা খুব ভালো ছিল
আমি তোমাকে একটা কথা বলতে চাই
I was late for work today
my mother cooked biryani today
there was a lot of traffic today
I bought a new car
I haven't been home for a long time
my father is in hospital
I want to tell you something
you are not listening to me
guess what
I have a problem
I need help
I need someone to talk to
I don't feel like working today
I forgot my lunch at home
I can't stop thinking about it
what do you think I should do""".splitlines()]


@pytest.mark.parametrize("line", NEWS)
def test_news_is_talk_and_never_a_task(store, line):
    helper = Assistant(store, clock=lambda: datetime(2026, 12, 28, 9, 0))
    reply = helper.hear(line)
    assert reply.chat and not store.tasks(), reply.text


@pytest.mark.parametrize("title, line", [("Buy a new car", "I bought a new car"), ("Cook biryani", "I cooked biryani today"), ("গাড়ি কেনা", "আমি গাড়ি কিনেছি")])
def test_news_about_a_task_they_have_ticks_it_off(store, title, line):
    store.add_task(title)
    Assistant(store, clock=lambda: datetime(2026, 12, 28, 9, 0)).hear(line)
    assert not store.tasks()


@pytest.mark.parametrize("line, title", [
    ("call the bank today", "Call the bank"), ("my dentist appointment is tomorrow at 5 pm", "My dentist appointment"), ("Rina's birthday tomorrow", "Rina's birthday"),
    ("আজ ব্যাংকে যেতে হবে", "ব্যাংকে যাওয়া"), ("কাল মিটিং আছে সকাল ১০টায়", "মিটিং"), ("I need to buy milk", "Buy milk"), ("I have a meeting today at 4", "Meeting")])
def test_things_to_do_are_still_tasks(store, line, title):
    Assistant(store, clock=lambda: datetime(2026, 12, 28, 9, 0)).hear(line)
    assert [x.title for x in store.tasks()] == [title]
