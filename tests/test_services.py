"""The online AI services, with their side of the conversation written out by hand."""
import json
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from taskmanager import services
from taskmanager.ai import Brain
from taskmanager.device import Device
from taskmanager.services import (CLAUDE_MODEL, SERVICES, Chat, Claude, Responses, Trouble, chosen, connect, good_address, hear, models, pick,
                                  really_works, whose)


@pytest.fixture(scope="module")
def pretend():
    class Handler(BaseHTTPRequestHandler):
        answers, seen = [], []

        def _answer(self, body=None):
            Handler.seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
            status, answer = Handler.answers.pop(0)
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(answer).encode())

        def do_GET(self):
            self._answer()

        def do_POST(self):
            sent = self.rfile.read(int(self.headers["Content-Length"]))
            self._answer(json.loads(sent) if "json" in self.headers["Content-Type"] else sent)

        def log_message(self, *_):
            pass

    s = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield Handler, f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


@pytest.fixture
def server(pretend):
    pretend[0].answers, pretend[0].seen = [], []
    services._LEFT_OUT.clear(), services._INSTEAD.clear()
    return pretend


def line(id, url, model="a-model", key="k-1"):
    return connect(replace(SERVICES[id], address=url, model=model, key=key), wait=0)


def says(words=None, *calls, finish="stop", **more):
    message = {"role": "assistant", "content": words, **({"tool_calls": list(calls)} if calls else {}), **more}
    return {"choices": [{"index": 0, "message": message, "finish_reason": finish}]}


def uses(name, id="c1", /, _extra=None, **what):
    return {"id": id, "type": "function", "function": {"name": name, "arguments": json.dumps(what)}, **(_extra or {})}


# ---------------------------------------------------------------- Claude

ASK = {"system": "Be kind.", "messages": [{"role": "user", "content": [{"type": "text", "text": "Hi"}]}], "output_config": {"effort": "low"},
       "cache_control": {"type": "ephemeral"}, "tools": [
           {"name": "add_task", "description": "Add.", "input_schema": {"type": "object", "properties": {"title": {"type": "string"}}, "required": ["title"]}},
           {"type": "web_search_20260318", "name": "web_search", "max_uses": 4}]}
HELLO = {"content": [{"type": "text", "text": "Hi."}], "stop_reason": "end_turn"}


def refused(words, code=None, status=400):
    return status, {"error": {"message": words, "code": code}}


def test_claude_gets_the_key_and_answers(server):
    handler, url = server
    handler.answers[:] = [(200, HELLO)]
    assert line("claude", url, CLAUDE_MODEL, "sk-ant-1").send({"a": "ক"})["content"][0]["text"] == "Hi."
    path, headers, body = handler.seen[-1]
    assert path == "/messages" and headers["x-api-key"] == "sk-ant-1" and headers["anthropic-version"] == "2026-10-21"
    assert body == {"a": "ক", "model": CLAUDE_MODEL, "fallbacks": "default"}


def test_tries_again_when_it_is_busy(server):
    handler, url = server
    handler.answers[:] = [(529, {}), (200, HELLO)]
    assert line("claude", url).send({})["stop_reason"] == "end_turn"


@pytest.mark.parametrize("words, gone", [
    ("This model does not support the effort parameter.", "output_config"),
    ("web_search: Web search is not enabled for this organization.", "web_search"),
    ("Unexpected value(s) `server-side-fallback-2026-07-01` for the `anthropic-beta` header.", "fallbacks"),
    ("fallbacks: Extra inputs are not permitted", "fallbacks"), ("cache_control: Extra inputs are not permitted", "cache_control")])
def test_claude_answers_without_what_a_key_may_not_use(words, gone, server):
    handler, url = server
    handler.answers[:] = [refused(words), (200, HELLO), (200, HELLO)]
    claude = line("claude", url, CLAUDE_MODEL)
    claude.send(ASK), line("claude", url, CLAUDE_MODEL).send(ASK)  # the second time it knows
    assert gone in json.dumps(handler.seen[0][2]) and len(handler.seen) == 3
    for *_, body in handler.seen[1:]:
        assert gone not in body and gone not in [tool["name"] for tool in body["tools"]]
        assert body["tools"][0]["name"] == "add_task"


def test_claude_takes_the_older_rules_when_the_newer_ones_are_refused(server):
    handler, url = server
    handler.answers[:] = [refused("anthropic-version: \"2026-10-21\" is not a valid version for this account"), (200, HELLO), (200, HELLO)]
    line("claude", url, CLAUDE_MODEL).send(ASK), line("claude", url, CLAUDE_MODEL).send(ASK)
    assert [headers["anthropic-version"] for _, headers, _ in handler.seen] == ["2026-10-21", "2023-06-01", "2023-06-01"]


def test_claude_goes_on_when_its_thoughts_no_longer_fit(server):
    """After an extra was left out, thoughts from before are refused: "Invalid `signature` in `thinking` block"."""
    handler, url = server
    asked = {**ASK, "messages": [*ASK["messages"], {"role": "assistant", "content": [
        {"type": "thinking", "thinking": "", "signature": "abc"}, {"type": "text", "text": "Hi."}]}, *ASK["messages"]]}
    handler.answers[:] = [refused("messages.1.content.0: Invalid `signature` in `thinking` block. It is bound to a different conversation."), (200, HELLO)]
    line("claude", url, CLAUDE_MODEL).send(asked)
    assert [b["type"] for b in handler.seen[-1][2]["messages"][1]["content"]] == ["text"] and handler.seen[-1][2]["output_config"]
    assert len(asked["messages"][1]["content"]) == 2 and not services._LEFT_OUT[url, CLAUDE_MODEL]  # the next talk starts anew


@pytest.mark.parametrize("words, code, status", [
    ("model: claude-opus-5-6", None, 404), ("Your organization must have data retention of 30 days for this model.", None, 400)])
def test_claude_uses_another_model_when_a_key_does_not_have_this_one(words, code, status, server):
    handler, url = server
    listed = {"data": [{"id": "claude-haiku-5-5"}, {"id": CLAUDE_MODEL}, {"id": "claude-sonnet-5-6"}]}
    handler.answers[:] = [refused(words, code, status), (200, listed), (200, HELLO), (200, HELLO)]
    line("claude", url, CLAUDE_MODEL).send(ASK), line("claude", url, CLAUDE_MODEL).send(ASK)
    assert [body and body["model"] for *_, body in handler.seen] == [CLAUDE_MODEL, None, "claude-sonnet-5-6", "claude-sonnet-5-6"]


@pytest.mark.parametrize("id", ["claude", "openai", "gemini"])
@pytest.mark.parametrize("status, problem, kind", [
    (401, {"message": "invalid x-api-key"}, "key"), (400, {"message": "API key not valid. Please pass a valid API key."}, "key"),
    (401, {"message": "Incorrect API key provided: sk-1"}, "key"), (403, {"message": "Your project does not have access"}, "key"),
    (400, {"message": "Your credit balance is too low to access the API"}, "money"), (402, {"message": "billing"}, "money"),
    (429, {"message": "You exceeded your current quota, please check your plan and billing details.", "code": "insufficient_quota"}, "money"),
    (429, {"message": "Rate limit reached"}, "busy"), (404, {"message": "model: nope"}, "model"),
    (404, {"message": "The model `nope` does not exist", "code": "model_not_found"}, "model"),
    (400, {"message": "bad request"}, "other"), (503, {"message": "Overloaded"}, "busy")])
@pytest.mark.parametrize("shape", [lambda p: {"error": p}, lambda p: [{"error": p}]])
def test_says_what_is_wrong_in_the_words_of_the_service(id, status, problem, kind, shape, server):
    handler, url = server
    handler.answers[:] = [(status, shape(problem))] * 9
    with pytest.raises(Trouble) as e:
        line(id, url).send({"messages": []})
    assert e.value.kind == kind and e.value.words == problem["message"]


@pytest.mark.parametrize("id", ["claude", "openai", "gemini"])
def test_no_internet(id):
    with pytest.raises(Trouble) as e:
        line(id, "http://127.0.0.1:9").send({"messages": []})
    assert e.value.kind == "offline"


# ---------------------------------------------------------------- the real brain, with a pretend service

@pytest.fixture
def make_talk(store, now, server):
    """Asks through the real brain. ask(words, answers of the service...) returns the last reply."""
    def make(id, model="some-model"):
        handler, url = server
        brain, service = Brain(store, lambda: now, Device()), line(id, url, model)

        def ask(words, *answers):
            handler.answers[:] = [a if isinstance(a, tuple) else (200, a) for a in answers]
            step = brain.begin(words)
            while isinstance(step, dict):
                step = brain.take(service.send(step))
            assert not handler.answers  # it asked exactly as often as expected
            return step

        ask.seen = handler.seen
        return ask
    return make


# ---------------------------------------------------------------- ChatGPT

@pytest.fixture
def gpt(make_talk):
    return make_talk("openai")


def out(*items, status="completed", **more):
    return {"id": "resp_1", "object": "response", "status": status, "error": None, "output": list(items), **more}


def tells(text, kind="output_text"):
    return {"type": "message", "id": "msg_1", "role": "assistant", "status": "completed", "phase": None,
            "content": [{"type": kind, "refusal" if kind == "refusal" else "text": text, "annotations": []}]}


def thinks(locked="xyz"):
    return {"type": "reasoning", "id": "rs_1", "summary": [], "encrypted_content": locked, "status": None}


def calls(name, call="call_1", /, **what):
    return {"type": "function_call", "id": "fc_1", "call_id": call, "name": name, "arguments": json.dumps(what), "status": "completed"}


def test_chatgpt_is_asked_the_way_its_new_models_want_it(gpt):
    """They refuse the tools of an app at the old address: "To use function tools, use /v1/responses"."""
    assert gpt("what's up", out(thinks(), tells("Nothing today."))).text == "Nothing today."
    path, headers, body = gpt.seen[-1]
    assert path == "/responses" and headers["authorization"] == "Bearer k-1" and body["model"] == "some-model"
    assert set(body) == {"model", "instructions", "input", "store", "tools", "reasoning", "include"}
    assert body["store"] is False and body["reasoning"] == {"effort": "low"} and body["include"] == ["reasoning.encrypted_content"]
    assert [m["role"] for m in body["input"]] == ["user"] and "what's up" in body["input"][0]["content"]


def test_chatgpt_reads_its_tools(gpt):
    gpt("hi", out(tells("Hi.")))
    body = gpt.seen[-1][2]
    tools = {tool.get("name", tool["type"]): tool for tool in body["tools"]}
    assert tools["web_search"] == {"type": "web_search"} and "no web_search" not in body["instructions"]
    add = tools["add_task"]
    assert set(add) == {"type", "name", "description", "parameters", "strict"} and add["type"] == "function" and add["strict"] is False
    assert add["parameters"]["required"] == ["title"] and tools["read_done_tasks"]["parameters"] == {"type": "object", "properties": {}, "required": []}


def test_chatgpt_can_use_the_tools(gpt, store):
    call = calls("add_task", title="Buy milk", day="2026-12-29")
    reply = gpt("milk tomorrow", out(thinks(), call), out(tells("Added.")))
    assert reply.text == "Added." and store.tasks()[0].title == "Buy milk" and reply.tasks
    question, thought, asked, result = gpt.seen[-1][2]["input"]
    assert question["role"] == "user" and asked == call
    assert thought == {"type": "reasoning", "id": "rs_1", "summary": [], "encrypted_content": "xyz"}  # empty parts are not taken back
    assert result["type"] == "function_call_output" and result["call_id"] == "call_1" and "Saved" in result["output"]


def test_chatgpt_uses_two_tools_at_once(gpt, store):
    broken = {**calls("add_task", "call_2"), "arguments": "{oops"}
    reply = gpt("milk and eggs", out(tells("On it."), calls("add_task", title="Milk"), broken), out(tells("Milk is in.")))
    assert reply.text == "Milk is in." and len(store.tasks()) == 1
    assert [i.get("call_id") for i in gpt.seen[-1][2]["input"][-2:]] == ["call_1", "call_2"]


def test_the_talk_with_chatgpt_goes_on(gpt):
    gpt("hi", out(tells("Hi."))), gpt("and now?", out(tells("Still here.")))
    assert [i["role"] for i in gpt.seen[-1][2]["input"]] == ["user", "assistant", "user"]


def test_thoughts_that_cannot_be_opened_later_are_not_sent_back(gpt):
    gpt("hi", out(thinks(None), tells("Hi."))), gpt("and now?", out(tells("Still here.")))
    assert "reasoning" not in [i.get("type") for i in gpt.seen[-1][2]["input"]]


@pytest.mark.parametrize("words, gone", [
    ("Unsupported parameter: 'reasoning.effort' is not supported with this model.", "reasoning"),
    ("Encrypted content is not supported with this model.", "include"), ("Hosted tool 'web_search' is not supported with this model.", "web_search")])
def test_chatgpt_answers_without_what_a_model_does_not_know(words, gone, gpt):
    assert gpt("hi", refused(words), out(tells("Hi."))).text == "Hi."
    gpt("again", out(tells("Hi again.")))  # now it knows
    for *_, body in gpt.seen[1:]:
        assert gone not in body and gone not in [tool["type"] for tool in body["tools"]] and "add_task" in [tool.get("name") for tool in body["tools"]]


@pytest.mark.parametrize("words, code, status", [("The model `some-model` does not exist or you do not have access to it.", "model_not_found", 404),
                                                 ("Project `proj_1` does not have access to model `some-model`", "model_not_found", 403)])
def test_chatgpt_uses_another_model_when_a_key_does_not_have_this_one(words, code, status, gpt):
    listed = {"data": [{"id": i, "created": n} for n, i in enumerate(["gpt-5-mini", "gpt-6-sol", "gpt-6.1-sol", "gpt-transcribe", "gpt-6-astra"])]}
    assert gpt("hi", refused(words, code, status), listed, out(tells("Hi."))).text == "Hi."
    assert gpt.seen[-1][2]["model"] == "gpt-6.1-sol"


def test_answers_that_are_cut_off_or_refused_are_told(gpt):
    assert gpt("hi", out(tells("I am", "output_text"), status="incomplete", incomplete_details={"reason": "max_output_tokens"})).text
    assert gpt("hm", out(tells("No.", "refusal"))).text
    with pytest.raises(Trouble) as e:
        gpt("hi", out(status="failed") | {"error": {"message": "Something broke."}})
    assert e.value.words == "Something broke."


# ---------------------------------------------------------------- Gemini and the rest

@pytest.fixture
def talk(make_talk):
    return make_talk("gemini")


def test_another_service_answers(talk):
    assert talk("what's up", says("Nothing today.")).text == "Nothing today."
    path, headers, body = talk.seen[-1]
    assert path == "/chat/completions" and headers["authorization"] == "Bearer k-1" and body["model"] == "some-model"
    assert [m["role"] for m in body["messages"]] == ["system", "user"] and "what's up" in body["messages"][1]["content"]
    assert set(body) == {"model", "messages", "tools", "reasoning_effort"}


def test_another_service_can_use_the_tools(talk, store):
    call = uses("add_task", _extra={"extra_content": {"google": {"thought_signature": "abc"}}}, title="Buy milk", day="2026-12-29")
    reply = talk("milk tomorrow", says(None, call, finish="tool_calls"), says("Added."))
    assert reply.text == "Added." and store.tasks()[0].title == "Buy milk" and reply.tasks
    *_, asked, result = talk.seen[-1][2]["messages"]
    assert asked["tool_calls"] == [call]  # Gemini needs its signature back
    assert result["role"] == "tool" and result["tool_call_id"] == "c1" and "Saved" in result["content"]


def test_two_tools_at_once_and_a_broken_one(talk, store):
    broken = uses("add_task", "c2")
    broken["function"]["arguments"] = "{oops"
    reply = talk("milk and eggs", says("On it.", uses("add_task", title="Milk"), broken), says("Milk is in."))
    assert reply.text == "Milk is in." and len(store.tasks()) == 1
    assert [m.get("tool_call_id") for m in talk.seen[-1][2]["messages"][-2:]] == ["c1", "c2"]


def test_the_tools_are_written_the_way_these_services_read_them(talk):
    talk("hi", says("Hi."))
    tools = {f["function"]["name"]: f["function"] for f in talk.seen[-1][2]["tools"]}
    assert tools["add_task"]["parameters"]["required"] == ["title"]
    assert "parameters" not in tools["read_done_tasks"]  # Gemini refuses an empty list of parts
    assert "web_search" not in tools and "no web_search" in talk.seen[-1][2]["messages"][0]["content"]


def test_a_yes_comes_first(talk, store, now):
    task = store.add_task("Old thing", now=now)
    assert talk("delete the old thing", says(None, uses("delete_task", id=task.id))).choices == ("Yes", "No")
    assert store.tasks() == [task]


def test_thinking_out_loud_is_left_out(talk):
    assert talk("hi", says("<think>Hmm, the person says hi.</think>\nHello!")).text == "Hello!"


def test_the_conversation_goes_on(talk):
    talk("hi", says("Hi."))
    talk("and now?", says("Still here."))
    assert [m["role"] for m in talk.seen[-1][2]["messages"]] == ["system", "user", "assistant", "user"]


def test_quick_thinking_is_asked_for_only_where_it_is_known(talk, make_talk):
    talk("hi", refused("Thinking level is not supported for this model."), says("Hi."))
    talk("again", says("Hi again."))
    assert ["reasoning_effort" in body for *_, body in talk.seen] == [True, False, False]
    make_talk("grok")("hi", says("Hi."))
    assert "reasoning_effort" not in talk.seen[-1][2]


def test_a_service_without_a_fixed_model_uses_the_best_on_its_list(make_talk):
    grok = make_talk("grok", "")
    listed = {"data": [{"id": "grok-4.6"}, {"id": "grok-imagine-image"}, {"id": "grok-4.7"}, {"id": "grok-code-fast-1"}]}
    assert grok("hi", listed, says("Hi.")).text == "Hi." and grok.seen[-1][2]["model"] == "grok-4.7"


# ---------------------------------------------------------------- hearing

@pytest.mark.parametrize("id, able", [("openai", True), ("gemini", True), ("claude", False), ("grok", False)])
def test_who_can_hear(id, able):
    assert replace(SERVICES[id], key="k", model="m").has_ears is able and not SERVICES[id].has_ears


def test_chatgpt_writes_down_what_was_said(server):
    handler, url = server
    handler.answers[:] = [(200, {"text": " কাল দুধ কিনতে হবে "})]
    assert hear(replace(SERVICES["openai"], address=url, key="k-1"), b"RIFFsound", ["Rahim", ""], wait=0) == "কাল দুধ কিনতে হবে"
    path, headers, body = handler.seen[-1]
    assert path == "/audio/transcriptions" and headers["authorization"] == "Bearer k-1"
    parts = [p.split(b"\r\n\r\n") for p in body.split(b"--" + headers["content-type"].split("boundary=")[1].encode())[1:-1]]
    parts = [(head.split(b'name="')[1].split(b'"')[0].decode(), value[:-2]) for head, value in parts]
    assert parts == [("model", b"gpt-transcribe"), ("response_format", b"json"), ("languages[]", b"en"), ("languages[]", b"bn"),
                     ("keywords[]", b"Rahim"), ("file", b"RIFFsound")]


def test_chatgpt_hears_with_older_ears_when_a_key_has_no_new_ones(server):
    handler, url = server
    handler.answers[:] = [refused("no access to model gpt-transcribe", "model_not_found", 403), (200, {"text": "Hi"})]
    assert hear(replace(SERVICES["openai"], address=url, key="k-1"), b"sound", wait=0) == "Hi"
    assert b"gpt-4o-transcribe" in handler.seen[-1][2] and b"languages[]" not in handler.seen[-1][2]


def test_gemini_writes_down_what_was_said(server):
    handler, url = server
    said = {"candidates": [{"content": {"parts": [{"text": "hmm", "thought": True}, {"text": "Buy milk tomorrow\n"}]}}]}
    nothing = {"candidates": [{"content": {"parts": [{"text": "NOTHING"}]}}]}
    handler.answers[:] = [(200, said), (200, nothing)]
    gemini = replace(SERVICES["gemini"], address=url + "/openai", key="AIza1", model="gemini-x")
    assert hear(gemini, b"sound", ["Rahim"], wait=0) == "Buy milk tomorrow" and hear(gemini, b"sound", wait=0) == ""
    path, headers, body = handler.seen[0]
    assert path == "/models/gemini-x:generateContent" and headers["x-goog-api-key"] == "AIza1" and "authorization" not in headers
    words, sound = body["contents"][0]["parts"]
    assert "Rahim" in words["text"] and sound == {"inlineData": {"mimeType": "audio/wav", "data": "c291bmQ="}}


# ---------------------------------------------------------------- trying a key

@pytest.mark.parametrize("key, id", [("sk-ant-api03-x", "claude"), ("sk-proj-x", "openai"), ("AIzaSyx", "gemini"), ("AQ.Ab8", "gemini"),
                                     ("gsk_x", "groq"), ("sk-or-v1-x", "openrouter"), ("xai-x", "grok"), ("sk-1234", None), ("hello", None)])
def test_a_key_tells_whose_it_is(key, id):
    assert whose(key) == id


def test_a_key_is_tried_with_a_real_question_and_a_tool(server):
    handler, url = server
    handler.answers[:] = [(200, out(calls("answer", word="ready")))]
    assert really_works(replace(SERVICES["openai"], address=url, key="k-1"), wait=0) == SERVICES["openai"].model
    path, _, body = handler.seen[-1]
    assert path == "/responses" and body["tools"][0]["name"] == "answer"


def test_a_key_without_credit_does_not_pass(server):
    handler, url = server
    handler.answers[:] = [refused("You exceeded your current quota.", "insufficient_quota", 429)]
    with pytest.raises(Trouble) as e:
        really_works(replace(SERVICES["openai"], address=url, key="k-1"), wait=0)
    assert e.value.kind == "money" and len(handler.seen) == 1


@pytest.mark.parametrize("id, names, best", [
    ("openai", ["gpt-6-astra", "gpt-6-sol", "gpt-6.2-sol", "gpt-5.5"], "gpt-6.2-sol"), ("openai", ["gpt-4.1-mini", "gpt-5", "gpt-4.1"], "gpt-5"),
    ("openai", ["o3", "gpt-4o"], "gpt-4o"), ("gemini", ["gemini-3.8-flash", "gemini-4-hydrogen", "gemini-3-pro"], "gemini-4-hydrogen"),
    ("claude", ["claude-haiku-5-5", "claude-opus-5"], "claude-opus-5"), ("other", ["llama", "qwen"], "llama"), ("grok", [], None)])
def test_the_best_model_of_a_list(id, names, best):
    assert pick(SERVICES[id], names) == best


# ---------------------------------------------------------------- which one is in use

def test_every_service_keeps_its_own_key_and_model(store):
    assert chosen(store).id == "claude" and not chosen(store).ready
    store.set("key", "sk-ant-1")
    assert chosen(store).ready and chosen(store).model == CLAUDE_MODEL and isinstance(connect(chosen(store)), Claude)
    store.set("service", "gemini")
    assert not chosen(store).ready and chosen(store).name == "Gemini"
    store.set("key_gemini", "AIza1"), store.set("model_gemini", "gemini-x")
    assert chosen(store).ready and chosen(store).model == "gemini-x" and isinstance(connect(chosen(store)), Chat)
    store.set("service", "openai")
    assert isinstance(connect(chosen(store)), Responses)


def test_any_other_service_needs_an_address_and_a_model_but_maybe_no_key(store):
    store.set("service", "other"), store.set("key_other", "k")
    assert not chosen(store).ready
    store.set("name_other", "My AI"), store.set("address_other", "http://192.168.0.5:11434/v1"), store.set("model_other", "llama")
    store.set("key_other", "")
    assert chosen(store).ready and chosen(store).name == "My AI"


@pytest.mark.parametrize("typed, kept", [
    ("https://api.groq.com/openai/v1/", "https://api.groq.com/openai/v1"), ("api.deepseek.com", "https://api.deepseek.com"),
    ("https://x.ai/v1/chat/completions", "https://x.ai/v1"), ("http://192.168.1.4:11434/v1", "http://192.168.1.4:11434/v1"),
    ("http://localhost:1234/v1", "http://localhost:1234/v1")])
def test_an_address_is_tidied(typed, kept):
    assert good_address(typed) == kept


@pytest.mark.parametrize("typed", ["", "hello there", "http://api.example.com/v1", "ftp://x.com", "https://"])
def test_a_key_is_never_sent_to_a_strange_or_open_address(typed):
    with pytest.raises(ValueError):
        good_address(typed)


def test_the_list_of_models(server, store):
    handler, url = server
    store.set("service", "other"), store.set("address_other", url), store.set("model_other", "a"), store.set("key_other", "k")
    handler.answers[:] = [(200, {"data": [{"id": i} for i in ("models/gemini-b", "text-embedding-3", "gpt-a", "whisper-1", "x-tts")]})]
    assert models(chosen(store)) == ["gemini-b", "gpt-a"]
    assert handler.seen[-1][0] == "/models" and handler.seen[-1][1]["authorization"] == "Bearer k"


def test_the_key_never_follows_a_service_to_another_address(server):
    class Moved(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", url + "/models")
            self.end_headers()

        do_POST = do_GET

        def log_message(self, *_):
            pass

    handler, url = server
    handler.answers[:] = [(200, {"data": []})] * 9
    s = HTTPServer(("127.0.0.1", 0), Moved)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    with pytest.raises(Trouble):
        line("gemini", f"http://127.0.0.1:{s.server_port}", key="secret").send({"messages": []})
    s.shutdown()
    assert handler.seen == []
