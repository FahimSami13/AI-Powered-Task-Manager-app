package app.mytasks.taskmanager;

import android.app.NotificationManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

/** Runs when an alarm goes off, when the phone starts, and when its clock changes. */
public class ReminderReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        if (WakeService.CHECK.equals(intent.getAction())) {
            WakeService.check(context);
            return;
        }
        if (Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())) {
            WakeService.bringBack(context);
        }
        List<JSONObject> due = Reminders.take(context, System.currentTimeMillis());
        Reminders.schedule(context);
        if (due.isEmpty()) {
            return;
        }
        if (Reminders.maySpeak(context, due)) {
            try {
                Intent speak = new Intent(context, SpeakService.class)
                        .putExtra(SpeakService.ITEMS, new JSONArray(due).toString());
                if (Build.VERSION.SDK_INT >= 26) {
                    context.startForegroundService(speak);
                } else {
                    context.startService(speak);
                }
                return;
            } catch (IllegalStateException e) {
                // Android would not let it speak right now, so at least show it, with a sound
            }
        }
        NotificationManager all = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        for (JSONObject item : due) {
            String text = item.optString("text");
            all.notify(Reminders.id(text), Reminders.notification(context, text, false));
        }
    }
}
