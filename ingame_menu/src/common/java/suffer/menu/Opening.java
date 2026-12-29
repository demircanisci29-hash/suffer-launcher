package suffer.menu;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.util.Random;
import net.minecraft.client.Minecraft;
import net.minecraft.client.resources.sounds.SimpleSoundInstance;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundEvents;
import org.lwjgl.stb.STBImage;

/**
 * The opening of the game, in place of Minecraft's loading screen. While the game loads, Steve plays with a small black hole. As soon as
 * everything is ready he kicks it into the Mojang logo; it swallows the logo, then Steve and his island, and grows into the background of the
 * title screen. A click or the space bar makes it hurry.
 *
 * <p>It only draws: what is loaded and when, is Minecraft's own business. All lengths are fractions of the screen height.
 */
final class Opening {
    /** Seconds after the last touch: the ball lies on the ground, the kick, it meets the logo, the logo is gone, the hole starts to grow, the menu takes over. */
    private static final float LAID = .44f, KICK = .66f, HIT = 1.18f, EATEN = 2.28f, GROW = 2.4f, END = 3.55f;
    /** Seconds from one touch of the ball to the next. */
    private static final float BEAT = .78f;
    private static final float ARRIVAL = .06f;                                       // the hole comes a little too close and then moves back
    private static final int MASK_W = 256, MASK_H = 64, STARS = 150, PATH = 24;
    private static Opening running, finished;
    private static boolean arrived;

    private final Random random = new Random(11);
    private final Pull pull = new Pull();
    private final Figure.Pose pose = new Figure.Pose();
    private final boolean[] mask = new boolean[MASK_W * MASK_H];
    private final float[] starX = new float[STARS], starY = new float[STARS], starSize = new float[STARS], starLight = new float[STARS];
    private final float[] pathX = new float[PATH], pathY = new float[PATH], pathAge = new float[PATH];
    private int path;
    private Figure figure;
    private Tex logo;
    private float age, beat, go = -1, hold, faster, progress, shake, roll, rolled, crumbs, kicked = 9, struck = 9;
    private float wide, logoX, logoY, logoW, logoH, x, y, r, kickX, kickY;                 // the logo and the hole
    private boolean hurry, rightFoot;
    private long seen;

    static boolean wanted() {
        return SufferMenu.on() && !System.getProperty("suffer.menu.opening", "on").equals("off");
    }

    /** True once, for the first menu after the opening: the black hole is already in its place there. */
    static boolean arrived() {
        boolean a = arrived;
        arrived = false;
        return a;
    }

    /** The one that is on the screen now, null if there is none. */
    static Opening running() {
        return running != null && System.nanoTime() - running.seen < 500_000_000L ? running : null;
    }

    /** A frame later: the pictures are not needed any more. */
    static void tidy() {
        if (finished == null) return;
        finished.figure.close();
        finished.logo.close();
        finished = null;
    }

    void hurry() {
        if (go >= 0) hurry = true;
    }

    // ------------------------------------------------------------------------------------------------ time
    /** Smooth movement between points in time: time, value, time, value ... */
    private static float key(float t, float... k) {
        if (t <= k[0]) return k[1];
        for (int i = 2; i < k.length; i += 2) if (t < k[i]) return k[i - 1] + (k[i + 1] - k[i - 1]) * smooth((t - k[i - 2]) / (k[i] - k[i - 2]));
        return k[k.length - 1];
    }

    private static float smooth(float t) {
        t = Paint.clamp(t);
        return t * t * (3 - 2 * t);
    }

    private static float mix(float a, float b, float t) {
        return a + (b - a) * t;
    }

    private void clock(float dt, boolean loaded) {
        age += dt;
        kicked += dt;
        struck += dt;
        shake *= (float) Math.exp(-8 * dt);
        if (go < 0) {
            int before = (int) beat;
            beat += dt / BEAT * (loaded ? 1.4f : 1);
            roll += dt * 1.5f;
            if (loaded && age > 1.2f && (int) beat > before) {                       // he has just touched it: now he lets it fall
                go = 0;
                rightFoot = (int) beat % 2 == 0;
            }
            return;
        }
        if (loaded && Compat.hurry()) hurry = true;
        if (hold > 0 && !hurry) {
            hold -= dt;
            return;
        }
        float before = go;
        go += dt * (hurry ? 4 : 1);
        roll += dt * (go < KICK ? 1.5f : go < HIT ? 15 : 0);
        Lights l = Backdrop.lights();
        if (before < KICK && go >= KICK) {
            kicked = 0;
            hold = .07f;                                                             // the moment of the kick
            shake = .007f * effects();
            kickX = x;
            kickY = y;
            l.burst(x - r, y + r * .4f, 20, .60f);
            sound(SoundEvents.PLAYER_ATTACK_KNOCKBACK, .8f, .7f);
        }
        if (before < HIT && go >= HIT) {
            struck = 0;
            shake = .012f * effects();
            rolled = (float) Math.IEEEremainder(roll, 2 * Math.PI);
            l.burst(logoX, logoY, 60, .75f);
            sound(SoundEvents.ENDERMAN_TELEPORT, .5f, .5f);
        }
        if (before < EATEN && go >= EATEN) sound(SoundEvents.PLAYER_BURP, .6f, .5f);
    }

    /** The player's own setting for effects that distort or shake the picture. */
    private static float effects() {
        return Minecraft.getInstance().options.screenEffectScale().get().floatValue();
    }

    private static void sound(SoundEvent s, float pitch, float volume) {
        Minecraft.getInstance().getSoundManager().play(SimpleSoundInstance.forUI(s, pitch, volume));
    }

    // ------------------------------------------------------------------------------------------------ Steve and the ball
    private static float touch(float beats) {
        return (float) Math.exp(-beats * beats / .030f);
    }

    /** He keeps the ball in the air, with one foot after the other. */
    private void juggle() {
        float p = beat % 1, last = touch(p), next = touch(1 - p), high = 8 + 17 * 4 * p * (1 - p);
        boolean right = (int) beat % 2 == 0;
        Figure.Pose s = pose;
        s.x = 0;
        s.y = 1.1f * (last + next);
        s.turn = -8;
        s.lean = 5 * (last + next);
        s.rightLeg = 50 * (right ? last : next);
        s.leftLeg = 50 * (right ? next : last);
        s.rightArm = (right ? -26 : 20) * last + (right ? 20 : -26) * next;
        s.leftArm = -s.rightArm;
        s.spread = 17 + 7 * (float) Math.sin(beat * Math.PI);
        s.nod = .7f * (float) Math.toDegrees(Math.atan2(high - 28, 15));
        s.look = 0;
        ball(14, high);
    }

    private void kick() {
        float t = go;
        Figure.Pose s = pose;
        float cheer = smooth((t - 1.3f) / .22f), fear = smooth((t - 2.12f) / .2f), hop = Math.abs((float) Math.sin((t - 1.35f) * 8)) * 5 * cheer * (1 - fear);
        s.x = key(t, 0, 0, .34f, -13, .49f, -13, .66f, 8, .90f, 10, 1.35f, 8);
        s.y = key(t, 0, 1, .12f, 0, .44f, 0, .60f, 2.2f, .74f, 1, .90f, 0) + hop;
        s.turn = key(t, 0, -8, 1.3f, -8, 1.55f, -42);
        s.lean = key(t, 0, 5, .34f, 13, .49f, 16, .66f, -4, .86f, 18, 1.3f, 0) + 9 * fear * (float) Math.sin(t * 24);
        s.rightLeg = key(t, 0, rightFoot ? 50 : 0, .16f, -14, .36f, -58, .52f, -76, .78f, 102, 1.0f, 70, 1.32f, 0) + 38 * fear * (float) Math.sin(t * 31);
        s.leftLeg = key(t, 0, rightFoot ? 0 : 50, .12f, 24, .25f, -14, .38f, 8, .54f, 22, .68f, -22, .9f, -12, 1.3f, 0) - 38 * fear * (float) Math.sin(t * 31);
        s.rightArm = key(t, 0, 0, .36f, 44, .52f, 54, .70f, -40, .88f, -64, 1.12f, 0, 1.5f, 172) + 30 * fear * (float) Math.sin(t * 35);
        s.leftArm = key(t, 0, 0, .36f, -52, .52f, -64, .70f, 40, .88f, 80, 1.12f, 0, 1.5f, 172) + 30 * fear * (float) Math.sin(t * 35 + 2);
        s.spread = key(t, 0, 17, .45f, 36, .88f, 32, 1.3f, 12, 1.5f, 14);
        s.nod = key(t, 0, -40, .40f, -32, .66f, -28, 1.0f, 22, 2.1f, 18);
        s.look = 0;
        float u = Paint.clamp(t / LAID);
        ball(mix(14, 25, u), mix(8, 4.6f, u) + 34 * u * (1 - u));
    }

    private void ball(float bx, float by) {
        figure.project(groundX(), groundY(), bx, by, 1);
        x = figure.outX;
        y = figure.outY;
    }

    private float groundX() {
        return Math.max(.18f, wide / 2 - .62f) + shake * (float) Math.sin(age * 71);
    }

    private float groundY() {
        return .755f + .005f * (float) Math.sin(age * 1.4f) + shake * (float) Math.cos(age * 93);
    }

    // ------------------------------------------------------------------------------------------------ one frame
    /**
     * @param part   how much of the game has been loaded
     * @param loaded everything has been loaded, the first menu is waiting
     * @return true if that menu can take over
     */
    boolean paint(Canvas g, int width, int height, float part, boolean loaded) throws IOException {
        Backdrop.frame();
        running = this;
        seen = System.nanoTime();
        float dt = Backdrop.step(), h = height;
        Compat.fill(g, width, height, 0xFF020206);
        if (!Backdrop.prepare(go >= KICK ? dt : 0)) return false;                       // the first image of the video is still being unpacked
        if (figure == null) load();
        wide = width / h;
        logoW = .45f * Math.min(.75f * wide, 1);
        logoH = logoW / 4;
        logoX = wide / 2 + shake * (float) Math.sin(age * 71);
        logoY = .335f + shake * (float) Math.cos(age * 93);
        clock(dt, loaded);
        progress = Math.max(progress, Paint.ease(progress, loaded ? 1 : part, 5, dt));
        float shown = Paint.out(age / .9f), full = 0, exposure = 1.15f + .10f * Backdrop.lights().energy(), shade = 0, turn = roll;

        if (go < 0) {
            juggle();
            r = .030f + .008f * progress + .0012f * (float) Math.sin(age * 5);
        } else {
            kick();
            r = .038f;
        }
        if (go >= KICK) {                                                             // it flies in a curve, first up, then into the middle of the logo
            float u = Paint.clamp((go - KICK) / (HIT - KICK)), a = 1 - u, bx = mix(kickX, logoX, .36f), by = Math.min(kickY, logoY) - .17f;
            x = a * a * kickX + 2 * a * u * bx + u * u * logoX;
            y = a * a * kickY + 2 * a * u * by + u * u * logoY;
            r = mix(.038f, .052f, u);
        }
        float v = go - HIT;
        if (v >= 0) {
            y += .016f * (float) (Math.exp(-6 * v) * Math.sin(22 * v));
            r = .052f + .034f * smooth(v / (EATEN - HIT)) + .03f * smooth((go - EATEN) / .5f);
            turn = rolled * (1 - smooth(v / .8f));
        }
        pull.x = x;
        pull.y = y;
        float reach = pull.reach, late = Math.max(0, go - EATEN);
        pull.reach = v <= 0 ? 0 : Math.min(1.9f, .53f * (float) Math.pow(v / (EATEN - HIT), 1.7) + 3.2f * late * late);
        faster = dt > 0 ? (pull.reach - reach) / dt : 0;
        if (go >= GROW) {
            float q = Paint.clamp((go - GROW) / (END - GROW)), k = q < .5f ? 4 * q * q * q : 1 - 4 * (1 - q) * (1 - q) * (1 - q);
            Backdrop.place(width, height, 1 + ARRIVAL);
            boolean title = Compat.screen() instanceof net.minecraft.client.gui.screens.TitleScreen;
            x = mix(x, Backdrop.holeX() / h, k);
            y = mix(y, Backdrop.holeY() / h, k);
            r = (float) Math.exp(mix((float) Math.log(r), (float) Math.log(Backdrop.holeR() / h), k));
            full = smooth((q - .30f) / .66f);
            exposure = mix(exposure, title ? 1 : .64f, smooth(q * 1.6f));
            shade = title ? .74f * full : 0;
        }

        stars(g, h, shown);
        if (pull.reach < pull.distance(logoX - logoW, logoY - logoH) + .05f) logo(g, h, shown);
        if (go < GROW + .5f) figure.draw(g, h, groundX(), groundY(), x, y, (.55f + .5f * progress) * (go < HIT ? 1 : 1 + 14 * r), shown, pose);
        Quads q = new Quads(Quads.Look.GLOW, 64);
        trail(q, h, dt);
        Theme t = Theme.active();
        Lights.spot(q, x * h, y * h, r * 5.2f * h, t.accent(), .30f * shown * (1 - full));
        q.draw(g);
        Backdrop.orb(g, width, height, x * h, y * h, r * h, turn, full, exposure, shade, shown);
        Lights l = Backdrop.lights();
        crumble(l, dt, v);
        l.pointer(Backdrop.mouseX() / h, Backdrop.mouseY() / h, dt);
        l.step(dt, x, y, r, wide);
        l.draw(g, h, x, y, r, shown * (1 - .45f * smooth((go - EATEN) / .6f) * (1 - full)));
        flashes(g, h, t);
        if (go < HIT) bar(g, h, t, shown * (1 - smooth(go / .4f)));
        if (go < END) return false;
        Backdrop.arrive(ARRIVAL);
        arrived = true;
        running = null;
        finished = this;
        return true;
    }

    private void load() throws IOException {
        figure = new Figure(pull);
        ByteBuffer px = Figure.picture("gui/title/mojangstudios", 512, 512);
        try {
            logo = new Tex("mojang logo", 512, 512, true);
            logo.write(px);
            for (int j = 0; j < MASK_H; j++) for (int i = 0; i < MASK_W; i++) {
                boolean left = i < MASK_W / 2;                                                 // the picture has the two halves of the logo one above the other
                int u = (left ? i : i - MASK_W / 2) * 4 + 2, w = j * 4 + 2 + (left ? 0 : 256);
                mask[j * MASK_W + i] = (px.get((w * 512 + u) * 4 + 3) & 255) > 127;
            }
        } finally {
            STBImage.stbi_image_free(px);
        }
        for (int i = 0; i < STARS; i++) {
            starX[i] = random.nextFloat();
            starY[i] = random.nextFloat();
            float s = random.nextFloat();
            starSize[i] = .0014f + .0042f * s * s * s;
            starLight[i] = .22f + .6f * random.nextFloat();
        }
        Backdrop.ink();                                                               // the menu needs it at the end
    }

    private void stars(Canvas g, float h, float shown) {
        Quads q = new Quads(Quads.Look.GLOW, STARS + 3);
        Theme t = Theme.active();
        Lights.spot(q, logoX * h, logoY * h, 1.05f * h, t.deep(), .30f * shown);
        Lights.spot(q, .1f * h, .95f * h, .8f * h, t.accent2(), .07f * shown);
        for (int i = 0; i < STARS; i++) {
            pull.move((starX[i] + age * .0012f) % 1 * wide, starY[i]);
            float light = starLight[i] * (.72f + .28f * (float) Math.sin(age * (1 + 2 * starLight[i]) + i)) * Paint.clamp(pull.left * 6);
            if (light > .01f) Lights.spot(q, pull.atX * h, pull.atY * h, starSize[i] * h * 1.5f, i % 5 == 0 ? t.accent2() : 0xFFFFFF, light * shown);
        }
        q.draw(g);
    }

    /** The logo; its shader does the same as {@link Pull}. */
    private void logo(Canvas g, float h, float shown) {
        float far = pull.reach <= 0 ? 0 : Math.max(pull.distance(logoX - logoW, logoY - logoH), pull.distance(logoX + logoW, logoY + logoH));
        float x0 = Math.min(logoX - logoW, x - far), x1 = Math.max(logoX + logoW, x + far), y0 = Math.min(logoY - logoH, y - far * Pull.FLAT), y1 = Math.max(logoY + logoH, y + far * Pull.FLAT);
        int c = Paint.alpha(Theme.active().accent(), shown), at = Quads.pair(Math.round((logoX - x) * 12000), Math.round((logoY - y) * 12000)), size = Quads.pair(Math.round(logoW * 12000), Math.round(logoH * 12000)), hole = Math.round(Math.min(r, .5f) * 254);
        Quads q = new Quads(Quads.Look.LOGO, 1, logo);
        q.vertex(x0 * h, y0 * h, pull.reach, x0 - x, y0 - y, c, at, size, hole);
        q.vertex(x0 * h, y1 * h, pull.reach, x0 - x, y1 - y, c, at, size, hole);
        q.vertex(x1 * h, y1 * h, pull.reach, x1 - x, y1 - y, c, at, size, hole);
        q.vertex(x1 * h, y0 * h, pull.reach, x1 - x, y0 - y, c, at, size, hole);
        q.draw(g);
    }

    /** Sparks that break off the logo just before it goes in. */
    private void crumble(Lights l, float dt, float v) {
        if (v <= 0 || go > EATEN) return;
        crumbs += dt * 210;
        for (; crumbs > 1; crumbs--) {
            for (int tries = 0; tries < 16; tries++) {
                float a = random.nextFloat(), b = random.nextFloat();
                if (!mask[(int) (b * MASK_H) * MASK_W + (int) (a * MASK_W)]) continue;
                float px = logoX + (a * 2 - 1) * logoW, py = logoY + (b * 2 - 1) * logoH, d = pull.distance(px, py) - pull.reach;
                if (d < .015f || d > .17f) continue;
                pull.move(px, py);
                float ax = pull.atX, ay = pull.atY, step = .004f, k = faster / step;
                pull.reach += step;
                pull.move(px, py);
                pull.reach -= step;
                float dx = (pull.atX - ax) * k, dy = (pull.atY - ay) * k, fast = (float) Math.hypot(dx, dy), limit = Math.min(1, 1.1f / Math.max(fast, .01f));
                l.add(ax, ay, dx * limit, dy * limit, .0012f + .0020f * random.nextFloat(), .5f + .5f * random.nextFloat(), random.nextFloat());
                break;
            }
        }
    }

    /** The way the ball has taken. */
    private void trail(Quads q, float h, float dt) {
        for (int i = 0; i < PATH; i++) pathAge[i] += dt;
        if (go >= KICK && go < HIT + .1f) {
            path = (path + 1) % PATH;
            pathX[path] = x;
            pathY[path] = y;
            pathAge[path] = 0;
        }
        if (go < KICK || go > HIT + .6f) return;
        int color = Theme.active().accent(), core = Paint.mix(Theme.active().accent2(), 0xFFFFFF, .5f);
        float nx = 0, ny = 0;
        int before = -1;
        for (int k = 0; k < PATH - 1; k++) {
            int a = (path - k + PATH) % PATH, b = (a - 1 + PATH) % PATH;
            if (pathAge[a] > .42f || kicked < pathAge[a] || k > 0 && pathAge[a] <= pathAge[before]) break;
            boolean last = pathAge[b] <= pathAge[a] || kicked < pathAge[b];
            int from = k == 0 ? a : before, to = last ? a : b;
            float dx = pathX[from] - pathX[to], dy = pathY[from] - pathY[to], d = (float) Math.hypot(dx, dy), mx = d < 1e-6f ? nx : -dy / d, my = d < 1e-6f ? ny : dx / d;
            if (k > 0) {                                                             // neighbours share their corners, so there is no gap in a curve
                float fa = 1 - pathAge[before] / .42f, fb = 1 - pathAge[a] / .42f;
                ribbon(q, h, before, .060f * fa, nx, ny, Paint.alpha(color, .5f * fa * fa), a, .060f * fb, mx, my, Paint.alpha(color, .5f * fb * fb));
                ribbon(q, h, before, .018f * fa, nx, ny, Paint.alpha(core, .8f * fa * fa), a, .018f * fb, mx, my, Paint.alpha(core, .8f * fb * fb));
            }
            nx = mx;
            ny = my;
            before = a;
        }
    }

    private void ribbon(Quads q, float h, int a, float aw, float anx, float any, int ac, int b, float bw, float bnx, float bny, int bc) {
        q.vertex((pathX[a] + anx * aw) * h, (pathY[a] + any * aw) * h, 0, 1, ac);
        q.vertex((pathX[a] - anx * aw) * h, (pathY[a] - any * aw) * h, 0, -1, ac);
        q.vertex((pathX[b] - bnx * bw) * h, (pathY[b] - bny * bw) * h, 0, -1, bc);
        q.vertex((pathX[b] + bnx * bw) * h, (pathY[b] + bny * bw) * h, 0, 1, bc);
    }

    /** Rings of light at the kick and when the ball meets the logo. */
    private void flashes(Canvas g, float h, Theme t) {
        Quads q = new Quads(Quads.Look.GLOW, 200);
        float quiet = Minecraft.getInstance().options.hideLightningFlash().get() ? .35f : 1;             // for people who are sensitive to flashes
        if (kicked < .35f) {
            float u = kicked / .35f, f = (1 - u) * (1 - u) * quiet;
            Lights.arc(q, kickX * h, kickY * h, (.03f + .12f * Paint.out(u)) * h, .012f * h * (1 - u), 0, 6.2832f, 40, t.accent2(), .6f * f, false);
            Lights.spot(q, (kickX - .03f) * h, (kickY + .01f) * h, .08f * h * (1 + u), 0xFFFFFF, .5f * f);
        }
        if (struck < .7f) {
            float u = struck / .7f, f = (1 - u) * (1 - u) * quiet;
            Lights.arc(q, logoX * h, logoY * h, (.05f + .62f * Paint.out(u)) * h, .035f * h * (1 - u), 0, 6.2832f, 72, t.accent(), .55f * f, false);
            Lights.arc(q, logoX * h, logoY * h, (.05f + .62f * Paint.out(u)) * h, .008f * h * (1 - u), 0, 6.2832f, 72, 0xFFFFFF, .5f * f, false);
            Lights.spot(q, logoX * h, logoY * h, .32f * h, Paint.mix(t.accent(), 0xFFFFFF, .4f), .5f * f);
        }
        q.draw(g);
    }

    /** How much has been loaded: a thread of light. */
    private void bar(Canvas g, float h, Theme t, float a) {
        if (a < .01f) return;
        Quads q = new Quads(Quads.Look.GLOW, 8);
        float half = Math.min(.26f, wide * .3f), x0 = (wide / 2 - half) * h, x1 = (wide / 2 + half) * h, at = x0 + (x1 - x0) * progress, py = .93f * h;
        Lights.strip(q, x0, py, .0024f * h, Paint.alpha(0xFFFFFF, .20f * a), x1, py, .0024f * h, Paint.alpha(0xFFFFFF, .20f * a), 0, 1);
        Lights.strip(q, x0, py, .0100f * h, Paint.alpha(t.accent(), .10f * a), at, py, .0100f * h, Paint.alpha(t.accent2(), .45f * a), 0, 1);
        Lights.strip(q, x0, py, .0034f * h, Paint.alpha(t.accent(), .9f * a), at, py, .0034f * h, Paint.alpha(Paint.mix(t.accent2(), 0xFFFFFF, .4f), a), 0, 1);
        Lights.spot(q, at, py, .022f * h, t.accent2(), .7f * a);
        Lights.spot(q, at, py, .008f * h, 0xFFFFFF, a);
        q.draw(g);
    }
}
