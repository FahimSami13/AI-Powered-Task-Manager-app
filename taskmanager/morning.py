"""Understands "read out my tasks every morning" and "stop reading my tasks in the morning", in English and Bangla."""

import re

from . import bangla, lang
from .understand import Command, tidy
from .when import pull_when

_OFF = r"\b(?:stop|don'?t|do not|no more|turn(?: it)? off|switch(?: it)? off|disable|cancel|quit|never|no need|not|without|deactivate)\b"
_NEWS = r"\bmorning (?:reading|read-?outs?|briefings?|brief|summary|report|announcements?|task list|tasks|list|updates?)\b"
_SWITCH = r"\b(?:turn|switch|enable|disable|start|stop|cancel|activate|deactivate|want|need|like|pause)\b"
_EVERY = r"\b(?:(?:every|each) (?:single )?(?:morning|day)|every ?day|daily|(?:in|of) the mornings?|mornings)\b"
_ALWAYS = r"\b(?:every|each|everyday|daily|mornings|always|again|start)\b"
_SAY = r"\b(?:read|reading|tell|telling|say|saying|speak|speaking|list|listing|announce|announcing|give|giving|remind|reminding|go|going)\b"
_WHAT = (r"\b(?:(?:all|of|the|my|our|today'?s|day'?s|daily|full|whole|entire) )*(?:tasks?(?: list)?|to-?dos?(?: list)?|day|schedule|agenda|plans?|jobs|things to do)\b|"
         r"\bwhat(?:ever)? (?:i|we) (?:have|need|got|must|should|am)(?: got)?(?: to do| to get done)?\b|\bwhat(?:'s| is) (?:on|due|planned|there)\b")
_FILLER = set("please can could you would will bolt hey ok okay i we want wanna need like to me us out loud aloud loudly for just always automatically by yourself from now on "
              "and the start keep also app is it closed even when if do that this any more anymore about through all of a my everything everyday today have should be so again".split())

_BN_OFF = r"(?<!\S)(?:না|বন্ধ|বাদ|নেই|নাই|থামাও|থামান)(?!\S)"
_BN_EVERY = r"(?<!\S)(?:প্রতিদিন|রোজ|প্রত্যেক ?দিন|প্রতি দিন|প্রতি|প্রত্যেক|রোজকার)(?!\S)"
_BN_MORNING = r"(?<!\S)(?:সকালে|সকালবেলা|সকাল|ভোরে|সকালের)(?!\S)"
_BN_SAY = r"(?<!\S)(?:(?:পড়ে |পরে |পড়ে )?(?:শো|শু)না\S*|(?:পড়|পড়)\S*|(?:বল|জানি?|জানা)\S*(?: দাও| দিও| দিন| দিবে?| দেবে?| দিয়ো| দেওয়া| দিতে)?|মনে করি\S+(?: দাও| দিও| দিন| দেবে?| দিবে?)?)(?!\S)"
_BN_WHAT = r"(?<!\S)(?:(?:কাজ|টাস্ক|তালিকা|লিস্ট)(?:গুলো|গুলি|গুলা|টা|টি|ের|ের কথা|গুলোর|গুলোর কথা)?|কী কী(?: কাজ)?(?: আছে)?|কী কাজ(?: আছে)?)(?!\S)"
_BN_FILLER = set("আমার আমাকে আমাদের আমি তুমি আপনি সব সবগুলো সকল সারা দিনের দিন আজকের আজ ওই ঐ সেই আর এখন থেকে করে করো করুন কর দাও দিও দিন হবে লাগবে দরকার যেন একটু প্লিজ বোল্ট জোরে নিজে "
                 "নিজে থেকেই অ্যাপ অ্যাপ বন্ধ থাকলেও চাই চালু শুরু আবার যা আছে কী কি ও এর কথা টা তালিকা লিস্ট".split())


def read(text, now):
    """Command("morning", on=…, time=…), or None when it is about something else."""
    return _bangla(text, now) if lang.of(text) == "bn" else _english(text, now)


def _english(text, now):
    said = " " + tidy(text).lower() + " "
    if re.search(_NEWS, said) and re.search(_SWITCH, said):
        left = re.sub(rf"{_NEWS}|{_SWITCH}|{_OFF}|{_EVERY}", " ", said)
        return _asked(left, _FILLER | {"off", "more", "no"}, _is_off(_OFF, said), None)
    if not re.search(_EVERY, said) or not re.search(_SAY, said) or not re.search(_WHAT, re.sub(_EVERY, " ", said)):
        return None
    off = _is_off(_OFF, said)
    if not (off or re.search(_ALWAYS, said)) or re.search(r"\bremind (?:me|us) to\b", said):  # "read my tasks in the morning" may be a question
        return None
    when = pull_when(text, now)
    at = when.time if re.search(r"\d|\b(?:at|by) (?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|half|quarter)\b", said) else None
    if at and at.hour >= 12 and not re.search(r"\b(?:[ap]\.?m\.?|noon|afternoon|evening|night)\b", said):
        at = at.replace(hour=at.hour - 12)
    left = " " + tidy(when.rest if at else said).lower() + " "
    left = re.sub(rf"{_EVERY}|{_OFF}", " ", left)
    return _asked(re.sub(rf"{_WHAT}|{_SAY}", " ", left), _FILLER, off, at)


def _bangla(text, now):
    said = " " + bangla.tidy(text) + " "
    when = bangla.pull_when(text, now)
    at = when.time if re.search(r"[\d০-৯]|টায়|টার", said) else None
    morning = re.search(_BN_MORNING, said)
    off = _is_off(_BN_OFF, said)
    if not (re.search(_BN_EVERY, said) and (morning or at) or morning and off) or not re.search(_BN_SAY, said) or not re.search(_BN_WHAT, said):
        return None
    if re.search(r"কী |কি |কয়টা|কতগুলো", said) and not re.search(_BN_EVERY, said):
        return None
    left = " " + bangla.tidy(when.rest) + " " if at else said
    for gone in (_BN_EVERY, _BN_MORNING, _BN_OFF, _BN_WHAT, _BN_SAY):
        left = re.sub(gone, " ", left)
    return _asked(left, _BN_FILLER, off, at)


def _is_off(words, said):
    return len(re.findall(words, said)) % 2 == 1  # "don't stop reading" means go on


def _asked(left, filler, off, at):
    """Only when nothing else is in it: "read me the news about my tasks every morning" is not for us."""
    if any(word not in filler for word in re.findall(r"[^\s,.]+", left)):
        return None
    return Command("morning", on=not off, time=None if off else at)
