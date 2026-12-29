package app.mytasks.taskmanager;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.util.Log;
import java.io.File;
import java.io.IOException;
import java.text.ParseException;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Wakes the phone at the right moments, also when the app is closed.
 *
 * <p>The app writes every coming reminder, with the words to say, to reminders.json. This sets one
 * alarm at a time, for the next one. Times are written as local clock times, so they stay right when
 * the phone moves to another time zone.
 */
public final class Reminders {
    static final String FILE = "reminders.json";
    static final String ALARM = "app.mytasks.taskmanager.ALARM";
    private static final String SPOKEN = "spoken", SOUND = "sound"; // the two kinds of notification
    private static final long LATE = 2 * 60_000; // after this, "in 1 hour" is no longer true

    private Reminders() {}

    /** Set the alarm for the next reminder. The app calls this after every change. */
    public static void schedule(Context context) {
        long now = System.currentTimeMillis(), next = Long.MAX_VALUE;
        JSONArray items = read(context).optJSONArray("items");
        for (int i = 0; items != null && i < items.length(); i++) {
            long at = time(items.optJSONObject(i), "at");
            if (at > now && at < next) {
                next = at;
            }
        }
        AlarmManager alarms = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
        PendingIntent ring = PendingIntent.getBroadcast(context, 0,
                new Intent(context, ReminderReceiver.class).setAction(ALARM),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        if (next == Long.MAX_VALUE) {
            alarms.cancel(ring);
            return;
        }
        try { // like an alarm clock: the one kind that power saving never delays
            alarms.setAlarmClock(new AlarmManager.AlarmClockInfo(next, openApp(context)), ring);
        } catch (SecurityException e) { // exact alarms were switched off for this app in the phone's settings
            alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, next, ring);
        }
    }

    /** Reminders whose time has come and that were not given yet. Each is returned only once. */
    static List<JSONObject> take(Context context, long now) {
        SharedPreferences kept = context.getSharedPreferences("reminders", Context.MODE_PRIVATE);
        long last = kept.getLong("last", 0);
        JSONObject all = read(context);
        JSONArray items = all.optJSONArray("items");
        List<JSONObject> due = new ArrayList<>();
        for (int i = 0; items != null && i < items.length(); i++) {
            JSONObject item = items.optJSONObject(i);
            long at = time(item, "at");
            if (at <= last || at > now || now >= time(item, "until")) {
                continue;
            }
            try {
                if (now - at > LATE && item.has("late")) { // the phone was off
                    item = item.getJSONObject("late");
                }
                due.add(new JSONObject().put("text", item.getString("text")).put("parts", item.getJSONArray("parts"))
                        .put("speak", all.optBoolean("speak", true)));
            } catch (JSONException e) {
                Log.w("TaskManager", "A reminder could not be read", e);
            }
        }
        kept.edit().putLong("last", now).commit();
        return due;
    }

    /** False when the person chose silence: in Settings, or by putting the phone on silent. */
    static boolean maySpeak(Context context, List<JSONObject> due) {
        return due.get(0).optBoolean("speak") && !Phone.isQuiet(context);
    }

    static Notification notification(Context context, String text, boolean spoken) {
        NotificationManager all = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        Notification.Builder note;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel quiet = new NotificationChannel(SPOKEN, context.getString(R.string.spoken_reminders),
                    NotificationManager.IMPORTANCE_HIGH);
            quiet.setSound(null, null); // the voice is the sound
            quiet.enableVibration(true);
            all.createNotificationChannel(quiet);
            all.createNotificationChannel(new NotificationChannel(SOUND, context.getString(R.string.reminders),
                    NotificationManager.IMPORTANCE_HIGH));
            note = new Notification.Builder(context, spoken ? SPOKEN : SOUND);
        } else {
            note = new Notification.Builder(context).setPriority(Notification.PRIORITY_HIGH)
                    .setDefaults(spoken ? Notification.DEFAULT_VIBRATE : Notification.DEFAULT_ALL);
        }
        if (Build.VERSION.SDK_INT >= 31) { // or Android waits ten seconds, and shows nothing if the speaking is over by then
            note.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
        }
        int cut = text.indexOf('\n'); // all tasks of a morning: a list under its first line
        String list = cut < 0 ? "" : text.substring(cut + 1);
        if (cut >= 0) {
            note.setContentText(list.replace('\n', ' '));
        }
        return note.setSmallIcon(R.drawable.mic).setColor(0xFF0B6872).setContentTitle(cut < 0 ? text : text.substring(0, cut))
                .setStyle(new Notification.BigTextStyle().bigText(list)).setCategory(Notification.CATEGORY_REMINDER)
                .setVisibility(Notification.VISIBILITY_PRIVATE).setShowWhen(true)
                .setContentIntent(openApp(context)).setAutoCancel(true).build();
    }

    static int id(String text) {
        return text.hashCode() | 1; // never 0, which Android does not allow
    }

    static PendingIntent openApp(Context context) {
        Intent open = context.getPackageManager().getLaunchIntentForPackage(context.getPackageName());
        return PendingIntent.getActivity(context, 0, open == null ? new Intent() : open,
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private static JSONObject read(Context context) {
        try {
            return new JSONObject(Files.read(new File(context.getFilesDir(), FILE)));
        } catch (IOException | JSONException e) {
            return new JSONObject(); // the app has not been opened yet
        }
    }

    private static long time(JSONObject item, String name) {
        try {
            return new SimpleDateFormat("yyyy-MM-dd'T'HH:mm", Locale.US).parse(item.optString(name)).getTime();
        } catch (ParseException e) {
            return 0;
        }
    }
}
