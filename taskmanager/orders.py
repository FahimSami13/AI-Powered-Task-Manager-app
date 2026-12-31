"""Orders: "add a task talk to CO in the office section", and "delete the last added task".

An order has a name in it, and around the name there are words that say what to do, where and when. People say them in
any order, and ears get some of them wrong. Here all of that is taken off, so that only the name becomes the task.

    repaired("at a task talk to CO")                      -> "add a task talk to CO"
    read("add a task in office talk to CO", ...)          -> Command("add", "Talk to CO", section=Office)
    the_last("move the last added task to personal")      -> Last("move it to personal", 1, True)
"""

import re
from collections import namedtuple
from dataclasses import replace

from . import bangla, bangla_sense, lang, sense
from .bangla import plain
from .match import best, like
from .understand import Command, capital, tidy, understand
from .when import pull_when


def _whole(pattern, text):
    return re.fullmatch(pattern, text, re.I)


# ---------------------------------------------------------------- what the ears get wrong

_NOUN = r"(?:tasks?|to-?dos?|reminders?)"
_SMALL = r"(?:(?:an?|one|another|the|new|my|this|small|quick) )"
VERBS = sense.VERBS | {"go", "find", "check", "finish", "plan", "report", "tell", "ask", "make", "present", "review", "change", "show", "open", "start", "talk", "speak", "discuss", "look", "search", "help", "see", "complete", "move", "remove", "turn", "set"}
_VERB = "|".join(sorted((sense.VERBS - sense._NOT_ALONE) | {"go", "find", "check", "finish", "plan", "report", "tell", "ask", "book", "call", "phone", "make", "present", "review", "talk", "speak", "discuss"}))
_AS_ADD = r"(?:at|ad|aad|edd|had|hat|adds|added|adding|app|act|odd|ed|adda|i'd|id|add add|and add|at the|edit|audit|attach)"
_LIKE_BOLT = r"(?:bolt|bolts|bold|boult|bolte|bohlt|boalt|volt|vault|bult|balt|bolded|bot|boat|both|bought|bowl|bald|walt)"
_ORDER = r"(?:add|at|and|create|make|delete|remove|deleted|cancel|open|show|move|mark|rename|remind|put|set)"
_THINKING = r"(?:um+|uh+|erm*|hmm+)"
_REPAIRS = [(re.compile(pattern, re.I), new) for pattern, new in (
    (rf"^(?:(?:{_THINKING}|first(?:ly)?(?: of all)?|like|well)[\s,.]+)+(?=(?:{_ORDER}|remind) \S)", ""),
    (rf"^(?:(?:so|and|okay|ok|well|hey|hi|now|please)[\s,]+)*{_LIKE_BOLT}[\s,.!]+(?=(?:(?:can|could|will|would) you |please )*{_ORDER} (?:an?|the|my|one|new|last|me|task|all|this|that)\b)", ""),
    (rf"^(?:(?:so|okay|ok|well|now|please|yes|no)[\s,]+)*{_LIKE_BOLT}[\s,.!]+(?=(?:can|could|will|would) you )", ""),
    (rf"^(?:and|{_AS_ADD}) (?={_SMALL}{{0,3}}(?:\w+ )?{_NOUN}\b[\s,.:;-]+\S)", "add "),
    (rf"^(?!.*\b(?:done|finished|completed?|over)$)(?=(?:an? )?(?:new )?(?:task|reminder)[\s,.:;-]+(?:(?:called|named|to|for me)\s+)?(?:{_VERB})\b)", "add "),
    (rf"^(?P<a>(?:add|create|make|insert) (?:{_SMALL})?)(?:tusks?|desks?|dusk|tasc|asks?|tasked|tax|disk)[\s,.:;-]+(?=(?:{_VERB}) \S)", r"\g<a>task "),
    (rf"\band (?=(?:another|one more|a second|also an?|an? new) (?:new )?{_NOUN}\b)", "and add "),
    (r"^(?:dilute|dilate|deleted|deletes|deleting|delight|the lead|do lead|delete it|the leads?|elite|deletion|the late|dilip)[\s,]+(?=(?:(?:the|my|this|that) )?(?:very )?(?:last|lost|lasted|latest|recent|recently|previous|newest|task|added)\b)", "delete "),
    (r"^(?:removed|remote|remover|removing|remove it)[\s,]+(?=(?:(?:the|my|this|that) )?(?:very )?(?:last|lost|lasted|latest|recent|recently|previous|newest|task|added)\b)", "remove "))]


_BN_DO = r"(?:করে (?:দাও|দিন|দিও|দেও|রাখো|রাখুন|ফেলো|নাও)|করো|করুন|কর|করেন)"
_BN_NAMED = r"(?:(?:যার|যেটার|এটার|কাজটার|টাস্কটার|কাজের|টাস্কের) )?(?:নাম(?:টা)?(?: (?:হলো|হল|হচ্ছে|হবে|দাও|দিও|হইলো|রাখো))?|(?:সেটা |কাজটা |টাস্কটা )?(?:হলো|হচ্ছে))"
_BN_NEW = rf"(?:(?:একটা|একটি|আরেকটা|আরেকটি|নতুন) )*(?:কাজ|টাস্ক) (?:(?:যোগ|অ্যাড|এড|তৈরি|যুক্ত) {_BN_DO}|বানাও|বানিয়ে (?:দাও|দিন|দিও))"
_BN_REPAIRS = [(re.compile(plain(pattern)), plain(new) + " " * new.endswith(" ")) for pattern, new in (
    (rf"^(?:(?:আমাকে|আমার|আমার জন্য|তুমি) )*(?:দুইটা|দুটো|দুইটি|দুটি|তিনটা|তিনটি|চারটা|চারটি|পাঁচটা|পাঁচটি|কয়েকটা|এই|কিছু)(?: নতুন)? (?:কাজ|টাস্ক|কাজগুলো|টাস্কগুলো) (?:যোগ|অ্যাড|এড|যুক্ত) {_BN_DO}[\s,।:-]+(?P<r>\S.*(?:,| আর | এবং | ও ).*?)[\s।]*$", r"\g<r> যোগ করো"),
    (rf"(?<!\S)(?:(?:আমাকে|আমার|আমার জন্য|তুমি) )*(?:(?:একটা|একটি|আরেকটা|আরেকটি|আরও একটা|আরো একটা|নতুন) )+(?P<n>কাজ|টাস্ক|রিমাইন্ডার) (?:যোগ|অ্যাড|এড|তৈরি|যুক্ত|সেট) {_BN_DO}[\s,।:-]+(?:{_BN_NAMED}[\s,।:-]+)?(?=\S+ \S)", r"একটা কাজ যোগ করো "),
    (rf"^(?P<a>{_BN_NEW} [\s,।:-]*)(?:(?:যার|যেটার|এটার|কাজটার|টাস্কটার) )?নাম(?:টা)?(?: (?:হলো|হল|হচ্ছে|হবে|দাও|দিও))?[\s,।:-]+(?=\S)", r"\g<a>"),
    (rf"^(?P<a>{_BN_NEW} \S.*?) (?:নামে|নাম দিয়ে)$", r"\g<a>"),
    (rf"^(?P<r>\S.*?) (?:নামে|নাম দিয়ে|নামের) (?P<p>\S+ (?:সেকশনে|তালিকায়|লিস্টে|বিভাগে|প্রজেক্টে) )?{_BN_NEW}(?P<w>(?: .+)?)$", r"\g<p>\g<r> যোগ করো\g<w>"))]


def repaired(text):
    """An order with the words that were heard wrong put right, and the Bangla one in its plainest form. The same text when there is nothing to do."""
    if lang.of(text) == "bn":
        said = plain(" ".join(text.split()))
        fixed = said
        for old, new in _BN_REPAIRS:
            fixed = old.sub(new, fixed, count=1)
        return fixed if fixed != said else text
    said = " ".join(text.split())
    fixed = said
    for old, new in _REPAIRS:
        fixed = old.sub(new, fixed, count=1)
    return fixed if fixed != said else text


# ---------------------------------------------------------------- the last one

Last = namedtuple("Last", "text many sure")  # the sentence with "it" or "them" instead, how many are meant, and was "added" said too

_LAST_WORD = r"(?:last|lost|lasted|latest|most recent|recent|newest|previous|final)"
_ADDED = r"(?:added|add|ad|adding|edit|edited|created|made|entered|saved|written|had|at|and)(?: an?)?"
_THING = r"(?:tasks?|ones?|things?|items?|entry|entries|reminders?|to-?dos?)"
_NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "2": 2, "3": 3, "4": 4, "5": 5, "couple of": 2, "couple": 2}
_WHO_ADDED = (r"(?: (?:that |which )?(?:i|you|we)(?: have| had)?(?: just| recently| last)? (?P<w>added|add|created|made|said|told you|gave you|put(?: in)?|wrote|saved|entered|asked for|asked you to add)"
              r"(?: (?:just now|right now|now|today|a moment ago|before|last|recently|for me|there|in|earlier))*)")
_LAST = (rf"(?:(?:the|my|that|this|your) )?(?:very )?(?:(?:{_LAST_WORD})(?: (?P<n>{'|'.join(_NUMBERS)}))?(?: (?P<a>{_ADDED}))?(?: {_THING}{_WHO_ADDED}?)?"
         rf"|(?:just|recently|newly|lastly|that) (?P<a2>added|created|made)(?: {_THING})?"
         rf"|(?:{_THING}|what|whatever)(?: that| which)? (?:i|you|we)(?: have| had)?(?: just| recently| last)? (?P<w2>added|created|made|said|put in|entered|saved)(?: (?:just now|last|right now|now|recently|a moment ago|before))*)")
_THAT_TASK = r"(?:that|this|the same) (?:task|one|thing|item|reminder)"
_NO_MATTER = r"(?:(?:no|nope|wait|sorry|oh|oops|ok|okay|and|now|then|please|actually|hey|just|yes|well)[\s,.!]+)*"
_DEED = (r"(?:delete|remove|erase|cancel|discard|scrap|trash|undo|clear|drop|get rid of|take (?:back|off|out)|throw away|move|shift|put|change|edit|update|rename|reschedule|postpone|push|delay|"
         r"mark|tick(?: off)?|check(?: off)?|finish|complete|repeat|make|set|i (?:have |just )*(?:finished|done|completed|did)|i do not need|i don't need)")
_AFTER_IT = r"(?=$|[\s,.!?]*$| (?:to|as|from|for|by|on|at|in|into|under|is|and|please|done|off|out|back|every|daily|weekly|tomorrow|today|now|will you|too)\b|,)"
_WAS_WRONG = (r"(?:(?:sorry|oh|oops|no|wait)[\s,]+)*(?:(?:(?:i|you|we)(?: have)? (?:added|did|put|made|saved)(?: (?:it|that|this|that one|the task|the last one|the wrong (?:one|task|thing)))?(?: in)? (?:by mistake|wrong|wrongly|incorrectly|accidentally|by accident))"
              r"|(?:(?:that|it|this) (?:was|is) |that's |it's )?(?:an? |the |my )?(?:mistake|accident|wrong (?:task|one|name|thing))|(?:that|it) was (?:added )?(?:by mistake|wrong)|i (?:did not|didn't) (?:mean|want) to add (?:that|it|this)(?: one| task)?|by mistake)")
_WHICH_LAST = (r"(?:(?:what|which)(?: one| task| thing)?(?: is| was| did|'s)?|(?:tell|show|read|give)(?: me)?(?: out)?|do you (?:know|remember))[\s,]*(?:what |which )?(?:(?:is|was) )?"
               rf"(?:{_LAST}(?: (?:is|was))?|(?<=was )(?:that|the|this) task(?: again)?(?: called)?|(?<=which )task (?:was|is) (?:that|it)|(?:task )?(?:i|we|you)(?: have)? (?:just )?add(?:ed)? (?:last|just now|recently)|(?:task )?(?:did )?(?:i|we|you) (?:just )?add(?:ed)? (?:last|just now|recently|before))")

_BN_ADD = r"(?:added|add|যোগ|অ্যাড|এড|অ্যাডেড|এডেড|যুক্ত|সেভ|লেখা|তৈরি)"
_BN_THING = r"(?:কাজ|টাস্ক|রিমাইন্ডার|আইটেম|জিনিস)"
_BN_LAST = (rf"(?:আমার |ওই |ঐ |এই )?(?:(?:সর্বশেষ|সবশেষ|সবশেষে|সর্বশেষে|সবার শেষের|শেষ|শেষে|শেষের|লাস্ট|লাস্টের|last|latest|আগে(?= (?:যোগ|অ্যাড|এড))|একটু আগের|একটু আগে|এইমাত্র|এই মাত্র|মাত্র|আগের)(?: (?:যে(?:টা|টি|ই)?(?: {_BN_THING}(?:টা|টি)?)?))?"
            rf"(?: (?P<a>{_BN_ADD})(?: (?:করা|করেছি|করেছো|করেছ|করলাম|করলে|করছি|হওয়া|হয়েছে|করেছেন|করলেন))?)?(?: (?:সেই|সে|ওই) ?)? ?(?P<t>{_BN_THING})?(?: ?(?P<e>টা|টি|টার|টির|টাকে|টিকে|সেটা|ওটা|সেটাকে))?(?: (?:সেটা|ওটা|সেটাকে))?)")
_BN_DEED = r"(?:মুছে|মোছো|মুছো|ডিলিট|বাদ|বাতিল|ক্যানসেল|ক্যান্সেল|সরাও|সরিয়ে|রিমুভ|হয়ে গেছে|করেছি|করে ফেলেছি|কমপ্লিট|ডান|টিক|নাম|কাল|আজ|পরশু|আগামী|\d|সকাল|বিকাল|বিকেল|রাত|সন্ধ্যা|দুপুর|অফিস|ব্যক্তিগত|প্রতিদিন)"


def _last_in_bangla(text):
    said = plain(bangla_sense.simple(text))
    if _whole(plain(r"(?:(?:না|সরি)[\s,]+)*(?:(?:এটা|ওটা|এইটা|এ কথা|এই কথা|আমি|তো) )+(?:বলিনি|বলি নাই|বলিনাই|বলি নি|চাইনি|চাই নাই)"), said):
        return Last(plain("এটা ভুল হয়েছে"), 0, True)
    said = re.sub(plain(r"^(?:(?:না|আচ্ছা|ওকে|ঠিক আছে|এখন|তাহলে)[\s,]+)+(?=\S+ \S)"), "", said)
    if _whole(plain(rf"(?:{_BN_LAST}|(?:শেষ|লাস্ট|শেষে|সবশেষে|সর্বশেষ|এইমাত্র|একটু আগে)) ?(?:কোন(?:টা| {_BN_THING}(?:টা|টি)?)?|কী|কি)(?: {_BN_THING}(?:টা|টি)?)?(?: (?:ছিল|ছিলো|{_BN_ADD} (?:করেছি|করলাম|করেছো|করেছ|করলে|করেছিলাম|করছি)))?"), said):
        return Last("", 1, True)
    m = re.match(plain(rf"{_BN_LAST}\s+(?={_BN_DEED})"), said)
    if m and (m["a"] or m["t"] or m["e"]):
        return Last(plain("এটা") + " " + said[m.end():], 1, bool(m["a"]))


def the_last(text):
    """What they say about the task that was added last. Its text is "" when they ask which one that was. None for anything else."""
    if lang.of(text) == "bn":
        return _last_in_bangla(text)
    said = sense.simple(text)
    if _whole(_WHICH_LAST, said):
        return Last("", 1, True)
    if _whole(_WAS_WRONG, said):
        return Last("that is wrong", 0, True)
    m = re.match(rf"{_NO_MATTER}(?P<deed>{_DEED}) (?P<last>{_LAST}|{_THAT_TASK}){_AFTER_IT}", said, re.I)
    if m:
        rest = said[m.end():]
        deed = m["deed"].lower()
        if _whole(_THAT_TASK, m["last"]):  # the one they spoke about
            return Last(f"{m['deed']} it{rest}", -1, False)
        if rest.strip(" ,.!?").lower() in ("from my list", "from the list", "please", "now", "too"):
            rest = ""
        text = "undo" if deed == "undo" and not rest else f"{'delete' if deed in ('undo', 'clear', 'discard', 'trash') else m['deed']} {{}}{rest}"
    else:
        m = _whole(rf"{_NO_MATTER}(?P<last>{_LAST})[\s,]+(?:please |just |should be |must be |has to be )?(?P<deed>delete|remove|cancel|erase|deleted|removed|cancelled)(?: (?:it|that|please|now|from (?:my|the) (?:list|tasks)))*", said)
        if not m:
            return None
        text = "delete {}"
    many = _NUMBERS.get((m["n"] or "").lower(), 1)
    return Last(text.format("them" if many > 1 else "it"), many, bool(m["a"] or m["a2"] or m["w"] or m["w2"]))


def newest(many):
    """The name for the last few, as long as nobody has looked up which ones those are."""
    return f"the last {many}"


def how_many(title):
    """How many of the newest tasks that name stands for, or 0 when it is an ordinary one."""
    m = re.fullmatch(r"the last (\d)", title)
    return int(m[1]) if m else 0


def is_order(text):
    """Is it something to do with what is on the list already, and no name for a new task?"""
    said = plain(text) if lang.of(text) == "bn" else sense.simple(text)
    return re.match(rf"{_NO_MATTER}(?:delete|deleted|remove|removed|erase|undo|cancel|discard|get rid of|rename)\b", said, re.I) is not None \
        or re.search(rf"\b{_LAST_WORD} (?:{_ADDED} )?{_THING}\b.*\b(?:delete|remove|cancel|erase|undo)", said, re.I) is not None or re.search(plain(r"(?:মুছে|ডিলিট|রিমুভ|ক্যানসেল)(?!\S)"), said) is not None


# ---------------------------------------------------------------- the places

Place = namedtuple("Place", "kind group name")  # "section" or "project", the one they have, or the name of one that they do not have

_AT = r"(?:in|to|into|under|inside|within|for|on|at|of|from|onto)"
_IN = r"(?:in|into|under|inside|within)"
_THE = r"(?:(?:the|my|our|a|an|this|that|same|existing) )*"
_SECTION, _PROJECT = r"(?:section|category|folder|group|tab)s?", r"projects?"
_GROUP_NOUN = rf"(?:(?P<sec>{_SECTION})|(?P<pro>{_PROJECT})|(?P<list>list))"
_NOT_A_NAME = (rf"(?!(?:{_AT}|and|or|the|a|an|my|our|this|that|with|called|named|section|category|project|list|tasks?|to-?do|new|add|put|create|make|same|it|me|about|talk|call|buy|what|which|who|"
               r"when|where|how|show|all|any|some|no|not|each|every|these|those|your|his|her|their|is|are|do|does|has|have|i|we|you|normal|regular|other|only)\b)")
_OTHER = rf"(?P<other>{_NOT_A_NAME}[^\s,.:;]+(?: {_NOT_A_NAME}[^\s,.:;]+){{0,2}}?)"
_THERE = r"(?:it|there|that|this|(?:the|that|this)(?: same| new)? (?:section|project|one))"


def _names(groups):
    """{the name in small letters: the group}, in both languages."""
    return {name.casefold(): g for g in groups for name in (lang.group_name(g), g.name)}


def _known(mine):
    names = sorted({*_names(mine.projects), *_names(mine.sections)}, key=len, reverse=True)
    return rf"(?P<known>{'|'.join(re.escape(x).replace(chr(92) + ' ', ' ') for x in names)})" if names else r"(?P<known>(?!))"


def _place_named(name, noun, mine):
    """The one they have that is called like this. noun: "section", "project" or ""."""
    name = name.strip(" ,.:;").casefold()
    kinds = (("project", mine.projects), ("section", mine.sections))
    for sure in (True, False):
        for kind, groups in sorted(kinds, key=lambda x: x[0] != (noun or "section")):
            if sure and name in _names(groups):
                return Place(kind, _names(groups)[name], "")
            if not sure and (found := _nearly(name, groups, noun == kind == "project")):
                return Place(kind, found, "")
    return None


def _nearly(name, groups, a_part):
    """"the house project" is House move, and "web site" is Website."""
    said = name.split()
    for g in groups:
        theirs = g.name.casefold().split()
        if len(said) == len(theirs) and all(like(a, b) >= .75 for a, b in zip(said, theirs)) or like("".join(said), "".join(theirs)) >= .85:
            return g
    fits = [g for g in groups if a_part and all(any(like(w, x) >= .75 for x in g.name.casefold().split()) for w in said)]
    return fits[0] if len(fits) == 1 else None


def _which(m, mine):
    """The Place of a match, or None."""
    parts = m.groupdict()
    noun = "project" if parts.get("pro") else "section" if parts.get("sec") else ""
    if parts.get("there"):
        kind = "project" if "project" in parts["there"] else "section" if "section" in parts["there"] else ""
        there = [x for x in (mine.there, mine.here and Place("project", mine.here, "")) if x and kind in ("", x.kind)]
        return there[0] if there else None
    name = parts.get("known") or parts.get("other")
    found = _place_named(name, noun, mine)
    if found or parts.get("known"):
        return found
    return Place(noun or "section", None, capital(name.strip(" ,.:;"))) if noun or parts.get("list") else None


def _place_in_front(rest, mine):
    """(the Place that rest begins with, what comes after it), or None."""
    known = _known(mine)
    for pattern in (rf"(?:{_AT} )?{_THE}(?P<sec>section)s? (?:called |named |of )?(?:{known}|{_OTHER})\b", rf"(?:{_AT} )?{_THE}(?P<pro>project)s? (?:called |named )?(?:{known}|{_OTHER})\b",
                    rf"(?:{_AT} )?{_THE}{known}(?:'s)? {_GROUP_NOUN}\b", rf"{_AT} {_THE}{_OTHER}(?:'s)? {_GROUP_NOUN}\b"):
        m = re.match(pattern + r"[\s,.:;-]*", rest, re.I)
        if m and (place := _which(m, mine)):
            return place, rest[m.end():]
    m = re.match(rf"(?P<at>{_AT}) {_THE}{known}(?=$|[\s,.:;-])[\s,.:;-]*", rest, re.I)
    if m:
        after = rest[m.end():]
        first = after.split()[0].lower().strip(",.:;") if after.split() else ""
        if not after or _whole(_IN, m["at"]) or first in VERBS or re.match(_NAME, after, re.I) or re.match(rf"{_AT} ", after):
            return _which(m, mine), after
    m = re.match(rf"{_IN} (?P<there>{_THERE})(?=$|[\s,.:;-])[\s,.:;-]*", rest, re.I)
    if m and (place := _which(m, mine)):
        return place, rest[m.end():]


_GOES_THERE = {"go", "come", "take", "bring", "send", "deliver", "carry", "drop", "return", "walk", "drive", "travel", "move", "report", "submit", "mail", "get", "talk", "speak", "write", "email", "listen", "run", "be", "ride"}


def _place_at_the_end(title, mine):
    """(the Place that title ends with, what comes before it), or None."""
    known = _known(mine)
    for pattern in (rf"(?P<t>.*?)\s*\b{_AT} {_THE}(?P<sec>section)s? (?:called |named |of )?(?:{known}|{_OTHER})", rf"(?P<t>.*?)\s*\b{_AT} {_THE}(?P<pro>project)s? (?:called |named )?(?:{known}|{_OTHER})",
                    rf"(?P<t>.*)\s*\b{_AT} {_THE}{known}(?:'s)? {_GROUP_NOUN}", rf"(?P<t>.*)\b{_AT} {_THE}{_OTHER}(?:'s)? {_GROUP_NOUN}", rf"(?P<t>.+)\s{known} {_GROUP_NOUN}"):
        m = _whole(pattern, title)
        if m and (place := _which(m, mine)):
            return place, m["t"].strip(" ,.:;-")
    m = _whole(rf"(?P<t>.+?)\s+(?P<at>{_IN}|to|for) {_THE}{known}", title)
    if m:
        first, alone = m["t"].split()[0].lower(), len(m["t"].split()) == 1
        if not (m["at"].lower() == "to" and (first in _GOES_THERE or alone and first in sense.VERBS)):
            return _which(m, mine), m["t"].strip(" ,.:;-")
    m = _whole(rf"(?P<t>.+?)\s+(?:{_IN}|to) (?P<there>{_THERE})", title)
    if m and (place := _which(m, mine)):
        return place, m["t"].strip(" ,.:;-")


# ---------------------------------------------------------------- a new task

_NAME = (r"(?:(?:and |with |by |of |whose |under )*(?:the |its |a )?(?:name|title)(?: of (?:the |this |that )?(?:task|it))?(?: (?:is|will be|should be|as|of|would be))?|(?:and )?(?:please )?(?:call|name) (?:it|this|that)(?: as)?|called(?: as)?|named(?: as)?|titled|labell?ed)"
         r"(?=$|[\s,.:;-])[\s,.:;-]*")
_LINK = (r"(?:(?:to|in|on|into) (?:my|the|our) (?:to-?do |task )?(?:list|tasks|to-?dos)|(?:(?:and |that |which |it |this |the task |task )*(?:says?|is|reads|goes|will be|should be)|saying|namely|like|as follows|(?:in |on |by |where |that |which |because |and |so )*(?:i|we) (?:have to|need to|must|should|want to|will|am going to)|"
         r"(?:and )?(?:please )?remind me(?: to| about| of)?|which|that|to|for me|for us|about|regarding|for|of|and|on|at|by(?! )|please|now|here|"
         rf"{_THINKING}|(?:okay|ok|so|well|like|quickly|basically|actually|you know|number (?:one|two|three|four|1|2|3|4))(?=[\s,]+(?:{'|'.join(sorted(VERBS))})\b))"
         r"(?=$|[\s,.:;-])[\s,.:;-]*|[\s,.:;-]+)")
_TAIL = (r"[\s,]+(?:(?:and )?(?:add|put|save|note|write|include)(?: down)? (?:it|this|that)(?: (?:as|to|in) (?:an? |my |the )?(?:new )?(?:tasks?|list|task list|to-?do list))?|(?:add|save) this task|as (?:an? |my )?(?:(?:new|separate|normal|quick) )?(?:task|to-?do|reminder)|"
         r"(?:and )?that is (?:it|all)(?: for now)?|(?:to|in|on|into) (?:my|the|our) (?:to-?do |task )?(?:list|tasks|to-?dos)|please|for me|okay|ok)")
_ADD_FOR_SURE = r"(?:add|create|insert|include|new)"
_ADD_MAYBE = (r"(?:make|put|set(?: up)?|save|write(?: down)?|note(?: down)?|jot down|log|record|enter|start|open|give me|assign|schedule|keep|register|generate|post|place|"
              r"(?:i|we)(?: also| still)? (?:have|need|want|would like|have got|got|will have)|there is)")
_COUNTS = r"(?:an?|one|another|these|the following|following|two|three|four|some|a few|a couple of|one more|a second)"
_KINDS = r"(?:new|small|quick|simple|little|separate|extra|more|other|normal|regular|ordinary)"
_LEAD = r"(?:(?:let us|let me|lets|please|now|also|then|and|just|kindly|go ahead and|i want to|i would like to|can you|could you|you can|yes|no|so)[\s,]+)*"


def _begins_with_add(said, mine):
    """What comes after "add a new task", with (the place that stood in between, "urgent", is it a normal one, how it was said: "the", "have", "bare" or ""), or None."""
    known = _known(mine)
    kinds = rf"(?:(?P<how>urgent|important|high priority) |{_KINDS} |(?P<mine>{known}(?:'s)?(?: (?:(?P<sec>section|category)|(?P<pro>project)))?|{_OTHER} (?:(?P<sec2>section|category)|(?P<pro2>project))) )*"
    for verb, count in ((_ADD_FOR_SURE, rf"(?:(?P<the>the|this|my) |{_COUNTS} )*"), (_ADD_MAYBE, rf"(?:(?P<the>(?!)) |{_COUNTS} )+"), (r"(?P<bare>)", "(?P<the>(?!))?(?:(?:all )?(?:my|the) )?")):
        m = re.match(rf"{_LEAD}{verb} ?{count}{kinds}(?:{_NOUN}|to do(?= (?:{_VERB})\b))(?=$|[\s,.:;-])", said, re.I)
        if m and ("bare" not in m.groupdict() or m["mine"]):  # "office task talk to CO"
            place = None
            if m["mine"]:
                noun = "project" if m["pro"] or m["pro2"] else "section" if m["sec"] or m["sec2"] else ""
                name = m["known"] or m["other"]
                place = _place_named(name, noun, mine) or (Place(noun, None, capital(name)) if noun else None)
                if not place:
                    return None
            way = "bare" if "bare" in m.groupdict() else "the" if m["the"] else "have" if re.search(r"\b(?:have|need|want|got|there is|would like)\b", m[0], re.I) and not re.search(rf"\bto (?:{_ADD_FOR_SURE}|make)\b", m[0], re.I) else ""
            return said[m.end():], place, m["how"], re.search(r"\b(?:normal|regular|ordinary) ", m[0], re.I) is not None, way


def _take(rest, mine, named=False):
    """(the name of the task, its places, was it called so) of what comes after "add a task"."""
    places = []
    while rest and not named:
        if (found := _place_in_front(rest, mine)) and (found[1] or not places):
            places.append(found[0])
            rest = found[1]
        elif (m := re.match(_NAME, rest, re.I)) and (m.end() < len(rest) or len(rest.split()) < 4) and not re.match(r"name (?:the|my|our|his|her)\b", rest, re.I):
            named, rest = True, rest[m.end():]
        elif m := re.match(_LINK, rest, re.I):
            rest = rest[m.end():]
        else:
            break
    if named and (found := _place_in_front(rest, mine)) and re.match(rf"{_AT} ", rest, re.I) and found[1]:
        places.append(found[0])
        rest = found[1]
    title = rest.strip(" ,;:-")
    while title:
        shorter = re.sub(_TAIL + r"$", "", title, flags=re.I)
        if shorter == title and (found := _place_at_the_end(title, mine)) and len(places) < 2:
            places.append(found[0])
            shorter = found[1]
            two = re.sub(r"[\s,]+and$", "", shorter, flags=re.I)
            shorter = two if two != shorter and _place_at_the_end(two, mine) else shorter  # "to website project and personal section"
        if shorter == title:
            break
        title = shorter
    return title.strip(" ,;:-"), places, named


def _command(title, places, named, now, found):
    """The command for a task with this name. The other rules know best how to tidy a name."""
    made = Command("add", capital(title))
    if title and not named:
        nowhere = sense.Mine([], [], [], [])
        asked = sense.read("add " + title, now, understand("add " + title, now, (), ()), nowhere)
        if asked.kind == "add" and asked.title:
            made = asked
    group = {p.kind: p.group for p in places if p.group}
    missing = next(((p.kind, p.name) for p in places if not p.group), ())
    return replace(made, day=found.day or made.day, time=found.time or made.time, day_guessed=found.day_guessed or made.day_guessed, repeat=found.repeat or made.repeat,
                   section=group.get("section"), project=group.get("project"), missing=missing)


_GOES_ON = rf"(?:(?:and|also|then|plus|next|after that)[\s,]+)+(?P<t>(?!(?:show|tell|open|go|find|help|look|search|see|set|turn|start|ask|call it|delete|remove|move|add|create|make)\b)(?:{_VERB}) .+)"


def _place_before_the_order(said, mine):
    """"in the office section add a task ...": (Office, "add a task ...")"""
    said = re.sub(rf"^{_LEAD}", "", said, flags=re.I)
    found = _place_in_front(said, mine) or _place_in_front("in " + said, mine)
    if not found:
        return None
    m = re.match(rf"{_LEAD}(?=(?:{_ADD_FOR_SURE}|put|note down|write down|make an?|(?:new )?task)\b)", found[1], re.I)
    if not m and re.search(r"\b(?:section|project)s?[\s,.:;-]*$", said[:len(said) - len(found[1])], re.I):  # "website project fix the logo"
        m = re.match(rf"(?=(?:{_VERB}) \S)(?!\S+ (?:me|it|them|out|this|that)\b)(?!.*\b(?:tasks?|list|reminders?)$)", found[1], re.I)
    return m and (found[0], found[1][m.end():])


def _planned(said, now, mine):
    """"Put talk to CO in office for tomorrow", or "schedule a meeting with CO tomorrow at 11"."""
    m = _whole(rf"(?:put (?P<t>(?:{_VERB}) .+)|schedule (?P<t2>(?:{_VERB}) .+|(?:an? |the |my )?(?:meeting|call|appointment|interview|briefing|visit|session|class|conference|training|parade|inspection)\b.*))", said)
    found = m and pull_when(m["t"] or m["t2"], now)
    if not found:
        return None
    title, places, _ = _take(found.rest, mine)
    title = re.sub(r"^(?:an?|the|my) ", "", title, flags=re.I) if m["t2"] else title
    if not title or not (places or m["t2"] and found.time):
        return None
    if there := best(title, mine.tasks, .85):
        return Command("move", there[0].title, found.day, found.time, found.day_guessed) if m["t2"] and found.day else None
    return _command(title, places, False, now, found)


_ONLY_VERBS = {"call", "go", "find", "tell", "ask", "finish", "make", "remove", "clean", "buy", "send", "pay", "get", "take", "bring", "pick", "write", "read", "meet", "see", "talk", "speak", "wash", "cook", "fix", "submit", "prepare", "collect", "return", "discuss"}
_BEFORE_A_NOUN = {"to", "and", "or", "the", "a", "an", "my", "our", "his", "her", "their", "your", "this", "that", "for", "of", "with", "then", "please", "in", "on", "at", "by", "from", "about", "not", "go", "phone", "conference", "video"}
_AFTER_A_VERB = {"the", "a", "an", "my", "our", "his", "her", "their", "all"}


def apart(text, mine):
    """Ears write no commas: "add three tasks buy eggs call mum and send the report" -> "... buy eggs, call mum and send the report"."""
    said = "" if lang.of(text) == "bn" or "," in text else sense.simple(text)
    order = _begins_with_add(said, mine) if re.search(r"\b(?:tasks|reminders|to-?dos)\b", said, re.I) else None
    if not order or not re.search(r"(?:tasks|reminders|to-?dos)[\s.:;-]*$", said[:len(said) - len(order[0])], re.I):
        return text
    front = _place_in_front(order[0].strip(), mine)
    rest = front[1] if front else order[0].strip()
    while m := re.match(_LINK, rest, re.I):
        rest = rest[m.end():]
    head, words, new = said[:len(said) - len(rest)], rest.split(), []
    since = 0  # words in the piece so far
    for i, w in enumerate(words):
        low, after = w.lower(), words[i + 1].lower() if i + 1 < len(words) else ""
        if since > 1 and after and low in VERBS and words[i - 1].lower() not in _BEFORE_A_NOUN and (low in _ONLY_VERBS and after not in {"with", "at", "on", "about", "from", "in"} or after in _AFTER_A_VERB):
            new[-1] += ","
            since = 0
        since = 0 if low == "and" else since + 1
        new.append(w)
    pieces = len(re.split(r",| and ", " ".join(new)))
    count = next((n for w, n in _NUMBERS.items() if re.search(rf"\b{w} ", head, re.I)), pieces)
    return head + " ".join(new) if new != words and pieces == count else text


def aliased(text, mine):
    """"A work task" goes to Office, unless they have a section that is called Work."""
    names = _names(mine.sections)
    for words, name in ((("work", "job"), "office"), (("private", "home"), "personal")):
        if name in names and not any(w in names for w in words):
            text = re.sub(rf"\b(?:{'|'.join(words)})(?: related)? (?=(?:tasks?|section|category)\b)", f"{name} ", text, flags=re.I)
    return text


# ---------------------------------------------------------------- "no, I said talk to CEO"

_OOPS = r"(?:(?:no|nope|sorry|wait|oh|oops|actually|hey|not that|(?:that|it|this) is (?:wrong|not right|not it|not what i said|incorrect)|wrong|incorrect)[\s,.!]+)*"
_MEANT = (r"(?:(?P<sure>i (?:just )?(?:said|meant|mean|told you|wanted)|(?:the|its) (?:name|title|task name)(?: of (?:the|this|that) task)? (?:is|was|should be)|(?:it|that|this) should (?:be|have been)(?: called)?|(?:it|this) is called|"
          r"(?:change|correct|fix|edit|rename|make)(?: it| that| this| the (?:name|title|task name))(?: (?:to|into))?)|(?:it|that) (?:is|was))[\s,:]+")
_NOT_THERE = r"(?:(?:(?:that|it|this) is )?(?:in )?(?:the )?wrong (?:section|project|place|list|category)|not {known})"
WHERE = "it is in the wrong section"


def put_right(text, title, now, mine):
    """What they say about the task that was added just now, when the name or the place came out wrong, in plainer words. None for anything else."""
    if lang.of(text) == "bn":
        return _put_right_in_bangla(text, title, now, mine)
    said = re.sub(r"\b(it|that|this|name|title)'s\b", r"\1 is", " ".join(text.split()).strip(" .!?"), flags=re.I)
    m = re.match(rf"(?:(?:no|nope|sorry|wait|oh|oops|actually)[\s,.!]+)*{_NOT_THERE.replace('{known}', f'(?:{_AT} )?{_THE}{_known(mine)}(?: {_GROUP_NOUN})?')}(?=$|[\s,.])[\s,.]*(?P<rest>.*)$", said, re.I)
    if m:
        rest = re.sub(r"^(?:(?:but|it|that|this|is|should|be|put|move|add|goes|go|belongs|i|said|meant|mean|please|rather)\s+)*", "", m["rest"], flags=re.I)
        return _move_it(rest, mine) if rest else WHERE
    m = re.match(rf"(?P<oops>{_OOPS})(?P<meant>{_MEANT})?(?P<rest>\S.*)$", said, re.I)
    if not m or not (m["oops"] or m["meant"]):
        return None
    rest = m["rest"]
    if m["sure"] and (is_order(rest) or the_last(rest)):
        return rest
    if moved := _move_it(rest, mine):
        return moved
    order = read(rest, now, mine) if m["sure"] and _begins_with_add(rest, mine) else None
    found = pull_when(order.title if order and order.kind == "add" else rest, now)
    name = found.rest.strip(" ,.")
    if not name or re.match(r"(?:what|which|when|where|who|how|why|is|are|do|does|did|can|could|show|open|delete|remove|undo|move|mark|to|in|on|at|for)\b", name, re.I):
        return None
    alike = like(name.casefold(), title.casefold())
    if not (alike >= .6 or m["sure"] and name.split()[0].lower() in VERBS and len(name.split()) > 1):
        return None
    return f"rename it to {name}" + (f" and move it to {rest[len(name):].strip(' ,')}" if found.day and rest.lower().startswith(name.lower()) else "")


def _put_right_in_bangla(text, title, now, mine):
    said = plain(" ".join(text.split())).strip(" ।!?")
    said = re.sub(plain(r"(?<=[নট]) এ(?!\S)"), plain("ে"), said)  # "personal section e"
    said = re.sub(plain(r"(?<=[a-z]) এ(?!\S)"), "", said, flags=re.I)
    places = "|".join(re.escape(plain(x)) for x in {*_names(mine.sections), *_names(mine.projects), "অফিস", "ব্যক্তিগত", "পার্সোনাল"})
    not_there = re.match(plain(rf"(?:(?:না|নাহ|সরি)[\s,]+)*(?:{places})(?:ের|র)? ?(?:{_BN_GROUP}|প্রজেক্ট|প্রজেক্টে)?{_BN_IN} (?:না|নয়|নাহ)[\s,।]+(?=\S)"), said, re.I)
    m = re.match(plain(r"(?P<oops>(?:(?:না|নাহ|সরি|দুঃখিত|ভুল হয়েছে|ভুল হইছে|ভুল শুনেছ|ভুল শুনেছো|ভুল|আসলে|উঁহু)[\s,।]+)*)"
                       r"(?P<meant>(?:আমি (?:তো )?(?:বলেছি|বলেছিলাম|বলছি|বলছিলাম|বলসি|বলতে চেয়েছি|বলতে চাইছি)|(?:(?:এটার|ওটার|কাজটার|টাস্কটার) )?নাম(?:টা)? (?:হবে|হলো|হল|হচ্ছে|ছিল|বদলে|পাল্টে)|(?:এটা|ওটা) হবে)[\s,:]+)?(?P<rest>\S.*)$"), said)
    rest = said[not_there.end():] if not_there else m["rest"] if m and (m["oops"] or m["meant"]) else ""
    if not rest:
        return None
    other = bangla.correction(plain("না") + " " + rest, now, mine.sections, mine.projects)
    if other:
        return plain("না") + " " + rest
    name = re.sub(plain(r" (?:রাখো|রাখুন|দাও|দিন|করো|হবে|দিও)$"), "", rest) if m and m["meant"] else rest
    verb = bangla_sense.KIND_OF.get(name.split()[-1])
    if like(name.casefold(), plain(title).casefold()) >= .6 or m and m["meant"] and verb == "noun" and len(name.split()) > 1:
        return plain("এটার নাম বদলে") + f" {name} " + plain("রাখো")
    return None


def _move_it(rest, mine):
    found = _place_at_the_end("x " + rest if re.match(rf"{_AT} ", rest, re.I) else "x in " + rest, mine)
    return f"move it to the {found[0].group.name} {found[0].kind}" if found and found[1] == "x" and found[0].group else None


def read(text, now, mine):
    """The new task, when somebody orders one. None for anything else."""
    if lang.of(text) == "bn":
        return _read_bangla(text, now, mine)
    said, before = sense.simple(repaired(text)), None
    if first := _place_before_the_order(said, mine):
        before, said = first
        said = re.sub(r"^(?=(?:new )?task\b)", "add ", said, flags=re.I)
        if re.fullmatch(r"add tasks?(?: list)?", said, re.I) and first[1].lower() == said[4:].lower():  # "personal task list"
            return Command("list", **{before.kind: before.group}) if before.group else None
    order = _begins_with_add(said, mine)
    if not order and before and re.match(rf"(?:{_VERB})\b", said, re.I) and not best(said, mine.tasks, .85):
        order = said, None, None, False, ""
    if not order and (planned := _planned(said, now, mine)):
        return planned
    if not order and (m := _whole(r"(?:talk|speak) (?:to|with) (?!(?:me|you|us|him|her|them|it|bolt|google|the assistant|someone|somebody)\b)\S.*", said) or mine.there and _whole(_GOES_ON, " ".join(text.split()).strip(" .!?"))):
        order = m.groupdict().get("t") or said, None, None, False, ""  # "and check the links", after they opened a project
    if not order:
        m = _whole(r"(?P<t>\S+ .+?)[\s,]+(?:and )?(?:please )?(?:add|save|put|note)(?: down)? (?:(?:it|this|that)(?: (?:as|to|in) (?:an? |my |the )?(?:new )?(?:tasks?|list|task list|to-?do list))?|this task|that task|the task)", said) or before and _whole(r"(?:add|put|insert|include|note down|write down) (?P<t>.+)", said)
        m = m or _whole(r"(?:add|put|insert|include|note down|write down) (?P<t>.+?) as (?:an? |my )?(?:(?:new|separate|normal) )?(?:task|to-?do|reminder)(?P<w> .+)?", said)
        if not m and (plain_add := _whole(r"(?:add|insert|include|note down|write down) (?P<t>\S+ .+)", said)) and (at_end := _place_at_the_end(plain_add["t"], mine)) and (at_end[0].kind == "section" or _place_at_the_end(re.sub(r"[\s,]+and$", "", at_end[1], flags=re.I), mine)) \
                and not best(at_end[1], mine.tasks, .85):
            m = plain_add  # "add talk to CO in the office section"
        if not m or re.match(r"(?:what|which|when|where|who|how|why|is|are|do|does|did|can|delete|remove)\b", m["t"], re.I) or _whole(r"(?:it|that|this|them|an?|the)(?: .*)?(?:section|project|category)?", m["t"]) and not before:
            return None
        order = f"{m['t']}{m.groupdict().get('w') or ''}", None, None, False, ""
    rest, between, how, own, way = order
    found = pull_when(rest.strip(" ,.:;-"), now)
    title, places, named = _take(found.rest, mine)
    places = [p for p in (before, between, *places) if p]
    if way == "bare" and (not title or _whole(r"(?:list|lists)(?: .*)?", title)):  # "office tasks"
        return Command("list", day=found.day, **{between.kind: between.group}) if between.group else None
    if way == "have" and title and not named and (len(title.split()) < 2 or title.split()[0].lower() not in VERBS):  # "I have some tasks left"
        return Command("add", "", found.day, found.time, found.day_guessed) if _whole(r"(?:you|do|finish|complete)", title) else None
    if way == "the" and title and best(title, mine.tasks, .85):  # "add the task buy milk to the website project": that one is there already
        return None
    if _whole(r"(?:list|lists|manager)(?: .*)?", title) and not places or _whole(r"(?:is|are|was|were)\b.*", rest.strip()):
        return None
    command = _command(title, places, named, now, found)
    if how and command.title:
        command = replace(command, title=f"{capital(how.lower())}: {command.title[:1].lower() + command.title[1:] if command.title[1:2].islower() else command.title}")
    return replace(command, means="own") if own and not places else command


def all_in_a_place(text, mine):
    """"Delete all the tasks in office", or "delete the task from the website project"."""
    said = "" if lang.of(text) == "bn" else sense.simple(text)
    m = re.match(rf"{_LEAD}(?:delete|remove|erase|clear) (?P<all>(?:all|every|everything)(?: (?:of )?(?:the|my))?(?: {_THING})?|(?:the |my )?(?:tasks|things|items))? ?(?:(?:the|a|an|my|that) )?(?:{_THING})? ?(?={_AT} )", said, re.I)
    found = m and _place_at_the_end("x " + said[m.end():], mine)
    if found and found[0].group and found[1] == "x":
        return Command("delete", everything=bool(m["all"]), **{found[0].kind: found[0].group})
    return None


def place_for_it(text, mine):
    """"Put it in the personal section": the Place, or None."""
    m = "" if lang.of(text) == "bn" else re.match(r"(?:put|move|change|shift|set|take|make) (?:it|them)(?= )", sense.simple(text), re.I)
    found = m and _place_at_the_end("x" + sense.simple(text)[m.end():], mine)
    return found[0] if found and found[1] == "x" else None


def time_for_it(text, now):
    """"এটা কাল বিকাল পাঁচটায় দাও": tomorrow at 5 PM, or None."""
    found = bangla.pull_when(plain(text), now) if lang.of(text) == "bn" else None
    left = found and re.sub(plain(r"(?<!\S)(?:এটা|দাও|দিও|দিন|করো|করে|রাখো|রাখুন|নাও|সরাও|সরিয়ে|নিয়ে|যাও|হবে)(?!\S)"), "", found.rest).strip()
    return found if found and found.day and not left else None


def its_place(text, mine):
    """"Make it a personal task", "it belongs to the website project": Command("place", "it", ...)."""
    if lang.of(text) == "bn":
        return None
    if text == WHERE:
        return Command("place", "it", missing=("where", ""))
    m = _whole(rf"(?:(?:no|sorry|actually|and|please|so)[\s,]+)*(?:(?:make|mark|set|consider|count|file) (?:it|this|that)(?: as)?|(?:it|this|that) (?:is|should be|must be|will be|goes|belongs|should go|has to go|has to be))"
               rf"(?: (?:in|to|under|into|for|with))? {_THE}{_known(mine)}(?: {_GROUP_NOUN})?(?: (?:tasks?|one|thing))?", sense.simple(text))
    place = m and _which(m, mine)
    return Command("place", "it", **{place.kind: place.group}) if place else None


def new_place(text):
    """"Create a gym section", "make a project for the wedding"."""
    said = "" if lang.of(text) == "bn" else sense.simple(text)
    make = r"(?:create|make|add|start|set up|build|open)(?: me)? (?:(?:a|an|the|another|my|one) )?(?:(?:new|separate) )?"
    m = _whole(rf"{make}{_OTHER} (?P<noun>section|category|project)", said) or _whole(rf"{make}(?P<noun>section|category|project) (?:for|about|on) (?:the |my |our )?{_OTHER}", said)
    if not m or re.match(r"(?:it|this|that|them)\b", m["other"], re.I) or said.lower().startswith("open"):
        return None
    return Command("add_project" if m["noun"].lower() == "project" else "add_section", capital(m["other"]))


def name_only(text, now, mine):
    """The answer to "What should I call it?": a name, and perhaps where and when too."""
    if lang.of(text) == "bn":
        return None
    found = pull_when(tidy(text), now)
    said = re.sub(r"^(?:it is|it's|its|that is|that's) (?=\S)", "", found.rest, flags=re.I)
    if re.match(r"(?:at|on|for|of|by|with|from|like|now|here)\b", said, re.I) and not _place_in_front(said, mine):
        return None
    title, places, _ = _take(said, mine)
    return _command(title, places, True, now, found) if title else None


def for_all(text, now, mine):
    """"add two tasks in office talk to CO and check the mail": (Office, "add talk to CO and check the mail"), or (None, text)."""
    if lang.of(text) == "bn":
        return None, text
    said, before = sense.simple(repaired(text)), None
    if first := _place_before_the_order(said, mine):
        before, said = first
    order = _begins_with_add(said, mine)
    if not order:
        return (before, said) if before and before.group and re.match("add ", said, re.I) else (None, text)
    rest, between, _, _, _ = order
    front = _place_in_front(rest.strip(" ,.:;-"), mine)
    place = before or between or front and front[0]
    if not (place and place.group):
        return None, text
    rest = front[1] if front else rest
    while m := re.match(rf"{_NAME}|{_LINK}", rest, re.I):
        rest = rest[m.end():]
    return (place, f"add {rest}") if rest else (None, text)


# ---------------------------------------------------------------- the same in Bangla

_BN_GROUP = r"(?:সেকশন|সেকসন|বিভাগ|ক্যাটাগরি|তালিকা|লিস্ট|ফোল্ডার)"
_BN_IN = r"(?:ের মধ্যে|ের ভিতরে|ের জন্য|টাতে|টিতে|টায়|এ|ে|য়|তে| এ| তে)?"


def _read_bangla(text, now, mine):
    said = plain(bangla_sense.simple(text))
    for g in sorted(mine.sections, key=lambda g: -len(g.name)):
        for name in dict.fromkeys(plain(x) for x in ("ব্যক্তিগত" if g.name == "Personal" else "", "পার্সোনাল" if g.name == "Personal" else "", "অফিস" if g.name == "Office" else "", lang.group_name(g), g.name) if x):
            m = (re.search(plain(rf"(?<!\S){re.escape(name)}(?:ের|র)? ?{_BN_GROUP}{_BN_IN}(?!\S)[\s,]*"), said, re.I)
                 or re.match(plain(rf"{re.escape(name)}(?:ে|এ|য়| এ| ে)[\s,]+(?=(?:একটা|একটি|নতুন|আরেকটা) (?:নতুন )?(?:কাজ|টাস্ক))"), said, re.I))
            if m:
                rest = " ".join(f"{said[:m.start()]} {said[m.end():]}".split())
                rest = re.sub(plain(r"^(?!(?:একটা|একটি|নতুন|আরেকটা|আরেকটি|আমার) )(\S+ .+) টাস্ক(?= (?:যোগ|অ্যাড|এড)(?: \S+){1,3}$)"), r"\1", rest)
                command = bangla_sense.read(rest, now, bangla.understand(rest, now, (), mine.projects), mine._replace(sections=[]))
                return replace(command, section=g, missing=()) if command.kind == "add" else None
    return None


# ---------------------------------------------------------------- where it most likely belongs

_TOPICS = {
    "work": ("office work job business company duty unit career", """meeting meetings report reports invoice invoices client clients boss manager colleague colleagues office presentation salary contract deadline proposal budget interview conference hr
        staff duty parade co oc coy adjutant commander commanding battalion brigade regiment camp briefing brief inspection minutes tender customer customers sales audit document documents memo logistics supervisor director secretary seminar
        workshop shift roster server deploy spreadsheet printer signature approval stakeholder vendor supplier manuscript soldiers troops platoon company officer officers exercise-plan ops
        মিটিং রিপোর্ট অফিস বস ক্লায়েন্ট সিও ওসি ইনভয়েস প্রেজেন্টেশন ডিউটি প্যারেড কাস্টমার ফাইল চুক্তি বেতন অফিসার ব্রিফিং"""),
    "study": ("study studies school university college class course exam exams education", """exam exams assignment homework class lecture study revise thesis chapter tuition quiz math maths physics chemistry biology syllabus semester
        পরীক্ষা পড়া ক্লাস হোমওয়ার্ক অ্যাসাইনমেন্ট লেকচার porikkha porashona"""),
    "health": ("health fitness gym sport sports workout", """gym workout exercise yoga jog jogging leg-day chest-day run running treadmill cardio squats pushups doctor dentist medicine medicines pill pills tablet tablets hospital checkup insulin
        জিম ব্যায়াম ওষুধ ঔষধ ডাক্তার হাসপাতাল osudh oshudh daktar byam hashpatal"""),
    "shopping": ("shopping market groceries grocery bazar bazaar shop", """milk egg eggs bread rice fish meat chicken vegetables fruit fruits groceries grocery onion onions potato potatoes oil sugar salt tea coffee soap shampoo shopping buy bazar bazaar
        দুধ ডিম রুটি চাল ডাল মাছ মাংস সবজি পেঁয়াজ আলু তেল চিনি লবণ বাজার সাবান কেনা dudh dim ruti chal mach mangsho sobji peyaj alu chini lobon saban kena"""),
    "family": ("family relatives", """mum mom mummy mother dad father daddy wife husband son daughter brother sister grandma grandpa grandmother grandfather uncle aunt cousin kids children baby family friend friends birthday anniversary wedding ammu abbu
        ma maa baba amma abba chhele meye bondhu মা মাকে মায়ের বাবা বাবাকে বাবার আম্মু আব্বু ভাই ভাইকে বোন বোনকে স্ত্রী ছেলে মেয়ে বন্ধু বন্ধুকে জন্মদিন বিয়ে পরিবার"""),
    "money": ("money bills finance finances bank payments", "bill bills rent loan installment emi বিল ভাড়া লোন কিস্তি"),
    "home": ("home house household", """laundry dishes clothes kitchen bathroom bedroom garden plants plumber electrician haircut barber dog cat vet cook dinner lunch breakfast sweep mop vacuum passport movie prayer pray namaz mosque
        basha basar ranna kapor namaj বাসা রান্না কাপড় ঘর গাছ চুল নামাজ মসজিদ পাসপোর্ট""")}
_PERSONAL = "personal private life me myself own"
_EDGE = r"[\w\u0980-\u09ff'-]+"


def _topics(title):
    words = [plain(w) for w in re.findall(_EDGE, plain(title).casefold())]
    words += [f"{a}-{b}" for a, b in zip(words, words[1:])]
    votes = {}
    for topic, (_, about) in _TOPICS.items():
        about = {plain(w) for w in about.split()}
        votes[topic] = sum((.6 if w in ("buy", "কেনা", "kena", "run", "company", "exercise") else 1) for w in words if w in about or len(w) > 4 and any(is_form(w, x) for x in about))
    return {k: v for k, v in votes.items() if v}


def is_form(word, base):
    """"রিপোর্টটা" is a form of "রিপোর্ট"."""
    return len(base) > 3 and "\u0980" <= base[0] <= "\u09ff" and word.startswith(base)


def topic(title):
    """What it is about, by its nouns: "shopping" for "Buy eggs". "" when only the verb says something, or nothing does."""
    votes = {k: v for k, v in _topics(title).items() if v >= 1}
    return max(votes, key=votes.get) if votes else ""


def likely_section(title, sections):
    """The one of their sections where such a task mostly goes, or None when that can't be told."""
    names = {s.id: {w for w in re.findall(_EDGE, s.name.casefold())} for s in sections}
    words = {w.casefold() for w in re.findall(_EDGE, title)}
    for s in sections:
        if names[s.id] & words and not names[s.id] & {"office", "home", "house", "me", "my"}:  # "gym at six" for Gym
            return s
    votes = _topics(title)
    if not votes:
        return None
    most = max(votes.values())
    if votes.get("work") == most and len([v for v in votes.values() if v == most]) > 1:
        return None  # a meeting with mum
    topic = max(votes, key=votes.get)
    others = [] if topic == "work" else ["home", "family"] if topic in ("shopping", "money") else ["home"] if topic == "family" else ["family"] if topic == "home" else []
    for wanted in (_TOPICS[topic][0], *(_TOPICS[x][0] for x in others), "" if topic == "work" else _PERSONAL):
        for s in sections:
            if names[s.id] & set(wanted.split()):
                return s


def likely_project(title, projects):
    """The project whose whole name is in this title: "update the website"."""
    words = [w.casefold() for w in re.findall(_EDGE, title)]
    fits = [p for p in projects if (name := re.findall(_EDGE, p.name.casefold())) and all(any(like(w, n) >= .9 for w in words) for n in name) and len(words) > len(name)]
    return fits[0] if len(fits) == 1 else None
