"""Ordinary talk, made ready for the rules. People do not speak in commands, and they do not speak in short sentences.

    point("so I have this meeting thing on Thursday and I'm really worried I'll forget it") -> "I have a meeting on Thursday"
    topic("I'm so stressed about my exam")          -> "my exam"
    read("how many days until Sunday", ...)         -> Command("days", day=Sunday)
    read("can you help me plan my day tomorrow", ...) -> Command("plan", day=tomorrow)

What "it" and "that day" mean is worked out in thread.py, which knows what was said before.
"""

import re
from dataclasses import replace
from datetime import timedelta

from . import bangla, bangla_sense, lang
from .bangla import plain
from .match import best
from .sense import _SOME_DAY, VERBS, simple
from .understand import Command, capital
from .when import pull_when


def _whole(pattern, text):
    return re.fullmatch(pattern, text, re.I)


# ---------------------------------------------------------------- the point of a long sentence

_SO = r"(?:so |very |really |quite |a bit |a little |pretty |just |too |always |still |honestly |actually )*"
_GLUE = re.compile(r"(\s*[,;]\s*(?:(?:and|but|so|also|then)\s+)*|\s+(?:and|but)\s+(?:(?:then|also|so)\s+)*|\.\s+)", re.I)
_FORGET = r"(?:nearly |almost |keep |kept |tend to |want to |usually |often |never )*(?:forget|forgot|forgetting|miss|remember)"
# What people say around it: how they feel about it, and that they always forget
_BESIDE = (rf"(?:(?:and|but|so|because|as|since|also|you know|i think|i guess|honestly|actually)\s+)*(?:"
           rf"(?:i|we) (?:am|was|are|were|feel|get|got) {_SO}(?:worried|nervous|scared|afraid|anxious|stressed|excited|tense|confused|not sure|dreading|looking forward)\b.*|"
           rf"i {_SO}(?:(?:do|did|can|could|must|will|would|should|may|might) (?:not )?)?{_SO}{_FORGET}(?: (?:it|that|this|them|about it|about that|things|everything|such things|these things))?"
           r"(?: (?:again|always|every time|all the time|otherwise|to tell you|to mention))?|"
           rf"(?:it|that|this) is {_SO}(?:important|urgent|necessary|serious|a must|critical)(?: (?:for me|to me|for us|one|thing))?|"
           r"(?:please )?(?:do not|never) (?:let me )?forget(?: (?:it|that|this|about it))?|you know(?: what i mean| how it is)?|i hope .*|wish me luck|that is (?:it|all)|(?:it|that) (?:is|has) been (?:such |quite |a |so |too |very )*(?:while|long|ages|forever|months|years)\b.*|"
           r"(?:somebody|someone|we|i|you) (?:needs?|has|have|should|must)(?: to)? (?:fix|do|repair|handle|solve|clean|see to|look at|take care of) (?:it|that|this)(?: .{0,20})?|"
           r"i (?:really )?(?:hate|love|like) (?:it|that|them|this))")
_WHEN_IT_IS = (r"(?:it|that|this|which|the (?:deadline|date|time|last date)) (?:is|will be|starts|begins|has to be|needs to be|must be)"
               r"(?: (?:due|done|paid|finished|submitted|ready|there|over|actually))*(?P<w> .+)")
_REASON = r",?\s+(?:because|coz|otherwise|or else|if not)\s+(?:i|my|he|she|they|it|we|the|you|there|our|his|her|everyone|everybody|nobody)\b.*"

_GLUE_BN = re.compile(plain(r"(\s*[,;।]\s*(?:(?:আর|এবং|কিন্তু|তাই)\s+)*|\s+(?:আর|এবং|কিন্তু)\s+)"))
_BESIDE_BN = plain(r"(?:আমি |আমার |এটা |ওটা |কাজটা |সেটা |আর |কিন্তু |সবসময় |প্রায়ই |শুধু |বারবার |খুব |অনেক |ভীষণ |খুবই )*"
                   r"(?:ভুলে (?:যাই|যাচ্ছি|যাব|যাবো|যেতে পারি|গিয়েছিলাম|গেছিলাম)|ভুলে গেলে (?:চলবে না|হবে না|সমস্যা.*)|ভয় (?:লাগছে|হচ্ছে|পাচ্ছি)(?: .*)?|"
                   r"(?:চিন্তা|টেনশন|দুশ্চিন্তা) (?:হচ্ছে|লাগছে|করছি)(?: .*)?|চিন্তায় আছি(?: .*)?|নার্ভাস (?:লাগছে|আছি)|জরুরি|জরুরী|গুরুত্বপূর্ণ|দরকারি|মনে থাকে না)")
_REASON_BN = plain(r"\s*,?\s*(?:নাহলে|না হলে|নইলে|তা না হলে|নয়তো|কারণ)\s+\S.*")
_WHEN_IT_IS_BN = plain(r"(?:এটা|ওটা|সেটা|তারিখ|তারিখটা|সময়|সময়টা) (?:হলো |হচ্ছে )?(?P<w>.+?)(?: (?:আছে|হবে|দিতে হবে|করতে হবে|জমা দিতে হবে))?")


def point(text):
    """The sentence without what was only said around it. The text itself when nothing is left over."""
    bn = lang.of(text) == "bn"
    said = whole = plain(text).strip(" .।!") if bn else simple(text)
    if not bn:
        # "this meeting thing with my boss" is a meeting with the boss
        said = re.sub(r"\b(?:this|that|the|an?) ((?:[a-z]+ )?[a-z]+) thing\b(?= (?:with|on|at|for|tomorrow|today|tonight|in|about|next|this|around)\b|$)", r"a \1", said, flags=re.I)
        said = re.sub(r"\b(have|got|is) this (?=[a-z]+ (?:with|on|at|for|tomorrow|today|tonight|next|in|about|around)\b)", r"\1 a ", said, flags=re.I)
    said = _said_plainly(said, bn)
    shorter = re.sub(_REASON_BN if bn else _REASON, "", said, flags=re.I)
    said = shorter if len(shorter.split()) >= 2 else said
    pieces = (_GLUE_BN if bn else _GLUE).split(said)
    kept = ""
    for n in range(0, len(pieces), 2):
        piece = pieces[n].strip()
        if not piece or _whole(_BESIDE_BN if bn else _BESIDE, piece):
            continue
        its = kept and _whole(_WHEN_IT_IS_BN if bn else _WHEN_IT_IS, piece)
        if its and _is_when(its["w"]):
            kept = f"{its['w'].strip()} {kept}" if bn else kept + its["w"]
            continue
        kept += (pieces[n - 1] if kept else "") + piece
    return kept if kept and kept != whole else text


def _said_plainly(said, bn):
    """"I promised my son I would take him to the zoo" is "I have to take my son to the zoo"."""
    if bn:
        said = re.sub(plain(r"^(?:আমার|আমাদের) (?:একটা|একটি|কিছু|কয়েকটা|দুইটা|দুটো|তিনটা) (?:জরুরি |ছোট |বড় )?কাজ আছে[\s,]+(?=\S+ \S)"), "", said)
        m = _whole(plain(r"(?P<w>\S+) থেকে [^,]+, ?(?P<r>\S+ .+)"), said)
        return f"{m['w']} {m['r']}" if m and _is_when(m["w"]) else said
    if m := _whole(r"(?:.*\b)?(?:i|we) (?:have |had )?promised (?P<who>.+?) (?:that )?(?:i|we) (?:will|would) (?P<r>.+)", said):
        return "I have to " + re.sub(r"\b(?:him|her|them)\b", m["who"], m["r"], count=1, flags=re.I)
    if m := _whole(r"(?:please )?do not let me (?:over ?)?sleep(?: in)? (?:past|after|until|till|beyond|later than) (?P<r>.+)", said):
        return "wake me up at " + m["r"]
    if m := _whole(r"(?P<why>[^,]+),? so (?P<r>(?:i|we) (?:have to|need to|must|should) .+)", said):  # "school starts on Monday, so I need to buy shoes"
        day = re.search(rf"\b{_SOME_DAY}\b", m["why"], re.I)
        return f"{m['r']} {day[0]}" if day and not re.search(rf"\b{_SOME_DAY}\b", m["r"], re.I) else m["r"]
    if (m := _whole(r"(?:i am|we are) (?:going|travell?ing|flying|driving) to (?P<r>(?P<v>\w+).*)", said)) and m["v"].lower() not in VERBS and m["v"].lower() not in ("be", "do", "have"):
        return "I have to go to " + m["r"]
    return said


def daily_look(text, goes_on=False):
    """"Every morning at 7 you tell me what my tasks are" in the words that morning.py knows. In the evening it is a repeating
    task of its own. "" when it is something else."""
    said = simple(text)
    if m := _whole(r"(?:and )?(?P<w>(?:every|each|at) (?:night|evening)(?: at [\d:]+(?: ?[ap]\.?m\.?)?)?) (?:you )?ask me (?:about )?what (?:all )?i (?:have |had )?(?:finished|did|done|completed)\b.*", said):
        w = re.sub("^at (night|evening)", r"every \1" if goes_on else r"this \1", m["w"], flags=re.I)
        return "add look at what I finished " + w.replace("this night", "tonight")
    m = _whole(_YOU_TELL_ME, said)
    if m and re.fullmatch(r"(?:(?:every|each) (?:morning|day)|daily)(?: at .+)?", m["w"], re.I):
        return f"read out my tasks {m['w']}"
    return f"add go through my tasks for the {'evening' if re.search('night|evening', m['w'], re.I) else 'day'} {m['w']}" if m else ""


_NO_NAME = {"it", "that", "this", "them", "those", "these", "one", *map(plain, ("এটা", "ওটা", "সেটা", "এইটা", "ওইটা", "এগুলো", "ওগুলো", "সেগুলো"))}
_THEIR_DAY = ((r"before (?:work|the office|office|school|college)", "8 am"), (r"after breakfast", "9 am"), (r"before lunch", "12 pm"), (r"after lunch", "2 pm"),
              (r"after (?:work|the office|office)", "6 pm"), (r"after (?:school|college|class|classes)", "4 pm"), (r"before dinner", "7 pm"), (r"after dinner", "9 pm"),
              (r"before (?:bed|bedtime|sleep|sleeping|i sleep|going to (?:bed|sleep)|i go to (?:bed|sleep))", "10 pm"))
_THEIR_DAY_BN = tuple((plain(a), plain(b)) for a, b in (
    (r"(?:অফিস|কাজ|অফিসের|কাজের)(?: শেষে| শেষ করে|ের পরে?| পরে?)", "সন্ধ্যা ৬টায়"), (r"দুপুরের? খাবারের পরে?|দুপুরে খাওয়ার পরে?|লাঞ্চের পরে?", "দুপুর ২টায়"),
    (r"রাতের খাবারের পরে?|রাতে খাওয়ার পরে?|ডিনারের পরে?", "রাত ৯টায়"), (r"ঘুমানোর আগে|ঘুমাতে যাওয়ার আগে", "রাত ১০টায়")))


def has_time(text):
    from datetime import datetime
    return pull_when(text, datetime.now()).time is not None


def is_only_it(title):
    return plain(title).lower() in _NO_NAME


def part_of_their_day(text):
    """"tomorrow after work", as the answer to "When is it due?"."""
    for pattern, clock in (*((rf"\b(?:right |just )?{a}\b", f"at {b}") for a, b in _THEIR_DAY), *_THEIR_DAY_BN):
        text = re.sub(pattern, clock, plain(text), count=1, flags=re.I)
    return text


def _is_when(words, now=None):
    """Is it a day or a time and nothing else?"""
    from datetime import datetime
    found = pull_when(re.sub(r"^(?:to|until|till|for) ", "", words.strip(), flags=re.I), now or datetime.now())
    return bool(not found.rest and (found.day or found.time))


# ---------------------------------------------------------------- what they are talking about

_EVENTS = ("exam|exams|test|interview|wedding|marriage|flight|trip|journey|tour|vacation|holiday|operation|surgery|presentation|meeting|appointment|party|result|results|match|competition|"
           "course|training|viva|visa|project|report|deadline|speech|business|shop|job|new job|promotion|move|exam results?|house|car")
_ENDS = r"(?=$|[,.!?]| (?:because|and|but|on|at|in|next|tomorrow|today|tonight|that|which|who|is|was|so|this|soon|a lot|too|very|really|with|for|online)\b)"
_TOPICS = (rf"\b(?:about|of|for|with) (?:starting|opening|doing|buying|making|having|getting|writing|building|planning) (?P<x>(?:an?|the|my|our) (?:[a-z]+ ){{0,2}}?[a-z]+?){_ENDS}",
           rf"\b(?P<x>(?:my|our|the|an?) (?:[a-z]+ )?(?:{_EVENTS})){_ENDS}",
           r"\bwhat (?P<x>gift|present|book|dress|food|car|phone|cake|colou?r|name|course|medicine|laptop) (?:should|can|could|shall|do|would) (?:i|we)\b")
_TOPIC_BN = plain(r"(?<!\S)(?P<x>পরীক্ষা|ইন্টারভিউ|বিয়ে|ফ্লাইট|ট্রিপ|ভ্রমণ|মিটিং|প্রেজেন্টেশন|অপারেশন|ভাইভা|ম্যাচ|দাওয়াত|অনুষ্ঠান|ব্যবসা|চাকরি|উপহার|গিফট|রিপোর্ট|রেজাল্ট)(?:টা|টি|র|ের|য়|তে|টার|টির|টা নিয়ে)?(?=\s|$|[,।?])")


def topic(text):
    """What the sentence is about: "my exam", or "" ."""
    if lang.of(text) == "bn":
        m = re.search(_TOPIC_BN, plain(text))
        return m["x"] if m else ""
    said = simple(text)
    for pattern in _TOPICS:
        if m := re.search(pattern, said, re.I):
            return m["x"].lower()
    return ""


def bare(words):
    """"my exam" -> "exam"."""
    return re.sub(r"^(?:my|our|the|an?|this|that)\s+", "", words, flags=re.I)


# ---------------------------------------------------------------- reading

NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10, "the": 1, "couple of": 2, "a couple of": 2, "few": 3, "a few": 3}

_THANKS = (r"(?:(?:okay|ok|great|good|nice|cool|perfect|sounds (?:good|great|perfect)|alright|all right|awesome|wow|well|no|yes|oh|that is (?:great|good|all|perfect|it|fine))[\s,!.]*)*"
           r"(?:many thanks|thanks|thank you|thx)(?: (?:so much|very much|a lot|again|buddy|bro|brother|bolt|man|mate|dear|my friend|friend|sir|boss|you are .{2,20}|for .+))*(?:[\s,!.]+(?:that is|that will be) (?:all|it|enough|everything)(?: for (?:now|today))?)?")
_THANKS_BN = plain(r"(?:(?:আচ্ছা|ঠিক আছে|ওকে|বাহ|দারুণ|ভালো|খুব ভালো|অনেক|তোমাকে|আপনাকে|বোল্ট|ভাই|হ্যাঁ|না)[\s,।!]*)*(?:ধন্যবাদ|থ্যাংকস|থ্যাংক ইউ|থ্যাঙ্ক ইউ)(?: (?:তোমাকে|আপনাকে|বোল্ট|ভাই|অনেক|বন্ধু|দোস্ত))*")

_ITS_DAY = r"(?:(?:no|and|well|yes|yeah|ok|okay|actually)[\s,]+)*(?:it|that|this) (?:is|will be|starts|happens|takes place)(?: actually| really)?(?: due)? (?P<w>.+)"
_ITS_DAY_BN = plain(r"(?:না[\s,]+|আর |আচ্ছা )*(?:এটা|ওটা|সেটা) (?P<w>.+?)(?: (?:আছে|হবে|তে))?")

_FIRST = (r"(?:then |please |i (?:want|will|would like) (?:to )?)*(?:(?:make|do|put|keep|finish|let us do|have|take) (?P<t>.+?) (?:first|at the top|on top|as (?:the )?first(?: one)?)|"
          r"(?:start|begin) with (?P<t2>.+)|(?P<t3>.+?) (?:comes|goes|should be|has to be|must be|is) (?:first|the first(?: one)?|on top))")
_FIRST_BN = plain(r"(?:আগে|প্রথমে|সবার আগে) (?P<t>.+?)(?: (?:করব|করবো|করো|করি|রাখো|দাও|হবে|শেষ করব|করতে চাই|করতে হবে))|(?P<t2>.+?) (?:আগে|প্রথমে|সবার আগে) (?:করব|করবো|করো|করি|রাখো|দাও|হবে|শেষ করব|করতে চাই)")

_DAYS_LEFT = (r"(?:(?:do you know|can you tell me|tell me|and|so) )*(?:how (?:many (?:more )?(?:days|weeks)|long|much time|far)(?: is| are| do (?:i|we) have| have (?:i|we) got)?(?: it| there)?(?: is| are)?"
              r"(?: (?:left|remaining|to go|away))*|(?:count (?:the )?)?days(?: left| remaining)?)(?: until| till| to| before| for|(?<= is)|(?<=far is)) (?P<t>.+?)(?: (?:comes|starts|is))?")
_DAYS_LEFT_BN = plain(r"(?P<t>.+?)(?:-?এর|ের|র)?(?: জন্য)? (?:আর |এখনো )*(?:কত|কয়|কতো) ?দিন (?:বাকি|বাকি আছে|আছে|পরে|পর|দেরি|আর বাকি)(?: আছে)?|আর (?:কত|কয়) ?দিন (?:বাকি |পরে |পর )?(?P<t2>.+)")

_MY_DAY = r"(?: (?:(?:my|the|our|a) )*(?:(?:whole|entire|busy) )?(?:day|morning|evening|afternoon|week|work|tasks?|schedule|things|routine|to-?dos?))?"
_PLAN = (rf"(?:(?:can|could|will|would) you (?:please )?)?(?:(?:please |just )*(?:help me(?: to| with)?|let us|i (?:want|need|would like|have) to|we (?:need|have) to|shall we|can we) )*"
         rf"(?:plan(?:ning)?|organi[sz]e|arrange|sort out|schedule|prepare)(?: out)?{_MY_DAY}(?: with me| for me| together)?(?P<w>(?: .+)?)")
_BUSY = (r"(?:(?:i|we) (?:have|have got|will have|am going to have)(?: got)?|there (?:is|are|will be)) (?:a lot of|so much|so many|lots of|many|too much|too many|plenty of|a lot|a ton of|loads of) ?(?:work|things|tasks|stuff|jobs|appointments|to do)?(?: to do)?(?P<w> .+)|"
         r"(?P<w2>.+?) (?:is|will be|is going to be|looks)(?: gonna be)? (?:an? |very |really |so |quite |pretty )*(?:busy|full|hectic|long|crazy)(?: day| one)?|"
         r"i (?:am|will be|am going to be) (?:very |really |so |quite |pretty )*(?:busy|occupied)(?P<w3> .+)")
_BUSY_BN = plain(r"(?P<w>.*?) ?(?:আমার |আমাদের )?(?P<w2>.*?) ?(?:অনেক|খুব|মেলা|একগাদা|প্রচুর|অনেকগুলো|অনেক অনেক|বেশ) ?(?:বেশি )?(?:কাজ|কাজকর্ম|কাজের চাপ|চাপ|ব্যস্ততা|ব্যস্ত)(?: (?:আছে|থাকবে|থাকব|থাকবো|আছি|হবে))?")
_PLAN_BN = plain(r"(?:আমাকে |আমার |চলো |চলেন |একটু )*(?P<w>.*?) ?(?:দিন|দিনটা|দিনের|কাজ|কাজগুলো|কাজের|সময়টা|সারাদিনের|সারাদিন)? ?(?:প্ল্যান|প্লান|পরিকল্পনা|গুছিয়ে|গোছাতে|সাজাতে|সাজিয়ে) ?"
                 r"(?:করতে|নিতে|দিতে)? ?(?:একটু )?(?:সাহায্য|হেল্প)? ?(?:করো|করি|করবে|করে দাও|দাও|দিও|করতে চাই|করব|করবো|বানাও|বানাই|লাগবে|করা দরকার)")

_REMEMBER = (r"(?:do|can|could) you (?:still )?(?:remember|recall|know) (?P<q>(?:where|what|when|who|which|how|why) (?:i|we) (?:want|wanted|have|had|need|needed|plan|planned|was|am|were|are|said|told)\b.*)|"
             r"(?P<q2>(?:where|what) (?:did|do) (?:i|we) (?:want|need|plan|say|said) (?:to )?.*)|(?P<q3>(?:where|what) (?:was|were) (?:i|we) (?:going|planning|supposed)\b.*)|"
             r"what (?:did|have) i (?:tell|told|say|said)(?: to)?(?: you)? (?:about|regarding) (?P<t>.+)")
_REMEMBER_BN = plain(r"(?:তোমার |আপনার )?(?:কি )?মনে আছে(?: তো| কি)? (?P<q>.+)|(?P<q2>আমি .+) (?:মনে আছে|মনে আছে তো|মনে আছে কি)|আমি (?P<q3>(?:কোথায়|কী|কি) .+ (?:চেয়েছিলাম|বলেছিলাম|চাইছিলাম))")
_EMPTY = set("""do did you remember recall know where what when who which how why i we want wanted have had need needed plan planned was am were are said told to my me about going supposed the a an it that is be
will would like say of with for""".split())
_EMPTY_BN = {plain(w) for w in "আমি আমার আমাকে কোথায় কী কি কখন কবে কে চেয়েছিলাম বলেছিলাম চাইছিলাম চাই ছিলাম তোমাকে মনে আছে তো করতে কথা".split()}

_NOW_TOO = (r"(?:and |so |then |but )*(?:what (?:do|would) you (?:think|say|suggest|recommend)(?: that)? (?:i|we) (?:should|could|can|need to|have to) (?:do|start with|begin with)(?: now| first| next| today)+|"
            r"(?:which|what)(?: one| task| thing)?(?: of (?:them|these|those))? (?:is|are|comes|goes|should (?:i|we) do|do (?:i|we) do|has to be done|is to be done)(?: the)?(?: more| most)? ?(?:important|urgent|first|pressing)(?: now| for me)?|"
            r"what (?:do|should) (?:i|we) do (?:first|now|next)(?: then)?)")
_CAN_I = r"(?:and |so |but )*do you (?:really )?(?:think|believe) (?:that )?(?:i|we|he|she|they|it|this|that|my \w+) (?:can|could|will|would|am|is|are|should)\b(?!.*\b(?:rain|weather|snow|win|score|do (?:now|first|next|today))\b).*"
_NEED = (r"(?:so |and |but )*what (?:all |else )?(?:do|will|would|should) (?:i|we) need(?: (?:first|now|to start|to begin|for (?:it|that|this|them)|to (?:start|begin|bring|take|pack|prepare|do that|do it)\b.*))+|what (?:is|will be) needed(?: .*)?",
         plain(r"(?:.+ )?(?:কী|কি) (?:পরে|নিয়ে|পড়ে) (?:যাব|যাবো|যাওয়া উচিত)|(?:প্রথমে |এর জন্য |শুরু করতে )+(?:কী|কি)(?: কী| কি)? (?:লাগবে|দরকার)"))
_RAN_OUT = (r"(?:(?:i|we) (?:have |just )*(?:run|ran|are|am) (?:all )?out of (?P<x>.+?)|there is no (?P<x2>\w+(?: \w+)?) (?:left|remaining)|(?:i|we) (?:have|have got) no (?P<x3>\w+) left|(?:the |our )?(?P<x4>\w+) (?:is|are|has|have) (?:all )?(?:run out|finished|used up))"
            r"(?: (?:at home|in the house|in the kitchen|again|today|now))*",
            plain(r"(?:(?:বাসায়|বাসার|ঘরে|ঘরের|বাড়িতে|আমাদের) )*(?P<x>\S+?)(?:টা|টি)? (?:(?:শেষ হয়ে (?:গেছে|গেল|গেলো|গিয়েছে))|ফুরিয়ে (?:গেছে|গেল)|শেষ|নেই|নাই)(?: (?:বাসায়|ঘরে|বাড়িতে|আর))*"))
_NO_GOODS = re.compile(plain(r"(?:time|patience|energy|money|battery|charge|it|this|that|everything|nothing|work|task|day|cash|ideas?|কাজ|কাজটা|সব|সময়|টাকা|কিছু|দিন|মন|কেউ|সমস্যা|মিটিং|পরীক্ষা|ভালো|আমি|আমার|চার্জ|ব্যাটারি)"), re.I)
_IS_ADDED = (r"(?:so |and |ok |okay )*(?:(?:did|have) you (?:already )?(?:add|added|save|saved|note|noted|write|written|wrote|put|get|got|do|done|set)(?: (?:it all|it|that|this|them|all of (?:it|that|this|them)|all (?:that|this)|everything))?(?: (?:down|in|on (?:my|the) list|to (?:my|the) list))?|(?:is|are) (?:it|that|this|they) (?:already )?(?:added|saved|noted|there|set|on (?:my|the) list|in (?:my|the) list))(?: (?:already|now|yet))?",
             plain(r"(?:তুমি |ওটা |এটা |কাজটা )*(?:যোগ করেছো|যোগ করেছ|যোগ করছো|লিখেছো|লিখে রেখেছো|সেভ করেছো|যোগ হয়েছে|রেখেছো)(?: কি| তো)?"))
_YOU_TELL_ME = (r"(?:.*\b)?(?P<w>(?:every|each) (?:morning|day|evening|night|weekday)(?: at [\d:]+(?: ?[ap]\.?m\.?)?)?|(?:daily|every day) at \S+(?: ?[ap]\.?m\.?)?) (?:(?:you|i want you to|you should|please) )*(?:tell|read|list|show|give|remind)(?: me)?(?: (?:of|about|out))? (?P<x>(?:what )?(?:all )?(?:my|the) (?:tasks?|to-?dos?|work|schedule|list)\b.*)")
_SUPPOSED = r"(?:what|where) (?:was|were|am|are) (?:i|we) (?:supposed|meant|going|planning) to (?:do|go|be)(?P<w>(?: .+)?)"
_TIME_FOR = r"(?:do|will|would) (?:i|we) (?:still )?have (?:any |some |enough |a bit of )?(?:free )?time(?: (?:for|to) .+?)?(?P<w> (?:at|around|on|today|tomorrow|tonight|this|in the)\b.*)"
_WHAT_DAY = r"(?:so )?(?:(?:is )?(?P<d>today|tomorrow)(?: is)? (?:an? )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)(?:,? (?:right|correct|isn't it|is it not|is not it|or not|no))?|(?:what|which) day (?:is|will be) (?:it )?(?P<d2>today|tomorrow))"
_CANNOT = (r"(?:sorry,? )?(?:i|we) (?:can not|will not be able to|could not|will not)(?: be able to)? (?:go|come|make it|attend|join|be there|get)(?: (?:to|at|in|for))? (?P<x>.+)",
           plain(r"(?:আমি |আমরা )?(?P<x>.+?)(?:ে|য়|তে)? (?:যেতে|আসতে|থাকতে|যোগ দিতে) (?:পারব|পারবো|পারছি|পারতেছি) না"))
_FORGETTING = r"(?:and |so )*(?:what|which (?:one|task|things?)) (?:am i|did i|have i|do i)(?: usually| always| often)? (?:forgetting|forget|forgotten|missing|missed|miss)(?: to do| usually| always| today| now| again)*|(?:am i|did i|have i) (?:forgetting|forget|forgotten|missing|miss|missed) (?:something|anything)(?: today| important)?"
_CAN_YOU_HELP = plain(r"(?:তুমি |আপনি )?(?:কী |কি )?(?:আমাকে |আমার )?(?:কী |কি )?(?:help|হেল্প|সাহায্য) (?:করতে )?(?:পারবে|পারবা|পারবেন|পারো|পারেন|করবে|করবা|করতে পারবা)(?: আমাকে| কি)?|"
                      r"(?:তুমি |আপনি )?(?:কী|কি)(?: কী| কি)? (?:করতে )?(?:পারো|পারবে|পারবা|পারেন|করতে পারো|করতে পারবা)(?: আমার জন্য)?")

# Thinking aloud. There may be a "should" in it, and it is still nothing to do.
_PONDER = (r"(?:and |but |so |well |yeah |yes |ok |okay )*(?:(?:i|we) (?:am|are) not sure\b.*|(?:i|we) (?:do|did|can) not (?:know|decide|understand)\b.*|(?:i|we) (?:really )?wonder\b.*|(?:i|we) can not decide\b.*|"
           r"(?:i|we) (?:have|had) been (?:thinking|wondering|dreaming|worrying|feeling|trying|working)\b.*|(?:i|we) (?:was|were|am|are) (?:thinking|dreaming|worrying) (?:about|of)\b.*|"
           r"(?:people|they|everyone|everybody|somebody|someone|my \w+|he|she|the news) (?:say|says|said|think|thinks|told me|believe|believes|always say|always says)\b.*|i (?:heard|read|saw|dreamt|dreamed|remember when)\b.*|"
           r"maybe \w+ing\b.*|i (?:will be|am going to be|might be|may be|am) (?:(?:a bit|a little|very|so|quite) )*(?:late|away|out|fine|okay|ok|back|sick|home|alone|free|there)\b.*|(?:it|that|this) (?:was|has been|had been)\b(?!.*\b(?:due|supposed|funny|joke)\b).*|(?:he|she|they) (?:is|are|was|were) \w+ (?:years?|months?) old\b.*|"
           r"(?:my|our) .{2,30} (?:is|are|was|were) (?:never|always|not|so|very|too|really)\b.*|(?:i|we) (?:have|had) (?:always|never)\b.*)")


def _short_of(m, mine):
    """The rice that they ran out of. "" when it is one of their tasks, or nothing to buy."""
    what = _held(m, *m.groupdict()) if m else ""
    return "" if not what or _NO_GOODS.fullmatch(what) or best(what, mine.tasks) else what


def _held(m, *names):
    """The first of these groups that caught something."""
    return next((m[n].strip() for n in names if m[n] and m[n].strip()), "")


def _day_in(words, now):
    """The day, if there are no other words. None if it is something else."""
    words = re.sub(r"^(?:for|on|in|of) (?=\S)", "", words.strip(), flags=re.I)
    if lang.of(words) == "bn":
        words = re.sub(plain(r"(?<=\S)(?:-এর)$"), "", words)
    found = pull_when(words, now)
    return found.day if words and not found.rest and not found.time or found.day and _whole(r"(?:for|on|the|in|day|my|a|এর|র|দিনটা|দিন|আমার)?", found.rest) else None


def read(text, now, first, mine):
    """The command, if it is one of these. first is what the fixed wordings made of it."""
    if first.kind in ("yes", "no", "silence", "undo", "teach", "call_me", "hello", "how", "bye"):
        return None
    if lang.of(text) == "bn":
        return _read_bangla(plain(bangla.tidy(text)), now, first, mine)
    said = simple(text)
    if _whole(_THANKS, said):
        return Command("thanks")
    m = _whole(_ITS_DAY, said)
    if m and _is_when(m["w"], now):
        found = pull_when(m["w"], now)
        return Command("dated", "", found.day, found.time, found.day_guessed)
    if m := _whole(_FIRST, said):
        title = _held(m, "t", "t2", "t3")
        if not re.match(r"(?:what|which|who)\b", title, re.I) and best(title, mine.tasks, .5):
            return Command("first", title)
    if (m := _whole(_DAYS_LEFT, said)) and ((days := _days(m["t"], now)).day or not re.match(r".*\b(?:far|long)\b", said, re.I) or best(m["t"], mine.tasks, .5)):
        return days  # and not "how far is the moon"
    if _whole(_NOW_TOO, said):
        return Command("now")
    if _whole(_CAN_I, said) and not pull_when(said, now).day:
        return Command("talk", said, means="opinion")
    if (m := _whole(_SUPPOSED, said)) and (not m["w"] or (day := _day_in(re.sub(r"\b(?:morning|afternoon|evening)\b", "", m["w"].replace("this", "today")), now))):
        return Command("list", day=day if m["w"] else now.date())
    if m := _whole(_TIME_FOR, said):
        found = pull_when(m["w"], now)
        if not found.rest and (found.day or found.time):
            return Command("list", day=found.day or now.date())
    if _whole(_IS_ADDED[0], said):
        return Command("is_added", means="all" if re.search(r"\b(?:all|everything|them|those|both)\b", said, re.I) else "")
    if m := _whole(_WHAT_DAY, said):
        return Command("date", day=now.date() + timedelta(days=(m["d"] or m["d2"]).lower() == "tomorrow"))
    if ran_out := _short_of(_whole(_RAN_OUT[0], said), mine):
        return Command("short_of", ran_out)
    if (m := _whole(_CANNOT[0], said)) and (task := best(pull_when(m["x"], now).rest, mine.tasks, .7)):
        return Command("cannot", task[0].title)
    if _whole(_NEED[0], said):
        return Command("talk", said, means="ideas")
    if _whole(_FORGETTING, said):
        return Command("overdue")
    if (m := _whole(_PLAN, said)) and (not m["w"].strip() and re.search(r"\b(?:day|morning|evening|week|schedule|routine)\b", said, re.I) or _day_in(m["w"], now)):
        return Command("plan", day=_day_in(m["w"], now) or now.date())
    if m := _whole(_BUSY, said):
        day = _day_in(_held(m, "w", "w2", "w3"), now)
        if day and day > now.date():
            return Command("plan", day=day, on=True)
        if re.match(r"(?:(?:i|we) (?:have|will have|am going to have)|there (?:is|are|will be))\b", said, re.I):  # "there is a lot of work today" is no task: say which ones they are
            return Command("list", day=day) if day else Command("pending", means="busy")
    if (m := _whole(_REMEMBER, said)) and first.kind == "unknown":
        words = _held(m, "q", "q2", "q3", "t")
        return Command("remember", " ".join(w for w in re.findall(r"[\w'-]+", words) if w.lower() not in _EMPTY) or "go", means=words)
    if _whole(_PONDER, said) and not re.search(r"\b(?:remind|add|do not forget|note)\b", said, re.I) and not _ends_with_a_day(said, now) and first.kind not in ("place", "tell") and not _theirs(first, mine):
        return Command("talk", said, means="other")
    return None


def _ends_with_a_day(said, now):
    """"my flight is very early tomorrow" is something to remember."""
    found = pull_when(said, now)
    return bool(found.day and found.day >= now.date() and (found.time or found.day > now.date())) and not re.search(r"\bnext (?:year|month)\b", said, re.I)


def _theirs(first, mine):
    return first.kind in ("done", "delete", "move", "when", "about", "rename", "undone") and bool(best(first.title, [*mine.tasks, *mine.ticked]))


def _days(words, now):
    words = re.sub(r"^(?:the|my) (?=\d|today|tomorrow)", "", words.strip(), flags=re.I)
    found = pull_when(words, now)
    if found.day and not found.rest:
        return Command("days", "", found.day)
    found = pull_when(re.sub(plain(r"(?:-?এর|ের|র)$"), "", words), now) if lang.of(words) == "bn" else pull_when("on " + words, now)
    return Command("days", "", found.day) if found.day and not found.rest else Command("days", words)


def _read_bangla(said, now, first, mine):
    if _whole(_THANKS_BN, said):
        return Command("thanks")
    if (m := _whole(_ITS_DAY_BN, said)) and _is_when(m["w"], now):
        found = pull_when(m["w"], now)
        return Command("dated", "", found.day, found.time, found.day_guessed)
    if m := _whole(_DAYS_LEFT_BN, said):
        return _days(_held(m, "t", "t2"), now)
    if _whole(_IS_ADDED[1], said):
        return Command("is_added")
    if (first.kind in ("done", "unknown", "add") or first.kind == "talk") and (ran_out := _short_of(_whole(_RAN_OUT[1], said), mine)):
        return Command("short_of", ran_out)
    if (m := _whole(_CANNOT[1], said)) and (task := best(pull_when(m["x"], now).rest, mine.tasks, .7)):
        return Command("cannot", task[0].title)
    if first.kind in ("add", "unknown") and said.endswith(plain(" নাকি")):
        return Command("unknown", said, means="question")
    if _whole(_NEED[1], said):
        return Command("talk", said, means="ideas")
    if _whole(_CAN_YOU_HELP, said):
        return Command("help")
    if (m := _whole(_FIRST_BN, said)) and best(_held(m, "t", "t2"), mine.tasks, .5):
        return Command("first", _held(m, "t", "t2"))
    shorter = bangla_sense.simple(said)
    if (m := _whole(_PLAN_BN, shorter)) and (not m["w"] or _day_in(m["w"], now)):
        return Command("plan", day=_day_in(m["w"], now) or now.date())
    if (m := _whole(_BUSY_BN, shorter)) and (day := _day_in(_held(m, "w", "w2"), now)) and day > now.date():
        return Command("plan", day=day, on=True)
    if (m := _whole(_REMEMBER_BN, said)) and first.kind in ("unknown", "add"):
        words = _held(m, "q", "q2", "q3")
        content = [w for w in words.split() if w not in _EMPTY_BN]
        if content:
            return Command("remember", " ".join(content), means=words)
    return None


# ---------------------------------------------------------------- questions without one right answer

HOW_TO_START = re.compile(r"(?:\W*(?:so|and|but|then|ok|okay|well)\b)*\W*how (?:do|can|should|could|shall|will) (?:i|we) (?:start|begin)\b", re.I)
_OPINION = (r"(?:so |and |but |then |ok |okay |well )*(?:(?:is|was|would|will) (?:it|that|this|he|she) (?:be |really )*(?:an? )?(?:good|bad|right|wise|better|nice|ok|okay|worth|smart|safe|true|normal|possible|enough)\b.*|"
            r"(?:should|shall) (?:i|we)\b.+|(?:do|would) you (?:think|believe|agree|like|prefer)\b.*|what (?:do|would) you (?:think|say|suggest|recommend|advise|do|prefer)\b.*|"
            r"what would you\b.*|which (?:one|of (?:them|these|those))? ?(?:is|are|would|do|should|looks)\b.*(?:better|best|nicer|good|prefer|like|choose|take|buy)\b.*|"
            r"(?:am|was) i (?:right|wrong|good|bad|a|too|doing)\b.*|(?:can|will) i (?:do|make|manage|succeed|pass)\b.*|why (?:am|do|can|does|is|are) (?:i|he|she|they|my|everything|nobody|it|life)\b.*)")
_IDEAS = (r"(?:so |and |but |then |ok |okay |well )*(?:what (?:\w+ )?(?:should|can|could|shall|do|would|must) (?:i|we) (?:need|pack|bring|take|wear|cook|eat|make|give|buy|get|say|tell|write|choose|name|call|gift|do about|do with|do if|do when)\b.*|"
          r"how (?:do|can|should|could|would|shall|will) (?:i|we) (?:prepare|start|begin|handle|deal|manage|stay|stop|feel|become|improve|tell|ask|get (?:better|rid|over|through|started)|make (?:him|her|them|my)|spend|study|learn|save|sleep)\b.*|"
          r"(?:any|some|give me (?:some|an?)|do you have (?:any|an?)) (?:idea|ideas|suggestion|suggestions|tips?)\b.*|how to (?:prepare|start|begin|handle|deal|stay|improve)\b.*)")
_OPINION_BN = plain(r"(?:.+ )?(?:উচিত|ঠিক হবে|ভালো হবে|ভাল হবে|ভালো হয়|বুদ্ধিমানের কাজ)(?: কি| হবে| হবে কি)?|(?:.+ )?কোনটা (?:ভালো|ভাল|বেশি|নেব|নেবো|নিব|নেওয়া|কিনব|সেরা).*|"
                    r"(?:তুমি |আপনি |তোমার |আপনার )(?:কী|কি) (?:মনে হয়|মনে করো|মনে করেন|ভাবো|বলো)(?: .*)?|(?:.+ )?(?:তোমার|আপনার) (?:কী|কি) (?:মনে হয়|মত|মতামত).*")
_IDEAS_BN = plain(r"(?:.+ )?(?:কী|কি) (?:উপহার|গিফট|রান্না|রাঁধব|পরব|পরবো|নেব|নেবো|নিব|কিনব|দেব|দেবো|বলব|বলবো|করা যায়|দেওয়া যায়|খাব|খাবো)(?: .*)?|(?:.+ )?(?:কীভাবে|কিভাবে) (?:.* )?(?:প্রস্তুতি|শুরু|সামলাব|সামলাবো|বলব|বলবো|পড়ব|পড়বো).*")


def opinion(text):
    """"opinion" for "is it a good idea", "ideas" for "what should I pack", and "" for a question that has an answer."""
    bn = lang.of(text) == "bn"
    said = plain(bangla.tidy(text)) if bn else simple(text)
    raw = re.sub(r"[.!?।]+$", "", said if bn else re.sub(r"[.!?]+$", "", text.strip()))
    for kind, *ways in (("ideas", _IDEAS, _IDEAS_BN), ("opinion", _OPINION, _OPINION_BN)):
        if any(_whole(ways[bn], s) for s in (said, raw)):
            return kind
    return ""


def without_article(command):
    """"একটা মিটিং" is a meeting."""
    if command.kind != "add" or not command.title:
        return command
    title = re.sub(plain(r"^(?:একটা|একটি|এক টা)\s+(?=\S)"), "", command.title)
    return replace(command, title=capital(title)) if title != command.title else command
