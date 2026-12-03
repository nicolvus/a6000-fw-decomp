package ar.bracket;

import android.app.Activity;
import android.hardware.Camera;
import android.os.*;
import android.util.Log;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.util.UUID;

/** A shot is complete only after the JPEG callback and publication on the card. */
public final class BracketActivity extends Activity implements SurfaceHolder.Callback {
    private final Handler ui = new Handler();
    private Handler cameraThread;
    private HandlerThread worker;
    private TextView label;
    private SurfaceHolder surface;
    private boolean resumed;
    private volatile int generation;
    private boolean ready, busy;
    private int count = 3, stepIndex = 2;
    private static final int[] STEPS = {-16, -4, 4, 16};
    // Accessed exclusively on the camera looper.
    private Object cameraEx;
    private Camera camera;
    private java.lang.reflect.Method shift;
    private Series series;

    public void onCreate(Bundle state) {
        super.onCreate(state);
        worker = new HandlerThread("Focus Bracket");
        worker.start();
        cameraThread = new Handler(worker.getLooper());
        FrameLayout layout = new FrameLayout(this);
        SurfaceView preview = new SurfaceView(this);
        preview.getHolder().setType(SurfaceHolder.SURFACE_TYPE_PUSH_BUFFERS);
        preview.getHolder().addCallback(this);
        layout.addView(preview);
        label = new TextView(this);
        label.setBackgroundColor(0x99000000);
        layout.addView(label, new FrameLayout.LayoutParams(-1,-2,Gravity.BOTTOM));
        setContentView(layout);
    }
    private void controls() {
        label.setText("← → Tomas: " + count + "    ↑ ↓ Paso: " + STEPS[stepIndex] +
                      "    Centro: iniciar    Menú: salir");
    }
    public void surfaceCreated(SurfaceHolder h) { surface = h; openIfVisible(); }
    public void surfaceChanged(SurfaceHolder h, int format, int w, int height) {}
    public void surfaceDestroyed(SurfaceHolder h) { surface = null; stopSession(); }
    protected void onResume() { super.onResume(); resumed = true; openIfVisible(); }
    protected void onPause() { resumed = false; stopSession(); super.onPause(); }
    protected void onDestroy() { cameraThread.post(() -> worker.quit()); super.onDestroy(); }

    private void openIfVisible() {
        if (!resumed || surface == null) return;
        final int id = ++generation;
        final SurfaceHolder holder = surface;
        cameraThread.post(() -> {
            if (id != generation) return;
            try {
                Class<?> ex = Class.forName("com.sony.scalar.hardware.CameraEx");
                Class<?> options = Class.forName(ex.getName() + "$OpenOptions");
                cameraEx = ex.getMethod("open", int.class, options).invoke(null, 0, null);
                shift = ex.getMethod("shiftFocusPosition", int.class);
                camera = (Camera) ex.getMethod("getNormalCamera").invoke(cameraEx);
                Camera.Parameters p = camera.getParameters();
                p.setFocusMode("manual");
                camera.setParameters(p);
                if (!"manual".equals(camera.getParameters().getFocusMode()))
                    throw new IOException("El objetivo no admite enfoque manual");
                camera.setPreviewDisplay(holder);
                camera.startPreview();
                ui.post(() -> { if (generation == id) { ready = true; controls(); } });
            } catch (Exception e) { failed(id, e); }
        });
    }
    private void stopSession() {
        ++generation;
        ready = busy = false;
        cameraThread.post(this::release);
    }
    private void release() {
        if (series != null) series.cancel();
        if (cameraEx != null) try {
            cameraEx.getClass().getMethod("release").invoke(cameraEx);
        } catch (Exception e) { Log.w("FocusBracket", "release", e); }
        cameraEx = null;
        camera = null;
    }
    private void failed(int id, Exception e) {
        Log.e("FocusBracket", "Serie interrumpida", e);
        ui.post(() -> {
            if (id == generation) {
                stopSession();
                label.setText("Serie interrumpida. " + e.getClass().getSimpleName() + " · Menú para salir");
            }
        });
    }
    public boolean onKeyDown(int key, KeyEvent e) {
        int scan = e.getScanCode();
        if (scan == 514 || key == KeyEvent.KEYCODE_MENU) { finish(); return true; }
        if (!ready || busy || e.getRepeatCount() != 0) return super.onKeyDown(key, e);
        if (scan == 105 || key == KeyEvent.KEYCODE_DPAD_LEFT) count = Math.max(2, count - 1);
        else if (scan == 106 || key == KeyEvent.KEYCODE_DPAD_RIGHT) count = Math.min(30, count + 1);
        else if (scan == 103 || key == KeyEvent.KEYCODE_DPAD_UP) stepIndex = Math.min(3, stepIndex + 1);
        else if (scan == 108 || key == KeyEvent.KEYCODE_DPAD_DOWN) stepIndex = Math.max(0, stepIndex - 1);
        else if (scan == 232 || key == KeyEvent.KEYCODE_DPAD_CENTER || key == KeyEvent.KEYCODE_ENTER) {
            busy = true;
            final int id = generation, step = STEPS[stepIndex], n = count;
            label.setText("Serie de " + n + " tomas · Menú para detener");
            cameraThread.post(() -> {
                if (id != generation) return;
                File dir = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DCIM),
                                    "Bracket-" + UUID.randomUUID());
                if (!dir.mkdirs()) { failed(id, new IOException("Tarjeta no disponible")); return; }
                series = new Series(n, step, new Series.CameraOps() {
                    public boolean shift(int distance) throws Exception {
                        return generation == id && Boolean.TRUE.equals(shift.invoke(cameraEx, distance));
                    }
                    public void capture(int number) { shoot(id, dir, number); }
                });
                try { series.start(); } catch (Exception ex) { failed(id, ex); }
            });
            return true;
        } else return super.onKeyDown(key, e);
        controls();
        return true;
    }
    private void shoot(int id, File dir, int number) {
        if (generation != id) return;
        // Every callback belongs to one exposure, including its deadline.
        final Series exposure = series;
        Runnable timeout = () -> {
            exposure.cancel();
            failed(id, new IOException("Sin respuesta del disparador"));
        };
        cameraThread.postDelayed(timeout, 120000);
        try {
            camera.takePicture(null, null, (jpeg, source) -> {
                cameraThread.removeCallbacks(timeout);
                if (generation != id || camera != source) return;
                try {
                    if (jpeg == null || jpeg.length == 0) throw new IOException("JPEG vacío");
                    File tmp = new File(dir, number + ".part");
                    FileOutputStream out = new FileOutputStream(tmp);
                    try { out.write(jpeg); out.getFD().sync(); } finally { out.close(); }
                    if (!tmp.renameTo(new File(dir, number + ".JPG"))) throw new IOException("Error guardando");
                    if (id != generation) return;
                    camera.startPreview();
                    if (exposure.saved(number)) {
                        ui.post(() -> { if (id == generation) {
                            busy = false;
                            controls();
                            label.append(" · " + number + " JPEG guardados");
                        } });
                    }
                } catch (Exception ex) { failed(id, ex); }
            });
        } catch (Exception ex) { cameraThread.removeCallbacks(timeout); failed(id, ex); }
    }
}
