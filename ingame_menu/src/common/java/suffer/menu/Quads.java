package suffer.menu;

import com.mojang.blaze3d.vertex.VertexConsumer;
import java.util.Arrays;
import net.minecraft.client.gui.navigation.ScreenRectangle;
import org.joml.Matrix3x2f;

/** Any number of quads that are drawn in one go. */
public final class Quads {
    /**
     * The ways the menu draws: the video, light that is added to the picture, shapes from distance fields, glass over the video, glass over a world; and for the
     * opening: the hole of the video as a small ball, the logo that is swallowed, Minecraft's pixel pictures, the look of a film.
     */
    public enum Look { VIDEO, GLOW, INK, GLASS, GLASS_PLAIN, ORB, LOGO, SKIN, FILM }

    private static final int F = 5, I = 4;
    private final Look look;
    private final Tex[] textures;
    private float[] f;
    private int[] i;
    private int n;
    private float x0, y0, x1, y1;
    private ScreenRectangle clip, bounds;

    Quads(Look look, int quads, Tex... textures) {
        this.look = look;
        this.textures = textures;
        f = new float[quads * 4 * F];
        i = new int[quads * 4 * I];
        clear();
    }

    Quads clear() {
        n = 0;
        x0 = y0 = Float.MAX_VALUE;
        x1 = y1 = -Float.MAX_VALUE;
        return this;
    }

    void vertex(float x, float y, float z, float u, float v, int color, int uv1, int uv2, int normal) {
        if ((n + 1) * F > f.length) {
            f = Arrays.copyOf(f, f.length * 2);
            i = Arrays.copyOf(i, i.length * 2);
        }
        int a = n * F, b = n * I;
        f[a] = x;
        f[a + 1] = y;
        f[a + 2] = z;
        f[a + 3] = u;
        f[a + 4] = v;
        i[b] = color;
        i[b + 1] = uv1;
        i[b + 2] = uv2;
        i[b + 3] = normal;
        n++;
        x0 = Math.min(x0, x);
        y0 = Math.min(y0, y);
        x1 = Math.max(x1, x);
        y1 = Math.max(y1, y);
    }

    void vertex(float x, float y, float u, float v, int color) {
        vertex(x, y, 0, u, v, color, 0, 0, 0);
    }

    /** An upright rectangle, moved by the current pose. */
    void rect(Matrix3x2f m, float x, float y, float w, float h, float u0, float v0, float u1, float v1, int color, int uv2) {
        float ax = m.m00 * x + m.m10 * y + m.m20, ay = m.m01 * x + m.m11 * y + m.m21, dx = m.m00 * w, dy = m.m11 * h;
        vertex(ax, ay, 0, u0, v0, color, 0, uv2, 0);
        vertex(ax, ay + dy, 0, u0, v1, color, 0, uv2, 0);
        vertex(ax + dx, ay + dy, 0, u1, v1, color, 0, uv2, 0);
        vertex(ax + dx, ay, 0, u1, v0, color, 0, uv2, 0);
    }

    static int pair(int low, int high) {
        return low & 0xFFFF | high << 16;
    }

    void draw(Canvas g) {
        if (n == 0) return;
        clip = g.suffer$clip();
        int l = (int) Math.floor(x0), t = (int) Math.floor(y0);
        bounds = new ScreenRectangle(l, t, (int) Math.ceil(x1) - l, (int) Math.ceil(y1) - t);
        if (clip != null) bounds = clip.intersection(bounds);
        if (bounds != null) g.suffer$draw(this);
    }

    public void write(VertexConsumer c) {
        boolean ink = look == Look.INK, glass = look == Look.GLASS || look == Look.GLASS_PLAIN || look == Look.ORB || look == Look.LOGO;
        for (int k = 0, a = 0, b = 0; k < n; k++, a += F, b += I) {
            c.addVertex(f[a], f[a + 1], f[a + 2]).setColor(i[b]).setUv(f[a + 3], f[a + 4]);
            if (glass) c.setUv1(i[b + 1] & 0xFFFF, i[b + 1] >>> 16);
            if (ink || glass) c.setUv2(i[b + 2] & 0xFFFF, i[b + 2] >>> 16);
            if (glass) c.setNormal((i[b + 3] & 255) / 127f, (i[b + 3] >> 8 & 255) / 127f, (i[b + 3] >> 16 & 255) / 127f);
        }
    }

    public Look look() {
        return look;
    }

    public Tex[] textures() {
        return textures;
    }

    public ScreenRectangle clip() {
        return clip;
    }

    public ScreenRectangle bounds() {
        return bounds;
    }
}
