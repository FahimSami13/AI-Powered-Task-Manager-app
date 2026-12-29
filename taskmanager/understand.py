"""Turns a sentence into something the app can do.

    understand("remind me to call mum tomorrow at 5 pm", ...)
    -> Command(kind="add", title="Call mum", day=tomorrow, time=17:00)

It is a list of plain rules, so it works with no internet and nothing you say
ever leaves the device.
"""

import datetime as dt
import re
from dataclasses import dataclass
from difflib import get_close_matches

from . import bangla, lang
from .backgrounds import NAMES
from .when import pull_when


@dataclass
class Command:
    kind: str
    title: str = ""
    day: dt.date | None = None
    time: dt.time | None = None
    day_guessed: bool = False   # they gave a time and we worked out the day
    section: object = None      # a section the user already has
    project: object = None      # a project the user already has
    missing: tuple = ()         # ("section", "Gym") when they named one they do not have
    week: bool = False
    everything: bool = False
    screen: str = ""            # a screen to open, a background or a language
    on: bool = False
    repeat: object = None       # how the task comes round again
    strange_repeat: bool = False  # they said "every hour" or something else we cannot do
    means: str = ""             # what the words in title stand for, when they teach us some, or a new title
    from_day: dt.date | None = None  # "move everything from today": the day it is about
    shift: dt.timedelta | None = None  # "one hour later"


_POLITE = re.compile(r"^(?:(?:hey|hi|ok|okay)\s+(?:assistant|task manager)|assistant|please|can you|could you|would you|will you)\b[\s,]*", re.I)

_YES = r"yes|yeah|yep|yup|sure|ok|okay|do it|yes please|go ahead"
_NO = r"no|nope|nah|stop|cancel|never ?mind|forget (?:it|that)|not now|no date|no thanks|no thank you|don'?t"
_HELP = (r"help|help me|(?:so )?what (?:all |else |things |kind of things )?can (?:you|i) (?:do|say|ask|help(?: me)? with)(?: for me| to you| with (?:you|this(?: app)?)| here)?|"
         r"what do you do|how (?:do i|can i|does (?:this|it)) (?:use (?:you|this(?: app)?|it)|work)")
_TALK_ABOUT = {  # small talk
    "hello": r"(?:hello|hi|hey|salam|assalamu ?alaikum)(?: there| again)?",
    "how": r"(?:(?:hello|hi|hey|good (?:morning|afternoon|evening))(?: there)?[\s,.!]+)?how are you(?: doing)?(?: today)?|how(?:'s| is) it going",
    "name": r"who are you|what(?:'s| is) your name|what are you|(?:is )?your name (?:is )?bolt|are you (?:called )?bolt|(?:who|what)(?:'s| is) bolt|(?:what|how) (?:should|can|do|shall|may) i call you|"
            r"(?:tell me|say) (?:something |anything |more |a bit |a little )?about (?:yourself|you)|introduce yourself",
    "thanks": r"(?:okay |ok )?(?:thank you|thanks)(?: (?:so much|very much|a lot|again))?",
    "bye": r"(?:okay |ok )?(?:bye|goodbye|bye bye|good ?night|see you(?: later)?|(?:that's all|that is all|that's it|that is it|that will be all|that would be all)(?: for (?:now|today|tonight|the day|the moment))?|nothing(?: else)?(?: for (?:now|today))?|no more)",
}
_THEME = (r"(?P<verb>(?:turn (?:on|off)|switch(?: to| on| off)?|change(?: (?:the )?(?:background|theme))? to|"
          r"use|set|enable|disable|make it|go)\s+)?(?:the |a )?(?P<shade>dark|light)(?: (?:mode|theme|background))?")
_QUIET = r"stop (?:talking|speaking)|be quiet|quiet|silence|mute"
_TALK = r"start (?:talking|speaking)|unmute|speak(?: up)?|talk(?: to me)?"
_OPEN = (r"(?:open|go(?: back)? to|show(?: me)?|take me(?: back)? to)(?: up)?\s+(?:the |my )?"
         r"(?P<screen>calendar|projects?|settings|tasks?|home)(?: screen| page| tab)?")
_NEW_SECTION = r"(?:create|make|add|start|new)\s+(?:an? )?(?:new )?(?:section|category)\b(?:\s+(?:called|named|for))?\s*(?P<name>.*)"
_NEW_PROJECT = (r"(?:(?:create|make|start|new)\s+(?:an? )?(?:new )?project\b(?:\s+(?:called|named|for))?"
                r"|add\s+(?:an? )?(?:new project\b(?:\s+(?:called|named|for))?|project (?:called|named)))\s*(?P<name>.*)")
_DONE = [
    r"(?:mark|check|tick)\s+(?P<t>.+?)\s+(?:as |is )?(?:done|complete|completed|finished|off)",
    r"(?:check|tick) off\s+(?P<t>.+)",
    r"i(?:'ve| have)?(?: just)? (?:finished|done|completed|did)\s+(?P<t>.+)",
    r"(?:mark|check|tick)(?P<t>) (?:as )?(?:done|off)",
    r"(?P<t>.+?)(?: is| are)? (?:done|finished|completed)",
]
_FINISH = r"(?:finish|finished|complete|completed)\s+(?P<t>.+)"
_DELETE = r"(?:delete|remove|erase)(?:\s+(?P<t>.+))?|cancel\s+(?P<c>.+)"
_MOVE = r"(?:move|reschedule|postpone|push|shift|delay)\s+(?P<t>.+)"
_BRIEF = (r"good (?:morning|afternoon|evening)|brief me|(?:give me )?(?:my |a )?(?:daily |morning )?(?:brief|briefing|summary)|"
          r"(?:tell me about|how is|how's|how does) my day(?: look(?: like)?)?|what does my day look like")
_LANGUAGE = (r"(?:(?:switch|change|speak|talk|set|use|reply|answer)\b.*?)?\b(?P<l>bangla|bengali|english)(?: language)?(?: please)?")
_BACKGROUND = (r"(?:(?:use|set|show|change|switch|put|make)\b.*?\s)?(?:the )?(?P<name>" + "|".join(
    sorted((n.lower() for n in NAMES.values()), key=len, reverse=True))
    + r")(?: (?:background|theme|picture))?")
_PENDING_WORD = r"\b(?:dues?|pending|outstanding|remaining|unfinished|incomplete|undone|all)\b"
_PENDING = rf"(?:(?:my|the|all|any|every)\s+)*(?:{_PENDING_WORD}\s*)+(?:my )?(?:tasks?|work|jobs?|things|items|to-?dos?)?|my (?:tasks|to-?dos?|list)"
_REPEAT = r"repeat\s+(?P<t>.+)"
_NO_REPEAT = r"(?:stop|don't|do not|never) repeat(?:ing)?\s+(?P<t>.+)"
_OVERDUE = r"(?:(?:what|which|show|any|do i|read|is|list|tell).*\s)?(?:overdue|late|missed)(?: tasks?)?"
_NEXT = r"(?:(?:what(?:'s|s| is)|show me|tell me)\s+)?(?:my |the )?(?:next|coming up|up next)(?: task| up)?"
_ASK = r"(?:what|whats|what's|which|show|read|list|tell me|do i have|have i got|anything|how many|how's|how is)\b.*"
_WHEN_IS = r"when(?:'s|s| is| are| do i have)\s+(?P<t>.+?)(?: due)?"
# A question made only of these words, a day and a section or project name is about tasks.
_TASK_WORDS = set("what whats what's which show read list tell me do i have got anything how many is are am my the "
                  "task tasks to-do todo todos on in for to due a of all any there section project plan planned plans "
                  "schedule scheduled left up out this week doing need does it look like day agenda "
                  "due dues pending outstanding remaining unfinished incomplete undone not done yet anything else work jobs job "
                  "things thing items about now still give can you see and them to-dos everything be must should finish down loud".split())

# What they teach the assistant (see memory.py)
_WHEN_I_SAY = r"(?:remember(?: that)? )?(?:when(?:ever)?|if) i say (?P<all>.+)"
_THEN = r"(?:(?:i|that|it) means?|you (?:should|must|can|have to)|then|please)"
_MEANS = r"(?:(?:remember|learn|note|know)(?: that)? )?(?P<x>(?!add |remind |what |how |who )\S+(?: \S+){0,4}?) means (?P<y>.+)"
_MINE = (r"(?:(?:remember|learn|note|know)(?: that)? )?my (?P<x>mum|mom|mother|dad|father|wife|husband|brother|sister|son|daughter|"
         r"uncle|aunt|boss|manager|assistant|driver|doctor|dentist|teacher|friend|best friend|neighbou?r|home|house|office|work|school|"
         r"college|university|gym|shop|village|bank) (?:is called|is named|is at|is in|lives at|lives in|is(?-i: (?=[A-Z\d]))) ?(?P<y>.+)")
_SHORT = (r"(?:keep (?:it|(?:your |the )?answers) (?:short|brief)|(?:give me |use |i (?:like|want) )?(?:short|shorter|brief) answers?|"
          r"be (?:brief|short)|(?:talk|say) less|answer (?:shortly|briefly|in short))")
_LONG = (r"(?:keep (?:it|(?:your |the )?answers) long|(?:give me |use |i (?:like|want) )?(?:long|longer|full|normal|detailed|more detailed) "
         r"answers?|(?:tell me|say|talk) more|be more detailed)")
_LEARNED = (r"(?:show me |tell me )?what (?:have you|did you|do you|you|you've|you have) (?:learn(?:ed|t)?|know|remember)"
            r"(?: (?:about|from) me)?(?: so far)?|(?:tell me|say) (?:something |everything |what you know )?about (?:me|myself)|(?:do )?you know (?:anything |something )?about me|(?:what|which things) (?:did|have) i (?:tell|told|say|said)(?: to)? you(?: about (?:me|myself))?")
_FORGET_ALL = (r"forget (?:everything|all)(?: about me)?|forget (?:everything |all )?(?:that |what )?you(?:'ve| have)? "
               r"(?:learn(?:ed|t)?|know)(?: (?:about|from) me)?")
_FORGET = r"forget (?:what i said about |about |the words? |that )?(?P<t>.+)"

# "no, at 7 pm", right after a task was added
_NOT_THAT = (r"(?:(?:no|nope|sorry|wait|actually|not that|wrong|i mean|i meant|i said)\b[\s,.]*)*"
             r"(?:(?:make|change|move|put|set|switch|file|keep) (?:it|that|this)\b|(?:it|that|this)(?:'s| is| belongs| goes| should be| should go)\b)?"
             r"[\s,]*(?:(?:to|in|into|under|for|on|at)\b)?[\s,]*")
_NO_TIME = r"(?:no|without(?: a| any)?|not at any|remove the|drop the)(?: \w+)? time"

_ADD_NOUN = (r"(?:add|create|make|set|put|new|schedule)\s+(?:an? |the )?(?:new )?(?:task|reminder|to-?do)\b"
             r"\s*(?:to |for |called |named |about )?")
_ADD_PLAIN = r"(?:add|schedule)\b\s*(?:an? )?"
_REMIND = r"(?:remind me|i need|i have|i must|i've got|don'?t let me forget)\b\s*(?:to |about |of )?"


def _whole(pattern, text):
    return re.fullmatch(pattern, text, re.I)


def tidy(text):
    """Drop quotes, end punctuation and politeness. Speech in ALL CAPS becomes normal."""
    text = re.sub(r"[\"“”]", "", text).replace("’", "'")
    text = " ".join(text.split())
    if text.isupper():
        text = text.lower()
    while True:
        shorter = _POLITE.sub("", text)
        shorter = re.sub(r"[\s,]+please[.!?]*$", "", shorter, flags=re.I)
        if shorter == text or not shorter:
            break
        text = shorter
    return re.sub(r"(?<![ap]\.m)[.!?,\s]+$", "", text)


def capital(text):
    return text[:1].upper() + text[1:]


def _named(name, groups):
    by_name = {g.name.casefold(): g for g in groups}
    close = get_close_matches(name.casefold(), by_name, n=1, cutoff=0.75)
    return by_name[close[0]] if close else None


def _pull_group(title, groups, noun, prepositions):
    """Take "in the gym section" or "to personal" off the end of a title.

    Returns (title, group or None, unknown name or None).
    """
    lead = r"^(?P<t>.*?)\s*\b(?:in|to|for|under|on|into)\s+(?:the |my |a )?"
    m = (re.match(rf"{lead}(?:{noun})\s+(?:called |named )?(?P<g>.+)$", title, re.I)
         or re.match(rf"{lead}(?P<g>\S+(?: \S+){{0,3}}?)\s+(?:{noun})$", title, re.I))
    if m:
        group = _named(m["g"], groups)
        return m["t"], group, None if group else capital(m["g"])
    if groups and prepositions:
        names = "|".join(re.escape(g.name) for g in sorted(groups, key=lambda g: -len(g.name)))
        m = re.match(rf"^(?P<t>.+?)\s+(?:{prepositions})\s+(?:the |my )?(?P<g>{names})$", title, re.I)
        if m:
            return m["t"], _named(m["g"], groups), None
    return title, None, None


def _mentioned(text, groups):
    for g in groups:
        if re.search(rf"\b{re.escape(g.name)}\b", text, re.I):
            return g
    return None


def _understand_ask(text, now, sections, projects):
    section, project = _mentioned(text, sections), _mentioned(text, projects)
    found = pull_when(text, now)
    left = found.rest
    for group in (section, project):
        if group:
            left = re.sub(re.escape(group.name), "", left, flags=re.I)
    if not set(re.findall(r"[\w'-]+", left.lower())) <= _TASK_WORDS:
        return Command("unknown")
    if found.day is None and re.search(_PENDING_WORD, text, re.I) and not re.search(r"\bweek\b", text, re.I):
        return Command("pending", section=section, project=project)
    return Command("list", day=found.day, section=section, project=project,
                   week=re.search(r"\bthis week\b", text, re.I) is not None,
                   everything=re.search(r"\bhow many\b", text, re.I) is not None)


def _understand_add(text, now, sections, projects):
    found = pull_when(text, now)
    title, direct = found.rest, False
    for pattern in (_ADD_NOUN, _ADD_PLAIN, _REMIND):
        m = re.match(pattern, title, re.I)
        if m:
            title, direct = title[m.end():], pattern is not _REMIND
            title = re.sub(r"^(?:to|for|about)\s+", "", title, flags=re.I)
            title = re.sub(r"^(?:an?|the)\s+", "", title, flags=re.I)
            break
    else:
        if found.day is None and found.time is None:
            return None
    anywhere = "in|under|to|for|into" if direct else "in|under"
    title, project, no_project = _pull_group(title, projects, "project", anywhere)
    title, section, no_section = _pull_group(title, sections, "section|category|list", anywhere)
    missing = ("project", no_project) if no_project else ("section", no_section) if no_section else ()
    title = re.sub(r"^by (?=\w)", "buy ", title, flags=re.I)  # they sound the same
    if re.fullmatch(r"(?:maybe|perhaps|probably|yes|no|not|only|just|or|and|but|until|since|from|by)", title.strip(" ,.?!"), re.I):
        title = ""  # "maybe tomorrow"
    return Command("add", capital(title), found.day, found.time, found.day_guessed, section, project, missing,
                   repeat=found.repeat,
                   strange_repeat=re.search(r"\b(?:every|hourly|each)\b", title, re.I) is not None)


def _lesson(text, now, sections, projects):
    """Something they teach us: a word of their own, their name, or how they like the answers."""
    m = _whole(_WHEN_I_SAY, text)
    if m:
        said = m["all"]
        cut = (_whole(rf"(?P<x>.+?)(?:\s*,\s*|\s+){_THEN} (?P<y>.+)", said) or _whole(r"(?P<x>.+?)\s*,\s*(?P<y>.+)", said))
        if cut:
            return Command("teach", cut["x"], means=cut["y"])
        words = said.split()
        for n in range(1, len(words)):  # no pause to be heard, so look for the place where a command starts
            means = " ".join(words[n:])
            if understand(means, now, sections, projects).kind != "unknown":
                return Command("teach", " ".join(words[:n]), means=means)
        return None
    m = _whole(_MEANS, text)
    if m:
        return Command("teach", m["x"], means=m["y"])
    for kind, pattern in (("learned", _LEARNED), ("forget_all", _FORGET_ALL)):
        if _whole(pattern, text):
            return Command(kind)
    if _whole(_SHORT, text) or _whole(_LONG, text):
        return Command("short", on=_whole(_SHORT, text) is not None)
    m = _whole(_FORGET, text)
    if m and pull_when(text, now).day is None:
        return Command("forget", m["t"])


def understand(text, now, sections=(), projects=()):
    """Works out which language it is, then what they want."""
    if lang.of(text) == "bn":
        return bangla.understand(text, now, sections, projects)
    text = tidy(text)
    if not text:
        return Command("silence")
    if _whole(_YES, text):
        return Command("yes")
    if _whole(_NO, text):
        return Command("no")
    if _whole(_HELP, text):
        return Command("help")
    for kind, pattern in _TALK_ABOUT.items():
        if _whole(pattern, text):
            return Command(kind)
    lesson = _lesson(text, now, sections, projects)
    if lesson:
        return lesson
    m = _whole(_THEME, text)
    if m:
        dark = m["shade"].lower() == "dark"
        off = re.search(r"\b(?:off|disable)\b", m["verb"] or "", re.I)
        return Command("theme", on=dark != bool(off))
    m = _whole(_BACKGROUND, text)
    if m:
        return Command("theme", screen=next(k for k, n in NAMES.items() if n.lower() == m["name"].lower()))
    m = _whole(_LANGUAGE, text)
    if m:
        return Command("language", screen="en" if m["l"].lower() == "english" else "bn")
    if _whole(_BRIEF, text):
        return Command("brief")
    for on, pattern in ((True, _REPEAT), (False, _NO_REPEAT)):
        m = _whole(pattern, text)
        if m:
            found = pull_when(m["t"], now)
            return Command("repeat", found.rest, found.day, found.time, repeat=found.repeat, on=on)
    if _whole(_PENDING, text):
        return Command("pending")
    if _whole(_QUIET, text):
        return Command("speak", on=False)
    if _whole(_TALK, text):
        return Command("speak", on=True)
    m = _whole(_OPEN, text)
    if m:
        screen = m["screen"].lower()
        return Command("open", screen={"home": "tasks", "task": "tasks", "project": "projects"}.get(screen, screen))
    for kind, pattern in (("add_section", _NEW_SECTION), ("add_project", _NEW_PROJECT)):
        m = _whole(pattern, text)
        if m:
            return Command(kind, capital(m["name"].strip()))
    if _whole(_OVERDUE, text):
        return Command("overdue")
    if _whole(_NEXT, text):
        return Command("next")
    if _whole(_ASK, text):
        return _understand_ask(text, now, sections, projects)
    m = _whole(_WHEN_IS, text)
    if m:
        return Command("when", m["t"])
    m = _whole(_DELETE, text)
    if m:
        return Command("delete", m["t"] or m["c"] or "")
    m = _whole(_MOVE, text)
    if m:
        found = pull_when(m["t"], now)
        place = _place(m["t"], sections, projects) if found.day is None and found.time is None else None
        if place:
            return place
        return Command("move", re.sub(r"(?:^|\s+)(?:to|until|till)$", "", found.rest, flags=re.I),
                       found.day, found.time, found.day_guessed)
    for pattern in _DONE:
        m = _whole(pattern, text)
        if m:
            return Command("done", m["t"])
    m = _whole(_FINISH, text)
    if m and pull_when(text, now).day is None:  # "finish the report by Friday" is a new task
        return Command("done", m["t"])
    add = _understand_add(text, now, sections, projects)
    m = None if add else _whole(_MINE, text)
    return add or (Command("teach", m["x"], means=m["y"]) if m else Command("unknown"))


def _place(text, sections, projects):
    """"buy milk to personal": which task goes where."""
    anywhere = "to|in|into|under|for"
    title, project, no_project = _pull_group(text, projects, "project", anywhere)
    title, section, no_section = _pull_group(title, sections, "section|category|list", anywhere)
    missing = ("project", no_project) if no_project else ("section", no_section) if no_section else ()
    if section or project or missing:
        return Command("place", title, section=section, project=project, missing=missing)


def correction(text, now, sections=(), projects=()):
    """"No, personal" or "make it 7 pm", said about the task we were just talking about. None if it is something else."""
    if lang.of(text) == "bn":
        return bangla.correction(text, now, sections, projects)
    text = tidy(text)
    if _whole(_NO_TIME, text):
        return Command("untime", "it")
    rest = text[re.match(_NOT_THAT, text, re.I).end():]
    if not rest or rest == text:
        return None
    name = re.sub(r"^(?:the|my) | (?:section|category|list|project)$", "", rest, flags=re.I)
    section, project = _named(name, sections), _named(name, projects)
    if section or project:
        return Command("place", "it", section=section, project=None if section else project)
    found = pull_when(rest, now)
    if not found.rest and (found.day or found.time):
        return Command("move", "it", found.day, found.time, found.day_guessed)
