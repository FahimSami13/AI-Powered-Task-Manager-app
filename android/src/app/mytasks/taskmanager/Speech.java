package app.mytasks.taskmanager;

import android.content.Context;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioManager;
import android.media.MediaPlayer;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import java.io.File;
import java.util.ArrayDeque;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicInteger;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Says sentences on the speaker, one part after another.
 *
 * <p>A part is {"lang": "bn", "text": "...", "wav": "...", "else": "..."}. If the sound file is there
 * it is played. If not, the phone's own voice reads the text. If the phone has no voice for that
 * language, it reads "else" in English, so it is never silent.
 */
public class Speech {
    private static final Locale[] BANGLA = {new Locale("bn", "BD"), new Locale("bn", "IN"), new Locale("bn")};

    private final Context context;
    private final AudioAttributes sound;
    private final AudioManager audio;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ArrayDeque<JSONObject> waiting = new ArrayDeque<>();
    private AudioFocusRequest focus;
    private TextToSpeech voice;
    private MediaPlayer player;
    private int voiceState = 1; // 1 while it starts, then TextToSpeech.SUCCESS or ERROR
    private int turn; // counts parts, so a late "finished" from an old one is ignored
    private volatile boolean speaking;
    private final AtomicInteger coming = new AtomicInteger(); // sentences handed in but not started yet
    private Runnable whenDone;

    /** Reminders use the alarm volume, which people keep up. Answers use the normal volume. */
    public Speech(Context context, boolean asAlarm) {
        this.context = context.getApplicationContext();
        audio = (AudioManager) context.getSystemService(Context.AUDIO_SERVICE);
        sound = new AudioAttributes.Builder()
                .setUsage(asAlarm ? AudioAttributes.USAGE_ALARM : AudioAttributes.USAGE_ASSISTANT)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build();
    }

    public boolean isSpeaking() {
        return speaking || coming.get() > 0;
    }

    /** Say these parts after anything that is still being said. */
    public void say(String parts) throws JSONException {
        say(parts, null);
    }

    void say(String parts, Runnable done) throws JSONException {
        JSONArray list = new JSONArray(parts);
        coming.incrementAndGet();
        main.post(() -> {
            whenDone = done;
            boolean idle = waiting.isEmpty() && player == null && !busyWithVoice;
            for (int i = 0; i < list.length(); i++) {
                waiting.add(list.optJSONObject(i));
            }
            if (idle) {
                next();
            }
            coming.decrementAndGet();
        });
    }

    public void stop() {
        main.post(() -> {
            waiting.clear();
            turn++;
            silence();
            finish();
        });
    }

    public void close() {
        main.post(() -> {
            waiting.clear();
            turn++;
            silence();
            if (voice != null) {
                voice.shutdown();
                voice = null;
            }
            finish();
        });
    }

    // Everything below runs on the main thread.

    private boolean busyWithVoice;

    private void next() {
        silence();
        JSONObject part = waiting.poll();
        if (part == null) {
            finish();
            return;
        }
        speaking = true;
        hush();
        int mine = ++turn;
        String wav = part.optString("wav");
        if (!wav.isEmpty() && new File(wav).isFile() && play(wav, mine)) {
            return;
        }
        busyWithVoice = true;
        if (voice == null) {
            voiceState = 1;
            voice = new TextToSpeech(context, state -> main.post(() -> {
                voiceState = state;
                read(part, mine);
            }));
        } else {
            read(part, mine);
        }
    }

    private boolean play(String wav, int mine) {
        MediaPlayer p = new MediaPlayer();
        try {
            p.setAudioAttributes(sound);
            p.setDataSource(wav);
            p.setOnCompletionListener(x -> after(mine));
            p.setOnErrorListener((x, what, extra) -> {
                after(mine);
                return true;
            });
            p.prepare();
            p.start();
            player = p;
            return true;
        } catch (Exception e) { // a broken file: let the phone's voice read it
            p.release();
            return false;
        }
    }

    private void read(JSONObject part, int mine) {
        if (mine != turn || voice == null || voiceState == 1) {
            return;
        }
        String text = part.optString("text");
        if (voiceState != TextToSpeech.SUCCESS || text.isEmpty()) {
            after(mine);
            return;
        }
        voice.setAudioAttributes(sound);
        if (!useLanguage(part.optString("lang"))) {
            text = part.optString("else");
            useLanguage("en");
        }
        voice.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            @Override
            public void onStart(String id) {}

            @Override
            public void onDone(String id) {
                after(Integer.parseInt(id));
            }

            @Override
            public void onError(String id) {
                after(Integer.parseInt(id));
            }

            @Override
            public void onStop(String id, boolean interrupted) {
                after(Integer.parseInt(id));
            }
        });
        if (text.isEmpty() || voice.speak(text, TextToSpeech.QUEUE_FLUSH, new Bundle(), String.valueOf(mine))
                != TextToSpeech.SUCCESS) {
            after(mine);
        }
    }

    private boolean useLanguage(String language) {
        for (Locale place : "bn".equals(language) ? BANGLA : new Locale[] {Locale.US, Locale.ENGLISH}) {
            if (voice.isLanguageAvailable(place) >= TextToSpeech.LANG_AVAILABLE
                    && voice.setLanguage(place) >= TextToSpeech.LANG_AVAILABLE) {
                return true;
            }
        }
        return false;
    }

    private void after(int finished) {
        main.post(() -> {
            if (finished == turn) {
                next();
            }
        });
    }

    private void silence() {
        busyWithVoice = false;
        if (player != null) {
            player.release();
            player = null;
        }
        if (voice != null && voice.isSpeaking()) {
            voice.stop();
        }
    }

    private void finish() {
        speaking = false;
        if (focus != null && Build.VERSION.SDK_INT >= 26) {
            audio.abandonAudioFocusRequest(focus);
            focus = null;
        }
        Runnable done = whenDone;
        whenDone = null;
        if (done != null) {
            done.run();
        }
    }

    /** Ask music to go quiet while this speaks. */
    private void hush() {
        if (focus == null && Build.VERSION.SDK_INT >= 26) {
            focus = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
                    .setAudioAttributes(sound).build();
            audio.requestAudioFocus(focus);
        }
    }
}
