package ar.bracket;

import java.io.IOException;

/** Starts the next exposure only after storage has confirmed the preceding JPEG. */
final class Series {
    interface CameraOps {
        boolean shift(int step) throws Exception;
        void capture(int number) throws Exception;
    }
    private final int count, step;
    private final CameraOps ops;
    private int saved;
    private boolean active = true;

    Series(int count, int step, CameraOps ops) {
        if (count < 2 || count > 30 || step == 0 || step < -128 || step > 127)
            throw new IllegalArgumentException("Serie o paso fuera de rango");
        this.count = count;
        this.step = step;
        this.ops = ops;
    }

    void start() throws Exception { ops.capture(1); }
    void cancel() { active = false; }

    boolean saved(int number) throws Exception {
        if (!active || number != saved + 1) return false;
        saved = number;
        if (saved == count) { cancel(); return true; }
        if (!ops.shift(step)) {
            cancel();
            throw new IOException("Paso rechazado por el objetivo");
        }
        if (active) ops.capture(saved + 1);
        return false;
    }
}
