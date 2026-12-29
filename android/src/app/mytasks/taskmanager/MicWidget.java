package app.mytasks.taskmanager;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.widget.RemoteViews;

/** One microphone on the home screen. A tap opens the small talking panel, not the app. */
public class MicWidget extends AppWidgetProvider {
    /** Asks Android to put it on the home screen. False if the person has to do it by hand. */
    public static boolean add(Context context) {
        AppWidgetManager widgets = AppWidgetManager.getInstance(context);
        return Build.VERSION.SDK_INT >= 26 && widgets.isRequestPinAppWidgetSupported()
                && widgets.requestPinAppWidget(new ComponentName(context, MicWidget.class), null, null);
    }

    @Override
    public void onUpdate(Context context, AppWidgetManager widgets, int[] ids) {
        Intent talk = new Intent(context, MicActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
        RemoteViews view = new RemoteViews(context.getPackageName(), R.layout.mic_widget);
        view.setOnClickPendingIntent(R.id.mic, PendingIntent.getActivity(context, 1, talk,
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        widgets.updateAppWidget(ids, view);
    }
}
