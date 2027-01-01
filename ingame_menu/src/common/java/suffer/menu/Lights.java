package suffer.menu;

import java.util.random.RandomGenerator;

/**
 * Light that leaves the mouse pointer and is swallowed by the black hole.
 *
 * <p>A new light keeps the movement of the hand for a moment. The closer it gets to the hole the more it is dragged along by a whirl that
 * turns with the gas in the video: slowly at first, then faster and faster, stretched into a thread and shifted to red. At the edge of the
 * shadow it goes out and the ring of the hole flares up at that place. All lengths are fractions of the screen height.
 */
final class Lights {
    private static final int MAX = 360, TRAIL = 14;
    private static final float SAMPLE = 1 / 60f;
    private final RandomGenerator random = RandomGenerator.getDefault();
    private final float[] x = new float[MAX], y = new float[MAX], vx = new float[MAX], vy = new float[MAX], size = new float[MAX], power = new float[MAX], hue = new float[MAX], age = new float[MAX];
    private final float[] tx = new float[MAX * TRAIL], ty = new float[MAX * TRAIL];
    private final int[] length = new int[MAX];
    private final boolean[] swallowed = new boolean[MAX];
    private int n;
    private final float[] flareAt = new float[32], flareAge = new float[32], flarePower = new float[32];
    private int flare;
    private final Quads[] quads = {new Quads(Quads.Look.GLOW, 4096), new Quads(Quads.Look.GLOW, 4096)};
    private int turn;
    private float energy, sample, carry, dust, mx, my, stir;
    private boolean placed, awake;

    /** How much light the hole has swallowed lately, 0 to 1. */
    float energy() {
        return energy;
    }

    /** The picture has changed completely: nothing of the old one is left. */
    void clear() {
        n = 0;
        java.util.Arrays.fill(flarePower, 0);
    }

    int count() {
        return n;
    }

    boolean add(float px, float py, float ax, float ay, float s, float p, float h) {
        if (n == MAX) return false;
        x[n] = px;
        y[n] = py;
        vx[n] = ax;
        vy[n] = ay;
        size[n] = s;
        power[n] = p;
        hue[n] = h;
        age[n] = 0;
        swallowed[n] = false;
        length[n] = 1;
        tx[n * TRAIL] = px;
        ty[n * TRAIL] = py;
        n++;
        return true;
    }

    private float between(float a, float b) {
        return a + (b - a) * random.nextFloat();
    }

    /** The pointer is at (px, py), as fractions of the screen height. */
    void pointer(float px, float py, float dt) {
        if (!placed) {
            mx = px;
            my = py;
            placed = true;
        }
        float dx = px - mx, dy = py - my, way = (float) Math.hypot(dx, dy);
        awake |= way > 0;
        stir = Paint.ease(stir, Math.min(way / Math.max(dt, .001f) * .9f, 1), way > 0 ? 9 : 2.2f, dt);
        carry += way / .0165f;
        int k = Math.min((int) carry, 8);
        carry -= (int) carry;
        for (int i = 0; i < k; i++) {
            float t = (i + random.nextFloat()) / k, a = between(0, 6.2832f), v = .075f * (float) Math.sqrt(random.nextFloat());
            float along = Math.min(.16f, way / Math.max(dt, .001f) * .11f) / Math.max(way, 1e-5f);
            add(mx + dx * t, my + dy * t, dx * along + v * (float) Math.cos(a), dy * along + v * (float) Math.sin(a), between(.0011f, .0031f), between(.45f, 1), random.nextFloat());
        }
        mx = px;
        my = py;
    }

    /** A burst, for example when a button is pressed. */
    void burst(float px, float py, int k, float speed) {
        for (int i = 0; i < k; i++) {
            float a = (i + random.nextFloat()) / k * 6.2832f, v = speed * between(.45f, 1);
            add(px, py, v * (float) Math.cos(a), v * (float) Math.sin(a), between(.0014f, .0036f), between(.6f, 1), random.nextFloat());
        }
    }

    /** Starlight that falls in from outside when the menu appears. */
    void shower(float wide, float hx, float hy, int k) {
        for (int i = 0; i < k; i++) {
            float a = (i + random.nextFloat()) / k * 6.2832f, r = between(.62f, 1.05f), c = (float) Math.cos(a), s = (float) Math.sin(a);
            add(Math.max(-.05f, Math.min(wide + .05f, hx + c * r)), Math.max(-.05f, Math.min(1.05f, hy + s * r)), -c * .25f - s * .2f, -s * .25f + c * .2f, between(.0012f, .0030f), between(.4f, .95f), random.nextFloat());
        }
    }

    /** One step. The hole is at (hx, hy) with a shadow of radius hr, the screen is `wide` heights wide. */
    void step(float dt, float hx, float hy, float hr, float wide) {
        dust += dt * 5;
        if (dust > 1) {                                                             // a little dust from the edges keeps the picture alive
            dust -= 1;
            float a = between(2.2f, 4.1f), r = between(.7f, 1.1f);
            add(Math.max(0, hx + (float) Math.cos(a) * r), hy + (float) Math.sin(a) * r * .55f, 0, 0, between(.0007f, .0014f), between(.10f, .26f), random.nextFloat());
        }
        sample += dt;
        boolean mark = sample >= SAMPLE;
        if (mark) sample %= SAMPLE;
        float swallowedNow = 0;
        for (int i = 0; i < n; i++) {
            age[i] += dt;
            if (!swallowed[i]) {
                int steps = 1 + (int) (dt * 120);
                for (int k = 0; k < steps && !swallowed[i]; k++) swallowedNow += move(i, dt / steps, hx, hy, hr);
            }
            if (mark) {
                int b = i * TRAIL;
                if (swallowed[i]) {
                    length[i] -= 2;                                                  // the rest of the thread follows
                } else {
                    int l = length[i] = Math.min(length[i] + 1, TRAIL);
                    System.arraycopy(tx, b, tx, b + 1, l - 1);
                    System.arraycopy(ty, b, ty, b + 1, l - 1);
                }
            }
            if (!swallowed[i]) {
                tx[i * TRAIL] = x[i];
                ty[i * TRAIL] = y[i];
            }
            if (length[i] <= 1 && swallowed[i] || age[i] > 9) remove(i--);
        }
        energy = Math.min(1, energy + swallowedNow * .05f) * (float) Math.exp(-dt * 1.9f);
        for (int i = 0; i < flareAge.length; i++) flareAge[i] += dt;
    }

    private float move(int i, float dt, float hx, float hy, float hr) {
        float dx = hx - x[i], dy = hy - y[i], r = (float) Math.hypot(dx, dy);
        if (r < hr * .985f) {
            swallowed[i] = true;
            float a = (float) Math.atan2(-dy, -dx);
            flareAt[flare] = a;
            flareAge[flare] = 0;
            flarePower[flare] = power[i] * size[i] / .0025f;
            flare = (flare + 1) % flareAt.length;
            return power[i];
        }
        dx /= r;
        dy /= r;
        float s = Math.min(1, hr / r), in = .21f + .46f * s * (float) Math.sqrt(s), around = .06f + 1.16f * s * s;       // faster the closer it is
        float drag = 1 - (float) Math.exp(-(.85f + 9 * s * s) * dt);
        vx[i] += (dx * in + dy * around - vx[i]) * drag;                                // (dy, -dx) turns clockwise, like the gas
        vy[i] += (dy * in - dx * around - vy[i]) * drag;
        x[i] += vx[i] * dt;
        y[i] += vy[i] * dt;
        return 0;
    }

    private void remove(int i) {
        int l = --n;
        if (i == l) return;
        x[i] = x[l];
        y[i] = y[l];
        vx[i] = vx[l];
        vy[i] = vy[l];
        size[i] = size[l];
        power[i] = power[l];
        hue[i] = hue[l];
        age[i] = age[l];
        length[i] = length[l];
        swallowed[i] = swallowed[l];
        System.arraycopy(tx, l * TRAIL, tx, i * TRAIL, TRAIL);
        System.arraycopy(ty, l * TRAIL, ty, i * TRAIL, TRAIL);
    }

    /** Draws everything in one go. h is the screen height in GUI pixels. */
    void draw(Canvas g, float h, float hx, float hy, float hr, float strength) {
        Quads q = quads[turn ^= 1].clear();
        Theme t = Theme.active();
        ring(q, hx * h, hy * h, hr * h, t, strength);
        for (int i = 0; i < n; i++) {
            float in = Paint.clamp(age[i] * 7);
            int base = hue[i] < .46f ? Paint.mix(t.accent(), t.accent2(), hue[i] * 2.1f) : hue[i] < .82f ? t.accent2() : 0xFFFFFF;
            thread(q, i, h, hx, hy, hr, base, t.deep(), power[i] * in * strength);
        }
        if (awake) {
            spot(q, mx * h, my * h, h * (.10f + .05f * stir), t.accent(), (.10f + .16f * stir) * strength);
            spot(q, mx * h, my * h, h * .026f, Paint.mix(t.accent2(), 0xFFFFFF, .5f), (.16f + .34f * stir) * strength);
        }
        q.draw(g);
    }

    private void thread(Quads q, int i, float h, float hx, float hy, float hr, int base, int deep, float p) {
        int l = length[i], b = i * TRAIL;
        if (l < 2) {
            if (!swallowed[i]) spot(q, x[i] * h, y[i] * h, size[i] * h * 3, base, p * .8f);
            return;
        }
        float px = 0, py = 0, pw = 0, nx = 0, ny = 0;
        int pc = 0, pcore = 0;
        for (int k = 0; k < l; k++) {
            float cx = tx[b + k], cy = ty[b + k], ax = tx[b + Math.max(k - 1, 0)], ay = ty[b + Math.max(k - 1, 0)], bx = tx[b + Math.min(k + 1, l - 1)], by = ty[b + Math.min(k + 1, l - 1)];
            float dx = ax - bx, dy = ay - by, d = (float) Math.hypot(dx, dy);
            if (d > 1e-6f) {
                nx = -dy / d;
                ny = dx / d;
            }
            float tail = 1 - (float) k / (l - 1), near = hr / Math.max((float) Math.hypot(cx - hx, cy - hy), hr);          // near: 1 at the shadow
            float gone = Paint.clamp((1 - near) * 9), hot = 1 + 1.1f * near * near;                              // brighter while it falls, dark at the very edge
            float head = Math.min(1, .25f + k * .45f), w = size[i] * h * (.30f + .70f * tail) * (1 + .4f * (1 - near)), a = p * tail * tail * gone * hot;      // head: the round spot covers the front end
            int color = Paint.alpha(Paint.mix(base, deep, near * near * near * .75f), a * .30f * (k == 0 ? 0 : 1)), core = Paint.alpha(Paint.mix(base, 0xFFFFFF, .55f * tail), a);
            cx *= h;
            cy *= h;
            if (k > 0) {
                strip(q, px, py, pw * 3.6f, pc, cx, cy, w * head * 3.6f, color, nx, ny);
                strip(q, px, py, pw * 1.05f, pcore, cx, cy, w * head * 1.05f, core, nx, ny);
            } else if (!swallowed[i]) {
                spot(q, cx, cy, w * 5.2f, base, a * .5f);
                spot(q, cx, cy, w * 1.9f, 0xFFFFFF, a * .9f);
            }
            px = cx;
            py = cy;
            pw = w * head;
            pc = color;
            pcore = core;
        }
    }

    static void strip(Quads q, float ax, float ay, float aw, int ac, float bx, float by, float bw, int bc, float nx, float ny) {
        q.vertex(ax + nx * aw, ay + ny * aw, 0, 1, ac);
        q.vertex(ax - nx * aw, ay - ny * aw, 0, -1, ac);
        q.vertex(bx - nx * bw, by - ny * bw, 0, -1, bc);
        q.vertex(bx + nx * bw, by + ny * bw, 0, 1, bc);
    }

    static void spot(Quads q, float cx, float cy, float r, int rgb, float a) {
        int c = Paint.alpha(rgb, a);
        q.vertex(cx - r, cy - r, -1, -1, c);
        q.vertex(cx - r, cy + r, -1, 1, c);
        q.vertex(cx + r, cy + r, 1, 1, c);
        q.vertex(cx + r, cy - r, 1, -1, c);
    }

    /** The ring of the hole: a soft glow for everything it swallowed and a flare where the last lights went in. */
    private void ring(Quads q, float cx, float cy, float r, Theme t, float strength) {
        if (energy > .01f) {
            arc(q, cx, cy, r * 1.04f, r * .20f, 0, 6.2832f, 56, t.accent(), energy * .34f * strength, false);
            arc(q, cx, cy, r * 1.01f, r * .035f, 0, 6.2832f, 56, Paint.mix(t.accent2(), 0xFFFFFF, .5f), energy * .75f * strength, false);
        }
        for (int i = 0; i < flareAge.length; i++) {
            float a = flareAge[i];
            if (a > .75f || flarePower[i] == 0) continue;
            float fade = (1 - a / .75f) * (1 - a / .75f), half = .10f + 1.5f * a, p = Math.min(flarePower[i], 1.6f) * fade * strength, at = flareAt[i] + a * 1.1f;
            arc(q, cx, cy, r * 1.03f, r * .13f, at - half, at + half, 12, t.accent(), p * .42f, true);
            arc(q, cx, cy, r * 1.01f, r * .028f, at - half * .7f, at + half * .7f, 12, 0xFFFFFF, p * .85f, true);
        }
    }

    static void arc(Quads q, float cx, float cy, float r, float w, float from, float to, int parts, int rgb, float a, boolean fade) {
        float px = 0, py = 0, pc = 0, ps = 0;
        int last = 0;
        for (int k = 0; k <= parts; k++) {
            float t = (float) k / parts, v = from + (to - from) * t, c = (float) Math.cos(v), s = (float) Math.sin(v), edge = 2 * t - 1;
            int color = Paint.alpha(rgb, fade ? a * (1 - edge * edge) : a);
            if (k > 0) {
                q.vertex(px + pc * w, py + ps * w, 0, 1, last);
                q.vertex(px - pc * w, py - ps * w, 0, -1, last);
                q.vertex(cx + c * r - c * w, cy + s * r - s * w, 0, -1, color);
                q.vertex(cx + c * r + c * w, cy + s * r + s * w, 0, 1, color);
            }
            px = cx + c * r;
            py = cy + s * r;
            pc = c;
            ps = s;
            last = color;
        }
    }
}
