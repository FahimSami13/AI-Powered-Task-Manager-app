package app.mytasks.taskmanager;

import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ResolveInfo;
import android.media.AudioFormat;
import android.net.ConnectivityManager;
import android.net.NetworkInfo;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.os.SystemClock;
import android.speech.RecognitionListener;
import android.speech.RecognitionService;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.text.TextUtils;
import java.io.File;
import java.io.IOException;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;
import java.util.regex.Pattern;

/**
 * The phone's own speech service (usually Google's, the one behind the microphone of the keyboard), listening live.
 *
 * <p>Such a service likes to stop by itself: at the first short pause, and after some seconds when nobody has begun yet.
 * But people think before they talk, and in the middle of a sentence. So here this decides when somebody has finished, and
 * not the service. Since Android 13 it is asked for one long session that goes on after a pause. Where it stops all the
 * same, it is started again at once, and the parts are put together.
 *
 * <p>Phones differ: some have several services, and some of those only know a few languages or never answer. So each is
 * given a short chance before anybody has spoken. Whoever started this looks at the fields now and then, like with Recorder.
 */
public class Ears implements RecognitionListener {
    private static final String GOOGLE = "com.google.android.googlequicksearchbox"; // it knows the most languages
    private static final int WAKE_WITHIN = 6000, START_WITHIN = 3000, ANSWER_WITHIN = 8000, AT_ONCE = 700, PAUSE = 1800,
            READS_WITHIN = 1500; // milliseconds
    /** How long it may be quiet after some words, before somebody has finished. */
    static final int PATIENCE = 3000;
    private static final int UNFINISHED = 2000, SHORTLY = 1200, // so much more in the middle of a sentence, and only so much after a "yes"
            BEGIN_WITHIN = 15_000, AGAIN_WITHIN = 8000, // for the first word, and for the next one after something that nobody understood
            LISTENS = 1500, GONE = 2000, // silence counts only when the service has listened to it, but it may also not come back
            VOICE = 1500, STILL_LOUD = 3000, // the words come so late after the voice. But noise is no reason to wait for ever
            LAST_WITHIN = 1500, LONGEST = 120_000, LOOK_EVERY = 100;
    private static final int EVERYTHING = 0, NO_NAMES = 1, SIMPLE = 2; // what the service is asked for
    private static final Pattern SHORT = Pattern.compile("(yes|yeah|yep|no|nope|ok|okay|sure|stop|cancel|never mind|done|thanks|thank you|bye|goodbye"
            + "|হ্যাঁ|হ্যা|জি|হুম|না|ঠিক আছে|আচ্ছা|ধন্যবাদ|বাদ দাও|থামো)[.!।]?", Pattern.CASE_INSENSITIVE); // there is nothing to wait for
    private static final Pattern HALF = Pattern.compile("(.*\\s)?(a|an|the|to|at|on|in|by|for|from|of|with|and|or|but|that|my|your|his|her|our|their|this|is|are"
            + "|was|about|before|after|until|till|every|then|because|if|when|so|add|remind|remind me|call|called|named|please|um+|uh+|er+|like|next|bolt"
            + "|এবং|আর|ও|জন্য|থেকে|আমার|আমাকে|তোমার|যে|একটা|একটি|এই|তারপর|কারণ|যদি|নাম|নামে|বোল্ট)[,.]?", Pattern.CASE_INSENSITIVE); // more must come
    private static final int PIPE = 65536; // so many bytes fit into a pipe that nobody reads
    private static final long WEEK = 7L * 24 * 60 * 60 * 1000;
    private static int first; // the way that worked last time
    private static int accepted = EVERYTHING; // what the service took last time. Some refuse the extras of newer phones

    public volatile float level;
    public volatile boolean ready, began; // it listens now, and: someone has said something
    public volatile boolean finished, failed; // failed: no service could listen
    public volatile String words = "";   // so far
    public volatile String guesses = ""; // at the end: one on each line, the best first
    public volatile String spoken = "";  // "en" or "bn", if the phone can tell
    private final Context context;
    private final String language, names;
    private final int patience;
    private final File recording; // what to hear, or null: the microphone
    private ParcelFileDescriptor source;
    volatile int given; // bytes of the recording that went into the pipe
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Runnable late = this::tooLate, look = this::look, goOn = this::goOn;
    private final Quiet ear;
    private final List<List<String>> parts = new ArrayList<>(); // what was said before each pause: the guesses, the best first
    private String now = ""; // the words since the last pause, so far
    private boolean hears; // the microphone is on now
    private boolean enough; // a tap said that this was all
    boolean stopping; // only the last words are still to come
    private long open, since; // when it began to listen: the first time, and this time
    private long last, voice, missed; // when there was a new word, a voice, and something that nobody understood
    private boolean lasted, second; // it has listened well before. second: this is not the first time
    private int quick; // so often it stopped at once, without a word
    private int asks = accepted, busy; // busy: so often it had no time
    private float quietest; // the level of the room itself
    private List<ComponentName> services;
    private SpeechRecognizer service;
    private long started;
    private int way, tried;
    private boolean reads; // the service takes the recording

    public static boolean possible(Context context) {
        return !services(context).isEmpty();
    }

    /** Without internet these services mostly fail, and often only after somebody has talked. */
    public static boolean online(Context context) {
        try {
            NetworkInfo net = context.getSystemService(ConnectivityManager.class).getActiveNetworkInfo();
            return net != null && net.isConnected();
        } catch (RuntimeException e) { // not allowed to look
            return true;
        }
    }

    interface Pipe {
        ParcelFileDescriptor[] make() throws IOException;
    }

    static Pipe pipe = ParcelFileDescriptor::createPipe;

    /** Since Android 13 a service can hear a recording, but not every one does. After a week it gets a new chance, it may be a newer one. */
    static boolean takesRecordings(Context context) {
        File not = new File(context.getFilesDir(), "no_recordings");
        return Build.VERSION.SDK_INT >= 33 && System.currentTimeMillis() - not.lastModified() > WEEK;
    }

    static int first() {
        return first;
    }

    static void forget() {
        first = 0;
        accepted = EVERYTHING;
    }

    /** language: "en" or "bn". names: words to expect, one on each line. */
    public Ears(Context context, String language, String names) {
        this(context, language, names, PATIENCE);
    }

    /** patience: how many milliseconds it may be quiet after some words. */
    public Ears(Context context, String language, String names, int patience) {
        this(context, language, names, patience, null);
    }

    /** recording: hear this file instead of the microphone. 16 bit, 16000 a second. */
    Ears(Context context, String language, String names, File recording) {
        this(context, language, names, PATIENCE, recording);
    }

    private Ears(Context context, String language, String names, int patience, File recording) {
        this.context = context;
        this.language = language;
        this.names = names;
        this.patience = patience;
        this.recording = recording;
        ear = new Quiet(context.getApplicationContext()); // the window may be gone before this ends
    }

    /** Google's, then the one that is set in the phone (null), then any other. */
    private static List<ComponentName> services(Context context) {
        List<ComponentName> all = new ArrayList<>();
        for (ResolveInfo r : context.getPackageManager().queryIntentServices(new Intent(RecognitionService.SERVICE_INTERFACE), 0)) {
            all.add(new ComponentName(r.serviceInfo.packageName, r.serviceInfo.name));
        }
        if (all.isEmpty()) {
            return all;
        }
        int google = 0;
        while (google < all.size() && !all.get(google).getPackageName().equals(GOOGLE)) {
            google++;
        }
        List<ComponentName> best = new ArrayList<>();
        if (google < all.size()) {
            best.add(all.remove(google));
        }
        best.add(null);
        if (all.size() > 1) { // with one left, that is the one that is set
            best.addAll(all);
        }
        return best;
    }

    public void start() {
        main.post(() -> {
            if (finished) {
                return;
            }
            ear.hold(true);
            services = services(context);
            way = first < services.size() ? first : 0;
            listen();
        });
    }

    /** That was all: write down what was heard so far. */
    public void finish() {
        main.post(() -> {
            enough = true;
            if (!finished && !stopping) {
                stop();
            }
        });
    }

    /** Stop, whatever was said. */
    public void cancel() {
        main.post(() -> {
            parts.clear();
            now = "";
            words = "";
            end(false);
        });
    }

    private void listen() {
        if (finished) {
            return;
        }
        if (tried >= services.size()) {
            end(true);
            return;
        }
        started = SystemClock.uptimeMillis();
        wait(open > 0 || tried > 0 || recording != null ? START_WITHIN : WAKE_WITHIN); // the first is the best one, and may still have to wake up
        try {
            ComponentName which = services.get(way);
            service = which == null ? SpeechRecognizer.createSpeechRecognizer(context) : SpeechRecognizer.createSpeechRecognizer(context, which);
            service.setRecognitionListener(this);
            service.startListening(recording == null ? request() : give(request()));
        } catch (IOException | RuntimeException e) {
            if (open > 0) {
                again();
            } else {
                next();
            }
        }
    }

    // ------------------------------------------------ when somebody has finished

    /** Runs all the time while it listens to the microphone. */
    private void look() {
        if (finished || stopping) {
            return;
        }
        if (isOver(SystemClock.uptimeMillis())) {
            stop();
        } else {
            main.postDelayed(look, LOOK_EVERY);
        }
    }

    private boolean isOver(long time) {
        if (time - open > LONGEST) {
            return true;
        }
        if (words.isEmpty()) {
            return (time - open > BEGIN_WITHIN || missed > 0 && time - missed > AGAIN_WITHIN) && time - voice > VOICE;
        }
        long quiet = time - last;
        int enoughQuiet = SHORT.matcher(words).matches() ? Math.min(patience, SHORTLY) : HALF.matcher(words).matches() ? patience + UNFINISHED : patience;
        if (quiet < enoughQuiet || (hears ? second && time - since < LISTENS : quiet < enoughQuiet + GONE)) {
            return false;
        }
        return time - voice > VOICE || quiet > enoughQuiet + STILL_LOUD;
    }

    /** Nobody goes on. The service may still know the last words. */
    private void stop() {
        stopping = true;
        main.removeCallbacks(goOn);
        boolean nothing = words.isEmpty() && voice < since; // no sound since it was started
        if (service == null || !hears || !enough && (nothing || now.isEmpty() && !words.isEmpty())) {
            done(false);
            return;
        }
        wait(words.isEmpty() ? ANSWER_WITHIN : LAST_WITHIN);
        try {
            service.stopListening();
        } catch (RuntimeException e) {
            done(false);
        }
    }

    /** asFailure: when there are no words, that is the fault of the service. */
    private void done(boolean asFailure) {
        keep(new ArrayList<>());
        if (words.isEmpty()) {
            end(asFailure);
        } else {
            putTogether();
        }
    }

    /** What the service is sure of now, up to a pause. */
    private void keep(List<String> found) {
        if (found.isEmpty() && !now.isEmpty()) {
            found.add(now);
        }
        now = "";
        if (!found.isEmpty()) {
            int before = words.split(" ").length;
            boolean none = words.isEmpty();
            if (repeats(found.get(0))) {
                parts.clear();
            }
            parts.add(found);
            words = said();
            if (none || words.split(" ").length > before) {
                last = SystemClock.uptimeMillis();
            }
        }
    }

    /** The service has stopped by itself, and somebody may go on, or has not even begun. */
    private void again() {
        hears = false;
        if (finished || stopping) {
            return;
        }
        quick = last < started && SystemClock.uptimeMillis() - started < AT_ONCE ? quick + 1 : 0;
        if (quick >= 2) {
            asks = SIMPLE; // perhaps it says that it knows long sessions, and does not
        }
        second = true;
        main.removeCallbacks(late);
        main.removeCallbacks(goOn);
        main.postDelayed(goOn, quick == 0 ? 50 : 250); // it has to clear up first
    }

    private void goOn() {
        if (finished || stopping) {
            return;
        }
        if (quick == 0 && service != null) {
            try {
                started = SystemClock.uptimeMillis();
                wait(START_WITHIN);
                service.startListening(request());
                return;
            } catch (RuntimeException e) { // then a new one
                e.printStackTrace();
            }
        }
        close();
        listen();
    }

    /** The words so far, with the parts from before. */
    private String said() {
        List<String> all = new ArrayList<>();
        for (List<String> part : repeats(now) ? new ArrayList<List<String>>() : parts) {
            all.add(part.get(0));
        }
        if (!now.isEmpty()) {
            all.add(now);
        }
        return TextUtils.join(" ", all);
    }

    /** After a pause some begin the whole sentence again. One word can be meant twice. */
    private boolean repeats(String text) {
        List<String> before = new ArrayList<>();
        for (List<String> part : parts) {
            before.add(part.get(0));
        }
        String all = TextUtils.join(" ", before).toLowerCase(Locale.ROOT);
        return all.contains(" ") && (text.toLowerCase(Locale.ROOT) + " ").startsWith(all + " ");
    }

    /** The best guess of every part comes first, then each other guess with the best ones around it. */
    private void putTogether() {
        List<String> all = new ArrayList<>();
        all.add(said());
        for (int at = 0; at < parts.size(); at++) {
            List<String> part = parts.get(at);
            for (int i = 1; i < part.size(); i++) {
                List<String> mix = new ArrayList<>();
                for (int k = 0; k < parts.size(); k++) {
                    mix.add(parts.get(k).get(k == at ? i : 0));
                }
                all.add(TextUtils.join(" ", mix));
            }
        }
        guesses = TextUtils.join("\n", all);
        end(false);
    }

    /** Put the recording into the question. */
    private Intent give(Intent ask) throws IOException {
        byte[] sound = EndOfSpeech.withoutPauses(Files.bytes(recording)); // else it would stop at the first one
        ParcelFileDescriptor[] ends = pipe.make();
        source = ends[0];
        new Thread(() -> {
            try (OutputStream out = new ParcelFileDescriptor.AutoCloseOutputStream(ends[1])) {
                byte[] all = Arrays.copyOf(sound, sound.length + 3 * 32000); // some seconds of silence: that was all
                for (int at = 0; at < all.length; at += 3200) {
                    int many = Math.min(3200, all.length - at);
                    out.write(all, at, many);
                    given += many;
                }
            } catch (IOException e) { // it has heard enough
            }
        }).start();
        return ask.putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE, source)
                .putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_CHANNEL_COUNT, 1)
                .putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_ENCODING, AudioFormat.ENCODING_PCM_16BIT)
                .putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_SAMPLING_RATE, 16000);
    }

    /** Does the service leave the recording alone? Then it listens to the microphone, and that is of no use here. */
    private boolean isLeft() {
        if (given > PIPE) {
            return false;
        }
        try {
            Files.write(new File(context.getFilesDir(), "no_recordings"), "");
        } catch (IOException e) { // then it is tried again the next time
            e.printStackTrace();
        }
        return true;
    }

    private Intent request() {
        Intent ask = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE, tag(language))
                .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5)
                .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, context.getPackageName());
        // The service counts the silence before the first word too. So it gets no short time here, or it stops before somebody has begun
        int silence = recording == null ? BEGIN_WITHIN : PAUSE;
        ask.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, silence)
                .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, silence);
        if (recording == null) {
            ask.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_MINIMUM_LENGTH_MILLIS, LONGEST);
            if (Build.VERSION.SDK_INT >= 33 && asks < SIMPLE) { // one session that goes on after a pause, until that length
                ask.putExtra(RecognizerIntent.EXTRA_SEGMENTED_SESSION, RecognizerIntent.EXTRA_SPEECH_INPUT_MINIMUM_LENGTH_MILLIS);
            }
        }
        if (!online(context)) { // some phones have files of their own for that
            ask.putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true);
        }
        if (asks > EVERYTHING) {
            return ask;
        }
        if (Build.VERSION.SDK_INT >= 33 && !names.isEmpty()) {
            ask.putStringArrayListExtra(RecognizerIntent.EXTRA_BIASING_STRINGS, new ArrayList<>(Arrays.asList(names.split("\n"))));
        }
        if (Build.VERSION.SDK_INT >= 34) {
            ask.putExtra(RecognizerIntent.EXTRA_ENABLE_LANGUAGE_DETECTION, true)
                    .putStringArrayListExtra(RecognizerIntent.EXTRA_LANGUAGE_DETECTION_ALLOWED_LANGUAGES,
                            new ArrayList<>(Arrays.asList(tag("en"), tag("bn"))));
        }
        return ask;
    }

    private static String tag(String language) {
        if ("bn".equals(language)) {
            return "bn-BD";
        }
        if (TimeZone.getDefault().getID().matches("Asia/(Dhaka|Dacca|Kolkata|Calcutta|Karachi|Kathmandu|Katmandu|Colombo|Thimphu)")) {
            return "en-IN"; // it knows how English sounds there
        }
        Locale phone = Locale.getDefault();
        return "en".equals(phone.getLanguage()) && !phone.getCountry().isEmpty() ? "en-" + phone.getCountry() : "en-US";
    }

    private void wait(int milliseconds) {
        main.removeCallbacks(late);
        main.postDelayed(late, milliseconds);
    }

    private void tooLate() {
        if (recording != null && ready && !reads) {
            reads = !isLeft();
            if (reads) {
                wait(ANSWER_WITHIN);
            } else {
                end(true);
            }
        } else if (recording != null) {
            if (!words.isEmpty()) {
                putTogether();
            } else if (ready || began) {
                end(true);
            } else {
                next();
            }
        } else if (stopping) {
            if (words.isEmpty()) {
                accepted = SIMPLE; // somebody has talked, and it kept that for itself
            }
            done(true);
        } else if (open > 0) {
            keep(new ArrayList<>());
            again();
        } else {
            next();
        }
    }

    /** Not every service knows the extras, and some refuse the whole question because of them. */
    private boolean askLess(int error) {
        boolean later = error == SpeechRecognizer.ERROR_RECOGNIZER_BUSY && busy++ < 3; // it may be done with something in a moment
        if (!later && (asks == SIMPLE || Build.VERSION.SDK_INT < 33 || error == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS
                || error == SpeechRecognizer.ERROR_NETWORK || error == SpeechRecognizer.ERROR_NETWORK_TIMEOUT)) {
            return false;
        }
        asks += later ? 0 : 1;
        close();
        main.postDelayed(this::listen, later ? 300 : 100);
        return true;
    }

    /** This one could not listen. Nobody has spoken yet, so the next one can try. */
    private void next() {
        if (recording != null) { // the app can hear that one itself
            end(true);
            return;
        }
        close();
        tried++;
        asks = accepted; // that was not the reason
        way = (way + 1) % services.size();
        main.postDelayed(this::listen, 100);
    }

    private void end(boolean asFailure) {
        if (finished) {
            return;
        }
        close();
        if (guesses.isEmpty()) {
            guesses = words;
        }
        ear.hold(false);
        main.removeCallbacks(look);
        main.removeCallbacks(goOn);
        failed = asFailure;
        finished = true;
    }

    private void close() {
        main.removeCallbacks(late);
        closeSource();
        if (service != null) {
            try {
                service.destroy();
            } catch (RuntimeException ignored) {
                // it was gone already
            }
        }
        service = null;
    }

    /** The service has its own end of the pipe as soon as it is ready. */
    private void closeSource() {
        try {
            if (source != null) {
                source.close();
            }
        } catch (IOException e) {
            e.printStackTrace();
        }
        source = null;
    }

    private static List<String> found(Bundle results) {
        List<String> all = results == null ? null : results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
        List<String> real = new ArrayList<>();
        for (String one : all == null ? new ArrayList<String>() : all) {
            if (one != null && !one.trim().isEmpty()) {
                real.add(one.trim().replace('\n', ' '));
            }
        }
        return real;
    }

    @Override
    public void onReadyForSpeech(Bundle params) {
        ready = true;
        first = way;
        if (recording != null) {
            closeSource();
            wait(READS_WITHIN);
            return;
        }
        hears();
        since = SystemClock.uptimeMillis();
        if (open == 0) {
            open = since;
            accepted = asks;
            main.post(look);
        }
    }

    /** There is a sign of life, so the microphone is on. */
    private void hears() {
        if (!stopping) {
            hears = true;
            main.removeCallbacks(late);
        }
    }

    @Override
    public void onBeginningOfSpeech() {
        began = true;
        if (recording == null) {
            voice = SystemClock.uptimeMillis();
            hears();
        }
    }

    @Override
    public void onRmsChanged(float loudness) { // about -2 to 10
        level = Math.max(0, Math.min(1, (loudness + 2) / 12));
        quietest = Math.min(level, quietest + .005f);
        if (level > quietest + .25f) {
            voice = SystemClock.uptimeMillis();
        }
    }

    @Override
    public void onPartialResults(Bundle results) {
        List<String> all = found(results);
        if (all.isEmpty()) {
            return;
        }
        began = true;
        if (!all.get(0).equals(now)) {
            now = all.get(0);
            words = said();
            last = SystemClock.uptimeMillis();
        }
        if (recording == null) {
            missed = 0;
            hears();
        }
    }

    /** Android 13: a part of the long session, up to a pause. The microphone stays on. */
    @Override
    public void onSegmentResults(Bundle results) {
        if (service == null || recording != null) {
            return;
        }
        keep(found(results));
        hears();
        if (stopping) {
            wait(AT_ONCE);
        }
    }

    @Override
    public void onEndOfSegmentedSession() {
        if (service == null || recording != null) {
            return;
        }
        keep(new ArrayList<>());
        ended();
    }

    /** This session is over, without a fault. */
    private void ended() {
        lasted = true;
        if (stopping) {
            done(false);
        } else {
            again();
        }
    }

    @Override
    public void onEndOfSpeech() {
        level = 0;
        if (recording == null ? !stopping : reads) {
            hears = false;
            wait(ANSWER_WITHIN);
        }
    }

    @Override
    public void onResults(Bundle results) {
        if (recording != null && isLeft()) { // these are other words
            words = "";
            end(true);
            return;
        }
        if (recording != null) {
            guesses = TextUtils.join("\n", found(results));
            end(false);
        } else if (service != null) {
            keep(found(results));
            ended();
        }
    }

    @Override
    public void onError(int error) {
        if (service == null) {
            return;
        }
        if (recording != null) {
            end(true);
            return;
        }
        keep(new ArrayList<>());
        boolean silence = error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT;
        lasted |= silence && SystemClock.uptimeMillis() - started > AT_ONCE;
        if (stopping) {
            done(!silence && began);
        } else if (!words.isEmpty() || silence && lasted) {
            if (words.isEmpty() && began && error == SpeechRecognizer.ERROR_NO_MATCH) {
                missed = SystemClock.uptimeMillis();
            }
            again();
        } else if (began) {
            end(true);
        } else if (!askLess(error)) {
            next();
        }
    }

    @Override // Android 14
    public void onLanguageDetection(Bundle results) {
        String heard = results.getString(SpeechRecognizer.DETECTED_LANGUAGE);
        if (heard != null && results.getInt(SpeechRecognizer.LANGUAGE_DETECTION_CONFIDENCE_LEVEL)
                >= SpeechRecognizer.LANGUAGE_DETECTION_CONFIDENCE_LEVEL_CONFIDENT) {
            spoken = heard.split("[-_]")[0];
        }
    }

    @Override public void onBufferReceived(byte[] buffer) { }
    @Override public void onEvent(int type, Bundle params) { }
}
