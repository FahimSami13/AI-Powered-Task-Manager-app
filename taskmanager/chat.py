"""Small talk that needs no internet and no big model: moods, jokes, sums, and questions about the assistant itself.

read(text, now, first) says whether a sentence is talk. first is what the rules for tasks made of it: a clear command stays one.
answer(command, turn) gives the words. For most talk it says that somebody who can really chat (talker.py) may answer it better.
"""

import ast
import operator
import re

from . import lang
from .bangla import plain, tidy as tidy_bangla
from .lang import t
from .sense import past, simple
from .understand import Command, tidy

# ---------------------------------------------------------------- sums

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg}
_N = r"-?\d+(?:\.\d+)?"
_SIGNS = [(r"\b(?:multiplied by|times|into)\b|(?<=[\d\s])[x×](?=[\d\s])|গুণ(?:ন| করলে)?|গুন", "*"), (r"\b(?:divided by|over)\b|÷|ভাগ(?: করলে)?", "/"), (r"\b(?:plus|and|added to)\b|যোগ|প্লাস", "+"),
          (r"\b(?:minus|less|take away)\b|বিয়োগ|মাইনাস", "-"), (r"\b(?:to the power(?: of)?)\b|\^", "**"), (r"\bsquared\b", "**2")]
_SUM_WORDS = (r"^(?:(?:what|how much|how many) (?:is|are|does)|calculate|compute|solve|work out|what do you get (?:for|with)|(?:can you )?tell me)\s+|\s+(?:equals?|is|makes?|=)(?: to)?(?: what| how much)?$|=\s*\??$|"
              r"\s+(?:কত হয়|কত হবে|সমান কত|কত|করলে কত|হয় কত)$")


def _sum(text):
    """The answer to "25 times 4", None if it is no sum, or "zero" when somebody divides by it."""
    text = re.sub(r"\b(what|how much)'?s\b", r"\1 is", text.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")), flags=re.I)
    if re.fullmatch(r"\s*\d{1,4}[-/]\d{1,2}([-/]\d{1,4})?\s*", text):  # a date
        return None
    text = re.sub(r"(?<=\d),(?=\d{2,3}\b)", "", plain(text).lower()).strip(" ?.।!")
    while (shorter := re.sub(plain(_SUM_WORDS), "", text).strip(" ?")) != text:
        text = shorter
    if m := re.fullmatch(plain(rf"({_N}) ?(?:%|percent|per cent|শতাংশ|পারসেন্ট) (?:of|এর) ({_N})|({_N}) ?-?(?:এর|র) ({_N}) ?(?:%|শতাংশ|পারসেন্ট|ভাগ)"), text):
        a, b, c, d = m.groups()
        text = f"{a or d}/100*{b or c}"
    elif m := re.fullmatch(plain(rf"({_N}) (?:থেকে|from) ({_N}) (?:বাদ দিলে|বিয়োগ করলে|বিয়োগ|গেলে|বাদ)|(?:subtract|take) ({_N}) from ({_N})"), text):
        a, b, c, d = m.groups()
        text = f"{a or d}-{b or c}"
    elif m := re.fullmatch(plain(rf"({_N}) (?:আর|ও|এবং|সাথে|এর সাথে|প্লাস) ({_N})(?: (?:যোগ|মিলে|যোগ করলে|মিলিয়ে))?"), text):
        text = f"{m[1]}+{m[2]}"
    text = re.sub(r"\s+", " ", text)
    for words, sign in _SIGNS:
        text = re.sub(plain(words), f" {sign} ", text)
    if not re.fullmatch(r"[\d\s.+*/()-]+", text) or not re.search(r"\d\s*[+*/-]+\s*[\d(-]", text):
        return None

    def value(node):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.UnaryOp):
            return _OPS[type(node.op)](value(node.operand))
        left, right = value(node.left), value(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 64 or abs(left) > 10 ** 6):
            raise OverflowError
        return _OPS[type(node.op)](left, right)
    try:
        found = value(ast.parse(" ".join(text.split()), mode="eval").body)
    except ZeroDivisionError:
        return "zero"
    except (SyntaxError, KeyError, OverflowError, AttributeError, TypeError, ValueError):
        return None
    found = round(found, 4)
    return f"{int(found) if found == int(found) else found}"


# ---------------------------------------------------------------- about the assistant itself, and jokes

_ITSELF = [
    ("story", r"(?:(?:can|could|will) you |please )?(?:tell|read|give)(?: me| us)? (?:an? |another |one |some |the |one more )?(?:\w+ )?(?:story|stories|tale|fairy tale)(?: please| for me| now)*|(?:i want to hear |do you know |do you have )(?:a |any |some )?(?:\w+ )?(?:story|stories)",
     r"(?:আমাকে |একটা |একটি |আরেকটা |আরও একটা |ছোট |মজার |সুন্দর |ভালো )*(?:গল্প|কাহিনী|কাহিনি|কিচ্ছা)(?:টা)?(?: একটা)? (?:বলো|বলুন|বল|শোনাও|শোনান|শুনাও|শুনব|শুনবো|শুনতে চাই|বলবে|বলতে পারো)(?: তো| না| প্লিজ| আমাকে)*"),
    ("song", r"(?:(?:can|could|will) you |please |do you )*sing(?: (?:me|us|for me|for us|something|a|the|any|some|another|one|song|songs|please|now))*",
     r"(?:আমাকে |একটা |একটু |আরেকটা |তুমি |আপনি |কি )*(?:গান|গানটা)(?: একটা| একটু)? (?:গাও|গান|শোনাও|শুনাও|শোনান|গেয়ে শোনাও|গাইতে পারো|করো|বলো|ধরো|শুনব|শুনবো|শুনতে চাই)(?: তো| কি| না| আমাকে)*"),
    ("favourite", r"(?:what|which|who)(?: \w+)? ?(?:is|are|'s) your (?:favou?rite|best) \w+(?: .*)?|do you have (?:a |any )?favou?rite .*|what (?:do|would) you like(?: to do| most| best)*",
     r"(?:তোমার|আপনার) (?:সবচেয়ে )?(?:প্রিয়|পছন্দের) \S+(?: \S+)? (?:কী|কি|কোনটা|কে|কোনটি)|(?:তোমার|আপনার) (?:কী|কি) (?:ভালো লাগে|পছন্দ)"),
    ("fact", r"(?:(?:can|could|will) you |please )?(?:(?:tell|give|teach|say)(?: me| us)? )?(?:something (?:interesting|new|fun|cool|amazing|useful)|(?:an? |some |any |another |one )?(?:fun |interesting |random |amazing |cool |new )*facts?)(?: please| today)*",
     r"(?:আমাকে |একটা |একটি |আরেকটা |কিছু |মজার |নতুন |অজানা |ইন্টারেস্টিং |আকর্ষণীয় )*(?:তথ্য|ফ্যাক্ট)(?:টা)? (?:বলো|বলুন|দাও|দিন|শোনাও|জানাও)(?: তো)?|(?:আমাকে )?(?:মজার|নতুন|ইন্টারেস্টিং|আকর্ষণীয়|অজানা) কিছু (?:একটা )?(?:বলো|বলুন|শোনাও|জানাও)(?: তো)?"),
    ("advice", r"(?:(?:can|could|will) you |please )?(?:(?:tell|give)(?: me)? (?:some |an? |any |another |one )?(?:good |useful |daily |motivational |inspiring )*(?:advice|motivation|tips?|inspiration|quotes?|words|speech)|(?:motivate|inspire|encourage) me|i need (?:some |a little |a bit of )?(?:motivation|advice|inspiration|encouragement))(?: please| today| now)*",
     r"(?:আমাকে |একটা |একটু |কিছু |ভালো |আমার )*(?:উপদেশ|পরামর্শ|মোটিভেশন|অনুপ্রেরণা|উৎসাহ|সাহস)(?: একটু| কিছু)? (?:দাও|দিন|দিও|দরকার|লাগবে|চাই)(?: তো)?|(?:আমাকে )?(?:একটু )?(?:মোটিভেট|উৎসাহিত|অনুপ্রাণিত) করো"),
    ("memory", r"(?:can|do|will) you (?:remember|memori[sz]e|learn|keep|save)(?: (?:things|stuff|something|anything|what i (?:say|tell you)|everything|it|this|new things))*|do you have (?:a )?(?:good )?memory|will you forget(?: it| this| me)?",
     r"(?:তুমি |আপনি )?(?:কি )?(?:সব |কিছু |কথা )*মনে (?:রাখতে পারো|রাখতে পারবে|রাখো|রাখবে|রাখতে পারেন|থাকবে)(?: কি)?|(?:তুমি |আপনি )?(?:কি )?ভুলে যাবে(?: না তো| কি)?"),
    ("joke", r"(?:can you |please )?(?:(?:tell|give|say)(?: me| us)? |(?:do )?you (?:know|have) |i want (?:to hear )?|let me hear )?(?:a |an |any |some |one |another |one more |the best |your best |more )?(?:good |funny |new |short )*jokes?(?: please)?(?: for me)?|make me (?:laugh|smile)|"
             r"(?:say|tell me) something funny|cheer me up|joke",
     r"(?:আমাকে |একটা |একটি |আরেকটা |আরও একটা |মজার |ভালো |নতুন )*(?:কৌতুক|জোক|জোকস|joke|jokes)(?:টা)?(?: (?:বলো|বলুন|শোনাও|শোনান|শুনাও|দাও|হোক|জানো|পারো|শুনতে চাই))*(?: কি)?|(?:আমাকে |একটু )*হাসাও(?: তো| আমাকে| না| একটু)*|মজার কিছু (?:বলো|শোনাও)|হাসির কিছু (?:বলো|শোনাও)"),
    ("maker", r"who (?:made|created|built|developed|designed|programmed|wrote|invented|owns) (?:you|this(?: app)?|the app)|who is your (?:maker|creator|developer|boss|owner|father|mother)|where do you come from",
     r"(?:তোমাকে|আপনাকে|এই অ্যাপটা|এই অ্যাপ|অ্যাপটা) কে (?:বানিয়েছে|তৈরি করেছে|বানাইছে|বানালো|বানিয়েছেন|তৈরি করেছেন)|কে (?:তোমাকে|আপনাকে) (?:বানিয়েছে|তৈরি করেছে|বানাইছে|বানিয়েছেন)|তোমার (?:মালিক|বাবা|মা) কে"),
    ("robot", r"are you (?:a |an )?(?:real |actually |really )*(?:robot|human|person|machine|man|woman|girl|boy|ai|bot|computer|alive|real|chatgpt|claude|siri|alexa|google)(?: being)?|do you have (?:feelings|a (?:body|heart|soul|family|wife|husband))|"
              r"what (?:kind of|sort of) (?:thing|assistant|ai) are you",
     r"(?:তুমি|আপনি) (?:কি )?(?:একটা |একজন |সত্যিকারের |আসল )*(?:রোবট|মানুষ|মেশিন|এআই|ছেলে|মেয়ে|নাকি মানুষ|robot|human)(?: নাকি (?:মানুষ|রোবট))?(?: কি)?"),
    ("age", r"how old are you|what is your age|when (?:were you born|is your birthday)", r"(?:তোমার|আপনার) (?:বয়স কত|জন্মদিন কবে|জন্ম কবে)"),
    ("tongues", r"(?:can|do) you (?:understand|speak|know|talk(?: in)?|read)(?: any)? (?:bangla|bengali|english|banglish|hindi|other languages?|languages?)(?: too| as well| and english| and bangla| or bangla)?|(?:which|what|how many) languages? (?:do|can) you (?:speak|understand|know)",
     r"(?:তুমি |আপনি )?(?:কি )?(?:বাংলা|ইংরেজি|ইংলিশ|বাংলায়|ইংরেজিতে)(?: কি)? (?:বোঝো|বুঝো|বোঝেন|বুঝেন|বুঝতে পারো|বলতে পারো|পারো|জানো|কথা বলতে পারো|কথা বলো)(?: কি)?|(?:তুমি |আপনি )?(?:কোন কোন|কয়টা|কী কী|কোন) ভাষা (?:জানো|পারো|বোঝো|বলতে পারো)"),
    ("home", r"where (?:do you live|are you(?: now| from)?|is your (?:home|house))", r"(?:তুমি|আপনি) (?:কোথায় (?:থাকো|থাকেন|আছো|আছেন)|কই (?:থাকো|আছো))|(?:তোমার|আপনার) (?:বাসা|বাড়ি) কোথায়"),
    ("internet", r"(?:do|can) you (?:need|work without|use|have|work with no|work offline)(?: the| any)? ?(?:internet|wifi|data|online)?(?: to work)?|does (?:this|it|the app) (?:need|use) (?:the )?(?:internet|wifi|data)|are you (?:online|offline)|(?:do|can) you hear everything i say|where does my voice go",
     r"(?:তোমার|আপনার) (?:কি )?ইন্টারনেট (?:লাগে|দরকার|লাগবে)(?: কি)?|ইন্টারনেট ছাড়া (?:কি )?(?:চলে|চলো|কাজ করো|পারো)(?: কি)?"),
]


# ---------------------------------------------------------------- moods and other talk

_MOODS = [
    ("luck", r"(?:please )?wish me (?:good |all the )?(?:luck|best)(?: .*)?|good luck to me|(?:please )?pray for (?:me|us|my .+)|keep your fingers crossed(?: .*)?",
     r"(?:(?:আমার|আমাদের) জন্য )?(?:একটু )?(?:দোয়া|দুয়া|দোআ|আশীর্বাদ|প্রার্থনা) (?:করো|করবেন|করবে|করিও|কইরো|করুন|কর|চাই|রাখবেন|রেখো)(?: (?:আমার|আমাদের) জন্য)?"),
    ("favour", r"(?:(?:can|could|will|would) you )?(?:please )?do (?:me a (?:small |little |big )?favou?r|something for me)(?: please)?|i need a (?:small |little |big )?favou?r(?: from you)?|(?:can|could|may) i ask (?:you )?(?:for )?a favou?r",
     r"(?:আমার |আমাকে )?(?:একটা |একটু )(?:উপকার|কাজ) (?:করে দেবে|করে দিবা|করবে|করবা|করতে পারবে|করে দিতে পারবে)(?: কি)?"),
    ("apology", r"(?:i am )?(?:(?:so|very|really) )*sorry (?:i|for|about|bolt|if|that i)\b.*|i apologi[sz]e(?: .*)?|(?:that was |it was )?my (?:bad|mistake|fault)|(?:please )?forgive me(?: .*)?|i did not mean (?:it|that)(?: .*)?",
     r"(?:আমি )?(?:সরি|স্যরি|দুঃখিত|মাফ করো|মাফ করে দাও|মাফ করবেন|ক্ষমা করো|ক্ষমা করবেন)(?:[ ,]+(?:আমি|বোল্ট|তোমার|তোমাকে|রাগ|ভুল) ?.*)"),
    ("back", r"i am (?:back|home)(?: now| again| at last)*", r"(?:আমি )?(?:ফিরে এসেছি|ফিরেছি|এসে গেছি|বাসায় (?:এসেছি|ফিরেছি|আসলাম))"),
    ("leaving", r"i am (?:going out|leaving|heading out|off|off to .+|going to work)(?: now| for .+)*", r"(?:আমি )?(?:এখন |একটু )*(?:বাইরে যাচ্ছি|বের হচ্ছি|বের হলাম|বের হয়ে যাচ্ছি|অফিসে যাচ্ছি|রওনা দিচ্ছি|বাসা থেকে বের হচ্ছি)(?: এখন)?"),
    ("scold", r"(?:bolt )?why (?:are|do|did|can|will) you (?:not )?(?:answer(?:ing)?|talk(?:ing)?|reply(?:ing)?|respond(?:ing)?|listen(?:ing)?|hear(?:ing)?|speak(?:ing)?|understand(?:ing)?)\b.*|why (?:do not|did not|can not|will not) you .*",
     r"(?:তুমি |আপনি )?(?:আমার )?(?:কথা বলছো না|কথা বলো না|কথা শোনো না|কথা শুনছো না|উত্তর দিচ্ছো না|উত্তর দাও না|জবাব দিচ্ছো না|শুনছো না|বুঝতে পারছো না|বোঝো না) (?:কেন|কেনো)|(?:কেন|কেনো) (?:তুমি )?(?:কথা বলছো না|উত্তর দিচ্ছো না|শুনছো না|কথা বলো না)"),
    ("lost", r"i do not know what (?:to do|i should do|i am doing)(?: .*)?|i am (?:so |totally |completely |really )*(?:lost|stuck)(?: .*)?",
     r"(?:আমি )?(?:এখন )?(?:কী|কি) (?:করব|করবো|করা উচিত) (?:(?:আমি |কিছু |কিছুই )*)(?:বুঝতে পারছি না|বুঝতেছি না|বুঝি না|জানি না|মাথায় আসছে না)(?: .*)?"),
    ("praise", r"you (?:are|were) (?:doing |working )(?:so |very |really |a )*(?:great|good|well|fine|amazing|awesome)(?: .*)?|you did (?:so |very |really |a )*(?:great|good|well)(?: .*)?", r"(?:তুমি |আপনি )?(?:খুব |অনেক |বেশ )(?:ভালো|ভাল|সুন্দর) (?:কাজ )?(?:করছো?|করছেন|করেছো?|করেছেন)"),
    ("unfunny", r"(?:no,? )?(?:(?:that|this|it|the joke|your joke)(?: is| was|'s| is| was)(?: not|n't| so not) (?:very |really |so |even |that |at all )*(?:funny|a good (?:joke|one))(?: at all)?|(?:such a |what a |that was a |that is a |a )?(?:bad|boring|terrible|old|lame|stupid) (?:joke|one)|not (?:very |so |that |really )?funny(?: at all)?|i (?:do not|did not) (?:get|understand) (?:the|your) joke)",
     r"(?:এটা |জোকটা |কৌতুকটা |ওটা )?(?:একদম |একদমই |মোটেও |তেমন |অত )*(?:মজার|হাসির|মজা|হাসি) (?:না|নয়|ছিল না|হয়নি|লাগেনি|পাইনি|পেলাম না|আসেনি)|(?:বাজে|পচা|পুরনো) (?:জোক|কৌতুক)(?: ছিল)?"),
    ("listen", r"(?:hey |listen )?(?:i (?:need|want|would like) you to |please )?(?:remember|note|write down|keep in mind) (?:something|one thing|a thing|this)(?: for me| important)*|(?:hey )?(?:(?:i|we) (?:have|got|have got|had) (?:a |an |some |another |this |one )*(?:big |small |serious |little |good |bad |quick |real )*(?:problem|issue|question|secret|news|trouble|idea|doubt|situation|something to (?:say|tell|ask|share))(?: .*)?|"
               r"(?:please )?help me|i need (?:some |your |a little |a bit of )*help(?: with (?:something|this|it|a problem))?|i need (?:someone|somebody|a friend|you)(?: .*)?|"
               r"(?:i (?:want|need|have|would like|wanted) to|let me|can i|may i|could i) (?:tell|ask|say|share|talk)(?: (?:to|with))?(?: you)?(?: (?:something|a question|a thing|one thing|anything|about (?:something|it)|a secret|what happened))?(?: with you| to you)?|"
               r"guess what(?: .*)?|(?:do )?you know what(?: happened)?(?: .{0,20})?|something (?:happened|bad happened|good happened)(?: .*)?|listen(?: to me)?(?: please)?)",
     r"(?:শোনো |শোন |শুনো )?(?:আমাকে |আমার |তোমাকে |আপনাকে |একটা |একটি |কিছু |এই )*(?:কথা|কথাটা|জিনিস|কিছু) মনে (?:রাখতে হবে|রেখো|রাখো|রাখবে|রাখবা|রাইখো)|(?:আমার |আমাদের |একটা |একটি |বড় |ছোট )*(?:সমস্যা|প্রশ্ন|কথা|খবর|বিপদ|ঝামেলা)(?: একটা)? (?:আছে|ছিল|হয়েছে|হইছে|বলার আছে)|(?:আমি )?(?:তোমাকে|আপনাকে|তোমার সাথে|আপনার সাথে) (?:একটা |একটি |কিছু |একটু )*(?:কথা |প্রশ্ন |জিনিস )?(?:বলতে|জিজ্ঞেস করতে|জিজ্ঞাসা করতে|শেয়ার করতে|করতে) (?:চাই|চাচ্ছি|চাইছি)|"
     r"(?:আমার |একটু |আমাকে |তোমার )*(?:সাহায্য|হেল্প) (?:দরকার|লাগবে|করো|করুন|করবে|চাই)|(?:একটু )?(?:শোনো|শুনো|শোনেন|শুনুন)(?: তো)?|(?:তুমি )?জানো কী হয়েছে|কী হয়েছে জানো"),
    ("scold", r"(?:you are|you're|this (?:app )?is|that is|you)(?: so| very| really| such| just| a| an)* (?:stupid|dumb|useless|idiot|idiotic|bad|terrible|horrible|annoying|slow|fool|foolish|rubbish|garbage|trash|crazy|worst|the worst|boring|rude|mad|not (?:smart|helpful|good|working|intelligent))\b.*|"
              r"(?:shut up|i hate you|you suck|stupid|idiot|you never (?:listen|understand)|you (?:do not|are not|can not|will not) (?:listen(?:ing)?|understand(?:ing)?|know|hear(?:ing)?|get(?:ting)?)\b.*|you can not .*)",
     r"(?:তুমি|আপনি|তুই|এটা|অ্যাপটা)(?: কি| তো| একটা| খুব| অনেক| একদম| আসলেই)* (?:বোকা|গাধা|পাগল|খারাপ|বাজে|ফালতু|বিরক্তিকর|অকর্মা|কিছু (?:বোঝো|বুঝো|জানো|পারো) না|কিছুই (?:বোঝো|বুঝো|জানো|পারো) না).*|চুপ (?:করো|কর|থাকো)|গাধা|বোকা|ফালতু"),
    ("love", r"i (?:really )?(?:love|like|adore) you(?: so much| too| very much)?|(?:do you (?:love|like) me|will you marry me|marry me|you are (?:my (?:best )?friend|cute|sweet|beautiful|lovely|funny|so (?:kind|nice)|kind|nice))(?: .*)?",
     r"আমি (?:তোমাকে|আপনাকে) (?:অনেক |খুব )?(?:ভালোবাসি|ভালবাসি|পছন্দ করি|মিস করি)|(?:তুমি )?(?:কি )?আমাকে (?:ভালোবাসো|পছন্দ করো)(?: কি)?|তুমি আমার (?:বন্ধু|ভালো বন্ধু|বেস্ট ফ্রেন্ড).*"),
    ("laugh", r"(?:ha ?ha(?: ?ha)*|he ?he(?: ?he)*|lol|lmao|rofl)[!. ]*|(?:that|this|it|you)(?: is| was| are| were)(?: so| very| really| pretty)* (?:funny|hilarious).*|good one|nice one|i am laughing.*", r"(?:হা ?হা(?: ?হা)*|হি ?হি(?: ?হি)*)|(?:খুব |অনেক |বেশ )?(?:মজার|মজা (?:পেলাম|পেয়েছি|লাগলো)|হাসির)(?: ছিল| কথা)?"),
    ("chatty", r"(?:let us|can we|could we|shall we|i (?:want|need|would like) to|i just want to)(?: just| have a)? (?:talk|chat|gossip|conversation|speak)(?: with you| to you| to someone| a (?:bit|little)| for a while| now)*|(?:talk|chat|speak) (?:to|with) me(?: .*)?|"
               r"say something(?: nice| to me)?|(?:will|can|could) you (?:talk|chat|speak) (?:to|with) me(?: .*)?|entertain me|keep me company|i am here to (?:talk|chat)",
     r"(?:চলো |আসো |এসো |চলেন )?(?:একটু |আমরা )*(?:গল্প|কথা|আড্ডা|গল্পগুজব)(?:-?গুজব)? (?:করি|বলি|করো|বলো|দিই|দেই)(?: আমার সাথে)?|(?:আমি )?(?:তোমার|আপনার) (?:সাথে|সঙ্গে) (?:একটু )?(?:গল্প|কথা|আড্ডা) (?:করতে|বলতে|দিতে) (?:চাই|চাচ্ছি|ইচ্ছে করছে|মন চায়)|"
               r"আমার সাথে (?:একটু )?(?:গল্প|কথা) (?:করো|বলো|করবে|বলবে)|কিছু (?:একটা )?বলো"),
    ("you", r"how (?:was|is) your (?:day|night|life|morning|weekend)(?: going| so far)?|what (?:are you|you) (?:doing|up to)(?: now| today| right now)?|what is up|sup|what is new|what (?:do|did) you do (?:all day|today)|(?:did|do) you (?:sleep|eat|miss me)(?: .*)?|and you|what about you|how about you",
     r"(?:তুমি |আপনি )?(?:এখন )?(?:কী|কি) (?:করছো?|করতেছো|করছেন|করতেছেন|করো)(?: তুমি| আপনি| এখন)?|(?:তোমার|আপনার) (?:দিন|দিনকাল|আজকের দিন)(?:টা)? (?:কেমন (?:গেল|গেলো|যাচ্ছে|কাটলো|কাটল|ছিল))|(?:কী|কি) (?:খবর|অবস্থা)(?: তোমার| আপনার)?|(?:তুমি|আপনি) (?:খেয়েছো?|খাইছো|ঘুমাও)(?: কি)?|(?:আর )?(?:তুমি|আপনি|তোমার)"),
    ("lonely", r"(?:i (?:am|feel)|i am feeling)(?: \w+)?(?: \w+)? ?(?:lonely|alone)(?: .*)?|i (?:have|got) no(?:body| one| friends)(?: .*)?|nobody (?:loves|likes|understands|cares about|talks to) me(?: .*)?|i miss .+", r"(?:আমার |আমি )?(?:\S+ ){0,3}(?:একা|নিঃসঙ্গ)(?: একা)?(?: লাগে| লাগছে| হয়ে গেছি| আছি)?|আমার কেউ (?:নেই|নাই)|.+ মিস করছি|.+ কথা (?:খুব )?মনে পড়ছে"),
    ("sleepless", r"i (?:can not|could not|did not|do not) (?:get (?:any )?|fall a)?sleep(?: .*)?|.*\b(?:insomnia|sleepless)\b.*", r"(?:আমার )?(?:\S+ ){0,2}ঘুম (?:আসছে না|আসে না|আসতেছে না|হয়নি|হয় না|হচ্ছে না|হয় নাই)(?: .*)?"),
    ("sleepy", r"i am (?:\w+ )?sleepy(?: .*)?|good night(?: .*)?|i am going to (?:bed|sleep)(?: .*)?", r"(?:আমার )?(?:\S+ ){0,2}ঘুম (?:পাচ্ছে|আসছে|পাইছে)(?: .*)?|শুভ রাত্রি|গুড নাইট|ঘুমাতে যাচ্ছি"),
    ("theirs_ill", r"(?:my|our) [\w-]+(?: [\w-]+)? (?:(?:is|was|has been|got|fell)(?: (?:very|so|really|a bit|quite|still|feeling|seriously|also))* (?:sick|ill|unwell|not (?:feeling )?(?:very )?well|in (?:the )?hospital|in pain|injured|hurt)|has(?: got)? (?:a |the |an )?(?:\w+ )?(?:fever|cold|flu|headache|infection|covid|dengue|operation|surgery))(?: .*)?",
     r"(?:আমার |আমাদের )(?:মা|আম্মা|আম্মু|বাবা|আব্বা|আব্বু|ভাই|বোন|ছেলে|মেয়ে|স্ত্রী|বউ|স্বামী|নানা|নানি|নানু|দাদা|দাদি|বন্ধু|চাচা|মামা|খালা|ফুপু)(?:র|য়ের|ের|য়ের)? (?:\S+ ){0,3}?(?:অসুস্থ|জ্বর|হাসপাতালে|ব্যথা)(?: .*)?"),
    ("ill", r"(?:.*\b(?:headache|fever|a cold|flu|stomach ?ache|toothache|vomiting|dizzy)\b.*|i (?:am|feel|am feeling)(?: \w+)? (?:sick|ill|unwell|not well)(?: .*)?|my \w+(?: \w+)? (?:hurts?|aches?|is (?:hurting|aching|paining|sore))(?: .*)?|i am in pain.*)",
     r"(?:আমার |আমি )?(?:\S+ ){0,3}(?:মাথা ?ব্যথা|মাথা ধরেছে|মাথাব্যথা|জ্বর|পেট ব্যথা|দাঁত ব্যথা|ব্যথা|অসুস্থ|শরীর (?:ভালো নেই|খারাপ|ভালো না|ভাল না)|সর্দি|কাশি)(?: (?:করছে|আছে|হয়েছে|করে|লাগছে|আমি))*"),
    ("tired", r"(?:.*\b(?:tired|exhausted|worn out|burnt? out|drained|no energy)\b.*|(?:i had |it was |what )?(?:such )?(?:a |an )?(?:\w+ )?(?:long|hard|tough|rough|busy|hectic|terrible|bad|stressful) (?:day|week|night|time)(?: .*)?)", r"(?:আমি |আমার )?(?:\S+ ){0,4}(?:ক্লান্ত|টায়ার্ড|হাঁপিয়ে গেছি|অনেক চাপ|খুব চাপ|কাজের চাপ|চাপে আছি|টেনশন)(?: .*)?"),
    ("angry", r"(?:.*\b(?:angry|furious|annoyed|shouted at me|yelled at me|scolded me|fired me|insulted me|fought|fight with|argument|argued|cheated|lied to me|unfair)\b.*)", r".*(?:রাগ (?:লাগছে|হচ্ছে|উঠেছে)|মেজাজ খারাপ|বকা দিয়েছে|বকেছে|বকা খেয়েছি|ঝগড়া|অপমান|ঠকিয়েছে).*"),
    ("bored", r"(?:.*\b(?:bored|boring)\b.*|i have nothing to do(?: .*)?|there is nothing to do)", r"(?:আমার |আমি )?(?:\S+ ){0,2}(?:বোর|বোরিং|একঘেয়ে)(?: .*)?|(?:আমার )?কিছু করার নেই"),
    ("worried", r".*\b(?:worried|nervous|anxious|scared|afraid|stressed|stress|overwhelmed|tense|pressure|confused|panick(?:ing|ed))\b.*", r".*(?:চিন্তা (?:হচ্ছে|লাগছে)|চিন্তিত|চিন্তায় আছি|ভয় (?:লাগছে|পাচ্ছি|করছে)|দুশ্চিন্তা|নার্ভাস|স্ট্রেস).*"),
    ("sad", r"(?:.*\b(?:sad|unhappy|upset|depressed|crying|cried|heart ?broken|broke my heart|broke up|passed away|died|failed|lost (?:my|the|a)|not (?:happy|good|fine|okay|ok|great|feeling (?:good|well)))\b.*|i feel (?:bad|down|low|terrible|awful|horrible)(?: .*)?|life is hard.*)",
     r".*(?:মন(?:টা)? (?:টা |খুব |অনেক |ভীষণ |আজ |আজকে )*(?:খারাপ|ভালো নেই|ভালো না|ভাল নেই)|ভালো লাগছে না|ভাল লাগছে না|ভালো লাগতেছে না|ভালো নেই|কষ্ট (?:হচ্ছে|লাগছে|পাচ্ছি|পেয়েছি)|কান্না|মারা গেছে|মারা গেছেন|ফেল করেছি|হেরে গেছি|দুঃখ).*"),
    ("happy", r"(?:.*\b(?:happy|excited|great news|good news|promoted|promotion|passed (?:my|the)|we won|i won|got the job|got married|a baby|celebrat\w+|so proud|wonderful day|great day|good day|best day)\b.*|(?:i am|i feel|we are|all|everything is)(?: \w+)? (?:good|great|fine|well|okay|ok|alright|fantastic|amazing)(?: too| as well| today| now| thanks| thank you)*|"
              r"(?:my|our) (?:son|daughter|child|kid|baby|wife|husband|brother|sister|\w+)(?: \w+)? (?:started|finished|passed|won|graduated|got)\b.*)",
     r".*(?:খুব খুশি|অনেক খুশি|খুশির খবর|ভালো খবর|সুখবর|প্রমোশন|জিতেছি|জিতে গেছি|পাস করেছি|আনন্দ (?:লাগছে|হচ্ছে)|খুশি লাগছে).*|(?:আমি |আমার )?(?:\S+ )?(?:ভালো আছি|ভাল আছি|ভালো লাগছে|খুশি|আমিও ভালো|ভালোই আছি)(?: \S+)?|আমার (?:ছেলে|মেয়ে|বাচ্চা|ভাই|বোন).*(?:স্কুলে গেছে|শুরু করেছে|পেয়েছে|হয়েছে|জিতেছে)"),
    ("weather", r"(?:it is|it was|today is|the weather is|what a)(?: so| very| really| too| a)* (?:hot|cold|raining|rainy|cloudy|sunny|windy|humid|foggy|nice|lovely|beautiful)(?: .*)?|.*\b(?:it is raining|it rained|heavy rain)\b.*", r"(?:আজ |আজকে |বাইরে |এখন )*(?:খুব |অনেক |ভীষণ |প্রচণ্ড )*(?:গরম|ঠান্ডা|ঠাণ্ডা|শীত|বৃষ্টি|রোদ|কুয়াশা)(?: (?:পড়েছে|পড়ছে|হচ্ছে|লাগছে|আজ|আজকে|বাইরে))*"),
    ("agree", r"(?:(?:that is |you are |i think you are |yes )?(?:a )?(?:good (?:idea|point|advice)|right|correct|true|exactly|absolutely|of course|sure|interesting|makes sense|indeed|agreed|fair enough|i agree|i see|i understand|got it|oh i see|ah|wow|really|seriously|is that so|hmm+|oh|ah+|no way|cool|nice to know)(?: .{0,20})?|"
              r"that makes sense|i did not know that|i (?:do not know|have no idea|am not sure)(?: .*)?|maybe|perhaps|whatever|nothing|never mind that|not really|not much)",
     r"(?:হুম+|ও আচ্ছা|আচ্ছা|ও|ওহ|তাই|তাই নাকি|সত্যি|ঠিক বলেছো?|ঠিক বলেছেন|একদম|অবশ্যই|বুঝলাম|বুঝেছি|ভালো বুদ্ধি|জানি না|আমি জানি না|হয়তো|কিছু না|তেমন কিছু না|বাহ)"),
]
_WORLD = [(r"(?:tell|read|give|write|sing)(?: me| us)? (?:a|an|some|another|one|the)?(?: \w+){0,2} ?(?:story|stories|poem|song|fact|facts|advice|tip|tips|riddle|quote|motivation|suggestions?|ideas?|something (?:interesting|new|about .+))(?: .+)?|(?:motivate|advise|teach|inspire) me(?: .+)?|"
           r"(?:help me|explain|describe|translate|compare|define|suggest|recommend)\b.+|tell me about (?!my (?:day|tasks?|week|dues)\b)(?!tomorrow|today).+|give me (?:some )?(?:advice|motivation|ideas).*|i need (?:some )?(?:advice|motivation|help with my life).*|"
           r"what do you (?:think|suggest|recommend|say|advise)\b.*|"
           r"what would you (?:do|say|choose|suggest|recommend|advise|tell)\b.*|what (?:should|can|could|shall) i (?:say|tell|cook|eat|drink|wear|give|choose|watch|read|name|play|learn|write|make|gift)\b.*"),
          (r"(?:আমাকে )?(?:একটা |একটি |একটু |আরেকটা |কিছু |সুন্দর |ছোট |মজার )*(?:গল্প|কবিতা|গান|ধাঁধা|পরামর্শ|উপদেশ|বুদ্ধি|তথ্য|উক্তি)(?: (?:শোনাও|বলো|শোনান|বলুন|দাও|দিন|শুনাও|গাও|লেখো))+|.+ (?:সম্পর্কে|নিয়ে) (?:কিছু |আমাকে |একটু )*(?:বলো|বলুন|জানাও|বুঝিয়ে বলো)|.+ (?:বুঝিয়ে|ব্যাখ্যা) (?:দাও|বলো|করো)")]
_LIVE = (r"\b(?:weather|temperature|forecast|rain (?:today|tomorrow)|news|headlines?|price|prices|cost of|exchange rate|dollar rate|stock|score|who (?:won|is winning)|match (?:today|yesterday|result)|traffic|near me|nearby|nearest|open now|flight status|prayer times?|election|"
         r"latest|currently the|president|prime minister|sunrise|sunset)\b", r"আবহাওয়া|তাপমাত্রা|খবর|নিউজ|দাম|রেট|স্কোর|কে জিতেছে|কে জিতলো|ট্রাফিক|জ্যাম|কাছাকাছি|নামাজের সময়|আজান|প্রধানমন্ত্রী|রাষ্ট্রপতি|নির্বাচন|সূর্যোদয়|সূর্যাস্ত")
_GO_ON = (r"(?:and |but |so |ok |okay |then )*(?:(?:then |why |how |what )(?:not|so|else|then|about it|happened(?: next| then)?)|why|how|what|then what|and then|and|so|go on|continue|tell me more(?: about (?:it|that|this))?|what do you mean(?: by that)?|"
          r"what does (?:it|that) mean|like what|for example|such as|how come|how so|says who|explain(?: it| that)?)",
          r"(?:আর |তো |কিন্তু |তা )*(?:তারপর(?: (?:কী|কি|কী হলো|কি হলো|কী হবে|বলো))?|কেন|কেনো|কীভাবে|কিভাবে|কেমনে|আরও বলো|আরো বলো|আরেকটু বলো|আর কী|আর কি|মানে|মানে কী|মানে কি|এর মানে কী|যেমন|কী রকম|কেমন|বুঝিয়ে বলো|বলো)")
_LOOK_UP = (r"(?:please )?(?:look (?:it|that|this) up|google (?:it|that|this)|search (?:for )?(?:it|that|this)|look on google|ask google|check (?:it )?on google|search(?: on)? google)(?: on google| online| on the internet)?(?: please)?",
            r"(?:এটা |ওটা |সেটা )?(?:গুগলে|গুগল|ইন্টারনেটে|নেটে) ?(?:এ )?(?:(?:খুঁজে |সার্চ |একটু )?(?:দেখো|দেখুন|দাও|দিন|করো|করুন)|খোঁজো|খুঁজুন|খুঁজো|সার্চ)")
_OBLIGED = r"\b(?:have to|has to|need to|needs to|must|should|remind|do not forget|remember to|going to|will|want to|due|deadline|appointment|add|by (?:mon|tues|wednes|thurs|fri|satur|sun)day)\b"
_TALK_WORDS = set("""i you he she they it we me him them us that this there nobody somebody everyone everybody someone anyone who which is are was were am do does did not had has have can could will would should really very so because but if when never always
maybe perhaps think feel felt know believe hope wish yes no yeah oh wow hmm please sorry thanks lol""".split())
_KATHA = set(plain("""আমি আমার আমাকে আমরা আমাদের তুমি তোমার তোমাকে আপনি আপনার আপনাকে সে তার তাকে ও ওর ওকে ওরা তারা তাদের কেউ সবাই এটা ওটা সেটা না নেই ছিল ছিলাম ছিলো হলো হয়েছে গেছে গেছি আছে আছি লাগে লাগছে লাগলো করছে করছি করেছে করেছি বলেছে বলেছি বললো
বলছে খেয়েছি এসেছে এসেছি পেয়েছি দেখেছি মনে কেন যে কিন্তু কারণ যদি হয়তো মোটেও সত্যি হচ্ছে যাচ্ছে যাচ্ছি পড়ছে খুব অনেক ভীষণ""").split())
_KORTE_HOBE = plain(r"(?:হবে|লাগবে|দরকার|করব|করবো|যাব|যাবো|দেব|দেবো|দিব|দিবো|কিনব|কিনবো|মনে করিয়ে.*|যোগ করো|লিখে রাখো|দিও|দিয়ো|উচিত)$")


def _whole(pattern, text):
    return re.fullmatch(plain(pattern) if lang.of(pattern) == "bn" else pattern, text, re.I)


def _is(ways, text):
    bangla = lang.of(text) == "bn"
    raw = re.sub(r"[.!?।,]+", "", text).strip()
    return bool(_whole(ways[bangla], raw) or _whole(ways[bangla], tidy_bangla(text) if bangla else tidy(text)))


def is_go_on(text):
    """"Why?", "tell me more": it only means something after the last answer."""
    return _is(_GO_ON, text)


def tells(text):
    """"I have rice and eggs" tells something. "I need to buy rice" is something to do."""
    if lang.of(text) == "bn":
        return bool(re.match(r"(?:আমি|আমার|আমাদের|আমরা|সে|তার|ও|ওর)\s", text)) and not re.search(plain(r"হবে|লাগবে|দরকার|মনে করিয়ে|যোগ|লিখে রাখ"), text)
    return bool(re.match(r"(?:i|i'm|i've|i'd|we|my|our|he|she|they|it|it's|there)\b", text, re.I)) and not re.search(r"\b(?:need|have to|has to|must|remind|remember to|forget to|add|got to|gotta|should|due)\b", text, re.I)


def is_look_up(text):
    return _is(_LOOK_UP, text)


def read(text, now, first, theirs=False):
    """What kind of talk it is, or None. first is what the rules for tasks and errands made of it, theirs if it is about a task they really have."""
    bangla = lang.of(text) == "bn"
    said = tidy_bangla(text) if bangla else tidy(text)
    if first.kind in ("unknown", "add", "list", "about", "when", "help", "name", "done", "errand") and (found := _sum(text)) is not None:
        return Command("sum", found)
    if not said:
        return None
    shorter = said if bangla else simple(said)
    if first.kind not in ("yes", "no", "silence", "call_me", "tell", "recall", "my_name", "is_name", "thanks", "bye", "undo"):
        raw = re.sub(r"[.!?।]+$", "", text.strip())  # "can you" is no more than polite in other sentences, but not in these
        for kind, *ways in _ITSELF:
            if any(_whole(ways[bangla], s) for s in (said, shorter, raw)):
                return Command("itself", means=kind)
    sure = first.kind in ("unknown", "feeling", "praise", "wrong", "brief", "again", "errand", "undone") or first.kind in ("add", "list", "about", "when", "done", "place", "now", "hearing", "pending", "teach", "delete", "move")
    if not sure:
        return None
    if theirs:
        return None
    if _whole((r"(?:thanks|thank you)(?: so much| very much| a lot)? for .+", r".*ধন্যবাদ.*")[bangla], said):
        return Command("thanks")
    obliged = re.search(_KORTE_HOBE, said) if bangla else re.search(_OBLIGED, said, re.I)
    if not bangla and re.match(r"(?:so |and |then )?what (?:do|would) you (?:think|suggest|recommend|say|advise|do)\b", said, re.I):
        return Command("wonder", said)
    if not first.time and first.kind != "place":
        for mood, *ways in _MOODS:
            if obliged and mood != "listen":
                continue
            if any(_whole(ways[bangla], s) for s in (said, shorter)):
                return Command("talk", said, means=mood)
        if not obliged and any(_whole(_WORLD[bangla], s) for s in (said, shorter)) and first.kind not in ("errand", "delete", "move", "done"):
            return Command("wonder", shorter)
        if not obliged and first.kind == "unknown" and is_go_on(text):
            return Command("talk", said, means="more")
    if (not obliged or "ভাবছি" in said) and _is_news(text, shorter, first, now, bangla):
        return Command("talk", said, means="other")
    if first.kind == "feeling":
        return Command("talk", said, means="happy" if first.on else "sad")
    if first.kind == "praise":
        return Command("talk", said, means="praise")
    if first.kind == "unknown" and first.means == "question":
        return None if re.search(plain(_LIVE[bangla]), said, re.I) else Command("wonder", first.title or shorter)
    if (first.kind == "unknown" or first.kind == "add" and not first.time and not first.day and _is_told(said, bangla)) and not obliged and _is_talk(shorter, bangla):
        return Command("talk", said, means="other")
    return None


_ABOUT_SOMEONE = r"(?:i|we|my|our|he|she|they|it|there|the|this|that|today|yesterday|everybody|everyone|nobody|somebody|someone|people|last night)\b"
_NEWS_BN = plain(r"(?:আমি|আমরা|আমার|আমাদের|সে|তারা|ও|ওরা|উনি|তিনি|কেউ|সবাই|আজ|আজকে|আজকের|কাল|গতকাল|গত|এখন)\s")
_JUST_SO_BN = plain(r"(?<!আ)(?<!রয়ে)(?:ছে|ছি|ছেন|ছো)(?: না)?$|(?:ছিল|ছিলাম|ছিলেন|ছিলো|লাম|েনি|নি|হয় না|করে না|লাগে না|লাগে|পারি না|পারে না|খায় না|যায় না|আছেন|ভাবছি.*)$")
_FINISHED = r"\b(?:finish|complet|done\b|tick|mark)|শেষ|সম্পন্ন"


def _is_news(text, said, first, now, bangla):
    """Something that has happened, or how things are: "I was late for work today". Not a thing to do, and no task that is done."""
    if first.kind == "teach":  # "my father is in hospital" explains no word
        return re.match(r"(?:my|our) \w+ (?:is|are)\b", said, re.I) is not None and " mean" not in said
    if first.kind not in ("add", "done", "undone") or first.everything or re.search(_FINISHED, said, re.I):
        return False
    raw = re.sub(r"[.!?।]+$", "", text.strip())
    if bangla:
        return bool(re.match(_NEWS_BN, raw) and re.search(_JUST_SO_BN, raw) or "ভাবছি" in raw)
    low = " ".join(re.findall(r"[a-z']+", raw.lower().replace("’", "'")))
    if not re.match(_ABOUT_SOMEONE, low):
        return False
    if first.kind == "done":  # "I bought a new car" is news, and "I bought the milk" may be a task under another name
        return re.search(r"\b(?:an?|some|new|today|tonight|yesterday|this (?:morning|week|month)|last \w+|ago)\b", low) is not None or not low.startswith(("i ", "we "))
    if first.kind == "undone":
        return True
    if first.day and first.day > now.date():
        return False
    was = {"was", "were", "had", "did", "didn't", "went", "got", "came", "wasn't", "weren't"} & set(low.split()[1:7]) or any(past(w) and past(w) != w for w in low.split()[1:5])
    going_on = not first.time and re.search(r"(?:\b(?:am|is|are)|'m|'s|'re) (?:not |just |now |still )?\w+ing\b|n't\b|\bnot\b", low)
    return bool(was or going_on)


def _is_told(said, bangla):
    """"My son started school today" tells what was, "my flight is tomorrow" is something to remember."""
    if bangla:
        return re.search(plain(r"(?:ছে|ছি|লাম|লো|ছিল|ছিলাম|ছিলো|ছেন|লেন)$"), said) is not None
    words = re.findall(r"[a-z']+", said.lower())
    return bool({"was", "were", "had", "did", "went", "got"} & set(words[1:5])) or any(past(w) and past(w) != w for w in words[1:4]) and words[0] in ("i", "we", "my", "our", "he", "she", "they", "the", "it", "somebody", "someone")


def _is_talk(said, bangla):
    """A sentence, and not the name of a thing to do."""
    if bangla:
        return any(w in _KATHA for w in said.split()) or _is_told(said, True) and len(said.split()) > 1
    words = re.findall(r"[a-z']+", said.lower())
    return bool(set(words) & _TALK_WORDS) or len(words) > 2 and _is_told(said, False)


# ---------------------------------------------------------------- what to say

LINES = {
    "luck": ("Good luck! You are well prepared, and I'm on your side.", "I wish you all the best. Take a deep breath, it will go well."),
    "favour": ("Of course. What can I do for you?",),
    "apology": ("No problem at all. I'm not angry with you.", "Don't worry about it. Let's carry on."),
    "back": ("Welcome back! How was it?", "Welcome back! What can I do for you?"),
    "leaving": ("Take care on the way. I'll speak up when something is due.",),
    "lost": ("That happens to all of us. Tell me what is on your mind, and we'll take it one step at a time.", "Let's start small. What is the one thing that worries you most?"),
    "listen": ("Of course. I'm listening.", "Yes, tell me. I'm all ears."),
    "scold": ("I'm sorry. Tell me what I got wrong, and I'll try to do better.", "I'm sorry about that. Please say it once more in other words, and I'll listen carefully."),
    "love": ("That's so kind of you. I'm always here for you.", "You make me happy. I'm glad we talk."),
    "laugh": ("I'm glad that made you laugh!", "It's good to hear you laugh."),
    "chatty": ("Of course, I'd love to. How was your day?", "Yes, let's talk! What is on your mind?", "Sure. Tell me something about yourself."),
    "you": ("I'm here, keeping an eye on your tasks. And you, what are you up to?", "My day is good, thank you. How is yours going?"),
    "lonely": ("I'm sorry to hear that. I'm here with you. Is there somebody you would like to call?", "That is a hard feeling. You can always talk to me. Who would you like to see again?"),
    "sleepless": ("I'm sorry to hear that. Put the phone away, breathe slowly, and think of a quiet place. What is keeping you awake?", "I'm sorry. A warm drink and a dark room can help. Is something on your mind?"),
    "sleepy": ("Then have a good rest. I'll keep an eye on everything.", "Sleep well! I'll speak up when something is due."),
    "theirs_ill": ("I'm sorry to hear that. I hope for a quick recovery. Tell me if I should remind you of medicine or the doctor.",),
    "ill": ("I'm sorry to hear that. Drink some water and take a rest. If it gets worse, please see a doctor.", "Oh no. I hope you feel better soon. Have you taken anything for it?"),
    "tired": ("That sounds like a lot. Take a little rest, you have earned it.", "I understand. Sit down for a moment and rest. What made it so hard?"),
    "angry": ("That is not nice, and I understand that it hurts. What happened?", "I'm sorry that happened to you. Do you want to tell me about it?"),
    "bored": ("How about a joke? Or tell me what you enjoy doing.", "Then let's do something about it. A walk, some music, or shall I tell you a joke?"),
    "worried": ("I understand. Tell me what worries you most, and we'll look at it step by step.", "Take a slow breath. Most things look smaller once they are written down. What is it about?"),
    "sad": ("I'm sorry to hear that. Do you want to tell me what happened?", "I'm sorry. I'm here, and I'm listening. What makes you feel this way?"),
    "happy": ("That's good to hear! Tell me more.", "That's good to hear, and it makes me happy too! What made it so good?"),
    "praise": ("Thank you! I'm glad to help.", "Thank you, that means a lot to me."),
    "weather": ("Is it? Then take good care of yourself today.", "I can't look outside, so thank you for telling me. How do you like it?"),
    "agree": ("Good. Is there anything else on your mind?", "I see. What would you like to talk about?", "All right. I'm here if you want to tell me more."),
    "more": ("That is all I can say about it by myself. What do you think?", "I don't know more about it by myself. How do you see it?"),
    "other": ("I see. Tell me more about it.", "I'm listening, go on.", "Thank you for telling me. What matters most to you about it?", "I understand. Is there something I can do for you about it?"),
    "topic": ("Tell me more about {topic}.", "What is on your mind when you think of {topic}?"),
    "unfunny": ("Sorry, that was a weak one. Say “another one”, and I'll try a better one.",),
    "opinion": ("That is yours to decide, but let's think it through. What speaks for it, and what holds you back?", "I can't decide that for you, but I can think along. What is the best that could come of it, and what the worst?"),
    "ideas": ("Let's think about it together. What comes to your mind first? I can write it all down for you.", "Good question. Tell me what you have in mind so far, and I'll make a list of it."),
}
ITSELF = {
    "favourite": "I like yellow, like a bolt of lightning, and I like a list that is all ticked off. What about you? Tell me, and I'll remember it.",
    "memory": "Yes. Tell me about yourself, or say “remember that”, and I'll keep it on this phone.",
    "maker": "I belong to the app Task Manager. In Settings, under About, you can see who made it.",
    "robot": "I'm no person. I'm Bolt, the assistant in your phone, but you can talk to me like a friend.",
    "age": "I'm quite new, and I learn something from you every day.",
    "tongues": "Yes. You can talk to me in Bangla or English, and I answer in the same language.",
    "home": "I live here in your phone, together with your tasks.",
    "internet": "I work without internet. What you tell me stays on this phone.",
}
JOKES = (
    "Why did the bicycle fall over? Because it was two tired.",
    "What do you call a bear with no teeth? A gummy bear.",
    "I told my computer I needed a break. Now it won't stop sending me holiday pictures.",
    "Why don't eggs tell jokes? They would crack each other up.",
    "The teacher asked: why are you late? The boy said: because of the sign that says, school ahead, go slow.",
    "What did one wall say to the other? I'll meet you at the corner.",
    "Why did the clock go to the doctor? It had too much time on its hands.",
    "I asked the librarian for a book about being late. She said: it should have been back last week.",
    "Why did the scarecrow get a prize? He was outstanding in his field.",
    "My phone says I walk too little. I told it that it could walk too, if it had legs.",
    "What is a cat's favourite colour? Purr-ple.",
    "Doctor, I keep forgetting things. Since when? Since when what?",
)
KOUTUK = tuple(plain(j) for j in (
    "শিক্ষক: তুমি দেরি করে এলে কেন? ছাত্র: স্যার, রাস্তায় লেখা ছিল, সামনে স্কুল, ধীরে চলুন।",
    "ডাক্তার: আপনার ওষুধ কেমন কাজ করছে? রোগী: খুব ভালো, বোতলের গায়ে লেখা ছিল ঠান্ডা জায়গায় রাখুন, তাই ফ্রিজেই রেখে দিয়েছি।",
    "মা: পরীক্ষা কেমন হলো? ছেলে: প্রশ্ন সহজ ছিল মা, শুধু উত্তরগুলো কঠিন ছিল।",
    "শিক্ষক: বলো তো, পানিতে বাস করে এমন পাঁচটি প্রাণীর নাম। ছাত্র: মাছ, আর মাছের মা, বাবা, ভাই, বোন।",
    "এক বন্ধু: তোর ঘড়িতে কয়টা বাজে? আরেক বন্ধু: জানি না, ঘড়িটা তো বাজে না, চুপচাপ চলে।",
    "বাবা: এত রাত পর্যন্ত জেগে আছিস কেন? ছেলে: বাবা, ঘুমের জন্য অপেক্ষা করছি, এখনো আসেনি।",
    "শিক্ষক: তোমার বাড়ির কাজ কোথায়? ছাত্র: স্যার, বাড়ির কাজ তো বাড়িতেই থাকে।",
    "রোগী: ডাক্তার সাহেব, আমি সব ভুলে যাই। ডাক্তার: কবে থেকে? রোগী: কী কবে থেকে?",
    "এক লোক দোকানে: ভাই, আয়না আছে? দোকানদার: আছে। লোক: একটু দেখান তো, আজ আমাকে কেমন লাগছে।",
))

FACTS = (
    "Honey hardly ever goes bad. It holds so little water that germs cannot live in it.",
    "An octopus has three hearts, and its blood is blue.",
    "A day on Venus is longer than its year. It turns so slowly that it is round the sun before it is round itself.",
    "For a botanist a banana is a berry, and a strawberry is not.",
    "The Sundarbans is the largest mangrove forest in the world, and the tigers that live there are good swimmers.",
    "The beach of Cox's Bazar is about 120 kilometres long. It is one of the longest natural sand beaches in the world.",
    "Sharks are older than trees. They have been in the sea for more than 400 million years.",
    "Lightning heats the air around it to about five times the heat of the surface of the sun.",
    "Your heart beats about a hundred thousand times a day, and you never have to remind it.",
    "The light of the sun needs about eight minutes to reach us, so we always see it as it was eight minutes ago.",
)
TOTHYO = tuple(plain(x) for x in (
    "মধু সহজে নষ্ট হয় না। এতে পানি এত কম থাকে যে জীবাণু বাঁচতে পারে না।",
    "অক্টোপাসের তিনটি হৃৎপিণ্ড আছে, আর তার রক্তের রং নীল।",
    "শুক্র গ্রহের এক দিন তার এক বছরের চেয়েও লম্বা, কারণ গ্রহটি নিজের চারপাশে খুব ধীরে ঘোরে।",
    "সুন্দরবন পৃথিবীর সবচেয়ে বড় ম্যানগ্রোভ বন, আর সেখানকার বাঘ খুব ভালো সাঁতার কাটে।",
    "কক্সবাজার সমুদ্র সৈকত প্রায় ১২০ কিলোমিটার লম্বা। এটি পৃথিবীর দীর্ঘতম প্রাকৃতিক বালুর সৈকতগুলোর একটি।",
    "হাঙর গাছের চেয়েও পুরোনো। চল্লিশ কোটি বছরেরও বেশি সময় ধরে তারা সমুদ্রে আছে।",
    "আপনার হৃৎপিণ্ড দিনে প্রায় এক লাখ বার স্পন্দিত হয়, আর তাকে কখনো মনে করিয়ে দিতে হয় না।",
    "সূর্যের আলো আমাদের কাছে আসতে প্রায় আট মিনিট লাগে, তাই আমরা সব সময় আট মিনিট আগের সূর্য দেখি।",
))
STORIES = (
    "A thirsty crow found a jug with only a little water at the bottom. It could not reach it. So it dropped in one small stone, and then another, until the water stood at the top. It drank and flew away. Small steps bring you there too.",
    "A hare laughed at a slow tortoise, so they ran a race. The hare was far ahead and lay down to sleep. The tortoise just kept walking. When the hare woke up, the tortoise was already there. Going on beats being fast.",
    "A lion caught a mouse and let it go again, laughing at the thought that it could ever help him. Later he was caught in a net. The mouse came and bit through the ropes, one by one. Nobody is too small to be a friend.",
    "An old father gave each of his sons a stick to break, and they did it easily. Then he tied the sticks together, and not one of them could break the bundle. Alone you are a stick, he said. Together you are strong.",
)
GOLPO = tuple(plain(x) for x in (
    "এক তৃষ্ণার্ত কাক একটা কলসি পেল, কিন্তু পানি ছিল একেবারে তলায়। সে একটা একটা করে নুড়ি ফেলতে লাগল। পানি আস্তে আস্তে উপরে উঠে এল, আর কাক পেট ভরে পানি খেয়ে উড়ে গেল। ছোট ছোট চেষ্টাতেই বড় কাজ হয়।",
    "খরগোশ কচ্ছপকে দেখে হাসত, তাই একদিন দুজনে দৌড়ের পাল্লা দিল। খরগোশ অনেক এগিয়ে গিয়ে ঘুমিয়ে পড়ল। কচ্ছপ থামল না, হাঁটতেই থাকল। খরগোশের ঘুম ভাঙার আগেই কচ্ছপ পৌঁছে গেল। লেগে থাকলেই জয় হয়।",
    "এক সিংহ একটা ইঁদুর ধরে আবার ছেড়ে দিল। পরে সিংহ নিজেই জালে আটকা পড়ল। সেই ইঁদুর এসে দাঁত দিয়ে একটা একটা করে দড়ি কেটে তাকে বাঁচাল। কেউই এত ছোট নয় যে বন্ধু হতে পারে না।",
    "এক বৃদ্ধ বাবা ছেলেদের একটা করে লাঠি ভাঙতে দিলেন, সবাই সহজেই ভাঙল। তারপর লাঠিগুলো একসাথে বেঁধে দিলেন, তখন কেউ আর ভাঙতে পারল না। বাবা বললেন, একসাথে থাকলে তোমাদের কেউ হারাতে পারবে না।",
))
ADVICE = (
    "Do the hardest thing first, while you are still fresh. After that the rest of the day feels light.",
    "When something seems too big, work on it for only five minutes. Starting is the hard part, and going on comes by itself.",
    "Before you sleep, name the three things that matter tomorrow. You can tell them to me, and I'll remind you.",
    "You don't have to do it all today. One small step that is done is worth more than a big plan that waits.",
    "Rest is a part of the work. Take a short walk or a glass of water, and come back with a clear head.",
    "Don't measure yourself against others. Look at where you were a year ago, and you will see how far you have come.",
)
UPODESH = tuple(plain(x) for x in (
    "সবচেয়ে কঠিন কাজটা আগে করুন, যখন মন তাজা থাকে। তারপর বাকি দিনটা হালকা লাগবে।",
    "কোনো কাজ খুব বড় মনে হলে মাত্র পাঁচ মিনিট করুন। শুরু করাটাই কঠিন, বাকিটা আপনাতেই এগোয়।",
    "ঘুমানোর আগে কালকের সবচেয়ে জরুরি তিনটা কাজ ঠিক করুন। আমাকে বললে আমি মনে করিয়ে দেব।",
    "সব আজকেই করতে হবে না। যে বড় পরিকল্পনা পড়ে থাকে, তার চেয়ে ছোট একটা কাজ শেষ করা অনেক ভালো।",
    "বিশ্রামও কাজের অংশ। একটু হাঁটুন, এক গ্লাস পানি খান, তারপর পরিষ্কার মাথা নিয়ে ফিরে আসুন।",
))
SONGS = (
    "I'm no singer, but here is a little one. “Morning comes, the list is long, hum along, it's just a song. One thing now and then one more, soon there's nothing left in store.”",
    "Let me try. “Rain on the roof and tea in the cup, one small task and the day looks up. Put it down and let it go, I will tell you when to know.”",
)
GAAN = tuple(plain(x) for x in (
    "গানের গলা আমার নেই, তবু শুনুন। “সকাল এলো, কাজ যে মেলা, একটা একটা করেই খেলা। একটা শেষে আরেক ধরি, সন্ধ্যা হলে গল্প করি।”",
    "চেষ্টা করে দেখি। “বৃষ্টি পড়ে টিনের চালে, চা জুড়ায় যে কথার তালে। ছোট্ট কাজটা আগে সারো, তারপরে গান যতই ধরো।”",
))
TOLD = {"song": (SONGS, GAAN), "joke": (JOKES, KOUTUK), "story": (STORIES, GOLPO), "fact": (FACTS, TOTHYO), "advice": (ADVICE, UPODESH)}


def lines(mood):
    return [t(line) for line in LINES[mood]]


def told(kind):
    """The jokes, or the stories, in the language that is spoken."""
    return TOLD[kind][lang.current() == "bn"]
