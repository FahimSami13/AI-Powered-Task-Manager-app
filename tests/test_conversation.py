"""Who answers: the online AI when it can be reached, the offline assistant when it can't."""
import numpy as np
import pytest

from taskmanager.ai import Brain
from taskmanager.assistant import Assistant
from taskmanager.conversation import Conversation, keep_key, verdict
from taskmanager.device import Device
from taskmanager.services import SERVICES, Trouble


class Line:
    """A stand-in for the internet: gives the next prepared answer, or breaks."""

    def __init__(self, *answers):
        self.answers, self.sent = list(answers), []

    def send(self, body):
        self.sent.append(body)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def says(text):
    return {"content": [{"type": "text", "text": text}], "stop_reason": "end_turn"}


def adds(title):
    return {"content": [{"type": "tool_use", "id": "t", "name": "add_task", "input": {"title": title}}], "stop_reason": "tool_use"}


@pytest.fixture
def talk(store, now):
    def make(*answers, key="sk-x", smart=True):
        store.set("key", key), store.set("smart", smart)
        line = Line(*answers)
        clock = lambda: now
        c = Conversation(store, Assistant(store, clock), Brain(store, clock, Device()), connect=lambda service: line,
                         work=lambda job: jobs.append(job), back=lambda job: jobs.append(job))
        jobs = []  # everything runs later, one after another, as it does with real threads
        c.line, c.replies, c.jobs = line, [], jobs

        def ask(words):
            c.hear(words, c.replies.append)
            while jobs:
                jobs.pop(0)()
            return c.replies[-1].text

        c.ask = ask
        return c
    return make


def test_the_online_ai_answers_when_it_can(talk):
    assert talk(says("Two things today.")).ask("so what's up with my day then") == "Two things today."


def test_it_does_the_work_before_it_answers(talk, store):
    assert talk(adds("Call mum"), says("Added.")).ask("mum needs a ring") == "Added."
    assert store.tasks()[0].title == "Call mum"


@pytest.mark.parametrize("key, smart", [("", True), ("sk-x", False)])
def test_without_a_key_or_when_switched_off_nothing_is_sent(key, smart, talk):
    c = talk(key=key, smart=smart)
    assert c.ask("what do I have today?") == "Nothing today."
    assert c.line.sent == []


def test_no_internet_uses_the_offline_assistant(talk, store):
    c = talk(Trouble("offline"))
    assert c.ask("add buy milk tomorrow").startswith("Added Buy milk to Personal, tomorrow")
    assert len(store.tasks()) == 1


def test_it_says_so_when_only_the_ai_could_have_understood(talk):
    assert "cannot reach the internet" in talk(Trouble("offline")).ask("the usual thing with the cat please").lower()


def test_a_question_from_the_offline_assistant_is_answered_offline(talk, store):
    c = talk(Trouble("offline"))
    c.ask("add buy milk")
    c.ask("tomorrow at 5 pm")
    assert store.tasks()[0].time.hour == 17 and len(c.line.sent) == 1


@pytest.mark.parametrize("kind, words", [("key", "key"), ("money", "credit")])
def test_a_bad_key_or_no_credit_is_explained_and_the_job_still_done(kind, words, talk, store):
    assert words in talk(Trouble(kind)).ask("add buy milk tomorrow")
    assert len(store.tasks()) == 1


def test_nothing_is_done_twice_when_the_line_drops_half_way(talk, store):
    c = talk(adds("Buy milk"), Trouble("offline"))
    assert "saved" in c.ask("add buy milk tomorrow")
    assert len(store.tasks()) == 1


def test_words_that_come_while_it_is_thinking_wait_their_turn(talk):
    c = talk(says("One."), says("Two."))
    c.hear("first", c.replies.append)
    assert c.busy
    c.hear("second", c.replies.append)
    while c.jobs:
        c.jobs.pop(0)()
    assert [r.text for r in c.replies] == ["One.", "Two."] and not c.busy


def test_after_working_offline_the_ai_starts_with_a_clean_page(talk):
    c = talk(says("Hi."), Trouble("offline"), says("Hello again."))
    c.ask("hello"), c.ask("add milk tomorrow"), c.ask("hello")
    assert len(c.line.sent[-1]["messages"]) == 1


def test_a_new_service_starts_with_a_clean_page(talk, store):
    c = talk(says("Hi."), says("Hello."), says("Hello again."))
    c.ask("hello")
    store.set("service", "gemini"), store.set("key_gemini", "AIza")
    c.ask("hello")
    assert len(c.line.sent[-1]["messages"]) == 1
    store.set("model_gemini", "another")
    c.ask("hello")
    assert len(c.line.sent[-1]["messages"]) == 1


@pytest.mark.parametrize("kind, note", [
    ("key", "ChatGPT didn't accept your key"), ("model", "ChatGPT doesn't know the model"), ("tools", "ChatGPT cannot use this app with the model"),
    ("busy", "ChatGPT is too busy"), ("slow", "ChatGPT took too long"), ("other", "ChatGPT had a problem")])
def test_problems_are_told_in_the_words_of_the_service(kind, note, talk, store):
    c = talk(*[Trouble(kind, "Something exact.")] * 2)
    store.set("service", "openai"), store.set("key_openai", "sk-1")
    first, second = c.ask("add milk tomorrow"), c.ask("add eggs tomorrow")
    assert note in first and "“Something exact.”" in first
    assert note in second and "exact" not in second  # once is enough
    assert len(store.tasks()) == 2


def test_a_long_message_of_a_service_is_cut_and_never_shows_the_key(talk, store):
    c = talk(Trouble("key", "Incorrect API key provided: sk-1. " + "Bla " * 200))
    store.set("service", "openai"), store.set("key_openai", "sk-1")
    assert "sk-1" not in c.ask("add milk tomorrow") and len(c.replies[-1].text) < 420


@pytest.mark.parametrize("settings, how", [
    ({"service": "openai", "key_openai": "k"}, "online"), ({"service": "gemini", "key_gemini": "k"}, "online"),
    ({"service": "claude", "key": "k"}, "phone"), ({"service": "openai"}, "phone"), ({"smart": False, "service": "openai", "key_openai": "k"}, "phone"),
    ({"service": "claude", "phone_ears": False}, "own")])
def test_who_listens(settings, how, talk, store):
    c = talk(key="")
    for name, value in settings.items():
        store.set(name, value)
    assert c.ears == how


def test_the_online_ai_writes_down_a_recording_and_knows_the_names(talk, store, monkeypatch):
    c, seen = talk(key=""), []
    monkeypatch.setattr("taskmanager.conversation.to_ears", lambda service, wav, names: seen.append((service.id, wav, names)) or "call Rahim")
    store.set("service", "openai"), store.set("key_openai", "k"), store.add_task("Rahim's cake")
    assert c.write_down(np.zeros(160, np.float32), 16000) == "call Rahim"
    (service, wav, names), = seen
    assert service == "openai" and wav[:4] == b"RIFF" and wav[8:12] == b"WAVE" and len(wav) == 44 + 320 and "Rahim's cake" in names


@pytest.mark.parametrize("words, rest", [("thanks", True), ("ধন্যবাদ", True), ("what's up?", False)])
def test_it_knows_when_the_talk_is_over(talk, words, rest):
    c = talk(says("Sure."))
    c.ask(words)
    assert c.replies[-1].rest == rest


def test_what_they_teach_is_learned_online_too(talk, store):
    c = talk(says("Sure."))
    assert "chill time" in c.ask("chill time means turn on dark mode") and store.taught()
    assert c.ask("chill time") == "Dark background on."
    assert c.line.sent == []
    assert c.ask("call me Rafi") == "Sure." and store.get("call_me") == "Rafi"


@pytest.mark.parametrize("words", ["tell me more", "forget the cat"])
def test_ordinary_talk_still_goes_to_the_online_ai(words, talk):
    assert talk(says("Of course.")).ask(words) == "Of course."


# ---------------------------------------------------------------- a new key

@pytest.mark.parametrize("asked, key, kept_for", [
    ("claude", " sk-ant-1 \n", "claude"), ("claude", "sk-proj-1", "openai"), ("openai", "AIza1", "gemini"), ("gemini", "gsk_1", "groq"),
    ("deepseek", "sk-1", "deepseek"), ("openai", "sk-1", "openai"), ("grok", "something", "grok")])
def test_a_key_is_kept_for_the_service_it_belongs_to(asked, key, kept_for, store):
    store.set("service", asked)
    service = keep_key(store, key)
    assert service.id == kept_for == store.get("service") and service.key == key.strip() and service.ready and store.get("smart")


@pytest.mark.parametrize("asked, key", [("claude", ""), ("claude", "sk-1"), ("claude", "my password"), ("claude", "sk-ant-oat01-x"), ("openai", "sk-ant-admin01-x"), ("gemini", "sk-1")])
def test_what_is_not_a_key_is_not_kept(asked, key, store):
    store.set("service", asked)
    with pytest.raises(ValueError):
        keep_key(store, key)
    assert not store.get("smart") and not store.get("key") and store.get("service") == asked


@pytest.mark.parametrize("kind, expected", [
    ("money", "ChatGPT Plus"), ("key", "didn't accept"), ("offline", "no internet"), ("model", "model"), ("tools", "model"), ("busy", "busy"),
    ("slow", "too long"), ("other", "problem")])
def test_the_result_of_trying_a_key(kind, expected):
    said = verdict(SERVICES["openai"], Trouble(kind, "Exactly this."))
    assert expected in said and "“Exactly this.”" in said
    assert "gpt-x" in verdict(SERVICES["openai"], None, "gpt-x")


def test_what_they_tell_the_online_ai_is_kept_in_the_app_too(talk, store):
    c = talk(says("Hello Fahim!"), says("Rina, how lovely."), says("Tea it is."))
    assert c.ask("my name is Fahim") == "Hello Fahim!" and store.get("call_me") == "Fahim"
    c.ask("my wife cooked rice"), c.ask("her name is Rina and I like tea")
    assert store.told() == [("name of wife", "my wife's name is Rina"), ("like tea", "I like tea")]
    store.set("smart", False)
    assert c.ask("what is my wife's name") == "Your wife's name is Rina."


def test_the_online_ai_knows_what_they_told_the_app(talk, store):
    c = talk(says("Of course."))
    store.set("call_me", "Fahim"), store.tell("name of wife", "my wife's name is Rina")
    c.ask("plan a nice evening for us")
    seen = str(c.line.sent[0]["messages"])
    assert "Their name: Fahim" in seen and "my wife's name is Rina" in seen


def test_without_a_connection_a_name_is_greeted_as_new(talk, store):
    assert talk(Trouble("offline")).ask("my name is Fahim").startswith("Nice to meet you, Fahim.")
