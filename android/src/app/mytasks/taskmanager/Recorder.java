package app.mytasks.taskmanager;

import android.annotation.SuppressLint;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import java.io.BufferedOutputStream;
import java.io.DataOutputStream;
import java.io.FileOutputStream;

/**
 * Records until the person stops talking, into a file of plain sound (16 kHz, 16 bit, one channel).
 * Whoever started it looks at the fields now and then; the app does this from Python.
 */
public class Recorder implements Runnable {
    public static final int RATE = 16000;

    public volatile float level;
    public volatile boolean heard;
    public volatile boolean finished;
    public volatile String problem;
    private volatile boolean stop;
    private final String file;
    private final int patience;

    /** patience: how many milliseconds it may be quiet after some words. */
    public Recorder(String file, int patience) {
        this.file = file;
        this.patience = patience;
    }

    public void start() {
        new Thread(this, "recorder").start();
    }

    /** Stop now and keep what was heard so far. */
    public void finish() {
        stop = true;
    }

    @SuppressLint("MissingPermission") // asked for before this is started
    @Override
    public void run() {
        AudioRecord mic = null;
        try (DataOutputStream out = new DataOutputStream(new BufferedOutputStream(new FileOutputStream(file)))) {
            int smallest = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
            mic = new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT, Math.max(smallest, RATE / 2));
            if (mic.getState() != AudioRecord.STATE_INITIALIZED) {
                throw new IllegalStateException("The microphone is busy or switched off.");
            }
            mic.startRecording();
            EndOfSpeech end = new EndOfSpeech(RATE, 0.1, patience / 1000.0);
            short[] block = new short[RATE / 20];
            while (!stop) {
                int count = mic.read(block, 0, block.length);
                if (count <= 0) {
                    throw new IllegalStateException("The microphone stopped.");
                }
                for (int i = 0; i < count; i++) {
                    out.writeShort(Short.reverseBytes(block[i])); // low byte first, as sound files have it
                }
                boolean done = end.feed(block, count);
                level = end.level;
                heard = end.heard;
                if (done) {
                    break;
                }
            }
        } catch (Exception e) {
            problem = e.getMessage() == null ? e.toString() : e.getMessage();
        } finally {
            if (mic != null) {
                mic.release();
            }
            finished = true;
        }
    }
}
