package app.mytasks.taskmanager;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/**
 * Decides when the person has finished talking, by comparing loudness with the room's own noise.
 * The same rules as EndOfSpeech in taskmanager/voice/listener.py.
 */
final class EndOfSpeech {
    static final int PAUSE = 3; // seconds
    private static final double GIVE_UP = 15.0, LONGEST = 60.0, LITTLE = 0.25, AFTER_LITTLE = 5.0;
    private static final int LATELY = 60;

    boolean heard;
    float level; // 0 to 1, for drawing
    private final int rate;
    private final double atLeast; // how much must be loud, without a pause, to be speech
    private final double pause; // so long it may be quiet after some words
    private final double[] lately = new double[LATELY]; // how loud it was; the quietest moment is the room itself
    private int fed;
    private double time, silent, loud;

    EndOfSpeech(int rate) {
        this(rate, 0.1, PAUSE);
    }

    EndOfSpeech(int rate, double atLeast, double pause) {
        this.atLeast = atLeast;
        this.pause = pause;
        this.rate = rate;
    }

    /** A bit of sound from before, only to know how loud the room itself is. */
    void getUsedTo(short[] sound, int count) {
        lately[fed++ % LATELY] = loudness(sound, count);
    }

    /** The same sound (16 bit, 16000 a second) with its long pauses made short. */
    static byte[] withoutPauses(byte[] sound) {
        int size = 1600, blocks = sound.length / size; // 0.05 s
        double[] loud = new double[blocks];
        double room = 0.04;
        for (int i = 0; i < blocks; i++) {
            short[] block = new short[size / 2];
            ByteBuffer.wrap(sound, i * size, size).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer().get(block);
            loud[i] = loudness(block, block.length);
            room = Math.min(room, loud[i]);
        }
        ByteArrayOutputStream all = new ByteArrayOutputStream();
        for (int i = 0, quiet = 0; i < blocks; i++) {
            quiet = loud[i] > Math.max(0.002, room * 1.5) ? 0 : quiet + 1;
            boolean soon = false; // the first sound of a word is often soft
            for (int k = i + 1; k < Math.min(blocks, i + 4); k++) {
                soon |= loud[k] > Math.max(0.002, room * 1.5);
            }
            if (quiet <= 5 || soon) {
                all.write(sound, i * size, size);
            }
        }
        all.write(sound, blocks * size, sound.length - blocks * size);
        return all.toByteArray();
    }

    private static double loudness(short[] sound, int count) {
        double sum = 0;
        for (int i = 0; i < count; i++) {
            double x = sound[i] / 32768.0;
            sum += x * x;
        }
        return count > 0 ? Math.sqrt(sum / count) : 0;
    }

    /** Add a bit of sound. Returns true when it is time to stop recording. */
    boolean feed(short[] sound, int count) {
        double seconds = (double) count / rate, loudness = loudness(sound, count);
        time += seconds;
        lately[fed++ % LATELY] = loudness;
        double room = fed > 3 ? 0.04 : 0.02;
        for (int i = 0; i < Math.min(fed, LATELY); i++) {
            room = Math.min(room, lately[i]);
        }
        level = (float) Math.min(1, loudness / 0.15);
        if (loudness > Math.max(0.004, room * 2)) {
            loud += seconds;
            silent = 0;
            heard = heard || loud >= atLeast - 1e-9;
        } else {
            silent += seconds;
            if (!heard) {
                loud = 0;
            }
        }
        // A little sound may only have been the click of the tap, and nobody has begun yet
        double enough = loud < LITTLE - 1e-9 ? Math.max(pause, AFTER_LITTLE) : pause;
        return time >= LONGEST || (heard ? silent >= enough : time >= GIVE_UP);
    }
}
