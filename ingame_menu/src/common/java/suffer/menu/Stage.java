package suffer.menu;

import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.IntBuffer;
import java.util.Arrays;
import org.joml.Matrix4f;
import org.joml.Vector3f;
import org.lwjgl.stb.STBImage;
import org.lwjgl.system.MemoryStack;
import org.lwjgl.system.MemoryUtil;

/**
 * Steve on his island in space, seen by a camera. The pictures are Minecraft's own, read from the game that is running. Everything is made of
 * small flat pieces that are sorted by distance; the light comes from the black hole, from the logo far away and a little from the sky.
 */
final class Stage {
    /** The logo hangs in space in front of the island. */
    static final float LOGO_Y = 8, LOGO_Z = -60, LOGO_HALF = 31;
    private static final int WIDE = 96, HIGH = 64, GRASS = 0x91BD59, X = 6, Y = 5, Z = 9, FINE = 8;
    private static final int COLD = 0x93A9DC;                                              // moonlight, the opposite of the warm light of the hole

    /** One moment of a movement, in pixels of the skin and degrees. Arms and legs swing forward with positive numbers. */
    static final class Pose {
        float x, y, turn, lean, tumble, nod, look, rightLeg, leftLeg, rightArm, leftArm, spread;
    }

    private record Part(int u, int v, int wide, int high, int deep, float bottom, Matrix4f place) {}

    private record Plant(float x, float z, float turn, float size, boolean flower) {}

    private final Tex texture;
    private final Quads[] frames;
    private final Pull pull;
    private final Vector3f p = new Vector3f();
    private Quads quads;
    private int turn;
    private Eye eye;
    private float screen, pixel;
    private float[] legs = new float[4];

    // the island
    private final int[] bx, by, bz, kind;
    private final float[] start, spin;
    private final Plant[] plants;
    /** Seconds since the island has begun to break; negative before that. */
    float broken = -1;
    /** Seconds of the wind, and how strongly the hole pulls at the grass (0 to 1). */
    float wind, storm;

    /** The light of the hole: place, strength, and the distance at which half of it is left. */
    float lightX, lightY, lightZ, light, reach;
    /** Light of the logo, of the sky, and light that shines around the edges of things in front of a bright background. */
    float moon, sky, rim;
    /** Where the bright background is on the screen, and how strongly it lights the outlines in front of it. */
    float glowX, glowY, outline;
    private final float[] hot = new float[3], cold = new float[3];

    private final float[] gx = new float[(FINE + 1) * (FINE + 1)], gy = new float[gx.length], gq = new float[gx.length];
    private final int[] gc = new int[gx.length];
    private final long[] order;

    Stage(Pull pull) throws IOException {
        this.pull = pull;
        ByteBuffer all = MemoryUtil.memCalloc(WIDE * HIGH * 4);
        try {
            copy(all, "entity/player/wide/steve", 64, 64, 0, 0);
            copy(all, "block/grass_block_side", 16, 16, 64, 0);
            copy(all, "block/grass_block_top", 16, 16, 80, 0);
            copy(all, "block/dirt", 16, 16, 64, 16);
            copy(all, "block/stone", 16, 16, 80, 16);
            copy(all, "block/short_grass", 16, 16, 64, 32);
            copy(all, "block/poppy", 16, 16, 80, 32);
            for (int j = 52; j < 60; j++) for (int i = 84; i < 92; i++) all.putInt((j * WIDE + i) * 4, -1);              // white, for lines of light
            texture = new Tex("steve and his island", WIDE, HIGH, true);
            texture.write(all);
        } finally {
            MemoryUtil.memFree(all);
        }
        frames = new Quads[] {new Quads(Quads.Look.SKIN, 4000, texture), new Quads(Quads.Look.SKIN, 4000, texture)};     // the last frame may still be on its way to the graphics card
        int n = 0;
        int[][] cells = new int[X * 2 * Y * (Z + 2)][];
        for (int y = 0; y > -Y; y--) for (int z = -2; z <= Z; z++) for (int x = -X; x < X; x++) {
            if (solid(x, y, z) && !(solid(x, y - 1, z) && solid(x, y + 1, z) && solid(x - 1, y, z) && solid(x + 1, y, z) && solid(x, y, z - 1) && solid(x, y, z + 1))) cells[n++] = new int[] {x, y, z};
        }
        bx = new int[n];
        by = new int[n];
        bz = new int[n];
        kind = new int[n];
        start = new float[n];
        spin = new float[n];
        java.util.Random random = new java.util.Random(5);
        for (int i = 0; i < n; i++) {
            bx[i] = cells[i][0];
            by[i] = cells[i][1];
            bz[i] = cells[i][2];
            kind[i] = by[i] == 0 ? 0 : by[i] > -3 && noise(bx[i], bz[i] + 7 * by[i]) < 12 ? 1 : 2;
            start[i] = .07f * (bz[i] + 1) - .05f * by[i] + .35f * random.nextFloat();              // the edge in front goes first
            spin[i] = random.nextFloat() * 2 - 1;
        }
        plants = new Plant[26];
        for (int i = 0; i < plants.length; ) {
            float x = random.nextFloat() * 8.4f - 4.2f, z = random.nextFloat() * 5.6f - 1.2f;
            boolean between = x > -2.6f && x < 1.2f && z < .5f || x > .2f && z < 1.6f || Math.abs(x) < .8f && z < 2.2f;       // Steve and the camera
            if (depth(Math.round(x), Math.round(z)) == 0 || between) continue;
            plants[i] = new Plant(x, z, random.nextFloat() * 3.14f, .75f + .3f * random.nextFloat(), i % 9 == 4);
            i++;
        }
        order = new long[n + plants.length + 6];
        for (int k = 0; k < 3; k++) {
            hot[k] = (Paint.mix(Theme.active().accent(), 0xFFFFFF, .28f) >> 16 - 8 * k & 255) / 255f;
            cold[k] = (COLD >> 16 - 8 * k & 255) / 255f;
        }
    }

    private static int noise(int x, int z) {
        int h = x * 374761393 + z * 668265263;
        return (h ^ h >>> 13) * 1274126177 >>> 28;
    }

    /** How many blocks there are below this place, 0 if the island does not reach so far. */
    private static int depth(int x, int z) {
        float ex = x / 4.6f, ez = (z - 2.7f) / 4.5f, e = ex * ex + ez * ez;
        return e >= 1 ? 0 : 1 + (int) (3.1f * (1 - e) + noise(x, z) * .06f);
    }

    private static boolean solid(int x, int y, int z) {
        return y <= 0 && -y < depth(x, z);
    }

    void close() {
        texture.close();
    }

    private static void copy(ByteBuffer to, String name, int w, int h, int x, int y) throws IOException {
        ByteBuffer from = picture(name, w, h);
        try {
            for (int j = 0; j < h; j++) for (int i = 0; i < w; i++) to.putInt(((y + j) * WIDE + x + i) * 4, from.getInt((j * w + i) * 4));
        } finally {
            STBImage.stbi_image_free(from);
        }
    }

    /** One of Minecraft's own pictures as RGBA. The caller frees it with stbi_image_free. */
    static ByteBuffer picture(String name, int w, int h) throws IOException {
        ByteBuffer file;
        try (InputStream in = Compat.vanilla("textures/" + name + ".png")) {
            byte[] b = in.readAllBytes();
            file = MemoryUtil.memAlloc(b.length).put(0, b);
        }
        try (MemoryStack stack = MemoryStack.stackPush()) {
            IntBuffer pw = stack.mallocInt(1), ph = stack.mallocInt(1), c = stack.mallocInt(1);
            ByteBuffer px = STBImage.stbi_load_from_memory(file, pw, ph, c, 4);
            if (px == null) throw new IOException(name + ": " + STBImage.stbi_failure_reason());
            if (pw.get(0) != w || ph.get(0) != h) {
                STBImage.stbi_image_free(px);
                throw new IOException(name + " has " + pw.get(0) + "x" + ph.get(0) + " pixels");
            }
            return px;
        } finally {
            MemoryUtil.memFree(file);
        }
    }

    private static float rad(float degrees) {
        return (float) Math.toRadians(degrees);
    }

    /** h is the screen height in GUI pixels. */
    void draw(Canvas g, float h, Eye eye, Pose s) {
        this.eye = eye;
        screen = h;
        pixel = Compat.pixel();
        quads = frames[turn ^= 1].clear();
        Matrix4f root = new Matrix4f().rotateY(rad(90)).scale(1 / 16f).translate(s.x, s.y, 0).rotateY(rad(s.turn)).rotateZ(rad(s.lean)).translate(0, 16, 0).rotateZ(rad(s.tumble)).translate(0, -16, 0);
        Part[] parts = {
            new Part(0, 0, 8, 8, 8, 0, new Matrix4f(root).translate(0, 24, 0).rotateY(rad(s.look)).rotateZ(rad(s.nod))),
            new Part(16, 16, 8, 12, 4, 0, new Matrix4f(root).translate(0, 12, 0)),
            new Part(40, 16, 4, 12, 4, -10, new Matrix4f(root).translate(0, 22, 6).rotateZ(rad(s.rightArm)).rotateX(rad(-s.spread))),
            new Part(32, 48, 4, 12, 4, -10, new Matrix4f(root).translate(0, 22, -6).rotateZ(rad(s.leftArm)).rotateX(rad(s.spread))),
            new Part(0, 16, 4, 12, 4, -12, new Matrix4f(root).translate(0, 12, 2).rotateZ(rad(s.rightLeg))),
            new Part(16, 48, 4, 12, 4, -12, new Matrix4f(root).translate(0, 12, -2).rotateZ(rad(s.leftLeg)))};
        for (int i = 0; i < 2; i++) {                                                            // where his feet are, for their shadow
            parts[4 + i].place.transformPosition(0, -11, 0, p);
            legs[i * 2] = p.y < .34f ? p.x : Float.NaN;
            legs[i * 2 + 1] = p.z;
        }
        int blocks = bx.length, n = 0;
        for (int i = 0; i < blocks; i++) if (!loose(i)) order[n++] = far(bx[i], by[i] - .5f, bz[i], i);
        Arrays.sort(order, 0, n);
        for (int k = 0; k < n; k++) block((int) order[k]);
        n = 0;                                                                                   // what stands on the ground is never behind it
        for (int i = 0; i < blocks; i++) if (loose(i)) {
            float t = broken - start[i];
            order[n++] = far(bx[i] + 1.1f * spin[i] * t, by[i] - .5f + 2.3f * t * t, bz[i] - 3f * t * t, i);
        }
        for (int i = 0; i < plants.length; i++) order[n++] = far(plants[i].x, .35f, plants[i].z, blocks + i);
        for (int i = 0; i < 6; i++) {
            Part a = parts[i];
            a.place.transformPosition(0, a.bottom + a.high / 2f, 0, p);
            order[n++] = far(p.x, p.y, p.z, blocks + plants.length + i);
        }
        Arrays.sort(order, 0, n);
        for (int k = 0; k < n; k++) {
            int i = (int) order[k];
            if (i < blocks) loose(i, broken - start[i]);
            else if (i < blocks + plants.length) plant(plants[i - blocks]);
            else body(parts[i - blocks - plants.length]);
        }
        quads.draw(g);
    }

    /** A number that sorts from far to near and remembers what it belongs to. */
    private long far(float x, float y, float z, int what) {
        float dx = x - eye.x, dy = y - eye.y, dz = z - eye.z;
        return (long) (Integer.MAX_VALUE - Float.floatToIntBits(dx * dx + dy * dy + dz * dz)) << 32 | what;
    }

    private boolean loose(int i) {
        return broken > start[i];
    }

    // ------------------------------------------------------------------------------------------------ what there is
    /** The sides of a block that are not hidden by its neighbours. */
    private void block(int i) {
        int x = bx[i], y = by[i], z = bz[i];
        float x0 = x - .5f, x1 = x + .5f, y0 = y - 1, z0 = z - .5f, z1 = z + .5f;
        boolean left = here(x - 1, y, z), right = here(x + 1, y, z), back = here(x, y, z - 1), front = here(x, y, z + 1), top = here(x, y + 1, z), down = here(x, y - 1, z);
        int u = kind[i] == 2 ? 80 : 64, v = kind[i] == 0 ? 0 : 16;
        if (!top) side(x0, y, z0, 1, 0, 0, 0, 0, 1, 0, 1, 0, kind[i] == 0 ? 80 : u, v, 16, 16, kind[i] == 0 ? GRASS : 0xFFFFFF, open(back, front, left, right), y == 0, false);
        if (!front) side(x0, y, z1, 1, 0, 0, 0, -1, 0, 0, 0, 1, u, v, 16, 16, 0xFFFFFF, open(top, down, left, right), false, false);
        if (!back) side(x1, y, z0, -1, 0, 0, 0, -1, 0, 0, 0, -1, u, v, 16, 16, 0xFFFFFF, open(top, down, right, left), false, false);
        if (!right) side(x1, y, z1, 0, 0, -1, 0, -1, 0, 1, 0, 0, u, v, 16, 16, 0xFFFFFF, open(top, down, front, back), false, false);
        if (!left) side(x0, y, z0, 0, 0, 1, 0, -1, 0, -1, 0, 0, u, v, 16, 16, 0xFFFFFF, open(top, down, back, front), false, false);
        if (!down) side(x0, y0, z1, 1, 0, 0, 0, 0, -1, 0, -1, 0, kind[i] == 2 ? 80 : 64, 16, 16, 16, 0xFFFFFF, open(front, back, left, right), false, false);
    }

    private static int open(boolean upper, boolean lower, boolean left, boolean right) {
        return (upper ? 0 : 1) | (lower ? 0 : 2) | (left ? 0 : 4) | (right ? 0 : 8);
    }

    /** Is there a block that has not broken off yet? */
    private boolean here(int x, int y, int z) {
        if (!solid(x, y, z)) return false;
        if (broken <= 0) return true;
        for (int i = 0; i < bx.length; i++) if (bx[i] == x && by[i] == y && bz[i] == z) return !loose(i);
        return true;
    }

    /** A block that has broken off: it rises, turns and drifts towards the hole. */
    private void loose(int i, float t) {
        Matrix4f m = new Matrix4f().translate(bx[i] + 1.1f * spin[i] * t, by[i] - .5f + 2.3f * t * t, bz[i] - 3f * t * t).rotate(4 * t * (.35f + Math.abs(spin[i])), .58f, .58f * Math.signum(spin[i]), .58f).scale(1 / 16f);
        int u = kind[i] == 2 ? 80 : 64, v = kind[i] == 0 ? 0 : 16;
        box(m, 8, -8, 8, 8, new int[][] {{u, v}, {u, v}, {u, v}, {u, v}, {kind[i] == 0 ? 80 : u, v}, {u, 16}}, 16, 16, 16, kind[i] == 0 ? GRASS : 0xFFFFFF);
    }

    private void body(Part a) {
        int s = a.deep, w = a.wide, u = a.u, v = a.v;
        box(a.place, s / 2f, a.bottom, a.bottom + a.high, w / 2f, new int[][] {{u + s, v + s}, {u + 2 * s + w, v + s}, {u, v + s}, {u + s + w, v + s}, {u + s, v}, {u + s + w, v}}, w, a.high, s, 0xFFFFFF);
    }

    /** A box around the middle of its place: half its depth along x, from bottom to top, half its width along z. Pictures: front, back, right, left, top, bottom. */
    private void box(Matrix4f m, float d, float y0, float y1, float w, int[][] uv, int wide, int high, int deep, int top) {
        float ox = m.m30(), oy = m.m31(), oz = m.m32(), xx = m.m00(), xy = m.m01(), xz = m.m02(), yx = m.m10(), yy = m.m11(), yz = m.m12(), zx = m.m20(), zy = m.m21(), zz = m.m22(), k = 1 / (float) Math.sqrt(xx * xx + xy * xy + xz * xz), t = y0 - y1;
        for (int f = 0; f < 6; f++) {
            float nx = f == 0 ? 1 : f == 1 ? -1 : 0, ny = f == 4 ? 1 : f == 5 ? -1 : 0, nz = f == 2 ? 1 : f == 3 ? -1 : 0;
            float cx = f == 0 || f == 3 ? d : -d, cy = f == 5 ? y0 : y1, cz = f == 1 || f == 3 ? -w : w;                 // the upper left corner of the picture
            float ax = f == 2 ? 2 * d : f == 3 ? -2 * d : 0, az = f == 1 ? 2 * w : f == 2 || f == 3 ? 0 : -2 * w, b1 = f >= 4 ? 2 * d : 0, b2 = f >= 4 ? 0 : t;
            side(ox + xx * cx + yx * cy + zx * cz, oy + xy * cx + yy * cy + zy * cz, oz + xz * cx + yz * cy + zz * cz,
                xx * ax + zx * az, xy * ax + zy * az, xz * ax + zz * az, xx * b1 + yx * b2, xy * b1 + yy * b2, xz * b1 + yz * b2,
                (xx * nx + yx * ny + zx * nz) * k, (xy * nx + yy * ny + zy * nz) * k, (xz * nx + yz * ny + zz * nz) * k,
                uv[f][0], uv[f][1], f == 2 || f == 3 ? deep : wide, f >= 4 ? deep : high, f == 4 ? top : 0xFFFFFF, 15, false, false);
        }
    }

    /** Two crossed pictures that sway in the wind; the hole draws them to itself. */
    private void plant(Plant a) {
        if (broken > .1f + .07f * (a.z + 1)) return;
        for (int k = 0; k < 2; k++) {
            float t = a.turn + k * 1.57f, c = (float) Math.cos(t) * a.size, s = (float) Math.sin(t) * a.size;
            side(a.x - c / 2, a.size, a.z - s / 2, c, 0, s, 0, -a.size, 0, -s / a.size, 0, c / a.size, a.flower ? 80 : 64, 32, 16, 16, a.flower ? 0xFFFFFF : GRASS, 0, false, true);
        }
    }

    // ------------------------------------------------------------------------------------------------ one flat piece
    /**
     * c is the corner at the upper left of the picture, a leads along its upper edge, b down, n points outwards. The bits 1, 2, 4 and 8 of `open`
     * say that nothing continues beyond the upper, lower, left and right edge: there the outline is softened if the next side cannot be seen.
     */
    private void side(float cx, float cy, float cz, float ax, float ay, float az, float bx, float by, float bz, float nx, float ny, float nz, int u, int v, int w, int h, int tint, int open, boolean ground, boolean plant) {
        float ex = eye.x - cx, ey = eye.y - cy, ez = eye.z - cz, facing = nx * ex + ny * ey + nz * ez;
        if (facing <= 0) {
            if (!plant) return;
            nx = -nx;
            nz = -nz;
        }
        float mx = ex - (ax + bx) / 2, my = ey - (ay + by) / 2, mz = ez - (az + bz) / 2, dist = (float) Math.sqrt(mx * mx + my * my + mz * mz);
        float la = (float) Math.sqrt(ax * ax + ay * ay + az * az), lb = (float) Math.sqrt(bx * bx + by * by + bz * bz), size = eye.lens / Math.max(dist - .5f * Math.max(la, lb), .2f) / .055f;
        int cols = Math.max(1, Math.min(FINE, (int) Math.ceil(la * size))), rows = Math.max(plant ? 3 : 1, Math.min(FINE, (int) Math.ceil(lb * size))), per = cols + 1, k = 0;
        // the same for the whole side: light from the logo, from the sky, and around the edges
        float qx = mx / dist, qy = my / dist, qz = mz / dist, lx = -cx, ly = LOGO_Y - cy, lz = LOGO_Z - cz, ll = (float) Math.sqrt(lx * lx + ly * ly + lz * lz), graze = 1 - Math.abs(nx * qx + ny * qy + nz * qz);
        float cool = moon * Math.max(0, (nx * lx + ny * ly + nz * lz) / ll) + sky * (.55f + .45f * ny) + .5f * sky * Math.max(0, nx * qx + ny * qy + nz * qz), edge = rim * graze * graze * graze * Math.max(0, -(qx * lx + qy * ly + qz * lz) / ll) * (ny > -.5f ? 1 : .2f);
        if (plant) cool = .5f * moon + sky;
        for (int j = 0; j <= rows; j++) for (int i = 0; i <= cols; i++, k++) {
            float s = (float) i / cols, t = (float) j / rows, x = cx + ax * s + bx * t, y = cy + ay * s + by * t, z = cz + az * s + bz * t;
            if (plant) {                                                                      // the tips move most
                float tip = (1 - t) * (1 - t);
                x += tip * (.05f * (float) Math.sin(wind * 1.9f + cz * 1.3f) - storm * .5f * Math.signum(cx) * Math.min(Math.abs(cx), .6f));
                z += tip * (.07f * (float) Math.sin(wind * 1.3f + cx * 2.1f) - storm * (.8f + .10f * (float) Math.sin(wind * 21 + cx * 9)));
                y -= tip * storm * .25f;
            }
            if (!eye.see(x, y, z)) {
                gq[k] = 0;
                continue;
            }
            float dx = lightX - x, dy = lightY - y, dz = lightZ - z, far = dx * dx + dy * dy + dz * dz, near = (float) Math.sqrt(far);
            float warm = light * (plant ? .55f : .06f + .94f * Math.max(0, (nx * dx + ny * dy + nz * dz) / near)) / (1 + far / (reach * reach));
            if (ground && warm > .02f) warm *= shadow(x, z);
            gq[k] = 1 / eye.far;
            pull.move(eye.atX, eye.atY);
            gx[k] = pull.atX * screen;
            gy[k] = pull.atY * screen;
            gc[k] = colour(tint, warm, cool, edge, pull.left);
        }
        for (int j = 0; j < rows; j++) for (int i = 0; i < cols; i++) {
            int a = j * per + i;
            if (gq[a] == 0 || gq[a + 1] == 0 || gq[a + per] == 0 || gq[a + per + 1] == 0) continue;
            corner(a, u, v, w, h, i, j, cols, rows);
            corner(a + per, u, v, w, h, i, j + 1, cols, rows);
            corner(a + per + 1, u, v, w, h, i + 1, j + 1, cols, rows);
            corner(a + 1, u, v, w, h, i + 1, j, cols, rows);
        }
        if (open == 0) return;
        if ((open & 1) != 0 && -(bx * ex + by * ey + bz * ez) <= 0) for (int i = 0; i < cols; i++) soften(i, i + 1, i + per, u, v, w, h, i, 0, i + 1, 0, cols, rows);
        if ((open & 2) != 0 && bx * (ex - bx) + by * (ey - by) + bz * (ez - bz) <= 0) for (int i = 0, a = rows * per; i < cols; i++) soften(a + i, a + i + 1, a + i - per, u, v, w, h, i, rows, i + 1, rows, cols, rows);
        if ((open & 4) != 0 && -(ax * ex + ay * ey + az * ez) <= 0) for (int j = 0; j < rows; j++) soften(j * per, (j + 1) * per, j * per + 1, u, v, w, h, 0, j, 0, j + 1, cols, rows);
        if ((open & 8) != 0 && ax * (ex - ax) + ay * (ey - ay) + az * (ez - az) <= 0) for (int j = 0; j < rows; j++) soften(j * per + cols, (j + 1) * per + cols, j * per + cols - 1, u, v, w, h, cols, j, cols, j + 1, cols, rows);
    }

    private void corner(int k, int u, int v, int w, int h, int i, int j, int cols, int rows) {
        vertex(gx[k], gy[k], gq[k], gc[k], u, v, w, h, i, j, cols, rows);
    }

    /** The picture has to follow the perspective, so its coordinates are divided by the distance here and multiplied again for every pixel. */
    private void vertex(float x, float y, float q, int c, int u, int v, int w, int h, int i, int j, int cols, int rows) {
        float in = .02f;
        quads.vertex(x, y, q, (u + in + (w - 2 * in) * i / cols) / WIDE * q, (v + in + (h - 2 * in) * j / rows) / HIGH * q, c, 0, 0, 0);
    }

    /** A strip of one pixel that fades out along the line from a to b, on the side away from `inside`: an outline without steps. */
    private void soften(int a, int b, int inside, int u, int v, int w, int h, int ai, int aj, int bi, int bj, int cols, int rows) {
        if (gq[a] == 0 || gq[b] == 0) return;
        float dx = gx[b] - gx[a], dy = gy[b] - gy[a], d = (float) Math.hypot(dx, dy);
        if (d < 1e-3f) return;
        float ox = -dy / d * pixel, oy = dx / d * pixel;
        if (ox * (gx[inside] - gx[a]) + oy * (gy[inside] - gy[a]) > 0) {
            ox = -ox;
            oy = -oy;
        }
        vertex(gx[a], gy[a], gq[a], gc[a], u, v, w, h, ai, aj, cols, rows);
        vertex(gx[a] + ox, gy[a] + oy, gq[a], gc[a] & 0xFFFFFF, u, v, w, h, ai, aj, cols, rows);
        vertex(gx[b] + ox, gy[b] + oy, gq[b], gc[b] & 0xFFFFFF, u, v, w, h, bi, bj, cols, rows);
        vertex(gx[b], gy[b], gq[b], gc[b], u, v, w, h, bi, bj, cols, rows);
        if (outline < .01f) return;                                                          // the light behind him shines around his edges
        float lx = glowX * screen - gx[a], ly = glowY * screen - gy[a], ll = Math.max((float) Math.hypot(lx, ly), 1), side = (ox * lx + oy * ly) / (pixel * ll), wide = -Math.min(.0036f, .035f * eye.lens * gq[a]) * screen / pixel;
        int c = Paint.alpha(Paint.mix(Theme.active().accent(), 0xFFFFFF, .45f), outline * Paint.clamp(.30f + .85f * side) * ((gc[a] >>> 24) / 255f));
        line(gx[a], gy[a], gq[a], c);
        line(gx[a] + ox * wide, gy[a] + oy * wide, gq[a], c & 0xFFFFFF);
        line(gx[b] + ox * wide, gy[b] + oy * wide, gq[b], c & 0xFFFFFF);
        line(gx[b], gy[b], gq[b], c);
    }

    private void line(float x, float y, float q, int c) {
        quads.vertex(x, y, q, 88f / WIDE * q, 56f / HIGH * q, c, 0, 0, 0);
    }

    /** His legs stand between the low light and the ground behind him. */
    private float shadow(float x, float z) {
        float dark = 0;
        for (int i = 0; i < 2; i++) {
            if (Float.isNaN(legs[i * 2])) continue;
            float lx = legs[i * 2] - lightX, lz = legs[i * 2 + 1] - lightZ, l = (float) Math.hypot(lx, lz), gx = x - lightX, gz = z - lightZ, along = (gx * lx + gz * lz) / l;
            if (l < .1f || along < l - .12f) continue;
            float beside = Math.abs(gx * lz - gz * lx) / l, half = .15f * along / l, soft = .05f + .10f * (along - l);
            dark = Math.max(dark, 1 - Paint.clamp((beside - half + soft) / (2 * soft)));
        }
        return 1 - .86f * dark;
    }

    private int colour(int tint, float warm, float cool, float edge, float left) {
        int c = 0;
        float fall = 1 - left;                                                                  // what falls becomes hot
        for (int k = 0, s = 16; k < 3; k++, s -= 8) {
            float base = (tint >> s & 255) / 255f, sum = hot[k] * (warm + edge) + cold[k] * cool, v = base * (1 - (float) Math.exp(-1.55f * sum));       // like film: bright places do not burn out
            c |= Math.round(Paint.clamp(v * (1 - .4f * fall) + hot[k] * fall * .8f) * 255) << s;
        }
        return Paint.alpha(c, Paint.clamp(left * 9));
    }
}
