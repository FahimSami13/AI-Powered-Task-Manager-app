"""Reads Bangla that was typed with English letters, the way most people type it on a phone.

    read("dudh kinte hobe") -> ("dudh কিনতে হবে", back)     the Bangla rules understand the first,
    back("dudh কেনা")       -> "Dudh kena"                  and the task keeps the letters they typed
"""

import re

from .bangla_verbs import KIND_OF, NOUN_OF, TYPED, TYPED_NOUN
from .understand import capital

# Bangla word : the ways it is typed. Spellings that differ only in s/sh, z/j, double letters and so on count as one.
_WORDS = """
আমার:amar,amr | আমি:ami | আমাকে:amake,amk | আমাদের:amader | আমরা:amra | তুমি:tumi | আপনি:apni | তোমার:tomar | তোমাকে:tomake | আপনার:apnar
কী:ki,kii | কোন:kon | কোনো:kono | কোনটা:konta | কখন:kokhon,kkhn,kokon | কবে:kobe | কয়টা:koyta,koita,koyata | কয়টায়:koytay,koitay | কটা:kota | কটায়:kotay
কত:koto | কতগুলো:kotogulo | কেন:keno | কে:ke | কোথায়:kothay | কেমন:kemon | কীভাবে:kivabe,kibhabe | কিছু:kichu,kisu,kichhu
আছে:ache,ase,asey | আছো:acho,aso | আছি:achi | আছেন:achen | নেই:nei | নাই:nai | নি:ni | না:na | হ্যাঁ:ha,hae,hya,haa,hea,jee,ji | ঠিক:thik,tik
হবে:hobe | হয়েছে:hoyeche,hoise,hoyese,hoyche | হয়ে:hoye | গেছে:geche,gese,giyeche | গেল:gelo | হয়নি:hoyni,hoini | হলো:holo,hoilo | হচ্ছে:hocche | হয়:hoy
লাগবে:lagbe | দরকার:dorkar | চাই:chai | চাও:chao | উচিত:uchit | যাবে:jabe | পারবে:parbe | পারবা:parba | পারো:paro | পারি:pari
আসছে:ashse,asse,astese | কাজ:kaj,kaaj,kaz | কাজের:kajer | কাজটা:kajta,kajti | কাজগুলো:kajgulo,kajguli,kajgula | গুলো:gulo,guli,gula | টাস্ক:task | কথা:kotha,kotha | কথাটা:kothata
বাকি:baki,baaki | বকেয়া:bokeya | শেষ:shesh,ses,sesh,shes | শুরু:shuru | সব:shob,sob | সবগুলো:shobgulo | সবকিছু:shobkichu | সময়:shomoy,somoy,shomoi | তারিখ:tarikh,tarik | তারিখে:tarikhe,tarike
করো:koro,kor | করুন:korun | করি:kori | কর:koor | দাও:dao,daw | দিন:din,deen | দিও:dio,diyo,dieo | দেও:deo | দেবে:debe,dibe | নাও:nao,naw | নিও:nio
যাও:jao,jaw | যেও:jeo,jeyo | ফেলো:felo,phelo | রাখো:rakho | রেখো:rekho | বলো:bolo | বলুন:bolun | দেখাও:dekhao,dekhaw | দেখি:dekhi | শোনাও:shonao | শোনাতে:shonate | শোনাবে:shonabe | শোনাবা:shonaba | শোনানো:shonano | শোনাবেন:shonaben | শুনিয়ে:shuniye | জানাও:janao
খোলো:kholo,khulo | বানাও:banao,banaw | লেখো:lekho | লিখো:likho | আনো:ano | পাঠাও:pathaw | সরাও:shorao | সরিয়ে:shoriye | বদলাও:bodlao | বদলে:bodle | পাল্টাও:paltao
গাও:gao,gaw | নাকি:naki | বাইরে:baire,bahire | বাহিরে:bahire | আম্মু:ammu | আব্বু:abbu | ঘুম:ghum,gum | উঠিয়ে:uthiye,uthaiya,uthay | জাগিয়ে:jagiye,jagaiya,jagay | ডেকে:deke,daika
পিছিয়ে:pichiye | এগিয়ে:egiye | মনে:mone | করিয়ে:koriye,koraye,koraiya,korai | করায়:koray | ভুলে:bhule,vule | ভুলো:bhulo,vulo | মুছে:muche | মোছো:mocho | ফেলে:fele | বাদ:bad,baad | বাতিল:batil
যোগ:jog,zog | চালু:chalu | বন্ধ:bondho,bndho | নতুন:notun,natun | নামে:name | নাম:naam,nam | জানো:jano | জানেন:janen | বউ:bou,bow | বউয়ের:bouer,bower | থাকি:thaki | থাকো:thako | কৌতুক:koutuk,kowtuk | গল্প:golpo | হাসাও:hashao,hasao | বানিয়েছে:baniyeche | সম্পর্কে:somporke,shomporke | একটা:ekta,akta | একটি:ekti | একটু:ektu,aktu | আরেকটা:arekta | আরেকবার:arekbar | আবার:abar
আর:ar,aar | এবং:ebong,ebng | ও:o | তারপর:tarpor,tarpore | এরপর:erpor,erpore | পরে:pore | পর:por | আগে:age,aage | থেকে:theke,thke | পর্যন্ত:porjonto | জন্য:jonno,jonne | নিয়ে:niye | দিয়ে:diye | সাথে:sathe,shathe
কাছে:kache | মধ্যে:moddhe | এখন:ekhon,akhon,ekon | এখনো:ekhono | এখনই:ekhoni | এই:ei | এটা:eta | ওটা:ota,oita,oyta,oitah | ওটাকে:otake,oitake,oytake | এটাকে:etake,eitake | সেটাকে:shetake,setake | এইটা:eita,aita | সেটা:sheta | তো:to | যে:je | কিন্তু:kintu | অনেক:onek | খুব:khub
আজ:aj,aaj | আজকে:ajke,ajk,aajke | আজকের:ajker,aajker | কাল:kal,kaal | কালকে:kalke,kalk | কালকের:kalker | আগামীকাল:agamikal | আগামী:agami | পরশু:porshu,porsu | গতকাল:gotokal | প্রতিদিন:protidin,proti din | রোজ:roj | প্রতি:proti
সকাল:shokal,sokal | সকালে:shokale,sokale | ভোরে:bhore,vore | ভোর:bhor,vor | দুপুর:dupur | দুপুরে:dupure | বিকাল:bikal,bikel | বিকালে:bikale,bikele | সন্ধ্যা:shondha,sondha,shondhya | সন্ধ্যায়:shondhay,sondhay | রাত:raat,rat | রাতে:raate,rate
শনিবার:shonibar,sonibar | রবিবার:robibar | সোমবার:shombar,sombar | মঙ্গলবার:mongolbar | বুধবার:budhbar,budbar | বৃহস্পতিবার:brihospotibar,brihoshpotibar,bishudbar | শুক্রবার:shukrobar,sukrobar
শনিবারে:shonibare | রবিবারে:robibare | সোমবারে:shombare | মঙ্গলবারে:mongolbare | বুধবারে:budhbare | বৃহস্পতিবারে:brihospotibare,brihoshpotibare,bishudbare | শুক্রবারে:shukrobare | সপ্তাহ:shoptaho,soptaho | সপ্তাহে:shoptahe,soptahe | মাসে:mashe,mase | দিনের:diner | সামনের:shamner,samner | পরের:porer
ঘণ্টা:ghonta,ghanta | মিনিট:minit | সাড়ে:share,sare,sharhe | সোয়া:shoya,soa | পৌনে:poune | আধা:adha | এক:ek | দুই:dui | তিন:tin | চার:char | পাঁচ:pach,panch | ছয়:choy,chhoy | সাত:shat,sat | আট:aat | নয়:noy | দশ:dosh,dos | এগারো:egaro | বারো:baro
বাজে:baje | টায়:tay,tai | টার:tar | টা:ta | টাকে:take | এর:er | এ:e | কে:ke | র:r | তে:te
দেরি:deri | ফ্রি:free | ব্যস্ত:besto,byasto | মিস:miss | ভুল:bhul,vul | বোল্ট:bolt | ধন্যবাদ:dhonnobad,dhonnobaad,donnobad | ভালো:bhalo,valo | হ্যালো:helo | কেমন:kamon | শুভ:shuvo,shubho | সালাম:salam
বিভাগ:bibhag,bivag | সেকশন:section,sekshon | সেকশনে:sectione | প্রজেক্ট:project,projekt | প্রজেক্টে:projecte,projekte | প্রজেক্টের:projecter | প্রজেক্টটা:projectta | প্রজেক্টগুলো:projectgulo,projectgula | প্রজেক্টগুলোর:projectgulor | নরমাল:normal | সাধারণ:shadharon,sadharon | অবস্থা:obostha | লিস্টে:liste | তালিকা:talika | ক্যালেন্ডার:calendar | সেটিংস:settings | ডার্ক:dark | লাইট:light | মোড:mode | কালো:kalo | সাদা:shada,sada | ব্যাকগ্রাউন্ড:background | থিম:theme
ওষুধ:oshudh,osudh,oshud,osud | পানি:pani | দুধ:dudh,dud | ডিম:dim | চাল:chal | ডাল:dal | মাছ:mach,maach | মাংস:mangsho,mangso | বাজার:bazar,bajar | বাড়ি:bari | বাসা:basha,basa | গাড়ি:gari | টাকা:taka | ভাড়া:bhara,vara | ফুল:phul,ful | মা:ma | বাবা:baba | ভাই:bhai,vai | বোন:bon | বই:boi | গাছ:gach | গাছে:gache | কাপড়:kapor,kapod | নামাজ:namaj,namaz | ডাক্তার:daktar,dakter | রুটি:ruti | ঘর:ghor | চিঠি:chithi | পরীক্ষা:porikkha,porikha | ব্যায়াম:bayam,beyam,byayam | ব্যাংক:benk
মন:mon | খারাপ:kharap | লাগছে:lagche,lagse,lagtese | লাগে:lage | লাগলো:laglo | চলো:cholo | করছো:korcho,korso,korteso | করছি:korchi,kortesi | গরম:gorom | ঠান্ডা:thanda | বৃষ্টি:brishti,bristi | বোকা:boka | মাথা:matha | ব্যথা:betha,bytha | কষ্ট:koshto | ক্লান্ত:klanto | একা:eka | ভালোবাসি:bhalobashi,valobashi,valobasi | বন্ধু:bondhu | পছন্দ:pochondo,posondo,pochondho | ছেলে:chele | মেয়ে:meye | আকাশ:akash | নীল:nil,neel | শোনাও:shunao | সুখ:shukh | রাগ:raag | চিন্তা:chinta | ভয়:voy,bhoy | মানুষ:manush | বোঝো:bojho,bujho | ছিল:chilo,silo | ছিলাম:chilam,silam
ডিলিট:delete | ক্যান্সেল:cancel | অ্যাড:add | এড:ed | সেট:set | নোট:note | ওকে:ok,okay | প্লিজ:please,plz | শুনতে:shunte | পাচ্ছো:paccho,pacho | পাচ্ছেন:pacchen | বুঝিনি:bujhini | ফিরিয়ে:firiye,phiriye | বাংলা:bangla | ইংরেজি:ingreji
জীবন:jibon | জীবনে:jibone | দুঃখ:dukkho,dukho | হাসি:hashi | বেশি:beshi,besi | কম:kom | শুধু:shudhu,sudhu | এমন:emon | যখন:jokhon | তখন:tokhon | এখানে:ekhane | ওখানে:okhane
কেউ:keu | সবাই:shobai,sobai | নিজে:nije | নিজের:nijer | নিজেকে:nijeke | চাকরি:chakri | বাসায়:bashay,basay | বাড়িতে:barite | ছুটি:chuti | পরীক্ষায়:porikkhay | রান্না:ranna | ভাত:bhat,vat
ব্যথা:batha | শরীর:shorir,sorir | জ্বর:jhor | সত্যি:shotti,sotti | আসলে:ashole,asole | হয়তো:hoyto,hoito | অবশ্যই:oboshyoi,obossoi | কারণ:karon | যদি:jodi | তাহলে:tahole | সাহায্য:shahajjo,sahajjo,shahajyo | বুদ্ধি:buddhi
পরামর্শ:poramorsho | চিন্তায়:chintay | বন্ধু:bondu | বন্ধুরা:bondhura | বন্ধুর:bondhur | বন্ধুদের:bondhuder | কবিতা:kobita | গান:gaan | গান:gan | সুন্দর:shundor,sundor | মজা:moja | মজার:mojar
বিষয়:bishoy | কিছুই:kichui | আগের:ager | প্রথম:prothom | পুরনো:purono | বড়:boro | ছোট:choto | ছেলের:cheler | ছেলেকে:chheleke,cheleke | মেয়ের:meyer | মেয়েকে:meyeke | ভাইয়া:bhaiya,vaiya
আপু:apu | স্ত্রী:stri | বিয়ে:biye | প্রেম:prem | ভালোবাসা:bhalobasha,valobasa | ঝগড়া:jhogra,jogra | বিরক্তিকর:biroktikor | বিরক্ত:birokto | খুশি:khushi,khusi | পড়ছে:porche | পড়ছে:porchhe | সহজ:shohoj,sohoj
কঠিন:kothin | দরকারি:dorkari | গুরুত্বপূর্ণ:gurutto,guruttopurno | জিনিস:jinish,jinis | খাবার:khabar | ক্ষুধা:khide,khida | পিপাসা:pipasha | ঘুরতে:ghurte | বেড়াতে:berate | দেশ:desh | দেশে:deshe | বিদেশ:bidesh
শহর:shohor | কালের:kaler | তোমাদের:tomader | ওদের:oder | তাদের:tader | সেই:shei | ওই:oi | যেমন:jemon | তেমন:temon | এরকম:erokom | একদম:ekdom | খালি:khali
মাঝে:majhe | ব্যাপার:bepar,byapar | অবস্থা:obostha | খবর:khobor
"""
# Verbs as they are used when talking: "ghum asche na", "ami bujhte parchi na". The first part of each, and how it is typed.
_STEMS = """কর:kor | বল:bol | দেখ:dekh | শুন:shun,sun | লিখ:likh | পড়:por | খেল:khel | আস:ash,as | কিন:kin | রাখ:rakh | বস:bosh,bos | উঠ:uth | কাট:kat | মার:mar | বুঝ:bujh,buj | হাস:hash,has | কাঁদ:kad,kand | জান:jan
থাক:thak | পার:par | লাগ:lag | ভাব:bhab,vab | ভুল:bhul,vul | চল:chol | ফির:fir,phir | ঘুর:ghur | মর:mor | জিত:jit | হার:har | চিন:chin | বাঁচ:bach | শিখ:shikh,sikh | খুঁজ:khuj | ডাক:dak | আন:an | মান:man | ধর:dhor | ছাড়:char"""
_OPEN_STEMS = """যা:ja,za | খা:kha | দি:di | নি:ni | পা:pa | ঘুমা:ghuma | পাঠা:patha | চা:cha | বানা:bana | চালা:chala | দাঁড়া:dara | হ:ho"""
_ENDINGS = """তে:te | ছি:chi,tesi,techi | ছে:che,tese,teche | ছো:cho,teso,techo | ছেন:chen,tesen | ছিলাম:chilam,tesilam | ছিল:chilo,tesilo | লাম:lam | লো:lo | লে:le | লেন:len | বে:be | বো:bo | বেন:ben
েছে:eche,ese,se | ে:e | েছি:echi | েছেন:echen | েছিল:echilo | েছিলাম:echilam | তো:to | তাম:tam"""
_OPEN_ENDINGS = """চ্ছি:cchi,chchi,chi,itesi | চ্ছে:cche,chche,che,itese | চ্ছো:ccho,chcho,cho,iteso | চ্ছেন:cchen,chen | চ্ছিলাম:cchilam,chilam | চ্ছিল:cchilo,chilo | বে:be | বো:bo | বেন:ben | লে:le | লেন:len | তাম:tam"""

_LEFT_OUT = {"mon", "bolt", "jaw", "niche", "gum", "bow", "chale", "nil", "eka", "to", "e", "o", "r", "ta", "te", "ke", "tar", "tai", "take", "ache", "age", "name", "rat", "rate", "bad", "ha", "add", "set", "note", "delete", "cancel", "section", "project", "calendar", "settings", "dark",
             "light", "mode", "background", "theme", "task", "miss", "free", "ok", "okay", "please", "din", "sat", "char", "mase", "sob", "same", "share", "tin", "tule", "note", "pore", "mare", "mere", "here", "there", "ante", "elam", "ene",
             "ese", "asa", "bole", "fele", "tula", "hete", "bose", "ar", "bar", "ed", "her", "ana", "pete", "kete", "hat", "mara", "marte", "kola", "kora", "chara", "charlam", "porter", "shona", "ji", "salam", "e", "er", "age", "salam", "bondho",
             "shore", "bangla", "ingreji", "sere", "take", "sare", "abar", "baro", "aat", "khub", "aso", "bhore", "dura", "mochar", "dim", "chal", "dal", "bari", "gari", "ma", "baba", "bon", "ful", "boi", "bazar", "benk", "dud", "gach", "bara", "taka", "vara", "bhara", "ruti", "pani", "mach", "shes", "ses"}
# Words that are also English, or somebody's name, do not prove that a sentence is Bangla

_ENGLISH = set("""the a an my me i is are was at on in for with what when which how do does did have has and of from you your it this that remind
should can could will would about please tell show today tomorrow every not don't i'm what's""".split())
_STRONG_ALONE = {"na", "ha", "hae", "hya", "ji", "dhonnobad"}


def _key(word):
    """One spelling for the ways to type the same sound."""
    word = re.sub(r"[^a-z]", "", word.lower())
    for old, new in (("chh", "c"), ("ch", "c"), ("sh", "s"), ("ph", "f"), ("z", "j"), ("v", "b"), ("bh", "b"), ("ee", "i"), ("oo", "u"), ("aa", "a"), ("w", "o"), ("q", "k")):
        word = word.replace(old, new)
    return re.sub(r"(.)\1", r"\1", word)


_COMMON = set("""phone call day book list name same rent bill mail post milk light tea bank email meeting report office gym store shop car home pay buy
send doctor class exam test water food rice book books page pages bag bags bus train card cards cake time date note tax cash code dinner fellow cache hassle chinese niche jaw gum haste manus basket parcel""".split())
_BANGLA = {}
_SURE = set()
for _entry in re.split(r"\s*[|\n]\s*", _WORDS.strip()):
    _bangla, _, _ways = _entry.partition(":")
    for _way in _ways.split(","):
        _BANGLA.setdefault(_way, _bangla)
        _BANGLA.setdefault("~" + _key(_way), _bangla)
        if _way not in _LEFT_OUT and len(_way) > 1:
            _SURE.add(_way)
for _form, _bangla in TYPED.items():
    _BANGLA.setdefault(_form, _bangla)
    if len(_form) > 3:
        _BANGLA.setdefault("~" + _key(_form), _bangla)
        if _form not in _LEFT_OUT:
            _SURE.add(_form)


def _pairs(table):
    for entry in re.split(r"\s*[|\n]\s*", table):
        ours, _, ways = entry.partition(":")
        for way in ways.split(","):
            yield ours, way


for _stems, _endings in ((_STEMS, _ENDINGS), (_OPEN_STEMS, _OPEN_ENDINGS)):
    for _stem, _start in _pairs(_stems):
        for _ending, _end in _pairs(_endings):
            _form = _start + _end
            if _form in _COMMON:
                continue
            _BANGLA.setdefault(_form, _stem + _ending)
            if len(_form) > 4:
                _BANGLA.setdefault("~" + _key(_form), _stem + _ending)
                if _form not in _LEFT_OUT and _ending != "ে":
                    _SURE.add(_form)
_SURE_KEYS = {_key(w) for w in _SURE if len(w) > 4}



def _bangla_for(word):
    plain = word.lower()
    if plain in _BANGLA:
        return _BANGLA[plain]
    return _BANGLA.get("~" + _key(plain)) if len(plain) > 4 and plain not in _COMMON else None


def is_it(text):
    """Is this Bangla in English letters? "call the bank" is not, "bank e call korte hobe" is."""
    if re.search(r"[\u0980-\u09ff]", text):
        return False
    words = re.findall(r"[a-z']+", text.lower())
    sure = sum(w in _SURE or len(w) > 4 and w not in _COMMON and _key(w) in _SURE_KEYS for w in words)
    if len(words) == 1:
        return bool(sure) or words[0] in _STRONG_ALONE
    return sure > sum(w in _ENGLISH for w in words)


def read(text):
    """The sentence for the Bangla rules, and a way back to the letters they typed. (text, None) for anything else."""
    if not is_it(text):
        return text, None
    text = re.sub(r"\b(raat|rat|shokal|sokal|bikal|bikel|dupur|bhor|vor|\w+bar|\w+din|mash|shoptaho) e\b", r"\1e", text, flags=re.I)  # speech services write it apart
    text = re.sub(r"\b(raat|rat|shokal|sokal|bikal|bikel|dupur) ?bela\b", r"\1e", text, flags=re.I)
    text = re.sub(r"\b(?:name|naam ?e|nam ?e|name e)(?= (?:ekta|akta|ekti|arekta|notun|natun) )|(?<=\w )name$", "নামে", text, flags=re.I)  # "report name ekta kaj", and not the English word
    typed, out = {}, []
    for word in re.findall(r"\d[\d:.]*\d|\d|[A-Za-z']+|[^\sA-Za-z\d]+", text):
        # "ma ke" is মাকে, not "who", but "amar boss ke" asks who that is
        who = word == "ke" and out and not (len(out) < 5 and text.rstrip(" ?.!").endswith(" ke") and not any(KIND_OF.get(w) for w in out))
        bangla = _bangla_for(word) if word[0].isalpha() and not who else None
        if bangla:
            typed.setdefault(bangla, word)
            noun = NOUN_OF.get(bangla)
            if noun and noun in TYPED_NOUN and TYPED_NOUN[noun]:
                typed.setdefault(noun, TYPED_NOUN[noun])
        last = out[-1] if out else ""
        if bangla in ("টায়", "টার", "টা") and last and (last[-1].isdigit() or last in _HOURS):
            out[-1] = last + bangla  # "9 tay" is ৯টায়
        elif bangla in ("টা", "টি", "টাকে", "গুলো") and re.search(r"[\u0980-\u09ff]$", last):
            out[-1] = last + bangla  # "kaj ta" is কাজটা
        elif not word[0].isalnum() and out:
            out[-1] = last + word
        else:
            out.append(bangla or word)

    def back(title):
        words = [typed.get(w, w) for w in title.split()]
        return capital(" ".join(words))
    return " ".join(out), back


_HOURS = {"এক", "দুই", "তিন", "চার", "পাঁচ", "ছয়", "সাত", "আট", "নয়", "দশ", "এগারো", "বারো"}
