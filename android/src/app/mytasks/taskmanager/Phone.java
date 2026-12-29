package app.mytasks.taskmanager;

import android.Manifest;
import android.annotation.SuppressLint;
import android.content.ActivityNotFoundException;
import android.content.ContentUris;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.database.Cursor;
import android.media.AudioManager;
import android.net.ConnectivityManager;
import android.net.Uri;
import android.os.Build;
import android.os.PowerManager;
import android.provider.CalendarContract.Calendars;
import android.provider.CalendarContract.Events;
import android.provider.CalendarContract.Instances;
import android.provider.ContactsContract.CommonDataKinds;
import android.provider.Settings;
import java.util.Locale;
import java.util.TimeZone;
import org.json.JSONArray;
import org.json.JSONException;

/** What the assistant can do with the phone. Called from taskmanager/phone.py. Lists come back as JSON. */
public final class Phone {
    private Phone() {}

    /** [[name, number], ...] for people whose name contains these words. */
    public static String contacts(Context context, String name) {
        JSONArray found = new JSONArray();
        Uri search = Uri.withAppendedPath(CommonDataKinds.Phone.CONTENT_FILTER_URI, Uri.encode(name));
        String[] want = {CommonDataKinds.Phone.DISPLAY_NAME, CommonDataKinds.Phone.NUMBER};
        try (Cursor row = context.getContentResolver().query(search, want, null, null, null)) {
            while (row != null && row.moveToNext() && found.length() < 10) {
                found.put(new JSONArray().put(row.getString(0)).put(row.getString(1)));
            }
        }
        return found.toString();
    }

    /** Calls straight away if that is allowed. If not, opens the dialler with the number in it. */
    public static void call(Context context, String number) {
        boolean allowed = context.checkSelfPermission(Manifest.permission.CALL_PHONE) == PackageManager.PERMISSION_GRANTED;
        open(context, new Intent(allowed ? Intent.ACTION_CALL : Intent.ACTION_DIAL, Uri.fromParts("tel", number, null)));
    }

    /** Opens the message, written and ready. The person presses send. */
    public static boolean message(Context context, String number, String text, String app) {
        if ("whatsapp".equals(app)) { // the number needs its country code and nothing but digits
            return open(context, new Intent(Intent.ACTION_VIEW, Uri.parse(
                    "https://wa.me/" + number.replaceAll("\\D", "") + "?text=" + Uri.encode(text))));
        }
        return open(context, new Intent(Intent.ACTION_SENDTO, Uri.fromParts("smsto", number, null)).putExtra("sms_body", text));
    }

    /** [[title, start, end, all day], ...] from every calendar on the phone, Google Calendar included. */
    public static String events(Context context, long from, long to) throws JSONException {
        JSONArray found = new JSONArray();
        Uri.Builder range = Instances.CONTENT_URI.buildUpon();
        ContentUris.appendId(range, from);
        ContentUris.appendId(range, to);
        String[] want = {Instances.TITLE, Instances.BEGIN, Instances.END, Instances.ALL_DAY};
        try (Cursor row = context.getContentResolver().query(range.build(), want, Instances.VISIBLE + " = 1", null,
                Instances.BEGIN)) {
            while (row != null && row.moveToNext()) {
                found.put(new JSONArray().put(row.isNull(0) ? "" : row.getString(0)).put(row.getLong(1))
                        .put(row.getLong(2)).put(row.getInt(3) == 1));
            }
        }
        return found.toString();
    }

    /** Adds an event to the person's main calendar. False if the phone has no calendar to write in. */
    public static boolean addEvent(Context context, String title, long start, long end) {
        String mine = Calendars.VISIBLE + " = 1 AND " + Calendars.CALENDAR_ACCESS_LEVEL + " >= " + Calendars.CAL_ACCESS_CONTRIBUTOR;
        long calendar;
        try (Cursor row = context.getContentResolver().query(Calendars.CONTENT_URI, new String[] {Calendars._ID}, mine,
                null, Calendars.IS_PRIMARY + " DESC, " + Calendars.CALENDAR_ACCESS_LEVEL + " DESC, " + Calendars._ID)) {
            if (row == null || !row.moveToFirst()) {
                return false;
            }
            calendar = row.getLong(0);
        }
        ContentValues event = new ContentValues();
        event.put(Events.CALENDAR_ID, calendar);
        event.put(Events.TITLE, title);
        event.put(Events.DTSTART, start);
        event.put(Events.DTEND, end);
        event.put(Events.EVENT_TIMEZONE, TimeZone.getDefault().getID());
        return context.getContentResolver().insert(Events.CONTENT_URI, event) != null;
    }

    /** Opens the app whose name fits best, and returns that name. Null if there is none. */
    public static String openApp(Context context, String name) {
        PackageManager apps = context.getPackageManager();
        Intent launcher = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        String wanted = plain(name), best = null;
        ResolveInfo chosen = null;
        for (ResolveInfo app : apps.queryIntentActivities(launcher, 0)) {
            String label = app.loadLabel(apps).toString(), short_ = plain(label);
            if (short_.isEmpty() || wanted.isEmpty() || !(short_.contains(wanted) || wanted.contains(short_))) {
                continue;
            }
            if (best == null || Math.abs(short_.length() - wanted.length()) < Math.abs(plain(best).length() - wanted.length())) {
                best = label;
                chosen = app;
            }
        }
        if (chosen == null) {
            return null;
        }
        Intent open = launcher.setClassName(chosen.activityInfo.packageName, chosen.activityInfo.name);
        return open(context, open) ? best : null;
    }

    /** Opens a page. Google Maps and other apps take over the pages that belong to them. */
    public static boolean web(Context context, String page) {
        return open(context, new Intent(Intent.ACTION_VIEW, Uri.parse(page)));
    }

    /** Can the app open anything now? Android allows that only while the app can be seen, or with "Display over other apps". */
    public static boolean mayOpen(Context context) {
        return Build.VERSION.SDK_INT < 29 || Settings.canDrawOverlays(context) || WakeService.isAppOnScreen(context);
    }

    /** Has the person allowed "Display over other apps"? */
    public static boolean mayShow(Context context) {
        return Settings.canDrawOverlays(context);
    }

    public static void allowShow(Context context) {
        Uri mine = Uri.fromParts("package", context.getPackageName(), null);
        if (!open(context, new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, mine))) {
            details(context);
        }
    }

    /** May the app go on when the phone saves its battery? */
    public static boolean staysAwake(Context context) {
        return ((PowerManager) context.getSystemService(Context.POWER_SERVICE)).isIgnoringBatteryOptimizations(context.getPackageName());
    }

    @SuppressLint("BatteryLife") // the person has asked for an app that listens all the time
    public static void allowAwake(Context context) {
        Uri mine = Uri.fromParts("package", context.getPackageName(), null);
        if (!open(context, new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, mine))
                && !open(context, new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))) {
            details(context);
        }
    }

    /** Some makers stop every app that is not on a list of their own. Open that list, or else the page of this app in the phone's settings. */
    public static void allowStart(Context context) {
        String[][] lists = {
            {"com.transsion.phonemaster", "com.cyin.himgr.autostart.AutoStartActivity"}, // Infinix, Tecno, itel
            {"com.miui.securitycenter", "com.miui.permcenter.autostart.AutoStartManagementActivity"}, // Xiaomi
            {"com.coloros.safecenter", "com.coloros.safecenter.permission.startup.StartupAppListActivity"}, // Oppo, realme
            {"com.vivo.permissionmanager", "com.vivo.permissionmanager.activity.BgStartUpManagerActivity"}};
        for (String[] one : lists) {
            if (open(context, new Intent().setClassName(one[0], one[1]))) {
                return;
            }
        }
        details(context);
    }

    private static void details(Context context) {
        open(context, new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", context.getPackageName(), null)));
    }

    /** Is there internet that is not paid by the megabyte, such as Wi-Fi? */
    public static boolean isFree(Context context) {
        return Ears.online(context) && !context.getSystemService(ConnectivityManager.class).isActiveNetworkMetered();
    }

    /** True when the person put the phone on silent or vibrate. */
    public static boolean isQuiet(Context context) {
        AudioManager audio = (AudioManager) context.getSystemService(Context.AUDIO_SERVICE);
        return audio.getRingerMode() != AudioManager.RINGER_MODE_NORMAL;
    }

    private static String plain(String text) {
        return text.toLowerCase(Locale.ROOT).replaceAll("[\\s\\p{Punct}]", "");
    }

    private static boolean open(Context context, Intent intent) {
        try {
            context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            return true;
        } catch (ActivityNotFoundException | SecurityException e) { // it is not there, or not for other apps
            return false;
        }
    }
}
