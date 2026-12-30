"""What the ears may expect to hear: the words of the commands and the names of the person's own tasks.

The Bangla ears listen for these words. And when what was written down makes no sense, mend() puts the nearest
expected words in place of the ones that were misheard: "আমার সব কাজ দেখাওন" -> "আমার সব কাজ দেখাও".
"""

import re
from difflib import SequenceMatcher

from .. import banglish

BANGLA = """যোগ করো|মনে করিয়ে দিও|মনে করিয়ে দাও|মুছে ফেলো|মুছে দাও|বাদ দাও|ডিলিট করো|বাতিল করো|শেষ করেছি|কী কী কাজ আছে|কী কাজ আছে|কাজ বাকি আছে|কাজগুলো|দেখাও|বলো|খোলো
চালু করো|বন্ধ করো|বানাও|ডার্ক মোড|লাইট মোড|ক্যালেন্ডার খোলো|সেটিংস খোলো|সব কাজ দেখাও|ক্যালেন্ডার|সেটিংস|প্রজেক্ট|বিভাগ|সেকশন|ব্যাকগ্রাউন্ড|আজকে|আজ|কাল|কালকে|আগামীকাল|পরশু|কালকের|আজকের|সকাল|দুপুর|বিকেল|সন্ধ্যা|রাত
একটায়|দুইটায়|তিনটায়|চারটায়|পাঁচটায়|ছয়টায়|সাতটায়|আটটায়|নয়টায়|দশটায়|এগারোটায়|বারোটায়|সাড়ে|সোমবার|মঙ্গলবার|বুধবার|বৃহস্পতিবার|শুক্রবার|শনিবার|রবিবার|প্রতিদিন|প্রতি|সপ্তাহ
নিয়ে যাও|সরিয়ে দাও|সরাও|পিছিয়ে দাও|করতে হবে|কিনতে হবে|দিতে হবে|যেতে হবে|আনতে হবে|লাগবে না|দরকার নেই|কয়টা|কখন|কবে|এখন|কী করব|খেয়েছি|করেছি|দিয়েছি|পাঠিয়েছি|কিনেছি
ফোন করা|ওষুধ|ব্যায়াম|বাজার|নামাজ|বিদ্যুৎ বিল|অফিস|ডাক্তার|হ্যাঁ|না|ধন্যবাদ|ফিরিয়ে আনো""".replace("\n", "|").split("|")
ENGLISH = """add remind reminder delete remove cancel finished finish done mark on the my move reschedule rename postpone tomorrow today tonight morning afternoon evening
monday tuesday wednesday thursday friday saturday sunday january february march april june july august september october november december every section project
office personal calendar settings background dark light what tasks task overdue pending next undo call meeting appointment doctor medicine pay bill invoice buy
minutes hour hours week month week yesterday schedule complete completed""".split()

# Said more than anything else. The phone's own speech service hears them better when it expects them: no "at a task"
ORDERS = {"en": ["add a task", "delete the last added task", "add a task in", "in the office section", "in the project", "new task", "delete the last task", "undo", "remind me to", "what are my tasks today"],
          "bn": ["কাজ যোগ করো", "শেষ কাজটা মুছে দাও", "নতুন কাজ যোগ করো", "সেকশনে", "প্রজেক্টে", "একটা টাস্ক যোগ করো", "মনে করিয়ে দিও", "আজকে আমার কী কী কাজ আছে"]}
_ROOM = 50    # a longer list makes it slow

# The Bangla model writes these three letters as one sign, the app as two
_ONE_SIGN = (("\u09a1\u09bc", "\u09dc"), ("\u09a2\u09bc", "\u09dd"), ("\u09af\u09bc", "\u09df"))
_BANGLA = re.compile(r"[\u0980-\u09ff]")
_NEAR = .72   # how alike two words must be, 1 is the same
_SURE = -1.0  # Bangla ears are surer than this of Bangla, and less sure when they hear English


class Hints:
    """names: the assistant's own, then of their tasks. places: their sections and projects. makes_sense(text): would the assistant know what to do?
    2 for something it can do, 1 for a question about something else, 0 for no."""

    def __init__(self, names=(), makes_sense=lambda text: True, places=()):
        self.names, self.makes_sense = [n for n in dict.fromkeys([*names, *places]) if n.strip()], makes_sense
        self._places = places

    def listen_for(self, language):
        """What the phone's own speech service should expect, the most important first: orders, places, then the tasks."""
        first = [*self.names[:1], *ORDERS.get(language, ()), *self._places]
        return list(dict.fromkeys(n for n in (*first, *self.names) if n.strip()))[:_ROOM]

    def expected(self):
        """The Bangla words to listen for, the way the model wants them."""
        own = [w for n in self.names for w in [n, *n.split()] if _BANGLA.search(w)]
        words = "/".join(dict.fromkeys([*BANGLA, *(re.sub(r"[^\u0980-\u09ff ]", " ", w).strip() for w in own[:80])]))
        for two, one in _ONE_SIGN:
            words = words.replace(two, one)
        return re.sub(r"/{2,}", "/", words).strip("/")

    def best(self, english, bangla, sure):
        """Which to believe, when both ears wrote down the same words. sure: how sure the Bangla one was, 0 is the most.

        Bangla makes no sense to English ears, and the other way round, so mostly only one of the two is a sentence
        the assistant can do something with.
        """
        first, second = (bangla, english) if sure > _SURE or bangla and banglish.is_it(english) else (english, bangla)
        for text in (first, second):
            if text.strip() and self.makes_sense(text):
                return text
        for text in (first, second):
            better = self.mend(self.mend(text))  # a mended word helps the one beside it
            if better != text and self.makes_sense(better):
                return better
        return first or second

    def choose(self, guesses):
        """The one to believe when a speech service gives several guesses, its best one first."""
        guesses = [g.strip() for g in guesses if g and g.strip()]
        for good in (2, 1):
            for text in guesses:
                if self.makes_sense(text) >= good:
                    return text
        return next((m for m in map(self.mend, guesses) if self.makes_sense(m)), guesses[0] if guesses else "")

    def mend(self, text):
        """The same sentence with every word that sounds almost like an expected one replaced by it.

        Never a single word: "yes" must not turn into "cancel".
        """
        if len(text.split()) < 2:
            return text
        bangla = bool(_BANGLA.search(text))
        phrases = BANGLA if bangla else ENGLISH
        known = {"".join(p.lower().split()): p for p in [*phrases, *self.names] if bool(_BANGLA.search(p)) == bangla}
        known.update({w: w for p in list(known.values()) for w in p.lower().split()})
        words, out, n = text.split(), [], 0
        while n < len(words):
            for size in (3, 2, 1):  # "to more room" is one word too
                piece = "".join(words[n:n + size]).lower().strip(".,!?।")
                if n + size > len(words) or size > 1 and len(piece) < 6:
                    continue
                if size == 1 and piece in known:
                    out.append(words[n])
                    break
                near = max(known, key=lambda k: _alike(piece, k), default="")
                if size > 1 and len(known.get(near, "").split()) != size and any(w.lower() in known for w in words[n:n + size]):
                    continue  # "the calendar" is not one misheard word
                if near and _alike(piece, near) >= (_NEAR if size == 1 else .8):
                    out.append(known[near])
                    break
            else:
                size = 1
                out.append(words[n])
            n += size
        return " ".join(out)


def _alike(a, b):
    if abs(len(a) - len(b)) > 3 or min(len(a), len(b)) < 3:
        return 0
    return SequenceMatcher(None, a, b).ratio() + (.04 if a[0] == b[0] else 0)
