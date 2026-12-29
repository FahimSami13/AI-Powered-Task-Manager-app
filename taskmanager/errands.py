"""Finds the things to do with the phone itself in a sentence: Google, Maps, a call, another app, the calendar."""

import re
from collections import namedtuple

from . import lang
from .bangla import plain

# kind: google, way, map, calendar, call, message or app. words: what to write in a message. sure: it can hardly mean anything else,
# so "google the weather tomorrow" is a search and not a task for tomorrow.
Errand = namedtuple("Errand", "kind what sure words", defaults=("",))

_PLEASE = r"(?:(?:please|can you|could you|will you|hey)\s+)*"
_WHOM = r"(?!(?:me|us|you|him|her|them|it|everyone|everybody|bolt|the|a|an|to)\b)(?P<what>(?:my )?[\w'-]+)"
_SAYS = r"(?:(?:that|saying|and say|and tell (?:him|her)(?: that)?)[ :,]+(?P<words>.+)|(?P<words2>(?:i|i'm|i'll|i've|we|we're|it|it's|he|she|they|the|my|our|please)\b .+))"
_ENGLISH = (
    ("message", True, rf"(?:tell|text|message|sms|inform) {_WHOM} {_SAYS}"),
    ("message", True, rf"(?:send|write)(?: a| an)? (?:text(?: message)?|message|sms) to {_WHOM} {_SAYS}"),
    ("message", True, rf"(?:send|write) {_WHOM}(?: a| an)? (?:text(?: message)?|message|sms) {_SAYS}"),
    ("message", True, rf"let {_WHOM} know {_SAYS}"),
    ("calendar", True, r"(?:what(?:'?s| is| do i have)|show me|read|check|tell me) (?:what(?:'?s| is) )?(?:up |there )?(?:on |in )?"
                       r"(?:my |the )?(?:phone(?:'?s)? |google )?calendar(?P<what>.*)"),
    ("calendar", True, r"(?:do i have )?any (?:events?|meetings?|appointments?)(?P<what>.*)"),
    ("google", True, r"(?:google|search (?:on )?google for|(?:search|look) (?:online |the (?:web|internet) )?for|search) (?P<what>.+)"),
    ("google", True, r"(?:search|look up|find) (?P<what>.+?) (?:on|in) (?:google|the (?:web|internet)|online)"),
    ("way", True, r"(?:show me |give me |get |find )?(?:the )?(?:way|directions?|route) to (?P<what>.+)"),
    ("way", True, r"(?:how (?:do|can) i (?:get|go) to|navigate to|take me to) (?P<what>.+)"),
    ("map", True, r"where(?:'?s| is) (?P<what>.+)"),
    ("call", False, r"(?:call|dial|phone|ring|make a (?:phone )?call to) (?:up )?(?P<what>.+?)(?: (?:right )?now)?"),
    ("app", False, r"(?:open|launch|start) (?:the )?(?P<what>.+?)(?: app)?"),
)
_DO = r"(?:করো|কর|করুন|দাও|দে|দিন|দিও)"
_BANGLA = (
    ("message", True, r"(?P<what>\S+?(?: \S+?)?)\s?কে\s+(?:(?:একটা\s+)?(?:মেসেজ|এসএমএস|টেক্সট)\s+(?:দাও|করো|পাঠাও|লেখো|লিখো)|জানিয়ে\s+(?:দাও|দিও)|জানাও|বলে\s+(?:দাও|দিও))\s+(?:যে\s+)?(?P<words>.+)"),
    ("calendar", True, r"(?P<what>.*?)\s*(?:আমার\s+)?(?:ফোনের\s+)?(?:ক্যালেন্ডারে|ক্যালেন্ডার)\s+(?:কী|কি)(?:\s+(?:কী|কি))?(?:\s+(?:আছে|আছে\s+বলো))?"),
    ("google", True, r"(?:গুগলে|গুগল|ইন্টারনেটে|নেটে|অনলাইনে)\s+(?P<what>.+?)\s+(?:খুঁজে|খোঁজ|সার্চ|বের)\s*(?:" + _DO[3:-1] + r"|দেখাও|দেখো|বলো)"),
    ("google", True, r"(?P<what>.+?)\s+(?:গুগলে|গুগল|ইন্টারনেটে|নেটে|অনলাইনে)\s+(?:(?:খুঁজে|খোঁজ|সার্চ|বের)\s*(?:" + _DO[3:-1] + r"|দেখাও|দেখো)|খোঁজো|খুঁজো|দেখাও|দেখো)"),
    ("way", True, r"(?P<what>.+?)\s+(?:যাওয়ার|যাবার)\s+(?:রাস্তা|পথ|উপায়)(?:\s+(?:দেখাও|বলো|কী|কি|কোনটা))?"),
    ("way", True, r"(?P<what>.+?)\s+(?:কীভাবে|কিভাবে|কেমনে)\s+(?:যাব|যাবো|যাওয়া\s+যায়)"),
    ("map", True, r"(?P<what>.+?)\s+(?:কোথায়|কোনদিকে)(?:\s+(?:আছে|দেখাও))?"),
    ("call", False, r"(?:এখন\s+|এখনই\s+)?(?P<what>.+?)\s*(?:কে|র কাছে)\s+(?:এখন\s+|এখনই\s+)?(?:একটা\s+|একটু\s+)?(?:কল|ফোন|ডায়াল)\s*(?:" + _DO[3:-1] + r"|লাগাও)"),
    ("app", False, r"(?P<what>.+?)\s*(?:অ্যাপ|এপ)?(?:টা|টি)?\s+(?:খোলো|খোল|খুলুন|খুলো|খুলে\s+দাও|ওপেন\s+করো|চালাও)"),
)


def find(text):
    """The errand in this sentence, or None."""
    text = re.sub(r"\s+", " ", text).strip(" .!?।,")
    if lang.of(text) == "bn":
        text = plain(text)
        for kind, sure, pattern in _BANGLA:
            m = re.fullmatch(plain(pattern), text)
            if m:
                return _found(kind, sure, m)
        return None
    text = re.sub(r"[’‘]", "'", text)
    text = re.sub(r"[ ,]+please$", "", re.sub("^" + _PLEASE, "", text, flags=re.I), flags=re.I)
    for kind, sure, pattern in _ENGLISH:
        m = re.fullmatch(pattern, text, re.I)
        if m:
            return _found(kind, sure, m)
    return None


def _found(kind, sure, m):
    said = m.groupdict()
    return Errand(kind, m["what"].strip(), sure, (said.get("words") or said.get("words2") or "").strip())
