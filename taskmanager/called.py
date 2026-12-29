"""The assistant has a name, Bolt. People say it before or after what they want: "Hey Bolt, what are my tasks?"

Ears often write something that sounds like it, such as "hey bold" or "হেই বোল্ড". After a "hey" that is the name too.
"""

import re

_CALL = r"(?:hey|hay|hei|hi|hello(?=\W+\w+\W+\w)|ok|okay|oh|yo)"
_LIKE = r"(?:bolt|bolts|bold|boult|bolte|bohlt|boalt|volt|vault|bult|balt|bolded|bot|boat|both|bought|bowl|bald|walt)"
_NOT_A_CALL = r"(?!\s+(?:the|a|an|it|on|cutters?|is|are|was|of|down|up|and|or)\b)"
_BEFORE = re.compile(rf"^(?:{_CALL}[\s,!.]+(?:{_CALL}[\s,!.]+)?{_LIKE}\b|bolt\b{_NOT_A_CALL})(?:['’]s\b)?[\s,!.?:;-]*", re.I)
_SMALL_TALK = (r"(?:hello|hi|hey|good (?:morning|afternoon|evening|night|day)|thanks?|thank you|many thanks|thanks a lot|bye|good ?bye|bye bye|see you|yes|yeah|no|okay|ok|"
               r"sure|sorry|please|well done|good job|great|nice|how are you(?: doing| today)*|are you there|i love you|salam|assalamu ?alaikum)")
_AFTER = re.compile(rf"^(?:(?P<said>.*\S)\s*,\s*bolt|(?P<small>{_SMALL_TALK})\s+bolt)[\s!.?]*$", re.I | re.S)

_BN_CALL = r"(?:হেই|হে|হেয়|এই|এ|হ্যালো|হাই|হায়|ওহে|ওকে|আচ্ছা|ও)"
_BN_LIKE = r"(?:বোল্ট|বোল্ড|বোলট|বোলড|বল্ট|বল্টু|ভোল্ট|বোল্ট্‌?)"
_END = r"(?![\u0980-\u09ff])"
_BN_BEFORE = re.compile(rf"^(?:{_BN_CALL}[\s,!।]+(?:{_BN_CALL}[\s,!।]+)?{_BN_LIKE}{_END}|বোল্ট{_END}(?!\s+কে{_END}))[\s,!।?-]*")
_BN_AFTER = re.compile(r"^(?P<said>.*\S)(?<!^তুমি)(?<!^আপনি)(?<!^তুমি কি)(?<!^আপনি কি)[\s,]+বোল্ট[\s!।?]*$", re.S)


def without_name(text):
    """What they want, without the name they called. "" when they only called it."""
    text, before = text.strip(), None
    while text != before:
        before, text = text, _BN_BEFORE.sub("", _BEFORE.sub("", text, count=1), count=1)
    m = _AFTER.match(text) or _BN_AFTER.match(text)
    return (m["said"] or m.groupdict().get("small") or "").rstrip(" ,") if m and text else text


def is_called(text):
    """Did they say its name and nothing else?"""
    return bool(text.strip()) and not without_name(text)
