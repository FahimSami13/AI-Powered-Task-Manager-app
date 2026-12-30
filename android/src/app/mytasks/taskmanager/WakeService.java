package app.mytasks.taskmanager;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.ActivityManager;
import android.app.AlarmManager;
import android.app.KeyguardManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioRecord;
import android.media.AudioRecordingConfiguration;
import android.media.MediaRecorder;
import android.os.Binder;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import java.io.BufferedOutputStream;
import java.io.DataOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.List;
import org.json.JSONObject;

/**
 * Listens for "Hey Bolt" while the app is closed, all in the phone: the sound is looked at and forgotten.
 *
 * <p>When it hears its name, it opens the small panel (MicActivity) if Android allows that, and otherwise talks with
 * the voice alone. It goes on recording what follows the name, so "Hey Bolt, what are my tasks?" works in one breath.
 *
 * <p>It is a process of its own, so that it needs little memory, and lives on when the app is closed.
 */
public class WakeService extends Service implements Talk.Face {
    /** How it hears its name. */
    interface Hearing {
        /** The next bit of sound. How sure it is, 0 to 1, or less than 0 if it needs more. */
        float hear(short[] sound, int count);
        void again();
        void close();
    }

    interface Maker {
        Hearing make() throws IOException;
    }

    static Maker ear; // for the tests, which have no network

    static final String CHECK = "app.mytasks.taskmanager.CHECK_BOLT";
    private static final String CHANNEL = "bolt";
    private static final int NOTE = 7, TAP_NOTE = 8;
    private static final int RATE = Recorder.RATE, BLOCK = RATE / 20;
    private static final float SURE = 0.5f;
    private static final double WORDS = 0.25; // seconds
    private static final int BEFORE = 30, FOLLOWS_WITHIN = 50; // blocks of 0.05 s: kept from before, and to wait for words
    private static final int PANEL_WITHIN = 3000, BUSY_AFTER = 10_000; // milliseconds
    private static final int HOTWORD = 1999; // the "Hey Google" of the phone, which never needs the microphone for itself

    private final Handler main = new Handler(Looper.getMainLooper());
    private final Object change = new Object();
    private JSONObject setup;
    private volatile boolean stop, held, others, talking;
    private volatile int session;
    private Talk talk;
    private PowerManager.WakeLock awake;
    private AudioManager audio;
    private AudioManager.AudioRecordingCallback watch;
    private CharSequence note;

    // ------------------------------------------------ starting and stopping

    /** Start or stop it as the person has chosen. Call it while the app can be seen: Android allows it only then.
     * True if it listens now. */
    public static boolean follow(Context context) {
        Intent it = new Intent(context, WakeService.class);
        if (!isWanted(context)) {
            context.stopService(it);
            return false;
        }
        try {
            if (Build.VERSION.SDK_INT >= 26) {
                context.startForegroundService(it);
            } else {
                context.startService(it);
            }
            ((NotificationManager) context.getSystemService(NOTIFICATION_SERVICE)).cancel(TAP_NOTE);
            return true;
        } catch (RuntimeException e) { // the app is not in front any more
            e.printStackTrace();
            return false;
        }
    }

    private static boolean isWanted(Context context) {
        JSONObject setup = Talk.setup(context);
        return setup != null && setup.optBoolean("wake") && setup.optBoolean("ready")
                && context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
    }

    /** The phone has started, or Android has stopped the ear. From Android 11 on, only the person can bring it back. */
    static void bringBack(Context context) {
        if (!isWanted(context)) {
            return;
        }
        if (Build.VERSION.SDK_INT < 30) {
            follow(context);
            return;
        }
        Intent tap = new Intent(context, MicActivity.class).putExtra(MicActivity.WAKE, true).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        ((NotificationManager) context.getSystemService(NOTIFICATION_SERVICE))
                .notify(TAP_NOTE, notification(context, Talk.setup(context).optString("wake_off"), tap, false));
    }

    /** Every half hour or so: some phones stop everything that runs for long, and tell nobody. */
    static void check(Context context) {
        if (isWanted(context) && !isRunning(context)) {
            bringBack(context);
        }
    }

    private static boolean isRunning(Context context) {
        for (ActivityManager.RunningServiceInfo one : ((ActivityManager) context.getSystemService(ACTIVITY_SERVICE)).getRunningServices(100)) {
            if (one.service.getClassName().equals(WakeService.class.getName())) { // Android shows an app only its own
                return true;
            }
        }
        return false;
    }

    private static void checkLater(Context context) {
        Intent it = new Intent(context, ReminderReceiver.class).setAction(CHECK);
        ((AlarmManager) context.getSystemService(ALARM_SERVICE)).setInexactRepeating(AlarmManager.ELAPSED_REALTIME,
                SystemClock.elapsedRealtime() + AlarmManager.INTERVAL_HALF_HOUR, AlarmManager.INTERVAL_HALF_HOUR,
                PendingIntent.getBroadcast(context, 0, it, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
    }

    @Override
    public void onCreate() {
        super.onCreate();
        audio = (AudioManager) getSystemService(AUDIO_SERVICE);
        awake = ((PowerManager) getSystemService(POWER_SERVICE)).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "taskmanager:bolt");
        awake.setReferenceCounted(false);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int id) {
        setup = Talk.setup(this);
        if (intent == null && Build.VERSION.SDK_INT >= 30 || !toFront()) { // Android has started it again by itself, but would give it no sound
            bringBack(this);
            stopSelf();
            return START_NOT_STICKY;
        }
        if (setup == null) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (watch == null) {
            watch = new AudioManager.AudioRecordingCallback() {
                @Override public void onRecordingConfigChanged(List<AudioRecordingConfiguration> all) {
                    look(all);
                }
            };
            audio.registerAudioRecordingCallback(watch, main);
            new Thread(this::listen, "bolt").start();
            checkLater(this);
        }
        return START_STICKY;
    }

    private boolean toFront() {
        Notification now = notification(this, text(), new Intent(this, MicActivity.class), true);
        try {
            if (Build.VERSION.SDK_INT >= 30) {
                startForeground(NOTE, now, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE);
            } else {
                startForeground(NOTE, now);
            }
            return true;
        } catch (RuntimeException e) { // the app is not in front any more
            e.printStackTrace();
            return false;
        }
    }

    @Override
    public void onDestroy() {
        stop = true;
        wakeUp();
        if (watch != null) {
            audio.unregisterAudioRecordingCallback(watch);
        }
        if (talk != null) {
            talk.close();
        }
        main.removeCallbacksAndMessages(null);
        super.onDestroy();
    }

    // Whoever talks with the person holds on to this, and then it is quiet.

    @Override
    public IBinder onBind(Intent intent) {
        hold(true);
        return new Binder();
    }

    @Override
    public void onRebind(Intent intent) {
        hold(true);
    }

    @Override
    public boolean onUnbind(Intent intent) {
        hold(false);
        return true; // so that onRebind is called the next time
    }

    private void hold(boolean now) {
        held = now;
        if (now && talk == null) { // the panel is there
            talking = false;
        }
        wakeUp();
    }

    private void wakeUp() {
        synchronized (change) {
            change.notifyAll();
        }
    }

    // ------------------------------------------------ what it shows

    private String text() {
        return note != null ? note.toString() : setup == null ? "" : setup.optString(others ? "wake_busy" : "wake_on");
    }

    private void tell() {
        if (!stop) {
            ((NotificationManager) getSystemService(NOTIFICATION_SERVICE)).notify(NOTE, notification(this, text(), new Intent(this, MicActivity.class), true));
        }
    }

    private static Notification notification(Context context, String text, Intent tap, boolean stays) {
        Notification.Builder note;
        if (Build.VERSION.SDK_INT >= 26) {
            ((NotificationManager) context.getSystemService(NOTIFICATION_SERVICE)).createNotificationChannel(
                    new NotificationChannel(CHANNEL, context.getString(R.string.hey_bolt), NotificationManager.IMPORTANCE_LOW));
            note = new Notification.Builder(context, CHANNEL);
        } else {
            note = new Notification.Builder(context).setPriority(Notification.PRIORITY_LOW);
        }
        return note.setSmallIcon(R.drawable.mic).setContentTitle(context.getString(R.string.bolt)).setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text)).setOngoing(stays).setAutoCancel(!stays).setShowWhen(false)
                .setContentIntent(PendingIntent.getActivity(context, stays ? 0 : 1, tap, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT))
                .build();
    }

    // ------------------------------------------------ the microphone

    /** Does another app use the microphone? Then this lets go of it. */
    private void look(List<AudioRecordingConfiguration> all) {
        boolean more = false;
        for (AudioRecordingConfiguration one : all) {
            more |= one.getClientAudioSessionId() != session && one.getClientAudioSource() != HOTWORD;
        }
        others(more);
    }

    void others(boolean now) {
        if (now == others) {
            return;
        }
        others = now;
        main.removeCallbacks(tell);
        main.postDelayed(tell, now ? BUSY_AFTER : 0);
        wakeUp();
    }

    private final Runnable tell = this::tell;

    private boolean isQuiet() {
        return isTaken() || isUnwanted();
    }

    private boolean isTaken() {
        return held || others || talking;
    }

    /** During a phone call, or on a locked phone. This asks Android, which costs more than listening to silence: do it seldom. */
    private boolean isUnwanted() {
        return audio.getMode() != AudioManager.MODE_NORMAL
                || !setup.optBoolean("wake_locked", true) && ((KeyguardManager) getSystemService(KEYGUARD_SERVICE)).isKeyguardLocked();
    }

    @SuppressLint({"MissingPermission", "WakelockTimeout"}) // asked for in follow(). It listens for as long as the person wants
    private void listen() {
        Hearing hearing;
        try {
            hearing = ear != null ? ear.make() : new Ear(this);
        } catch (IOException | RuntimeException | LinkageError e) { // this phone cannot
            e.printStackTrace();
            main.post(this::stopSelf);
            return;
        }
        while (!stop) {
            if (isQuiet()) {
                rest(1000);
                continue;
            }
            AudioRecord mic = null;
            try {
                int smallest = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
                mic = new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, AudioFormat.CHANNEL_IN_MONO,
                        AudioFormat.ENCODING_PCM_16BIT, Math.max(smallest, RATE * 4)); // two seconds, as it may have to wait for its turn
                session = mic.getAudioSessionId();
                mic.startRecording();
                awake.acquire();
                hearing.again();
                listen(mic, hearing);
            } catch (IOException | RuntimeException e) { // it is busy, or somebody has switched it off
                e.printStackTrace();
                rest(3000);
            } finally {
                if (mic != null) {
                    mic.release();
                }
                awake.release();
            }
        }
        hearing.close();
    }

    private void rest(int milliseconds) {
        synchronized (change) {
            if (!stop) {
                try {
                    change.wait(milliseconds);
                } catch (InterruptedException e) {
                    stop = true;
                }
            }
        }
    }

    private static int read(AudioRecord mic, short[] block) {
        int count = mic.read(block, 0, block.length);
        if (count <= 0) {
            throw new IllegalStateException("The microphone stopped: " + count);
        }
        return count;
    }

    /** Until somebody calls, or it has to be quiet. */
    private void listen(AudioRecord mic, Hearing hearing) throws IOException {
        short[][] before = new short[BEFORE][BLOCK];
        int[] counts = new int[BEFORE];
        for (int at = 0; !stop; at = (at + 1) % BEFORE) {
            counts[at] = read(mic, before[at]);
            if (hearing.hear(before[at], counts[at]) >= SURE) {
                called(mic, before, counts, at + 1);
                return;
            }
            if (isTaken() || at == 0 && isUnwanted()) { // the second one every 1.5 s
                return;
            }
        }
    }

    /** Somebody has said its name. Let the answer begin, and meanwhile keep what is said after it. */
    private void called(AudioRecord mic, short[][] before, int[] counts, int oldest) throws IOException {
        String call = String.valueOf(System.currentTimeMillis());
        File folder = Talk.folder(this);
        Files.write(new File(folder, call + ".call"), "");
        String what = "nothing";
        try (DataOutputStream out = new DataOutputStream(new BufferedOutputStream(new FileOutputStream(new File(folder, call + ".part"))))) {
            talking = true;
            main.post(() -> answer(call));
            for (int i = 0; i < BEFORE; i++) { // the name too: words are understood better with their beginning
                write(out, before[(oldest + i) % BEFORE], counts[(oldest + i) % BEFORE]);
            }
            EndOfSpeech end = new EndOfSpeech(RATE, WORDS, Talk.patience(setup)); // not only the last sound of the name
            for (int i = 0; i < BEFORE; i++) { // how quiet it is in this room
                end.getUsedTo(before[i], counts[i]);
            }
            short[] block = new short[BLOCK];
            for (int blocks = 0; !stop && (end.heard || blocks < FOLLOWS_WITHIN); blocks++) {
                int count = read(mic, block);
                write(out, block, count);
                if (end.feed(block, count)) {
                    break;
                }
            }
            what = end.heard ? "words" : "nothing";
        } finally {
            Files.write(new File(folder, call + ".done"), what);
        }
    }

    private static void write(DataOutputStream out, short[] block, int count) throws IOException {
        for (int i = 0; i < count; i++) {
            out.writeShort(Short.reverseBytes(block[i])); // low byte first, as sound files have it
        }
    }

    // ------------------------------------------------ answering

    private void answer(String call) {
        if (Phone.mayOpen(this)) {
            startActivity(new Intent(this, MicActivity.class).putExtra(MicActivity.CALLED, call).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            main.postDelayed(() -> answerAlone(call), PANEL_WITHIN); // some phones say yes and then show nothing
        } else {
            answerAlone(call);
        }
    }

    /** Without a panel, only with the voice. */
    private void answerAlone(String call) {
        if (Talk.take(this, call)) {
            talk = new Talk(this, setup, this);
            talk.begin(call);
        }
    }

    @Override
    public void words(CharSequence text) {
        note = text;
        tell();
    }

    @Override
    public void over() {
        talk.close();
        talk = null;
        talking = false;
        wakeUp();
        main.postDelayed(() -> { // the answer can be read for a while
            if (talk == null) {
                note = null;
                tell();
            }
        }, 60_000);
    }

    @Override
    public boolean canOpen() {
        return false;
    }

    @Override public void said(CharSequence text) { }
    @Override public void level(float loud) { }
    @Override public void awake(boolean on) { }
    @Override public void choices(List<String> all) { }
    @Override public void languages(JSONObject names, String now) { }
    @Override public void offerApp() { }
    @Override public void offerEars() { }
    @Override public void open(String screen, String file) { }

    /** Is the app itself on the screen? Its process is then in front, and this one is not the one that is meant. */
    static boolean isAppOnScreen(Context context) {
        List<ActivityManager.RunningAppProcessInfo> all = ((ActivityManager) context.getSystemService(ACTIVITY_SERVICE)).getRunningAppProcesses();
        if (all != null) {
            for (ActivityManager.RunningAppProcessInfo one : all) {
                if (one.processName.equals(context.getPackageName()) && one.importance == ActivityManager.RunningAppProcessInfo.IMPORTANCE_FOREGROUND) {
                    return true;
                }
            }
        }
        return false;
    }
}
