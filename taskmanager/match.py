"""Finds which of their own tasks someone means, in whatever words they use.

    best("I already called the bank", tasks)  -> [Call the bank]
    best("ইনভয়েস", tasks)                      -> [Send invoice to Karim]

The order of the words does not matter, nor the form of a verb, the script, or a name that was heard a little wrong.
"""

import re
from difflib import SequenceMatcher
from functools import lru_cache

from .bangla import plain
from .bangla_verbs import NOUN_OF

_FORMS = """buy:bought call: send:sent take:took,taken pay:paid do:did,done go:went,gone get:got,gotten make:made write:wrote,written
see:saw,seen meet:met give:gave,given tell:told bring:brought drink:drank,drunk eat:ate,eaten run:ran speak:spoke,spoken ring:rang,rung
sell:sold find:found build:built leave:left teach:taught catch:caught drive:drove,driven fly:flew,flown feed:fed hold:held keep:kept
learn:learnt lend:lent lose:lost ride:rode,ridden sing:sang,sung sit:sat stand:stood sweep:swept throw:threw,thrown tear:tore,torn
wake:woke,woken wear:wore,worn win:won hang:hung hide:hid,hidden dig:dug choose:chose,chosen break:broke,broken begin:began,begun
swim:swam,swum sleep:slept draw:drew,drawn grow:grew,grown know:knew,known say:said think:thought spend:spent sew:sewn
show:shown shake:shook,shaken steal:stole,stolen fight:fought lead:led light:lit lay:laid hear:heard have:had feel:felt cut: put: set: read:
shut: hit: let:"""
VERB_OF = {form: verb for verb, _, forms in (line.partition(":") for line in _FORMS.split()) for form in forms.split(",") if form}
SAME_WHEN_DONE = {"cut", "put", "set", "read", "shut", "hit", "let"}
_NOT_PAST = set("need feed speed seed bed red wed indeed hundred bleed breed shed sled weed deed exceed proceed succeed embed naked sacred "
                "wicked fred ted mohammed ahmed syed zayed".split())

# Different words for the same thing, in both languages
_SAME = [set(line.split()) for line in """call phone ring dial ফোন কল
buy get purchase shop pick কেনা কিনা
medicine meds medication pill pills tablet tablets ওষুধ ঔষধ মেডিসিন
flower flowers ফুল
send mail post submit পাঠানো
mum mom mother ammu মা আম্মু আম্মা
dad father abbu বাবা আব্বু আব্বা
milk দুধ
water পানি জল
egg eggs ডিম
rice চাল ভাত
fish মাছ
meat মাংস
rent ভাড়া
money টাকা cash
home house বাসা বাড়ি ঘর
car গাড়ি
exam test পরীক্ষা
write লেখা
read study পড়া
wash ধোয়া
clean পরিষ্কার
pay দেওয়া give
workout exercise ব্যায়াম
prayer pray namaz salah নামাজ সালাত
shopping groceries grocery বাজার কেনাকাটা
clothes কাপড়
book books বই
letter চিঠি
brother ভাই
sister বোন
friend বন্ধু
wife স্ত্রী বউ
son ছেলে
daughter মেয়ে
renew renewal নবায়ন
cook রান্না
food meal খাবার
dinner রাতের
wedding marriage বিয়ে
birthday জন্মদিন
garden plant plants গাছ
tooth teeth দাঁত
hair চুল
walk হাঁটা
sleep ঘুম
work job কাজ
take eat drink have খাওয়া নেওয়া
do করা
go যাওয়া
see meet দেখা
bring আনা
learn শেখা""".splitlines()]

_SMALL = set("""a an the my our your his her their to for of at in on with about and or is are was were be been am i we you it this that these those
task tasks thing things item reminder reminders todo one please from by up off out some any just already now
আমার আমাদের আমি একটা একটি এই ওই সেই এটা ওটা জন্য কথা কথাটা ও এবং আর কাজ কাজটা কাজটি কাজের কাজটাকে টাস্ক টাস্কটা যে যেন সাথে সঙ্গে""".split())
_LIGHT = {"do", "go", "get", "take", "make", "have", "give", "put", "করা", "যাওয়া", "দেওয়া", "নেওয়া", "হওয়া", "খাওয়া"}  # these say little

_BN_SOUND = {letter: s for letters, s in (("কখ", "k"), ("গঘজঝয", "g"), ("ঙংঞণন", "n"), ("চছ", "c"), ("টঠতথৎ", "t"), ("ডঢদধ", "d"),
                                          ("পফ", "p"), ("বভ", "b"), ("ম", "m"), ("র", "r"), ("ল", "l"), ("শষস", "s")) for letter in letters}
_EN_SOUND = {letter: s for letters, s in (("kqc", "k"), ("gjz", "g"), ("n", "n"), ("t", "t"), ("d", "d"), ("pf", "p"), ("bv", "b"),
                                          ("m", "m"), ("r", "r"), ("l", "l"), ("s", "s")) for letter in letters}
_SPELLED = (("tion", "sn"), ("ph", "f"), ("ck", "k"), ("ch", "C"), ("sh", "s"), ("th", "t"), ("igh", "i"), ("ngs?$", "n"), ("x", "ks"),
            ("c(?=[eiy])", "s"), ("^kn", "n"), ("^wr", "r"))
_BN_ENDING = r"(?:গুলোকে|গুলোর|গুলো|গুলি|টাকে|টার|টিকে|টির|টা|টি|দের|য়ের|ের|তে|কে|র|য়|ে|ই|ও)$"
_GOOD, _CLOSE = .64, .07  # a match this good counts, and another one this close to it is just as likely


def is_bangla(word):
    return bool(re.search("[\u0980-\u09ff]", word))


@lru_cache(4000)
def sound(word):
    """The consonants one hears, the same for "gym", "Jim" and "জিম"."""
    word = plain(word).lower()
    if is_bangla(word):
        for old, new in (("[ডঢ]\u09bc", "র"), ("\u09cd?য\u09bc|\u09cdয", "")):  # ড় sounds like র, and the small য is silent
            word = re.sub(old, new, word)
        heard = "".join(_BN_SOUND.get(c, "") for c in word)
        first = "" if word[:1] in _BN_SOUND or word[:1] == "হ" else "a"
    else:
        for old, new in _SPELLED:
            word = re.sub(old, new, word)
        heard = "".join("c" if c == "C" else _EN_SOUND.get(c, "") for c in word)
        first = "a" if word[:1] in tuple("aeiou") else ""
    return first + re.sub(r"(.)\1+", r"\1", heard)


def _said(word):
    """An English word the way it sounds: "gym" and "Jim" are both gim, "lag" and "leg" both leg."""
    for old, new in (*_SPELLED, ("ee|ea|y", "i"), ("oo", "u"), ("a", "e"), ("[jz]", "g"), ("[qc]", "k"), ("f", "p"), ("v", "b"), (r"(.)\1+", r"\1")):
        word = re.sub(old, new, word)
    return word


@lru_cache(4000)
def forms(word):
    """Every plain form this word can be: "called" -> call, "ব্যাংকের" -> ব্যাংক."""
    word = plain(word).lower()
    if is_bangla(word):
        noun = NOUN_OF.get(word)
        if noun:
            return frozenset({noun})
        found, short = {word}, word
        while len(shorter := re.sub(_BN_ENDING, "", short)) >= 2 and shorter != short:
            found.add(shorter)
            short = shorter
        return frozenset(found | {NOUN_OF[f] for f in found if f in NOUN_OF})
    word = re.sub(r"'s?$", "", word)
    word = VERB_OF.get(word, word)
    if len(word) > 3 and word not in _NOT_PAST:
        word = re.sub(r"ies$|ied$", "y", word)
        word = re.sub(r"(?<=[a-z]{2})(?:ing|ed|es|s)$", "", word) if not word.endswith("ss") else word
    return frozenset({re.sub(r"(.)\1$", r"\1", re.sub(r"(?<=[a-z]{2})e$", "", word))})


_GROUP = {}
for _n, _words in enumerate(_SAME):
    for _w in _words:
        for _f in forms(_w):
            _GROUP.setdefault(_f, set()).add(_n)


@lru_cache(20000)
def like(a, b):
    """How sure we can be that two words are the same one, from 0 to 1."""
    a, b = plain(a).casefold(), plain(b).casefold()
    if a == b:
        return 1.0
    ours, theirs = forms(a), forms(b)
    if ours & theirs:
        return .97
    if any(_GROUP.get(x, set()) & _GROUP.get(y, set()) for x in ours for y in theirs):
        return .88
    one, other = sound(a), sound(b)
    if is_bangla(a) != is_bangla(b):
        pairs = {(sound(x), sound(y)) for x in ours | {a} for y in theirs | {b}}
        if any(x == y and len(x) >= 2 for x, y in pairs):
            return .9
        if one == other and max(len(a), len(b)) <= 3:  # "ডে" and "day"
            return .8
        near = max(SequenceMatcher(None, x, y).ratio() for x, y in pairs)
        return .78 if near >= .85 and min(len(one), len(other)) >= 4 else 0
    ratio = SequenceMatcher(None, a, b).ratio()
    same = .3 + .65 * SequenceMatcher(None, _said(a), _said(b)).ratio() if one == other and len(one) >= 2 else 0
    found = max(same, ratio if ratio >= .8 and min(len(a), len(b)) >= 4 else 0)
    return found if found >= .75 else 0


def words(text):
    """The words that say something. "C O" and "C.O." are the one word "CO"."""
    text = re.sub(r"(?<![\w'])[a-z](?:(?:\. ?| )[a-z](?![\w']))+", lambda m: re.sub(r"[. ]", "", m[0]), plain(text).casefold())
    return [w for w in re.findall(r"[\w\u0980-\u09ff']+", text) if w not in _SMALL]


def _weight(word):
    return .4 if forms(word) & _LIGHT_FORMS else 1.0


_LIGHT_FORMS = frozenset().union(*(forms(w) for w in _LIGHT))


def _covered(some, others):
    total = sum(map(_weight, some))
    return sum(_weight(w) * max((like(w, o) for o in others), default=0) for w in some) / total if total else 0


def score(said, title):
    """How well what was said fits this title, from 0 to 1."""
    if plain(said).casefold() == plain(title).casefold():
        return 1.0
    said, title = words(said), words(title)
    if not said or not title:
        return 0.0
    if all(_weight(w) < 1 for w in said) and len(said) < len(title):  # "take" alone is no name for "Take medicine"
        return 0.0
    return .7 * _covered(said, title) + .3 * _covered(title, said)


def best(said, tasks, good=_GOOD):
    """The task that is meant. More than one when they fit equally well, and none when nothing fits."""
    ranked = sorted(((score(said, x.title), n) for n, x in enumerate(tasks)), key=lambda s: (-s[0], s[1]))
    ranked = [(s, tasks[n]) for s, n in ranked if s >= good]
    return [x for s, x in ranked if s >= ranked[0][0] - _CLOSE and (ranked[0][0] < 1 or s == 1)]
