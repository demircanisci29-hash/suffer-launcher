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
 * Steve on a small floating island. The pictures are Minecraft's own, read from the game that is running. Lengths of the model are pixels of a
 * skin (a block has 16): x is the direction he looks, y is up, z is his right hand. The light comes from the black hole, wherever it is.
 */
final class Figure {
    static final float PIXEL = .0078f;                                                  // of the screen height
    private static final int WIDE = 96, HIGH = 64;
    private static final float YAW_C = (float) Math.cos(Math.toRadians(32)), YAW_S = (float) Math.sin(Math.toRadians(32)), TILT_C = (float) Math.cos(Math.toRadians(18)), TILT_S = (float) Math.sin(Math.toRadians(18));
    /** x, y (top) and z of the island's blocks and their kind: 0 grass, 1 dirt, 2 stone. Back to front. */
    private static final int[][] BLOCKS = {{-12, -32, -2, 2}, {-12, -16, -18, 1}, {4, -16, -18, 1}, {-12, -16, -2, 1}, {4, -16, -2, 1}, {-28, 0, -18, 0}, {-12, 0, -18, 0}, {4, 0, -18, 0}, {-28, 0, -2, 0}, {-12, 0, -2, 0}, {4, 0, -2, 0}, {20, 0, -2, 0}};
    private static final int GRASS = 0x91BD59;

    /** One moment of a movement, in pixels and degrees. Arms and legs swing forward with positive numbers. */
    static final class Pose {
        float x, y, turn, lean, nod, look, rightLeg, leftLeg, rightArm, leftArm, spread;
    }

    private record Part(int u, int v, int wide, int high, int deep, float bottom, Matrix4f place) {}

    private final Tex texture;
    private final Quads[] frames;                                                       // the last frame may still be on its way to the graphics card
    private Quads quads;
    private int turn;
    private final Pull pull;
    private final Vector3f p = new Vector3f(), n = new Vector3f();
    private float groundX, groundY, screen, holeX, holeY, power, shown, shadowX, shadowZ, shadow;
    private float[] vx = new float[64], vy = new float[64];
    private int[] vc = new int[64];
    /** Result of {@link #project}. */
    float outX, outY;

    Figure(Pull pull) throws IOException {
        this.pull = pull;
        ByteBuffer all = MemoryUtil.memCalloc(WIDE * HIGH * 4);
        try {
            copy(all, "entity/player/wide/steve", 64, 64, 0, 0);
            copy(all, "block/grass_block_side", 16, 16, 64, 0);
            copy(all, "block/grass_block_top", 16, 16, 80, 0);
            copy(all, "block/dirt", 16, 16, 64, 16);
            copy(all, "block/stone", 16, 16, 80, 16);
            texture = new Tex("steve and his island", WIDE, HIGH, true);
            texture.write(all);
        } finally {
            MemoryUtil.memFree(all);
        }
        frames = new Quads[] {new Quads(Quads.Look.SKIN, 900, texture), new Quads(Quads.Look.SKIN, 900, texture)};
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

    /** Where a point of the model is on the screen. (gx, gy) is the ground under Steve. */
    void project(float gx, float gy, float x, float y, float z) {
        float across = x * YAW_C - z * YAW_S, near = x * YAW_S + z * YAW_C;
        outX = gx + across * PIXEL;
        outY = gy - (y * TILT_C - near * TILT_S) * PIXEL;
    }

    /**
     * @param power brightness of the hole's light
     * @param shown 0 is dark: transparent boxes would shine through each other
     * @param h     screen height in GUI pixels
     */
    void draw(Canvas g, float h, float gx, float gy, float hx, float hy, float power, float shown, Pose s) {
        groundX = gx;
        groundY = gy;
        screen = h;
        holeX = hx;
        holeY = hy;
        this.power = power;
        this.shown = shown;
        shadowX = s.x;
        shadowZ = 0;
        shadow = .55f / (1 + s.y * .12f);
        quads = frames[turn ^= 1].clear();
        Matrix4f here = new Matrix4f();
        for (int[] b : BLOCKS) block(b, here);
        shadow = 0;
        Matrix4f root = new Matrix4f().translate(s.x, s.y, 0).rotateY(rad(s.turn)).rotateZ(rad(s.lean));
        Part[] parts = {
            new Part(0, 0, 8, 8, 8, 0, new Matrix4f(root).translate(0, 24, 0).rotateY(rad(s.look)).rotateZ(rad(s.nod))),
            new Part(16, 16, 8, 12, 4, 0, new Matrix4f(root).translate(0, 12, 0)),
            new Part(40, 16, 4, 12, 4, -10, new Matrix4f(root).translate(0, 22, 6).rotateZ(rad(s.rightArm)).rotateX(rad(-s.spread))),
            new Part(32, 48, 4, 12, 4, -10, new Matrix4f(root).translate(0, 22, -6).rotateZ(rad(s.leftArm)).rotateX(rad(s.spread))),
            new Part(0, 16, 4, 12, 4, -12, new Matrix4f(root).translate(0, 12, 2).rotateZ(rad(s.rightLeg))),
            new Part(16, 48, 4, 12, 4, -12, new Matrix4f(root).translate(0, 12, -2).rotateZ(rad(s.leftLeg)))};
        Arrays.sort(parts, (a, b) -> Float.compare(depth(a), depth(b)));
        for (Part part : parts) body(part);
        quads.draw(g);
    }

    private static float rad(float degrees) {
        return (float) Math.toRadians(degrees);
    }

    private float depth(Part a) {
        a.place.transformPosition(0, a.bottom + a.high / 2f, 0, p);
        return (p.x * YAW_S + p.z * YAW_C) * TILT_C + p.y * TILT_S;
    }

    /** A box of the skin with its six sides. */
    private void body(Part a) {
        float d = a.deep / 2f, w = a.wide / 2f, y0 = a.bottom, y1 = y0 + a.high;
        int u = a.u, v = a.v, s = a.deep, rows = a.high / 4, cols = a.wide / 4, sides = a.deep / 4;
        face(a.place, 1, 0, 0, d, y1, w, 0, 0, -2 * w, 0, y0 - y1, 0, u + s, v + s, a.wide, a.high, cols, rows, 0xFFFFFF);                     // front
        face(a.place, -1, 0, 0, -d, y1, -w, 0, 0, 2 * w, 0, y0 - y1, 0, u + 2 * s + a.wide, v + s, a.wide, a.high, cols, rows, 0xFFFFFF);      // back
        face(a.place, 0, 0, 1, -d, y1, w, 2 * d, 0, 0, 0, y0 - y1, 0, u, v + s, s, a.high, sides, rows, 0xFFFFFF);                            // his right side
        face(a.place, 0, 0, -1, d, y1, -w, -2 * d, 0, 0, 0, y0 - y1, 0, u + s + a.wide, v + s, s, a.high, sides, rows, 0xFFFFFF);             // his left side
        face(a.place, 0, 1, 0, -d, y1, w, 0, 0, -2 * w, 2 * d, 0, 0, u + s, v, a.wide, s, cols, sides, 0xFFFFFF);                             // top
        face(a.place, 0, -1, 0, -d, y0, w, 0, 0, -2 * w, 2 * d, 0, 0, u + s + a.wide, v, a.wide, s, cols, sides, 0xFFFFFF);                   // bottom
    }

    /** The three sides of a block that can be seen. */
    private void block(int[] b, Matrix4f here) {
        int kind = b[3], side = kind == 2 ? 80 : 64, down = kind == 0 ? 0 : 16;
        float x = b[0], y = b[1], z = b[2];
        face(here, 1, 0, 0, x + 16, y, z + 16, 0, 0, -16, 0, -16, 0, side, down, 16, 16, 4, 4, 0xFFFFFF);
        face(here, 0, 0, 1, x, y, z + 16, 16, 0, 0, 0, -16, 0, side, down, 16, 16, 4, 4, 0xFFFFFF);
        face(here, 0, 1, 0, x, y, z, 16, 0, 0, 0, 0, 16, kind == 0 ? 80 : side, down, 16, 16, 4, 4, kind == 0 ? GRASS : 0xFFFFFF);
    }

    /**
     * One side, divided into small pieces so that the hole can bend it. (nx, ny, nz) points outwards, (x, y, z) is the corner at the upper left of
     * the picture, (ax, ay, az) leads along its upper edge, (bx, by, bz) down.
     */
    private void face(Matrix4f m, float nx, float ny, float nz, float x, float y, float z, float ax, float ay, float az, float bx, float by, float bz, int u, int v, int w, int h, int cols, int rows, int tint) {
        m.transformDirection(nx, ny, nz, n);
        float right = n.x * YAW_C - n.z * YAW_S, near = n.x * YAW_S + n.z * YAW_C, up = n.y * TILT_C - near * TILT_S, front = near * TILT_C + n.y * TILT_S;
        if (front <= .001f) return;                                                              // seen from behind
        int k = 0, per = cols + 1;
        if (vx.length < per * (rows + 1)) {
            vx = new float[per * (rows + 1)];
            vy = new float[vx.length];
            vc = new int[vx.length];
        }
        float still = .47f + .13f * Math.max(up, 0) + .30f * Math.max(0, -.38f * right + .62f * up + .68f * front);
        for (int j = 0; j <= rows; j++) for (int i = 0; i <= cols; i++, k++) {
            float s = (float) i / cols, t = (float) j / rows;
            m.transformPosition(x + ax * s + bx * t, y + ay * s + by * t, z + az * s + bz * t, p);
            float dark = 1;
            if (shadow > 0 && ny > 0) {
                float qx = p.x - shadowX, qz = p.z - shadowZ;
                dark = 1 - shadow * (float) Math.exp(-(qx * qx + qz * qz) / 52);
            }
            project(groundX, groundY, p.x, p.y, p.z);
            float lx = (holeX - outX) / PIXEL, ly = (outY - holeY) / PIXEL, lz = 8, far = lx * lx + ly * ly + lz * lz;
            float glow = power * (.12f + .88f * Math.max(0, (right * lx + up * ly + front * lz) / (float) Math.sqrt(far))) * (1.5f / (1 + far / 230) + .16f);
            pull.move(outX, outY);
            vx[k] = pull.atX * screen;
            vy[k] = pull.atY * screen;
            vc[k] = colour(tint, still * dark, glow, pull.left);
        }
        for (int j = 0; j < rows; j++) for (int i = 0; i < cols; i++) {
            int a = j * per + i;
            corner(a, u, v, w, h, i, j, cols, rows);
            corner(a + per, u, v, w, h, i, j + 1, cols, rows);
            corner(a + per + 1, u, v, w, h, i + 1, j + 1, cols, rows);
            corner(a + 1, u, v, w, h, i + 1, j, cols, rows);
        }
    }

    private void corner(int k, int u, int v, int w, int h, int i, int j, int cols, int rows) {
        float in = .01f, x = u + in + (w - 2 * in) * i / cols, y = v + in + (h - 2 * in) * j / rows;
        quads.vertex(vx[k], vy[k], x / WIDE, y / HIGH, vc[k]);
    }

    private int colour(int tint, float still, float glow, float left) {
        int light = Paint.mix(Theme.active().accent(), 0xFFFFFF, .30f), c = 0;
        float fall = 1 - left;                                                                  // what falls becomes hot
        for (int s = 16; s >= 0; s -= 8) {
            float base = (tint >> s & 255) / 255f, own = (light >> s & 255) / 255f;
            c |= Math.round(Paint.clamp(shown * (base * (still + glow * own) * (1 - .5f * fall) + own * fall * .75f)) * 255) << s;
        }
        return Paint.alpha(c, Paint.clamp(left * 9));
    }
}
