# Task Manager

A task app for Android with an assistant called **Bolt**, who talks with you in English and Bangla.
Say "Hey Bolt", even when the app is closed, and it adds tasks, reads out your day and reminds you out loud.

### [⬇ Download the app for Android](https://github.com/FahimSami13/AI-Powered-Task-Manager-app/raw/main/download/TaskManager.apk)

Version 7.3, about 49 MB, free, no account needed. বাংলায়: উপরের লিংকে চাপ দিন, ফাইলটি নামলে সেটি খুলে Install চাপুন।

| Your day | Talk to Bolt | Every morning |
| :---: | :---: | :---: |
| <img src="docs/pictures/tasks.jpg" width="240" alt="The first page: today's tasks, the week and the sections"> | <img src="docs/pictures/bolt.jpg" width="240" alt="Bolt lists today's tasks and adds a new one"> | <img src="docs/pictures/morning.jpg" width="240" alt="Bolt's list of the day in the morning"> |
| **Calendar** | **Projects** | **In Bangla** |
| <img src="docs/pictures/calendar.jpg" width="240" alt="The calendar with the tasks of one day"> | <img src="docs/pictures/projects.jpg" width="240" alt="Two projects and how far they are"> | <img src="docs/pictures/bolt_bn.jpg" width="240" alt="The same talk with Bolt in Bangla"> |

## What it does

- **Tasks** in sections of your own (Office, Personal, Gym), on a day, at a time, or repeating. A calendar shows them all.
- **Projects** with their own tasks, and how far each one is.
- **Reminders that speak**, one hour before and when it is due, also when the app is closed.
- **Every morning** Bolt reads out all tasks of the day. You can change the time or switch it off.
- **An assistant that understands your own way of saying it**, in English, Bangla or a mix, and learns from you.
  It takes only the name of the task, puts it in the section or project you say, and thinks of the right place when you say none.
- **Works without internet**, once its ears, voice and brain are fetched (one tap). Or connect Claude, ChatGPT, Gemini or another AI with your own key.
- **A microphone for the home screen**, to add a task without opening the app.
- **Many backgrounds**, light and dark.
- **Private.** Your tasks stay on your phone. The app has no server and collects nothing. What you say goes to your
  phone's own speech service, unless you switch that off, and to the AI service only if you connect one.

## Put it on an Android phone

For phones with Android 7 or newer and a 64-bit processor, which nearly all phones of the last years have. Keep about 1 GB free.

1. On the phone, tap the download link above. When it is finished, open the file `TaskManager.apk`.
2. The phone asks if it may install apps from there. Allow it, then tap Install.
   It may also warn that it does not know the app, because it does not come from the Play Store. Then tap "More details" and "Install anyway".
3. Open Task Manager. Typing works at once, and speaking too when there is internet.
4. Tap the yellow microphone, tap Allow, and say what you want.
5. The card "Hey Bolt" on the first page has a button for each thing the phone must allow. After that, just say "Hey Bolt".
6. On Wi-Fi, tap "Get it all (1.3 GB)" on the first page, once. Then Bolt also hears, speaks and talks freely without internet.
   Keep about 2.5 GB free on the phone while it works; about 0.8 GB stays in use. If the connection breaks or the app is closed,
   it goes on later where it stopped. "Only ears and voice (300 MB)" leaves out the free talk.

**A newer version** goes over the old one the same way. Your tasks stay. Open the app once afterwards.
The link above always gives the newest one.

## Start it on a computer

You need Python (made and tested on 3.13).

    pip install -r requirements.txt
    python main.py

On Linux, also install a voice: `sudo apt install espeak-ng libportaudio2`.

The first time it opens, Bolt says hello and asks what it can do for you. After that it says hello once a day
(Settings, Voice, "Say hello" turns this off). It keeps listening after each answer, until you say thanks or say nothing.

To hear and speak with no internet, the app needs its voice files, about 300 MB, once. They can come in two ways:

- Tap the yellow microphone and the app offers to fetch them.
- Or run `python tools/get_voices.py`, which puts them in the folder `voice`. An Android app built after that has them inside.

Typing to Bolt works straight away.

## What you can say or type

Say it your own way, in English or Bangla, whichever language the app is set to.

- What are the dues I have? / What are my today's tasks? / আমার কী কী কাজ বাকি আছে?
- My name is Rafi / What is my name? / Tell me a story
- Add call mum tomorrow at 5 PM / কাল বিকেল ৫টায় মাকে ফোন করা যোগ করো
- Remind me to take medicine every day at 9 PM
- Mark call mum as done / Move call mum to Friday at 6 PM / Delete call mum
- Add a task talk to CO in office / Add a task in the House move project book the van / অফিস সেকশনে একটা কাজ যোগ করো রিপোর্ট জমা দেওয়া
- Delete the last added task / Move the last task to tomorrow / Undo / শেষ কাজটা মুছে দাও
- There is a task named talk to CO. Reschedule it for tomorrow at 5 PM / Reschedule talk to CO and buy milk for Friday / রিপোর্ট নামে একটা কাজ আছে, ওটা কাল বিকাল পাঁচটায় সরাও
- When something came out wrong: No, I said talk to CEO / Wrong section, personal / না আমি বলেছি ব্যক্তিগত সেকশনে
- Create a section called Gym / Create a project called House move
- What are my projects? / What is left in House move? / What are my normal tasks?
- Open the House move project / Assign buy boxes to House move tomorrow / Move call mum to House move
- Search Google for cake recipes / Take me to Gulshan 2
- Change the background to Silk / Turn on dark mode / Speak Bangla
- On a phone also: Call Rahim / What's on my calendar tomorrow? / Open YouTube

## It learns from you

The offline assistant gets to know you while you use the app. There is nothing to set up.

- **Where things go.** Put "Buy milk" in Personal once, and "Buy eggs" goes there too. It says why, and "No, office" puts it right.
- **Your usual times.** After two gyms at 6 PM, "Gym tomorrow" is at 6 PM.
- **What comes back.** Add something three times at the same distance, and it offers to repeat it for you.
- **Your own words.** "When I say chill time, turn on dark mode." / "Mum means Ayesha." / আমি আরাম বললে ডার্ক মোড চালু করো
  When it does not understand and you say it another way, it offers to remember the first way.
- **Names it hears wrong.** Correct a name twice and it writes it your way from then on.
- **You.** "Call me Rafi." / "Keep it short." What you ask most days is answered when it says hello.

Newer choices count more, so it follows when you change. "What have you learned about me?" or Settings, Learning,
"What I've learned" shows all of it, with a button to forget each thing or everything. There is also a switch to stop learning.
It is all kept on the device.

## Accounts

You can use the app without one. If people share a phone, each can make an account with an email and a password in Settings, Account.
Everyone then has their own tasks, settings and assistant, and the reminders are for whoever is signed in.

- The first account takes over the tasks that are already there.
- Accounts live on this device only. No email is sent, and an account does not work on another phone.
- You get a code once, when you make the account. Write it down: it lets you in if you forget the password.
- The password keeps others out of the app. It does not encrypt the file with the tasks.

## The assistant: offline or online

You choose, in Settings under Assistant, or with the button at the top of the assistant's panel.

**Offline** is how the app starts. It is free and needs no internet and no key. It does everything above, remembers your name and
what you tell about yourself ("my wife's name is Rina"), and talks with you about anything: your day, advice, a story.
For free talk it needs its brain, which "Get it all" on the first page fetches, on a phone with 3 GB of memory or more. The model is small, so it can be wrong about facts, and it knows no news.

**Online** uses an AI service. It understands anything you say, remembers the conversation, and can do several things at once.
Pick whose AI it is and paste your own key:

| Service | What you need |
| --- | --- |
| Claude | A key from Anthropic (platform.claude.com) and some credit there. A Claude Pro or Max plan does not count as credit |
| ChatGPT | A key from OpenAI |
| Gemini | A key from Google |
| Another | A name, an address, a model and a key, for any service that works the way ChatGPT does, such as Groq, DeepSeek, Mistral or OpenRouter, or an AI on your own computer |

Each question may cost a little; the service charges you for it. Your sentence, and the tasks, contacts or events needed to answer it,
go to the service you picked and to nobody else. The key is kept on the device.
If the internet is off, or the service does not answer, the offline assistant answers.
The key is tried out as soon as you save it. If the service refuses it, the app shows you the service's own words.

## How it listens on a phone

- **With the phone's own speech service**, usually Google's. This is how the app starts. It writes the words while you talk.
  Your voice goes to that service. It listens for one language at a time: tap English or বাংলা under the microphone to change it.
  What you say right after "Hey Bolt" goes there too, on Android 13 or newer. Bolt waits for its name without it, inside the phone.
- **By itself**, when there is no internet, or when you switch the speech service off in Settings. Your voice then stays on the phone,
  and it understands both languages, but it catches less.
- **With the online AI**, when you use ChatGPT or Gemini with your own key. Claude takes no sound, so there the first way is used.

Take your time. Bolt waits about 15 seconds for your first word, and a pause of 3 seconds in the middle of a sentence is fine. In Settings,
"When you pause, I wait" makes that 6 or 10 seconds. When you have finished, tap the microphone and Bolt answers at once.

## How reminders work

A task with a time is spoken twice: one hour before, and when it is due. You can switch either off for each task.
Every morning at 9 Bolt reads out all tasks of the day, those with a time and those without, also when the app is closed.
Settings, "Every morning" switches that off or moves it to another time, and so does saying "read out my tasks every morning at 7" or
"stop reading my tasks in the morning". Switched off, a task with only a day is still mentioned by itself at that time.
On a phone, reminders come and speak even when the app is closed. If the phone is on silent, they are shown but not spoken.
On a computer the app has to be open.

## "Hey Bolt"

On a phone, Bolt waits for its name and answers, also when the app is closed. "Hey Bolt, what are my tasks today?" works in one go.
Or say "Hey Bolt", wait for its "Yes?", and go on.

- Waiting for the name happens inside the phone. That sound is not kept and not sent anywhere.
- Android shows a small notification and its green microphone dot all the time. It uses some battery, more in a noisy place than in a quiet one.
- Allow "show over other apps" and Bolt's panel opens when you call. Without it you still get an answer, with the voice alone.
- Phones save battery by stopping such helpers. Let Bolt stay awake, and on Infinix, Tecno, Xiaomi, Oppo and Vivo also allow auto-start.
  The buttons are in Settings, under "Hey Bolt".
- After the phone was switched off and on, Android wants one tap on Bolt's notification before Bolt may listen again.
- Bolt can miss a call when it is loud or you are far away, and now and then wake up for nothing. Then it just goes quiet again.
- Switch it off in Settings, "Wake up when I hear Hey Bolt". A second switch keeps it off while the phone is locked.

## The microphone on the home screen

In Settings, tap "Add the microphone". Then tap it on the home screen, say the task, and it is added without opening the app.
Some phones stop such helpers to save battery. When that happens the app opens after about 12 seconds and answers there.

## Build the Android app

On Linux (these are the names for Ubuntu):

    sudo apt install git zip unzip openjdk-21-jdk autoconf automake libtool libltdl-dev pkg-config cmake patch
    pip install buildozer cython
    buildozer android debug

The APK appears in the folder `bin`. It is small, because the app fetches the big files on the phone, with one tap.
To put the voice files inside instead, run `python tools/get_voices.py` first. The APK is then about 300 MB bigger.

### Bolt's brain

The language model for free talk is too big to travel in the app, so the app fetches it on the phone: Gemma 3 1B, 1 GB, from
Docker's public library. The phone then makes it smaller by itself (`taskmanager/shrink.py`, a few minutes) and checks that the
result is exactly the one that was tested. `assets/brain.bz2` is the plan it follows; `tools/make_brain.py` writes that plan.
Without the brain everything else works, only without free talk.

## Where things are

| File | What it does |
| --- | --- |
| `main.py` | Starts the app |
| `taskmanager/app.py` | Joins the screens, reminders and voice together |
| `taskmanager/about.py` | Name, version and developer |
| `taskmanager/store.py` | Saves tasks, sections, projects and settings on the device |
| `taskmanager/when.py`, `repeat.py` | Dates, times and repeating |
| `taskmanager/understand.py`, `bangla.py`, `errands.py` | Work out what a sentence asks for |
| `taskmanager/assistant.py` | The offline assistant |
| `taskmanager/chat.py`, `company.py`, `facts.py` | Free talk, and what you tell about yourself |
| `taskmanager/ordinary.py`, `thread.py` | Ordinary sentences ("I have an exam in 17 days"), and going on from what was said before ("the day before", "it") |
| `taskmanager/talker.py`, `android/talker/` | The small language model that talks with you without internet |
| `taskmanager/downloads.py`, `shrink.py`, `ui/complete.py`, `tools/make_brain.py` | "Make Bolt complete": fetches ears, voice and brain, and makes the brain small |
| `taskmanager/memory.py` | What the offline assistant has learned from you |
| `taskmanager/accounts.py` | Separate accounts by email |
| `taskmanager/ai.py`, `tools.py` | The online assistant and what it may do |
| `taskmanager/services.py` | Connects to Claude, ChatGPT, Gemini or another service |
| `taskmanager/conversation.py` | Offline or online: picks who answers, and keeps the conversation |
| `taskmanager/lang.py`, `bangla_words.py`, `bangla_numbers.py` | The two languages |
| `taskmanager/reminders.py`, `morning.py` | Decide what to say and when, and what Bolt reads out in the morning |
| `taskmanager/device.py`, `phone.py` | Google, Maps, contacts, calls, calendar, alarms and the phone's microphone and voice |
| `taskmanager/quick.py`, `service_quickadd.py` | The helper that answers when the app is closed |
| `taskmanager/called.py`, `ui/wake.py`, `android/ear/` | "Hey Bolt": finding the name in a sentence, the switches, and the small ear that waits for it |
| `taskmanager/voice/`, `tools/get_voices.py` | Speaking and listening, and the voice files |
| `taskmanager/orders.py`, `already.py` | The task's name without the order around it, and a task that is on the list already: "there is a task named …, reschedule it" |
| `taskmanager/project_sense.py`, `project_deeds.py` | Projects by voice: finding the one that is meant, and keeping it apart from the normal tasks |
| `taskmanager/ui/` | The screens. All colours are in `look.py`; `calm.py` keeps the app quick |
| `taskmanager/backgrounds.py`, `tools/backgrounds.py` | The names of the backgrounds, and how the pictures are made |
| `android/`, `buildozer.spec` | The Java parts and how the APK is put together |
| `tests/` | Checks. Run with `pip install pytest`, then `pytest` |

## Credits

Fonts: Anek Bangla (SIL Open Font License). Icons: Phosphor (MIT). The background pictures were made for this app.
Speech recognition: Parakeet 110M by NVIDIA (CC BY 4.0) and a Bangla model from Vosk (Apache 2.0). Bangla voice: Coqui.
All three run on the device with sherpa-onnx (Apache 2.0).
The ear for "Hey Bolt" was trained for this app on top of the small zh-en keyword model of the k2 team (Apache 2.0).
Free talk without internet: Gemma 3 1B by Google, made smaller for this app, under the Gemma Terms of Use
(`assets/licences`), with llama.cpp (MIT).
`android/libs` holds the C++ library from Google's Android NDK r30 (Apache 2.0 with LLVM exception).
