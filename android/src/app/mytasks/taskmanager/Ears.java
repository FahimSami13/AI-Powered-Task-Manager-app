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
 * <p>Such a service stops at the first short pause, whatever it is asked, and people pause in the middle of a sentence.
 * So this listens again at once and puts the parts together, until nobody goes on.
 *
 * <p>Phones differ: some have several services, and some of those only know a few languages or never answer. So each is
 * given a short chance before anybody has spoken. Whoever started this looks at the fields now and then, like with Recorder.
 */
public class Ears implements RecognitionListener {
    private static final String GOOGLE = "com.google.android.googlequicksearchbox"; // it knows the most languages
    private static final int WAKE_WITHIN = 6000, START_WITHIN = 3000, ANSWER_WITHIN = 8000, AT_ONCE = 700, PAUSE = 1800,
            READS_WITHIN = 1500; // milliseconds
    private static final int GOES_ON = 1300, UNFINISHED = 3500, BACK_WITHIN = 2000, NOISE = 2000, LONGEST = 90_000;
    private static final Pattern SHORT = Pattern.compile("(yes|yeah|yep|no|nope|ok|okay|sure|stop|cancel|never mind|done|thanks|thank you|bye|goodbye"
            + "|হ্যাঁ|হ্যা|জি|হুম|না|ঠিক আছে|আচ্ছা|ধন্যবাদ|বাদ দাও|থামো)[.!।]?", Pattern.CASE_INSENSITIVE); // there is nothing to wait for
    private static final Pattern HALF = Pattern.compile("(.*\\s)?(a|an|the|to|at|on|in|by|for|from|of|with|and|or|but|that|my|your|his|her|our|their|this|is|are"
            + "|was|about|before|after|until|till|every|then|because|if|when|so|add|remind|remind me|call|called|named|please|um+|uh+|er+|like|next|bolt"
            + "|এবং|আর|ও|জন্য|থেকে|আমার|আমাকে|তোমার|যে|একটা|একটি|এই|তারপর|কারণ|যদি|নাম|নামে|বোল্ট)[,.]?", Pattern.CASE_INSENSITIVE); // more must come
    private static final int PIPE = 65536; // so many bytes fit into a pipe that nobody reads
    private static final long WEEK = 7L * 24 * 60 * 60 * 1000;
    private static int first; // the way that worked last time
    private static boolean plain; // the extras of newer phones were refused

    public volatile float level;
    public volatile boolean ready, began; // it listens now, and: someone has said something
    public volatile boolean finished, failed; // failed: no service could listen
    public volatile String words = "";   // so far
    public volatile String guesses = ""; // at the end: one on each line, the best first
    public volatile String spoken = "";  // "en" or "bn", if the phone can tell
    private final Context context;
    private final String language, names;
    private final File recording; // what to hear, or null: the microphone
    private ParcelFileDescriptor source;
    volatile int given; // bytes of the recording that went into the pipe
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Runnable late = this::tooLate;
    private final Quiet ear;
    private final List<List<String>> parts = new ArrayList<>(); // what was said before each pause: the guesses, the best first
    private String now = ""; // the words since the last pause, so far
    private boolean more; // it listens on after a pause, and no new word has come yet
    private boolean enough, asked; // enough: a tap said that this was all. asked: a busy service was asked again
    private long begin;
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
        plain = false;
    }

    /** language: "en" or "bn". names: words to expect, one on each line. */
    public Ears(Context context, String language, String names) {
        this(context, language, names, null);
    }

    /** recording: hear this file instead of the microphone. 16 bit, 16000 a second. */
    Ears(Context context, String language, String names, File recording) {
        this.context = context;
        this.language = language;
        this.names = names;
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
            begin = SystemClock.uptimeMillis();
            services = services(context);
            way = first < services.size() ? first : 0;
            listen();
        });
    }

    /** That was all: write down what was heard so far. */
    public void finish() {
        main.post(() -> {
            enough = true;
            if (more) {
                putTogether();
            } else if (service != null) {
                wait(ANSWER_WITHIN);
                service.stopListening();
            }
        });
    }

    /** Stop, whatever was said. */
    public void cancel() {
        main.post(() -> {
            parts.clear();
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
        wait(more ? BACK_WITHIN : tried == 0 && recording == null ? WAKE_WITHIN : START_WITHIN); // the first is the best one, and may still have to wake up
        try {
            ComponentName which = services.get(way);
            service = which == null ? SpeechRecognizer.createSpeechRecognizer(context) : SpeechRecognizer.createSpeechRecognizer(context, which);
            service.setRecognitionListener(this);
            service.startListening(recording == null ? request() : give(request()));
        } catch (IOException | RuntimeException e) {
            if (more) {
                putTogether();
            } else {
                next();
            }
        }
    }

    /** The service has stopped, at a pause or because the line broke. Keep what it heard, and see if somebody goes on. */
    private void pause(List<String> found) {
        if (found.isEmpty() && !now.isEmpty()) {
            found.add(now);
        }
        now = "";
        if (!found.isEmpty()) {
            parts.add(found);
            words = said();
        }
        boolean other = spoken.matches("en|bn") && !spoken.equals(language); // then it is asked in that language
        if (found.isEmpty() || enough || other || SHORT.matcher(words).matches() || SystemClock.uptimeMillis() - begin > LONGEST) {
            putTogether();
            return;
        }
        more = true;
        asked = false;
        wait(BACK_WITHIN);
        main.postDelayed(this::goOn, 50); // it has to clear up first
    }

    private void goOn() {
        if (service == null || finished) {
            return;
        }
        try {
            wait(BACK_WITHIN);
            service.startListening(request());
        } catch (RuntimeException e) {
            putTogether();
        }
    }

    /** The words so far, with the parts from before. */
    private String said() {
        List<String> all = new ArrayList<>();
        for (List<String> part : parts) {
            all.add(part.get(0));
        }
        if (!now.isEmpty()) {
            all.add(now);
        }
        return TextUtils.join(" ", all);
    }

    /** Nobody goes on. The best guess of every part comes first, then each other guess with the best ones around it. */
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
                .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, context.getPackageName())
                .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, PAUSE)
                .putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, PAUSE);
        if (!online(context)) { // some phones have files of their own for that
            ask.putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true);
        }
        if (plain) {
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
        } else if (more || !words.isEmpty()) {
            putTogether();
        } else if (ready || began) {
            end(true);
        } else {
            next();
        }
    }

    /** Not every service knows the extras, and some refuse the whole question because of them. */
    private boolean plainly(int error) {
        if (plain || Build.VERSION.SDK_INT < 33 || error == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS
                || error == SpeechRecognizer.ERROR_NETWORK || error == SpeechRecognizer.ERROR_NETWORK_TIMEOUT) {
            return false;
        }
        plain = true;
        close();
        main.postDelayed(this::listen, 100);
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
        if (more) {
            wait(HALF.matcher(words).matches() ? UNFINISHED : GOES_ON);
        } else if (recording == null) {
            main.removeCallbacks(late);
        } else {
            closeSource();
            wait(READS_WITHIN);
        }
    }

    @Override
    public void onBeginningOfSpeech() {
        began = true;
        if (more) {
            wait(NOISE); // or words
        } else if (recording == null) {
            main.removeCallbacks(late);
        }
    }

    @Override
    public void onRmsChanged(float loudness) { // about -2 to 10
        level = Math.max(0, Math.min(1, (loudness + 2) / 12));
    }

    @Override
    public void onPartialResults(Bundle results) {
        List<String> all = found(results);
        if (!all.isEmpty()) {
            began = true;
            if (more) {
                more = false;
                main.removeCallbacks(late);
            }
            now = all.get(0);
            words = said();
        }
    }

    @Override
    public void onEndOfSpeech() {
        level = 0;
        if (!more && (recording == null || reads)) {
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
        } else {
            pause(found(results));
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
        if (more) { // nobody went on, or the service had not cleared up yet
            boolean busy = error == SpeechRecognizer.ERROR_RECOGNIZER_BUSY || error == SpeechRecognizer.ERROR_CLIENT;
            if (busy && !asked) {
                asked = true;
                close();
                main.postDelayed(this::listen, 250);
            } else {
                putTogether();
            }
            return;
        }
        boolean silence = error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT;
        if (!words.isEmpty()) {
            pause(new ArrayList<>());
        } else if (silence && SystemClock.uptimeMillis() - started > AT_ONCE) {
            end(false);
        } else if (began) {
            end(true);
        } else if (!plainly(error)) {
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
