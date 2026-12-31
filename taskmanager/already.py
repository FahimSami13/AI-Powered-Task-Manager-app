"""A task that is on the list already.

People often name a task first and then say what to do with it. The first half is no order to add it: it only says which
one they mean. Here the name and the order are taken apart, and the order speaks of "it".

    read("there is a task named talk to CO reschedule it for tomorrow at 5 pm", ...) -> Already("talk to CO", "move it for tomorrow at 5 pm")
    read("there is a task named talk to CO", ...)                                    -> Already("talk to CO", "")
    read("re schedule talk to CO for tomorrow", ...)                                 -> Already("", "reschedule talk to CO for tomorrow")
"""

import re
from collections import namedtuple

from . import errands, lang, orders, sense
from .bangla import plain
from .bangla import pull_when as bangla_when
from .match import best, score
from .when import pull_when

Already = namedtuple("Already", "name order")  # the name is "" when only the words had to be put right


def _whole(pattern, text):
    return re.fullmatch(pattern, text, re.I)


# ---------------------------------------------------------------- the words

_RESCHEDULE = re.compile(r"\bre[- ]?s(?:c|k)?h?ed(?:ul|jul|uel)\w*|\bwe schedule(?= (?:it|that|this)\b)", re.I)  # "re schedule", "reshedule", "rescheduled"
_BEFORE = (r"(?:(?:okay|ok|so|well|hey|hi|hello|listen|look|please|yes|yeah|now|um+|uh+|and|but|actually|also|bolts?|bold|boult|volt|vault|like|that|i (?:am|was) (?:saying|telling you|talking about|speaking of)|i said|i mean|i think|you see|"
           r"can you|could you|will you|would you|i want you to|i want to|i (?:am|was|have been|keep) (?:trying|asking you|telling you|wanting) to|i (?:asked|told|wanted) you to|i wanted to|just|only|instead|again|then|no|nope|sorry|wait|stop|you should|you have to|you need to|i need (?:you )?to|i have to|i would like (?:you )?to|help me(?: to)?)[\s,.]+)*")
_CHANGE = r"(?:reschedule|postpone|prepone|move|shift|delay|delete|remove|rename|change|mark|snooze|extend)"
_NOT_NEW = re.compile(r"(?:(?:please|and|but|so|bolt)[\s,]+)*(?:"
                      r"(?:do not|never|you (?:do not (?:have|need) to|should not|must not|can not)|no need to|there is no need to|i (?:do|did) not (?:want|ask|tell|say|need)(?: you)?(?: for| to)?)(?: (?:add|make|create|put|save|want))?|"
                      r"not|(?:you|it|bolt)(?: have| has| are| keep| just| again)* (?:added|created|made|adding|creating|making|add|create|make)|without (?:adding|making|creating)|instead of (?:adding|making|creating))"
                      r" (?:an?|any|the|another|it as an?)(?: new| second| duplicate)? (?:task|one|reminder|copy)s?(?: again| for (?:it|that|this))?(?=[\s,.!;]|$)[\s,.!;]*", re.I)
_IS_THERE = re.compile(r"[\s,]+(?:(?:is|was|are|has been|have been)(?: already| still)* (?:there|existing|added|saved|created|on (?:my|the|your|our) list|in (?:my|the|your|our) (?:list|tasks|app))|already exists|exists|already)(?: already| there)*$", re.I)
_NO_NAME_THERE = re.compile(r"^(?:(?:the|this|that|my) (?:task|one)|it) (?:(?:is|was)(?: already| still)* (?:there|existing|added|saved|created|on (?:my|the|your|our) list)|already exists|exists)(?: already)?[\s,.!;]+", re.I)
_HEARD_AS_THERE_IS = re.compile(r"^(?:(?:their|there|they are|they|the|dare|where) (?:is|was|are|has|his|as)|(?P<have>(?:i|we) (?:have|had|got)))(?P<al> already)?(?: (?:an?|at|the|one|and|in))? "
                                r"(?:tasks?|asks?|tusks?|desks?|disk|tax|tasked|dusk|tasc|text)(?= (?:names?|named|called|titled|with the name)\b)", re.I)
_OLD_ONE = re.compile(rf"^(?P<v>{_CHANGE}) (?:the|my|that|this) (?:old|existing|previous|same|first|original)(?: (?:one|task))?[\s,]+(?:(?:named|called)[\s,]+)?(?=\S)", re.I)
_BN_NOT_NEW = (r"(?:(?:আর|আবার|তুমি|আমি) )*(?:নতুন(?: করে)?|আরেকটা|আবার) (?:(?:কোনো|একটা|কোনও) )?(?:(?:কাজ|টাস্ক|রিমাইন্ডার) )?(?:যোগ |অ্যাড |এড |তৈরি )?"
               r"(?:(?:করো|কোরো|করবে|করবা|করবেন|বানাবে|বানিও|বানাও|বানাবা) না|(?:করতে|বানাতে) (?:বলিনি|বলি নাই|হবে না)|(?:করার|বানানোর) দরকার (?:নেই|নাই))[\s,।]*")
_FIND = r"(?:find|look for|look up|search for|search|open|go to|check|select|choose|pick|take|see|get)(?: me)?"
_THERE_IS = (rf"(?:(?P<is>there (?:is|was|are|were)|(?:is|was) there(?: already)?)|(?:i|we|you)(?: already| just| also| still)* (?:have|had|got|added|made|created|put|saved|set|wrote)(?: already| just| got| added| made| created| saved| set)*|"
             rf"(?:do )?(?:you|we) (?:know|remember|see)|remember|{_FIND}|about|regarding|for|it is about)")
_ONE = r"(?:(?:already|also|still|currently|now) )*(?:(?:an?|the|my|one|our|this|that|another|any|some|two|three|2|3) )?(?:(?:old|existing|previous|earlier|pending|certain|saved|other) )*"
_NAMED = (r"(?:(?:and |but |so )*(?:(?:that|which|it|the (?:task|one|name|title)|its (?:name|title)|this|that one|(?:task )?name|title)(?: of (?:it|the task|that task))? (?:is|was)(?: called| named)?|"
          r"the (?:one|task)(?: that is| which is)?(?: called| named| name)?|(?:that is |which is )?(?:called|named|name|titled|labelled)(?: as| is)?|(?:by|with|of|under) the name(?: of)?|whose name is|that says|which says|saying))[\s,.:;-]+")
_IT = r"(?:it|that one|this one|(?:that|this|the|the same) (?:task|one|reminder)|that|this|the same)"
_SMALL = (r"(?:(?:and|so|now|then|please|kindly|just|but|okay|ok|bolt|actually|also|again|well|which|that|yes|can you|could you|will you|would you|i want you to|i want to|i want|i would like (?:you )?to|i need (?:you )?to|"
          r"i have to|you (?:need|have) to|you (?:should|can|must)|we (?:need|have) to|let us|let me|go and|(?:it |that |this )?(?:needs?|has|have|is) to be|(?:it |that |this )?(?:should|must) be(?= (?:re|mov|shif|post|del|push|chan|rem|can)))[\s,]+)*")
_PAUSE = rf"[\s,.;:!-]+{_SMALL}"
_WHEN = r"(?:time|date|day|hour|deadline|reminder|schedule|timing|alarm)"
_BOTH = r"\b(?:both(?: of (?:them|those))?(?: tasks)?|them(?: both)?|all of them|those(?: tasks| two)?|these(?: tasks| two)?|the two)\b"
_WHY = re.compile(r"[.;!]\s+(?=\S)|,?\s+(?:but|because|cause|since)\b|,?\s+(?:and |so |as )?(?:i|we) (?:can|could|am|was|have|do|did|will|want|need|forgot)\b", re.I)  # "... but I have no time today"
_JUST = r"(?:that |which )?(?:you|i|we)(?: have| had)?(?: just| recently| last)* (?:added|add|created|made|saved)(?: (?:just now|last|now|today|before|recently))*"
_LAST_ONE = re.compile(rf"^(?:{_THERE_IS} )?{_ONE}(?:(?:very )?(?:last|latest|newest|most recent) (?:added |created )?(?:task|one)(?: {_JUST})?|(?:task|one) {_JUST})(?=[\s,.]+\S)", re.I)
_BEFORE_IT = (r"(?:please )?remind me (?:about it )?(?:an?|one|two|half an|\d+|ten|fifteen|twenty|thirty|a few) (?:hours?|minutes?|days?) (?:before|earlier|prior|in advance|ahead)(?: (?:it|that|this|then|the task|the time|of it|of time|to it|to that))?(?: is due)?",
              r"(?:আমাকে )?(?:এক|আধা|দুই|দশ|পনেরো|বিশ|ত্রিশ|[\d০-৯]+) (?:ঘণ্টা|ঘন্টা|মিনিট|দিন) আগে (?:আমাকে )?(?:মনে করিয়ে|মনে করায়ে|জানিয়ে) (?:দিও|দিবে|দেবে|দাও|দিবা|দিয়ো|দিন|দিবেন)")

# What can be said about it after its name: the pattern, the order in plain words, and is it sure even when nothing is called like that
_DEEDS = [(re.compile(rf"{_PAUSE}{pattern}$", re.I), order, sure) for pattern, order, sure in (
    (rf"(?:change|update|edit|set|fix|move|shift|make|reschedule|adjust|modify|extend|correct)(?: the| its| it's| that| an?)? (?:(?:due|new|reminder) )?{_WHEN}(?: and {_WHEN})?(?: of {_IT})?(?P<r>(?: .+)?)", "move it{r}", True),
    (rf"(?:rename {_IT}|(?:change|update|edit|correct|fix)(?: the| its| it's)? (?:name|title)(?: of {_IT})?)(?: (?:to|as|into|with))?(?P<r> .+)", "rename it to{r}", True),
    (rf"(?:re)?schedule {_IT}(?: again)?(?P<r>(?: .+)?)", "move it{r}", True),
    (rf"(?P<v>prepone|extend|snooze|advance) {_IT}(?P<r> .+)", "{v} it{r}", True),
    (rf"bring (?:{_IT} forward|forward {_IT})(?P<r>(?: .+)?)", "prepone it{r}", True),
    (rf"(?:add|assign|attach|link|put|move) {_IT}(?P<p> (?:to|in|into|under|with) .+)", "move it{p}", True),
    (rf"(?:change|update|set)(?: the| its| it's)? (?:section|project|category|list|place)(?: of {_IT})?(?P<p> (?:to|as|into) .+)", "move it{p}", True),
    (rf"(?:change|update|edit|correct) {_IT}(?: name)? (?:to|into|as)(?P<n> .+)", "rename it to{n}", True),
    (rf"(?:remove|delete|clear|cancel)(?: the| its| it's) time(?: of {_IT})?", "remove the time", True),
    (rf"(?:(?:i|we) do not need(?: {_IT})?|(?:{_IT} )?is (?:not|no longer) (?:needed|necessary|required))(?: any ?more| any longer| now)?", "delete it", True),
    (rf"(?P<v>move|shift|postpone|push|delay|defer|bring|set|put|change|update|make|transfer|switch|mark|tick|finish|complete|repeat|delete|remove|cancel|erase|discard){'(?: back| forward| off)?'} {_IT}(?P<r>(?: .+)?)", "{v} it{r}", True),
    (r"(?:reschedule|moved?|shift(?:ed)?|postponed?|delay(?:ed)?|push(?:ed)?|changed?)(?P<w>(?: .+)?)", "move it{w}", True),
    (r"(?:deleted?|removed?|cancel(?:led|ed)?|erased?)(?: (?:please|now|from (?:my|the) list))?", "delete it", True),
    (r"(?:(?:it|that|this) (?:is|was)(?: already| now| all)* |(?:i|we)(?: have| already| just)* )(?:done|finished|completed|complete|over|did)(?: (?:it|that|this|with it|already|now|today))*", "mark it as done", True),
    (rf"remind me(?: (?:about|of) {_IT})?(?P<w> .+?)(?: instead)?", "move it to{w}", False),
    (r"(?:(?:it|that|this) (?:should be|must be|has to be|will be|is going to be|is now|is)|(?:i|we) (?:will|can|want to|have to|am going to|should)(?: only)? do (?:it|that|this)|do (?:it|that)|i want (?:it|that))(?: (?:to|for|on))?(?P<w> .+)", "move it to{w}", False))]

_ON_THEIR_OWN = ("prepone it{r}", "rename it to{n}", "remove the time", "move it{p}")  # clear enough without a name too, when "it" is known
_TIME_OF_IT = r"[\s,]*(?:(?:and )?(?:it |that |which )?(?:is |was )?(?:due|scheduled|set|planned|fixed|kept)?(?: (?:for|on|at|by|from))?|for|on|at|from|by)$"


def _only_a_time(words, now):
    found = pull_when(words, now)
    return (found.day or found.time) and _whole(r"(?:to|for|on|at|by|till|until|from|in|instead|please|a|it|\s)*", found.rest) is not None


def _a_place(words, mine):
    """" to the website project" """
    place = orders._place_at_the_end("x" + re.sub(r"^ (?:as|with) ", " to ", words), mine)
    return bool(place and place[1] == "x")


def _a_name(words, now):
    """" call the manager", and not " tomorrow at five", or something with no verb in it."""
    found = pull_when(words, now)
    return not (found.day or found.time) and len(words.split()) > 1 and words.split()[0].lower() in orders.VERBS


def several(name, tasks):
    """The tasks in "talk to CO and buy milk", when that is more than one of them. Else []."""
    parts = re.split(plain(r",| (?:and|আর|এবং|ও) "), plain(name), flags=re.I)
    parts = [x for x in (re.sub(rf"^(?:{_THERE_IS} )?{_ONE}(?:task|one)[\s,]+(?:{_NAMED})?", "", p.strip(" ,"), flags=re.I) for p in parts) if x]
    if len(parts) < 2 or best(name, tasks, .97):
        return []
    found = [best(p, tasks, .85) for p in parts]
    return [x[0] for x in found] if all(len(x) == 1 for x in found) and len({x[0].id for x in found}) == len(parts) else []


def an_hour_before(text):
    """Only "remind me one hour before": that is what the app always does."""
    return _whole(plain(rf"(?:(?:and|also|then|আর|এবং)[\s,]+)*{_BEFORE_IT[lang.of(text) == 'bn']}"), plain(text).strip(" .!?।")) is not None


def _without_the_hour_before(text):
    bn = lang.of(text) == "bn"
    return re.sub(plain(rf"(?<=\w)[\s,.।]+(?:(?:and|also|then|আর|এবং)[\s,]+)*{_BEFORE_IT[bn]}[\s.!?।]*$"), "", plain(text) if bn else text, flags=re.I)


def without_a_name(text):
    """"I want to change a task", "there is a task I forgot": which one is still to come, and what to do with it too."""
    said = "" if lang.of(text) == "bn" else re.sub(rf"^{_BEFORE}", "", sense.simple(text), flags=re.I)
    return _whole(rf"(?:{_THERE_IS} )?{_ONE}task (?:that |which )?(?:i|we) (?:forgot|missed|(?:want|need|have) to (?:talk about|ask about|change|edit|update|modify))(?: about)?(?: it)?"
                  r"|(?:change|edit|update|modify) (?:(?:an?|the|my|some|this|that) task|one of (?:my|the) tasks)", said) is not None


def named(text):
    """The name in "the task is talk to CO", "it's called talk to CO" or "no, I said talk to CO"."""
    if lang.of(text) == "bn":
        said = plain(text).strip(" ।.!?,")
        said = re.sub(plain(rf"^(?:(?:না|সরি|আমি বলেছি|আমি বলছি|মানে)[\s,]+)*(?:(?:{_BN_IT}(?:র)?|কাজের|টাস্কের) )?(?:নাম(?:টা)?(?: (?:হলো|হল|হচ্ছে|হইলো))?[\s,]+)?"), "", said)
        return re.sub(plain(rf"(?: নামের?)?(?: ?{_BN_THING}{_BN_THE})?$"), "", said).strip(" ,")
    said = re.sub(rf"^(?:(?:no|nope|sorry|wait|oh|oops|not that(?: one)?|i (?:said|meant|mean))[\s,.!]+)*{_BEFORE}", "", sense.simple(text), flags=re.I).strip(" ,.")
    said = re.sub(rf"^(?:{_THERE_IS} )?{_ONE}(?:task|reminder|to-?do)[\s,.:;-]+(?=\S)", "", said, flags=re.I)
    return re.sub(rf"^{_NAMED}", "", said, flags=re.I).strip(" ,.")


def answer(text, now, mine):
    """(the name, the day and time or None) in the answer to "Which task?"."""
    name = named(text)
    if lang.of(text) != "bn":
        return _tidied(name, now, mine)
    found = bangla_when(name, now)
    return (found.rest.strip(" ,।"), found) if (found.day or found.time) and not best(name, mine.tasks, .97) else (name, None)


def is_new(text, mine):
    """Is it an order for a new task?"""
    if lang.of(text) == "bn":
        return re.search(plain(r"(?<!\S)(?:যোগ|অ্যাড|এড|add) "), plain(text)) is not None
    said = sense.simple(text)
    return re.match(r"(?:add|create|insert|make|new|remind)\b", said, re.I) is not None and (orders._begins_with_add(said, mine) or re.match(r"(?:add|remind) ", said, re.I)) is not None


def nearest(name, tasks):
    """The one task that this could be, when the ears got its name half wrong. Only to ask about, never to change."""
    ranked = sorted(((score(name, x.title), -n) for n, x in enumerate(tasks)), reverse=True)
    if ranked and ranked[0][0] >= .45 and (len(ranked) == 1 or ranked[0][0] - ranked[1][0] >= .1):
        return tasks[-ranked[0][1]]


def _tidied(words, now, mine):
    """(the name, its day and time) in "talk to CO in office for today at 6 pm"."""
    title, _, _ = orders._take(re.sub(rf"^{_NAMED}", "", words.strip(" ,.:;-"), flags=re.I), mine)
    found = pull_when(title, now)
    if not (found.day or found.time) or best(title, mine.tasks, .97):
        return re.sub(r"(?<=\w) (?:task|reminder)$", "", title, flags=re.I), None
    short, _, _ = orders._take(re.sub(_TIME_OF_IT, "", found.rest, flags=re.I), mine)
    return short, found


# ---------------------------------------------------------------- what they mean

def only_reschedule(text):
    """"Reschedule", "I want to reschedule": what, and to when, is still to come."""
    said = "" if lang.of(text) == "bn" else sense.simple(_RESCHEDULE.sub("reschedule", text))
    return _whole(rf"{_BEFORE}(?:reschedule|postpone)(?: please| now| something| tasks?)?", said) is not None


def read(text, now, mine, asked=False):
    """The name and the order. None for anything else. asked: Bolt has just asked them something, so a bare name is the answer to that."""
    shorter = _without_the_hour_before(text)
    found = (_read_bangla if lang.of(text) == "bn" else _read_english)(shorter, now, mine, asked)
    return found or (Already("", shorter) if shorter != text and lang.of(text) != "bn" else None)


def _read_english(text, now, mine, asked):
    said = sense.simple(_RESCHEDULE.sub("reschedule", text))
    began = said
    if re.search(rf"\b{_CHANGE}\b", said, re.I) and not re.match(r"(?:add|create|remind|make|insert) ", said, re.I):  # "do not add a new task, reschedule talk to CO"
        said = " ".join(_NOT_NEW.sub(" ", said).split()).strip(" ,.;!") or said
    begin = _HEARD_AS_THERE_IS.sub(lambda m: (m["have"] or "there is") + (m["al"] or "") + " a task", re.sub(rf"^{_BEFORE}", "", said, flags=re.I))
    begin = _OLD_ONE.sub(lambda m: m["v"] + " ", re.sub(rf"^{_BEFORE}", "", _NO_NAME_THERE.sub("", begin), flags=re.I))
    if m := _whole(rf"(?:{_THERE_IS} )?{_ONE}task (?:that |which )?(?:i|we) (?:want|need|have|would like|wish|had|wanted) to (?P<v>reschedule|move|shift|postpone|delay|delete|remove|rename|cancel)(?: it)?(?P<w> .+)?", begin):
        return Already("", f"{m['v']} a task{m['w'] or ''}") if not m["w"] or _only_a_time(m["w"], now) else None
    if _whole(r"(?:(?:and|so|yes)[\s,]+)*(?:it|that|this) (?:is|was)(?: already| now| all)* (?:finished|completed|complete)", said):
        return Already("", "mark it as done")
    if begin != began and (m := _whole(rf"(?:not that(?: one)?[\s,.!]+)?(?P<r>{_CHANGE} (?P<x>.+))", begin)) and (_whole(_IT + r"\b.*", m["x"]) or best(pull_when(m["x"], now).rest, mine.tasks, .75)):
        return Already("", m["r"])  # "no, reschedule call the bank", "I am trying to reschedule call the bank"
    if (alone := _with_an_order(" lastone " + begin, now, mine, True, _ON_THEIR_OWN)) and alone.name == "lastone":
        return Already("", alone.order)
    if _whole(rf"(?:i|we) do not need {_IT}(?: any ?more| any longer| now)?|{_IT} is (?:not|no longer) (?:needed|necessary|required)(?: any ?more| any longer| now)?", begin):
        return Already("", "delete it")
    begin = _LAST_ONE.sub("the task lastone", begin)
    there = re.match(rf"(?P<there>{_THERE_IS} )?{_ONE}(?:{orders._known(mine)}(?:'s)?(?: (?:section|project))? )?(?:task|reminder|to-?do)s?(?=[\s,.:;-]+\S)", begin, re.I)
    rest = begin[there.end():] if there else " " + begin
    found = _with_an_order(rest, now, mine, bool(there)) or not there and _with_an_order(" " + re.sub(rf"^(?:{_THERE_IS} )(?:(?:an?|the|my|our) )?", "", begin, flags=re.I), now, mine, False)
    if found:
        return Already("", found.order.replace("it", "the last added task", 1)) if found.name == "lastone" else found
    if there:
        return None if asked else _only_named(rest, there, now, mine)
    if not asked and any(x.title.casefold() == said.casefold() for x in mine.tasks) and not errands.find(said):  # "buy milk", when that is there already
        return Already(said, "")
    if put_right := _named_later(begin, now, mine):
        return Already("", put_right)
    return Already("", said) if _RESCHEDULE.search(text) and "reschedule" not in text.casefold().split() and re.match("reschedule ", said, re.I) else None


def _with_an_order(rest, now, mine, there, only=()):
    """"talk to CO reschedule it for tomorrow". Without "there is a task" before it, only a name that they have will do."""
    found = []
    rest, them = re.subn(_BOTH, "it", rest, flags=re.I)
    for pattern, order, sure in (x for x in _DEEDS if not only or x[1] in only):
        for start in (m.start() for m in re.finditer(r"(?<=\w)[\s,.;:!-]+", rest)):
            m = pattern.match(rest, start)
            if not m or "p" in m.groupdict() and not _a_place(m["p"], mine) or "n" in m.groupdict() and (_a_place(m["n"], mine) or not _a_name(m["n"], now)):
                continue
            if "w" in m.groupdict() and not (_only_a_time(m["w"], now) or order == "move it{w}" and not m["w"]):
                continue
            name = _name_before(rest[:start], now, mine)
            fits = 1 if name and them and several(name, mine.tasks) else max((score(name, x.title) for x in mine.tasks), default=0) if name else 0
            if sure and order.startswith("{v}") and m["v"].lower() in ("move", "shift", "put", "bring", "set", "change", "make", "update", "transfer", "switch") and m["r"]:
                sure = _only_a_time(m["r"], now) or _a_place(m["r"], mine)  # and not "move it to the garage"
            if name and (fits >= .85 or there and (sure or fits >= .64)) and not (not there and order.startswith("{v}") and m["v"].lower() in ("make", "finish", "complete")):
                found.append((fits, len(found), Already(name, _plainly(order.format(**{k: v or "" for k, v in m.groupdict().items()})))))
    return max(found, key=lambda x: (x[0], -x[1]))[2] if found else None


def _name_before(words, now, mine):
    """The name, without the reason that comes after it: "talk to CO, I can't do it today"."""
    words = _IS_THERE.sub("", re.sub(rf"^{_NAMED}", "", words.strip(" ,.:;-"), flags=re.I))
    name, _ = _tidied(words, now, mine)
    if (why := _WHY.search(words)) and why.start() > 1 and not best(name, mine.tasks, .97):
        name, _ = _tidied(words[:why.start()], now, mine)
    return name


def _plainly(order):
    """"Move it to tomorrow and the time to 5 pm" is "move it to tomorrow at 5 pm"."""
    order = re.sub(r"[\s,]+(?:and |but )?not (?:for |on )?(?:today|tomorrow|tonight|now|this week)$", "", order, flags=re.I)
    return re.sub(r"[\s,]+and (?:the |its )?(?P<x>time|hour|date|day)(?: (?:to|at|as|is|on|for))? ", lambda m: " at " if m["x"].lower() in ("time", "hour") else " ", order, flags=re.I)


def _only_named(rest, there, now, mine):
    """"There is a task named talk to CO", and nothing more. A new one is still an order to add it."""
    name, at = _tidied(rest, now, mine)
    if not name or re.match(rf"{orders._LEAD}{_FIND} ", there[0], re.I):
        return None
    same = [x for x in mine.tasks if score(name, x.title) >= .9]
    if same and (not at or not at.repeat and any(x.day == at.day and at.time in (None, x.time) for x in same)):
        return Already(name, "")
    return Already(name, "") if there["is"] and not at and re.match(rf"[\s,.:;-]+{_NAMED}", rest, re.I) else None


def _named_later(said, now, mine):
    """"Reschedule a task, the task is talk to CO, for tomorrow at 5", "reschedule it talk to CO for tomorrow", or the name at the very end."""
    verb = r"(?P<v>reschedule|move|shift|postpone|delay|change|delete|remove|cancel|rename|finish|complete)"
    m = (re.match(rf"{verb} (?:(?:an?|one|the|my|this|that|another) )?(?:task|reminder)[\s,.:;-]+{_NAMED}(?P<n>.+)$", said, re.I)
         or re.match(rf"{verb} it[\s,.]+(?:(?:i mean|the task|the one|named|called)[\s,]+)*(?P<n>.+)$", said, re.I))
    if m and best(pull_when(m["n"], now).rest.strip(" ,."), mine.tasks, .85):
        return f"{m['v']} " + re.sub(r"[.,;]+ (?=(?:for|to|on|at|by|tomorrow|today)\b)", " ", m["n"], flags=re.I)
    m = _whole(rf"{verb} it (?P<w>.+?)[\s,.]+(?:(?:i mean|there is|it is)[\s,]+)*(?:(?:an?|the|my) )?(?:task|one) (?:named|called|name) (?P<n>.+)", said)
    if m and _only_a_time(m["w"], now) and best(m["n"], mine.tasks, .85):
        return f"{m['v']} {m['n']} {m['w']}"


# ---------------------------------------------------------------- the same in Bangla

_BN_THING = r"(?:কাজ|টাস্ক|রিমাইন্ডার)"
_BN_THE = r"(?:টা|টি|টাকে|টিকে)?"
_BN_IT = r"(?:ওইটা|ঐটা|সেইটা|এইটা|অইটা|ওটা|সেটা|এটা|ওটি|সেটি|এটি|(?:(?:ওই|ঐ|সেই|এই) )?(?:কাজ|টাস্ক)(?:টা|টি))"
_BN_IS = r"(?:আছে|ছিলো|ছিল|রয়েছে|আসে|রাখা আছে|দেওয়া আছে|যোগ করা আছে|যোগ করেছিলাম|যোগ করেছি|দিয়েছিলাম|দিয়েছি)(?: না)?"
_BN_DO = r"(?:করে (?:দাও|দিন|দিও|দেন|দেবে|ফেলো|রাখো)|করো|করুন|করবে|কর)"
_BN_RESCHEDULE = r"(?:(?:রি|রে)[- ]?(?:শি|সি|শে|সে|স্কে|শ্কে|শ|স)(?:ডি|ড)(?:উ|য়ু)?ল|reschedule|re[- ]schedule|reshedule|resedule)"
_BN_BEFORE = r"^(?:(?:শোনো|শোন|শুনো|আচ্ছা|ওকে|দেখো|এই|হ্যাঁ|বোল্ট|bolt|আমি বলছি|আমি বলেছি|বলছি)[\s,]+)*(?:যে )?"


_THIS, _OF_THIS = plain("এটা") + " ", plain("এটার") + " "


def _bangla_time(order, now):
    """"এটা কাল বিকেল পাঁচটায় দাও", and "এটার সময় বদলে কাল বিকেল পাঁচটা করো": always "এটা ... সরাও"."""
    order = re.sub(plain(r"^এটার (?:সময়|তারিখ|টাইম|ডেট|রিমাইন্ডার)(?:টা)?(?: (?:ও|আর) (?:সময়|তারিখ)(?:টা)?)? (?:(?:বদলে|পাল্টে|বদলিয়ে|চেঞ্জ করে|পরিবর্তন করে) )?"), _THIS, order)
    m = _whole(plain(r"(?P<t>এটা .+?)(?<!িয়ে) (?:করে দাও|সেট করো|দাও|দিন|দিও|করো|করুন|রাখো|হবে|করবো|করব|নাও)"), order)
    return m["t"] + " " + plain("সরাও") if m and orders.time_for_it(m["t"], now) else order


def _read_bangla(text, now, mine, asked):
    said = re.sub(plain(_BN_BEFORE), "", plain(" ".join(text.split())).strip(" ।.!?"), flags=re.I)
    before = said
    said = re.sub(rf"(?<!\S){plain(_BN_NOT_NEW)}", "", said).strip(" ,।") or said
    if not re.search(plain(r"(?<!\S)(?:যোগ|অ্যাড|এড|add) "), said) and re.search(plain(rf"(?<!\S){_BN_RESCHEDULE} কর"), said, re.I):
        said = re.sub(plain(rf"(?<!\S){_BN_RESCHEDULE} (?:{_BN_DO}|করে|করতে (?:হবে|চাই))(?!\S)[\s,]*"), "", said, flags=re.I).strip(" ,")
        said = re.sub(plain(r" (?:দাও|দিন|দিও)$"), "", said) + " " + plain("সরাও")
    one = r"(?:(?:একটা|একটি|১টা|1টা|যে) )?"
    m = (re.match(plain(rf"(?:আমার |আমাদের )?(?P<n>\S.*?) (?:নামের|নামে|নাম দিয়ে|বলে) (?:আমার )?{one}{_BN_THING}(?:টা|টি)? {_BN_IS}(?P<r>(?:[\s,।]+.+)?)$"), said, re.I)
         or re.match(plain(rf"(?:(?:আমার|আমাদের|লিস্টে|তালিকায়) )*{one}{_BN_THING}(?:টা|টি)? {_BN_IS}[\s,।]+(?:(?:যার|যেটার|কাজটার|টাস্কটার|তার|ওটার|সেটার|এটার) )?(?P<named>নাম(?:টা)?(?: (?:হলো|হল|হচ্ছে|হইলো))?[\s,]+)?"
                           rf"(?P<n>\S.*?)(?P<named2> নামের?)?(?P<r>(?:[\s,।]+{_BN_IT}(?:কে|র|রে|ই)? .+)?)$"), said, re.I))
    if not m:
        return Already("", said) if said != before else None
    name, order = m["n"].strip(" ,।"), m["r"].strip(" ,।")
    order = re.sub(plain(rf"^{_BN_IT}(?P<of>র)?[ ]"), lambda x: _OF_THIS if x["of"] else _THIS, re.sub(plain(rf"^({_BN_IT})(?:কে|রে|ই)[ ]"), r"\1 ", order))
    if order:
        order = order if order.startswith((_THIS, _OF_THIS)) else _THIS + order
        return Already(name, _bangla_time(order, now))
    if asked:
        return None
    at = bangla_when(name, now)
    if best(name, mine.tasks, .9):
        return Already(name, "")
    return Already(name, "") if (m.groupdict().get("named") or m.groupdict().get("named2") or re.search(plain(r" নামের? "), said)) and not at.day else None
