package suffer.menu;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.util.Random;
import org.lwjgl.stb.STBImage;

/**
 * The opening of the game, in place of Minecraft's loading screen: a short film. While the game loads, Steve stands on an island in space, a
 * small black hole at his feet and the Mojang logo in front of him; the camera shows him from far away, over his shoulder and from the front.
 * As soon as everything is ready he kicks the hole into the logo. It swallows the logo, breaks the island, swallows him and grows into the
 * background of the title screen. A click or the space bar makes it hurry.
 *
 * <p>It only draws: what is loaded and when, is Minecraft's own business. Places on the screen are fractions of its height.
 */
final class Opening {
    /** Where the camera stands. The first three take turns while the game loads. */
    private static final int WIDE = 0, SHOULDER = 1, FACE = 2, LOW = 3, SIDE = 4, CHASE = 5, FINAL = 6;
    private static final float[] TAKES = {5.5f, 7, 5.5f};
    /** Seconds after the first cut of the kick: seen from the side, the kick, the camera follows the ball, the last shot, it meets the logo, the logo is gone, the hole starts to grow, the menu. */
    private static final float ASIDE = .95f, KICK = 1.22f, FOLLOW = 1.80f, LAST = 2.62f, HIT = 2.70f, EATEN = 3.80f, GROW = 4.0f, END = 5.1f;
    private static final float ARRIVAL = .06f;                                       // the hole comes a little too close and then moves back
    private static final float BALL = .24f, BALL_X = .2f, BALL_Z = -1.25f;
    private static final int MASK_W = 256, MASK_H = 64, STARS = 460, MOTES = 90, STREAKS = 230, PATH = 28;
    private static Opening running, finished;
    private static boolean arrived;

    private final Random random = new Random(11);
    private final Pull pull = new Pull();
    private final Eye eye = new Eye(), before = new Eye();
    private final Stage.Pose pose = new Stage.Pose();
    private final boolean[] mask = new boolean[MASK_W * MASK_H];
    private final float[] star = new float[STARS * 5], mote = new float[MOTES * 4], path = new float[PATH * 4];
    private int way;
    private Stage stage;
    private Tex logo;
    private int shot;
    private float age, take, go = -1, hold, progress, shake, faster, crumbs, kicked = 9, struck = 9;
    private float wide, logoX, logoY, logoW, logoH, x, y, r;                               // the logo and the hole on the screen
    private float ballX, ballY, ballZ;
    private boolean hurry;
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
        finished.stage.close();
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

    private static float sin(float t) {
        return (float) Math.sin(t);
    }

    private void cut(int to) {
        shot = to;
        take = 0;
        Backdrop.lights().clear();
        java.util.Arrays.fill(path, 0);
    }

    private void clock(float dt, boolean loaded) {
        age += dt;
        take += dt;
        kicked += dt;
        struck += dt;
        shake *= (float) Math.exp(-6 * dt);
        if (go < 0) {
            if (loaded && age > 1.4f && take > .9f) {
                go = 0;
                cut(LOW);
                Compat.sound("entity.warden.heartbeat", 1, .9f);
            } else if (take > TAKES[shot]) cut((shot + 1) % TAKES.length);
            return;
        }
        if (Compat.hurry()) hurry = true;
        if (hold > 0 && !hurry) {
            hold -= dt;
            return;
        }
        float last = go, slow = go > KICK - .06f && go < KICK + .16f ? .32f : 1;                // time almost stands still around the kick
        go += dt * (hurry ? 4 : slow);
        if (last < .62f && go >= .62f) Compat.sound("entity.warden.heartbeat", 1, .9f);
        if (last < ASIDE && go >= ASIDE) cut(SIDE);
        if (last < KICK && go >= KICK) {
            kicked = 0;
            hold = .09f;
            shake = Compat.effects();
            Compat.sound("entity.generic.explode", .75f, .45f);
            Compat.sound("entity.player.attack.knockback", .6f, .8f);
        }
        if (last < FOLLOW && go >= FOLLOW) {
            cut(CHASE);
            Compat.sound("item.trident.riptide_3", .7f, .5f);
        }
        if (last < LAST && go >= LAST) cut(FINAL);
        if (last < HIT && go >= HIT) {
            struck = 0;
            shake = 1.6f * Compat.effects();
            Backdrop.lights().burst(logoX, logoY, 60, .6f);
            Compat.sound("entity.warden.sonic_boom", .6f, .6f);
        }
        if (last < HIT + .5f && go >= HIT + .5f) Compat.sound("block.beacon.deactivate", .5f, .7f);
    }

    // ------------------------------------------------------------------------------------------------ the camera
    private void camera() {
        float u = take, a = age, hx = .006f * sin(a * .83f) + .004f * sin(a * 1.71f + 1), hy = .005f * sin(a * .97f + 2) + .004f * sin(a * 1.93f);        // held by hand
        hx += shake * .012f * sin(a * 67);
        hy += shake * .012f * sin(a * 81 + 1);
        switch (shot) {
            case WIDE -> look(7.4f - .24f * u, 4.4f - .05f * u, 23.5f - .62f * u, 1.7f, 1.25f, -20, 47, -1.5f + .2f * u, hx, hy);
            case SHOULDER -> look(2.35f - .08f * u, 1.55f, 7.2f - .28f * u, .95f, 1.25f, -10, 41, .6f, hx, hy);
            case FACE -> look(1.35f - .05f * u, .50f, -3.45f + .10f * u, .04f, 1.03f, .1f, 46, 3.5f - .4f * u, hx, hy);
            case LOW -> look(-1.65f + .25f * u, .36f, -2.75f + .10f * u, .12f, .92f, .5f, 47, -4 + 1.5f * u, hx, hy);
            case SIDE -> look(5.5f - .3f * u, .80f, -.80f - .45f * smooth(kicked), 0, 1.02f, -.62f - 1.1f * smooth(kicked), 37, 1.5f, hx, hy);
            case CHASE -> {
                float s = Paint.clamp((go - FOLLOW) / (LAST - FOLLOW)), back = mix(3.4f, 2.5f, smooth(s));
                float dx = 0, dy = Stage.LOGO_Y - 2, dz = Stage.LOGO_Z + 6, d = (float) Math.sqrt(dy * dy + dz * dz);
                look(ballX - dx / d * back + .35f * sin(s * 5), ballY - dy / d * back + .62f, ballZ - dz / d * back, ballX * .4f, mix(ballY, Stage.LOGO_Y, .55f), mix(ballZ, Stage.LOGO_Z, .55f), mix(54, 86, s * s), 9 * sin(s * 3.4f), hx + .010f * s * sin(a * 47), hy + .010f * s * sin(a * 59));
            }
            default -> look(4.8f - .15f * u, 3.0f, 22.5f - .8f * u, 1.3f, -2.6f, -60, 43, -1.6f + .5f * u, hx, hy);
        }
    }

    private void look(float px, float py, float pz, float tx, float ty, float tz, float angle, float roll, float hx, float hy) {
        float d = (float) Math.sqrt((tx - px) * (tx - px) + (ty - py) * (ty - py) + (tz - pz) * (tz - pz));
        eye.look(px, py, pz, tx + hx * d, ty + hy * d, tz, angle, roll, wide);
    }

    // ------------------------------------------------------------------------------------------------ Steve
    /** He stands there and breathes, looks up to the logo and down to the ball. */
    private void wait(float t) {
        Stage.Pose s = pose;
        float down = smooth(1.6f * sin(t * .85f - (shot == FACE ? 1.2f : 2.4f)) + .3f), breath = sin(t * 1.9f);
        s.x = s.y = s.tumble = 0;
        s.turn = 0;
        s.lean = -1 + .6f * breath;
        s.nod = mix(13, -34, down);
        s.look = 5 * sin(t * .6f);
        s.rightLeg = 7;
        s.leftLeg = -6;
        s.rightArm = -4 + 2 * breath;
        s.leftArm = 5 - 2 * breath;
        s.spread = 5 + 1.2f * breath;
    }

    /** The step back, the run-up and the kick; t = .66 is the moment he meets the ball. */
    private void kick(float t) {
        Stage.Pose s = pose;
        s.x = key(t, 0, 0, .34f, -13, .49f, -13, .66f, 8, .90f, 10, 1.35f, 8);
        s.y = key(t, 0, 0, .44f, 0, .60f, 2.2f, .74f, 1, .90f, 0);
        s.turn = key(t, 0, 0, .5f, 10, .7f, -12, 1, -6);
        s.tumble = 0;
        s.lean = key(t, 0, 0, .34f, 13, .49f, 16, .66f, -4, .86f, 18, 1.3f, 4);
        s.rightLeg = key(t, 0, 7, .16f, -14, .36f, -58, .52f, -78, .78f, 104, 1.0f, 78, 1.4f, 20);
        s.leftLeg = key(t, 0, -6, .12f, 24, .25f, -14, .38f, 8, .54f, 22, .68f, -22, .9f, -14, 1.3f, -4);
        s.rightArm = key(t, 0, 0, .36f, 44, .52f, 56, .70f, -40, .88f, -66, 1.2f, -20);
        s.leftArm = key(t, 0, 0, .36f, -52, .52f, -66, .70f, 40, .88f, 84, 1.2f, 30);
        s.spread = key(t, 0, 6, .45f, 38, .88f, 34, 1.3f, 16);
        s.nod = key(t, 0, -30, .40f, -26, .66f, -24, 1.0f, 16);
        s.look = 0;
    }

    /** He watches what he has done, shields his face, and is lifted off his feet. */
    private void watch(float t) {
        Stage.Pose s = pose;
        float shock = smooth((t - .06f) / .16f), up = Math.max(0, t - .72f), wild = smooth(up / .3f);
        s.x = 8 - 5 * shock + 26 * up * up;
        s.y = 26 * up * up;
        s.turn = -10 * shock;
        s.lean = 9 * shock * (1 - wild);
        s.tumble = -70 * up * up - 25 * up;
        s.nod = 12;
        s.look = 0;
        s.rightLeg = mix(16, 34 * sin(t * 13), wild);
        s.leftLeg = mix(-12, -34 * sin(t * 13), wild);
        s.leftArm = mix(mix(6, 128, shock), 150 + 26 * sin(t * 15), wild);
        s.rightArm = mix(mix(-6, -28, shock), 150 - 26 * sin(t * 15 + 1), wild);
        s.spread = mix(mix(9, 24, shock), 34, wild);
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
        Compat.fill(g, width, height, 0xFF010103);
        if (!Backdrop.prepare(go >= KICK ? dt : 0)) return false;                       // the first image of the video is still being unpacked
        if (stage == null) load();
        wide = width / h;
        clock(dt, loaded);
        progress = Math.max(progress, Paint.ease(progress, loaded ? 1 : part, 5, dt));
        ball();
        camera();
        Theme t = Theme.active();
        Lights l = Backdrop.lights();
        eye.see(0, Stage.LOGO_Y, Stage.LOGO_Z);
        boolean faced = shot != FACE && shot != LOW && shot != SIDE;                    // is the logo in front of the camera?
        logoX = eye.atX;
        logoY = eye.atY;
        logoW = Stage.LOGO_HALF * eye.lens / eye.far;
        logoH = logoW / 4;
        boolean ballSeen = eye.see(ballX, ballY, ballZ);
        x = eye.atX;
        y = eye.atY;
        r = BALL * eye.lens / eye.far;
        float full = 0, exposure = 1.1f + .08f * l.energy(), shade = 0, roll = age * .7f, v = go - HIT, open = 0;
        pull.reach = shot == FINAL ? pull.reach : 0;
        if (shot == FINAL) {                                                             // the hole is in front of everything now: what follows happens on the screen
            float s = Paint.clamp((go - LAST) / (HIT - LAST));
            x = logoX;
            y = logoY + (v < 0 ? .05f * (1 - s) : .012f * (float) (Math.exp(-6 * v) * Math.sin(22 * v)));
            r = v < 0 ? .020f * s : .024f + .078f * smooth(v / .95f) + .035f * smooth((go - EATEN + .1f) / .5f);
            roll = (1 - smooth(v / .8f)) * 2.4f;
            float was = pull.reach, late = Math.max(0, go - EATEN);
            pull.reach = v <= 0 ? 0 : Math.min(1.9f, 1.06f * logoW * (float) Math.pow(v / (EATEN - HIT), 1.7) + 3.6f * late * late);
            faster = dt > 0 ? (pull.reach - was) / dt : 0;
        }
        pull.x = x;
        pull.y = y;
        if (go >= GROW) {
            float q = Paint.clamp((go - GROW) / (END - GROW)), k = q < .5f ? 4 * q * q * q : 1 - 4 * (1 - q) * (1 - q) * (1 - q);
            Backdrop.place(width, height, 1 + ARRIVAL);
            boolean title = Compat.title();
            x = mix(x, Backdrop.holeX() / h, k);
            y = mix(y, Backdrop.holeY() / h, k);
            r = (float) Math.exp(mix((float) Math.log(r), (float) Math.log(Backdrop.holeR() / h), k));
            full = smooth((q - .30f) / .66f);
            exposure = mix(exposure, title ? 1 : .64f, smooth(q * 1.6f));
            shade = title ? .74f * full : 0;
            open = smooth((q - .35f) / .6f);
        }

        sky(g, h, t);
        if (faced && pull.reach < pull.distance(logoX - logoW, logoY - logoH) + .05f) {
            rays(g, h, t);
            logo(g, h);
        }
        light();
        if (shot != CHASE && go < GROW + .7f) stage.draw(g, h, eye, pose);
        Quads q = new Quads(Quads.Look.GLOW, 400);
        dust(q, h, t);
        trail(q, h, dt, t);
        if (ballSeen || shot == FINAL) {
            float beat = go < 0 ? 1 + .10f * sin(age * 3.1f) : 1;
            Lights.spot(q, x * h, y * h, r * 6 * h, t.accent(), .26f * beat * (1 - full));
            flare(q, x * h, y * h, (shot == FINAL ? .5f + 4 * r : 3.8f * r + .10f) * h, (.05f * r + .0016f) * h, t.accent(), .55f * (1 - full));
        }
        q.draw(g);
        if (ballSeen || shot == FINAL) Backdrop.orb(g, width, height, x * h, y * h, r * h, roll, full, exposure, shade, 1);
        crumble(l, dt, v);
        l.pointer(Backdrop.mouseX() / h, Backdrop.mouseY() / h, dt);
        if (ballSeen || shot == FINAL) l.step(dt, x, y, r, wide);
        l.draw(g, h, x, y, r, 1 - .45f * smooth((go - EATEN) / .6f) * (1 - full));
        flashes(g, h, t);
        film(g, width, height, open);
        if (go < ASIDE) bar(g, h, t, smooth(age / 1.5f) * (1 - smooth(go / .5f)));
        before.look(eye.x, eye.y, eye.z, eye.x, eye.y, eye.z - 1, 50, 0, wide);
        if (go < END) return false;
        Backdrop.arrive(ARRIVAL);
        arrived = true;
        running = null;
        finished = this;
        return true;
    }

    /** Where the ball is and what Steve does. */
    private void ball() {
        ballX = BALL_X;
        ballY = .36f + .035f * sin(age * 1.7f);
        ballZ = BALL_Z;
        if (go < 0) wait(age);
        else if (go < ASIDE) kick(mix(.06f, .47f, go / ASIDE));
        else if (go < LAST) kick(go < KICK ? mix(.47f, .66f, (go - ASIDE) / (KICK - ASIDE)) : .66f + (go - KICK));
        else watch(go - HIT);
        float u = go - KICK;
        if (u <= 0) return;
        ballY += 1.0f * u + 1.6f * u * u;                                               // it starts slowly for the eye and then races away
        ballZ -= 2.2f * u + 13 * u * u * u;
        if (go < FOLLOW) return;
        float s = Paint.clamp((go - FOLLOW) / (LAST - FOLLOW)), k = (float) Math.pow(s, 1.45);
        ballX = .1f * (1 - k);
        ballY = mix(2, Stage.LOGO_Y, k);
        ballZ = mix(-7, Stage.LOGO_Z + 3, k);
    }

    private void light() {
        stage.wind = age;
        stage.storm = go < HIT ? 0 : smooth((go - HIT - .05f) / .7f);
        stage.broken = go - HIT - .5f;
        stage.lightX = ballX;
        stage.lightY = ballY;
        stage.lightZ = ballZ;
        stage.reach = 1.7f;
        stage.light = (2.1f + .5f * progress) * (1 + .06f * sin(age * 7) + .04f * sin(age * 11));
        stage.moon = shot == FACE || shot == LOW ? .16f : .30f;
        stage.sky = .085f;
        stage.rim = 1.1f;
        stage.glowX = shot == FACE || shot == LOW || shot == SIDE ? x : logoX;
        stage.glowY = shot == FACE || shot == LOW || shot == SIDE ? y : logoY;
        stage.outline = shot == WIDE ? .55f : shot == SHOULDER ? .75f : shot == SIDE ? .35f : .22f;
        if (kicked < .5f) stage.light += 5 * (1 - kicked / .5f) * (Compat.calm() ? .3f : 1);
        if (shot != FINAL) return;
        stage.lightX = 0;
        stage.lightY = Stage.LOGO_Y;
        stage.lightZ = Stage.LOGO_Z;
        stage.reach = 400;
        stage.light = .5f + 14 * r;
        stage.rim = 1.5f + 16 * r;
        stage.moon = .25f;
        stage.glowX = x;
        stage.glowY = y;
        stage.outline = Paint.clamp(.45f + 6 * r);
    }

    private void load() throws IOException {
        stage = new Stage(pull);
        ByteBuffer px = Stage.picture("gui/title/mojangstudios", 512, 512);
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
            float up = random.nextFloat() * 1.9f - .9f, a = random.nextFloat() * 6.2832f, flat = (float) Math.sqrt(Math.max(0, 1 - up * up)), s = random.nextFloat();
            star[i * 5] = flat * (float) Math.cos(a);
            star[i * 5 + 1] = up;
            star[i * 5 + 2] = flat * (float) Math.sin(a);
            star[i * 5 + 3] = .0013f + .0040f * s * s * s;
            star[i * 5 + 4] = .18f + .6f * random.nextFloat();
        }
        for (int i = 0; i < MOTES; i++) {
            mote[i * 4] = random.nextFloat() * 11 - 5.5f;
            mote[i * 4 + 1] = random.nextFloat() * 4.5f;
            mote[i * 4 + 2] = random.nextFloat() * 13 - 6;
            mote[i * 4 + 3] = random.nextFloat();
        }
        Backdrop.ink();                                                               // the menu needs it at the end
    }

    // ------------------------------------------------------------------------------------------------ space
    private void sky(Canvas g, float h, Theme t) {
        Quads q = new Quads(Quads.Look.GLOW, STARS + 8);
        cloud(q, h, -.75f, .10f, -1, .95f, t.deep(), .34f);
        cloud(q, h, .95f, .30f, -1, .80f, t.deep(), .22f);
        cloud(q, h, .05f, .20f, -1, 1.10f, t.accent(), .075f);
        cloud(q, h, .55f, -.35f, -1, .8f, 0x35508F, .16f);
        cloud(q, h, -.5f, .25f, 1, .95f, t.deep(), .30f);
        cloud(q, h, .7f, .05f, 1, .85f, 0x35508F, .22f);
        cloud(q, h, -1, .06f, -.75f, .75f, t.deep(), .30f);
        cloud(q, h, -1, .02f, .45f, .80f, 0x35508F, .26f);
        float soft = shot == FACE || shot == LOW ? 2.6f : shot == SIDE ? 1.8f : 1;                    // out of focus behind something near
        for (int i = 0; i < STARS; i++) {
            int k = i * 5;
            if (!eye.seeSky(star[k], star[k + 1], star[k + 2])) continue;
            pull.move(eye.atX, eye.atY);
            float light = star[k + 4] * (.75f + .25f * sin(age * (1 + 2 * star[k + 4]) + i)) * Paint.clamp(pull.left * 6) / (soft * soft) * (soft > 1 ? 2.2f : 1);
            if (light < .01f || pull.atX < -.1f || pull.atX > wide + .1f || pull.atY < -.1f || pull.atY > 1.1f) continue;
            Lights.spot(q, pull.atX * h, pull.atY * h, star[k + 3] * h * 1.5f * soft, i % 5 == 0 ? t.accent2() : i % 7 == 0 ? 0xA9C1FF : 0xFFFFFF, light);
        }
        q.draw(g);
    }

    private void cloud(Quads q, float h, float dx, float dy, float dz, float size, int color, float a) {
        if (eye.seeSky(dx, dy, dz)) Lights.spot(q, eye.atX * h, eye.atY * h, size * eye.lens * h, color, a);
    }

    /** Light that falls past the logo. */
    private void rays(Canvas g, float h, Theme t) {
        Quads q = new Quads(Quads.Look.GLOW, 60);
        float gone = 1 - smooth(pull.reach / Math.max(logoW, .1f)), a = .085f * gone * (shot == CHASE ? .6f : 1);
        if (a < .004f) return;
        for (int i = 0; i < 22; i++) {
            float w = i * 2.39996f + .03f * age * (i % 2 == 0 ? 1 : -1), c = (float) Math.cos(w), s = sin(w), l = logoW * (.9f + .9f * (i * 7 % 10) / 10f), p = a * (.45f + .55f * sin(i * 3.7f + age * .5f)), wx = .10f * logoW, x0 = logoX + c * logoW * .35f, y0 = logoY + s * logoH * .6f;
            if (p <= 0) continue;
            q.vertex((x0 - s * wx) * h, (y0 + c * wx) * h, 0, 1, Paint.alpha(t.accent(), p));
            q.vertex((x0 + s * wx) * h, (y0 - c * wx) * h, 0, -1, Paint.alpha(t.accent(), p));
            q.vertex((logoX + c * l + s * wx * 3) * h, (logoY + s * l - c * wx * 3) * h, 0, -1, Paint.alpha(t.accent(), 0));
            q.vertex((logoX + c * l - s * wx * 3) * h, (logoY + s * l + c * wx * 3) * h, 0, 1, Paint.alpha(t.accent(), 0));
        }
        flare(q, logoX * h, logoY * h, logoW * 1.7f * h, logoH * 2.6f * h, t.accent(), .30f * gone);
        q.draw(g);
    }

    /** A soft streak across the picture, like in the lens of a film camera. */
    private static void flare(Quads q, float cx, float cy, float w, float h, int rgb, float a) {
        int c = Paint.alpha(rgb, a);
        q.vertex(cx - w, cy - h, -1, -1, c);
        q.vertex(cx - w, cy + h, -1, 1, c);
        q.vertex(cx + w, cy + h, 1, 1, c);
        q.vertex(cx + w, cy - h, 1, -1, c);
    }

    /** The logo; its shader does the same as {@link Pull}. */
    private void logo(Canvas g, float h) {
        float room = .09f, far = pull.reach <= 0 ? 0 : Math.max(pull.distance(logoX - logoW, logoY - logoH), pull.distance(logoX + logoW, logoY + logoH));
        float x0 = Math.max(-.1f, Math.min(logoX - logoW - room, x - far)), x1 = Math.min(wide + .1f, Math.max(logoX + logoW + room, x + far)), y0 = Math.max(-.1f, Math.min(logoY - logoH - room, y - far * Pull.FLAT)), y1 = Math.min(1.1f, Math.max(logoY + logoH + room, y + far * Pull.FLAT));
        if (x1 <= x0 || y1 <= y0) return;
        float blur = shot == SHOULDER ? .0045f : shot == CHASE ? .003f : 0, glow = shot == CHASE ? .35f : .5f;
        int c = Paint.alpha(Theme.active().accent(), 1), at = Quads.pair(Math.round((logoX - x) * 5000), Math.round((logoY - y) * 5000)), size = Quads.pair(Math.round(Math.min(logoW, 6) * 5000), Math.round(Math.min(logoH, 6) * 5000));
        int more = Math.round(Math.min(r, .5f) * 254) | Math.round(blur * 10 * 127) << 8 | Math.round(glow * 127) << 16;
        Quads q = new Quads(Quads.Look.LOGO, 1, logo);
        q.vertex(x0 * h, y0 * h, pull.reach, x0 - x, y0 - y, c, at, size, more);
        q.vertex(x0 * h, y1 * h, pull.reach, x0 - x, y1 - y, c, at, size, more);
        q.vertex(x1 * h, y1 * h, pull.reach, x1 - x, y1 - y, c, at, size, more);
        q.vertex(x1 * h, y0 * h, pull.reach, x1 - x, y0 - y, c, at, size, more);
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
                l.add(ax, ay, dx * limit, dy * limit, .0010f + .0018f * random.nextFloat(), .5f + .5f * random.nextFloat(), random.nextFloat());
                break;
            }
        }
    }

    /** Dust in the light of the ball. When the camera races after it, every grain becomes a line. */
    private void dust(Quads q, float h, Theme t) {
        for (int i = 0; i < (shot == CHASE ? STREAKS : MOTES); i++) {
            int k = i % MOTES * 4;
            float s = mote[k + 3], mx, my, mz;
            if (shot == CHASE) {                                                              // a tunnel around its way
                float a = s * 40 + i, d = .9f + 4.2f * ((i * 37) % 23) / 23f, along = -4 - ((i * 0.618034f * 60 + s * 9) % 56);
                float up = mix(2, Stage.LOGO_Y, (along + 7) / (Stage.LOGO_Z + 10));
                mx = d * (float) Math.cos(a);
                my = up + d * sin(a);
                mz = along;
                if (!eye.see(mx, my, mz)) continue;
                float ax = eye.atX, ay = eye.atY, near = eye.far, tail = 1.5f + 5.5f * smooth((go - FOLLOW) / .45f);
                if (near > 34 || !eye.see(mx, my - .17f * tail, mz - tail)) continue;
                float dx = eye.atX - ax, dy = eye.atY - ay, d2 = (float) Math.hypot(dx, dy), w = Math.min(.011f, .013f * eye.lens / near);
                if (d2 < 1e-4f) continue;
                int c = i % 3 == 0 ? t.accent2() : i % 3 == 1 ? t.accent() : 0xFFFFFF;
                Lights.strip(q, ax * h, ay * h, w * h, Paint.alpha(c, .95f * Paint.clamp((34 - near) / 14)), eye.atX * h, eye.atY * h, w * h * .3f, Paint.alpha(c, 0), -dy / d2, dx / d2);
                continue;
            }
            mx = mote[k] + .35f * sin(age * .31f + s * 20);
            my = (mote[k + 1] + age * .06f * (.4f + s)) % 4.5f;
            mz = mote[k + 2] + .30f * sin(age * .27f + s * 33);
            if (!eye.see(mx, my, mz) || eye.far > 16) continue;
            float dx = mx - ballX, dy = my - ballY, dz = mz - ballZ, lit = 1 / (1 + (dx * dx + dy * dy + dz * dz) / 5), soft = Math.max(1, 1.7f / eye.far);
            pull.move(eye.atX, eye.atY);
            Lights.spot(q, pull.atX * h, pull.atY * h, (.011f + .012f * s) * eye.lens / eye.far * h * soft, s < .5f ? t.accent2() : t.accent(), (shot == FINAL ? .25f : .07f + .75f * lit) / (soft * soft) * pull.left);
        }
    }

    /** The way the ball has taken, as light. */
    private void trail(Quads q, float h, float dt, Theme t) {
        for (int i = 0; i < PATH; i++) path[i * 4 + 3] += dt;
        if (go >= KICK && go < LAST) {
            way = (way + 1) % PATH;
            path[way * 4] = ballX;
            path[way * 4 + 1] = ballY;
            path[way * 4 + 2] = ballZ;
            path[way * 4 + 3] = 0;
        }
        if (go < KICK || go > LAST) return;
        float life = .5f, px = 0, py = 0, pw = 0, pf = 0, nx = 0, ny = 0;
        int core = Paint.mix(t.accent2(), 0xFFFFFF, .5f), last = -1;
        for (int k = 0; k < PATH; k++) {
            int i = (way - k + PATH) % PATH, a = i * 4;
            if (path[a + 3] > life || last >= 0 && path[a + 3] <= path[last * 4 + 3] || path[a + 2] == 0 || !eye.see(path[a], path[a + 1], path[a + 2])) break;
            float ax = eye.atX, ay = eye.atY, f = 1 - path[a + 3] / life, w = Math.min(.20f, BALL * eye.lens / eye.far) * f;
            if (last >= 0) {
                float dx = px - ax, dy = py - ay, d = (float) Math.hypot(dx, dy), mx = d < 1e-5f ? nx : -dy / d, my = d < 1e-5f ? ny : dx / d;
                if (k == 1) {
                    nx = mx;
                    ny = my;
                }
                ribbon(q, h, px, py, pw, nx, ny, Paint.alpha(t.accent(), .42f * pf * pf), ax, ay, w, mx, my, Paint.alpha(t.accent(), .42f * f * f));
                ribbon(q, h, px, py, pw * .3f, nx, ny, Paint.alpha(core, .6f * pf * pf), ax, ay, w * .3f, mx, my, Paint.alpha(core, .6f * f * f));
                nx = mx;
                ny = my;
            }
            px = ax;
            py = ay;
            pw = w;
            pf = f;
            last = i;
        }
    }

    /** Neighbours share their corners, so there is no gap in a curve. */
    private static void ribbon(Quads q, float h, float ax, float ay, float aw, float anx, float any, int ac, float bx, float by, float bw, float bnx, float bny, int bc) {
        q.vertex((ax + anx * aw) * h, (ay + any * aw) * h, 0, 1, ac);
        q.vertex((ax - anx * aw) * h, (ay - any * aw) * h, 0, -1, ac);
        q.vertex((bx - bnx * bw) * h, (by - bny * bw) * h, 0, -1, bc);
        q.vertex((bx + bnx * bw) * h, (by + bny * bw) * h, 0, 1, bc);
    }

    /** The kick sends a ring over the ground; the logo is hit with a flash. */
    private void flashes(Canvas g, float h, Theme t) {
        Quads q = new Quads(Quads.Look.GLOW, 240);
        float quiet = Compat.calm() ? .3f : 1;                                              // for people who are sensitive to flashes
        if (kicked < .7f && shot == SIDE) {
            float u = kicked / .7f, f = (1 - u) * (1 - u) * quiet, size = .3f + 2.6f * Paint.out(u), px = 0, py = 0, qx = 0, qy = 0;
            int c = Paint.alpha(t.accent2(), .6f * f);
            boolean had = false;
            for (int k = 0; k <= 64; k++) {                                                  // a flat band on the ground, seen in perspective
                float a = k * 6.2832f / 64, cx = (float) Math.cos(a), cz = sin(a), in = size - .09f, out = size + .09f;
                boolean ok = eye.see(BALL_X + in * cx, .03f, BALL_Z + .2f + in * cz);
                float ax = eye.atX * h, ay = eye.atY * h;
                ok &= eye.see(BALL_X + out * cx, .03f, BALL_Z + .2f + out * cz);
                float bx = eye.atX * h, by = eye.atY * h;
                if (ok && had) {
                    q.vertex(px, py, 0, -1, c);
                    q.vertex(ax, ay, 0, -1, c);
                    q.vertex(bx, by, 0, 1, c);
                    q.vertex(qx, qy, 0, 1, c);
                }
                had = ok;
                px = ax;
                py = ay;
                qx = bx;
                qy = by;
            }
            if (eye.see(BALL_X, .34f, BALL_Z + .22f)) {
                float cx = eye.atX * h, cy = eye.atY * h;
                flare(q, cx, cy, (.5f + .5f * u) * h, .010f * h * (1 - u), 0xFFFFFF, .9f * f);
                flare(q, cx, cy, .9f * h, .035f * h * (1 - u), t.accent(), .7f * f);
                Lights.spot(q, cx, cy, .22f * h, Paint.mix(t.accent(), 0xFFFFFF, .5f), .7f * f);
            }
        }
        if (struck < .9f) {
            float u = struck / .9f, f = (1 - u) * (1 - u) * quiet;
            Lights.arc(q, logoX * h, logoY * h, (.03f + .85f * Paint.out(u)) * h, .045f * h * (1 - u), 0, 6.2832f, 80, t.accent(), .5f * f, false);
            Lights.arc(q, logoX * h, logoY * h, (.03f + .85f * Paint.out(u)) * h, .007f * h * (1 - u), 0, 6.2832f, 80, 0xFFFFFF, .5f * f, false);
            flare(q, logoX * h, logoY * h, 1.3f * h, .018f * h * (1 - u), 0xFFFFFF, .9f * f);
            flare(q, logoX * h, logoY * h, 1.5f * h, .09f * h * (1 - u), t.accent(), .7f * f);
            Lights.spot(q, logoX * h, logoY * h, .5f * h, Paint.mix(t.accent(), 0xFFFFFF, .4f), .8f * f);
        }
        q.draw(g);
    }

    /** Dark bars like in the cinema, darker corners and a little grain. They open for the menu. */
    private void film(Canvas g, int width, int height, float open) {
        float bars = bars() * (1 - open), dark = Math.max(1 - smooth(age / 1.3f), 0), blink = go >= 0 || take > .10f || age < 1 ? 0 : 1 - take / .10f;
        int c = channel(.62f * (1 - open)) << 16 | channel(bars * 4) << 8 | channel(.03f * (1 - open)) | channel(Math.max(dark, .7f * blink)) << 24;
        Quads q = new Quads(Quads.Look.FILM, 1);
        float grain = age * 24 % 61;
        q.vertex(0, 0, grain, 0, 0, c, 0, 0, 0);
        q.vertex(0, height, grain, 0, 1, c, 0, 0, 0);
        q.vertex(width, height, grain, 1, 1, c, 0, 0, 0);
        q.vertex(width, 0, grain, 1, 0, c, 0, 0, 0);
        q.draw(g);
    }

    private static int channel(float v) {
        return Math.round(Paint.clamp(v) * 255);
    }

    private float bars() {
        return Math.max(.035f, Math.min(.13f, (1 - wide / 2.39f) / 2));
    }

    /** How much has been loaded: a thread of light in the lower bar. */
    private void bar(Canvas g, float h, Theme t, float a) {
        if (a < .01f) return;
        Quads q = new Quads(Quads.Look.GLOW, 8);
        float half = Math.min(.30f, wide * .3f), x0 = (wide / 2 - half) * h, x1 = (wide / 2 + half) * h, at = x0 + (x1 - x0) * progress, py = (1 - bars() / 2) * h;
        Lights.strip(q, x0, py, .0016f * h, Paint.alpha(0xFFFFFF, .20f * a), x1, py, .0016f * h, Paint.alpha(0xFFFFFF, .20f * a), 0, 1);
        Lights.strip(q, x0, py, .0080f * h, Paint.alpha(t.accent(), .08f * a), at, py, .0080f * h, Paint.alpha(t.accent2(), .35f * a), 0, 1);
        Lights.strip(q, x0, py, .0024f * h, Paint.alpha(t.accent(), .8f * a), at, py, .0024f * h, Paint.alpha(Paint.mix(t.accent2(), 0xFFFFFF, .4f), .95f * a), 0, 1);
        Lights.spot(q, at, py, .018f * h, t.accent2(), .6f * a);
        Lights.spot(q, at, py, .006f * h, 0xFFFFFF, a);
        q.draw(g);
    }
}
