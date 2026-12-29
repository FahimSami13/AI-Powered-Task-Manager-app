package app.mytasks.taskmanager;

import android.content.Context;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;

/** The network that knows "Hey Bolt". The work is done in android/ear/ear.cpp. */
final class Ear implements WakeService.Hearing {
    static {
        System.loadLibrary("onnxruntime");
        System.loadLibrary("bolt");
    }

    private long ear;

    Ear(Context context) throws IOException {
        try (InputStream in = context.getResources().openRawResource(R.raw.bolt)) {
            ByteArrayOutputStream all = new ByteArrayOutputStream();
            byte[] block = new byte[65536];
            for (int n; (n = in.read(block)) > 0; ) {
                all.write(block, 0, n);
            }
            ear = open(all.toByteArray());
        }
    }

    @Override
    public float hear(short[] sound, int count) {
        return hear(ear, sound, count);
    }

    @Override
    public void again() {
        again(ear);
    }

    @Override
    public void close() {
        close(ear);
        ear = 0;
    }

    private static native long open(byte[] model);
    private static native float hear(long ear, short[] sound, int count);
    private static native void again(long ear);
    private static native void close(long ear);
}
