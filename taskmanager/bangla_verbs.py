"""The forms of everyday Bangla verbs, and how people type them with English letters.

    NOUN_OF["কিনেছি"] == "কেনা"     KIND_OF["কিনতে"] == "to"
"""

# the name of the act | to do it | having done it | I have done it | I did it | I will do it | of doing it
_TABLE = """
করা|করতে|করে|করেছি,করসি,করেছিলাম|করলাম|করব,করবো,করমু|করার : kora|korte|kore|korechi,korsi,korchi|korlam|korbo,korb,korbe|korar
যাওয়া|যেতে|গিয়ে|গিয়েছি,গেছি,গিয়েছিলাম|গেলাম|যাব,যাবো,যামু|যাওয়ার,যাবার : jawa,jaoa,jaowa|jete|giye|giyechi,gechi,gesi|gelam|jabo,jab|jawar,jaoar,jaowar
আসা|আসতে|এসে|এসেছি,আসছি|এলাম,আসলাম|আসব,আসবো|আসার : asa,asha|aste,ashte|eshe,ese|eshechi,esechi|elam,ashlam,aslam|ashbo,asbo|ashar,asar
খাওয়া|খেতে|খেয়ে|খেয়েছি,খাইছি|খেলাম|খাব,খাবো|খাওয়ার,খাবার : khawa,khaoa,khaowa|khete|kheye|kheyechi,khaisi,kheyesi|khelam|khabo|khawar,khaoar,khaowar
দেওয়া|দিতে|দিয়ে|দিয়েছি,দিসি|দিলাম|দেব,দেবো,দিব,দিবো|দেওয়ার,দেবার : dewa,deoa,deowa|dite|diye|diyechi,disi,diyesi|dilam|debo,dibo|dewar,deoar,deowar
নেওয়া|নিতে|নিয়ে|নিয়েছি,নিসি|নিলাম|নেব,নেবো,নিব,নিবো|নেওয়ার,নেবার : newa,neoa,neowa|nite|niye|niyechi,nisi|nilam|nebo,nibo|newar,neoar,neowar
কেনা|কিনতে|কিনে|কিনেছি,কিনসি|কিনলাম|কিনব,কিনবো|কেনার : kena|kinte|kine|kinechi,kinsi,kinesi|kinlam|kinbo|kenar
পাঠানো|পাঠাতে|পাঠিয়ে|পাঠিয়েছি,পাঠাইছি|পাঠালাম|পাঠাব,পাঠাবো|পাঠানোর : pathano|pathate|pathiye|pathiyechi,pathaisi|pathalam|pathabo|pathanor
লেখা|লিখতে|লিখে|লিখেছি|লিখলাম|লিখব,লিখবো|লেখার : lekha|likhte|likhe|likhechi,likhsi|likhlam|likhbo|lekhar
পড়া|পড়তে|পড়ে|পড়েছি|পড়লাম|পড়ব,পড়বো|পড়ার : pora|porte|pore|porechi,porsi|porlam|porbo|porar
দেখা|দেখতে|দেখে|দেখেছি|দেখলাম|দেখব,দেখবো|দেখার : dekha|dekhte|dekhe|dekhechi,dekhsi|dekhlam|dekhbo|dekhar
ধোয়া|ধুতে|ধুয়ে|ধুয়েছি|ধুলাম|ধোব,ধোবো,ধুব|ধোয়ার : dhowa,dhoa|dhute|dhuye|dhuyechi|dhulam|dhobo,dhubo|dhowar,dhoar
আনা|আনতে|এনে|এনেছি|আনলাম|আনব,আনবো|আনার : ana|ante|ene|enechi,ansi|anlam|anbo|anar
বলা|বলতে|বলে|বলেছি|বললাম|বলব,বলবো|বলার : bola|bolte|bole|bolechi,bolsi|bollam|bolbo|bolar
শেখা|শিখতে|শিখে|শিখেছি|শিখলাম|শিখব,শিখবো|শেখার : shekha|shikhte|shikhe|shikhechi|shikhlam|shikhbo|shekhar
রাখা|রাখতে|রেখে|রেখেছি|রাখলাম|রাখব,রাখবো|রাখার : rakha|rakhte|rekhe|rekhechi,rakhsi|rakhlam|rakhbo|rakhar
তোলা|তুলতে|তুলে|তুলেছি|তুললাম|তুলব,তুলবো|তোলার : tola|tulte|tule|tulechi,tulsi|tullam|tulbo|tolar
খোলা|খুলতে|খুলে|খুলেছি|খুললাম|খুলব,খুলবো|খোলার : khola|khulte|khule|khulechi|khullam|khulbo|kholar
মোছা|মুছতে|মুছে|মুছেছি|মুছলাম|মুছব,মুছবো|মোছার : mocha|muchte|muche|muchechi|muchlam|muchbo|mochar
ওঠা|উঠতে|উঠে|উঠেছি|উঠলাম|উঠব,উঠবো|ওঠার : otha|uthte|uthe|uthechi|uthlam|uthbo|othar
বসা|বসতে|বসে|বসেছি|বসলাম|বসব,বসবো|বসার : bosha|boshte|boshe|boshechi|boshlam|boshbo|boshar
ঘুমানো|ঘুমাতে|ঘুমিয়ে|ঘুমিয়েছি|ঘুমালাম|ঘুমাব,ঘুমাবো|ঘুমানোর : ghumano|ghumate|ghumiye|ghumiyechi|ghumalam|ghumabo|ghumanor
ফেলা|ফেলতে|ফেলে|ফেলেছি|ফেললাম|ফেলব,ফেলবো|ফেলার : fela|felte|fele|felechi,felsi|fellam|felbo|felar
হাঁটা|হাঁটতে|হেঁটে|হেঁটেছি|হাঁটলাম|হাঁটব,হাঁটবো|হাঁটার : hata|hatte|hete|hetechi|hatlam|hatbo|hatar
দৌড়ানো|দৌড়াতে|দৌড়ে|দৌড়িয়েছি|দৌড়ালাম|দৌড়াব,দৌড়াবো|দৌড়ানোর : dourano|dourate|doure|douriyechi|douralam|dourabo|douranor
পৌঁছানো|পৌঁছাতে|পৌঁছে|পৌঁছেছি|পৌঁছালাম|পৌঁছাব,পৌঁছাবো|পৌঁছানোর : pouchano|pouchate|pouche|pouchechi|pouchalam|pouchabo|pouchanor
সাজানো|সাজাতে|সাজিয়ে|সাজিয়েছি|সাজালাম|সাজাব,সাজাবো|সাজানোর : shajano|shajate|shajiye|shajiyechi|shajalam|shajabo|shajanor
চালানো|চালাতে|চালিয়ে|চালিয়েছি|চালালাম|চালাব,চালাবো|চালানোর : chalano|chalate|chaliye|chaliyechi|chalalam|chalabo|chalanor
জানানো|জানাতে|জানিয়ে|জানিয়েছি|জানালাম|জানাব,জানাবো|জানানোর : janano|janate|janiye|janiyechi|janalam|janabo|jananor
বানানো|বানাতে|বানিয়ে|বানিয়েছি|বানালাম|বানাব,বানাবো|বানানোর : banano|banate|baniye|baniyechi|banalam|banabo|bananor
লাগানো|লাগাতে|লাগিয়ে|লাগিয়েছি|লাগালাম|লাগাব,লাগাবো|লাগানোর : lagano|lagate|lagiye|lagiyechi|lagalam|lagabo|laganor
কাটা|কাটতে|কেটে|কেটেছি|কাটলাম|কাটব,কাটবো|কাটার : kata|katte|kete|ketechi|katlam|katbo|katar
ছাড়া|ছাড়তে|ছেড়ে|ছেড়েছি|ছাড়লাম|ছাড়ব,ছাড়বো|ছাড়ার : chara|charte|chere|cherechi|charlam|charbo|charar
ভরা|ভরতে|ভরে|ভরেছি|ভরলাম|ভরব,ভরবো|ভরার : bhora|bhorte|bhore|bhorechi|bhorlam|bhorbo|bhorar
শোনা|শুনতে|শুনে|শুনেছি|শুনলাম|শুনব,শুনবো|শোনার : shona|shunte|shune|shunechi|shunlam|shunbo|shonar
মেলানো|মেলাতে|মিলিয়ে|মিলিয়েছি|মেলালাম|মেলাব,মেলাবো|মেলানোর : melano|melate|miliye|miliyechi|melalam|melabo|melanor
সারা|সারতে|সেরে|সেরেছি|সারলাম|সারব,সারবো|সারার : shara|sharte|shere|sherechi|sharlam|sharbo|sharar
বেরোনো|বেরোতে|বেরিয়ে|বেরিয়েছি|বেরোলাম|বেরোব,বেরোবো|বেরোনোর : berono|berote|beriye|beriyechi|berolam|berobo|beronor
পাওয়া|পেতে|পেয়ে|পেয়েছি|পেলাম|পাব,পাবো|পাওয়ার : pawa,paoa|pete|peye|peyechi|pelam|pabo|pawar,paoar
নামানো|নামাতে|নামিয়ে|নামিয়েছি|নামালাম|নামাব,নামাবো|নামানোর : namano|namate|namiye|namiyechi|namalam|namabo|namanor
খেলা|খেলতে|খেলে|খেলেছি|খেললাম|খেলব,খেলবো|খেলার : khela|khelte|khele|khelechi|khellam|khelbo|khelar
ভাজা|ভাজতে|ভেজে|ভেজেছি|ভাজলাম|ভাজব,ভাজবো|ভাজার : bhaja|bhajte|bheje|bhejechi|bhajlam|bhajbo|bhajar
পরা|পরতে|পরে|পরেছি|পরলাম|পরব,পরবো|পরার : |||||| 
ধরা|ধরতে|ধরে|ধরেছি|ধরলাম|ধরব,ধরবো|ধরার : dhora|dhorte|dhore|dhorechi|dhorlam|dhorbo|dhorar
মারা|মারতে|মেরে|মেরেছি|মারলাম|মারব,মারবো|মারার : mara|marte|mere|merechi|marlam|marbo|marar
"""
_KINDS = ("noun", "to", "having", "have", "did", "will", "of")

NOUN_OF, KIND_OF = {}, {}   # a form -> the name of the act, and which form it is
TYPED, TYPED_NOUN = {}, {}  # a form typed with English letters -> the Bangla one, and the name of the act typed that way
for _line in _TABLE.strip().splitlines():
    _bangla, _typed = (side.strip().split("|") for side in _line.split(" : "))
    for _kind, _ours, _theirs in zip(_KINDS, _bangla, _typed):
        for _form in _ours.split(","):
            NOUN_OF.setdefault(_form, _bangla[0])
            KIND_OF.setdefault(_form, _kind)
        for _form in filter(None, _theirs.strip().split(",")):
            TYPED.setdefault(_form, _ours.split(",")[0])
    TYPED_NOUN[_bangla[0]] = _typed[0].split(",")[0].strip()
