"""The online AI services someone can use with their own key: ChatGPT, Claude, Gemini, Grok, or any other.

    service = chosen(store)                 which one is in use, with its key and model
    answer = connect(service).send(body)    ask it something
    words = hear(service, wav)              have it write down what was said, where it can

The rest of the app only knows the way Claude writes questions and answers. Responses (ChatGPT) and
Chat (most others) turn a question into their own way and the answer back.

Services change what they accept. So when one refuses an extra, the question goes out again without it,
and when it does not have the model, another of its models is used.
"""

import base64
import ipaddress
import json
import re
import ssl
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, replace
from urllib.parse import quote, urlsplit

CLAUDE_MODEL = "claude-opus-5-6"


@dataclass(frozen=True)
class Service:
    id: str
    name: str
    address: str
    model: str           # asked for unless the person picks another. Empty: the best one on the service's own list
    keys_page: str = ""
    starts: tuple = ()   # how its keys begin
    best: tuple = ()     # the models to choose from its list, best first
    key: str = ""

    @property
    def ready(self):
        """Is everything filled in? An AI on your own computer may need no key."""
        return bool(self.address and (self.key or self.id == "other") and (self.model or self.id != "other"))

    @property
    def has_ears(self):
        """Can it write down a recording?"""
        return self.ready and self.id in ("openai", "gemini")


SERVICES = {s.id: s for s in (
    Service("claude", "Claude", "https://api.anthropic.com/v1", CLAUDE_MODEL, "https://platform.claude.com/settings/keys", ("sk-ant-",),
            (CLAUDE_MODEL, "claude-sonnet-5-6", "claude-opus", "claude-sonnet", "claude-haiku")),
    Service("openai", "ChatGPT", "https://api.openai.com/v1", "gpt-6.2-sol", "https://platform.openai.com/api-keys", ("sk-proj-", "sk-svcacct-"),
            (r"gpt-[\d.]+-sol$", r"gpt-[\d.]+-terra$", r"gpt-[\d.]+-luna$", r"gpt-[\d.]+$", r"gpt-[\d.]+-mini$", "gpt-4o$", "gpt-")),
    Service("gemini", "Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-helium", "https://aistudio.google.com/apikey",
            ("AIza", "AQ."), ("gemini-helium$", "gemini-flash-latest", r"gemini-[\w.]+-(?:hydrogen|flash)$", "gemini-.*flash", "gemini-")),
    Service("grok", "Grok", "https://api.x.ai/v1", "", "https://console.x.ai", ("xai-",), (r"grok-[\d.]+$", r"grok-[\d.]+", "grok")),
    Service("deepseek", "DeepSeek", "https://api.deepseek.com", "", "https://platform.deepseek.com/api_keys", (),
            ("deepseek-flash$", "deepseek-chat$", "deepseek-.*pro", "deepseek")),
    Service("mistral", "Mistral", "https://api.mistral.ai/v1", "", "https://console.mistral.ai/api-keys", (),
            ("mistral-medium-latest", "mistral-large-latest", "mistral-.*latest", "mistral")),
    Service("groq", "Groq", "https://api.groq.com/openai/v1", "", "https://console.groq.com/keys", ("gsk_",), (".*gpt-oss-120b", ".*gpt-oss", "llama.*versatile", "")),
    Service("openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "openrouter/auto", "https://openrouter.ai/settings/keys", ("sk-or-",), ("openrouter/auto",)),
    Service("other", "", "", ""),
)}


def key_setting(service_id):
    return "key" if service_id == "claude" else f"key_{service_id}"


def whose(key):
    """The id of the service that a key belongs to, by the way it begins. None if that says nothing."""
    return next((s.id for s in SERVICES.values() if s.starts and key.startswith(s.starts)), None)


def chosen(store, service_id=None):
    """The service in use (or this one), with what the person filled in."""
    s = SERVICES[service_id or store.get("service")]
    s = replace(s, key=store.get(key_setting(s.id)), model=store.get(f"model_{s.id}") or s.model)
    return replace(s, name=store.get("name_other"), address=store.get("address_other")) if s.id == "other" else s


def good_address(text):
    """A web address as people type it, made whole. ValueError if a key should not be sent there."""
    text = text.strip().rstrip("/")
    text = re.sub(r"/(?:chat/completions|responses|models)$", "", text if "://" in text else "https://" + text)
    try:
        parts = urlsplit(text)
        host = parts.hostname or ""
        parts.port  # a strange one is a ValueError
    except ValueError:
        host = ""
    if not re.fullmatch(r"[\w.:-]+", host) or not ("." in host or ":" in host or host == "localhost"):
        raise ValueError("address")
    if parts.scheme != "https" and not (parts.scheme == "http" and _at_home(host)):
        raise ValueError("address")
    return text


def _at_home(host):
    """This device, or one in the same house. Only there may a key travel without a lock on it."""
    try:
        return ipaddress.ip_address(host).is_private
    except ValueError:
        return host == "localhost" or host.endswith(".local")


# ---------------------------------------------------------------- the line to the internet

class Trouble(Exception):
    """The service did not answer. kind: offline, slow, busy, key, money, model, tools or other.
    words: what the service itself said about it, or ""."""

    def __init__(self, kind, words=""):
        super().__init__(words or kind)
        self.kind, self.words = kind, words


class _StayThere(urllib.request.HTTPRedirectHandler):
    """Never follow a service to another address: the key would go along."""

    def redirect_request(self, *_):
        return None


def safe_connection():
    """Checks the server's certificate. Phones need the list of trusted ones brought along."""
    context = ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass  # the ones of the device itself
    return context


def _ask(url, headers, body=None, wait=1.5, patience=60):
    """body: what to send as JSON, or (kind, bytes) for anything else."""
    kind, data = body if isinstance(body, tuple) else ("application/json", None if body is None else json.dumps(body).encode())
    request = urllib.request.Request(url, data, {"Content-Type": kind, "User-Agent": "TaskManager", **headers})
    for attempt in range(3):
        try:
            line = urllib.request.build_opener(_StayThere, urllib.request.HTTPSHandler(context=safe_connection()))
            with line.open(request, timeout=patience) as response:
                return json.load(response)
        except urllib.error.HTTPError as problem:
            words, code = _what_is_wrong(problem)
            kind = _kind(problem.code, f"{words} {code}".lower())
            if kind == "busy" and attempt < 2:
                time.sleep(wait * (attempt + 1))
                continue
            raise Trouble(kind, words or f"HTTP {problem.code}")
        except (OSError, ValueError) as problem:
            why = getattr(problem, "reason", problem)
            if isinstance(why, ssl.SSLError):  # for example when the phone's clock is wrong
                raise Trouble("other", str(why))
            raise Trouble("slow" if isinstance(why, TimeoutError) else "offline", str(why))  # or half an answer


def _what_is_wrong(problem):
    try:
        said = json.load(problem)
        said = said[0] if isinstance(said, list) else said
        error = said.get("error") or said.get("message") or said.get("detail")
        about = said if isinstance(error, str) else error
        return error if isinstance(error, str) else str(error.get("message") or ""), f"{about.get('code') or ''} {about.get('type') or ''}"
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError):
        return "", ""


def _kind(status, words):
    if status == 402 or re.search(r"credit balance|insufficient.(?:quota|balance|credit)|billing|out of credits", words):
        return "money"
    if re.search(r"model_not_found|model.{0,80}(?:does not exist|not found|not exist|no longer|retired|decommissioned|deprecated)|"
                 r"(?:access to|use the) model|must have data retention", words):
        return "model"
    if status in (401, 403) or status == 400 and re.search(r"api.?key", words):
        return "key"
    if status == 404:
        return "tools" if "tool" in words else "model"
    if status in (408, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529):
        return "busy"
    if re.search(r"(?:tool|function).{0,60}(?:not supported|unsupported|not enabled)|not support.{0,60}(?:tool|function)", words):
        return "tools"
    return "other"


# ---------------------------------------------------------------- asking

_LEFT_OUT, _INSTEAD = {}, {}  # what we found out: extras a model refuses, and the model that is used in place of one that is not there


class Line:
    """A conversation with one service. Each kind of service writes its questions in its own way."""

    extras = {}  # {part that a question can do without: words in a refusal that point at it}, the least needed first

    def __init__(self, service, wait=1.5):
        self.service, self.address, self.key, self.wait = service, service.address, service.key, wait
        self.headers = {"Authorization": f"Bearer {service.key}"} if service.key else {}
        self.model = _INSTEAD.get((self.address, self.key, service.model), service.model)

    def send(self, body):
        """Ask, and give the answer in Claude's way. Trouble when there is none."""
        tried = {self.model}
        if not self.model:
            self._take_another(tried)
        without = set(_LEFT_OUT.get((self.address, self.model), ()))
        while True:
            try:
                came = self._ask(body, without)
            except Trouble as trouble:
                if trouble.kind == "model" and self._take_another(tried):
                    without = set(_LEFT_OUT.get((self.address, self.model), ()))
                    continue
                extra = self._blame(trouble, without)
                if extra:
                    without.add(extra)
                elif trouble.kind != "tools" or not self._take_another(tried):
                    raise
            else:
                _LEFT_OUT[self.address, self.model] = without - {"thoughts"}
                if self.model != self.service.model:
                    _INSTEAD[self.address, self.key, self.service.model] = self.model
                return self._read(came)

    def _blame(self, trouble, without):
        """The extra to leave out next: the one the refusal is about, or else the least needed one."""
        left = [name for name in self.extras if name not in without]
        if trouble.kind not in ("other", "tools", "key") or not left:
            return None
        named = next((name for name in left if re.search(self.extras[name], trouble.words, re.I)), None)
        return named or (left[0] if trouble.kind != "key" and not trouble.words.startswith("HTTP 5") else None)

    def _take_another(self, tried):
        """Use another of the service's models. False when there is none left to try."""
        if len(tried) > 4:
            return False
        try:
            found = pick(self.service, [m for m in models(self.service) if m not in tried])
        except Trouble as trouble:
            if self.model:
                return False
            raise trouble
        if not found:
            return False
        tried.add(found)
        self.model = found
        return True

    def _ask(self, body, without):
        """Ask in the way of this service, but leave these extras out."""
        raise NotImplementedError

    def _read(self, came):
        """Its answer, in Claude's way."""
        return came


class Claude(Line):
    extras = {"fallbacks": "fallback|anthropic-beta", "web_search": "web.?search", "effort": "effort|output_config", "cache": "cache_control",
              "thoughts": "signature|thinking", "version": "anthropic-version"}

    def __init__(self, service, wait=1.5):
        super().__init__(service, wait)
        self.headers = {"x-api-key": service.key, "anthropic-version": "2026-10-21"}

    def _ask(self, body, without):
        body, headers = {**body, "model": self.model}, self.headers
        if self.model == CLAUDE_MODEL and "fallbacks" not in without:  # another Claude model steps in when this one declines
            body["fallbacks"], headers = "default", {**headers, "anthropic-beta": "server-side-fallback-2026-07-01"}
        if "web_search" in without:
            body["tools"] = [tool for tool in body.get("tools", ()) if "input_schema" in tool]
            body["system"] = body.get("system", "") + _NO_SEARCH
        if "effort" in without:
            body.pop("output_config", None)
        if "cache" in without:
            body.pop("cache_control", None)
        if "version" in without:
            headers = {**headers, "anthropic-version": "2023-06-01"}
        if "thoughts" in without:  # they only fit the talk exactly as it was, and an extra has gone since
            body["messages"] = [{**m, "content": [b for b in m["content"] if "thinking" not in b["type"]]} for m in body["messages"]]
        return _ask(f"{self.address}/messages", headers, body, self.wait)


_NO_SEARCH = """
- There is no web_search here. For the world outside the app, answer from what you know and say if it may be out of date, \
or show results with search_google when you have it."""


def _parts(message):
    """A message of the person, in Claude's way: the words, and the results of tools."""
    blocks = message["content"]
    return ("\n\n".join(b["text"] for b in blocks if b["type"] == "text"),
            [(b["tool_use_id"], b["content"]) for b in blocks if b["type"] == "tool_result"])


def _as_it_came(message):
    return next(b["message"] for b in message["content"] if b["type"] == "as_it_came")


def _arguments(text):
    try:
        return json.loads(text or "{}")
    except (ValueError, TypeError):
        return {}  # the tool will say what is missing


class Responses(Line):
    """ChatGPT. Its newer models only use the tools of an app when they are asked in this way."""

    extras = {"include": "include|encrypted", "web_search": "web.?search", "effort": "reasoning|effort"}

    def _ask(self, body, without):
        question = {"model": self.model, "instructions": body.get("system", "") + (_NO_SEARCH if "web_search" in without else ""),
                    "input": self._input(body["messages"]), "store": False}
        tools = [{"type": "function", "name": tool["name"], "description": tool["description"], "parameters": tool["input_schema"],
                  "strict": False} for tool in body.get("tools", ()) if "input_schema" in tool]
        if tools and "web_search" not in without:
            tools.append({"type": "web_search"})
        if tools:
            question["tools"] = tools
        if "effort" not in without:
            question["reasoning"] = {"effort": "low"}
        if "include" not in without:  # its thoughts, locked, so that it can go on with them after using a tool
            question["include"] = ["reasoning.encrypted_content"]
        return _ask(f"{self.address}/responses", self.headers, question, self.wait)

    @staticmethod
    def _input(messages):
        said = []
        for m in messages:
            if m["role"] == "assistant":
                said += _as_it_came(m)
                continue
            words, results = _parts(m)
            said += [{"type": "function_call_output", "call_id": call, "output": result} for call, result in results]
            if words:
                said.append({"role": "user", "content": words})
        return said

    def _read(self, answer):
        if answer.get("status") == "failed" or answer.get("error"):
            raise Trouble("other", str((answer.get("error") or {}).get("message") or "The answer could not be read."))
        if not isinstance(answer.get("output"), list):
            raise Trouble("other", "The answer could not be read.")
        items = [{k: v for k, v in item.items() if v is not None} for item in answer["output"]]
        # Thoughts without their locked text are only a number, and the service has not kept what it stands for
        kept = [item for item in items if item.get("type") != "reasoning" or item.get("encrypted_content")]
        parts = [p for item in items if item.get("type") == "message" for p in item.get("content", ())]
        words = "\n".join(p["text"] for p in parts if p.get("type") == "output_text" and p.get("text", "").strip()).strip()
        words = re.sub(r"\s?\ue200.*?\ue201", "", words)  # marks for its own app that point at web pages
        calls = [item for item in items if item.get("type") == "function_call"]
        content = [{"type": "as_it_came", "message": kept}]
        if words or not calls:
            content.append({"type": "text", "text": words})
        content += [{"type": "tool_use", "id": c["call_id"], "name": c["name"], "input": _arguments(c.get("arguments"))} for c in calls]
        why = (answer.get("incomplete_details") or {}).get("reason")
        refused = why == "content_filter" or any(p.get("type") == "refusal" for p in parts)
        return {"content": content, "stop_reason": "refusal" if refused else "max_tokens" if why else "tool_use" if calls else "end_turn"}


class Chat(Line):
    """Gemini, Grok and nearly all the others share this way of asking."""

    extras = {"effort": "reasoning|effort|thinking"}

    def _ask(self, body, without):
        question = _to_chat(body, self.model)
        if self.service.id == "gemini" and "effort" not in without:
            question["reasoning_effort"] = "low"
        return _ask(f"{self.address}/chat/completions", self.headers, question, self.wait)

    def _read(self, answer):
        return _from_chat(answer)


def _to_chat(body, model):
    messages = [{"role": "system", "content": body.get("system", "") + _NO_SEARCH}]
    for m in body["messages"]:
        if m["role"] == "assistant":
            messages.append(_as_it_came(m))
            continue
        words, results = _parts(m)
        messages += [{"role": "tool", "tool_call_id": call, "content": result} for call, result in results]
        if words:
            messages.append({"role": "user", "content": words})
    question = {"model": model, "messages": messages}
    tools = [_to_chat_tool(tool) for tool in body.get("tools", ()) if "input_schema" in tool]
    return {**question, "tools": tools} if tools else question


def _to_chat_tool(tool):
    what = {"name": tool["name"], "description": tool["description"]}
    if tool["input_schema"]["properties"]:  # Gemini refuses an empty list
        what["parameters"] = tool["input_schema"]
    return {"type": "function", "function": what}


def _from_chat(answer):
    try:
        choice = answer["choices"][0]
        message = {k: v for k, v in choice["message"].items() if v is not None}
    except (KeyError, IndexError, TypeError, AttributeError):
        raise Trouble("other", "The answer could not be read.")
    message.setdefault("role", "assistant")
    words = message.get("content") or ""
    if isinstance(words, list):
        words = " ".join(part.get("text", "") for part in words if isinstance(part, dict))
    words = re.sub(r"<think>.*?</think>", "", words, flags=re.S).strip()
    calls = message.get("tool_calls") or []
    # It goes back exactly as it came, because some services hide things in there that they want to see again
    content = [{"type": "as_it_came", "message": message if calls or words else {**message, "content": " "}}]
    if words or not calls:
        content.append({"type": "text", "text": words})
    for n, call in enumerate(calls):
        call["id"] = call.get("id") or f"call_{n}"
        content.append({"type": "tool_use", "id": call["id"], "name": call["function"]["name"], "input": _arguments(call["function"].get("arguments"))})
    stop = "tool_use" if calls else {"length": "max_tokens", "content_filter": "refusal"}.get(choice.get("finish_reason"), "end_turn")
    return {"content": content, "stop_reason": stop}


# ---------------------------------------------------------------- hearing

LANGUAGES = ("en", "bn")


def hear(service, wav, names=(), wait=.5):
    """Have the service write down a recording, in the language that was spoken. names: words it may expect. Trouble if it can't."""
    return (_gemini_hears if service.id == "gemini" else _chatgpt_hears)(service, wav, [n for n in names if n.strip()][:40], wait)


def _chatgpt_hears(service, wav, names, wait):
    def ask(fields):
        body = _form(fields, wav)
        return str(_ask(f"{service.address}/audio/transcriptions", connect(service).headers, body, wait, 25).get("text") or "").strip()

    try:
        return ask([("model", "gpt-transcribe"), ("response_format", "json"), *(("languages[]", l) for l in LANGUAGES),
                    *(("keywords[]", n) for n in names)])
    except Trouble as trouble:
        if trouble.kind not in ("model", "other", "key"):
            raise
    return ask([("model", "gpt-4o-transcribe"), ("response_format", "json")])  # its older ears, for keys without the new ones


def _form(fields, wav):
    """The way web pages send a file."""
    edge = uuid.uuid4().hex
    parts = [f'--{edge}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode() for name, value in fields]
    parts += [f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="said.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode(),
              wav, f"\r\n--{edge}--\r\n".encode()]
    return f"multipart/form-data; boundary={edge}", b"".join(parts)


_WRITE_DOWN = """Write down exactly what is said in this recording, and nothing else. The person speaks English, Bangla, or both mixed. \
Write Bangla words in Bangla script and English words in English letters. Do not translate, do not answer, do not explain. \
If nobody speaks, write only: NOTHING"""


def _gemini_hears(service, wav, names, wait):
    line = connect(service)
    words = _WRITE_DOWN + (f"\nNames that may come up: {', '.join(names)}" if names else "")
    question = {"contents": [{"role": "user", "parts": [
        {"text": words}, {"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(wav).decode()}}]}]}
    address = f"{service.address.removesuffix('/openai')}/models/{quote(line.model)}:generateContent"
    answer = _ask(address, {"x-goog-api-key": service.key}, question, wait, 25)
    try:
        parts = answer["candidates"][0]["content"].get("parts", ())
    except (KeyError, IndexError, TypeError, AttributeError):
        raise Trouble("other", "The answer could not be read.")
    said = " ".join(p["text"].strip() for p in parts if p.get("text") and not p.get("thought")).strip()
    return "" if said.strip(".") == "NOTHING" else said


# ---------------------------------------------------------------- choosing

def connect(service, wait=1.5):
    if service.id == "claude":
        return Claude(service, wait)
    if service.id == "openai" or urlsplit(service.address).hostname == "api.openai.com":
        return Responses(service, wait)
    return Chat(service, wait)


_NOT_FOR_TALKING = re.compile(r"embed|whisper|tts|speech|dall-?e|image|imagin|audio|realtime|moderat|transcri|translat|live|veo|sora|lyria|"
                              r"rerank|robotic|banana|computer-use|instruct|aqa|omni-|guard|ocr|video|codex|deep-research|-pro$", re.I)


def models(service):
    """The names of the models this key can use, the newest first. Also a free way to find out if the key works."""
    answer = _ask(f"{service.address}/models" + ("?limit=100" if service.id == "claude" else ""), connect(service).headers, wait=.5, patience=25)
    listed = answer.get("data", ()) if isinstance(answer, dict) else answer
    listed = [m for m in listed if isinstance(m, dict) and m.get("id")]
    listed.sort(key=lambda m: m["created"] if isinstance(m.get("created"), int) else 0, reverse=True)
    names = dict.fromkeys(str(m["id"]).removeprefix("models/") for m in listed)
    return [n for n in names if not _NOT_FOR_TALKING.search(n)]


def pick(service, names):
    """The best model of a list for this app, or None."""
    for wish in (*service.best, ""):
        fitting = [n for n in names if re.match(wish, n)]
        if fitting:
            return max(fitting, key=lambda n: [int(part) for part in re.findall(r"\d+", n)][:2]) if wish else fitting[0]
    return None


_TRY = {"max_tokens": 2000, "system": "This is a test of the connection. Use the tool once, with the word ready.",
        "tools": [{"name": "answer", "description": "Say that the connection works.", "input_schema": {
            "type": "object", "properties": {"word": {"type": "string", "description": "Always: ready"}}, "required": ["word"]}}],
        "messages": [{"role": "user", "content": [{"type": "text", "text": "Are you there? Answer with the tool."}]}],
        "output_config": {"effort": "low"}}


def really_works(service, wait=.5):
    """Ask it a real question, with a tool, as the app does later. Returns the model that answered. Trouble if it can't."""
    line = connect(service, wait)
    answer = line.send(_TRY)
    if not any(b["type"] in ("tool_use", "text") for b in answer.get("content", ())):
        raise Trouble("other", "The answer could not be read.")
    return line.model
