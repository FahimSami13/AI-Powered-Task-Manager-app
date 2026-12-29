package app.mytasks.taskmanager;

import android.app.NotificationManager;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Shows reminders and says them on the speaker, with the app closed and the screen off. */
public class SpeakService extends Service {
    static final String ITEMS = "items";

    Speech speech;
    private PowerManager.WakeLock awake;
    private int newest;

    @Override
    public void onCreate() {
        super.onCreate();
        speech = new Speech(this, true);
        awake = ((PowerManager) getSystemService(Context.POWER_SERVICE))
                .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "taskmanager:speak");
        awake.setReferenceCounted(false);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        awake.acquire(180_000); // as long as Android allows this service: a morning can have many tasks
        newest = startId;
        stopForeground(STOP_FOREGROUND_DETACH); // keeps the reminder before this one, if that is still being said
        try {
            JSONArray items = new JSONArray(intent.getStringExtra(ITEMS));
            JSONArray parts = new JSONArray();
            for (int i = 0; i < items.length(); i++) {
                JSONObject item = items.getJSONObject(i);
                show(item.getString("text"), i == 0);
                JSONArray more = item.getJSONArray("parts");
                for (int k = 0; k < more.length(); k++) {
                    parts.put(more.get(k));
                }
            }
            speech.say(parts.toString(), () -> finish(startId));
        } catch (JSONException e) { // cannot happen with what ReminderReceiver sends
            show(getString(R.string.reminders), true);
            finish(startId);
        }
        return START_NOT_STICKY;
    }

    private void finish(int startId) {
        if (startId == newest) {
            stopForeground(STOP_FOREGROUND_DETACH); // the reminder stays in the list. After stopSelf Android would remove it
            stopSelf(startId);
        }
    }

    private void show(String text, boolean first) {
        int id = Reminders.id(text);
        if (first && Build.VERSION.SDK_INT >= 34) {
            startForeground(id, Reminders.notification(this, text, true), ServiceInfo.FOREGROUND_SERVICE_TYPE_SHORT_SERVICE);
        } else if (first) {
            startForeground(id, Reminders.notification(this, text, true));
        } else {
            ((NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE))
                    .notify(id, Reminders.notification(this, text, true));
        }
    }

    @Override
    public void onTimeout(int startId) { // Android allows three minutes
        finish(newest);
    }

    @Override
    public void onDestroy() {
        speech.close();
        awake.release();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
