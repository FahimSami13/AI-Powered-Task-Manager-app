package app.mytasks.taskmanager;

import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.os.IBinder;

/** While somebody talks with Bolt, the ear for "Hey Bolt" must leave the microphone alone. */
final class Quiet implements ServiceConnection {
    private final Context context;
    private boolean on;

    Quiet(Context context) {
        this.context = context;
    }

    void hold(boolean want) {
        if (want && !on) {
            on = context.bindService(new Intent(context, WakeService.class), this, 0); // 0: only if it is there
        } else if (!want && on) {
            context.unbindService(this);
            on = false;
        }
    }

    @Override public void onServiceConnected(ComponentName name, IBinder service) { }
    @Override public void onServiceDisconnected(ComponentName name) { }
}
