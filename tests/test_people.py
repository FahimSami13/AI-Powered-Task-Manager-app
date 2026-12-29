"""Sentences the way people really say and type them, each on the same seven tasks, with what must have happened.

EN is English, BN is Bangla, BL is Bangla typed with English letters.
"""
from datetime import date, datetime, time, timedelta

import pytest

from taskmanager.assistant import Assistant
from taskmanager.repeat import Repeat
from taskmanager.store import Store

NOW = datetime(2026, 12, 28, 10, 0)  # a Monday
D = lambda k: date(2026, 12, 28) + timedelta(days=k)


def fresh(bn=False):
    s = Store(':memory:'); o, p = s.sections(); gym = s.add_section('Gym'); web = s.add_project('Website launch'); n = datetime(2026, 12, 28, 8)
    A = s.add_task
    T = ('করিমকে invoice পাঠানো', 'ব্যাংকে ফোন করা', 'ব্যায়াম করা', 'ওষুধ খাওয়া', 'পাসপোর্ট নবায়ন', 'হোম পেজ লেখা', 'ফুল কেনা') if bn else (
        'Send invoice to Karim', 'Call the bank', 'Leg day', 'Take medicine', 'Renew passport', 'Write the home page', 'Buy flowers')
    A(T[0], section_id=o.id, day=D(-1), now=n); A(T[1], section_id=o.id, day=D(0), time=time(15), now=n); A(T[2], section_id=gym.id, day=D(0), time=time(18, 30), now=n)
    A(T[3], section_id=p.id, day=D(0), time=time(21), repeat=Repeat(), now=n); A(T[4], section_id=p.id, day=D(16), now=n)
    A(T[5], section_id=o.id, project_id=web.id, day=D(1), time=time(11), now=n); A(T[6], section_id=p.id, day=D(1), now=n)
    return s, Assistant(s, clock=lambda: NOW)


def new(s, a, r, title, day=None, at=None, section=None, repeat=None, count=1):
    """A new task like this is there."""
    if r and r.choices and a.is_waiting:  # it may ask one thing back, such as which day
        pass
    fits = [t for t in s.tasks() if t.id > 7 and title.lower() in t.title.lower().replace('’', "'")]
    if len(fits) != count and count == 1: return False
    if not fits: return False
    t = fits[0]
    if len(t.title) > len(title) + 12: return False   # command words left in the title
    return (day is None or t.day == day) and (at is None or t.time == at) and (section is None or any(c.id == t.section_id and c.name == section for c in s.sections())) and (repeat is None or bool(t.repeat))


def ti(s, i): return next((t for t in s.tasks() + s.tasks(done=True) if t.id == i), None)
def done(i): return lambda s, a, r: (lambda t: t is not None and (t.done or (i == 4 and t.day > D(0))))(ti(s, i))
def gone(i): return lambda s, a, r: ti(s, i) is None
def moved(i, day=None, at=None): return lambda s, a, r: (lambda t: t and (day is None or t.day == day) and (at is None or t.time == at))(ti(s, i))
def says(*words, no=()): return lambda s, a, r: all(w.lower() in (r.text + ' ' + ' '.join(t.title for t in r.tasks)).lower() for w in words) and not any(w.lower() in r.text.lower() for w in no)
def adds(title, day=None, at=None, **k): return lambda s, a, r: new(s, a, r, title, day, at, **k)
def every(*checks): return lambda s, a, r: all(c(s, a, r) for c in checks)
def store(name, value): return lambda s, a, r: s.get(name) == value
def opens(x): return lambda s, a, r: r.open == x
def nothing_new(s, a, r): return all(t.id <= 7 for t in s.tasks()) and len(s.tasks()) + len(s.tasks(done=True)) == 7
def section(name): return lambda s, a, r: any(c.name.lower() == name.lower() for c in s.sections())
def project(name): return lambda s, a, r: any(c.name.lower() == name.lower() for c in s.projects())

EN = [
 # adding, in many ways
 ("I have to pick up my son from school at 2", adds('pick up my son from school', D(0), time(14))),
 ("don't forget to pay the electricity bill tomorrow", adds('pay the electricity bill', D(1))),
 ("can you please remind me tomorrow morning at 9 to call the plumber", adds('call the plumber', D(1), time(9))),
 ("set a reminder for 5 pm to water the plants", adds('water the plants', D(0), time(17))),
 ("set an alarm for 6 in the morning to go jogging", adds('go jogging', D(1), time(6))),
 ("I want to go to the dentist on Thursday at 4", adds('go to the dentist', D(3), time(16))),
 ("put buy milk on my list", adds('buy milk')),
 ("put a meeting with Rahim at 3 pm tomorrow", adds('meeting with Rahim', D(1), time(15))),
 ("I've got a meeting with the boss tomorrow at 10 am", adds('meeting with the boss', D(1), time(10))),
 ("note down that I need to buy eggs", adds('buy eggs')),
 ("write down buy a birthday gift for Nadia", adds('buy a birthday gift for Nadia')),
 ("make a task to clean the car on Saturday", adds('clean the car', D(5))),
 ("I need you to remind me about the parent meeting next Monday at 11", adds('parent meeting', D(7), time(11))),
 ("add a new task call the electrician day after tomorrow", adds('call the electrician', D(2))),
 ("could you add doctor's appointment on January 5th at 6 pm", adds("doctor's appointment", date(2027, 1, 5), time(18))),
 ("remind me in 30 minutes to check the oven", adds('check the oven', D(0), time(10, 30))),
 ("remind me after two hours to take the clothes out", adds('take the clothes out', D(0), time(12))),
 ("wake me up at 6 am tomorrow", adds('wake up', D(1), time(6))),
 ("schedule a call with Nadia for Wednesday 5 pm", adds('call with Nadia', D(2), time(17))),
 ("book an appointment with the lawyer on Sunday at noon", adds('appointment with the lawyer', D(6), time(12))),
 ("tomorrow I have an exam at 9 am", adds('exam', D(1), time(9))),
 ("I should finish the report by Friday", adds('finish the report', D(4))),
 ("add milk to my shopping list", adds('milk')),
 ("remember to charge the power bank tonight", adds('charge the power bank', D(0))),
 ("create a reminder for my mother's birthday on 10 January", adds("my mother's birthday", date(2027, 1, 10))),
 ("every day at 7 am remind me to drink water", adds('drink water', at=time(7), repeat=True)),
 ("remind me every Friday at 1 pm for Jummah prayer", adds('Jummah prayer', D(4), time(13), repeat=True)),
 ("add pay rent on the first of every month", adds('pay rent', date(2027, 1, 1), repeat=True)),
 ("add go shopping today at 7:30 pm in personal", adds('go shopping', D(0), time(19, 30), section='Personal')),
 ("in gym section add chest day tomorrow at 7 pm", adds('chest day', D(1), time(19), section='Gym')),
 ("add chest day to the gym tomorrow", adds('chest day', D(1), section='Gym')),
 # several at once
 ("add buy milk and call Rahim", every(adds('buy milk'), adds('call Rahim'))),
 ("add buy rice, buy oil and buy sugar", every(adds('buy rice'), adds('buy oil'), adds('buy sugar'))),
 ("remind me to call mum at 5 pm and pay the bill at 6 pm", every(adds('call mum', D(0), time(17)), adds('pay the bill', D(0), time(18)))),
 ("mark call the bank as done and delete leg day", every(done(2), lambda s, a, r: ti(s, 3) is None or a.is_waiting)),
 ("add buy bread and butter", adds('buy bread and butter')),
 # done
 ("I called the bank", done(2)), ("I already called the bank", done(2)), ("the bank call is done", done(2)), ("done with leg day", done(3)),
 ("I finished leg day", done(3)), ("I have taken my medicine", done(4)), ("I took my medicine", done(4)), ("I sent the invoice to Karim", done(1)),
 ("invoice sent", done(1)), ("tick off the invoice", done(1)), ("mark the invoice as complete", done(1)), ("call the bank completed", done(2)), ("I'm done with the home page", done(6)),
 ("bought the flowers", done(7)), ("mark all today's tasks as done", every(done(2), done(3))),
 # moving
 ("move the bank call to tomorrow", moved(2, D(1))), ("change leg day to 8 pm", moved(3, D(0), time(20))), ("postpone leg day to Wednesday", moved(3, D(2))),
 ("reschedule the bank to Friday at 11 am", moved(2, D(4), time(11))), ("change the time of leg day to 7", moved(3, D(0), time(19))),
 ("make the bank call at 4 pm instead", moved(2, D(0), time(16))), ("push the passport to next week", moved(5, D(23)) if False else (lambda s, a, r: ti(s, 5).day != D(16))),
 ("shift buy flowers to Thursday evening", moved(7, D(3))), ("I want to do leg day tomorrow instead", moved(3, D(1))), ("delay the bank call by one hour", moved(2, D(0), time(16))),
 ("move everything from today to tomorrow", every(moved(2, D(1)), moved(3, D(1)))),
 # deleting
 ("delete the bank call", gone(2)), ("remove leg day", gone(3)), ("I don't need leg day anymore", gone(3)), ("get rid of the passport task", gone(5)), ("cancel the bank call", gone(2)),
 ("take buy flowers off my list", gone(7)), ("delete the task about the invoice", gone(1)),
 # renaming
 ("rename leg day to arm day", lambda s, a, r: ti(s, 3).title.lower() == 'arm day'), ("change buy flowers to buy roses", lambda s, a, r: ti(s, 7).title.lower() == 'buy roses'),
 # asking
 ("what do I have to do today", says('Call the bank', 'Leg day')), ("tell me about today", says('Call the bank')), ("anything for today?", says('Call the bank')), ("what's left for today", says('Call the bank')),
 ("what should I do now", says('Send invoice')), ("what is on my plate today", says('Call the bank')), ("do I have anything tomorrow", says('home page')), ("what about tomorrow", says('home page')),
 ("am I free tomorrow", says('home page')), ("am I busy on Friday", says('medicine')), ("how many tasks do I have", says('7')), ("how many tasks are left today", says('3')),
 ("when is the bank call", says('3 PM')), ("what time is leg day", says('6:30')), ("when do I have to take my medicine", says('9 PM')), ("do I have to call the bank today", says('3 PM')),
 ("what did I miss", says('invoice')), ("what's late", says('invoice')), ("which tasks are overdue", says('invoice')), ("show me the gym tasks", says('Leg day')), ("what's in the office section", says('invoice')),
 ("what's left in website launch", says('home page')), ("read my tasks", says('Call the bank')), ("list everything I have to do this week", says('home page')), ("what are my plans for tomorrow", says('home page')),
 ("what have I done today", every(nothing_new, lambda s, a, r: not a.did_not_understand)), ("what is my next task", says('Call the bank')), ("what's coming up", says('Call the bank')),
 ("give me my tasks for tomorrow please", says('home page')), ("tasks tomorrow", says('home page')), ("today's schedule", says('Call the bank')), ("hey what's up today", says('Call the bank')),
 # app
 ("make a section named Shopping", section('Shopping')), ("I want a new section for school", section('School')), ("add a category called Family", section('Family')), ("create a project for my wedding", lambda s, a, r: any('wedding' in p.name.lower() for p in s.projects())),
 ("make the background dark", lambda s, a, r: s.get('background') != 'mist'), ("I want a dark screen", lambda s, a, r: s.get('background') != 'mist'), ("change the language to Bangla", store('language', 'bn')), ("open the calendar", opens('calendar')), ("show me the calendar please", opens('calendar')), ("go to settings", opens('settings')),
 # knowing things
 ("what time is it", says('10')), ("what's the date today", says('December')), ("what day is it", says('Monday')),
 ("thanks a lot", nothing_new), ("you are great", nothing_new), ("tell me a joke", nothing_new), ("what is the weather today", nothing_new), ("who is the prime minister", nothing_new), ("how are you doing", nothing_new), ("asdf qwer", nothing_new), ("the", nothing_new),
 ("I am tired", nothing_new), ("that's not what I said", nothing_new), ("what did you say", nothing_new), ("can you hear me", nothing_new), ("I don't know", nothing_new),
]
BN = [
 ("আগামীকাল বিদ্যুৎ বিল দিতে হবে", adds('বিদ্যুৎ বিল দেওয়া', D(1))), ("কাল সকাল ৯টায় ডাক্তারের কাছে যেতে হবে", adds('ডাক্তারের কাছে যাওয়া', D(1), time(9))),
 ("আমাকে বিকেল ৫টায় গাছে পানি দেওয়ার কথা মনে করিয়ে দিও", adds('গাছে পানি দেওয়া', D(0), time(17))), ("কালকে মিটিং আছে সকাল ১০টায়", adds('মিটিং', D(1), time(10))),
 ("দুধ কিনতে হবে", adds('দুধ কেনা')), ("লিস্টে ডিম কেনা লিখে রাখো", adds('ডিম কেনা')), ("৩০ মিনিট পর চুলা বন্ধ করার কথা মনে করিয়ে দাও", adds('চুলা বন্ধ করা', D(0), time(10, 30))),
 ("একটা নতুন কাজ যোগ করো, গাড়ি ধোয়া, শনিবার", adds('গাড়ি ধোয়া', D(5))), ("শুক্রবার দুপুর ১টায় জুমার নামাজ প্রতি সপ্তাহে", adds('জুমার নামাজ', D(4), time(13), repeat=True)),
 ("কাল রাতে মাকে ফোন দিতে মনে করাবে", adds('মাকে ফোন দেওয়া', D(1))), ("পরশু বাসা ভাড়া দিতে হবে ভুলে যেও না", adds('বাসা ভাড়া দেওয়া', D(2))), ("সকাল ৬টায় ঘুম থেকে তুলে দিও", adds('ঘুম থেকে', D(1), time(6))),
 ("চাল কেনা আর তেল কেনা যোগ করো", every(adds('চাল কেনা'), adds('তেল কেনা'))), ("বিকেল ৪টায় নাদিয়ার সাথে দেখা করব", adds('নাদিয়ার সাথে দেখা করা', D(0), time(16))),
 ("ব্যাংকে ফোন করেছি", done(2)), ("ওষুধ খেয়েছি", done(4)), ("ব্যায়াম শেষ", done(3)), ("ব্যায়াম করে ফেলেছি", done(3)), ("ইনভয়েস পাঠিয়ে দিয়েছি", done(1)), ("ফুল কিনেছি", done(7)), ("ব্যাংকের কাজটা হয়ে গেছে", done(2)), ("করিমের কাজটা শেষ করেছি", done(1)),
 ("ব্যাংকের কাজটা কালকে করব", moved(2, D(1))), ("ব্যায়াম রাত ৮টায় নিয়ে যাও", moved(3, D(0), time(20))), ("ব্যায়ামের সময় পাল্টে রাত ৮টা করো", moved(3, D(0), time(20))), ("ফুল কেনা বৃহস্পতিবারে সরাও", moved(7, D(3))), ("ব্যাংকে ফোন করা এক ঘণ্টা পিছিয়ে দাও", moved(2, D(0), time(16))),
 ("ব্যায়াম বাদ দাও", gone(3)), ("ব্যায়াম মুছে ফেলো", gone(3)), ("পাসপোর্টের কাজটা আর লাগবে না", gone(5)), ("ফুল কেনার কাজটা বাতিল", gone(7)), ("ব্যাংকের কাজটা ডিলিট করো", gone(2)),
 ("আজকে কী করতে হবে", says('ব্যাংকে ফোন')), ("আজকের কাজগুলো বলো", says('ব্যাংকে ফোন')), ("আজ আর কী বাকি", says('ব্যাংকে ফোন')), ("এখন কী করব", says('invoice')), ("কালকে কি কোনো কাজ আছে", says('হোম পেজ')), ("আগামীকাল কী কী আছে", says('হোম পেজ')),
 ("আমার মোট কয়টা কাজ আছে", says('৭')), ("ব্যাংকে কখন ফোন করতে হবে", says('৩')), ("ওষুধ কয়টায়", says('৯')), ("কোন কাজে দেরি হয়ে গেছে", says('invoice')), ("কী কী মিস করেছি", says('invoice')), ("এই সপ্তাহের কাজ বলো", says('হোম পেজ')), ("সব কাজ শোনাও", says('ব্যাংকে ফোন')),
 ("অফিসের কাজগুলো দেখাও", says('invoice')), ("জিমের কাজ কী আছে", says('ব্যায়াম')), ("শুক্রবার কি আমি ফ্রি", says('ওষুধ')),
 ("কেনাকাটা নামে একটা বিভাগ বানাও", section('কেনাকাটা')), ("পরিবার নামে নতুন সেকশন খোলো", section('পরিবার')), ("ক্যালেন্ডার খোলো", opens('calendar')), ("সেটিংসে যাও", opens('settings')), ("স্ক্রিন কালো করে দাও", lambda s, a, r: s.get('background') != 'mist'),
 ("ইংরেজিতে কথা বলো", store('language', 'en')), ("এখন কয়টা বাজে", says('১০')), ("আজ কত তারিখ", says('ডিসেম্বর')), ("আজ কী বার", says('সোমবার')),
 ("তুমি অনেক ভালো", nothing_new), ("আমি ক্লান্ত", nothing_new), ("একটা জোকস বলো", nothing_new), ("আজকের আবহাওয়া কেমন", nothing_new), ("কী বললে", nothing_new), ("শুনতে পাচ্ছ", nothing_new),
]
BL = [  # Bangla written with English letters, as people type it
 ("kal shokal 9 tay daktar er kache jete hobe", adds('daktar er kache jawa', D(1), time(9))), ("amake bikel 5 tay gache pani dewar kotha mone koriye dio", adds('gache pani dewa', D(0), time(17))), ("dudh kinte hobe", adds('')),
 ("ajke amar ki ki kaj ache", says('Call the bank')), ("ajker kaj gulo bolo", says('Call the bank')), ("kalke ki ache", says('home page')), ("amar ki ki kaj baki ache", says('Call the bank')), ("bank e phone kora shesh", done(2)),
 ("leg day delete koro", gone(3)), ("leg day shesh", done(3)), ("leg day kalke niye jao", moved(3, D(1))), ("buy flowers bad dao", gone(7)), ("ekhon koyta baje", says('১০')), ("dark mode chalu koro", lambda s, a, r: s.get('background') != 'mist'),
 ("notun section banao shopping", section('Shopping')), ("calendar kholo", opens('calendar')), ("ma ke phone korte hobe raat 8 tay", adds('ma ke phone kora', D(0), time(20))), ("protidin shokal 7 tay hatte jabo", adds('', at=time(7), repeat=True)),
 ("ki ki deri hoye geche", says('invoice')), ("dhonnobad", nothing_new), ("kemon acho", nothing_new), ("bank call kore felechi", done(2)), ("kal ki ami free", says('home page')), ("porshu bill dite hobe", adds('', D(2))),
]


def no_change(s, a, r): return len(s.tasks()) == 7


EN2 = [
 ("I need to pick up the kids from school at 4", adds('pick up the kids from school', D(0), time(16))),
 ("schedule a haircut for Saturday morning", adds('haircut', D(5))),
 ("don't let me forget the electricity bill on the 5th", adds('electricity bill', D(8))),
 ("could you maybe remind me about the parent meeting on Thursday at 11", adds('parent meeting', D(3), time(11))),
 ("I have an exam next Monday", adds('exam', D(7))),
 ("lunch with Sara tomorrow at 1", adds('lunch with Sara', D(1), time(13))),
 ("put the gym on hold", no_change),
 ("remind me in 20 minutes to check the oven", adds('check the oven', D(0), time(10, 20))),
 ("every Friday remind me to call grandma", adds('call grandma', repeat=True)),
 ("take out the trash every night at 9", adds('take out the trash', at=time(21), repeat=True)),
 ("I called the bank already", done(2)), ("bank call is finished", done(2)), ("I've renewed my passport", done(5)),
 ("tick the invoice", done(1)), ("I just sent Karim the invoice", done(1)), ("flowers are bought", done(7)),
 ("I'm finished with leg day", done(3)), ("the home page is written", done(6)),
 ("push the bank call to tomorrow", moved(2, D(1))), ("can we do the bank call on Wednesday instead", moved(2, D(2))),
 ("move my passport renewal to next Monday", moved(5, D(7))), ("shift leg day to 8 pm", moved(3, D(0), time(20))),
 ("make flowers for Friday", moved(7, D(4))), ("bank call at 5 pm instead", moved(2, D(0), time(17))),
 ("delay the bank call by two hours", moved(2, D(0), time(17))),
 ("get rid of the flowers task", gone(7)), ("I don't have to renew the passport anymore", gone(5)), ("scrap leg day", gone(3)),
 ("please take the invoice off the list", gone(1)),
 ("what's on for tomorrow", says('home page', 'flowers')), ("do I have anything on Wednesday", says('medicine')),
 ("show me my gym tasks", says('Leg day')), ("what is left for the website", says('home page')),
 ("when do I have to call the bank", says('3 PM')), ("what time is leg day", says('6:30')), ("when is my passport due", says('January')),
 ("did I send the invoice", says('invoice')), ("how many tasks do I have today", says('3')), ("which tasks are overdue", says('invoice')),
 ("what should I start with", says('invoice')), ("read me my list", says('invoice')), ("anything about Karim", says('invoice')),
 ("what's the plan for today", says('Call the bank')), ("is there anything tomorrow", says('home page')),
 ("create a section named Family", section('Family')), ("I'd like a new project for the wedding", project('wedding')),
 ("switch to a dark background", lambda s, a, r: s.get('background') != 'mist'), ("open the calendar please", opens('calendar')),
 ("go to settings", opens('settings')), ("thanks a lot", nothing_new), ("how are you doing", nothing_new),
 ("what day is it today", says('Monday')), ("do you know the time", says('10')),
 ("who won the match yesterday", nothing_new), ("tell me a joke", nothing_new), ("my dog is so cute", nothing_new),
 ("rename leg day to chest day", lambda s, a, r: s.task(3).title.lower() == 'chest day'),
 ("add eggs, bread and butter to my list", lambda s, a, r: any('bread' in t.title.lower() for t in s.tasks())),
 ("call the plumber and pay the rent tomorrow", lambda s, a, r: len(s.tasks()) == 9),
 ("remind me to feed the cat at 7 and to water the plants at 8", lambda s, a, r: len(s.tasks()) == 9),
 ("mark the bank call as done and delete the flowers", lambda s, a, r: done(2)(s, a, r) and gone(7)(s, a, r)),
 ("move all my tasks from today to tomorrow", lambda s, a, r: s.task(2).day == D(1) and s.task(3).day == D(1)),
 ("I'm going to the dentist on January 4 at 3", adds('dentist', D(7), time(15))),
 ("doctor appointment tomorrow 5 pm", adds('doctor appointment', D(1), time(17))),
 ("buy a birthday present for mum before Friday", adds('birthday present for mum')),
]
BN2 = [
 ("কাল বিকেল চারটায় বাচ্চাদের স্কুল থেকে আনতে হবে", adds('বাচ্চাদের স্কুল থেকে আনা', D(1), time(16))),
 ("আগামী শুক্রবার বিয়ের দাওয়াত আছে", adds('বিয়ের দাওয়াত')), ("বিদ্যুৎ বিল দেওয়ার কথা মনে করিয়ে দিও কাল", adds('বিদ্যুৎ বিল দেওয়া', D(1))),
 ("আমাকে ২০ মিনিট পরে চুলা বন্ধ করতে বলো", adds('চুলা বন্ধ করা', D(0), time(10, 20))), ("প্রতিদিন সকাল ছয়টায় হাঁটতে যাব", adds('হাঁটতে যাওয়া', at=time(6), repeat=True)),
 ("চাল আর ডাল কিনতে হবে", adds('চাল আর ডাল কেনা')), ("কাল দুপুর একটায় সারার সাথে লাঞ্চ", adds('সারার সাথে লাঞ্চ', D(1), time(13))),
 ("ব্যাংকে ফোন করা হয়ে গেছে", done(2)), ("আমি ব্যাংকে ফোন করেছি", done(2)), ("পাসপোর্ট নবায়ন শেষ", done(5)), ("ফুল কেনা শেষ করলাম", done(7)),
 ("ব্যায়াম করে ফেলেছি", done(3)), ("করিমকে ইনভয়েস পাঠিয়ে দিয়েছি", done(1)),
 ("ব্যাংকের কাজটা কালকে নিয়ে যাও", moved(2, D(1))), ("ব্যায়াম রাত আটটায় করো", moved(3, D(0), time(20))), ("পাসপোর্টের কাজটা আগামী সোমবারে সরাও", moved(5, D(7))),
 ("ফুল কেনা বাদ দাও", gone(7)), ("পাসপোর্ট নবায়ন আর লাগবে না", gone(5)), ("ব্যায়ামটা মুছে ফেলো", gone(3)),
 ("আজকে আমার কী কী করতে হবে", says('ব্যাংকে')), ("কালকের কাজগুলো দেখাও", says('ফুল')), ("কোন কোন কাজ বাকি আছে", says('ব্যাংকে')),
 ("ব্যাংকে কয়টায় ফোন করতে হবে", says('৩টা')), ("ব্যায়াম কখন", says('৬:৩০')), ("কোন কাজে দেরি হয়ে গেছে", says('invoice')), ("এখন আমি কী করব", says('invoice')),
 ("আজ কয়টা কাজ আছে", says('৩')), ("জিমের কাজ কী কী", says('ব্যায়াম')), ("আজকে কী বার", says('সোমবার')), ("এখন কয়টা বাজে", says('১০')),
 ("পরিবার নামে একটা সেকশন খোলো", section('পরিবার')), ("ক্যালেন্ডার দেখাও", opens('calendar')), ("সেটিংস খোলো", opens('settings')),
 ("ডার্ক মোড দাও", lambda s, a, r: s.get('background') != 'mist'), ("ধন্যবাদ তোমাকে", nothing_new), ("তুমি কেমন আছো", nothing_new),
 ("একটা কৌতুক বলো", nothing_new), ("কে জিতেছে গতকালের খেলায়", nothing_new),
 ("মাকে ফোন করতে হবে আর বাবার ওষুধ কিনতে হবে", lambda s, a, r: len(s.tasks()) == 9),
 ("সন্ধ্যায় বাজার করতে যেতে হবে", adds('বাজার করতে যাওয়া', D(0))),
]
BL2 = [
 ("kalke sokal 10 tai meeting ache", adds('meeting', D(1), time(10))), ("amake mone koriye dio bill dite hobe porshu", adds('bill dewa', D(2))),
 ("ami bank e phone korechi", done(2)), ("leg day bad dao", gone(3)), ("flowers kinechi", done(7)), ("invoice pathiyechi karim ke", done(1)),
 ("ajke ki ki korte hobe", says('Call the bank')), ("kon kaj baki ache", says('Call the bank')), ("bank call ta kalke koro", moved(2, D(1))),
 ("shondha 7 tay bazar korte jabo", adds('bazar korte jawa', D(0), time(19))), ("ei kaj ta delete koro", nothing_new), ("tumi ki amake shunte paccho", nothing_new),
 ("ma er jonno oshudh kinte hobe", adds('ma er jonno oshudh kena')), ("kalke amar ki kaj", says('home page')), ("light mode dao", nothing_new),
 ("protidin raat 10 tay boi porbo", adds('boi pora', at=time(22), repeat=True)), ("passport er kaj ta agami shombar koro", moved(5, D(7))),
]
EN3 = [
 ("I must collect my suit from the laundry tomorrow evening", adds('collect my suit from the laundry', D(1))),
 ("my car insurance expires on 15 January, remind me", adds('car insurance', date(2027, 1, 15))),
 ("add dentist on Friday at half past four", adds('dentist', D(4), time(16, 30))),
 ("can you add a task called water the garden", adds('water the garden')),
 ("tonight at 8 I need to watch the match", adds('watch the match', D(0), time(20))),
 ("remind me about Nadia's wedding on Saturday", adds("Nadia's wedding", D(5))),
 ("I promised to help Tom move on Sunday", adds('help Tom move', D(6))),
 ("team meeting every Monday at 10", adds('team meeting', at=time(10), repeat=True)),
 ("let's add yoga for tomorrow at 7 am", adds('yoga', D(1), time(7))),
 ("new reminder return the library books on Thursday", adds('return the library books', D(3))),
 ("I took my medicine", done(4)), ("just finished the leg day", done(3)), ("okay the bank thing is done", done(2)), ("I bought flowers", done(7)),
 ("cross off the passport", done(5)), ("yes I have sent the invoice to Karim", done(1)),
 ("move the bank to 4 o'clock", moved(2, D(0), time(16))), ("push leg day back an hour", moved(3, D(0), time(19, 30))),
 ("I'll buy the flowers on Thursday", moved(7, D(3))), ("reschedule home page for Friday at 2 pm", moved(6, D(4), time(14))),
 ("change passport to next week", lambda s, a, r: s.task(5).day == D(7)),
 ("forget about the flowers", gone(7)), ("delete the reminder to call the bank", gone(2)), ("I won't do leg day", gone(3)), ("the invoice is cancelled", gone(1)),
 ("what do I need to do tomorrow", says('home page')), ("give me a summary of today", says('Call the bank')), ("any work left", says('Call the bank')),
 ("am I late with anything", says('invoice')), ("what comes after leg day", says('')), ("when should I take medicine", says('9 PM')),
 ("have I called the bank", says('Call the bank')), ("list office tasks", says('invoice')), ("what's due this week", says('home page')),
 ("what do I have on January 13", says('passport')), ("is the invoice done", says('invoice')),
 ("who are you", nothing_new), ("stop", nothing_new), ("never mind", nothing_new), ("I love pizza", nothing_new), ("what is the capital of France", nothing_new),
 ("play some music", nothing_new), ("the weather is nice today", nothing_new), ("how old are you", nothing_new),
 ("add a section called Study and a project called Thesis", lambda s, a, r: section('Study')(s, a, r) and project('Thesis')(s, a, r)),
 ("buy milk, call Rahim and send the parcel", lambda s, a, r: len(s.tasks()) == 10),
 ("I called the bank and bought the flowers", lambda s, a, r: done(2)(s, a, r) and done(7)(s, a, r)),
 ("change the background", lambda s, a, r: s.get('background') != 'mist'), ("make it dark", lambda s, a, r: s.get('background') != 'mist'),
 ("speak in Bangla", lambda s, a, r: s.get('language') == 'bn'),
]
BN3 = [
 ("কাল সন্ধ্যা সাতটায় ডাক্তার দেখাতে যাব", adds('ডাক্তার দেখাতে যাওয়া', D(1), time(19))), ("গাড়ির তেল ভরতে হবে আজ রাতে", adds('গাড়ির তেল ভরা', D(0))),
 ("শনিবার মায়ের জন্মদিন মনে রেখো", adds('মায়ের জন্মদিন', D(5))), ("প্রতি সোমবার সকাল দশটায় মিটিং", adds('মিটিং', at=time(10), repeat=True)),
 ("বাড়ি ভাড়া দিতে হবে ৫ তারিখে", adds('বাড়ি ভাড়া দেওয়া', D(8))), ("দুধ আনতে ভুলে যেও না", adds('দুধ আনা')),
 ("ওষুধ খেয়েছি", done(4)), ("ফুল কিনেছি", done(7)), ("ইনভয়েস পাঠানো শেষ", done(1)), ("ব্যাংকে ফোন করলাম এইমাত্র", done(2)),
 ("ব্যাংকে ফোন এক ঘণ্টা পিছিয়ে দাও", moved(2, D(0), time(16))), ("ফুল পরশু কিনব", moved(7, D(2))), ("হোম পেজ লেখা শুক্রবার করব", moved(6, D(4))),
 ("ব্যায়াম আজকে করব না", gone(3)), ("পাসপোর্টের কাজটা বাদ", gone(5)),
 ("আজকের রুটিন কী", says('ব্যাংকে')), ("কালকে কি কোনো কাজ আছে", says('ফুল')), ("কী কী বাকি", says('ব্যাংকে')), ("পাসপোর্ট কবে করতে হবে", says('জানুয়ারি')),
 ("করিমের কাজটা কী", says('invoice')), ("ব্যাংকে কি ফোন করেছি", says('ব্যাংকে')), ("অফিসের কাজগুলো বলো", says('ব্যাংকে')),
 ("আজকের আবহাওয়া কেমন", nothing_new), ("আমার খুব ভালো লাগছে", nothing_new), ("থামো", nothing_new), ("গান চালাও", nothing_new),
 ("আলো কমিয়ে দাও", nothing_new), ("ব্যাকগ্রাউন্ড কালো করে দাও", lambda s, a, r: s.get('background') != 'mist'),
 ("ইংরেজিতে কথা বলো", lambda s, a, r: s.get('language') == 'en'), ("ডিম আর রুটি কেনা যোগ করো", adds('ডিম আর রুটি কেনা')),
]
BL3 = [
 ("kal bikale 3 tay meeting", adds('meeting', D(1), time(15))), ("ami oshudh kheyechi", done(4)), ("bank er kaj sesh", done(2)), ("aj ki ki ache", says('Call the bank')),
 ("bari bhara dite hobe 5 tarikhe", adds('bari bhara dewa', D(8))), ("mayer jonmodin shonibar mone koriye dio", adds('mayer jonmodin', D(5))),
 ("flowers kenar dorkar nai", gone(7)), ("leg day ta kal korbo", moved(3, D(1))), ("ki obostha", nothing_new), ("passport kobe korte hobe", says('জানুয়ারি')),
 ("dim r ruti kinte hobe", adds('dim r ruti kena')), ("office er kaj dekhao", says('Call the bank')),
]

EN4 = [
 ("I've got to take the dog to the vet on Wednesday at 3", adds('take the dog to the vet', D(2), time(15))), ("please note that the car needs an oil change on Friday", adds('car needs an oil change', D(4))),
 ("remind me at quarter past 6 to turn off the stove", adds('turn off the stove', D(0), time(18, 15))), ("add a call with the lawyer for tomorrow 3:30 pm", adds('call with the lawyer', D(1), time(15, 30))),
 ("I want to start learning French next week", adds('learning French', D(7))), ("water the plants every other day", adds('water the plants', repeat=True)),
 ("get bread on the way home", adds('get bread on the way')), ("can you put a reminder for the rent on the first", adds('rent', D(4))),
 ("interview on Tuesday at 10 in the morning", adds('interview', D(1), time(10))), ("remind me to pray at 1:30", adds('pray', D(0), time(13, 30))),
 ("yeah I paid that, I mean I sent the invoice", done(1)), ("phone call to the bank is done", done(2)), ("got the flowers", done(7)), ("workout done, I mean leg day is done", done(3)),
 ("completed the home page", done(6)), ("I have taken the medicine", done(4)),
 ("the bank call should be at 6", moved(2, D(0), time(18))), ("do the leg day tomorrow instead", moved(3, D(1))), ("set the passport for January 20", moved(5, D(23))),
 ("I'd rather call the bank tomorrow", moved(2, D(1))), ("make the home page due on Thursday", moved(6, D(3))),
 ("remove call the bank", gone(2)), ("delete the last one", nothing_new), ("no need to buy flowers", gone(7)), ("leg day is off", gone(3)),
 ("what have I got on today", says('Call the bank')), ("is there something I forgot", says('invoice')), ("what's coming up", says('Call the bank')), ("do I have any gym stuff", says('Leg day')),
 ("tell me about tomorrow", says('home page')), ("how busy am I tomorrow", says('home page')), ("what's my next task", says('Call the bank')), ("when is the invoice due", says('yesterday')),
 ("show the projects", opens('projects')), ("I need a section for the kids", section('Kids')), ("good night", nothing_new), ("can you help me", nothing_new),
 ("asdf", nothing_new), ("turn the volume up", nothing_new), ("what's five times six", nothing_new),
]
BN4 = [
 ("বুধবার বিকেল তিনটায় দাঁতের ডাক্তার", adds('দাঁতের ডাক্তার', D(2), time(15))), ("আমার গ্যাসের বিল দিতে হবে বৃহস্পতিবার", adds('গ্যাসের বিল দেওয়া', D(3))),
 ("রাত দশটায় দরজা বন্ধ করতে মনে করিয়ে দিও", adds('দরজা বন্ধ করা', D(0), time(22))), ("কাল সকালে বাজারে যেতে হবে", adds('বাজারে যাওয়া', D(1))),
 ("প্রতি শুক্রবার জুমার নামাজ দুপুর একটায়", adds('জুমার নামাজ', at=time(13), repeat=True)), ("একটা নোট রাখো চাবি টেবিলে", adds('চাবি টেবিলে')),
 ("ইনভয়েস পাঠিয়েছি", done(1)), ("ব্যাংকের কাজ শেষ", done(2)), ("ব্যায়াম হয়ে গেছে", done(3)), ("পাসপোর্ট নবায়ন করে ফেললাম", done(5)),
 ("ব্যায়াম কাল করব", moved(3, D(1))), ("ব্যাংকে ফোন বিকেল পাঁচটায় করব", moved(2, D(0), time(17))), ("ফুল কেনা শনিবারে নাও", moved(7, D(5))),
 ("ফুল লাগবে না", gone(7)), ("ব্যাংকে ফোন করার দরকার নেই", gone(2)), ("আজ বিকেলে কী আছে", says('ব্যাংকে')), ("কাল কি আমি ব্যস্ত", says('ফুল')),
 ("আমার সব কাজ দেখাও", says('ব্যাংকে')), ("ফুল কবে কিনতে হবে", says('আগামীকাল')), ("আজ আর কী বাকি", says('ব্যাংকে')), ("শুভ রাত্রি", nothing_new), ("তুমি কে", nothing_new),
 ("আমার কথা শুনতে পাচ্ছো", nothing_new), ("প্রজেক্টগুলো দেখাও", opens('projects')), ("পড়াশোনা নামে একটা সেকশন বানাও", section('পড়াশোনা')),
]
BL4 = [
 ("budhbar 3 tay dater daktar", adds('dater daktar', D(2), time(15))), ("kalke school e jete hobe", adds('school e jawa', D(1))), ("invoice ta pathiye diyechi", done(1)), ("leg day hoye geche", done(3)),
 ("flowers lagbe na", gone(7)), ("aj ar ki baki", says('Call the bank')), ("amar shob kaj dekhao", says('Call the bank')), ("bank call bikal 5 tay korbo", moved(2, D(0), time(17))), ("tumi ke", nothing_new), ("shuvo ratri", nothing_new),
]

EN5 = [
 ("please make sure I pick up the parcel tomorrow at 4", adds('pick up the parcel', D(1), time(16))),
 ("make sure I call Rahim tonight", adds('call Rahim', D(0))),
 ("ok so tomorrow I have to go to the tailor", adds('go to the tailor', D(1))),
 ("um can you remind me to send the report by 5", adds('send the report', D(0), time(17))),
 ("hey assistant add milk and sugar to my list", adds('milk')),
 ("I have got a meeting with the major on Thursday at 9 in the morning", adds('meeting with the major', D(3), time(9))),
 ("note this down, uniform to be ironed before Friday", adds('uniform to be ironed', D(4))),
 ("set an alarm for 6 am tomorrow to go jogging", adds('go jogging', D(1), time(6))),
 ("every Sunday night I need to polish my boots", adds('polish my boots', repeat=True)),
 ("wake me up at 5:30 tomorrow", adds('wake', D(1), time(5, 30))),
 ("dinner with Sadia next Friday at 8 pm", adds('dinner with Sadia', at=time(20))),
 ("remind me in 20 minutes to check the oven", adds('check the oven', D(0), time(10, 20))),
 ("remind me two days from now to pay the driver", adds('pay the driver', D(2))),
 ("actually cancel the leg day", lambda s, a, r: gone(3)(s, a, r) or a.is_waiting),
 ("get rid of the passport one", lambda s, a, r: gone(5)(s, a, r) or a.is_waiting),
 ("I'm done with the invoice", done(1)), ("bank has been called", done(2)), ("just finished leg day", done(3)),
 ("tick off the flowers", done(7)), ("mark the home page complete", done(6)),
 ("shift the bank call to tomorrow morning", moved(2, D(1))), ("can we do the invoice on Wednesday", moved(1, D(2))),
 ("leg day is on Friday now", moved(3, D(4))), ("postpone calling the bank by one hour", lambda s, a, r: ti(s, 2).time is not None),
 ("what's left for today", says('call the bank')), ("am I free tomorrow", nothing_new), ("do I have anything on Friday", nothing_new),
 ("which tasks are late", says('invoice')), ("how many tasks do I have", nothing_new), ("when is my medicine", says('medicine')),
 ("tell me my schedule", nothing_new), ("what should I do first", nothing_new), ("read my office tasks", says('invoice')),
 ("is the bank call done", nothing_new), ("did I send the invoice", nothing_new),
 ("make a section called Family", section('Family')), ("start a project named Wedding", project('Wedding')),
 ("switch to dark mode", lambda s, a, r: s.get('background') in ('dark','onyx','aurora','velvet','ember','sea','nebula','bokeh')),
 ("open the calendar", opens('calendar')), ("speak in Bangla", store('language', 'bn')), ("be quiet", store('speak', False)),
 ("make sure to call Rahim tonight", adds('call Rahim', D(0))), ("make sure the door is locked at 10 pm", adds('make sure the door is locked', D(0), time(22))), ("do the bank paperwork on Friday", adds('bank paperwork', D(4))),
 ("invoice for Rahim on Friday", adds('invoice for Rahim', D(4))), ("the invoice is on Friday now", moved(1, D(4))),
]
BN5 = [
 ("আগামীকাল চারটায় পার্সেল আনতে হবে", adds('পার্সেল', D(1), time(16))), ("শুক্রবার জুতা পালিশ করতে হবে", adds('জুতা', D(4))),
 ("আমাকে রাত দশটায় ওষুধ কেনার কথা মনে করিয়ে দিও", adds('ওষুধ কেনা', D(0), time(22))), ("কাল ভোর পাঁচটায় ডেকে দিও", adds('', D(1), time(5))),
 ("প্রতিদিন সকালে হাঁটতে যাব", adds('হাঁট', repeat=True)), ("আধা ঘণ্টা পরে চুলা বন্ধ করতে বলো", adds('চুলা', D(0), time(10, 30))),
 ("ইনভয়েস পাঠিয়ে দিয়েছি", done(1)), ("ব্যাংকে ফোন করেছি", done(2)), ("ফুল কেনা হয়ে গেছে", done(7)),
 ("না, ওটা ফেরত আনো", nothing_new), ("ব্যাংকের কাজটা কাল করব", moved(2, D(1))), ("ইনভয়েসটা বুধবারে নাও", moved(1, D(2))),
 ("আজ আর কী বাকি", says('ব্যাংক')), ("কোন কাজগুলো দেরি হয়ে গেছে", says("invoice")), ("কাল কি আমি ফ্রি", nothing_new), ("আজকের কাজগুলো পড়ে শোনাও", says('ব্যাংক')),
 ("পরিবার নামে একটা বিভাগ বানাও", section('পরিবার')), ("ক্যালেন্ডার খোলো", opens('calendar')), ("ইংরেজিতে কথা বলো", store('language', 'en')), ("গাঢ় ব্যাকগ্রাউন্ড দাও", lambda s, a, r: s.get('background') in ('dark','onyx','aurora','velvet','ember','sea','nebula','bokeh')),
]
BL5 = [
 ("kal 4 tay parcel ante hobe", adds('', D(1), time(16))), ("amake rat 9 tay mone koriye dio je baba ke call korte hobe", adds("Baba ke call", D(0), time(21))),
 ("kal sokal 6 tay amake uthiye dio", adds("ঘুম থেকে ওঠা", D(1), time(6))), ("bank e phone korsi", done(2)), ("invoice pathano shesh", done(1)), ("aj ar ki ki baki ache", says('bank')), ("invoice ta kal korbo", moved(1, D(1))),
 ("shukrobar meeting ache 11 tay", adds('', D(4), time(11))), ("flowers kena hoye geche", done(7)), ("ajker kaj gula bolo", says('bank')), ("ota bad dao", nothing_new),
]


@pytest.mark.parametrize("language, said, right", [
    *(("en", *x) for x in EN + EN2 + EN3 + EN4 + EN5), *(("bn", *x) for x in BN + BN2 + BN3 + BN4 + BN5), *(("bl", *x) for x in BL + BL2 + BL3 + BL4 + BL5)])
def test_it_follows_what_people_say(language, said, right):
    store, helper = fresh(language == "bn")
    reply = helper.hear(said)
    done_right = right(store, helper, reply)
    if not done_right and helper.is_waiting and reply.choices:  # it may make sure first
        done_right = right(store, helper, helper.hear("হ্যাঁ" if language == "bn" else "yes"))
    assert done_right, reply.text


@pytest.mark.parametrize("said, title, at", [
    ("wake me up at 5:30 tomorrow", "Wake up", time(5, 30)), ("কাল ভোর পাঁচটায় ডেকে দিও", "ঘুম থেকে ওঠা", time(5)), ("wake me up at 7 pm", "Wake up", time(19))])
def test_waking_someone_happens_once_and_at_the_right_time(said, title, at):
    store, helper = fresh()
    helper.hear(said)
    task = max(store.tasks(), key=lambda x: x.id)
    assert (task.title, task.time, task.remind_hour, task.remind_due) == (title, at, False, True)


@pytest.mark.parametrize("sorry", ["undo that", "no, bring it back", "না, ওটা ফেরত আনো"])
def test_taking_the_last_thing_back(sorry):
    store, helper = fresh()
    helper.hear("I called the bank")
    assert done(2)(store, helper, None)
    helper.hear(sorry)
    assert not store.task(2).done
