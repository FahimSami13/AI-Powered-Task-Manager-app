package app.mytasks.taskmanager;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.File;
import java.util.List;
import org.json.JSONObject;

/**
 * The small panel for talking with Bolt over the home screen or any other app. The microphone widget opens it, and
 * "Hey Bolt" does. What happens in it is in Talk.
 */
public class MicActivity extends Activity implements Talk.Face {
    /** The name of the files with what follows the name, after "Hey Bolt". */
    static final String CALLED = "called";
    /** Only bring the ear for "Hey Bolt" back. */
    static final String WAKE = "wake";
    private static final int STAY = 2500; // milliseconds

    private JSONObject setup;
    Talk talk;

    private TextView words, said;
    private ImageView mic;
    private LinearLayout choices, languages;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        setup = Talk.setup(this);
        if (setup == null) {
            openApp(new File(getFilesDir(), "widget.json").isFile() ? "talk" : null, null);
            return;
        }
        draw();
        if (getIntent().getBooleanExtra(WAKE, false)) {
            boolean back = WakeService.follow(this);
            words(setup.optString(back ? "wake_back" : "trouble"));
            mic.postDelayed(this::finish, STAY);
            return;
        }
        String call = getIntent().getStringExtra(CALLED);
        if (call != null) {
            answer(call);
            return;
        }
        talk = new Talk(this, setup, this);
        if (!setup.optBoolean("ready")) {
            words(setup.optString("not_ready"));
            offerApp();
        } else if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {Manifest.permission.RECORD_AUDIO}, 1);
        } else {
            begin();
        }
    }

    private void begin() {
        WakeService.follow(this); // Android may have stopped it, and now it can start again
        talk.begin();
    }

    /** Somebody has said "Hey Bolt". */
    private void answer(String call) {
        if (!Talk.take(this, call)) { // it took too long to get here, and the service answers with its voice
            if (talk == null) {
                finish();
            }
            return;
        }
        if (Build.VERSION.SDK_INT >= 27) {
            setShowWhenLocked(true);
            setTurnScreenOn(true);
        } else {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED | WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON);
        }
        if (talk != null) {
            talk.close();
        }
        said("");
        choices.removeAllViews();
        talk = new Talk(this, setup, this);
        talk.begin(call);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        String call = intent.getStringExtra(CALLED);
        if (call != null && setup != null) {
            answer(call);
        }
    }

    @Override
    public void onRequestPermissionsResult(int request, String[] names, int[] results) {
        if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) {
            begin();
        } else {
            words(setup.optString("no_microphone"));
        }
    }

    @Override
    protected void onStop() {
        super.onStop();
        if (!isFinishing() && talk != null && talk.hasBegun()) { // another app came in front. Asking for the microphone does not count.
            finish();
        }
    }

    @Override
    protected void onDestroy() {
        if (talk != null) {
            talk.close();
        }
        super.onDestroy();
    }

    // ------------------------------------------------ what there is to see

    @Override
    public void words(CharSequence text) {
        words.setText(text);
    }

    @Override
    public void said(CharSequence text) {
        said.setText(text);
    }

    @Override
    public void awake(boolean on) {
        if (on) {
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        } else {
            getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        }
    }

    @Override
    public void level(float loud) {
        mic.setScaleX(1 + loud * .3f);
        mic.setScaleY(1 + loud * .3f);
    }

    @Override
    public void choices(List<String> all) {
        choices.removeAllViews();
        for (String one : all) {
            addButton(choices, one, true, v -> talk.send(one));
        }
    }

    @Override
    public void languages(JSONObject names, String now) {
        languages.removeAllViews();
        for (String one : new String[] {"en", "bn"}) {
            if (names != null) {
                addButton(languages, names.optString(one), one.equals(now), v -> talk.listenFor(one, null));
            }
        }
    }

    @Override
    public void offerApp() {
        choices.removeAllViews();
        addButton(choices, setup.optString("open"), true, v -> open("talk", null));
    }

    @Override
    public void offerEars() {
        choices.removeAllViews();
        addButton(choices, setup.optString("get_ears"), true, v -> open("ears", null));
    }

    @Override
    public boolean canOpen() {
        return true; // Android allows that while this can be seen
    }

    @Override
    public void open(String screen, String file) {
        openApp(screen, file);
    }

    @Override
    public void over() {
        finish();
    }

    /** file: what was heard, for the app to answer. */
    private void openApp(String screen, String file) {
        Intent open = getPackageManager().getLaunchIntentForPackage(getPackageName());
        if (open != null) {
            startActivity(open.putExtra("screen", screen).putExtra("file", file));
        }
        finish();
    }

    // ------------------------------------------------ how it looks

    private void draw() {
        FrameLayout screen = new FrameLayout(this);
        screen.setBackgroundColor(0x66000000);
        screen.setOnClickListener(v -> finish());

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(Gravity.CENTER_HORIZONTAL);
        card.setPadding(px(22), px(24), px(22), px(26));
        card.setBackground(round(color("card"), 26));
        card.setClipToPadding(false); // the microphone grows a little with the voice
        card.setClipChildren(false);
        card.setClickable(true); // so a tap on it does not close the panel

        mic = new ImageView(this);
        mic.setId(R.id.mic);
        mic.setImageResource(R.drawable.mic);
        mic.setImageTintList(ColorStateList.valueOf(0xFF2B2100));
        mic.setBackgroundResource(R.drawable.mic_back);
        mic.setPadding(px(20), px(20), px(20), px(20));
        mic.setContentDescription(getString(R.string.add_by_voice));
        mic.setOnClickListener(v -> {
            if (talk != null && setup.optBoolean("ready")) {
                talk.tap();
            }
        });
        card.addView(mic, new LinearLayout.LayoutParams(px(84), px(84)));

        said = new TextView(this);
        said.setId(android.R.id.text1);
        said.setTextSize(16);
        said.setTextColor(color("ink"));
        said.setAlpha(.7f);
        said.setGravity(Gravity.CENTER);
        said.setMaxLines(4);
        said.setPadding(0, px(14), 0, 0);
        card.addView(said);

        words = new TextView(this);
        words.setId(android.R.id.message);
        words.setTextSize(18);
        words.setTypeface(Typeface.DEFAULT_BOLD);
        words.setTextColor(color("ink"));
        words.setGravity(Gravity.CENTER);
        words.setMaxLines(9);
        words.setPadding(0, px(8), 0, px(4));
        card.addView(words);

        choices = new LinearLayout(this);
        choices.setGravity(Gravity.CENTER_HORIZONTAL);
        card.addView(choices);
        languages = new LinearLayout(this);
        languages.setGravity(Gravity.CENTER_HORIZONTAL);
        card.addView(languages);

        FrameLayout.LayoutParams low = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM);
        low.setMargins(px(14), px(14), px(14), px(28));
        screen.addView(card, low);
        setContentView(screen);
    }

    private void addButton(LinearLayout row, String text, boolean strong, View.OnClickListener onTap) {
        Button button = new Button(this);
        button.setText(text);
        button.setAllCaps(false);
        button.setTextSize(16);
        button.setTextColor(color(strong ? "on_action" : "ink"));
        button.setBackground(round(strong ? color("action") : color("ink") & 0x14FFFFFF, 22));
        button.setPadding(px(18), 0, px(18), 0);
        button.setOnClickListener(onTap);
        LinearLayout.LayoutParams space = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, px(48));
        space.setMargins(px(5), px(12), px(5), 0);
        row.addView(button, space);
    }

    private GradientDrawable round(int color, int corner) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(px(corner));
        return shape;
    }

    private int color(String name) {
        return Color.parseColor(setup.optString(name, "#FF0B6872"));
    }

    private int px(int dp) {
        return Math.round(dp * getResources().getDisplayMetrics().density);
    }
}
