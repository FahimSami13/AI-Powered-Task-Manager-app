"""Understands what people say about their projects, which are something else than their normal tasks.

    read("what are my projects", ...)             -> Command("projects")
    read("open the house move project", ...)      -> Command("open", project=House move)
    read("assign buy boxes to house move", ...)   -> Command("add", "Buy boxes", project=House move)
    read("what are my normal tasks", ...)         -> Command("list", means="own")

First the project that is named is looked for, even when it was not heard quite right, and an @ is put in its place.
What is left says what is wanted. Everything else gives None, and the other rules go on with it.
"""

import re
from collections import namedtuple
from dataclasses import replace
from difflib import SequenceMatcher

from . import bangla, bangla_sense, lang, sense
from .match import best, is_bangla, like, plain, sound
from .understand import Command, capital, understand
from .when import pull_when

_LEAVE = {"add_project", "add_section", "teach", "learned", "forget_all", "call_me", "my_name", "yes", "no", "help", "silence", "language", "speak", "short", "theme"}
_IT = {"it", "that", "this", "that one", "this one", "this task", "that task", "the task", "এটা", "ওটা", "সেটা", "এইটা", "ওইটা", "এটাকে", "ওটাকে", "এই কাজটা", "কাজটা"}

# theirs: the project, or None. name: what was said when they have no such project. sure: the word "project" was said too.
# which: "the project", and it can't be told which one. rest: the sentence with an @ instead.
_Found = namedtuple("_Found", "project name sure which rest")
_NOTHING = _Found(None, "", False, False, "")

_WORD = re.compile(r"[\w\u0980-\u09ff']+(?:-[\w\u0980-\u09ff']+)*")
_PROJECT = re.compile(r"projects?(?:'s|')?|(?:প্রজেক্ট|প্রোজেক্ট|প্রযেক্ট|প্রকল্প)[\u0980-\u09ff]*", re.I)
_MANY = re.compile(r"projects'?|\S+(?:গুলো|গুলি|গুলা)\S*", re.I)
_CASES = ("গুলোতে", "গুলোর", "টাতে", "টিতে", "টায়", "টার", "টির", "টাকে", "টিকে", "এর", "ের", "তে", "কে", "য়", "টা", "টি", "এ", "ে", "র")
_IN, _OF = {"গুলোতে", "টাতে", "টিতে", "টায়", "তে", "য়", "এ", "ে"}, {"গুলোর", "টার", "টির", "এর", "ের", "র"}

# Words that are no part of a project's name, so a name begins after them
_NO_NAME = set("""a an the my our your this that these those in to of for from on about under into inside with and or is are was were be do does did i we you it me us at by as
open show go goto see view tell what whats which how when where who called named new any each every all other another next first last same only current whole entire one two both some more no not
add put assign create make give take list read start begin finish check have has had can could will would should please there here project projects task tasks left due status progress update
report name working work going big main single many much few number count want need remind describe explain delete remove rename close bring get look
আমার আমাদের এই ওই ঐ সেই এ শুধু একটা একটি নতুন কোন কোনো কি কী সব সবগুলো সমস্ত সকল প্রতিটা প্রতি মোট কয়টা কতগুলো কত আর ও এবং তুমি আপনি আমি আমাকে প্রজেক্ট অন্য বাকি এখন আজকে আজ কালকে কাল নামে নামের বলো দেখাও খোলো""".split())


# ---------------------------------------------------------------- finding the project in a sentence

def _whole(pattern, text):
    return re.fullmatch(pattern, text, re.I)


def _case(word):
    """The end of a Bangla word that says "in" or "of"."""
    return next((c for c in _CASES if word.endswith(c)), "")


def _alike(said, name):
    """How sure it is that these words are that name, with "web site" for "Website" too."""
    if len(said) == len(name):
        found = min(like(a, b) for a, b in zip(said, name))
        end = re.fullmatch(r"([\x00-\x7f]+)-?[\u0980-\u09ff]+", said[-1])  # "Websiteএর"
        if not found and end:
            return _alike([*said[:-1], end[1]], name)
        if found:
            return found
    elif len(said) + len(name) == 3 and like("".join(said), "".join(name)):
        return like("".join(said), "".join(name)) * .98
    if any(map(is_bangla, said)) and not any(map(is_bangla, name)):  # "হাউস মুভ": an English name, written down by Bangla ears
        heard, meant = ("".join(sound(w) for w in words) for words in (said, name))
        if min(len(heard), len(meant)) >= 2 and SequenceMatcher(None, heard, meant).ratio() >= .85:
            return .8
    return 0


def _exact_place(words, projects):
    """(sureness, project, first word, word after the last) of the name that fits best."""
    found = (0, None, 0, 0)
    for project in projects:
        for name in {project.name, lang.group_name(project)}:
            name = _WORD.findall(plain(name))
            for size in {len(name), 1 if len(name) == 2 else 2 if len(name) == 1 else len(name)}:
                for at in range(len(words) - size + 1):
                    sure = _alike(words[at:at + size], name)
                    if sure and (sure, size) > (found[0], found[3] - found[2]):
                        found = sure, project, at, at + size
    return found


def _by_a_part(words, projects):
    """The one project whose name has all these words in it: "the house project"."""
    fits = [p for p in projects if all(any(like(w, n) >= .75 for n in _WORD.findall(plain(p.name))) for w in words)]
    return fits[0] if len(fits) == 1 else None


def look(said, projects, here=None):
    """What project the sentence is about."""
    spans = [(m.start(), m.end()) for m in _WORD.finditer(said)]
    words = [said[a:b] for a, b in spans]
    nouns = [n for n, w in enumerate(words) if _PROJECT.fullmatch(w)]
    sure, project, first, after = _exact_place(words, projects)
    if project:
        end, case = after, ""
        if end < len(words) and words[end] in _CASES:  # "House move এর"
            end, case = end + 1, words[end]
        elif is_bangla(words[end - 1]):
            case = _case(words[end - 1]) if not _is_name(words[end - 1], project) else ""
        noun = end if end in nouns else None
        if noun is not None:
            case, end = _case(words[noun]), noun + 1
            if end < len(words) and words[end] in _CASES:
                end, case = end + 1, words[end]
        begin = first
        while begin and words[begin - 1].lower() in ("called", "named", "নামের", "নামে"):
            begin -= 1
        if noun is None and begin and begin - 1 in nouns:
            begin, noun = begin - 1, begin - 1
        if sure >= (.75 if noun is not None else .9):
            return _Found(project, "", noun is not None, False, _cut(said, spans, words, begin, end, case))
    for n in nouns:
        if _MANY.fullmatch(words[n]):
            continue
        end, case = n + 1, _case(words[n]) if is_bangla(words[n]) else ""
        if end < len(words) and words[end] in _CASES:
            end, case = end + 1, words[end]
        begin = n
        while begin and n - begin < 4 and words[begin - 1].lower() not in _NO_NAME and ',' not in said[spans[begin - 1][1]:spans[begin][0]]:
            begin -= 1
        named = words[begin:n]
        if not named and end < len(words) and words[end].lower() in ("called", "named"):
            named, begin, last = words[end + 1:], n, len(words)
            if not named:
                continue
            return _Found(_by_a_part(named, projects), " ".join(named), True, False, _cut(said, spans, words, begin, last, case))
        if named:
            project = _by_a_part(named, projects)
            return _Found(project, "" if project else " ".join(named), True, False, _cut(said, spans, words, begin, end, case))
        if begin and words[begin - 1].lower() in ("the", "this", "that", "my", "our", "same", "এই", "ওই", "ঐ", "সেই", "আমার", "এ"):
            project = here or (projects[0] if len(projects) == 1 else None)
            return _Found(project, "", True, not project, _cut(said, spans, words, begin, end, case))
        if is_bangla(words[n]) and case in _IN | _OF | {"টা"}:  # "প্রজেক্টে যোগ করো": there is no "the" in Bangla
            project = here or (projects[0] if len(projects) == 1 else None)
            return _Found(project, "", False, not project, _cut(said, spans, words, begin, end, case))
    if here:
        it = re.sub(r"(?<= )(?:to|in|into|under|inside) (?:it|there|here)(?= |$)", lambda m: m[0].rsplit(" ", 1)[0] + " @", said, flags=re.I)
        it = re.sub(r"(?:^|(?<= ))(?:এখানে|এটাতে|ওটাতে|এতে|ওখানে|সেখানে|ওটার মধ্যে|এর মধ্যে)(?= )", "@এ", it)
        if it != said:
            return _Found(here, "", False, False, it)
    return _NOTHING


def _is_name(word, project):
    return any(plain(word) == plain(w) for w in _WORD.findall(project.name))


def _cut(said, spans, words, begin, end, case):
    while begin and words[begin - 1].lower() in ("the", "my", "our", "this", "that", "your", "same", "আমার", "আমাদের", "এই", "ওই", "সেই", "ঐ", "এ"):
        begin -= 1
    mark = "@" + ("এ" if case in _IN else "র" if case in _OF else "কে" if case in ("কে", "টাকে", "টিকে") else "")
    return re.sub(r" (?=[,:;])", "", " ".join(f"{said[:spans[begin][0]]} {mark} {said[spans[end - 1][1]:]}".split()))


# ---------------------------------------------------------------- what is wanted, in English

_DO_ADD = (r"(?:(?:i|we) (?:want|need|would like|have) to )?(?:add|put|create|make|note(?: down)?|write(?: down)?|set(?: up)?|schedule|insert|include|save|assign|attach|enter|place|give|"
           r"new|start|log|record|allocate|allot)")
_A_TASK = r"(?:(?:an?|the|one|another|some|this|my|me|us) )*(?:(?:new|small|quick|other|more) )?(?:tasks?|to-?dos?|reminders?|items?|things?|jobs?|entry)"
_INTO = r"(?:to|in|into|under|inside|within|for|on|onto|with)"
_CALLED = r"(?:\s*[:,;–-]+\s*|\s+)(?:(?:called|named|titled|saying|that says|which says|to|about|namely|which is|that is|it is|the task is)\s+)*"
_MUST = (r"(?:(?:i|we) (?:need|have|want|would like|must|should|ought|got)(?: to)?|remind me(?: to| about| of)?|do not (?:let me )?forget(?: to)?|remember to|there is|(?:i|we) will|to)")
_SEE = (r"(?:open(?: up)?|go(?: on| over| back)?(?: in)?(?:to| to)|take me(?: in)?(?:to| to)|bring up|switch to|display|pull up|launch|start|enter|get into|let (?:me|us) (?:see|open)|see|view|check(?: out)?|"
        r"look (?:at|into)|show(?: me| us)?|jump to|(?:i|we) (?:want|need|would like|have) to (?:see|open|go to|look at|check|view)|move to|click(?: on)?|tap(?: on)?)")
_ALL_OF = r"(?:everything|(?:all|every|each)(?: (?:of|the|my|its|open|pending|remaining))*(?: ?(?:tasks?|things?|items?|jobs?|work))?)"
_IS_DONE = r"(?:done|finished|completed?|over|ready)"

_TASKS = {"task", "tasks", "todo", "todos", "to-do", "to-dos", "thing", "things", "item", "items", "job", "jobs", "left", "pending", "remaining", "due", "dues", "unfinished", "incomplete", "outstanding",
          "listed", "inside", "contain", "contains", "deadline", "deadlines", "overdue", "late", "missing"}
_ASKED = sense._ASKING | _TASKS | set("""@ how going coming along doing far much status state progress progressed update updates describe explain summary summarise summarize overview report reports detail details info
information happening happens look looks like far complete percent percentage completion still need needs must should give get let say an that are only just finish finished ongoing active running current currently existing them those these name names
named call called working am with other than not without outside except besides apart excluding normal regular ordinary usual general common plain standalone separate non-project single
number count total altogether together list lists app contain contains listed inside within under each every one by from more where stand stands made far yet here them now would like open opened
go show see view display screen page every there read about project's its it""".split())
_NORMAL = {"normal", "regular", "ordinary", "usual", "general", "common", "plain", "standalone", "separate", "non-project"}
_NOT_IN = r"\b(?:not|without|outside|except|besides|apart|excluding|other than|no)\b(?!.*\b(?:finished|done|complete)\b)"


def _add_to(title, more, found, now, mine):
    """The new task "buy boxes tomorrow", for this project."""
    title = f"{title} {more or ''}".strip(" ,:;-")
    title = re.sub(r"^(?:called|named|titled|to|that says|saying)\s+", "", title, flags=re.I)
    words = f"add {title}"
    nothing = pull_when(title, now)
    if not title or not re.sub(r"\b(?:for|on|at|by|due)\b", "", nothing.rest).strip():
        return _in(Command("add", "", nothing.day, nothing.time, nothing.day_guessed), found)
    alone = mine._replace(sections=mine.sections, projects=())
    command = sense.read(words, now, understand(words, now, alone.sections, ()), alone)
    return command.kind == "add" and _in(replace(command, missing=()), found) or None


def _in(command, found):
    """The command, for the project that was found. Without one it says what has to be asked first."""
    if found.project:
        return replace(command, project=found.project, section=None)
    name = re.sub(plain(r"(?<=\S\S)(?:\u09df?ের|\u09af\u09bcের|-?এর)$"), "", found.name) if is_bangla(found.name) else found.name  # "অফিসের প্রজেক্ট"
    return replace(command, missing=("project", capital(name)))


def _theirs(title, mine, good):
    """The one open task with this name."""
    title = re.sub(r"^(?:the |my )?(?:task |to-?do |reminder )?(?:called |named )?", "", title, flags=re.I) or title
    fits = best(title, mine.tasks, good)
    return fits[0].title if len(fits) == 1 else None


def _put(title, more, found, now, mine, good):
    """Move a task that is there already, or None."""
    if title.lower() in _IT:
        return _in(Command("place", "it"), found)
    known = _theirs(title, mine, good)
    if known:
        when = pull_when(more or "", now)
        return _in(Command("place", known, when.day, when.time, when.day_guessed), found)


def _one_of_its_tasks(rest, now, mine, found):
    """Something to do with one task of the project: "mark the van as done in the house move project"."""
    if not found.project or re.match(r"(?:take|remove|get|pull|detach|unlink)\b.* (?:from|out of|off) @$", rest, re.I):
        return None
    if lang.of(rest) == "bn" or re.search(r"@[রএ]", rest):
        said, sense_of = re.sub(r" ?@(?:এর|র|এ)? ?(?:মধ্যে |ভিতরের |থাকা )?", " ", rest).strip(), bangla_sense
    else:
        said, sense_of = re.sub(r" (?:in|from|of|under|inside|for) @", "", rest, flags=re.I), sense
    if "@" in said or not said:
        return None
    its = mine._replace(tasks=[x for x in mine.tasks if x.project_id == found.project.id], projects=())
    command = sense_of.read(said, now, understand(said, now, its.sections, ()), its)
    title = command.kind in ("done", "undone", "delete", "move", "rename", "when", "whether", "repeat", "untime") and not command.everything and _theirs(command.title, its, .64)
    return replace(command, title=title) if title and (command.kind != "move" or command.day or command.time or command.shift) else None


def _do_in_english(now, mine, found):
    rest, sure = found.rest, found.sure
    into = _INTO if sure else r"(?:to|in|into|under|inside|within|onto)"
    if not re.match(sense._ASKS, rest, re.I) or re.match(r"(?:can|could|will|would) (?:you|we|i) ", rest, re.I):
        if _whole(rf"{_SEE} @(?: page| screen| now| up| again| for me| on (?:the |my )?(?:screen|app|phone))*", rest) and (sure or found.project):
            return _in(Command("open", screen="projects"), found)
        if _whole(r"(?:close|exit|leave|quit|go back from|get out of) @", rest) and (found.project or found.which):
            return Command("open", screen="projects")
        its = _one_of_its_tasks(rest, now, mine, found)
        if its:
            return its
        if re.match(r"(?:give|tell|show|let) (?:me|us)\b", rest, re.I) and _asked(rest, now):
            return _question_in_english(rest, now, found)
        m = _whole(rf"{_DO_ADD} (?:task|{_A_TASK}) {into} @(?:{_CALLED}(?P<t>.+))?", rest)
        if m:
            return _add_to(m["t"] or "", "", found, now, mine)
        m = (_whole(rf"(?:move|shift|transfer|drag|send|bring|take|change|switch|push) (?P<t>.+?)(?: (?:from|out of) .+?)? {into} @(?P<w>(?: .+)?)", rest))
        if m and (sure or _theirs(m["t"], mine, .64)):
            return _put(m["t"], m["w"], found, now, mine, .5) or _in(Command("place", m["t"]), found)
        m = _whole(r"(?:take|remove|move|get|pull|detach|unlink|shift) (?P<t>.+?) (?:out of|from|off|out from|away from) @", rest)
        if m and found.project and not _whole(rf"{_ALL_OF}|(?:its|the) name", m["t"]):
            return Command("place", _theirs(m["t"], mine, .5) or m["t"], project=found.project, means="out")
        m = (_whole(r"(?:rename|call|change|name|set)(?: the name of| the title of)? @(?:'s)?(?: name| title)? (?:to|as|into) (?P<n>.+)", rest)
             or _whole(r"(?:rename|call) @ (?P<n>.+)", rest))
        if m and found.project:
            return Command("rename", project=found.project, means=capital(m["n"].strip(" ,")))
        if sure and _whole(r"(?:delete|remove|get rid of|erase|drop|discard|cancel) @", rest):
            return Command("drop", found.project.name, project=found.project) if found.project else _in(Command("drop"), found)
        m = _whole(rf"(?:delete|remove|clear|erase) {_ALL_OF} (?:in|from|of|under|inside) @", rest)
        if m and found.project:
            return Command("delete", project=found.project, everything=True)
        m = _whole(rf"(?:move|shift|postpone|reschedule|push) {_ALL_OF} (?:in|from|of|under|inside) @ (?:to|until|for) (?P<w>.+)", rest)
        if m and found.project and pull_when(m["w"], now).day:
            when = pull_when(m["w"], now)
            return Command("move", project=found.project, everything=True, day=when.day, time=when.time)
        if found.project and (sure or re.search(r"\ball\b|everything", rest, re.I)) and (
                _whole(rf"(?:{_ALL_OF} (?:in|of|under|inside|for) )?@ (?:is|are|has been|have been)(?: now| all| fully| completely)* {_IS_DONE}(?: now)?", rest)
                or _whole(rf"(?:finish|complete|mark|tick(?: off)?|check(?: off)?|(?:i|we) (?:have |am |are )?(?:finished|completed|done|did)(?: with)?)(?: {_ALL_OF} (?:in|of|under|inside|for|from))? @(?: as)?(?: {_IS_DONE}| off)?", rest)):
            return Command("done", project=found.project, everything=True)
        m = _whole(r"(?:(?:i|we) (?:need|have|want|must|should|will)(?: to)? |remind me to |add )?(?P<t>work on|focus on|continue(?: with)?|finish|complete|review|discuss|start|check|plan|present|submit) @(?P<w> .+)", rest)
        if m and found.project and pull_when(m["w"], now).day:
            return _add_to(f"{m['t']} {found.project.name}", m["w"], found, now, mine)
        m = (_whole(rf"{_DO_ADD} (?:task|{_A_TASK}){_CALLED}(?P<t>.+?) {into} @(?P<w>(?: .+)?)", rest)
             or _whole(rf"{into} @[,:]? (?:please |also |then |can you |could you )*{_DO_ADD} (?:(?:task|{_A_TASK})\b(?:{_CALLED})?)?(?P<t>.*)(?P<w>)", rest)
             or _whole(rf"{into} @[,:]? {_MUST} (?P<t>.+)(?P<w>)", rest)
             or _whole(rf"@,? (?:please )?(?:add|create|put|schedule|note down)(?: {_A_TASK}\b)?{_CALLED}(?P<t>.+)(?P<w>)", rest)
             or _whole(rf"(?:add|put|assign|create) {into} @{_CALLED}(?P<t>.+)(?P<w>)", rest)
             or _whole(r"@ ?: ?(?P<t>.+)(?P<w>)", rest))
        if m:
            return m["t"] and _put(m["t"], m["w"], found, now, mine, .9) or _add_to(m["t"], m["w"], found, now, mine)
        m = _whole(rf"{_DO_ADD} (?P<t>.+?) {into} @(?P<w>(?: .+)?)", rest)
        if m and not (m["w"] and re.match(r" (?:project|section|to|in)\b", m["w"], re.I)):
            certain = .8 if re.match(r"(?:assign|put|attach|include|place)\b", rest, re.I) else .95
            return _put(m["t"], m["w"], found, now, mine, certain) or _add_to(m["t"], m["w"], found, now, mine)
        m = _whole(rf"{_MUST} (?P<t>.+?) {into} @(?P<w>(?: .+)?)", rest) if sure or found.project and not re.search(r"\b(?:for|on|with) @", rest) else None
        if m and not re.search(r"\b(?:see|know|hear|open|check|look at|view)$", m["t"], re.I):
            return _add_to(m["t"], m["w"], found, now, mine)
        m = _whole(r"(?P<t>\S+ .+?) (?:to|in|into|under|inside|for) @(?P<w>(?: .+)?)", rest) if sure else None
        if m and m["t"].split()[0].lower() in sense.VERBS and not _asked(rest, now):
            return _add_to(m["t"], m["w"], found, now, mine)
    return _question_in_english(rest, now, found)


def _asked(rest, now):
    """(day, week, words) if the sentence has nothing but words that ask, or None."""
    rest = re.sub(r"\btoday's\b", "today", re.sub(r"\btomorrow's\b", "tomorrow", rest, flags=re.I), flags=re.I)
    if _whole(r"(?:i|we|he|she|they|you) (?!(?:want|would like|need) to (?:see|know|hear|check|look)|should|do ).+", rest):
        return None  # they tell something
    when = pull_when(rest, now)
    words = [w.lower() for w in re.findall(r"@|[\w'-]+", when.rest)]
    week = "week" in words or "week" in rest.lower().split() and not when.day
    return None if [w for w in words if w not in _ASKED and w not in ("projects", "project", "week")] or when.time else (when.day, week, words)


def _question_in_english(rest, now, found):
    asked = _asked(rest, now)
    if not asked or not (found.sure or found.project):
        return None
    day, week, words = asked
    if day and re.match(r"remind (?:me )?(?:about|of|to|on)\b", rest, re.I):
        return None  # they want to be reminded then
    if words == ["@"] and not found.sure:
        return None  # only a name
    if found.project and re.match(r"(?:what|which|show|tell|list|read)\b.*\b(?:done|finished|completed)\b", rest, re.I) and not re.search(r"\b(?:not|to be|has to|much|percent)\b", rest, re.I):
        return Command("project", project=found.project, means="done")
    if found.project and "next" in words:
        return Command("next", project=found.project)
    tasks = (_TASKS & set(words) or day or week or re.search(r"\b(?:to do|need to|have to|should i|must i|do i do)\b", rest, re.I) or _whole(r"(?:what|which)(?: is| are)?(?: all| there)?(?: is| are)? in @", rest))
    how_far = re.search(r"\bhow (?:is|are|far|much)\b|\b(?:status|progress|update|state|overview|summary)\b", rest, re.I)
    if tasks and not how_far:
        return _in(Command("list", day=day, week=week, screen="projects"), found)
    return _in(Command("project", screen="projects"), found)


def _which_one(said, mine, pattern):
    """"Which project is the van in?\""""
    m = _whole(pattern, said)
    title = m and _theirs(m["t"], mine, .5)
    return title and Command("whose", title)


_WHICH_EN = (r"(?:in |to |under )?(?:which|what) project (?:is|does|did|has|have)(?: i put| i added)?(?: the| my)? (?P<t>.+?)(?: (?:in|under|inside|part of|belong(?:s|ed)?(?: to| in)?|go(?:es)?(?: in| to)?|from|to|been put in))*")


def _all_in_english(said, now):
    """Something about all projects, or about the tasks that are in none."""
    asked = _asked(said, now)
    if not asked:
        return None
    day, week, words = asked
    said = said.lower()
    noun = {"projects", "project"} & set(words)
    if _NORMAL & set(words) and {"tasks", "task", "things", "work", "jobs", "todos", "to-dos"} & set(words) or noun and re.search(_NOT_IN, said) and (_TASKS | {"do", "work"}) & set(words):
        return Command("list", day=day, week=week, means="own", everything=not day and not week)
    if not noun or "add" in words or "new" in words:
        return None
    if _whole(r"(?:which|what) projects? (?:should|do|must) i (?:work on|start|do|begin)(?: with)?(?: first| next| now| today)*|(?:which|what) (?:project|one) is (?:the )?(?:most |more )?(?:urgent|important|pressing|due|next|first)(?: first| next| now)*", said):
        return Command("next", means="projects")
    if re.search(r"\bhow many(?: \w+)? projects?\b|\b(?:number|count|total)(?: \w+)* projects?\b", said):
        return Command("projects", means="count")
    named_first = re.match(r"(?:what|which|name|list|show|tell me|tell|read)(?: me)?(?: all)?(?: are| is)?(?: all)?(?: the| my| our)? projects\b(?! tasks)", said)
    if not named_first and (_TASKS & set(words) or day or week or re.search(r"\b(?:have to do|need to do|should i do|must i do|to do|do i do)\b", said)) or re.search(r"projects? tasks?|tasks? (?:of|in|from|for|listed|under)", said):
        return Command("projects", day=day, week=week, means="tasks")
    if "projects" not in words and not re.search(r"\b(?:any|a) project\b", said):
        return None
    return Command("projects", screen="projects" if _whole(rf"{_SEE}(?: all)?(?: of)?(?: the| my| our)? projects?(?: page| screen| list| now)?", said) else "")


# ---------------------------------------------------------------- what is wanted, in Bangla

_BN_SEE = r"(?:খোলো|খোল|খুলো|খুলুন|খুলে (?:দাও|দিন|দেখাও|দেখান)|ওপেন (?:করো|করুন|কর|করে দাও)|দেখাও|দেখান|দেখি|দেখব|দেখতে চাই|দেখাবে|যাও|যান|চলো|যেতে চাই|নিয়ে (?:যাও|চলো)|ঢোকো|ঢুকো|বের করো)"
_BN_TASK = r"(?:(?:একটা|একটি|নতুন|আরেকটা|আমার|আমি|এই|এ) )*(?:কাজ|কাজটা|টাস্ক|রিমাইন্ডার)"
_BN_WRITE = rf"(?:{bangla_sense._WRITE}|অ্যাসাইন {bangla_sense._DO_IT}|এসাইন {bangla_sense._DO_IT}|ঢোকাও|ঢুকিয়ে দাও|করতে চাই|যোগ করতে চাই)"
_BN_INTO = r"(?:নিয়ে (?:যাও|নাও|আসো|আনো)|সরাও|সরিয়ে (?:দাও|নাও|রাখো)|দাও|দিন|দিয়ে (?:দাও|রাখো)|রাখো|রাখুন|ঢোকাও|ঢুকিয়ে দাও|নাও|মুভ করো|শিফট করো)"
_BN_OUT = r"(?:বের (?:করো|করে দাও|করে নাও|করুন)|সরাও|সরান|সরিয়ে (?:দাও|নাও|নিন)|বাদ (?:দাও|দিন)|মুছে (?:দাও|ফেলো)|নামাও|তুলে নাও)"
_BN_DONE = r"(?:শেষ|কমপ্লিট|সম্পন্ন|ডান)(?: (?:হয়েছে|হয়ে গেছে|হয়ে গেল|করেছি|করে ফেলেছি|করলাম|করো|করে দাও|হইছে))?|হয়ে গেছে"
_BN_ALL = r"(?:সব|সবগুলো|সমস্ত|সকল)(?: (?:কাজ|কাজগুলো|টাস্ক))?"
_BN_ASKED = bangla_sense._SMALL | {plain(w) for w in """@ @এ @র @কে অবস্থা খবর কেমন চলছে চলতেছে যাচ্ছে আগাচ্ছে এগোচ্ছে এগিয়েছে আগাইছে কতদূর কতটুকু কতটা সম্পর্কে বিষয়ে ব্যাপারে নিয়ে কথা অগ্রগতি আপডেট স্ট্যাটাস প্রোগ্রেস নাম নামগুলো নামগুলা
বিস্তারিত সাধারণ নরমাল রেগুলার এমনি আলাদা ছাড়া বাইরে বাইরের বাদে বাদ দিয়ে ভিতরে ভেতরে মধ্যে সংখ্যা মোট চালু পেজ স্ক্রিন তালিকা দেখতে শুনতে জানতে চাই খোলো খুলো খুলুন যাও চলো কোনগুলো কোনগুলা গুলা এগুলো হলো কে কেমনে হয়েছে নিয়া
কাজগুলা টাস্কগুলা না নাই আসলে শুধু শুধুমাত্র কেবল""".split()}
_BN_TASKS = {plain(w) for w in "কাজ কাজের কাজগুলো কাজগুলি কাজগুলা কাজগুলোর কাজটা টাস্ক টাস্কগুলো বাকি বকেয়া পেন্ডিং ডিউ করতে করার".split()}
_BN_HOW = r"অবস্থা|খবর|কেমন|চলছে|কতদূর|কতটুকু|সম্পর্কে|বিষয়ে|ব্যাপারে|অগ্রগতি|আপডেট|স্ট্যাটাস|প্রোগ্রেস|কথা"
_WHICH_BN = r"(?P<t>.+?) (?:কোন|কি কোন) (?:প্রজেক্টে|প্রকল্পে|প্রজেক্টের|প্রকল্পের)(?: (?:আছে|রয়েছে|কাজ|পড়ে|মধ্যে|রাখা|ভিতরে))*"


def _add_bangla(title, found, now, mine):
    title = title.strip(" ,:-")
    when = bangla.pull_when(title, now)
    if not title or not when.rest.strip():
        return _in(Command("add", "", when.day, when.time, when.day_guessed), found)
    if not re.search(rf"(?:{_BN_WRITE}|{bangla_sense._REMIND}|হবে)$", title):
        title += " যোগ করো"
    command = bangla_sense.read(title, now, understand(title, now, mine.sections, ()), mine._replace(projects=()))
    return command.kind == "add" and _in(replace(command, missing=()), found) or None


def _do_in_bangla(now, mine, found):
    rest = found.rest
    if _whole(rf"@(?:এ|কে)? {_BN_SEE}(?: (?:তো|একটু))?", rest):
        return _in(Command("open", screen="projects"), found)
    if not (found.sure or found.project or found.which):
        return None
    m = _whole(rf"(?P<t>.+?) @(?:র)? ?(?:মধ্যে |ভিতর |ভেতর )?থেকে {_BN_OUT}", rest)
    if m and found.project:
        return Command("place", _theirs(m["t"], mine, .5) or m["t"], project=found.project, means="out")
    m = _whole("@(?:র|কে)?(?: নামটা| নাম)(?: (?:বদলে|পাল্টে|পরিবর্তন করে|চেঞ্জ করে|বদলিয়ে|বদলাও))? (?P<n>.+?) (?:রাখো|রাখুন|দাও|দিন|করো|করে দাও|করুন)", rest)
    if m and found.project:
        return Command("rename", project=found.project, means=m["n"].strip(" ,"))
    if found.project and found.sure and _whole(r"@(?:কে)? (?:মুছে (?:ফেলো|দাও|দিন|ফেলুন)|ডিলিট (?:করো|করে দাও|করুন)|বাদ (?:দাও|দিন)|বাতিল করো)", rest):
        return Command("drop", found.project.name, project=found.project)
    if found.project and _whole(rf"@ (?:{_BN_DONE})|@(?:র|এ) {_BN_ALL} (?:{_BN_DONE})", rest):
        return Command("done", project=found.project, everything=True)
    its = _one_of_its_tasks(rest, now, mine, found)
    if its:
        return its
    if _asked_bangla(rest, now) is None or re.search(rf"(?:{_BN_WRITE})$", rest):
        m = _whole(rf"@(?:এ|র জন্য|র মধ্যে|র ভিতরে|র ভেতরে|তে)?,? {_BN_TASK} (?:{_BN_WRITE}|দাও|দিন)[\s,:-]*(?P<t>.*)", rest)
        if m:
            return _add_bangla(m["t"], found, now, mine)
        m = _whole(rf"(?P<t>.+?) @(?:এ|র মধ্যে|র ভিতরে|র ভেতরে|র জন্য|তে) (?:{_BN_WRITE}|{_BN_INTO})", rest) or _whole(rf"@(?:এ|র মধ্যে) (?P<t>.+?) {_BN_INTO}", rest)
        if m:
            title = re.sub(rf"^{_BN_TASK} | (?:কে|টাকে|টা|কাজটা|কাজটাকে|কাজ)$", "", m["t"]) or m["t"]
            return _put(title, "", found, now, mine, .8) or _add_bangla(m["t"], found, now, mine)
        m = _whole(r"(?P<b>.*?) ?@(?:এ|র জন্য|র মধ্যে|তে),? (?P<t>.+)", rest)
        if m and not re.search(rf"(?<!\S){bangla_sense._ASK_WORD}(?!\S)", rest):
            return _add_bangla(f"{m['b']} {m['t']}", found, now, mine)
    asked = _asked_bangla(rest, now)
    if not asked or rest == "@" and not found.sure:
        return None
    day, week, words = asked
    if re.search(r"(?<!\S)(?:এরপর|এরপরে|তারপর|পরের|পরবর্তী|প্রথমে|আগে)(?!\S)", rest) and found.project:
        return Command("next", project=found.project)
    if (_BN_TASKS & set(words) or day or week or _whole(r"@(?:এ|র মধ্যে) (?:কী|কি)(?: (?:কী|কি))?(?: আছে)?", rest)) and not re.search(_BN_HOW, rest):
        return _in(Command("list", day=day, week=week, screen="projects"), found)
    return _in(Command("project", screen="projects"), found)


def _asked_bangla(rest, now):
    when = bangla.pull_when(rest, now)
    words = [plain(w) for w in re.findall(r"@\S*|[\w\u0980-\u09ff'-]+", when.rest)]
    left = [w for w in words if w not in _BN_ASKED and not re.sub(r"(?:টা|টি|গুলো|গুলোর|ই|ও)$", "", w) in _BN_ASKED and not _PROJECT.fullmatch(w)]
    return None if left or when.time else (when.day, any(w.startswith("সপ্তাহ") for w in words), words)


def _all_in_bangla(said, now):
    asked = _asked_bangla(said, now)
    if not asked or re.search(rf"(?:{_BN_WRITE}|বানাও|শুরু করো)$", said):
        return None
    day, week, words = asked
    noun = [w for w in words if _PROJECT.fullmatch(w)]
    normal = {"সাধারণ", "নরমাল", "রেগুলার", "এমনি", "আলাদা"} & set(words)
    if normal and _BN_TASKS & set(words) or noun and re.search(r"(?<!\S)(?:ছাড়া|বাইরে|বাইরের|বাদে|বাদ দিয়ে|নেই|নাই)(?!\S)", plain(said)) and _BN_TASKS & set(words):
        return Command("list", day=day, week=week, means="own", everything=not day and not week)
    if not noun:
        return None
    if re.search(r"(?:কয়টা|কয়টি|কতগুলো|কতগুলি|কতটা|কতটি|কয়খানা)(?: \S+)? (?:প্রজেক্ট|প্রকল্প)|(?:প্রজেক্ট|প্রকল্প)\S* (?:কয়টা|কতগুলো|কতটা|কতটি|সংখ্যা|কয়টি)", plain(said)):
        return Command("projects", means="count")
    if _BN_TASKS & set(words) or day or week:
        return Command("projects", day=day, week=week, means="tasks")
    return Command("projects", screen="projects" if _whole(rf"(?:আমার |আমাদের )?(?:সব |সবগুলো )?\S+ {_BN_SEE}", said) else "")


# ---------------------------------------------------------------- the way in

def named(said, projects):
    """The project that is meant by an answer to "Which project?", or None."""
    found = look(said, projects)
    return found.project or _by_a_part([w for w in _WORD.findall(plain(said)) if w.lower() not in _NO_NAME] or ["?"], projects)


def for_all(text, projects, here=None):
    """"in the house move project add boxes and tape": (the project, "add boxes and tape"), or (None, text).
    Whatever comes in the sentence is for that project."""
    bangla_too = lang.of(text) == "bn"
    found = look((bangla_sense if bangla_too else sense).simple(text), projects, here) if projects else _NOTHING
    if not found.project:
        return None, text
    if bangla_too:
        m = _whole(rf"@(?:এ|র জন্য|র মধ্যে),? (?P<r>.+ (?:{_BN_WRITE}|{bangla_sense._REMIND}|হবে))", found.rest)
        return (found.project, m["r"]) if m and not _whole(rf"{_BN_TASK}\b.*", m["r"]) else (None, text)
    m = _whole(rf"{_DO_ADD} (?:task|{_A_TASK}) {_INTO} @{_CALLED}(?P<t>.+)", found.rest)
    if m:
        return found.project, f"add {m['t']}"
    m = (_whole(rf"{_INTO} @[,:]? (?P<r>{_DO_ADD} .+)", found.rest)
         or _whole(rf"(?P<r>{_DO_ADD} .+?) (?:to|in|into|under|inside{'|for' if found.sure else ''}) @", found.rest))
    return (found.project, m["r"]) if m else (None, text)


def read(text, now, first, mine):
    """The command, if this is about projects or about the tasks that are in none."""
    if first.kind in _LEAVE:
        return None
    if lang.of(text) == "bn":
        said = re.sub(r"((?:প্রজেক্ট|প্রকল্প)) (?=(?:গুলো|গুলি|গুলা))", r"\1", bangla_sense.simple(text))
        whose = _which_one(said, mine, _WHICH_BN)
        found = look(said, mine.projects, mine.here)
        if whose:
            return whose
        every = _all_in_bangla(said, now) if not found.project and not found.name else None
        if every:
            return every
        return _do_in_bangla(now, mine, found) if found != _NOTHING else None
    said = sense.simple(text)
    whose = _which_one(said, mine, _WHICH_EN)
    if whose:
        return whose
    found = look(said, mine.projects, mine.here)
    if found == _NOTHING or found.which:
        every = _all_in_english(said, now)
        if every or found == _NOTHING:
            return every
    if found.name and best(f"{found.name} project", mine.tasks, .8):  # a task that is called "Science project"
        return None
    return _do_in_english(now, mine, found)
