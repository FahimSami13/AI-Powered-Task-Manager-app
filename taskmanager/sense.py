"""Understands English sentences in the person's own words, where the fixed wordings of understand.py do not fit.

It looks for what they want anywhere in the sentence (tick off, move, delete, rename, ask, add), and for which of
their own tasks the other words are about (match.py). bangla_sense.py does the same for Bangla.

    read("I already called the bank", ...)       -> Command("done", "call the bank")
    read("make the bank call at 4 instead", ...) -> Command("move", "the bank call", time=16:00)
"""

import re
from collections import namedtuple
from dataclasses import replace
from datetime import datetime, timedelta

from .match import SAME_WHEN_DONE, VERB_OF, best, like
from .understand import _TASK_WORDS, Command, capital, understand
from .when import pull_when

Mine = namedtuple("Mine", "tasks sections projects ticked here there", defaults=((), None, None))  # open tasks, sections, projects, what was ticked off lately, "this project", and the place they opened just before

# These come from an exact wording, so there is nothing to improve
CERTAIN = {"yes", "no", "help", "silence", "teach", "call_me", "my_name", "learned", "forget_all", "short", "speak", "language",
            "theme", "open", "add_section", "add_project", "brief", "overdue", "next", "repeat", "how", "hello", "name", "thanks", "bye"}

_LEAD = re.compile(
    r"^(?:(?:hey|hi|hello|ok|okay|so|well|um+|uh+|erm?|hmm+|oh|alright|right|now|also|then|and|please|kindly|just|listen|look|dear|bro|"
    r"assistant|task manager|sir|actually|basically|anyways?|yes|yeah)\b[\s,.!]+|"
    r"(?:can|could|would|will) (?:you|u)(?: please| kindly| just)?\s+|"
    r"i(?: just| really)? (?:want|need) (?:you )?to (?=(?:add|create|make|delete|remove|see|know|hear|change|mark|set|move|open|check|cancel|put|"
    r"schedule|reschedule|rename|remind|tell|show|read|list|give|note|write|start)\b)|i(?: want| need| would like)(?: for)? you to\s+|"
    r"(?:can|could|shall|should) we (?=(?:do|move|have|make|change|shift|push|put|postpone|reschedule|cancel|delete|drop)\b)|"
    r"i would like to (?=(?:add|create|see|know|hear|change|set|move|check)\b)|"
    r"(?:by the way|you know(?: what)?|the thing is(?: that)?|(?:just )?one (?:more|other|last) thing(?: is)?|"
    r"(?:you are|you were|that is|he is|she is) (?:so |very |totally |absolutely |quite )?(?:right|correct|true)|true|fair enough|good (?:idea|point|thinking)|makes sense|"
    r"what (?:i|we) (?:need|want|mean|would like|am saying|am trying to say) is(?: that)?)[\s,:]+(?=\S+ \S)|i (?:think|guess|suppose|believe|feel like)(?: that)? (?=(?:i|we)\b)|"
    r"i was (?:just )?(?:thinking|wondering)(?: that| if)? (?=(?:i|we)\b)|"
    r"(?:go ahead and|help me(?: to)?|do me a favou?r and|try to|be a dear and)\s+)", re.I)
_TRAIL = re.compile(r"[\s,.!]+(?:please|for me|thanks|thank you|okay|ok|if you can|will you|would you|right away|as well|too|also|yaar|bro|sir)[.!?]*$", re.I)
_SHORTCUTS = [(re.compile(rf"\b{old}\b", re.I), new) for old, new in (
    ("i'?ve", "I have"), ("i'?m", "I am"), ("i'll", "I will"), ("i'd like", "I would like"), ("i'd", "I would"), ("we've", "we have"),
    ("gotta", "have to"), ("gonna", "going to"), ("wanna", "want to"), ("lemme", "let me"), ("gimme", "give me"), ("don'?t", "do not"),
    ("doesn'?t", "does not"), ("didn'?t", "did not"), ("haven'?t", "have not"), ("hasn'?t", "has not"), ("isn'?t", "is not"),
    ("can'?t", "can not"), ("won't", "will not"), ("what(?:'?s|'re)", "what is"), ("when(?:'s|'re)", "when is"), ("where's", "where is"),
    ("who's", "who is"), ("how's", "how is"), ("that's", "that is"), ("it's", "it is"), ("there's", "there is"), ("let'?s", "let us"),
    ("tmrw|tmr|tomorow|tommorow|tommorrow", "tomorrow"), ("todays", "today's"))]

_DONE_WORDS = r"(?:done|complete|completed|finished|over|sorted|ready|sorted out|taken care of|out of the way)"
_ANYMORE = r"(?: any ?more| any longer| now)?"
_NEVER_MIND = r"(?:cancelled|canceled|not needed|no longer needed|not necessary|off|called off|not happening)"
_MOVE_FOR_SURE = r"move|reschedule|re-schedule|postpone|push|shift|delay|defer|prepone|advance|snooze"
_MOVE_MAYBE = r"change|set|make|put|bring|switch|update|adjust|do|have|keep|extend|take|let us do|let us have|let us make"
_EARLIER = r"\b(?:earlier|before|ahead|prepone|advance|sooner)\b|\bbring\b.*\bforward\b"
_ALL = r"(?:everything|every|all|each)(?: of)?(?: my| the| these| those)?(?: open| pending| remaining| other)?(?: tasks?| things?| items?)?"
_THIS = {"it", "that", "this", "that one", "this one", "them", "those", "these", "both", "both of them", "all of them"}
_COLOURS = {"dark": True, "black": True, "darker": True, "night": True, "light": False, "white": False, "lighter": False, "bright": False, "brighter": False}

_QUESTION = (r"(?:what|which|when|where|who|whom|whose|why|how|is|are|am|was|were|do i|do we|do you|does|did|will|should|would|shall|have i|has|"
             r"any|anything|tell me|show|read|list|give me|check|display|let me (?:see|know|hear)|see|say my|"
             r"remind me (?:what|when|which|how|(?:about|of) my (?:\\w+ )?(?:tasks?|day|schedule|plans?|dues?|work|list|to-?dos?|jobs|deadlines|calendar|appointments|meetings))|today's|tomorrow's|tasks?)\b")
_ASKING = _TASK_WORDS | set("""happening happen happens free busy available plate going was were been did will would could shall should please us we our you
your know want hear say check remind so really currently moment at by later before after with from supposed tasks' ones about think
stuff hey hi there's here exactly also full complete whole read's another being pending time times date dates today tomorrow give when at
start first begin most important urgent pressing priority priorities top highest main matters right working mind like calendar booked empty off nothing something scheduled seem display let not no late missed miss behind
finished completed done accomplished achieved past overdue forgot forgotten next upcoming coming soon then have had has it's
appointments remaining summary overview rundown recap status update report brief than more other morning evening afternoon night section category project list sections projects""".split())
_ASKS = (r"(?:is|are|was|were|does|am|should|has|shall|will|which|what|when|where|who|why|how)\b|"
         r"(?:do|did|have|had|can|could|would) (?:i|we|you|he|she|they|anyone|it)\b")
_COUNT = r"\bhow (?:many|much)\b|\b(?:number|count) of\b"
_FINISHED = r"\b(?:finished|completed|done|did|accomplished|achieved|complete|finish)\b"
_LATE = r"\b(?:late|miss|missed|overdue|behind|past due|forgot|forgotten)\b"
_NOW = r"\bmost (?:important|urgent|pressing)\b|\b(?:top|highest|first|main) priority\b|\bmatters most\b|\b(?:should i (?:do|start|be)|do i (?:do|start)|to do|work on) (?:now|first|next|right now|doing|with)\b|\bwhat now\b|\bwhere (?:do|should) i (?:start|begin)\b"
_COMING = r"\b(?:next|coming up|upcoming|up next|soon)\b"

# First words of the things people have to do. "Buy milk" is a task even when nobody says "add".
VERBS = set("""buy call phone ring pay send get take bring pick drop wash clean cook make bake fix repair renew book reserve order collect deliver post
mail email text message write read study learn practise practice revise prepare finish complete submit file print sign scan upload download
review check update change replace install charge fill empty water feed walk run jog exercise train stretch swim visit meet see attend join
go leave return exchange cancel clear sort organise organize pack unpack move paint cut trim sew iron fold hang dry sweep mop vacuum dust
polish shave shower bathe brush floss sleep wake eat drink fast pray recite donate give lend borrow withdraw deposit transfer invest save
apply register enrol enroll vote interview hire train teach coach help assist support plan design draw build test debug deploy publish
record edit translate research find search look ask tell inform invite thank congratulate wish contact follow reply respond confirm schedule
arrange discuss present report measure weigh plant harvest mow rake dig carry load unload park drive ride service refuel tidy decorate wrap
shop sell return catch start stop set turn lock unlock close open remove throw recycle burn refill recharge backup sync clip shorten""".split())
_NOT_ALONE = {"go", "find", "look", "search", "tell", "ask", "open", "start", "stop", "set", "turn", "make", "help", "see", "check", "find", "show",
              "test", "present", "play", "record", "report", "file", "plan", "review", "present", "support", "design", "change", "remove", "cancel", "clear",
              "close", "complete", "finish", "move", "run", "call", "ring", "phone", "sort", "drop", "iron", "book", "water", "text", "dry", "light", "plant"}
_ABOUT_SOMEONE = r"\b(?:him|her|them|it|there|then|so|that|this|one)\b"


def simple(text):
    """The sentence without the polite and the empty words around it, and with "I've" written out."""
    text = " ".join(re.sub(r"[\"“”]", "", text).replace("’", "'").split())
    if text.isupper():
        text = text.lower()
    for old, new in _SHORTCUTS:
        text = old.sub(new, text)
    text = re.sub(r"^.*\b(?:i mean|i meant|no wait|sorry)\b,? (?=\S+ \S+ \S)", "", text, flags=re.I)  # they corrected themselves
    while True:
        shorter = _TRAIL.sub("", _LEAD.sub("", text)).strip(" ,")
        if shorter == text or not shorter:
            break
        text = shorter
    return re.sub(r"(?<![ap]\.m)[.!?,\s]+$", "", text)


def _whole(pattern, text):
    return re.fullmatch(pattern, text, re.I)


# "I can't make it to the gym today, move it to tomorrow": the gym is what moves
_CANNOT = (r"(?:i|we) (?:can|could|will|am|are) not (?:be able to |going to |able to )?(?:(?:make it to|go to|come to|get to|get|do|attend|make|have|finish|join) )?"
           r"(?P<t>.+?)[,.;]? (?:so |but |and |please |then |maybe )*(?:(?:let us|i will|we will|i can|we can|can we|can you) )?(?:(?:instead|rather) )?"
           r"(?:(?:move|do|push|shift|reschedule|postpone|make|change|put|have) (?:it|that|this)|go|it (?:will|has to|should|can) be|it is) (?P<w>.+)")


def past(word):
    """"called" -> call, "bought" -> buy, and None for a word that is not something they did."""
    word = word.lower()
    if word in SAME_WHEN_DONE or word in VERB_OF:
        return VERB_OF.get(word, word)
    if len(word) < 4 or not word.endswith("ed"):
        return None
    for verb in (word[:-2], word[:-1], word[:-3], re.sub("ied$", "y", word)):
        if verb in VERBS:
            return verb
    return word[:-2] if len(word) > 5 and not word.endswith("eed") else None


_NOT_DEEDS = {"get", "want", "think", "know", "say", "hear", "feel", "have", "need", "decid", "decide", "like", "forget", "see", "plann", "add", "hop", "lov", "tri"}


# ---------------------------------------------------------------- one thing after another

def split(text, understood):
    """"add milk and call Rahim" is two commands. understood(part) says if one can stand alone."""
    then = r"(?:(?:then|also|after that|after it|afterwards|finally)\s+)*"
    pieces = re.split(rf"\s*(?:,\s*(?:and\s+)?{then}|;\s*|\s+and\s+{then}|\s+(?:then|also|after that|afterwards)\s+|\.\s+{then})", simple(text), flags=re.I)
    pieces = [p for p in pieces if p]
    if not 2 <= len(pieces) <= 6 or _whole(_CANNOT, simple(text)):
        return [text]
    early = _whole(rf"(?P<w>(?:for |on )?{_SOME_DAY}),? (?P<r>.+)", pieces[0])
    if early:  # "tomorrow I have to visit the bank, buy fish and call my brother"
        parts = split(simple(text)[len(early["w"]):].strip(" ,"), understood)
        return [f"{p} {early['w']}" if not pull_when(p, datetime.now()).day or not re.search(_SOME_DAY, p, re.I) else p for p in parts] if len(parts) > 1 else [text]
    if planned := _each_with_its_time(pieces):
        return planned if all(map(understood, planned)) else [text]
    many = len(pieces) > 2
    lead = re.match(r"(?:(?:please )?(?:add|note down|write down|schedule|(?:put|set)(?= \w+ing\b))|remind me to|remind me|i (?:have|need) to|i must|do not forget to|"
                    r"remember to)\s+(?:a (?:new )?(?:task|reminder) (?:to |for )?)?", pieces[0], re.I)
    if not lead and _is_task(pieces[0]) and all(map(_is_task, pieces[1:])) and not (
            not many and _whole("go|come|run|drive", pieces[0].split()[0]) or _whole(_TALKS, pieces[0].split()[0]) and any(_whole(_AFTER_TALK, p.split()[0]) for p in pieces[1:])):
        parts = [f"add {p}" for p in pieces]
        return parts if all(map(understood, parts)) else [text]  # "call the plumber and pay the rent"
    if lead and _without(lead, pieces[0]).lower() in VERBS:  # "add wash and iron the clothes"
        return [text]
    parts = [pieces[0]]
    for piece in pieces[1:]:
        if lead and (when := _whole(r"(?P<w>in the (?:morning|afternoon|evening)|at (?:night|noon)|at \d{1,2}(?:[:.]\d\d)?(?: ?[ap]\.?m\.?)?|tonight),? (?P<r>\S+ .+)", piece)):
            piece = f"{when['r']} {when['w']}"  # "and in the evening call my brother"
        first = piece.split()[0].lower()
        if _starts_command(piece) and not (lead and first == "make" and not _whole(r"make (?:an? |the )?(?:new )?(?:section|category|project|task|reminder|list)\b.*", piece)):
            parts.append(piece)
        elif _whole(r"an? (?:new )?(?:section|category|project)\b.+", piece) and re.match(r"(?:add|create|make|start|open)\b", pieces[0], re.I):
            parts.append(f"add {piece}")
        elif past(first) and len(piece.split()) > 1 and _whole(r"(?:i|we)\b.*", pieces[0]):  # "I called the bank and bought the flowers"
            parts.append(f"I {piece}")
        elif first in ("to", "i") and lead or first in VERBS and lead and not re.search(_ABOUT_SOMEONE, piece, re.I) and (many or not _whole(r"(?:\S+ )?(?:go|come)\b.*", _without(lead, parts[-1]))):
            parts.append(f"{lead[0].strip()} {re.sub('^to ', '', piece, flags=re.I)}")
        else:
            return [text]
    return parts if all(map(understood, parts)) else [text]


_SOME_DAY = (r"(?:today|tomorrow|tonight|(?:on |this |next )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|this (?:morning|afternoon|evening|weekend)|next week)"
             r"(?: (?:morning|afternoon|evening|night))?")
_NO_PLAN = (r"(?:i|we|he|she|they|it|you|there|my|our|his|her) (?!(?:have|need|must|will|should|am|are|has|got)\b)|(?:delete|remove|cancel|mark|tick|move|reschedule|postpone|rename|create|open|show|turn|switch|change|shift|push|set|"
            r"make it|put|what|when|which|where|who|how|why|is|are|do|does|did|can|could|if|no|not|between|from)\b")


def _each_with_its_time(pieces):
    """"Office in the morning, market in the afternoon and dinner at 9" is a plan with three things. [] for anything else."""
    now, parts = datetime.now(), []
    for n, piece in enumerate(pieces):
        said = re.sub(r"^(?:(?:i|we) (?:have|need|must|will|should|have got|am going)(?: to)?|add|remind me to|remind me about|to|then) ", "", piece, flags=re.I)
        found = pull_when(piece, now)
        rest = pull_when(said, now).rest
        if not found.time or found.repeat or not rest or re.match(_NO_PLAN, piece, re.I) or past(rest.split()[0]) and rest.split()[0].lower() not in VERBS or re.match(_NOT_TASKS, rest, re.I):
            return []
        if n and rest.split()[0].lower() not in VERBS and len(rest.split()) < 3 and (call := re.match(rf"(?:{_TALKS})(?= )", parts[0].removeprefix("add "), re.I)):
            said = f"{call[0]} {said}"  # "call mum at 5 and dad at 6"
        parts.append(f"add {said}")
    return parts


_TALKS = "call|phone|ring|meet|visit|see|text|email|message|go|write|contact"
_AFTER_TALK = "ask|tell|discuss|see|check|show|give|thank|congratulate|wish|say|talk|collect|pick|get|bring|take"


def _is_task(piece):
    return piece.split()[0].lower() in VERBS and len(piece.split()) > 1 and not re.search(_ABOUT_SOMEONE, piece, re.I)


def _without(lead, text):
    return text[len(lead[0]):] if text.startswith(lead[0]) else text


_STARTS = (r"(?:add|delete|remove|cancel|mark|tick|move|reschedule|postpone|rename|remind me|create|open|show|turn (?:on|off)|switch|what|when|how many|"
           r"i (?:have|just|already|did|need|must|will)|do not forget|remember to|make (?:a|the)|put|note|write down|set)\b.*")


def _starts_command(piece):
    if not _whole(_STARTS, piece):
        return False
    words = piece.lower().split()
    return words[0] not in ("open", "make", "put", "write", "set", "cancel", "remove") or len(words) > 2


# ---------------------------------------------------------------- reading one sentence

def read(text, now, first, mine):
    """A better command than first, which the fixed wordings gave, or first itself."""
    if first.kind in CERTAIN:
        return first
    said = simple(text)
    if not said:
        return first
    if first.kind in ("unknown", "add") and said.lower() != text.lower():
        again = understand(said, now, mine.sections, mine.projects)
        if again.kind != "unknown":
            first = again
            if first.kind in CERTAIN:
                return first
    said, section = _in_section(said, mine)
    asking = re.match(_ASKS, said, re.I)  # a question never changes a task
    for look in (_about_the_app, _what_time) if asking else (_about_the_app, _what_time, _another_time, _undone, _done, _delete, _rename, _move):
        found = look(said, now, mine)
        if found:
            return found
    if asking and first.kind in ("delete", "done", "move"):
        first = Command("unknown")
    if first.kind in ("place", "delete", "done", "move", "pending"):
        return first
    if re.match(_QUESTION, said, re.I):
        found = _question(said, now, mine)
        if found and not (found.kind == "unknown" and first.kind not in ("unknown", "add")):
            return found
        if first.kind != "add":
            return first
    found = _add(said, now, mine)
    if not found and first.kind == "add":
        found = first
    if found:
        return replace(found, section=found.section or section, missing=() if section else found.missing)
    if first.kind == "unknown":
        return Command("unknown", said, means="thing" if len(re.findall(r"[a-z]{2,}", said, re.I)) >= 2 else "")
    return first


def _named(name, groups):
    """The one of their sections or projects that sounds like this."""
    name = re.sub(r"^(?:the|my|our) ", "", name.strip(" ,"), flags=re.I)
    for g in groups:
        ours, theirs = g.name.lower().split(), name.lower().split()
        if len(ours) == len(theirs) and all(like(a, b) >= .75 for a, b in zip(ours, theirs)):
            return g


def _in_section(said, mine):
    """"in gym section add chest day" -> ("add chest day", Gym)"""
    m = _whole(r"(?:in|under|to|into|inside|for)(?: the| my)? (?P<g>\S+(?: \S+){0,2}?)(?: section| category| list| project)?,? (?P<rest>(?:add|put|create|note|write|make)\b.+)", said)
    group = m and _named(m["g"], mine.sections)
    return (m["rest"], group) if group else (said, None)


def _about_the_app(said, now, mine):
    if _whole(r"(?:no[, ]+|wait[, ]+|never ?mind[, ]+)*(?:(?:just |please )*(?:leave|keep|put|set|change|make) it (?:back )?(?:to )?(?:(?:the way|like|as|how|where|what) it was(?: before)?|alone|like before|as is)|(?:just )?leave it)", said):
        return Command("undo", means="leave")
    if _whole(r"(?:no[, ]+)?(?:(?:undo|un do)(?: (?:it|that|this|the last(?: one| thing| change)?))?|(?:bring|get|put|take) (?:it|that) back|i did not mean (?:that|to)(?: do that)?|"
              r"(?:go|change it) back|restore(?: it| that)?)", said):
        return Command("undo")
    if _whole(r"(?:no )?(?:that is|it is|you(?: a|')?re|you are|this is)? ?(?:wrong|not (?:right|correct)|not what i (?:said|meant|asked|wanted)(?: for)?|incorrect|mistaken)|"
              r"i did not (?:say|ask|mean|want) (?:that|for that|this)|you (?:got (?:it|that|me) wrong|misunderstood(?: me)?|did not (?:understand|listen|hear me)(?: me)?)|"
              r"you are not listening(?: to me)?|not that", said):
        return Command("wrong")
    if _whole(r"(?:no,? |nope,? )?i (?:meant|mean) \S+(?: \S+)?", said):  # and there is nothing that it could be about
        return Command("wrong")
    if _whole(r"(?:what|pardon|sorry|excuse me|come again|again|say (?:that|it) again|(?:can you )?repeat (?:that|it|yourself)|what (?:did|do) you (?:just )?(?:say|said)|"
              r"what was that|i (?:did not|could not|can not) (?:hear|catch|understand) (?:you|that|it)|one more time)", said):
        return Command("again")
    if _whole(r"(?:can|could|do|did) you hear me(?: now)?|are you (?:there|listening|working|awake|ok|okay)|(?:mic |sound )?(?:test|testing)(?: .*)?|(?:is )?anybody there", said):
        return Command("hearing")
    if _whole(r"(?:you are|you're|that is|this is|this app is)(?: so| very| really| the)? (?:great|good|awesome|amazing|nice|smart|best|cool|helpful|brilliant|wonderful|perfect|excellent|clever)(?: .{0,15})?|"
              r"(?:good|great|nice|well) (?:job|work|done|one)|well done|i (?:love|like) (?:you|it|this(?: app)?)|(?:great|nice|perfect|awesome|excellent|wonderful|cool|good|fine|super)", said):
        return Command("praise")
    m = _whole(r"i (?:am|feel)(?: (?:so|very|really|too|feeling|a bit|quite|not))* (?P<how>tired|sad|bored|stressed|sick|ill|exhausted|unhappy|lonely|angry|upset|sleepy|worried|scared|overwhelmed|well|"
               r"happy|good|great|fine|excited|okay|ok|hungry|thirsty|cold|hot)(?: today| now)?", said)
    if m:
        bad = m["how"].lower() not in ("happy", "good", "great", "fine", "excited", "okay", "ok", "well") or re.search(r"\bnot\b", said, re.I)
        return Command("feeling", on=not bad)
    m = re.search(r"\b(?P<c>" + "|".join(_COLOURS) + r")\b", said, re.I)
    if m and re.search(r"\b(?:background|theme|mode|screen|colou?rs?|look(?! (?:at|after|for|into|up|out|over|through)\b)|app)\b", said, re.I) and not re.search(
            r"\b(?:buy|remind|paint|wash|clean|tomorrow|today|every|each)\b", said, re.I):
        return Command("theme", on=_COLOURS[m["c"].lower()] != bool(re.search(r"\b(?:off|disable|stop|too|not|remove)\b", said, re.I)))
    if _whole(r"i (?:have|have got|still have) (?:so many |too many |many |a lot of |some |\S+ )?(?:tasks?|things to do)(?: left| to do)?", said):
        return Command("pending", means="busy" if re.search(r"\b(?:too|so) many\b|\ba lot\b", said, re.I) else "")
    if _whole(r"(?:i|we) (?:have|have got|still have) (?:so much|too much|a lot|lots|so many things|too many things)(?: of work| work)?(?: left)? to do(?: today| now| at the moment)?", said):
        return Command("pending", means="busy")
    if _whole(r"(?:(?:change|switch|give me|use|set|show me|i want|try)(?: to)? (?:the |a |my |an )?(?:new |another |different |other |next )?(?:background|theme|wallpaper)(?: picture)?)", said):
        return Command("theme", screen="next")
    for kind, noun in (("add_section", "section|category|folder|group"), ("add_project", "project")):
        m = (_whole(rf"(?:i (?:want|need|would like)|give me|create|make|add|open|start|set up|we need|have)(?: me)? (?:to (?:make|create|add|have|open|start) )?(?:an? |another |the )?(?:new |separate )?"
                    rf"(?:{noun})(?: (?:for|called|named|as|about|of|with the name|with name))?(?: my| our| the)?(?P<n> .+)?", said)
             or _whole(rf"(?:i (?:want|need|would like)|create|make|add|open|start|set up)(?: me)? (?:an? |another )?(?:new |separate )?(?P<n>\S+(?: \S+)?) (?:{noun})", said))
        if m and not _named(m["n"] or "", mine.sections if kind == "add_section" else mine.projects):
            return Command(kind, capital((m["n"] or "").strip(" ,:-")))
    for kind, groups in (("section", mine.sections), ("project", mine.projects)):
        m = _whole(rf"(?:delete|remove|get rid of|close)(?: the| my)? (?P<n>.+?) {kind}|(?:delete|remove|get rid of|close)(?: the| my)? {kind} (?:called |named )?(?P<n2>.+)", said)
        group = m and _named(m["n"] or m["n2"], groups)
        if group:
            return Command("drop", group.name, **{kind: group})


def _what_time(said, now, mine):
    asked = r"(?:(?:what|tell me|give me|do you know|do you have|is|say|know|the|current|exact|right|now|me)\s+)*"
    if _whole(rf"{asked}time(?: is it| is this| it is)?(?: right)?(?: now)?(?: here)?", said) and re.search(r"\b(?:what|tell|give|know|say|current|have)\b|time (?:is|now)", said, re.I):
        return Command("clock")
    if _whole(r"(?:what|which|tell me|give me|say|do you know)(?: is| the| what)* (?:today's |the |current )?(?:date|day)(?: of (?:the week|today))?(?: is)?(?: it| today)*(?: today| now)?|today's date|"
              r"what (?:date|day) (?:is|are) (?:it|today|we)(?: today| on)?|what is today|which day of the week is it", said):
        return Command("date")


def _strong(said, mine, good=.64):
    return bool(best(said, mine.tasks, good))


def exact(said, mine, good=.5):
    """The name of the one task that is meant, when the words alone are too few to find it again."""
    found = best(said, mine.tasks, good)
    return found[0].title if len(found) == 1 else said


def _another_time(said, now, mine):
    """"The meeting is at 12, not 11", or "I can't make it to the gym today, let's do it tomorrow"."""
    m = (_whole(_CANNOT, said) or _whole(r"(?P<t>.+?) (?:is|are|was|starts|should be)(?: actually| really| now)? (?P<w>.+?),?(?: and)? not (?:at |on |in )?[^ ]+(?: [ap]\.?m\.?)?", said)
         or _whole(r"(?P<t>(?:the|my|our|that) .+?) (?:is|are)(?: actually| really| now)? (?P<w>.+)", said))
    if m and not re.match(_QUESTION, said, re.I):
        title, to = _bare(pull_when(m["t"], now).rest), pull_when(re.sub(r"^(?:to|until|till|for) ", "", m["w"], flags=re.I), now)
        if (to.day or to.time) and not re.sub(r"\binstead\b", "", to.rest, flags=re.I).strip() and not to.repeat and _strong(title, mine):
            return Command("move", title, to.day, to.time, to.day_guessed)


def _undone(said, now, mine):
    """"I have not called the bank yet": it stays open. "The invoice is not done": back on the list."""
    m = (_whole(r"i (?:have|did|could|can) not (?:yet |been able to |really )?(?P<t>.+?)(?: yet| today)?", said)
         or _whole(r"(?:(?:mark|set) )?(?P<t>.+?)(?: is| are| as| has| was)+ (?:not |still not |un)(?:yet )?(?:done|finished|completed?|been done|been finished)(?: yet)?", said)
         or _whole(r"i (?:forgot|missed) (?:to )?(?P<t>.+)", said) or _whole(r"(?:re-?open|un-?tick|un-?check|un-?mark) (?P<t>.+)", said))
    return m and Command("undone", m["t"])


def _done(said, now, mine):
    m = _whole(rf"(?:mark |tick |check |cross |strike |set |close )?(?P<all>{_ALL})(?P<when> .+?)?(?: is| are)?(?: as)? (?:{_DONE_WORDS}|off)(?: now)?|"
               rf"(?:mark|tick|check|cross|strike)(?: off)? (?P<w1>today's|tomorrow's)? ?(?P<all2>{_ALL})(?P<w2> .+?)?(?: as)?(?: {_DONE_WORDS}| off)?|"
               rf"i (?:have )?(?:finished|completed|did|done) (?P<all3>{_ALL})(?P<w3> .+)?", said)
    m = m or _whole(rf"(?:mark |tick off |tick )?(?:all )?(?P<w1>today's) (?P<all>tasks|things|work)(?: is| are| as)* {_DONE_WORDS}(?P<when>)", said)
    if m:
        groups = m.groupdict()
        when = " ".join(filter(None, (groups.get(k) for k in ("when", "w1", "w2", "w3"))))
        found = pull_when(when, now) if when else None
        whole = (groups.get("all") or groups.get("all2") or groups.get("all3") or "").lower()
        inside = re.search(r"\b(?:today's|tomorrow's)\b", said, re.I)
        if inside and not (found and found.day):
            found = pull_when(inside[0], now)
        if not found or not re.sub(r"\b(?:as|is|are|from|for|of|on|in|due|tasks?|things?|work|my|the)\b", "", found.rest).strip() or whole == "everything" and found.day:
            return Command("done", everything=True, from_day=found and found.day)
    for pattern in (rf"(?:mark|check|tick|cross|strike|set|put|consider)(?: off)? (?P<t>.+?)(?: as| is| to| has been)*(?: already)? (?:{_DONE_WORDS}|off)",
                    r"(?:(?:mark|check|cross|strike)(?: off| out)|tick(?: off)?) (?P<t>.+)",
                    r"(?:i am |we are |i have |i )?(?:all )?(?:done|finished|through|completed?) (?:with )?(?P<t>.+)"):
        m = _whole(pattern, said)
        if m and pull_when(said, now).day is None and (_strong(m["t"], mine) or not re.match(r"(?:i |we )?(?:finish|complete)\b", said, re.I)):
            return Command("done", m["t"])
    m = _whole(rf"(?P<t>.+?)(?:,)?(?: is| are| was| were| has been| have been| got| had been| it is)?(?: already| now| all| finally)* {_DONE_WORDS}(?: now| already| today)?", said)
    if m and not re.match(_QUESTION, said, re.I) and _strong(m["t"], mine):
        return Command("done", m["t"])
    m = _whole(r"(?:i|we)(?: have| had| am| are)?(?: just| already| finally| now| also| actually| been)* (?P<v>[a-z]+)(?P<r> .+?)?(?: already| just now| today| now| finally| yesterday| this morning| earlier)*", said)
    if _whole(r"(?:i |we )?(?:have )?got .+", said) and _strong("get " + said.split("got ")[-1], mine, .75):
        return Command("done", "get " + said.split("got ")[-1])
    planned = m and re.match(r" to (\w+)", m["r"] or "", re.I)  # "I promised to help" is not done yet
    if m and past(m["v"]) and past(m["v"]) not in _NOT_DEEDS and not (planned and planned[1].lower() in VERBS):
        return Command("done", past(m["v"]) + (m["r"] or ""), on=True)
    words = said.split()
    if past(words[0]) and past(words[0]) not in _NOT_DEEDS and words[0].lower() not in SAME_WHEN_DONE | VERBS and len(words) > 1:
        title = " ".join([past(words[0]), *words[1:]])
        if _strong(title, mine, .6):
            return Command("done", exact(title, mine, .6))
    m = _whole(r"(?P<t>.+?)(?: is| are| was| were| has been| have been| got)?(?: already| now| just| finally)* (?P<v>[a-z]+)(?: already| now)?", said)
    if m and past(m["v"]) and past(m["v"]) not in _NOT_DEEDS and past(m["v"]) not in ("cancel", "cancell", "delete", "reschedul", "mov", "move") and not re.match(_QUESTION, said, re.I):
        title = f"{past(m['v'])} {m['t']}"
        if _strong(title, mine, .75):
            return Command("done", title)


def _delete(said, now, mine):
    m = _whole(rf"(?:delete|remove|clear|erase|cancel|wipe|get rid of)(?: out| away)? (?P<all>{_ALL}|my list|the list)(?P<when> .+)?", said)
    if m:
        found = pull_when(m["when"] or "", now)
        if re.search(_FINISHED, m["when"] or m["all"], re.I) or re.search(r"\b(?:finished|completed|done)\b", said, re.I):
            return Command("clear_done")
        if not re.sub(r"\b(?:from|for|of|on|in|my|the|list|tasks?|things?)\b", "", found.rest).strip():
            return Command("delete", everything=True, from_day=found.day)
    if _whole(r"(?:delete|remove|clear|erase) (?:all )?(?:the |my )?(?:finished|completed|done) (?:tasks?|ones|things|items)", said):
        return Command("clear_done")
    for sure, pattern in (
            (True, r"(?:delete|remove|erase|discard|scrap|trash|get rid of|kill)(?: away)? (?P<t>.+?)(?: from (?:my|the) (?:list|tasks|calendar|schedule))?"),
            (True, r"cancel (?P<t>.+)"),
            (True, r"(?:take|cross|get|strike) (?P<t>.+?) (?:off|out of|from) (?:my |the )?(?:to-?do )?(?:list|tasks|calendar|schedule)"),
            (False, rf"i (?:do|will|would) not (?:need|want|have)(?: to)?(?: do| go to| go)? (?P<t>.+?){_ANYMORE}"),
            (False, r"i (?:will|am|would) not (?:be |going to |able to )*(?:do |doing |go to |going to |attend |make |have )*(?P<t>.+?)(?: any ?more| now| today| tonight| tomorrow)?"),
            (False, rf"i (?:no longer|do not) (?:need|want|have)(?: to)?(?: do)? (?P<t>.+?){_ANYMORE}"),
            (False, rf"(?P<t>.+?) (?:is|was|are|got|has been)(?: now)? {_NEVER_MIND}{_ANYMORE}"),
            (False, r"(?:no need|there is no need)(?: to| for)?(?: do)? (?P<t>.+?)(?: any ?more| now)?"),
            (False, r"(?:drop|clear|skip|throw away|throw out|take out|clear out|forget(?: about)?|leave out|never ?mind) (?P<t>.+)")):
        m = _whole(pattern, said)
        if m and (sure or _strong(m["t"], mine)):
            title = _bare(m["t"])
            if sure and pull_when(title, now).day and _strong(pull_when(title, now).rest, mine):
                title = pull_when(title, now).rest  # "delete the bank call for today"
            return Command("delete", title)


def _bare(title):
    """"the task about the invoice" -> "the invoice"."""
    return re.sub(r"^(?:the |my |that |this )?(?:task|reminder|one|thing|item|entry)(?: about| for| called| named| to| of| that says| with| on)? (?=\S)", "", title, flags=re.I)


def _rename(said, now, mine):
    m = (_whole(r"(?:rename|re-name|retitle)(?: the| my)?(?: task)? (?P<t>.+?) (?:to|as|into) (?P<n>.+)", said)
         or _whole(r"(?:change|edit|update|correct) the (?:name|title|text|wording)(?: of| for)? (?P<t>.+?) (?:to|into) (?P<n>.+)", said))
    if m:
        return Command("rename", _bare(m["t"]), means=capital(m["n"]))
    m = _whole(r"(?:change|edit|update|correct|replace|make) (?P<t>.+?) (?:to|into|with|by) (?P<n>.+)", said)
    if m and _strong(m["t"], mine) and pull_when("at " + m["n"], now).rest and not pull_when(m["n"], now).day and not _named(m["n"], mine.sections) and not _named(m["n"], mine.projects):
        if not re.match(r"\d", m["n"]):
            return Command("rename", _bare(m["t"]), means=capital(m["n"]))


def _move(said, now, mine):
    m = _whole(rf"(?P<v>{_MOVE_FOR_SURE}|{_MOVE_MAYBE})(?: back| forward| up)? (?P<t>.+)", said) or _whole(
        rf"(?:i|we)(?: will| want to| would like to| would rather| am going to| need to| have to| can| should| prefer to)?(?: rather)? (?P<v>{_MOVE_MAYBE}|{'|'.join(sorted(VERBS))}) (?P<t>.+)", said)
    if not m:
        m = _whole(r"(?P<v>)(?P<t>.+? (?:should be|is(?= .+ now$)|is now|will be|has been moved|has moved|got moved|moved|is moved|is changed|is shifted) .+|.+ instead)", said)
        if not m or re.match(_QUESTION, said, re.I):
            return None
    sure = _whole(_MOVE_FOR_SURE, m["v"] or "x") is not None
    rest = m["t"] if m["v"] is None or sure or _whole(_MOVE_MAYBE, m["v"]) else f"{m['v']} {m['t']}"
    instead = re.search(r"\binstead\b", rest, re.I) is not None
    rest = re.sub(r"\s*\binstead\b(?: of .+)?", "", rest, flags=re.I)
    by = re.search(r"\s+(?:by |for )?(?P<n>an?|half an|\d{1,3}|one|two|three|four|five|six|ten|fifteen|twenty|thirty) (?P<u>minute|min|hour|day|week)s?(?P<w> later| earlier| back| forward| ahead| before| after| more)?$", rest, re.I)
    if by and (sure or by["w"]) and (by["w"] or re.search(r"\b(?:by|for)\b", by[0]) or sure):
        amount = {"a": 1, "an": 1, "half an": .5, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "ten": 10, "fifteen": 15, "twenty": 20,
                  "thirty": 30}.get(by["n"].lower()) or int(by["n"])
        step = timedelta(**{{"min": "minutes"}.get(by["u"].lower(), by["u"].lower() + "s"): amount})
        title = _bare(re.sub(r"^(?:the )?(?:time|date|start) (?:of|for) ", "", rest[:by.start()], flags=re.I))
        if sure or _strong(title, mine) or title.lower() in _THIS:
            return Command("move", title, shift=-step if re.search(_EARLIER, said, re.I) else step)
    source = None
    away = re.search(r"\s+(?:from|of|for|on) (?P<w>.+?)(?= (?:to|until|till)\b)", rest, re.I)
    if away and (pull_when(away["w"], now)[1:3] != (None, None) or pull_when("at " + away["w"], now).time):
        source = pull_when(away["w"], now).day
        rest = rest[:away.start()] + rest[away.end():]
    everything = re.match(rf"(?P<all>{_ALL})\b(?P<r>.*)", rest, re.I)
    if everything and not everything["r"].lstrip().lower().startswith("about"):
        owner = re.match(r"^(?:all |every )?(?:of )?(?P<d>today's|tomorrow's)", rest, re.I)
        inner = re.sub(rf"^{_ALL}", "", rest, flags=re.I)
        cut = re.search(r"\b(?:to|until|till|for)\b\s*(?P<to>.+)$", inner, re.I)
        if cut:
            target, before = pull_when(cut["to"], now), pull_when(inner[:cut.start()], now)
            source = source or before.day or (owner and pull_when(owner["d"], now).day)
            if not target.rest and target.day and (not before.rest or before.day):
                return Command("move", day=target.day, time=target.time, everything=True, from_day=source)
    today = re.match(r"(?:all )?(?P<d>today's|tomorrow's) (?:tasks|things|work|everything)\s+(?:to|for|until) (?P<to>.+)", rest, re.I)
    if today and (target := pull_when(today["to"], now)).day:
        return Command("move", day=target.day, time=target.time, everything=True, from_day=pull_when(today["d"], now).day)
    rest = re.sub(r"\b(?:to|for|until|till) (?P<h>\d{1,2}(?:[:.]\d\d)?)(?= tomorrow| today|$)", r"at \g<h>", rest)
    found = pull_when(rest, now)
    if found.day is None and found.time is None or found.repeat:
        return None
    title = re.sub(r"^(?:the |my )?(?:time|date|day|due date|deadline|schedule|reminder|start)(?: and time)?(?: of| for)(?: the)? ", "", found.rest, flags=re.I)
    title = re.sub(r"(?:^|\s+)(?:to|until|till|for|on|should be|is now|will be|has been moved|has moved|got moved|moved|is moved|is changed|is shifted|due|start|is(?: on| at| for)?(?: now)?)$", "", title, flags=re.I)
    title = _bare(re.sub(r"\s+(?:to|until|till|for|should be)$", "", title, flags=re.I))
    named = re.match(r"(?:the|my|our|that)\b", found.rest, re.I)  # "the invoice" is one they have, "an invoice" may be new
    if sure or title.lower() in _THIS and m["v"] or _strong(title, mine, .64 if named else .8 if m["v"] and not instead else .7):
        return Command("move", title, found.day, found.time, found.day_guessed)


def _question(said, now, mine):
    about = _mentions(said, now, mine)
    left, day, section, project = about.left, about.day, about.section, about.project
    if m := (_whole(r"(?:when|what time|what day|which day|at what time|how soon|what date)(?: is| are| do| does| should| will| must| am| can| would| did)*(?: i| we| my| our)?"
                    r"(?: have| need| got| supposed| going)?(?: to)? (?P<t>.+?)(?: due| scheduled| planned| start| starts| happening)?", said)
             or _whole(r"(?:what|tell me|give me)(?: is| me)? the (?:time|date|day)(?: and \w+)? (?:of|for) (?P<t>.+)", said)):
        if _strong(m["t"], mine, .55) or left:
            return Command("when", exact(_bare(m["t"]), mine, .55))
    if re.search(_NOW, said, re.I) and not left:
        return Command("now")
    if left:
        asked = _whole(r"(?:do|did|have|has|is|are|was|were|should|am)(?: i| we| you)?(?: have| done| finished| need| going| supposed| already)*(?: to)? (?P<t>.+?)(?: done| finished| complete| completed| over| ready)?(?: yet| already| or not)?", said)
        subject = pull_when(asked["t"], now).rest if asked else ""
        if asked and (_strong(subject, mine, .75) or best(subject, mine.ticked, .75)):
            return Command("whether", _bare(subject), day=day)
        close = [x for x in mine.tasks if all(any(like(w, o) >= .75 for o in re.findall(r"[\w\u0980-\u09ff']+", x.title)) for w in left)]
        if close:
            return Command("about", " ".join(left), day=day, section=section, project=project)
        return Command("unknown", said, day=day, means="question")
    if re.search(_LATE, said, re.I):
        return Command("overdue")
    if re.search(_FINISHED, said, re.I) and not re.search(r"\bnot\b|\bto (?:do|finish|complete|be done)\b|\bneeds?\b|\bhave to\b|\bundone\b|\bincomplete\b", said, re.I) \
            and re.search(r"\b(?:have i|did i|i have|i did|i finished|i completed|finished|completed|we did)\b", said, re.I):
        return Command("finished", day=day or (now.date() if re.search(r"\btoday\b", said, re.I) else None))
    week = re.search(r"\b(?:this|the|my|our|coming|next) week\b", said, re.I) is not None and not re.search(r"\bnext week\b", said, re.I)
    if re.search(_COUNT, said, re.I):
        return Command("list", day=day, section=section, project=project, week=week, everything=day is None)
    if re.search(_COMING, said, re.I) and not day and not week:
        return Command("next") if not re.search(r"\btasks\b|\bcoming up\b|\bupcoming\b", said, re.I) else Command("pending", section=section, project=project)
    if day or week or section or project:
        return Command("list", day=None if week else day, section=section, project=project, week=week)
    if re.search(r"\b(?:tasks?|to-?dos?|list|everything|pending|left|remaining|due|do|plans?|schedule|agenda|going on|happening|free|busy|plate|have|got)\b", said, re.I):
        return Command("pending") if re.search(r"\b(?:tasks|to-?dos?|list|everything|pending|left|remaining|due|dues|all)\b", said, re.I) else Command("list", day=now.date())


_Mentions = namedtuple("_Mentions", "left day section project")


def _mentions(said, now, mine):
    """What a question is about: a day, a section or project, and the words that are left over."""
    found = pull_when(re.sub(r"\btoday's\b", "today", re.sub(r"\btomorrow's\b", "tomorrow", said, flags=re.I), flags=re.I), now)
    words = re.findall(r"[\w'-]+", found.rest)
    groups = {}
    for kind, theirs in (("section", mine.sections), ("project", mine.projects)):
        for g in theirs:
            size = len(g.name.split())
            for n in range(len(words) - size + 1):
                if _named(" ".join(words[n:n + size]), [g]):
                    groups[kind] = g
                    words[n:n + size] = []
                    break
            if kind in groups:
                break
        for w in words if kind not in groups else ():  # "the website" for "Website launch"
            fits = [g for g in theirs if len(w) > 3 and w.lower() not in _ASKING and any(like(w, x) >= .85 for x in g.name.split())]
            if len(fits) == 1:
                groups[kind] = fits[0]
                words = [x for x in words if x != w]
                break
    left = [w for w in words if re.sub(r"'s$", "", w.lower()) not in _ASKING and w.lower() not in _ASKING]
    return _Mentions(left, found.day, groups.get("section"), groups.get("project"))


_ON_LIST = r" (?:on|in|to|into|onto) (?:my|the|our)(?: to-?do| task)? ?(?:list|tasks|reminders|notes|calendar|schedule|diary|planner)"
_LEADS = [re.compile(p, re.I) for p in (
    r"(?:do not|never|must not) (?:let me )?forget(?: to| about| that)?\s+",
    r"remember(?: to| that)\s+",
    r"(?:(?:write|put|note|jot)(?: it| this| that)? down|make a note|note|jot|keep in mind|write a note|log)[,:]?(?: that| to| of)?\s+", r"put (?=an? )",
    r"(?:set|make|create|add|give me|schedule|need|want|i want|i need|have)(?: me)?(?: up)?(?: an?| the| another| one)?(?: new)? (?:alarm|reminder|task|note|to-?do|timer|entry|event)(?: for me)?(?: to| for| about| called| named| that| of| saying)?\s+",
    r"(?:add|include)\s+(?:in (?:my|the) (?:list|calendar|tasks) )?",
    r"(?:please )?(?:remind|alert|notify|tell|ping|prompt) me(?: again)?(?: to| about| of| that| when| for)?\s+",
    r"let me know (?:to|about|when)\s+",
    r"(?:make|be) sure (?:that )?(?:(?:i|we)(?: also| really)?(?: do not forget to| remember to| have to| need to| will)?|to)\s+",
    r"(?:i|we)(?: also| still| really| just)? (?:have(?! (?:been|never|always|no|not|had|lost|nothing|so much|a feeling|a doubt)\b)|need|must|should|ought|had better|am supposed|am going|am planning|plan|want|would like|will|got|am meant|have got|promised)(?: really| also| probably| definitely| maybe)?(?: got)?(?: to)?(?: be)?\s+",
    r"there is (?!(?:an? |some |the |so much |too much |any )?(?:(?:big|small|little|serious|real|huge) )?(?:problems?|issues?|mistakes?|errors?|bugs?|lots?|something|nothing|someone|somebody|no|not|much|many|chance|way|reason|difference|doubt)\b)(?:(?:the|my|this) )?(?=\S)",
    r"it is (?=my |the )",
    r"(?:set|put|get|sort) (?:something|it|this) (?:up|in|down|together)(?: for| to| about)?\s+",
    r"(?:a|an) new (?:task|reminder)[\s,:-]+",
    r"(?:new )?(?:task|reminder)[\s,:-]+")]
_ONCE = 6  # the first ones are only cut off at the very beginning: "add write a letter" is about a letter
_NOT_TASKS = r"(?:i|we|you|he|she|it|they|this|that|there|what|who|why|how|when|where|which|no|not|yes|because|if)\b"


def _add(said, now, mine):
    """A new task. Their own words become its title."""
    m = _whole(r"(?P<a>.*?)\b(?:remind|alert|notify) me(?: again)?(?: to| about| of| that)?\b(?P<b>.*)", said)
    asked = False
    if m and (m["a"].strip() and pull_when(m["a"], now)[1:3] != (None, None) or m["b"].strip()) and not re.match(_QUESTION, m["a"] or "x", re.I):
        said, asked = f"{m['b'].strip()} {m['a'].strip(' ,')}".strip(), True
    waking = _whole(r"wake me(?: up)?(?P<r>.*)", said)
    if waking:
        said, asked = f"wake up{waking['r']}", True
    found = pull_when(said, now)
    if waking and found.time and found.time.hour >= 16 and not re.search(r"\b(?:pm|afternoon|evening|night|tonight|nap)\b", said, re.I):
        early = found.time.replace(hour=found.time.hour - 12)  # people wake up in the morning
        passed = found.day == now.date() and early <= now.time()
        found = found._replace(time=early, day=found.day + timedelta(days=1) if passed else found.day)
    title, direct = found.rest, False
    if found.day or found.time:  # "I'm meeting Sadia at nine" is a plan, "I'm eating" is not
        title = re.sub(r"^(?:i|we) (?:am|are) (?=(?!being|feeling|thinking|doing|going|trying|planning)[a-z]{3,}ing\b)", "", title, flags=re.I)
        due = _whole(r"(?P<t>.+?) (?:is|are) (?:due|to be (?:paid|done|finished|sent|submitted|ready))", title)
        if due and not re.match(_QUESTION, title, re.I):  # "my report is due on Friday"
            title, asked = due["t"], True
    m = _whole(r"(?:(?:put|write|note|jot|save|keep|include|insert|enter|log|record|add)(?: down)? )?(?P<t>.+?)" + _ON_LIST, title)
    if m:
        title, asked = m["t"], True
    for turn in range(4):
        for n, lead in enumerate(_LEADS[_ONCE if turn else 0:]):
            hit = lead.match(title + " ")
            if hit:
                title, asked, direct = title[hit.end():], True, direct or not turn and n < _ONCE
                break
        else:
            break
    title = re.sub(r"^(?:to|that|about|for|of)\s+", "", title, flags=re.I)
    verb = title.split()[0].lower() if title else ""
    if not asked and found.day is None and found.time is None:
        if verb not in VERBS or verb in _NOT_ALONE or len(title.split()) < 2:
            return None
    if not asked and re.match(_NOT_TASKS, title, re.I):
        return None
    title = re.sub(r"\s+(?:is|are|will be)$", "", title, flags=re.I)
    if re.match(r"not\b", title, re.I) or not asked and found.time is None and re.search(r"\b(?:is|are|was|were|am)\b", title, re.I):
        return Command("unknown", said, means="thing")  # "the weather is nice today" is not something to do
    if not title:
        return Command("add", "", found.day, found.time, found.day_guessed, repeat=found.repeat) if asked else None
    # the fixed wordings know about "in the gym section" and repeats, so they finish the job
    made = understand(f"{'add' if direct else 'remind me to'} {title}", now, mine.sections, mine.projects)
    if made.kind != "add":
        made = Command("add", capital(title))
    if made.day or made.time:
        made = replace(made, title=capital(title))
    section = made.section
    m = _whole(r"(?P<t>.+?) (?:in|under|to|into|inside)(?: the| my)? (?P<g>\S+(?: \S+)?)", made.title)
    if m and not section and not made.project and not made.missing and (group := _named(m["g"], mine.sections)) and made.title.split()[0].lower() != "go":
        made, section = replace(made, title=m["t"]), group
    return replace(made, title=capital(made.title), day=found.day or made.day, time=found.time or made.time, day_guessed=found.day_guessed,
                   repeat=found.repeat or made.repeat, section=section)
