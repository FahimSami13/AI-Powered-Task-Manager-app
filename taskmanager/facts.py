"""What people tell about themselves, and their questions about it.

    read("I live in Dhaka", now)     -> tell, about "home"
    read("where do I live", now)     -> recall, about "home"
    to_you("I live in Dhaka")        -> "You live in Dhaka."

Their own words are kept, as a sentence with I or my in it. "about" is the same in both languages, so a new answer
takes the place of the old one, and a question in Bangla finds what was told in English.
"""

import re
from datetime import datetime, timedelta

from . import lang
from .bangla import MONTHS as MONTHS_BN, plain, tidy as tidy_bangla
from .bangla_verbs import KIND_OF
from .lang import t
from .match import score, words as telling_words
from .sense import VERBS, simple
from .understand import Command, capital, tidy
from .when import MONTHS, pull_when, say_date

# ---------------------------------------------------------------- the words for people and things, in both languages

_PEOPLE = """mother=mum|mom|mother|mummy|ammu=মা|আম্মু|আম্মা
father=dad|father|daddy|abbu=বাবা|আব্বু|আব্বা
wife=wife|spouse|missus=বউ|বৌ|স্ত্রী|ওয়াইফ|মিসেস|বেগম
husband=husband|hubby=স্বামী|হাজবেন্ড|হাসবেন্ড|বর
son=son|boy=ছেলে|পুত্র
daughter=daughter|girl=মেয়ে|কন্যা
child=child|children|kids?|baby=বাচ্চা|সন্তান|ছেলেমেয়ে
brother=brother|bro=ভাই|ভাইয়া
sister=sister|sis=বোন|আপু|আপা
grandmother=grandmother|grandma|granny|nani|dadi=দাদি|দাদী|নানি|নানী
grandfather=grandfather|grandpa|granddad|nana|dada=দাদা|নানা
uncle=uncle|mama|chacha=চাচা|মামা|খালু|ফুফা|কাকা
aunt=aunt|auntie|khala|fupu=চাচি|চাচী|খালা|ফুফু|মামি|মামী
cousin=cousin=কাজিন
nephew=nephew=ভাতিজা|ভাগ্নে|ভাগিনা
niece=niece=ভাতিজি|ভাগ্নি
girlfriend=girlfriend|fianc[eé]e=গার্লফ্রেন্ড|প্রেমিকা
boyfriend=boyfriend|fianc[eé]=বয়ফ্রেন্ড|প্রেমিক
friend=friend|buddy|mate=বন্ধু|দোস্ত|ফ্রেন্ড|বান্ধবী
boss=boss|manager|supervisor|commander|commanding officer|chief=বস|ম্যানেজার|কমান্ডার
assistant=assistant|secretary|colleague|batman=সহকর্মী|কলিগ
teacher=teacher|tutor|professor=শিক্ষক|টিচার|স্যার
doctor=doctor|dentist|physician=ডাক্তার|ডেন্টিস্ট
driver=driver=ড্রাইভার
helper=maid|cook|gardener|landlord|landlady|neighbou?r=বুয়া|বাড়িওয়ালা|প্রতিবেশী
cat=cat|kitten=বিড়াল
dog=dog|puppy=কুকুর
pet=pet|parrot|bird|fish|rabbit|cow|goat|horse=পাখি|খরগোশ|গরু|ছাগল|ঘোড়া"""

_THINGS = """birthday=birthday|birth day|date of birth|birth date=জন্মদিন|জন্ম তারিখ|জন্মতারিখ|বার্থডে
anniversary=(?:wedding |marriage )?anniversary=বিবাহবার্ষিকী|বিয়েবার্ষিকী|বিয়ে বার্ষিকী|বিবাহ বার্ষিকী|অ্যানিভার্সারি
age=age=বয়স
home=home|house|home ?town|village|district|address|flat|apartment|place=(?:গ্রামের )?(?:বাসা|বাড়ি)|ঠিকানা|গ্রাম|জেলা|দেশের বাড়ি
job=job|profession|occupation|work|rank=পেশা|র‍্যাঙ্ক|র্যাঙ্ক|পদবি
blood group=blood (?:group|type)=রক্তের গ্রুপ|ব্লাড গ্রুপ
height=height=উচ্চতা
weight=weight=ওজন
hobby=hobby|hobbies=শখ
religion=religion=ধর্ম
phone number=(?:phone|mobile|cell|whatsapp)(?: number)|number=(?:ফোন|মোবাইল) নম্বর|(?:ফোন|মোবাইল) নাম্বার|নাম্বার
email=e-?mail(?: address)?=ইমেইল
car number=(?:car|bike|licen[sc]e|number) (?:number|plate)=গাড়ির নম্বর|গাড়ির নাম্বার
passport number=(?:passport|nid|id|roll|account|personal|service|bank account)(?: card)? (?:number|no)=(?:পাসপোর্ট|এনআইডি|রোল|একাউন্ট|অ্যাকাউন্ট) (?:নম্বর|নাম্বার)
size=(?:shoe|shirt|dress|trouser|ring) size=জুতার সাইজ|শার্টের সাইজ
school=school|college|university=স্কুল|কলেজ|ইউনিভার্সিটি|বিশ্ববিদ্যালয়
office=office|unit|company=অফিস|ইউনিট|কোম্পানি
nickname=nick ?name|pet name=ডাকনাম|ডাক নাম"""


def _table(text):
    rows = [line.split("=") for line in text.split("\n")]
    return [(name, english, plain(bangla)) for name, english, bangla in rows]


_PEOPLE, _THINGS = _table(_PEOPLE), _table(_THINGS)
_WHO, _KE = ("|".join(row[n] for row in _PEOPLE) for n in (1, 2))
_WHAT, _KI = ("|".join(row[n] for row in _THINGS) for n in (1, 2))
_WHO = rf"(?:(?:elder|older|younger|little|big|eldest|youngest|best|first|second|good|close|only|late) )?(?:{_WHO})"
_KE = rf"(?:(?:বড়|ছোট|মেজ|মেজো|সেজ|প্রিয়|একমাত্র) )?(?:{_KE}|{'|'.join(row[1] for row in _PEOPLE)})"
_WHAT = rf"favou?rite \w+(?: \w+)?|{_WHAT}"
_KI = rf"(?:সবচেয়ে )?প্রিয় \S+|{_KI}"


def _same(word, table):
    """One name for the ways to say it: "mum" and "আম্মু" are mother."""
    word = plain(word).casefold()
    if table is _THINGS and (exact := next((name for name, *ways in table if re.fullmatch("|".join(ways), word)), "")):
        return exact  # "car number" is one thing, and not some phone number
    for name, *ways in table:
        for way in ways:
            if m := re.fullmatch(rf"(?P<which>\S+ )?(?:{way})(?:টা|টি)?", word):
                return (m["which"] or "") + name if table is _PEOPLE else name
    return re.sub(r"favou?rite", "favourite", word)


# ---------------------------------------------------------------- what is no fact and no name

_STATES = set("""tired sad bored stressed sick ill exhausted unhappy lonely angry upset sleepy worried scared overwhelmed well happy good great fine excited okay ok hungry thirsty cold hot
busy free ready late early here there back home away out in on off up down done alone alright right wrong sure sorry afraid glad proud lucky lost stuck confused nervous anxious calm sober drunk awake asleep
better worse best bad sad serious kidding joking curious interested broke rich poor fat thin tall short old young new single married engaged divorced retired unemployed pregnant vegetarian vegan
human real online offline outside inside upstairs downstairs abroad nearby far close next last first dead alive safe healthy unwell fit strong weak smart stupid clever crazy mad jealous shy quiet loud
important amazing awesome nice cool perfect beautiful wonderful terrible horrible awful boring funny annoying difficult hard easy interesting useful useless urgent it me you him her them us that this what who
why how when where which nobody someone everyone anyone nothing something everything not no yes and but so or if because very really too just still also only almost about around at by for from of to with without into the a an
is are was were be been am my your his their our i we he she they has have had do does did will would can could should must may might now today tomorrow yesterday tonight later soon again""".split())
_NATIONS = set("""bangladeshi bengali bangali indian pakistani nepali american british canadian australian english french german italian spanish arab turkish chinese japanese korean muslim hindu christian buddhist
sunni shia catholic atheist asian european african""".split())
_NOT_A_JOB = r"(?:bit|little|lot|mess|failure|fool|idiot|loser|good|bad|big|great|nice|huge|small|happy|sad|lucky|busy|bore|burden|genius|joke|robot|person|man|woman|boy|girl|kid|human|few|couple|while|meeting|hurry|rush)\b"
_MOODS = r"(?:not|so|very|too|really|quite|a bit|the same|good|bad|fine|late|broken|broke|dead|gone|lost|missing|done|ready|over|finished|hard|easy|boring|busy|stressful|killing|tough|difficult|important|great|nice|tired|sick|ill|angry|"
_MOODS += r"upset|sad|happy|full|empty|dirty|clean|open|closed|coming|going|here|there|away|back|due|on (?:the way|fire|leave)|in (?:trouble|danger|pain|a mess)|a mess|better|worse)\b.*"
_NOT_A_PLACE = r"(?:fear|hope|peace|pain|danger|trouble|a (?:dream|mess|hurry|meeting|rush)|misery|the (?:moment|past|present|future)|touch|bed|control|time)\b.*"
_NOT_LIKED = r"(?:it|both|neither|either|all|most|some|one|the (?:first|second|last|other)|my|this|that|them|him|her|you|your|the way|how|what|when|when you|nothing|everything|to be|being)\b.*"
_ON_A_DAY = r"\b(?:tomorrow|today|tonight|yesterday|(?:on |next |this )(?:mon|tues|wednes|thurs|fri|satur|sun)day|next (?:week|month)|this (?:week|evening|afternoon)|at \d|\d ?[ap]m|in \d+ (?:minutes?|hours?|days?)|have to|need to|must)\b"
_ONE_OR_MORE = r"(?:an?|one|two|three|four|five|six|seven|\d+|no|only one|only two)"

_KI_Q = r"(?:কী|কি|কত|কবে|কখন|কোথায়|কে|কোনটা|কোনটি|কেমন|কয়টা|কতটা)"
_AMAR_NA = r"(?:কী|কি|কত|কবে|কখন|কোথায়|কে|কেন|কেমন|কোন|কোনো|কয়টা|এটা|ওটা|সেটা|তোমাকে|তোমার|আপনাকে|আপনার|তুমি|আপনি|কিছু|কিছুই|আজ|আজকে|আজকের|কাল|কালকে|আর|মোটেও|একদম|খুব|এখন|জিজ্ঞেস)(?!\S)"
_OBOSTHA = set(plain("""ক্লান্ত ভালো ভাল খারাপ অসুস্থ সুস্থ ব্যস্ত ফ্রি একা দুঃখিত খুশি বিরক্ত চিন্তিত রেডি প্রস্তুত বাসায় অফিসে বাইরে এখানে এখন আজ বিবাহিত অবিবাহিত সিঙ্গেল মানুষ শিক্ষক ছাত্র ছাত্রী ডাক্তার ইঞ্জিনিয়ার উকিল
কৃষক ব্যবসায়ী সৈনিক অফিসার বাংলাদেশি বাংলাদেশী বাঙালি মুসলিম মুসলমান হিন্দু বোকা চালাক গরিব ধনী ক্ষুধার্ত টায়ার্ড বিজি লেট শেষ না হ্যাঁ তো আর খুব অনেক একটু কে কী কি কোথায় যাই খাই করি আছি থাকি পারি চাই জানি বুঝি রাজি সিরিয়াস
নার্ভাস এক্সাইটেড কনফিউজড স্যরি সরি দেরি ভীত রাগ একজন নিজে নিজেই তোমার আপনার busy tired free ready sick ok okay sorry late sad happy single""").split())
_CHOLE = plain(r"(?:হবে|হইবে|লাগবে|দরকার|করব|করবো|যাব|যাবো|দেব|দিব|দিও|দাও|দিন|করো|করুন|করা|কেনা|দেওয়া|যাওয়া|আনা)$")

_TELL_LEAD = re.compile(r"^(?:(?:and|also|oh|i (?:already |just )?(?:told|said|tell)(?: to)? you(?: that)?|i said(?: that)?|no|nope|listen|look|remember(?: that)?|please remember(?: that)?|keep in mind(?: that)?|note(?: that)?|"
                        r"(?:you should |please |do you )?know(?: that)?|for your information|let me (?:tell you|introduce myself)(?: something)?(?: that)?|do not forget(?: that)?|just so you know|as you know|learn(?: that)?)[\s,.:]+)+", re.I)
_BOLI = re.compile(plain(r"^(?:(?:হ্যালো|হাই|হেই|ওহে|শোনো|শুনো|আরে|না|আমি (?:তোমাকে |আপনাকে )?(?:বললাম|বলেছি|বলছি)(?: তো)?|মনে (?:রেখো|রাখো|রাখুন|রাখবে|রেখ|রাখবেন)(?: যে)?|জেনে (?:রেখো|রাখো)|এখন|আসলে|আর)[\s,.]+)+"))


def _whole(pattern, text):
    return re.fullmatch(pattern, text, re.I)


def _puro(pattern, text):
    return re.fullmatch(plain(pattern), text, re.I)


def _clean(text):
    """The sentence without what comes before the point: "hello", "I told you", "remember that"."""
    if lang.of(text) == "bn":
        text = tidy_bangla(text)
        return _BOLI.sub("", text), bool(re.match(plain(r"^.*?মনে (?:রেখো|রাখো|রাখুন|রাখবে|রেখ|রাখবেন)"), text))
    text = re.sub(r"\bi (have |just )?parked it\b", r"I \1parked my car", simple(tidy(text)), flags=re.I)
    asked = re.match(r"^(?:please )?(?:remember|keep in mind|note|know|learn|do not forget)\b", text, re.I)
    while (shorter := simple(_TELL_LEAD.sub("", text))) != text and shorter:
        text = shorter
    return text, bool(asked)


# ---------------------------------------------------------------- names

def _a_name(words, most=6):
    parts = words.split()
    return 0 < len(parts) <= most and all(re.fullmatch(r"[^\W\d_][\w.'’\u0980-\u09ff-]*", p) for p in parts) and not {p.lower().strip(".") for p in parts} & _STATES


def _sounds_like_a_word(word):
    word = word.lower()
    return word in _STATES or word in _NATIONS or word in VERBS or re.search(r"(?:ing|ed|ful|less|ous|able|ible|ly|y|ish|ment|tion|ness|er)$", word) is not None


def _some_names(words):
    """"Rafi, Sami and Mim", or "" when these are no names."""
    parts = re.split(plain(r"\s*,\s*(?:and |আর |এবং )?|\s+(?:and|আর|এবং|ও)\s+"), words.strip())
    return re.sub(r"[^\W\d_][^\s,]*", lambda m: m[0] if m[0].lower() == "and" else _names(m[0]), words) if all(_a_name(p, 3) for p in parts) else ""


def _names(words):
    return " ".join(w if lang.of(w) == "bn" else capital(w) for w in words.split())


_TITLES = r"sir|madam|ma'?am|miss|mister|boss|chief|bhai|স্যার|ম্যাডাম|বস|ভাই|ভাইয়া|আপা|আপু"


def keep_name(store, name):
    """Someone called Fahim who says "call me sir" is still Fahim."""
    known, title = store.get("call_me"), _puro(_TITLES, plain(name))
    if not title:
        store.set("real_name", "")
    elif known and not _puro(_TITLES, plain(known)):
        store.set("real_name", known)
    store.set("call_me", name)


def name_told(store):
    """What we say when they ask for their name."""
    called, real = store.get("call_me"), store.get("real_name")
    return t("Your name is {name}.", name=real) + " " + t("I call you {name}.", name=called) if real else t("Your name is {name}.", name=called)


def _my_name(said, bangla):
    """Command for "my name is Fahim", or None."""
    if bangla:
        if m := _puro(r"আমার (?:পুরো |ভালো |আসল )?(?:নাম|নামটা)(?: (?:হলো|হল|হচ্ছে|হইলো))?,? (?P<n>.+)", said) or _puro(
                r"(?:সবাই |তুমি |আপনি )?আমাকে (?:তুমি |আপনি |সবাই )?(?P<n>\S+(?: \S+)??)(?: (?:বলে|নামে|নাম ধরে))? (?:ডাকো|ডেকো|ডাকবে|ডাকবেন|ডাকুন|ডাকিও|ডাকে|ডাকতে পারো)", said):
            name = m["n"]
            if _a_name(name) and not _puro(rf"{_KI_Q}|বলো|বলুন|জানো|জানো কি|(?:কি )?মনে (?:আছে|রেখো|রাখো)|কি জানো", name) and not re.search(plain(rf"{_KI_Q}|জিজ্ঞেস|বলো|মনে|{_CHOLE}"), name):
                return Command("call_me", _names(name))
        if m := _puro(r"(?P<n>\S+(?: \S+)?) আমার নাম", said):
            return Command("call_me", _names(m["n"])) if _a_name(m["n"]) and not _puro(_KI_Q, m["n"]) else None
        m = _puro(r"আমি (?:হলাম |হচ্ছি )?(?P<n>\S+(?: \S+){0,2})(?: বলছি)?", said)
        if m and _a_name(m["n"]) and not set(m["n"].lower().split()) & _OBOSTHA and not any(KIND_OF.get(w) for w in m["n"].split()):
            if m["n"].isascii() and m["n"].istitle():
                return Command("call_me", m["n"])
            if len(m["n"].split()) == 1 and not re.search(plain(r"(?:ে|তে|য়|ি|ই|ছি|লাম|ব|বো|না)$"), m["n"]):
                return Command("is_name", _names(m["n"]))
        return None
    found = (_whole(r"(?:my (?:full |real |own |good )?name(?:'?s| is)|(?:(?:you can|you may|you should|just|please|everyone|everybody|people|they|friends|my friends|all) )*calls? me|i am (?:called|known as)|"
                    r"(?:change|set|make) my name(?: to)?)(?: is| to| as)? (?P<n>.+)", said) or _whole(r"(?P<n>.+) is my name", said))
    if found and _a_name(found["n"]) and pull_when(found["n"], datetime.now())[1:3] == (None, None):
        return Command("call_me", _names(found["n"]))
    found = _whole(r"(?:i am|this is|it is)(?: called)? (?P<n>\S+(?: \S+){0,3}?)(?: here| speaking)?", said)
    if found and _a_name(found["n"], 4) and not any(w.lower() in _NATIONS for w in found["n"].split()):
        name = found["n"]
        if all(w[0].isupper() for w in name.split()) and name.lower() not in ("home", "back"):
            return Command("call_me", name)
        if said.lower().startswith("i am") and len(name.split()) == 1 and len(name) > 2 and not _sounds_like_a_word(name):
            return Command("is_name", capital(name))
    return None




# ---------------------------------------------------------------- facts

def _tell(about, words):
    return Command("tell", words, means=about)


def _day_in_words(words, now):
    """"tomorrow" says nothing next month, so a birthday gets its date."""
    found = pull_when(words, now)
    if not found.day:
        return words, None
    if re.search(plain(r"\b(?:tomorrow|today|yesterday|day|week|month)\b|আজ|কাল|পরশু|সোম|মঙ্গল|বুধ|বৃহস্পতি|শুক্র|শনি|রবি"), words, re.I):
        with lang.talking(lang.of(words)):
            words = say_date(found.day)
    return words, found.day


def _english(said, asked, now):
    me = re.sub(r"\bi\b", "I", said)
    dated = re.search(_ON_A_DAY, said, re.I)
    # my wife's name is Rina, my wife is called Rina, my wife is Rina
    m = _whole(rf"my (?P<w>{_WHO})(?:'?s'?)? (?:full |nick)?name(?:'s| is| was) (?P<n>.+)|my (?P<w2>{_WHO}) is (?:called|named) (?P<n2>.+)|my (?P<w3>{_WHO}) is (?P<n3>(?-i:[A-Z])\S*(?: (?-i:[A-Z])\S*)*)", said)
    if m:
        who, name = m["w"] or m["w2"] or m["w3"], m["n"] or m["n2"] or m["n3"]
        if _a_name(name) and not any(w.lower() in _NATIONS for w in name.split()):
            return _tell("name of " + _same(who, _PEOPLE), f"my {who.lower()}'s name is {_names(name)}")
    # my sons' names are Rafi and Sami, my sons are Rafi and Sami, I have two sons, Rafi and Sami
    m = _whole(rf"my (?P<w>{_WHO})(?P<s>s?)'?s? names(?: are)? (?P<n>.+)|my (?P<w2>{_WHO})(?P<s2>s?) are (?:(?:called|named) (?P<n2>.+)|(?P<n3>(?-i:[A-Z]).+))", said)
    if m and (names := _some_names(m["n"] or m["n2"] or m["n3"])):
        who, s = m["w"] or m["w2"], m["s"] or m["s2"]
        return _tell("name of " + _same(who, _PEOPLE), f"my {_whose(who.lower() + (s or ''))} names are {names}")
    m = _whole(rf"(?P<have>i have (?:got )?{_ONE_OR_MORE}) (?P<w>{_WHO})(?P<s>s?)(?:,|:| and (?:his|her|their) names? (?:is|are)) (?P<n>.+)", said)
    if m and (names := _some_names(m["n"])):
        return _tell("have " + _core(m["w"]), re.sub(r"\bi\b", "I", f"{m['have']} {m['w']}{m['s']} named {names}"))
    # my birthday is 5 March, my wife's birthday is on 5 March, my favourite colour is blue
    m = _whole(rf"my (?:(?P<w>{_WHO})'?s'? )?(?P<a>{_WHAT})(?P<is>(?:'s| is| are| was)(?: on| called)?|(?= in )) ?(?P<v>.+)", said)
    if m and not _whole(_MOODS, m["v"]):
        about = " ".join(filter(None, (m["w"] and _same(m["w"], _PEOPLE), _same(m["a"], _THINGS))))
        if about.endswith(("birthday", "anniversary")):
            value, day = _day_in_words(m["v"], now)
            return _tell(about, f"my {m['w'] + chr(39) + 's ' if m['w'] else ''}{m['a']} is {value}") if day else None
        if not dated and not re.search(r"\b(?:is|are|was|were|please|should|will)\b", m["v"], re.I):
            return _tell(about, me)
    if m := _whole(r"i (?:usually|normally|generally|typically|mostly) (?P<x>\S+ .+)", said):
        return _tell("habit " + _core(m["x"].split(" at ")[0]), me)
    if dated:
        return None
    m = _whole(rf"my (?P<w>{_WHO}) (?:is (?P<job>an? (?!{_NOT_A_JOB}).+)|is (?P<age>\d+(?: years? old| months? old)?)|(?P<home>(?:lives|stays) (?:in|at|on|near|with) (?!{_NOT_A_PLACE}).+)|"
               rf"(?P<work>works? (?:in|at|for|as|with) .+|studies .+)|(?P<like>(?:really )?(?:likes|loves|hates|enjoys|does not like) (?!{_NOT_LIKED}|me).+))", said)
    if m:
        what = next(k for k in ("job", "age", "home", "work", "like") if m[k])
        return _tell(f"{_same(m['w'], _PEOPLE)} {'job' if what == 'work' else what}" + (f" {_core(m[what])}" if what == "like" else ""), me)
    for about, pattern in _ABOUT_ME:
        if m := _whole(pattern, said):
            return _tell(about + (f" {_core(m['x'])}" if "x" in m.groupdict() and m["x"] else ""), me)
    if asked and _whole(r"(?:i|we|my|our|the|he|she|it)\b.*", said) and len(said.split()) >= 4 and not re.search(r"\b(?:is|are|was|were|has|have|had)\b", said):
        return _tell("note " + _core(said), me)
    if asked and re.search(r"\b(?:is|are|was|were|has|have|had|likes?|loves?|hates?|lives?|works?|wants?|needs?|keeps?|kept|put|left|parked|costs?|starts?|ends?|opens?|closes?|means)\b", said, re.I) and not re.match(r"to\b", said, re.I):
        return _tell("note " + _core(re.split(r"\b(?:is|are|was|were|has|have|had|costs?|starts?|ends?|opens?|closes?|in|on|at|under)\b", said, maxsplit=1, flags=re.I)[0]), me)
    return None


_REALLY = r"(?:(?:really|also|always|absolutely|do|still|just|usually|often|mostly|sometimes|never|now|currently|originally|actually) )*"
_ABOUT_ME = [
    ("home", rf"i {_REALLY}(?:live|stay|reside|am {_REALLY}(?:living|staying|based|posted)) (?:in|at|on|near|with|by|outside|next to|close to) (?!{_NOT_A_PLACE}).+"),
    ("from", rf"i {_REALLY}(?:am|come|belong|am {_REALLY}) ?(?:from|to) (?!{_NOT_A_PLACE}).+"),
    ("born", r"i was born .+"),
    ("workplace", rf"i {_REALLY}(?:work|serve|am working|am serving) (?:in|at|for|with|from) (?!{_NOT_A_PLACE}|it\b|an? ).+"),
    ("job", rf"i {_REALLY}(?:work|serve|am working|am serving) (?:in|at|for|as|with|from) (?!{_NOT_A_PLACE}|it\b).+|i am an? (?!{_NOT_A_JOB}).+"),
    ("study", rf"i {_REALLY}(?:study|am studying|read in|am reading in) .+"),
    ("age", r"i am (?:now |only |about |almost )?\d{1,3}(?: years? old| years?)?|i (?:just )?turned \d{1,3}"),
    ("married", r"i am (?:happily |newly |not )?(?:married|single|engaged|divorced|unmarried)(?: (?:to|with|since|for) .+)?"),
    ("nation", rf"i am (?:an? )?(?:{'|'.join(_NATIONS)})"),
    ("food", r"i am (?:a )?(?:vegetarian|vegan|diabetic|left[- ]handed)"),
    ("allergic", r"i am allergic to .+|i have (?:an )?allerg(?:y|ies) (?:to|with) .+"),
    ("like", rf"i {_REALLY}(?:like|love|enjoy|adore|prefer) (?!{_NOT_LIKED})(?P<x>.+)|i am {_REALLY}(?:a )?(?:big |huge |great )?(?:fan of|fond of|into) (?!{_NOT_LIKED}).+"),
    ("dislike", rf"i {_REALLY}(?:do not {_REALLY}(?:like|enjoy|eat|drink|smoke)|hate|dislike|can not stand) (?!{_NOT_LIKED})(?P<x>.+)|i do not (?:smoke|drink)"),
    ("speak", r"i (?:can )?speak (?!to|with|louder|slowly|up).+"),
    ("play", rf"i {_REALLY}play (?!with|it).+"),
    ("have", rf"i have (?:got )?{_ONE_OR_MORE} (?:\w+ )??(?P<x>{_WHO}|cars?|bikes?|siblings?)s?(?: (?:named|called|who|and|aged|of|in|with) .+)?"),
    ("note", r"i (?:have |just |already )*(?:put|kept|keep|hid|stored|left|lent) (?:my |the |our )(?P<x>.+?) (?:in|on|at|under|behind|inside|beside|near|with|to|next to|above|below|by) .+"),
    ("note", r"(?P<x>(?:my |our )?\w+(?: \w+)?) (?:owes|borrowed|has borrowed) (?:me |from me )?.*\b(?:taka|tk|money|dollars?|rupees|\d+)\b.*|i (?:owe|lent|have lent|borrowed) (?!my |the |our ).*\b(?:taka|tk|money|dollars?|rupees|\d+)\b.*"),
    ("note car", r"i (?:have |just )*parked(?: (?:my|the|our) \w+| it)? (?:in|on|at|under|behind|inside|beside|near|next to|by|outside) .+"),
]


def _core(words):
    """What it is about, without the small words, so that the same thing said another way takes its place."""
    return " ".join(telling_words(words)[:3])


_COUNT_BN = r"(?:একটা|একটি|একজন|এক|দুই|দুইটা|দুটো|দুটি|দুইজন|তিন|তিনটা|তিনটি|তিনজন|চার|চারটা|চারজন|পাঁচ|পাঁচটা|পাঁচজন|[০-৯\d]+ ?(?:টা|টি|জন)?)"


def _of(word, many=False):
    """বউ -> বউয়ের, মা -> মায়ের, বস -> বসের, ছেলে -> ছেলেদের"""
    if many:
        return word + plain("দের")
    if word.isascii():
        return word + "ের"
    if re.search(plain("(?:মা|ভাই|বউ|বৌ)$"), word):
        return word + plain("য়ের")
    return word + ("র" if re.search(plain("[ািীুূেোৌ]$"), word) else plain("য়ের") if re.search("[অ-ঔ]$", word) else "ের")


_ER = r"(?:-?(?:য়ের|ের|র)| ?-?এর| er| r)"


_KHUB = r"(?:(?:খুব|অনেক|সবচেয়ে|বেশি|একটু|অনেক বেশি) )*"


def _bangla(said, asked, now):
    m = _puro(rf"আমার (?P<w>{_KE}?)(?:{_ER}|(?P<s>ে?দের))? নাম(?:টা)?(?: (?:হলো|হল|হচ্ছে))?,? (?P<n>.+)|আমার (?P<w2>{_KE}) (?:হলো|হল|হচ্ছে) (?P<n2>.+)", said)
    if m:
        who, name = m["w"] or m["w2"], m["n"] or m["n2"]
        if _a_name(name, 5) and not re.search(plain(rf"(?<!\S)(?:{_KI_Q}|বলো|জানো|মনে|জিজ্ঞেস|{_CHOLE})"), name):
            return _tell("name of " + _same(who, _PEOPLE), plain(f"আমার {_of(who, m["s"])} নাম {_names(name)}"))
    # আমার দুই ছেলে, রাফি আর সামি
    m = _puro(rf"আমার (?P<n>{_COUNT_BN}) (?P<w>{_KE}),? (?:(?:তাদের|ওদের) )?(?:নাম )?(?P<x>\S+(?:, \S+)* (?:আর|এবং|ও) \S+)", said)
    if m and _some_names(m["x"]) and not re.search(plain(rf"(?:য়|তে|ে|ছে|েন)$|{_CHOLE}"), m["x"]):
        return _tell("have " + _core(m["w"]), said)
    m = _puro(rf"আমার (?:(?P<w>{_KE}?){_ER} )?(?P<a>{_KI})(?:টা|টি)?(?: (?:হলো|হল|হচ্ছে|এখন))?,? (?P<v>.+)", said)
    if m and not re.search(plain(rf"(?<!\S)(?:{_KI_Q}|বলো|জানো|মনে|জিজ্ঞেস|পরিষ্কার|যাচ্ছি|{_CHOLE})"), m["v"]) and len(m["v"].split()) <= 7:
        about = " ".join(filter(None, (m["w"] and _same(m["w"], _PEOPLE), _same(m["a"], _THINGS))))
        if about.endswith(("birthday", "anniversary")):
            value, day = _day_in_words(m["v"], now)
            return _tell(about, plain(f"আমার {_of(m['w']) + ' ' if m['w'] else ''}{m['a']} {value}")) if day else None
        if not re.search(plain(r"(?<!\S)(?:আজ|কাল|পরশু|আজকে|কালকে|ভালো|খারাপ|শেষ|অনেক)(?!\S)"), m["v"]):
            return _tell(about, said)
    if pull_when(said, now).day or re.search(plain(rf"(?<!\S)(?:{_KI_Q}|না কি)(?!\S)"), said) or re.search(_CHOLE, said):
        return None
    m = _puro(rf"আমার (?P<w>{_KE}) (?:(?P<home>\S+(?: \S+){{0,3}}? (?:থাকে|থাকেন))|(?P<job>(?:একজন|একটা) .+|(?:\S+ ){{1,3}}(?:কাজ|চাকরি|জব|ব্যবসা) (?:করে|করেন))|"
              rf"(?P<study>(?:\S+ ){{1,4}}(?:পড়ে|পড়েন|পরে|পড়াশোনা করে))|(?P<like>(?P<x>.+?) {_KHUB}(?:পছন্দ করে|পছন্দ করেন|ভালোবাসে|ভালোবাসেন)))", said)
    if m and not _puro(r"(?:ভালো|বাসায়|একা|ব্যস্ত|আমাকে|তোমাকে)(?: .*)?", m["home"] or m["x"] or ""):
        what = next(k for k in ("home", "job", "study", "like") if m[k])
        return _tell(f"{_same(m['w'], _PEOPLE)} {what}" + (f" {_core(m['x'])}" if m["x"] else ""), re.sub(plain("পরে$"), plain("পড়ে"), said) if what == "study" else said)
    m = _puro(r"আমি (?:এখন |বর্তমানে |আপাতত )?(?P<p>\S+(?: \S+){0,4}?) (?:থাকি|থাকতেছি|বসবাস করি|বাস করি)|আমি থাকি (?P<p2>.+)", said)
    if m and not _puro(r"(?:ভালো|ভাল|ব্যস্ত|চুপ|বাসায়|ঘরে|বাইরে|সবসময়|খারাপ|একা একা|খুশি|অপেক্ষায়)(?: .*)?", m["p"] or m["p2"]):
        return _tell("home", plain(f"আমি {m['p'] or m['p2']} থাকি"))
    for about, pattern in _AMAR_KOTHA:
        if m := _puro(pattern, said):
            return _tell(about + (f" {_core(m['x'])}" if "x" in m.groupdict() and m["x"] else ""), said)
    if asked and len(said.split()) >= 3:
        return _tell("note " + _core(" ".join(said.split()[:2])), said)
    return None


_AMAR_KOTHA = [
    ("from", r"আমি (?P<p>\S+) থেকে (?:এসেছি|আসছি)|আমার দেশের বাড়ি .+"),
    ("job", r"আমি (?:একজন|একটা) (?!মানুষ|বোকা|ভালো|খারাপ|কাজ).+|আমি .+ (?:চাকরি|জব|ব্যবসা|শিক্ষকতা) করি|আমি (?:একটা |একটি )?\S*(?:ে|তে|য়|[a-z]te|[a-z]e|[a-z]y) কাজ করি|আমি (?:চাকরি|ব্যবসা|শিক্ষকতা) করি"),
    ("study", r"আমি .+ (?:পড়ি|পড়াশোনা করি|পড়ালেখা করি|লেখাপড়া করি)"),
    ("married", r"আমি (?:বিবাহিত|অবিবাহিত|সিঙ্গেল|বিয়ে করেছি|বিয়ে করিনি)"),
    ("nation", r"আমি (?:বাংলাদেশি|বাংলাদেশী|বাঙালি|মুসলিম|মুসলমান|হিন্দু|বৌদ্ধ|খ্রিস্টান)"),
    ("dislike", rf"আমি (?!{_AMAR_NA})(?P<x>.+?) {_KHUB}(?:পছন্দ করি না|অপছন্দ করি|ঘৃণা করি|ভালোবাসি না|খাই না)|আমার (?!{_AMAR_NA}).+? {_KHUB}(?:ভালো লাগে না|ভাল লাগে না|পছন্দ না|অপছন্দ)"),
    ("like", rf"আমি (?!{_AMAR_NA})(?P<x>.+?) {_KHUB}(?:পছন্দ করি|ভালোবাসি|ভালবাসি)|আমার (?!{_AMAR_NA}).+? {_KHUB}(?:ভালো লাগে|ভাল লাগে|পছন্দ|প্রিয়)"),
    ("allergic", r"আমার .+ (?:এলার্জি|অ্যালার্জি)(?: আছে)?"),
    ("have", rf"আমার {_COUNT_BN} (?:\S+ )?(?P<x>{_KE}|গাড়ি|বাইক)(?: আছে)?"),
    ("note", r"(?:আমি )?(?P<x>\S+(?: \S+)??) (?:কাছে |আমি |আমার |থেকে )*(?:[০-৯\d]+|\S+) ?(?:হাজার |লাখ |শ |শো )?টাকা (?:পাই|পায়|পান|ধার নিয়েছি|ধার নিয়েছে|ধার দিয়েছি|ধার আছে|পাওনা)(?: আছি| আছে)?"),
    ("note", r"(?:আমি )?(?:আমার )?(?P<x>\S+(?: \S+){0,2}?) \S+(?:ে|তে|য়|র)(?: (?:উপরে|উপর|নিচে|ভিতরে|ভেতরে|মধ্যে|পাশে|পেছনে|কাছে))? (?:রেখেছি|রাখছি|রেখে এসেছি|লুকিয়ে রেখেছি)"),
]


# ---------------------------------------------------------------- questions about it

def _ask(about, question, answer, only_known=False):
    """answer has a place for the word they will say if we do not know it yet."""
    return Command("recall", question, means=about, missing=(answer,), on=not only_known)


_MY_NAME = r"(?:what is |tell me |say |do you (?:know|remember) |you (?:know|remember) |what was )?(?:what )?my name(?: is)?|who (?:am i|i am)|you (?:forgot|(?:do|did) not (?:know|remember|say)|never (?:say|remember)) (?:my name|me|who i am)|what do you call me|do you (?:know|remember) (?:me|who i am)|what should you call me"
_ASKED = [
    ("home", r"where (?:do i|am i|i) (?:currently )?(?:live|stay|living|staying)(?: now)?|where is my (?:home|house|place)|what is my address", "I live in {}"),
    ("from", r"where (?:am i|do i|i am) (?:come )?from", "I am from {}"),
    ("born", r"(?:where|when|what year) was i born", "I was born in {}"),
    ("job", r"what (?:is my (?:job|work|profession|occupation)|do i do for (?:a |my )?(?:living|work))|what kind of work do i do", "I am {}"),
    ("workplace", r"where (?:do i|am i|i) work(?:ing)?", "I work at {}"),
    ("study", r"wh(?:at|ere) (?:do i|am i|i) study(?:ing)?", "I study {}"),
    ("age", r"how old (?:am i|i am)|what is my age", "I am {}"),
    ("like", r"what (?:things |stuff )?(?:do i|i) (?:really |also )?(?:like|love|enjoy|prefer)(?: to (?:do|eat|drink|play|watch|read))?|what are my (?:hobbies|likes)|what is my hobby", "I like {}"),
    ("dislike", r"what (?:do i not|do not i|i do not) (?:like|enjoy|eat|drink)|what (?:do i|i) (?:hate|dislike)", "I do not like {}"),
    ("allergic", r"what (?:am i|i am) allergic to|do i have (?:any |an )?allerg(?:y|ies)", "I am allergic to {}"),
]
_ASKED_ONLY_KNOWN = [("job", r"what (?:do i|i) do|what am i|what my (?:job|work|profession) is|(?:do you know )?what i do"), ("married", r"am i (?:married|single|engaged)")]


def _whose(who):
    return who + ("'" if who.endswith("s") else "'s")


def _all_about(text):
    """"What did I tell you about my wife?" asks for everything we know."""
    if lang.of(text) == "bn":
        m = _puro(rf"(?:আচ্ছা |তুমি |আপনি )*আমার (?P<w>{_KE}){_ER}? (?:সম্পর্কে|ব্যাপারে|বিষয়ে|কথা) (?:(?:তুমি|আপনি|আমি|তোমাকে|আপনাকে|তোমার|আপনার|কিছু|{_KI_Q}|কি) )*"
                  r"(?:জানো|জানেন|বলো|বলুন|বলেছি|বলেছিলাম|বলছিলাম|মনে (?:আছে|রেখেছো|রেখেছেন))(?: কি| তো)?", text.strip(" ?।!"))
        return m and Command("recall", plain(f"আমার {_of(m['w'])} নাম কী"), means="all " + _same(m["w"], _PEOPLE), missing=(plain(f"আমার {_of(m['w'])} নাম {{}}"),), on=True)
    m = _whole(rf"(?:(?:please|can you|could you|so|and) )*(?:(?:do you )?(?:remember|know)|(?:tell me |say )?(?:what|anything|something|everything|all)?(?: that)?(?: (?:do|did|have|can|could))?(?: (?:you|i))?(?: (?:already|still))?"
               rf" ?(?:know|remember|tell you|told you|said|say|tell me|tell))(?: (?:anything|something|everything|all|more))?(?: to you| you)? about my (?P<w>{_WHO})(?P<s>s?)", simple(tidy(text)))
    if not m:
        return None
    who, s = m["w"].lower(), "s" if m["s"] else ""
    return Command("recall", f"what are my {_whose(who + s)} names" if s else f"what is my {who}'s name", means="all " + _same(who, _PEOPLE),
                   missing=(f"my {_whose(who + s)} names are {{}}" if s else f"my {who}'s name is {{}}",), on=True)


def _english_question(said):
    said = re.sub(r"^(?:do you (?:know|remember)|you (?:know|remember)|tell me|say|remind me|can you tell me|what about)\s+(?=wh|how|my\b|if\b)", "", said, flags=re.I)
    if _whole(_MY_NAME, said):
        return Command("my_name")
    low = re.sub(r"\bi\b", "I", said)
    for about, pattern, answer in _ASKED:
        if _whole(pattern, said):
            return _ask(about, low, answer)
    for about, pattern in _ASKED_ONLY_KNOWN:
        if _whole(pattern, said):
            return _ask(about, low, "", True)
    if m := _whole(rf"(?:what|who)(?: is| was)? (?:the name of my (?P<w>{_WHO})|my (?P<w2>{_WHO})(?:'?s'?)?(?: name)?(?: is| called)?)|my (?P<w3>{_WHO})'?s'? name(?: is)?|do you know my (?P<w4>{_WHO})(?:'?s'? name)?", said):
        who = next(filter(None, m.groups()))
        return _ask("name of " + _same(who, _PEOPLE), f"what is my {who}'s name", f"my {who.lower()}'s name is {{}}")
    if m := _whole(rf"(?:what|who) (?:are|were) (?:the names of )?my (?P<w>{_WHO})(?P<s>s?)'?s?(?: names?| called| named)?|(?:what )?my (?P<w2>{_WHO})(?P<s2>s?)'?s? names(?: are)?", said):
        who = _whose((m["w"] or m["w2"]).lower() + (m["s"] or m["s2"] or ""))
        return _ask("name of " + _same(m["w"] or m["w2"], _PEOPLE), f"what are my {who} names", f"my {who} names are {{}}")
    if m := _whole(rf"(?P<q>what|when|where|which|how much|how old|who)?(?: is| are| was)? ?my (?:(?P<w>{_WHO})'?s'? )?(?P<a>{_WHAT})(?: is| on)?", said):
        about = " ".join(filter(None, (m["w"] and _same(m["w"], _PEOPLE), _same(m["a"], _THINGS))))
        mine = f"my {m['w'] + chr(39) + 's ' if m['w'] else ''}{m['a']}"
        first = m["q"] or ("when" if about.endswith(("birthday", "anniversary")) else "what")
        return _ask(about, f"{first} is {mine}", mine + " is {}")
    if m := _whole(rf"where does my (?P<w>{_WHO}) (?P<v>live|stay|work)", said):
        return _ask(f"{_same(m['w'], _PEOPLE)} {'job' if m['v'] == 'work' else 'home'}", said, f"my {m['w']} {m['v']}s in {{}}")
    if m := _whole(rf"what does my (?P<w>{_WHO}) do(?: for (?:a )?(?:living|work))?|what is my (?P<w2>{_WHO})'?s'? job", said):
        return _ask(f"{_same(m['w'] or m['w2'], _PEOPLE)} job", said, f"my {m['w'] or m['w2']} is {{}}")
    if m := _whole(r"(?:which|what) (?P<a>\w+) do i (?:like|love|support|prefer)(?: most| best| the most| the best)?", said):
        return _ask(f"favourite {m['a']}", low, "", True)
    if m := _whole(rf"how old is my (?P<w>{_WHO})", said):
        return _ask(f"{_same(m['w'], _PEOPLE)} age", said, f"my {m['w']} is {{}}")
    if m := _whole(rf"how many (?P<x>{_WHO}|cars?|bikes?|siblings?)s? (?:do i have|have i got|i have)", said):
        return _ask("have " + _core(m["x"]), low, f"I have {{}} {m['x'].lower()}")
    if m := _whole(r"do i (?:\w+ )?(?:like|love|enjoy|eat|drink|hate) (?P<x>.+)", said):
        return _ask("likes " + m["x"], low, "", True)
    if _whole(r"(?:what|who|whom|where|when|which|whose|how)\b.+", said) or _whole(r"do (?:i|you)\b.+", said):
        return _ask("", low, "", True)
    return None


_AMAR_PROSHNO = [
    ("home", r"আমি (?:এখন )?কোথায় (?:থাকি|বাস করি)|আমার (?:বাসা|বাড়ি|ঠিকানা) (?:কোথায়|কী|কি)"),
    ("job", r"আমি (?:কী|কি) (?:কাজ |চাকরি |জব )?করি|আমি কোথায় (?:কাজ|চাকরি|জব) করি|আমার পেশা (?:কী|কি)|আমি (?:কী|কি) কাজ করি"),
    ("study", r"আমি (?:কী|কি|কোথায়|কীসে|কিসে) (?:পড়ি|পড়াশোনা করি)"),
    ("dislike", r"আমি (?:কী|কি)(?: (?:কী|কি))?(?: খেতে| করতে)? (?:পছন্দ করি না|অপছন্দ করি|ভালোবাসি না)|আমার (?:কী|কি)(?: (?:কী|কি))? (?:ভালো লাগে না|পছন্দ না)"),
    ("like", r"আমি (?:কী|কি)(?: (?:কী|কি))?(?: খেতে| করতে| দেখতে)? (?:পছন্দ করি|ভালোবাসি|ভালবাসি)|আমার (?:কী|কি)(?: (?:কী|কি))?(?: খেতে| করতে| দেখতে)? (?:ভালো লাগে|ভাল লাগে|পছন্দ|প্রিয়)"),
    ("allergic", r"আমার (?:কীসে|কিসে) (?:এলার্জি|অ্যালার্জি)(?: আছে)?"),
]


def _bangla_question(said):
    core = re.sub(plain(r"^(?:(?:আচ্ছা|তাহলে|বলো তো|বলোতো|তুমি কি|তুমি কী|আপনি কি|আপনি কী|তুমি|আপনি)[\s,]+)+"), "", said)
    core = re.sub(plain(r"(?: কি| কী)?(?:\s+(?:জানো|জানেন|মনে আছে|মনে রেখেছো?|বলো|বলুন|বলো তো|বলতে পারো|বলতে পারবে|বলতে পারবেন|তোমার মনে আছে)(?: তো| কি| না)?)+$"), "", core).strip()
    tail = core != said
    if _puro(r"(?:কি |কী )?আমাকে (?:চেনো|চিনো|চেনেন|চিনতে (?:পারো|পারছো|পেরেছো|পারেন))(?: কি| তো)?|আমাকে", core) and tail | (core != plain("আমাকে")):
        return Command("my_name")
    if m := _puro(rf"আমার (?P<w>{_KE}) (?P<q>(?:এখন )?(?:কোথায়|কী|কি|কীসে|কিসে|কোন ক্লাসে|কোন স্কুলে)) (?P<v>থাকে|থাকেন|করে|করেন|পড়ে|পড়েন|পরে|(?:কাজ|চাকরি) (?:করে|করেন))", core):
        what = "home" if m["v"].startswith(plain("থাকে")) else "study" if re.match(plain("পড়ে|পরে"), m["v"]) else "job"
        return _ask(f"{_same(m['w'], _PEOPLE)} {what}", core, plain(f"আমার {m['w']} {{}} {m['v']}") if what != "job" else plain(f"আমার {m['w']} {{}}"))
    if _puro(r"আমার নাম(?:টা)?(?: (?:কী|কি))?(?: ছিল)?|আমি কে", core) and (tail or core != plain("আমার নাম")):
        return Command("my_name")
    whole = core if re.search(plain(rf"(?<!\S){_KI_Q}(?!\S)"), core) else plain(core + " কী")

    def answer():
        return re.sub(plain(rf"(?<!\S){_KI_Q}(?: (?:কী|কি))?(?!\S)"), "{}", whole, count=1)

    for about, pattern in _AMAR_PROSHNO:
        if _puro(pattern, core):
            return _ask(about, whole, answer())
    if m := _puro(rf"আমার (?P<w>{_KE}?)(?:{_ER}|(?P<s>ে?দের))? নাম(?:টা)?(?: (?:কী|কি|কে))?|আমার (?P<w2>{_KE}) কে", core):
        who = m["w"] or m["w2"]
        if who and (tail or whole == core):
            return _ask("name of " + _same(who, _PEOPLE), plain(f"আমার {_of(who, m["s"])} নাম কী"), plain(f"আমার {_of(who, m["s"])} নাম {{}}"))
    if m := _puro(rf"আমার (?:(?P<w>{_KE}?){_ER} )?(?P<a>{_KI})(?:টা|টি)?(?: {_KI_Q})?", core):
        if tail or whole == core:
            return _ask(" ".join(filter(None, (m["w"] and _same(m["w"], _PEOPLE), _same(m["a"], _THINGS)))), whole, answer())
    if m := _puro(rf"আমার (?:কয়টা|কয়জন|কতজন|কতগুলো|কয়টি) (?P<x>{_KE}|গাড়ি|বাইক)(?: আছে)?", core):
        return _ask("have " + _core(m["x"]), core, "", True)
    if re.search(plain(rf"(?<!\S)(?:{_KI_Q}|কোন)(?!\S)"), core):
        return _ask("", core, "", True)
    return None


# ---------------------------------------------------------------- the way in

def _with_its_date(text, now):
    """"Today is my birthday" is "my birthday is December 28"."""
    days = {"today": 0, "tomorrow": 1, "yesterday": -1, "আজ": 0, "আজকে": 0, "আগামীকাল": 1, "গতকাল": -1}
    said = text.strip(" .!।")
    which = r"(?:birthday|(?:wedding |marriage )?anniversary)"
    m = (re.fullmatch(rf"(?P<day>today|tomorrow|yesterday)(?: is|'s| was) (?P<what>(?:my|our) .*{which})", said, re.I)
         or re.fullmatch(rf"(?:it is |it's |it was )?(?P<what>(?:my|our) .*{which})(?: is| was)? (?P<day>today|tomorrow|yesterday)", said, re.I)
         or re.fullmatch(plain(r"(?P<day>আজকে|আজ|আগামীকাল|গতকাল) (?P<what>(?:আমার|আমাদের) .*(?:জন্মদিন|বার্ষিকী))(?: ছিল)?"), said))
    if not m:
        return text
    day = now.date() + timedelta(days=days[m["day"].lower()])
    if lang.of(text) == "bn":
        return f"{m['what']} {lang.digits(day.day, 'bn')} {MONTHS_BN[day.month - 1].split('|')[0]}"
    return f"{m['what']} is {MONTHS[day.month - 1].capitalize()} {day.day}"


def read(text, now):
    """call_me, is_name, my_name, tell, recall, or None when it is about something else."""
    if title := _whole(rf"(?:(?:please|just|always|you can|you may|you should|hey|ok|okay),? )*(?:call|address) me (?:as )?(?P<n>{_TITLES})", text.strip(" .!")):
        return Command("call_me", capital(title["n"].lower()))
    if everything := _all_about(text):
        return everything
    said, asked = _clean(_with_its_date(text, now))
    if not said or len(said.split()) > 25:
        return None
    if lang.of(text) == "bn":
        return _bangla_question(said) or _my_name(said, True) or _bangla(said, asked, now)
    if re.match(r"(?:what|who|whom|where|when|which|whose|how|do|does|did|am|is|are|can|tell|say|you (?:know|forgot|never|do not|did not)|my (?:name|\S+(?: \S+)? names?)(?: is| are)?$)\b", said, re.I):
        return _english_question(said)
    return _my_name(said, False) or _english(said, asked, now)


class _Titled:
    def __init__(self, about, words):
        self.about, self.words, self.title = about, words, words


def find(command, told):
    """What was told that answers this question."""
    about = command.means
    if about == "like" or about == "dislike":
        return [w for a, w in told if a.split()[0] == about or about == "like" and a in ("play", "hobby") or a.startswith(about + " ")]
    if about.startswith("likes "):
        return [w for a, w in told if a.split()[0] in ("like", "dislike", "play") and score(about[6:], w) >= .5][:1]
    if about:
        exact = [w for a, w in told if a == about or about == "job" and a == "workplace"]
        if exact:
            return exact
        if about.startswith("name of "):
            kin = about.split()[-1]
            near = [w for a, w in told if a.startswith("name of ") and a.split()[-1] == kin and (about == "name of " + kin or a == "name of " + kin)]  # "my little sister", and just "my sister"
            return near or [w for a, w in told if a == "have " + _core(kin) and re.search(plain(r"\b(?:named|called)\b| (?:আর|এবং|ও) "), w)]  # "I have a son named Arif"
        if about.startswith("all "):
            who, ways = about[4:], next((f"{e}|{b}" for n, e, b in _PEOPLE if n == about.split()[-1]), about[4:])
            return [w for a, w in told if a in ("name of " + who, "have " + who) or a.startswith(who + " ") or re.search(rf"(?:\bmy|আমার) (?:\S+ )?(?:{ways})", w, re.I)]
        if about == "workplace":
            return [w for a, w in told if a in ("job", "office")]
        if about == "job":
            return [w for a, w in told if a in ("study", "office")]
        if about.startswith("have "):
            kin = ("son", "daughter") if _same(about[5:], _PEOPLE) == "child" else (_core(about[5:]),)
            return [w for a, w in told if a.startswith("have ") and _core(a[5:]) in (_core(about[5:]), *kin)]
        return []
    question = [w for w in telling_words(command.title) if w not in _QUESTION_WORDS]
    if not question:
        return []
    fits = [(w, score(" ".join(question), w)) for a, w in told if _all_in(question, w)]
    best = max((s for _, s in fits), default=0)
    return [w for w, s in fits if s >= best - .05][:2]


_QUESTION_WORDS = set("tell told know remember about what who whom where when which whose how is are was were do does did i you my me the a an of to in on put keep kept have has much many".split()) | set(plain(
    "কী কি কে কার কাকে কোথায় কখন কবে কত কেন কেমন কোন কোনটা আমি আমার আমাকে আছে আছেন রেখেছি রাখলাম ছিল হলো").split())


def _all_in(question, words):
    from .match import like
    others = telling_words(words)
    return all(any(like(q, o) >= .8 for o in others) for q in question)


def about(words):
    """A question about anything, to look it up in what was told."""
    return Command("recall", words)


_SHE, _HE = {"mother", "wife", "daughter", "sister", "grandmother", "aunt", "niece", "girlfriend"}, {"father", "husband", "son", "brother", "grandfather", "uncle", "nephew", "boyfriend"}


def person_in(text):
    """The last one of their people in a sentence: "my wife", "my sons", "আমার বউ". "" if there is none."""
    if lang.of(text) == "bn":
        found = re.findall(plain(rf"আমার (?:{_COUNT_BN} )?({_KE})(?=\s|[,।]|$|কে|য়ের|ের|র|দের)"), plain(text))
        return f"{plain('আমার')} {found[-1]}" if found else ""
    found = re.findall(rf"\b(?:my|i have (?:got )?(?!no\b){_ONE_OR_MORE}) ((?:{_WHO})s?)\b", text, re.I)
    return "my " + found[-1] if found else ""


def name_the_person(text, person):
    """"Her name is Rina", said after something about "my wife", is "my wife's name is Rina". The text itself when it does not fit."""
    word = person.split(" ", 1)[-1]
    if not person or lang.of(text) != lang.of(person):
        return text
    if lang.of(text) == "bn":
        if m := re.match(plain(r"(?:আর |তো )*(?:তাদের|ওদের|তাঁদের|ওনাদের|উনাদের)\s"), text):
            return f"{person}{plain('দের')} {text[m.end():]}"
        if not (m := re.match(plain(r"(?:আর |তো )*(?:তার|ওর|তাঁর|ওনার|উনার)\s"), text)):
            return text
        whose = person + ("য়ের" if re.search(r"[ােিীুূোৈৌউইঅএও]$", person) else "ের")
        return f"{whose} {text[m.end():]}"
    if _whole(r".*\btheir names?\b.*", text):
        return re.sub(r"\btheir(?= names?\b)", _whose(person), text, count=1, flags=re.I)
    if word.endswith(("s", "children")) and (they := re.sub(r"^(?:and )?they(?= are (?:called|named)\b)", person, text, flags=re.I)) != text:
        return they
    who = _same(word, _PEOPLE).split()[-1]
    for he, his in ((r"she|her", _HE), (r"he|his|him", _SHE)):
        if who not in his:
            text = re.sub(rf"\b(?:{he})(?=(?: \S+)? (?:name|birthday|age|job|phone)\b)", f"{person}'s", text, count=1, flags=re.I)
            text = re.sub(rf"\b(?:{he.split('|')[0]})\b(?='s| is| was| works| lives| likes)|(?<=how old is )(?:{he.split('|')[0]})\b|(?<=where does )(?:{he.split('|')[0]})\b", person, text, count=1, flags=re.I)
    return text


def split(text, now, polite=lambda words: False):
    """"My name is Fahim and I live in Dhaka" is two things. None when it is one, or something else.
    polite(words) says that a part is a greeting, like "how are you"."""
    pieces = [p for p in re.split(plain(r"\s*(?:[,;।]|\.\s)\s*(?:and\s+|আর\s+|এবং\s+)?|\s+(?:and|আর|এবং)\s+"), text.strip(" .।!")) if p]
    if not 2 <= len(pieces) <= 6:
        return None
    parts, told = [], 0
    for piece in pieces:
        if polite(piece):
            parts.append(piece)
            continue
        ways = [piece]
        if parts and (whose_it_is := name_the_person(piece, person_in(parts[-1]))) != piece:  # "she is seven and she likes drawing"
            ways.append(whose_it_is)
        if parts and lang.of(text) == "en" and parts[-1].lower().startswith(("i ", "i'")):  # "I have two sons and a daughter", "I live in Dhaka and work in a bank"
            ways += [f"I have {piece}"] if re.match(r"i have ", parts[-1], re.I) else [f"I {piece}", f"I am {piece}"]
        part = next((w for w in ways if (found := read(w, now)) and found.kind in (("call_me", "tell") if w == piece else ("tell",))), None)
        if not part:
            return None
        parts.append(part)
        told += 1
    return parts if told else None


def whose(word):
    """What the name of "wife" or "বউ", or the place of "office", is kept under. "" for a word that is none of these."""
    word = re.sub(plain(r"(?:কে|য়ের|ের)$"), "", plain(word))
    if re.fullmatch(rf"{_WHO}|{_KE}", word, re.I):
        return "name of " + _same(word, _PEOPLE)
    return _same(word, _THINGS) if re.fullmatch(rf"{_WHAT}|{_KI}", word, re.I) else ""


def as_name(words):
    """The words as a name, or "" when they can't be one."""
    return _names(words) if _a_name(words) else ""


# ---------------------------------------------------------------- from me to you

_YOU = {"i am": "you are", "am i": "are you", "i was": "you were", "was i": "were you", "i": "you", "me": "you", "my": "your", "mine": "yours", "myself": "yourself", "our": "your", "us": "you", "we": "you", "ours": "yours", "am": "are"}
_YOU_RE = re.compile(r"\b(?:" + "|".join(sorted(map(re.escape, _YOU), key=len, reverse=True)) + r")\b", re.I)
_APNI = {plain(a): plain(b) for a, b in (("আমি", "আপনি"), ("আমার", "আপনার"), ("আমাকে", "আপনাকে"), ("আমাদের", "আপনাদের"), ("আমরা", "আপনারা"), ("আমিও", "আপনিও"), ("আমারও", "আপনারও"), ("আমাকেও", "আপনাকেও"))}
_ME_VERBS = set(plain("""করি যাই খাই দেই দিই নেই নিই আসি থাকি আছি পড়ি পড়াই লিখি দেখি ভালোবাসি ভালবাসি চাই পারি জানি বুঝি শিখি শেখাই খেলি গাই চালাই কিনি রাখি বানাই ঘুমাই উঠি হাঁটি বলি শুনি রাঁধি আঁকি বাসি মানি পাই পাঠাই
তুলি কাটি বসি হই দৌড়াই সাজাই নাচি হাসি কাঁদি ভাবি খুঁজি সাঁতরাই বেচি""").split())


def _apni_verb(word):
    if word.endswith("ছি"):
        return word[:-1] + "েন"
    if word.endswith("লাম"):
        return word[:-2] + "েন"
    if word in _ME_VERBS:
        return word[:-1] + ("ন" if word.endswith("ই") else "েন")
    return word


def to_you(words, end=""):
    """The sentence the way we say it back to them."""
    if lang.of(words) == "bn":
        parts, me = words.split(), re.search(plain("(?<!\\S)(?:আমি|আমরা|আমিও)(?!\\S)"), words)
        for n in range(len(parts) - 1, -1, -1) if me or words.endswith(plain("ছি")) else ():
            if parts[n] not in ("না", "নি", "তো"):
                parts[n] = _apni_verb(parts[n])
                break
        return " ".join(_APNI.get(p, p) for p in parts) + (end or "।")
    return capital(_YOU_RE.sub(lambda m: _YOU[m[0].lower()], words)) + (end or ".")
