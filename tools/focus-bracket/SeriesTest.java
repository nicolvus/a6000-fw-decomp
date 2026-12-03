package ar.bracket;

import java.io.IOException;

public final class SeriesTest implements Series.CameraOps {
    final StringBuilder events = new StringBuilder();
    boolean lens = true;
    public boolean shift(int step) { events.append(" move" + step); return lens; }
    public void capture(int number) { events.append(" shot" + number); }
    public static void main(String[] args) throws Exception {
        SeriesTest cam = new SeriesTest();
        Series s = new Series(3, -4, cam);
        s.start();
        assert !s.saved(1) && !s.saved(1) && !s.saved(2) && s.saved(3);
        assert cam.events.toString().equals(" shot1 move-4 shot2 move-4 shot3 move8");
        assert !s.saved(3);
        cam.events.setLength(0);
        s = new Series(5, 16, cam);
        cam.lens = false;
        s.start();
        try { s.saved(1); throw new AssertionError(); } catch (IOException expected) {}
        assert !s.saved(2) && cam.events.toString().equals(" shot1 move16");
        cam.lens = true;
        cam.events.setLength(0);
        s = new Series(30, 16, cam);
        s.start();
        for (int n = 1; n <= 30; n++) s.saved(n);
        assert cam.events.toString().endsWith(" shot30 move-127 move-127 move-127 move-83");
        s = new Series(30, 4, cam);
        s.cancel();
        assert !s.saved(1);
    }
}
