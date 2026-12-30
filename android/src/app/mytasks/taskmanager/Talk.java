package app.mytasks.taskmanager;

import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.content.pm.PackageManager;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.SystemClock;
import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * One talk with Bolt outside the app: from the panel on the home screen (MicActivity), or with the voice alone after
 * "Hey Bolt" (WakeService). What there is to see is up to the Face.
 *
 * <p>The phone's own speech service writes down what is said (Ears), or this records the sound (Recorder). It hands
 * that to the Python helper (taskmanager/quick.py) through the folder "quick": 12.txt with words or 12.pcm with sound
 * goes in, 12.json with the answer comes out, and then 12-0.json, 12-1.json and so on with the voice, one sentence at
 * a time. While a long answer is still being found, 12.sofar has its first words. The helper has the same assistant as
 * the app, so it can add a task, list what is due, and so on.
 *
 * <p>Nobody must ever wait here for nothing. This holds on to the helper, because Android lets a helper that
 * nobody holds work only at the slowest speed. The helper calls the file 12.now while it finds out the words, then
 * 12.sure while it does the job, and touches it every second. When it has not even started after a while, or that sign
 * stops coming, the app opens and answers.
 *
 * <p>After "Hey Bolt", WakeService goes on recording what follows the name into 12.part. It writes 12.done at the end,
 * with "words" or "nothing" in it.
 */
final class Talk {
    interface Face {
        void words(CharSequence text);
        void said(CharSequence text);
        void level(float loud);
        /** Buttons to answer with. */
        void choices(List<String> all);
        /** The languages to choose from, or null. now: the one it listens for. */
        void languages(JSONObject names, String now);
        /** A button that opens the app. */
        void offerApp();
        /** A button that gets the app's own ears, which need no internet and no help. */
        void offerEars();
        /** Can this open the app by itself? */
        boolean canOpen();
        /** Go to the app. file: what was heard, for the app to answer, or null. */
        void open(String screen, String file);
        void over();
        /** Shall the screen stay on? When it goes off, Android closes the panel and the microphone. */
        void awake(boolean on);
    }

    static final int LISTENING = 1, THINKING = 2, ANSWERING = 3, RESTING = 4, CALLED = 5, LEAVING = 6;
    private static final int LOOK_EVERY = 50, STILL = 8000, HAND_OVER = 12_000, GIVE_UP = 90_000, VOICE_GIVE_UP = 20_000,
            TWICE = 1000, WAKE = 5000, STAY = 2500, CALL_GIVE_UP = 65_000; // milliseconds

    private final Context context;
    private final Face face;
    private final Handler clock = new Handler(Looper.getMainLooper());
    private final Runnable look = this::look;
    private final JSONObject setup;
    private final File folder;
    private final Speech speech;
    private Recorder recorder; // one of these two listens
    Ears ears;
    private String language; // what the phone's speech service listens for. Empty: the app listens itself
    private File recorded; // what the service hears now, or null: the microphone
    private boolean changed, held, broke, written; // broke: the phone's speech service, once already. written: words went to the helper, and not sound
    private JSONObject answer;
    private String turn;
    private long since, woken, sign, signed; // sign: the last sign of life of the helper, and signed: when it came
    private int state, spoken, pieces;
    private boolean begun; // the first words of the answer are there
    private boolean hands_free; // it was called by its name, so it also goes away by itself
    private CharSequence question; // that waits for an answer now, or null
    private CharSequence listening, shown = "";

    private final Quiet ear; // while this listens and speaks, the ear for "Hey Bolt" does not
    private final ServiceConnection helper = new ServiceConnection() {
        @Override public void onServiceConnected(ComponentName name, IBinder service) { }
        @Override public void onServiceDisconnected(ComponentName name) { }
    };

    Talk(Context context, JSONObject setup, Face face) {
        this.context = context;
        this.setup = setup;
        this.face = face;
        ear = new Quiet(context);
        folder = folder(context);
        language = setup.optString("ears");
        speech = new Speech(context, false);
    }

    static File folder(Context context) {
        File folder = new File(context.getFilesDir(), "quick");
        folder.mkdirs();
        return folder;
    }

    /** What the app has written down for the parts outside it. Null when the app has not been opened yet, or not since an update:
     * the helper is still the old one until then. */
    static JSONObject setup(Context context) {
        try {
            JSONObject setup = new JSONObject(Files.read(new File(context.getFilesDir(), "widget.json")));
            String version = context.getPackageManager().getPackageInfo(context.getPackageName(), 0).versionName;
            return setup.optString("version").equals(version) ? setup : null;
        } catch (IOException | JSONException e) {
            return null;
        } catch (PackageManager.NameNotFoundException e) {
            throw new IllegalStateException(e); // it is this app itself
        }
    }

    /** Only one can answer a call: the one that takes it away. */
    static boolean take(Context context, String call) {
        return new File(folder(context), call + ".call").delete();
    }

    /** The microphone was tapped. */
    void begin() {
        wake(); // it starts while the person talks
        listen();
    }

    /** "Hey Bolt". call: the name of the files with what follows. */
    void begin(String call) {
        wake();
        hands_free = true;
        turn = call;
        words(setup.optString("listening"));
        change(CALLED);
    }

    /** Start the helper and hold it. If it is running already, nothing happens. */
    private void wake() {
        letGo(); // one that has ended only goes away, and can start again, when nobody holds it
        try {
            context.startService(ServiceQuickadd.getDefaultIntent(context, "", "", "", ""));
            held = context.bindService(new Intent(context, ServiceQuickadd.class), helper, Context.BIND_AUTO_CREATE | Context.BIND_IMPORTANT);
        } catch (RuntimeException e) { // the app will answer instead
            e.printStackTrace();
        }
    }

    private void letGo() {
        if (held) {
            context.unbindService(helper);
            held = false;
        }
    }

    /** Listen to something new. */
    void listen() {
        broke = false;
        speech.stop();
        face.choices(new ArrayList<>());
        question = null;
        hear(null);
    }

    /** instead: what to show in place of "Listening…". */
    private void hear(CharSequence instead) {
        turn = String.valueOf(System.currentTimeMillis());
        face.said("");
        recorder = null;
        ears = null;
        listening = instead == null ? setup.optString("listening") : instead;
        if (phoneListens()) {
            words(instead == null ? setup.optString("one_moment") : instead);
            ears = new Ears(context, language, setup.optString("names"), 1000 * patience(setup));
            ears.start();
            face.languages(setup.optJSONObject("languages"), language);
        } else {
            record();
        }
        change(LISTENING);
    }

    /** How many seconds it may be quiet after some words. It is chosen in the app's settings. */
    static int patience(JSONObject setup) {
        return setup.optInt("patience", EndOfSpeech.PAUSE);
    }

    private boolean phoneListens() {
        return !language.isEmpty() && Ears.possible(context) && (Ears.online(context) || !hasOwnEars());
    }

    /** A small download brings them later. Until then only the phone's speech service or the online AI can hear. */
    private boolean hasOwnEars() {
        return setup.optBoolean("own", true);
    }

    /** The phone's speech service hears a recording better than the app does, if it takes one. */
    private void hearRecording(File sound) {
        recorded = sound;
        if (phoneListens() && Ears.takesRecordings(context)) {
            listening = setup.optString("thinking");
            words(listening);
            ears = new Ears(context, language, setup.optString("names"), sound);
            ears.start();
            change(LISTENING);
        } else if (phoneListens() && !hasOwnEars()) { // before Android 13 it can only listen itself
            forget();
            askWhat();
        } else {
            hearOurselves();
        }
    }

    /** The helper has ears too. */
    private void hearOurselves() {
        if (recorded.renameTo(new File(folder, turn + ".pcm"))) {
            written = false;
            think();
        } else {
            trouble();
        }
        recorded = null;
    }

    private void record() {
        face.languages(null, null);
        words(listening);
        recorder = new Recorder(new File(folder, turn + ".part").getPath(), 1000 * patience(setup));
        recorder.start();
    }

    /** other: "en" or "bn". */
    void listenFor(String other, CharSequence instead) {
        if (ears != null) {
            ears.cancel();
        }
        speak(other);
        hear(instead);
    }

    private void speak(String other) {
        language = other;
        try {
            Files.write(new File(folder, turn + ".ears"), other); // the helper remembers it
        } catch (IOException e) {
            e.printStackTrace();
        }
    }

    /** Something was tapped instead of said. */
    void send(String text) {
        if (ears != null) {
            ears.cancel();
        }
        if (recorder != null) {
            recorder.finish();
        }
        speech.stop();
        face.choices(new ArrayList<>());
        face.said(text.split("\n")[0]);
        turn = String.valueOf(System.currentTimeMillis());
        try {
            Files.write(new File(folder, turn + ".txt"), text);
            written = true;
            think();
        } catch (IOException e) {
            say(e.getMessage());
        }
    }

    private void think() {
        face.languages(null, null);
        words(setup.optString("thinking"));
        begun = false;
        change(THINKING);
    }

    private void change(int to) {
        state = to;
        ear.hold(true);
        face.awake(true);
        woken = 0;
        since = signed = SystemClock.uptimeMillis();
        sign = 0;
        face.level(0);
        clock.removeCallbacks(look);
        clock.postDelayed(look, LOOK_EVERY);
    }

    /** Runs twenty times a second and moves on when something has finished. */
    private void look() {
        long passed = SystemClock.uptimeMillis() - since;
        if (state == CALLED) {
            lookAtCall(passed);
        } else if (state == LEAVING) {
            if (passed > STAY && !speech.isSpeaking()) {
                face.over();
                return;
            }
        } else if (state == LISTENING && ears != null) {
            lookAtEars();
        } else if (state == LISTENING) {
            face.level(recorder.level);
            if (recorder.finished) {
                File sound = new File(folder, turn + ".part");
                if (recorder.problem != null) { // busy, or taken by a call. It is allowed, or this would not have started
                    trouble();
                } else if (!recorder.heard) { // after a question, keep it in view with its buttons
                    say(question != null ? question : setup.optString("nothing_heard"));
                } else if (sound.renameTo(new File(folder, turn + ".pcm"))) {
                    written = false;
                    think();
                }
                sound.delete();
            }
        } else if (state == THINKING) {
            File came = new File(folder, turn + ".json");
            if (came.isFile()) {
                try {
                    answer = new JSONObject(Files.read(came));
                    show();
                } catch (IOException | JSONException e) {
                    say(setup.optString("trouble"));
                }
                came.delete();
            } else if (passed > GIVE_UP) {
                trouble();
            } else if (isSilent() && handOver()) {
                return;
            } else if (isSilent() && new File(folder, turn + ".sure").isFile()) { // it may be done or not
                trouble();
            } else if (passed / WAKE > woken) { // it may have gone away just when it was needed
                woken = passed / WAKE;
                wake();
            }
            if (state == THINKING) {
                showBeginning();
            }
            if (state == THINKING && passed > STILL && !begun) {
                words(setup.optString("still"));
            }
        } else if (state == ANSWERING && spoken < pieces && passed < VOICE_GIVE_UP * (spoken + 1L)) {
            File piece = new File(folder, turn + "-" + spoken + ".json");
            if (piece.isFile()) {
                try {
                    speech.say(Files.read(piece));
                } catch (IOException | JSONException e) { // the words are on the screen anyway
                    e.printStackTrace();
                }
                piece.delete();
                spoken++;
            }
        } else if (state == ANSWERING && !speech.isSpeaking()) {
            if (answer.optBoolean("waiting")) {
                listenAgain();
            } else if (!answer.optString("open").isEmpty() && face.canOpen()) {
                face.open(answer.optString("open"), null);
                return;
            } else if (passed > Math.max(STAY, shown.length() * 60)) { // time to read it, when it is not spoken
                face.over();
                return;
            }
        }
        if (isBusy()) {
            clock.removeCallbacks(look);
            clock.postDelayed(look, LOOK_EVERY);
        }
    }

    /** What followed the name? */
    private void lookAtCall(long passed) {
        face.level(.4f + .4f * (float) Math.sin(passed / 150.0));
        File done = new File(folder, turn + ".done"), sound = new File(folder, turn + ".part");
        String what = "";
        try {
            what = Files.read(done);
        } catch (IOException e) { // not yet
            if (passed < CALL_GIVE_UP) {
                return;
            }
        }
        done.delete();
        if (what.equals("words") && sound.isFile()) {
            hearRecording(sound);
            return;
        }
        sound.delete();
        askWhat();
    }

    /** "Yes?", and then it listens. */
    private void askWhat() {
        words(setup.optString("yes"));
        aloud("yes");
        answer = new JSONObject();
        try {
            answer.put("waiting", true);
        } catch (JSONException e) {
            throw new IllegalStateException(e); // these are fine words
        }
        pieces = 0;
        change(ANSWERING);
    }

    /** With nothing to look at, some things have to be said. */
    private void aloud(String what) {
        JSONObject all = setup.optJSONObject("aloud");
        if (hands_free && all != null && all.has(what)) {
            try {
                speech.say(all.getJSONArray(what).toString());
            } catch (JSONException e) {
                e.printStackTrace();
            }
        }
    }

    private void lookAtEars() {
        face.level(ears.level);
        if (ears.ready) {
            words(listening);
        }
        face.said(ears.words);
        if (!ears.finished) {
            return;
        }
        Ears heard = ears;
        ears = null;
        if (recorded != null && hasOwnEars() && (heard.failed || heard.guesses.isEmpty())) {
            hearOurselves();
        } else if (recorded != null && Ears.online(context) && (heard.failed || heard.guesses.isEmpty())) {
            forget(); // the service may still have been waking up, and not every one takes a recording
            askWhat();
        } else if (heard.failed && !hasOwnEars() && recorded == null && !broke && Ears.online(context)) {
            broke = true; // once more: it may only have been the line, or it was still waking up
            hear(heard.began ? setup.optString("say_again") : question);
        } else if (heard.failed && !hasOwnEars()) {
            forget();
            String why = Ears.online(context) ? "no_answer" : "no_ears";
            say(setup.optString(why));
            face.offerEars();
            aloud(why);
        } else if (heard.failed) { // the app listens itself
            listening = heard.began ? setup.optString("say_again") : listening;
            record();
        } else if (heard.guesses.isEmpty()) {
            forget();
            say(question != null ? question : setup.optString("nothing_heard"));
        } else if (!changed && heard.spoken.matches("en|bn") && !heard.spoken.equals(language)) {
            changed = true; // once is enough, it may be wrong
            if (recorded != null) {
                speak(heard.spoken);
                hearRecording(recorded);
            } else {
                listenFor(heard.spoken, setup.optString("said_" + heard.spoken));
            }
        } else {
            broke = false;
            forget();
            send(heard.guesses);
        }
    }

    private void forget() {
        if (recorded != null) {
            recorded.delete();
            recorded = null;
        }
    }

    /** A long answer comes word by word. */
    private void showBeginning() {
        try {
            String text = Files.read(new File(folder, turn + ".sofar"));
            begun = !text.isEmpty();
            if (begun && !text.contentEquals(shown)) {
                words(text);
            }
        } catch (IOException e) { // there is none yet, or it has just been replaced
        }
    }

    /** True when the helper has shown no sign of life for a while. */
    private boolean isSilent() {
        long now = Math.max(new File(folder, turn + ".now").lastModified(), new File(folder, turn + ".sure").lastModified());
        if (now != sign) {
            sign = now;
            signed = SystemClock.uptimeMillis();
        }
        return SystemClock.uptimeMillis() - signed > HAND_OVER;
    }

    /** Take it back from the helper and let the app answer. False if the helper is doing the job already. */
    private boolean handOver() {
        if (!face.canOpen()) {
            return false;
        }
        for (String kind : new String[] {".txt", ".pcm", ".now"}) {
            String name = turn + (written ? ".text.app" : ".sound.app");
            if (new File(folder, turn + kind).renameTo(new File(folder, name))) {
                face.open("talk", name);
                return true;
            }
        }
        return false;
    }

    private void show() throws JSONException {
        words(answer.getString("text"));
        face.said(answer.optString("heard"));
        JSONArray offered = answer.optJSONArray("choices");
        List<String> all = new ArrayList<>();
        for (int i = 0; offered != null && i < offered.length(); i++) {
            all.add(offered.getString(i));
        }
        face.choices(all);
        pieces = answer.optInt("pieces");
        spoken = 0;
        change(ANSWERING);
    }

    /** After a question, keep the question and its buttons in view while listening. */
    private void listenAgain() {
        question = shown;
        hear(question);
    }

    private void trouble() {
        face.choices(new ArrayList<>());
        say(setup.optString("trouble"));
        face.offerApp();
        aloud("trouble");
    }

    /** Show a message and wait for a tap. After "Hey Bolt" nobody may be near enough to tap, so then it goes away by itself. */
    private void say(CharSequence text) {
        face.languages(null, null);
        words(text);
        state = RESTING;
        if (hands_free) {
            change(LEAVING);
        } else {
            ear.hold(false);
            face.awake(false);
        }
        face.level(0);
    }

    private void words(CharSequence text) {
        shown = text;
        face.words(text);
    }

    /** The microphone in the panel was tapped. */
    void tap() {
        if (state == LISTENING && (SystemClock.uptimeMillis() - since < TWICE || ears != null && !ears.ready)) {
            return; // a double tap, or somebody was not sure that the first one had worked
        }
        if (state == LISTENING && ears != null) {
            ears.finish();
        } else if (state == LISTENING) {
            recorder.finish();
        } else if (state != THINKING && state != CALLED) {
            listen();
        }
    }

    /** Is it listening, thinking or answering now? */
    boolean isBusy() {
        return state != 0 && state != RESTING;
    }

    /** Has it listened at all? */
    boolean hasBegun() {
        return state != 0;
    }

    void close() {
        state = 0;
        clock.removeCallbacks(look);
        if (recorder != null) {
            recorder.finish();
        }
        if (ears != null) {
            ears.cancel();
        }
        forget();
        speech.close();
        letGo();
        ear.hold(false);
    }
}
