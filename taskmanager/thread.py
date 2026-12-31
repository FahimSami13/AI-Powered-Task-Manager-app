"""Keeps the thread of a talk: which task "it" is, which ones "them" are, which day they are planning, and what it was all about.

What a single sentence says is worked out in ordinary.py.
"""

import re
from dataclasses import replace
from datetime import datetime, timedelta

from . import bangla_sense, facts, lang, morning, ordinary, orders, plainer
from .bangla import number, plain
from .lang import t, tn
from .match import best, like
from .sense import VERBS, simple, split
from .understand import Command, capital
from .when import DAYS, at_time, month_name, pull_when, say_day

_THAT_ONE = re.compile(plain(r"(?<!\S)(ওই|ঐ|এই|সেই)টা(?=\s|র\b|কে\b|$)"))  # other ways to write and say "ওটা"

_BEGIN = r"(?:(?:and|so|then|ok|okay|also|please|now|yes|no)[\s,]+)*"
_FIRST_STEP = (_BEGIN + r"(?:the |my |our )?(?:very )?(?:first|next|second|third|last|final|other) (?:thing|step|task|job|one)(?: to do| we need| i need| to add)* (?:is|will be|would be) (?:to )?(?P<r>.+)",
               plain(r"(?:আর |এর |তারপর )*(?:প্রথম|দ্বিতীয়|পরের|পরবর্তী|শেষ|আরেকটা) (?:কাজ|কাজটা|ধাপ|ধাপটা)(?: হলো| হচ্ছে| হল)?[ ,]+(?P<r>.+)"))
_DAY_BEFORE = (_BEGIN + r"remind me (?:again |also )?(?P<n>the|an?|one|two|three|\d+) (?:(?P<u>day|week|hour)s? (?:before|earlier|ahead|in advance)|night before|evening before)(?: it| that)?(?: too| as well| also| please)*",
               plain(r"(?:আর |আমাকে |ওটার |এটার |তার )*(?:(?P<n>\S+) ?(?P<u>দিন|ঘণ্টা|সপ্তাহ) আগে|আগের (?:দিন|রাতে)) (?:আমাকে |আবার |একটু )*মনে করিয়ে (?:দিও|দিয়ো|দাও|দেবে|দিবে|দিয়েন|দিন)"))
_ONCE_MORE = (_BEGIN + r"(?:remind me )?(?:again|once more|one more time|another one) (?P<w>.+)", plain(r"(?:আর |তারপর )*(?:আবার|আরেকবার) (?P<w>.+?)(?: (?:আবার )?(?:মনে করিয়ে )?(?:দিও|দাও|দেবে|দিবে))?"))
_NOT_THEM = r"no,? (?:not|i (?:do|did) not mean) (?:him|her|it|that|them|this|that one|this one|\w+)[\s,]+(?:i (?:meant|mean|said) )?(?P<r>(?:call|phone|ring|dial|open|text|message|add|move|delete|remind)\b.+)"
_NIGHT_BEFORE = (r"(?:and |also |please |ok |okay )*(?:remind|tell|alert) me (?:the |on the )?(?P<n>night|evening|day|morning) before(?: (?:it|that))? (?:to|about) (?P<r>.+)",
                 plain(r"(?:আর |তাহলে )*আগের (?P<n>রাতে|সন্ধ্যায়|দিন) (?:আমাকে )?(?P<r>.+?)(?:র কথা)? (?:মনে করিয়ে (?:দিও|দাও|দেবে|দিবে)|হবে)"))
_NIGHTS = {"night": "21:00", "evening": "18:00", plain("রাতে"): "21:00", plain("সন্ধ্যায়"): "18:00"}
_LEAD = r"(?:(?:actually|sorry|no|wait|oh|well|hey|oops|and|but|please|i think)[\s,]+)*"
_NOT_THEN = ((_LEAD + r"(?:i (?:mean|meant|said|want) |it is )?not (?:on |at |for )?(?P<old>.+?)[\s,]+(?:(?:but|make it|make that|i (?:mean|meant|said|want)|it is|change (?:it|that) to|move (?:it|that) to|rather|instead|do it|put it)[\s,]+)+(?:on |at |for )?(?P<w>.+)",
              _LEAD + r"not (?:on |at |for )?(?P<old>\w+)[\s,]+(?:on |at |for )?(?P<w>\w+)",
              _LEAD + r"(?:i (?:mean|meant|said|want)|it is|make it|make that) (?:on |at |for )?(?P<w>.+?)[\s,]+(?:and )?not (?:on |at |for )?(?P<old>.+)",
              r"(?:(?:actually|sorry|no|wait|oh|oops)[\s,]+)*i (?:mean|meant)(?: to say)? (?:on |at |for )?(?P<w>.+)"),
             (plain(r"(?:(?:না|আসলে|সরি|দুঃখিত|আরে)[\s,]+)*(?P<old>\S+(?: \S+)?) (?:না|নয়)[\s,]+(?P<w>.+?)(?: (?:করো|করে দাও|দাও|হবে|দিও|রাখো))?"),))
_SET_TIME = (r"(?:(?:and|also|please|then|so|ok|okay|now)[\s,]+)*(?:(?:set|make|change|put|keep|fix) (?:the |its )?(?:time|clock)(?: (?:for|of) (?:it|that|this))?|(?:the |its )?time (?:is|should be|will be|must be)|(?:put|set|keep|schedule|fix) (?:it|that|this))(?: (?:to|at|as|for|on))? (?P<w>.+)",
             plain(r"(?:আর |এখন )*(?:(?:সময়|টাইম)(?:টা)?|(?:ওটা|এটা|সেটা)(?:র সময়)?) (?P<w>.+?) (?:দাও|দিও|করো|করে দাও|রাখো|সেট করো|হবে)"))
# "no, make it 6", when it was at 5
_BARE_TIME = r"(?!(?:\w+ )?no,? one\b)(?:(?:yes|hmm+|maybe|perhaps|ok|okay)[\s,]+)*" + _LEAD + r"(?:maybe |perhaps )?(?:(?:make (?:it|that)|(?:it is|it should be)|i (?:mean|meant|said|want)|let us (?:say|do|make it)|not (?:at )?\w+)[\s,]+)*(?:at )?(?P<w>\w+(?:[ :.]\w+){0,3}?)(?: (?:instead|please|rather|then|(?:is|would be|will be|might be|sounds) (?:much |a bit )?(?:better|good|best|fine)))*"
_A_BIT_LATER = _LEAD + r"(?:make (?:it|that) |maybe |yes )?(?P<w>(?:an?|half an?|one|two|three|\d+) (?:hours?|minutes?|days?|weeks?) (?:later|earlier))(?: (?:please|instead|then|than that))*"
_AFTER_IT = (r"\bafter (?:the|my|our) (?P<x>[\w ]+?)(?= (?:to|on|at|about)\b|$)", plain(r"(?P<x>\S+?)(?: ?(?:এর|ের|র))? (?:পর|পরে)(?!\S)"))
_THEIR_DEED = r"\w+ (?P<it>it|that|this|them|those|both)"

THEM = {"them", "those", "these", "both", "both of them", "all of them", "they", *map(plain, ("ওগুলো", "এগুলো", "সেগুলো", "ওইগুলো", "এইগুলো", "দুটোই", "ওগুলোকে", "এগুলোকে", "দুইটাই"))}
_AND = (r"(?:(?:and|also|then|after that|afterwards|later|plus)\b[\s,]*)+", plain(r"(?:(?:আর|এবং|তারপর|তারপরে|এরপর|এরপরে|পরে|এছাড়া)\s+)+"))
_TODAY = plain(r"\b(?:today|tonight|now)\b|\bin (?:an?|\d+|half|one|two|three)\b|আজ|এখন|পরে")
_ENOUGH = (r"(?:no|nope|nothing|none)(?: (?:really|else|more|for now|now|much|thanks|thank you))*|(?:no,? )?(?:that is|that will be) (?:it|all|enough|everything)(?: for (?:now|today|tomorrow))?(?:,? (?:thanks|thank you))?|(?:i am )?(?:done|finished)|not much|nothing at all",
           plain(r"(?:না|নাহ|থাক|না থাক)|(?:না,? )?(?:আর )?(?:কিছু (?:না|নেই|নাই)|(?:এটুকুই|এইটুকুই|এতটুকুই|এই তো|এইতো|ব্যস|শেষ))"))
_BEFORE = (r"\b(?P<n>an?|the|one|two|three|four|five|six|seven|ten|a couple of|a few|\d{1,2}) (?P<u>hour|day|week)s? (?:before|prior to|ahead of) (?P<x>.+?)(?=,| (?:to|for|about|that|please)\b|$)",
           plain(r"(?P<x>(?:\S+ ){0,3}?\S+?)(?:-?এর|ের|র)? (?P<n>\S+) ?(?P<u>ঘণ্টা|দিন|সপ্তাহ) আগে"))
_UNITS = {"hour": "hours", "day": "days", "week": "weeks", plain("ঘণ্টা"): "hours", plain("দিন"): "days", plain("সপ্তাহ"): "weeks"}
_FOR_THAT = (r"(?:make|create|start|open|set up|build|prepare|write|give|begin)(?: me)? (?:(?:an?|the|another|one) )?(?:(?:new|separate|small|little|packing|shopping|to-?do) )*(?:list|checklist|project)"
             r" (?:for|about|of|on) (?:it|that|this|them)(?:(?:,| and)? (?:called|named|with the name|call it|name it) (?P<n>.+))?",
             plain(r"(?:এটার|ওটার|সেটার|এর|ওর|তার|এইটার) জন্য (?:একটা |একটি |নতুন |আলাদা )*(?:লিস্ট|তালিকা|প্রজেক্ট|প্রকল্প)(?:টা)? (?:বানাও|বানিয়ে দাও|বানাবো|খোলো|খুলে দাও|তৈরি করো|তৈরি করে দাও|করো|শুরু করো|দাও|লাগবে)(?:[ ,]+নাম (?:দাও )?(?P<n>.+))?"))
_SOMEONE = re.compile(r"\bmy ((?:(?:best|old|good|elder|older|younger|big|little|new|close) )?(?:friend|colleague|cousin|boss|manager|neighbou?r|teacher|doctor|driver|landlord|partner|roommate|brother|sister|mother|father|mum|mom|dad|wife|husband|son|daughter|uncle|aunt|grandmother|grandfather|commander|officer|client|lawyer|tailor))\b", re.I)
_ADD_IT = (_LEAD + r"(?:(?:ok|okay|yes|so|then|alright)[\s,]+)*(?:can you |could you )?(?:add|put|save|note|schedule|set|write) (?:it|that|this)(?: down)?(?: (?:to|in|on) (?:my |the )?(?:tasks?|list|to-?do list|calendar))? (?P<w>.+)",
           plain(r"(?:(?:ঠিক আছে|আচ্ছা|ওকে|হ্যাঁ)[\s,]+)*(?:এটা|ওটা|সেটা) (?P<w>.+?)(?:র জন্য)? (?:যোগ|অ্যাড|এড) (?:করো|কর|করে দাও|করুন)"))
_THE_THING = r"\b(?P<v>buy|take|wash|clean|fix|repair|sell|return|charge|check|get|find|choose|order|finish|prepare for|study for|pay for|book|make|write|bring|send|wrap) (?:it|that|one)\b"


def _whole(pattern, text):
    return re.fullmatch(pattern, text, re.I)


class Thread:
    _turn = 0                 # how many times they spoke
    _lately = (), None, 0     # the numbers of the tasks they spoke about last, when, and in which turn
    _made = (), None          # the numbers of all tasks that were added in this talk, and when the last one was
    _topic = "", None, 0      # what they were talking about
    _plan = None              # (the day they are planning, when they last said something about it)
    _steps = None, 0          # the project whose steps they are telling, and in which turn
    _someone = "", None       # "my friend", when they spoke about their friend
    _thought = "", None       # "buy a new phone", when they were thinking of it
    _step = False             # is this sentence the next step?
    _that_day = None          # the day that the sentence we are busy with is about
    _saying = ""              # that sentence

    def _still(self, at, now):
        return at is not None and now - at < self.TALK_LASTS

    def _spoken_of(self):
        """The open tasks that "it" or "them" can be."""
        numbers, at, _ = self._lately
        return [x for x in self.store.tasks() if x.id in numbers] if self._still(at, self.clock()) else []

    def _talked_about(self, now):
        """"my exam", if that is what they spoke about and not a task."""
        words, at, turn = self._topic
        return words if self._still(at, now) and turn >= self._lately[2] else ""

    def _just_made(self, task, now):
        self._made = (*(self._made[0] if self._still(self._made[1], now) else ()), task.id), now
        self.store.set("just_added", [task.id, now.isoformat()])

    def _from_the_other(self):
        """The last task may have been added through the microphone on the home screen a moment ago, or in the app. That is the same talk."""
        number, at = self.store.get("just_added") or (0, "")
        at = at and datetime.fromisoformat(at)
        if at and (not self._lately[1] or at > self._lately[1]) and number not in self._made[0]:
            self._made = (*(self._made[0] if self._still(self._made[1], at) else ()), number), at
            self._lately = (number,), at, self._turn - 1
        number, at = self.store.get("spoken_of") or (0, "")
        at = at and datetime.fromisoformat(at)
        if at and (not self._lately[1] or at > self._lately[1]):
            self._lately = (number,), at, self._turn - 1

    def _keep_the_thread(self, reply, text, now):
        place, turn = self._opened
        if place and turn == self._turn - 1 and reply.tasks and all((x.project_id if place.kind == "project" else x.section_id) == place.group.id for x in reply.tasks):
            self._opened = place, self._turn  # they go on with it
        if reply.tasks:
            self._lately = tuple(x.id for x in reply.tasks), now, self._turn
        if self._doing and self._doing.kind in ("talk", "wonder", "tell", "unknown", "itself") and (about := ordinary.topic(text)):
            self._topic = about, now, self._turn
        places = {x.project_id for x in reply.tasks}
        if self._doing and self._doing.kind == "add_project" and self._about:
            self._steps = self._about[0], self._turn
        elif len(places) == 1 and None not in places:
            self._steps = places.pop(), self._turn
        if self._plan and reply.tasks:
            self._plan = self._plan[0], now

    # ------------------------------------------------ words that only make sense after what was said before

    def _steps_go_to(self):
        """The project that was started or added to just before."""
        place, turn = self._steps
        return next((p for p in self.store.projects() if p.id == place), None) if turn == self._turn - 1 else None

    def _it_in_the_deed(self, command):
        """"I took it" is about "it"."""
        m = _whole(_THEIR_DEED, command.title) if command.kind == "done" and self._spoken_of() else None
        return replace(command, title=m["it"].lower()) if m and not best(command.title, self.store.tasks()) else command

    def _more_of_the_last(self, text, now, bn):
        """What is said on from the last task: "remind me the day before", "and again before sleeping"."""
        said = plain(text).strip(" .।!?") if bn else simple(text)
        raw = said if bn else " ".join(text.split()).strip(" .!?")
        if m := _whole(_FIRST_STEP[bn], raw):
            self._step = True
            return m["r"] if bn else "add " + m["r"]
        self._step = _whole(_AND[bn] + r".+", raw) is not None
        if not bn and (m := _whole(_NOT_THEM, raw)):
            return m["r"]
        lately = self._spoken_of()
        if len(lately) != 1:
            return text
        for pattern in (*_NOT_THEN[bn], _SET_TIME[bn]):
            m = _whole(pattern, raw) or _whole(pattern, said)
            if m and ordinary._is_when(m["w"], now) and ("old" not in m.groupdict() or ordinary._is_when(m["old"], now) or not bn and lately[0].time and ordinary._is_when("at " + m["old"], now)):
                return f"{plain('না')} {m['w']} {plain('দাও')}" if bn else f"move it to {m['w']}"
        if not bn and lately[0].time and (m := _whole(_BARE_TIME, raw) or _whole(_BARE_TIME, said)) and m["w"] not in (raw, said) and ordinary._is_when("at " + m["w"], now) and (found := pull_when("at " + m["w"], now)).time and not found.repeat:
            clock = found.time
            return "move it to " + (m["w"] if ordinary._is_when(m["w"], now) else f"{clock.hour % 12 or 12}:{clock.minute:02}")
        if not bn and lately[0].day and (m := _whole(_A_BIT_LATER, said)):
            return "move it " + m["w"]
        if (m := _whole(_ADD_IT[bn], raw)) and not self._talked_about(now) and ordinary._is_when(m["w"], now):
            return f"{lately[0].title} {m['w']} {plain('সরাও')}" if bn else f"move it to {re.sub(r'^(?:for|on|to) ', '', m['w'], flags=re.I)}"
        if (m := _whole(_NIGHT_BEFORE[bn], raw) or _whole(_NIGHT_BEFORE[bn], said)) and lately[0].day and lately[0].day > now.date():
            day, clock = lately[0].day - timedelta(days=1), _NIGHTS.get(m["n"].lower(), "")
            return plain(f"{lang.digits(day.day, 'bn')} {_in_bangla(month_name, day.month)} {clock} {m['r']} যোগ করো") if bn else f"add {m['r']} on {day.isoformat()}{' at ' + clock if clock else ''}"
        if (m := _whole(_ONCE_MORE[bn], raw) or _whole(_ONCE_MORE[bn], said)) and ordinary._is_when(m["w"], now):
            return f"{lately[0].title} {m['w']} {plain('যোগ করো')}" if bn else f"add {lately[0].title} {m['w']}"
        if (m := _whole(_DAY_BEFORE[bn], raw) or _whole(_DAY_BEFORE[bn], said)) and lately[0].day:
            when = self._earlier(m["n"], m["u"], bn, lately[0].day, lately[0].time, now)
            if when:
                return self._get_ready(lately[0].title, *when)
        return text

    def _earlier(self, amount, unit, bn, day, at, now):
        """(day, clock) of "two days" before that, or None when it is no longer possible."""
        try:
            amount = 1 if amount in (None, "the") else number(amount) if bn else ordinary.NUMBERS.get(amount.lower()) or int(amount)
        except (KeyError, ValueError):
            return None
        unit = _UNITS[(unit or "day").lower()]
        when = datetime.combine(day, at or datetime.min.time()) - timedelta(**{unit: amount})
        if unit == "hours" and not at or when.date() < now.date() or unit == "hours" and when <= now:
            return None
        return when.date(), when.time() if unit == "hours" else None

    def _get_ready(self, title, day, at):
        """The sentence that adds a task to get ready for another one."""
        first, _, rest = title.partition(" ")
        doing = bool(rest) and first.lower() in VERBS
        name = title if title[1:].lower() != title[1:] or lang.of(title) == "bn" else first.lower() + title[len(first):]
        what = t("Get ready to {title}", title=name) if doing else t("Get ready for {title}", title=name if re.match(r"(?:my|the|our|a|an)\b", name) or lang.of(name) == "bn" else f"the {name}")
        clock = f" {at.hour}:{at.minute:02d}" if at else ""
        if lang.of(what) == "bn":
            return plain(f"{lang.digits(day.day, 'bn')} {_in_bangla(month_name, day.month)}{clock} {what} যোগ করো")
        return f"add {what} on {day.isoformat()}{' at' + clock if clock else ''}"

    def _after_what(self, now):
        """"Call mum after the exam" is for the day of the exam."""
        said = plain(self._saying)
        m = re.search(_AFTER_IT[lang.of(said) == "bn"], said, re.I)
        fits = [x for x in best(m["x"], self.store.tasks(), .75) if x.day and x.day >= now.date()] if m else []
        return fits[0].day if fits else None

    @staticmethod
    def _more_or_less(text):
        """"Maybe in the mornings" is every morning."""
        text = re.sub(r"^(?:(?:maybe|perhaps|probably|say|how about|what about|i think|let us say|let's say|around)[\s,]+)+", "", text, flags=re.I)
        text = re.sub(plain(r"^(?:(?:হয়তো|মনে হয়|ধরো|সম্ভবত)[\s,]+)+"), "", text)
        return re.sub(r"\b(?:in the|at|on) (morning|afternoon|evening|night)s\b", r"every \1", text, flags=re.I)

    def _whom(self, text, now):
        """"I will call him tomorrow", after they spoke about their friend."""
        person, at = self._someone
        if someone := _SOMEONE.findall(simple(text)):
            self._someone = "my " + someone[-1].lower(), now
        elif person and self._still(at, now) and (m := re.search(r"\b(?:call|phone|ring|text|message|visit|meet|ask|tell|help|email|see|talk to|speak to|speak with|talk with) (him|her)\b", text, re.I)):
            his = facts._same(person.split(" ", 1)[1], facts._PEOPLE)
            if (his.split()[-1] if his else "") not in (facts._SHE if m[1].lower() == "him" else facts._HE):
                return text[:m.start(1)] + person + text[m.end(1):]
        return text

    def _in_the_thread(self, text, now):
        bn = lang.of(text) == "bn"
        if morning.read(text, now) or orders.the_last(text):
            return text
        task = next(iter(self.latest()), None)
        if task and self._lately[0] == (task.id,) and self._lately[2] == self._turn - 1 and self._is_new(task, now) and (better := orders.put_right(text, task.title, now, self._mine(now))):
            return better
        text = _THAT_ONE.sub(lambda m: plain("এ" if m[1] == plain("এই") else "ও") + plain("টা"), plain(text)) if bn else self._whom(text, now)
        text = bn and plainer.several_times_bn(text) or text
        text = self._more_of_the_last(text, now, bn)
        text = text if bn else self._plainly(text, now)
        text = self._a_list_for_that(text, now, bn)
        text = self._the_day_before(text, now, bn)
        about = self._talked_about(now)
        if about and not bn and ordinary.bare(about):
            text = re.sub(_THE_THING, rf"\g<v> the {ordinary.bare(about)}", text, flags=re.I)
        if daily := "" if bn else ordinary.daily_look(text, self._turn == self._morning_turn + 1 or any(x.repeat for x in self._spoken_of())):
            return daily
        if facts.read(text, now) or facts.split(text, now):
            return text
        shorter = ordinary.point(text)
        text = shorter if shorter != text and self._is_work(shorter, now) else text
        with_hour = text if bn else plainer.with_the_hour(text)
        return with_hour if with_hour != text and self._understand(with_hour, now).kind == "add" and self._understand(text, now).kind in ("add", "talk", "wonder", "unknown") else text

    def _project_like(self, words):
        """The one project that "the wedding" can be."""
        words = [w for w in simple(words).lower().split() if w not in ("the", "my", "our", "a", "an", "this", "project", "new")]
        fit = [p for p in self.store.projects() if words and all(any(like(w, x) >= .85 for x in p.name.lower().split()) for w in words)]
        return fit[0] if len(fit) == 1 else None

    def _plainly(self, text, now):
        """What they say about their projects and tasks in free words, in the words that the other rules know."""
        raw = " ".join(text.replace("’", "'").split()).strip(" .!?")
        if m := _whole(plainer.MAKE_IT_REPEAT, raw):
            often = plainer.OFTEN.get(m["w"].lower(), m["w"])
            if pull_when(often, now).repeat and (best(m["x"], self.store.tasks(), .6) if m["x"] else len(self._spoken_of()) == 1):
                return f"repeat {m['x'] or 'it'} {often}"
        lately = self._spoken_of()
        if len(lately) == 1 and _whole(r"(?:(?:and|so|but|ok|okay)[\s,]+)*(?:when|what time|what day|which day|what date) (?:is|was) (?:it|that|this|that one)(?: due| for| on| set(?: for)?| scheduled(?: for)?)?", raw):
            return f"when is {lately[0].title} due"
        if (m := _whole(plainer.BUT_NOT, raw)) and len(lately) == 1 and lately[0].repeat and lately[0].repeat.unit == "day" and lately[0].repeat.every == 1:
            days = [d for d in DAYS if d != m["d"].lower()]
            return f"repeat it every {', '.join(days[:-1])} and {days[-1]}"
        if _whole(plainer.REMIND_OF_THAT, raw) and lately:
            return "did you add it"
        if _whole(plainer.NOTE_IT, raw) and self._thought[0] and self._still(self._thought[1], now):
            return "add " + self._thought[0]
        self._thought = (plainer.thought_of(text), now) if plainer.thought_of(text) else self._thought
        if m := _whole(plainer.ABOUT_THOSE, raw):
            return f"what do I have about {m['x']}"
        person = self._someone[0] if self._still(self._someone[1], now) else ""
        text = plainer.medicine(text, person) or text
        if times := plainer.several_times(text):
            return times
        if _whole(plainer.WORKING_ON, raw):
            return "what are my projects"
        if _whole(plainer.OPEN_IT, raw) and (here := self._project_here(self.store.projects(), now)):
            return f"open the {here.name} project"
        if (m := _whole(plainer.FOR_A_PROJECT, raw) or _whole(plainer.NEEDED_FOR, raw)) and (its := self._project_like(m["p"])):
            return self._add_each(m["x"], its)
        if (m := _whole(plainer.ADD_THINGS, raw)) and plainer.things(m["x"]) and (its := self._project_like(m["p"])):
            return self._add_each(m["x"], its)
        for n, pattern in enumerate(plainer.WHAT_OF_IT):
            if (m := _whole(pattern, raw)) and "project" not in m["p"].lower() and (its := self._project_like(m["p"])):
                return f"how is the {its.name} project going" if n == 2 else f"what is left in the {its.name} project"
        if _whole(plainer.LEFT_THERE, raw) and (here := self._project_here(self.store.projects(), now)):
            return f"what is left in the {here.name} project"
        thing, when, deed = plainer.to_be_done(raw)
        known = {*thing.lower().split(), "the", "a", "an", "my"}  # is it on the list already, as "hall" or as "book the hall for the wedding"?
        steps = [x for x in best(thing, self.store.tasks(), .85) if x.title.lower().startswith(deed + " ") or {*x.title.lower().split()} <= known] if when and ordinary._is_when(when, now) else []
        if len(steps) == 1:
            return f"move {steps[0].title} to {re.sub(r'^(?:by|on|before|until|till|for) ', '', when, flags=re.I)}"
        plain_words = plainer.reworded(text)
        if plain_words != text and _whole(plainer.FIRST, raw):
            self._step = True
        return plain_words

    @staticmethod
    def _add_each(words, project):
        """"a hall, a cook and flowers" are three steps."""
        return " and ".join(f"add {x} to the {project.name} project" for x in plainer.things(words) or [words])

    def _is_work(self, text, now):
        parts = (bangla_sense.split if lang.of(text) == "bn" else split)(text, self._stands_alone)
        return all(self._understand(part, now).kind in ("add", "done", "move", "delete", "place", "rename", "repeat", "errand", "first") for part in parts)

    def _a_list_for_that(self, text, now, bn):
        """"Make a project for it called Shirt shop"."""
        m = _whole(_FOR_THAT[bn], plain(text).strip(" .।!?") if bn else simple(text))
        if not m:
            return text
        name, tasks = m["n"] or ordinary.bare(self._talked_about(now)), self._spoken_of()
        if not name and len(tasks) == 1:
            name = re.sub(r"^(?:(?:go|travel) to|visit|prepare for|plan)\s+(?=\S)", "", tasks[0].title, flags=re.I)
        if bn:
            return plain(f"{name} নামে একটা প্রজেক্ট বানাও") if name else plain("একটা নতুন প্রজেক্ট বানাও")
        return f"start a new project called {capital(name)}" if name else "start a new project"

    def _the_day_before(self, text, now, bn):
        """"Remind me two days before her birthday to buy a cake" names a day, when the birthday is known."""
        said = plain(text) if bn else simple(text)
        m = re.search(_BEFORE[bn], said, re.I)
        if not m or not re.search(plain(r"\b(?:remind|tell|alert|add|note|need|have to|must|should|do not forget)\b|মনে|হবে|যোগ|জানা"), said, re.I):
            return text
        day, at = self._day_of(m["x"], now)
        when = self._earlier(m["n"], m["u"], bn, day, at, now) if day else None
        if not when:
            return text
        day, at = when
        if bn:
            rest = said[m.end():].strip()
            if _whole(rf"(?:আমাকে )?(?:{bangla_sense._REMIND})", rest):
                return self._get_ready(m["x"], day, at)
            return f"{lang.digits(day.day, "bn")} {_in_bangla(month_name, day.month)} {rest}"
        clock = f" at {at.hour}:{at.minute:02d}" if at else ""
        rest = said[m.end():]
        if not re.sub(r"\b(?:remind|tell|alert|me|please|again)\b", "", said[:m.start()] + rest).strip(" ,"):
            return self._get_ready(m["x"], day, at)  # "remind me one day before the exam"
        return f"{said[:m.start()]}on {day.isoformat()}{clock}{rest}"

    def _day_of(self, words, now):
        """(day, time) of something they told us about, or have as a task."""
        words = words.strip(" ,.?")
        found = pull_when(words, now)
        if found.day and not found.rest:
            return found.day, found.time
        person = self._person[0]
        named = facts.name_the_person(words, person) if person else words
        for told in facts.find(facts.about(named), [x for x in self.store.told() if x[0].endswith(("birthday", "anniversary"))]):
            if re.search(plain("birthday|anniversary|জন্মদিন|বার্ষিকী"), named, re.I):
                return self._yearly(told, now)[0], None
        if words.casefold() in ("it", "that", "this", plain("এটা"), plain("ওটা")) and len(self._spoken_of()) == 1:
            return self._spoken_of()[0].day, self._spoken_of()[0].time
        fits = [x for x in best(words, self.store.tasks(), .5) if x.day]
        return (fits[0].day, fits[0].time) if fits else (None, None)

    # ------------------------------------------------ the day of the talk

    def _day_meant(self, text, now):
        """The day that a task without one is for."""
        if self._several:
            return self._that_day
        if self._planning(now):
            return self._plan[0]
        if _whole(_AND[lang.of(text) == "bn"] + r".+", text.strip()) and (days := [x.day for x in self._spoken_of() if x.day]):
            return days[-1]

    @staticmethod
    def _only_a_time(command, text, now):
        """"At 5" says no day, although we found one for it."""
        return bool(command.time) and (command.day_guessed or command.day == now.date() and not re.search(_TODAY, plain(text), re.I))

    def _on_that_day(self, c, now):
        after = self._after_what(now)
        if after and not c.repeat and (not c.day or self._only_a_time(c, self._saying, now)):
            return replace(c, day=after, day_guessed=False)
        day = self._that_day
        if not day or c.repeat or day < now.date():
            return c
        if not c.day and (self._several or self._planning(now)):
            return replace(c, day=day)
        if day > now.date() and c.day and self._only_a_time(c, self._saying, now):
            return replace(c, day=day, day_guessed=False)
        return c

    def _days_of(self, parts, now):
        """For every part of a sentence the day that was said for it, or for the others."""
        read = [(p, self._understand(p, now)) for p in parts]
        plans = [c for _, c in read if c.kind == "add" and not c.repeat]
        own = [c.day if c in plans and not self._only_a_time(c, p, now) else None for p, c in read]
        loose = self._plan[0] if self._planning(now) else next((c.day for c in plans if c.day), None) if len(parts) > 2 else None
        return [day or next((d for d in reversed(own[:n]) if d), None) or next((d for d in own[n + 1:] if d), None) or loose for n, day in enumerate(own)]

    # ------------------------------------------------ planning a day

    def _planning(self, now):
        return bool(self._plan) and self._still(self._plan[1], now)

    def _do_plan(self, c, now):
        self._plan = c.day, now
        tasks, scope = self.store.tasks_on(c.day), self._on(c.day, now.date())
        have = tn(len(tasks), "You have 1 task {scope}: {items}.", "You have {n} tasks {scope}: {items}.", scope=scope, items=self._join([self._item(x, now) for x in tasks])) if tasks else ""
        first = t("That sounds like a full day. Let's put it in order.") if c.on else t("Of course, let's plan it together.")
        return Reply(" ".join(filter(None, (first, have, t("Tell me what you have to do, one thing after the other, and I'll write it all down.")))), tasks=tasks)

    def _in_the_plan(self, command, text, now):
        """They are telling what they have to do that day. None when it is something else."""
        said, bn = self._tidy(text), lang.of(text) == "bn"
        if command.kind in ("no", "thanks") or _whole(_ENOUGH[bn], said if bn else simple(text)):
            day, self._plan = self._plan[0], None
            told = self._do_list(Command("list", day=day), now)
            return replace(told, rest=True) if told.text != self._last.text else None
        if command.kind == "unknown" and command.means == "thing" and len(said.split()) <= 6:
            command = self._as_title(text, now)
        if command.kind != "add" or not command.title:
            return None
        reply = self._do_add(command, now)
        return reply if self.is_waiting else replace(reply, text=f"{reply.text} {t('What else?')}")

    # ------------------------------------------------ "it" and "them"

    def _with_all(self, c, now):
        """"Move them to Friday"."""
        tasks = self._spoken_of()
        if c.kind == "delete":
            return self._ask(tn(len(tasks), "Delete 1 task: {items}?", "Delete {n} tasks: {items}?", items=self._names(tasks)), "delete_all", tasks, yes_no=True, tasks=tasks)
        if c.kind == "done":
            return self._tick(tasks, now)
        if c.kind == "move" and c.day and not c.shift:
            for x in tasks:
                self.store.update_task(x.id, day=c.day, time=c.time or x.time, now=now)
            moved = [self.store.task(x.id) for x in tasks]
            return Reply(tn(len(tasks), "Moved 1 task to {when}: {items}.", "Moved {n} tasks to {when}: {items}.", when=self._day_and_time(replace(moved[0], time=c.time), now), items=self._names(tasks)), tasks=moved)
        replies = []
        for x in tasks:
            self._chosen = x
            replies.append(getattr(self, "_do_" + c.kind)(c, now))
        self._waiting = None
        return Reply(" ".join(r.text for r in replies), tasks=[x for r in replies for x in r.tasks])

    def _do_dated(self, c, now):
        """"It's on Sunday"."""
        tasks, about = self._spoken_of(), self._talked_about(now)
        if about and not (tasks and self._lately[2] == self._topic[2]):
            title = capital(ordinary.bare(about))
            when = " ".join(filter(None, (self._on(c.day, now.date()), c.time and at_time(c.time))))
            return self._ask(t("Should I add “{title}” {when}?", title=title, when=when), "topic", replace(c, kind="add", title=title), yes_no=True)
        if len(tasks) == 1:
            return self._do_move(replace(c, kind="move", title="it"), now)
        if tasks:
            return self._find("it")[1]
        return self._ask(t("What do you have {when}?", when=self._on(c.day, now.date())), "title", replace(c, kind="add"))

    def _answer_topic(self, command, text, now, wanted):
        if command.kind == "yes":
            return self._do_add(wanted, now)
        if command.kind == "no":
            return Reply(t("Okay, never mind."))

    def _do_short_of(self, c, now):
        """"I ran out of rice": it can be bought."""
        title = plain(f"{c.title} কেনা") if lang.of(c.title) == "bn" else capital(f"buy {c.title}")
        return self._ask(t("Should I add “{title}” to your tasks?", title=title), "topic", replace(c, kind="add", title=title), yes_no=True)

    def _do_cannot(self, c, now):
        """"I can't go to the meeting today"."""
        task, sorry = self._find(c.title)
        return self._ask(t("Okay. Which day should I move {title} to?", title=task.title), "when", task.id, tasks=[task]) if task else sorry

    def _do_is_added(self, c, now):
        """The answer to "did you add it"."""
        made = [x for x in self.store.tasks() if x.id in self._made[0]] if c.means == "all" and self._still(self._made[1], now) else []
        tasks = made or self._spoken_of()
        if not tasks:
            return Reply(t("Nothing new yet. Tell me what I should add."))
        return Reply(t("Yes, it's on your list: {items}.", items=self._join([self._item(x, now, with_day=True) for x in tasks])), tasks=tasks)

    def _do_first(self, c, now):
        """"Make the report first": it needs a time for that."""
        task, sorry = self._find(c.title)
        if not task:
            return sorry
        others = [x for x in self.store.tasks_on(task.day) if x.id != task.id and x.time] if task.day else []
        if task.time and all(task.time <= x.time for x in others):
            return Reply(t("{title} is already the first one, {when}.", title=task.title, when=self._day_and_time(task, now)), tasks=[task])
        return self._ask(t("Okay, {title} comes first. What time should I set for it?", title=task.title), "when", task.id, tasks=[task])

    # ------------------------------------------------ questions

    def _do_days(self, c, now):
        """"How many days until Sunday?"."""
        day = c.day or self._day_of(c.title, now)[0]
        if not day:
            return Reply(t("I don't know when that is. Tell me the day, and I'll count."))
        away = (day - now.date()).days
        if away <= 1:
            return Reply({0: t("That is today."), 1: t("That is tomorrow.")}.get(away) or t("That was {day}.", day=say_day(day, now.date())))
        return Reply(t("{n} days until {day}.", n=away, day=say_day(day, now.date())))

    def _do_remember(self, c, now):
        """"Do you remember where I want to go?"."""
        words, tasks = c.title.split(), self.store.tasks()
        fits = [x for x in tasks if all(any(like(w, o) >= .8 for o in re.findall(r"[\w'\u0980-\u09ff]+", x.title)) for w in words)] or best(c.title, tasks, .6)
        if fits:
            when = self._day_and_time(fits[0], now) if fits[0].day else ""
            return Reply(t("Yes, you told me: {what}.", what=", ".join(filter(None, (fits[0].title, when)))), tasks=fits[:1])
        if told := facts.find(facts.about(c.title), self.store.told()):
            return Reply(" ".join(facts.to_you(x) for x in told[:3]))
        return Reply(t("You haven't told me yet."), chat=True, ours=True)


def _in_bangla(say, *args):
    with lang.talking("bn"):
        return say(*args)


from .assistant import Reply  # noqa: E402  (the two files need each other)
