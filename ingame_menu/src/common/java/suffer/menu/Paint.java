package suffer.menu;

/** Colour and easing helpers. */
final class Paint {
    private Paint() {}

    static int mix(int a, int b, float t) {
        t = clamp(t);
        int r = 0;
        for (int s = 0; s < 32; s += 8) {
            int x = a >>> s & 255, y = b >>> s & 255;
            r |= Math.round(x + (y - x) * t) << s;
        }
        return r;
    }

    /** rgb with this opacity. */
    static int alpha(int rgb, float a) {
        return rgb & 0xFFFFFF | Math.round(clamp(a) * 255) << 24;
    }

    static float clamp(float v) {
        return v < 0 ? 0 : Math.min(v, 1);
    }

    static float out(float t) {
        t = 1 - clamp(t);
        return 1 - t * t * t;
    }

    /** Moves towards `to`, independent of the frame rate. `speed` is how many times per second the rest of the way shrinks to a third. */
    static float ease(float from, float to, float speed, float dt) {
        float v = from + (to - from) * (1 - (float) Math.exp(-speed * dt));
        return Math.abs(v - to) < .002f ? to : v;
    }
}
