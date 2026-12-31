"""Free sentences, said in the plain way that the other rules know.

    first I have to send the report             ->  I have to send the report
    let's make a project for the wedding        ->  start a new project called wedding
    the hall should be booked by Friday         ->  I have to book the hall by Friday
    I have to buy rice after work               ->  I have to buy rice at 6 pm
"""

import re

from . import ordinary
from .bangla import plain
from .sense import VERBS

_NOW = r"(?:(?:and|also|then|so|ok|okay|well|yes|please|now|right|alright)[\s,]+)*"
FIRST = _NOW + r"(?:first(?:ly)?|first of all|to begin with|second(?:ly)?|third(?:ly)?|next|finally|lastly|after that)[\s,]+(?P<r>(?:i|we) (?:have|need|must|should|want|got|am going|will)\b.+)"
_NEW_PROJECT = (_NOW + r"(?:(?:let us|let me|i (?:want|need|would like|have|am going|am planning) to|i am|we are|i will|can (?:you|we|i)|could (?:you|we)|we (?:should|need to|have to)|shall we|please)[\s,]+)*"
                r"(?:make|start|create|open|begin|set up|starting|making|creating|opening|beginning)(?: me| us)? (?:(?:an?|another|one)(?: (?:new|separate|small|little|big|whole))*|new) project (?:for|about|on|of|regarding|to) (?P<n>.+)")
_WANT_PROJECT = _NOW + r"(?:i|we) (?:want|need|would like) (?:an?|another|one)(?: (?:new|separate|small|little|big))* project (?:for|about|called|named|to) (?P<n>.+)"
_NOTHING = r"(?:me|us|you|him|her|it|that|this|them|these|those|both|tasks?|work)(?: .*)?"
_DONE_TO = {"washed": "wash", "cleaned": "clean", "booked": "book", "paid": "pay", "sent": "send", "fixed": "fix", "repaired": "repair", "bought": "buy", "called": "call", "finished": "finish", "completed": "complete",
            "done": "do", "ordered": "order", "submitted": "submit", "written": "write", "made": "make", "delivered": "deliver", "picked up": "pick up", "collected": "collect", "renewed": "renew", "checked": "check",
            "printed": "print", "signed": "sign", "returned": "return", "watered": "water", "fed": "feed", "charged": "charge", "painted": "paint", "cooked": "cook", "ironed": "iron", "packed": "pack", "prepared": "prepare",
            "invited": "invite", "informed": "inform", "confirmed": "confirm", "sold": "sell", "tested": "test", "installed": "install", "serviced": "service", "built": "build", "chosen": "choose", "arranged": "arrange"}
_DONE_BY = {**{v + ("ing" if not v.endswith("e") else ""): v for v in ("wash", "clean", "fix", "repair", "paint", "water", "check", "iron")}, "charging": "charge", "servicing": "service", "changing": "change"}
_MUST_BE = (r"(?:(?:and|also|then|so|but)[\s,]+)*(?P<o>(?:the|my|our|his|her|their|this|all the) (?:[\w'-]+ ){1,5}?)(?:(?:should|must|has to|have to|needs? to|ought to|is to|are to)(?: also| still)? be|(?:is|are) (?:still )?to be) "
            rf"(?P<v>{'|'.join(_DONE_TO)})(?P<r>(?: .+)?)")
_NEEDS = rf"(?:(?:and|also|then|so|but)[\s,]+)*(?P<o>(?:the|my|our|his|her|their) (?:[\w'-]+ ){{1,4}}?)needs? (?:an? |some )?(?P<v>{'|'.join(_DONE_BY)})(?P<r>(?: .+)?)"
_MOVED = r"(?:(?:and|also|then|so|but)[\s,]+)*(?P<o>(?:the|my|our) (?:[\w'-]+ ){1,5}?)(?:should|must|has to|have to|needs? to) be (?:moved|shifted|changed|postponed) (?P<r>(?:to|till|until) .+)"
_ASKS = r"(?:what|which|who|when|where|why|how|is|are|do|does|did|can|could|will|would|should|shall|am|was|were|have|has)\b"


_CLOCK = r"\d{1,2}(?::\d\d)?(?: ?[ap]\.?m\b\.?| o'clock)?(?: in the (?:morning|afternoon|evening)| at night)?"
_SEVERAL_TIMES = rf"(?P<a>.+?) at (?P<all>{_CLOCK}(?:,? (?:at )?{_CLOCK})*(?:,)? and (?:again )?(?:at )?{_CLOCK})(?P<r>(?: (?:every|each|on|today|tomorrow|daily)\b.*)?)"
_THEIR_MEDICINE = _NOW + r"(?:(?P<who>(?:my|our) [\w-]+)|she|he|they) (?:has|have|needs?|must|is supposed)(?: to)? take (?P<x>(?:her|his|their|the|some|a) (?:[\w-]+ )?(?:medicines?|pills?|tablets?|insulin|syrup|drops|capsules?|antibiotics?)|medicines?|pills?|tablets?|insulin)(?P<r>(?: .+)?)"
_DOING = {"buying": "buy", "getting": "get", "learning": "learn", "starting": "start", "opening": "open", "making": "make", "building": "build", "writing": "write", "visiting": "visit", "selling": "sell", "planning": "plan",
          "changing": "change", "renting": "rent", "joining": "join", "taking": "take", "going to": "go to", "moving to": "move to"}
NOTE_IT = _NOW + r"(?:(?:can|could) you |please )*(?:put|add|write|note|save|keep|make)(?: down)? (?:it|that|this|a task (?:of|for) (?:it|that|this))(?: down)?(?: (?:(?:in|on|to|into) (?:my |the )?(?:tasks?|list|to-?do list|notes?)|as (?:a|my) (?:new )?task))?(?: please)?"
ABOUT_THOSE = _NOW + r"(?:which|what)(?: of my)? (?:tasks?|things|reminders?|to-?dos?) (?:are|is|do i have|have i got)(?: there)? (?:for|about|with|on) (?P<x>(?:my |the )?(?!(?:to(?:day|morrow|night)|this|next|mon|tues|wednes|thurs|fri|satur|sun))[\w' -]+)"
BUT_NOT = r"(?:(?:but|and|no|actually|wait|please|ok|okay|sorry)[\s,]+)*(?:(?:not|except|skip|never|only not|every ?day (?:except|but)(?: not)?|(?:i|we) (?:can not|can't|cannot|won't|do not|don't|will not)(?: [\w' ]+?)?)(?: (?:on|for))?) (?P<d>(?:mon|tues|wednes|thurs|fri|satur|sun)day)s?"
REMIND_OF_THAT = _NOW + r"remind me (?:of|about) (?:it|that|this|them|those)(?: (?:too|please|then|as well))*"
SEEN = r"(?:thinking (?:of|about)|planning on|dreaming of|considering|want to try) (?P<v>" + "|".join(_DOING) + r") (?P<x>.+?)(?=$|[.,!?]| (?:but|because|and|so|when|if|next|this|soon)\b)"


def thought_of(text):
    """"buy a new phone" of "I am thinking of buying a new phone"."""
    m = re.search(SEEN, text, re.I)
    return f"{_DOING[m['v'].lower()]} {m['x'].strip()}" if m else ""


def several_times(text):
    """"at 8 am and 8 pm" are two tasks. "" when there is only one time."""
    m = re.fullmatch(_SEVERAL_TIMES, " ".join(text.split()).strip(" .!?"), re.I)
    if not m or re.match(_ASKS, text, re.I) or re.search(r"\bbetween$|\bfrom$", m["a"]):
        return ""
    times = re.findall(_CLOCK, m["all"], re.I)
    return " and ".join(f"{m['a']} at {re.sub(r'^at ', '', x.strip())}{m['r']}" for x in times) if len(times) > 1 else ""


_CLOCK_BN = (r"(?:(?:সকাল|ভোর|দুপুর|বিকাল|বিকেল|সন্ধ্যা|সন্ধা|রাত)(?:ে)? )?(?:সাড়ে |সোয়া |পৌনে )?"
             r"(?:\d{1,2}(?::\d\d)?|এক|দুই?|তিন|চার|পাঁচ|ছয়|সাত|আট|নয়|দশ|এগারো|বারো) ?(?:টায়|টাতে|টা|টার সময়)")
_SEVERAL_TIMES_BN = plain(rf"(?P<a>(?:.+? )??)(?P<all>{_CLOCK_BN}(?:(?:,| আর| এবং| ও) {_CLOCK_BN})+) (?P<r>.+)")
_ANY_DAY_BN = plain(r"প্রতি|রোজ|(?<!\S)(?:আজ|(?:আগামী ?)?কাল|পরশু)|(?:শনি|রবি|সোম|মঙ্গল|বুধ|বৃহস্পতি|শুক্র)বার|তারিখ")
_MEDICINE_BN = plain(r"ওষুধ|ঔষধ|ইনসুলিন|ট্যাবলেট|সিরাপ")


def several_times_bn(text):
    """The same in Bangla. Medicine twice a day is for every day."""
    m = re.fullmatch(_SEVERAL_TIMES_BN, " ".join(plain(text).split()).strip(" .।!?"))
    if not m:
        return ""
    often = plain("প্রতিদিন") + " " if re.search(_MEDICINE_BN, m["r"]) and not re.search(_ANY_DAY_BN, text) else ""
    new = " " + plain("মনে করিয়ে দিও") if re.search(plain("হবে$"), m["r"]) else ""  # else the second would only move the first
    times = [re.sub(plain("টা$"), plain("টায়"), x) for x in re.findall(plain(_CLOCK_BN), m["all"])]
    return f" {plain('আর')} ".join(f"{often}{m['a']}{x} {m['r']}{new}" for x in times)


def medicine(text, person):
    """"she has to take her medicine at 8" is for them to give it."""
    m = re.fullmatch(_THEIR_MEDICINE, " ".join(text.split()).strip(" .!?"), re.I)
    who = m and (m["who"] or person)
    if not who:
        return ""
    often = "" if re.search(r"\b(?:every|each|daily|today|tomorrow|tonight|once|on \w+day)\b", m["r"], re.I) or not re.search(r"\d", m["r"]) else " every day"
    return f"remind me to give {who} {m['x']}{often}{m['r']}"


def reworded(text):
    """English only. The same text when there is nothing to change."""
    said = " ".join(text.replace("’", "'").split()).strip(" .!?")
    said = re.sub(r"\blet's\b", "let us", re.sub(r"\bi'm\b", "I am", re.sub(r"\bi'd like\b", "I would like", said, flags=re.I), flags=re.I), flags=re.I)
    if m := re.fullmatch(FIRST, said, re.I):
        return m["r"]
    m = re.fullmatch(_NEW_PROJECT, said, re.I) or re.fullmatch(_WANT_PROJECT, said, re.I)
    if m and not re.fullmatch(_NOTHING, m["n"], re.I) and not ordinary._is_when(m["n"]):
        return "start a new project called " + re.sub(r"^(?:the|an?|called|named) ", "", m["n"], flags=re.I)
    if m := re.fullmatch(_MOVED, said, re.I):
        return f"move {m['o'].strip()} {m['r']}"
    if m := re.fullmatch(_MUST_BE, said, re.I):
        return f"I have to {_DONE_TO[m['v'].lower()]} {m['o'].strip()}{m['r']}"
    if m := re.fullmatch(_NEEDS, said, re.I):
        return f"I have to {_DONE_BY[m['v'].lower()]} {m['o'].strip()}{m['r']}"
    return text


def to_be_done(text):
    """("the hall", "by January 10", "book") of "the hall should be booked by January 10"."""
    m = re.fullmatch(_MUST_BE, " ".join(text.replace("’", "'").split()).strip(" .!?"), re.I)
    return (m["o"].strip(), m["r"].strip(), _DONE_TO[m["v"].lower()]) if m else ("", "", "")


def with_the_hour(text):
    """"buy rice after work" with a time that can be used, for something that is to be done."""
    if re.match(_ASKS, text, re.I) or ordinary.has_time(text):
        return text
    for part, clock in ordinary._THEIR_DAY:
        for pattern in (rf"^(?:and |then |also )?{part}[\s,]+(?=(?:i|we|remind|please)\b)", rf"\s+(?:right |just )?{part}(?=$|[\s,]+(?:today|tomorrow|on|every|and|please|this|next)\b)"):
            if m := re.search(pattern, text, re.I):
                return f"{(text[:m.start()] + ' ' + text[m.end():]).strip()} at {clock}"
    return text


def things(words):
    """The single things in "a hall, a cook and flowers". Empty when it is only one, or when they are deeds."""
    parts = [re.sub(r"^(?:an?|some|the) ", "", x.strip(), flags=re.I) for x in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", words.strip(" .!?")) if x.strip()]
    if len(parts) < 2 or any(len(x.split()) > 4 or x.split()[0].lower() in VERBS and len(x.split()) > 1 for x in parts):
        return []
    return parts


FOR_A_PROJECT = _NOW + r"(?:for|in) (?P<p>(?:the |my |our |this )?[\w' -]{3,40}?),? (?:i|we) (?:(?:will|also|still|really) )*(?:(?:need|want)(?: to)?|have to|must) (?P<x>.+)"
NEEDED_FOR = _NOW + r"(?:i|we) (?:(?:will|also|still|really) )*need (?P<x>.+?) for (?P<p>(?:the |my |our )[\w' -]{3,40})"
ADD_THINGS = _NOW + r"(?:please )?(?:add|put|write|save) (?P<x>.+,.+) (?:to|in|into|on|under) (?P<p>(?:the |my |our )?[\w' -]{3,40}?)(?: project)?"
WHAT_OF_IT = (_NOW + r"what (?:is|are|was)(?: still)? (?:open|left|missing|pending|undone|not done|to do|to be done|remaining|needed)(?: to do)?(?: still)? (?:for|in|on|with|of) (?P<p>.+)",
              _NOW + r"what (?:do|must|should) (?:i|we) (?:still )?(?:need|have|do|have to do|need to do)(?: to do)? (?:for|in|on) (?P<p>.+)",
              _NOW + r"how (?:is|are|far is|far are we with|far along is) (?P<p>.+?)(?: (?:going|coming along|looking|doing))?")
LEFT_THERE = _NOW + r"what (?:else )?(?:is|are)(?: still)?(?: (?:open|left|missing|pending|undone|not done|to do|remaining))? (?:in )?(?:there|it|that one)(?: (?:now|still|to do))?"
WORKING_ON = _NOW + r"(?:which|what) projects? (?:am i|are we) (?:(?:currently|now) )?(?:working on|doing|in|busy with)(?: (?:now|right now|at the moment|currently))?"
OPEN_IT = _NOW + r"(?:open|show)(?: me)? (?:it|that|this)(?: (?:for me|please|now|up))*"
MAKE_IT_REPEAT = (r"(?:(?:and|also|then|so|but|actually|please|ok|okay)[\s,]+)*(?:(?P<x>(?:the|my|our) [\w' -]{2,40}?)[\s,]+)?(?:(?:make|do|set|put|have|keep) (?:it|that|this|them)(?:(?: to)? (?:repeat(?:ed|ing)?|recur(?:ring)?|happen))?|(?:should|must|has to|have to|needs? to) be|(?:is|are)(?= (?:daily|weekly|monthly)))"
                  r"(?: (?:a|an))? (?P<w>daily|weekly|monthly|(?:every|each) .+?)(?: (?:thing|task|one|job|routine|habit))?")
OFTEN = {"daily": "every day", "weekly": "every week", "monthly": "every month"}
TOO_MUCH = r"\b(?:too many|too much|so many|so much|a lot of|lots of)\b"
