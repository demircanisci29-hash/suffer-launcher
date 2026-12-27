package suffer.menu;

import org.joml.Matrix3x2f;

/** Rounded glass surfaces. All of them share two shaders (glass.fsh, with and without the video behind it). */
final class Glass {
    static final int BUTTON = 0, OFF = 1, FIELD = 2, KNOB = 3, PANEL = 4, MAIN = 5;
    private static final float AROUND = 11;                      // room for the shadow and the glow

    private Glass() {}

    static void draw(Canvas g, float x, float y, float w, float h, float radius, int kind, float hover, float press, float focus, float alpha) {
        if (alpha <= .004f || w <= 0 || h <= 0) return;
        boolean video = Backdrop.visible();
        Quads q = video ? new Quads(Quads.Look.GLASS, 1, Backdrop.behindGlass()) : new Quads(Quads.Look.GLASS_PLAIN, 1);
        Matrix3x2f m = g.suffer$pose();
        float hw = w / 2, hh = h / 2, z = (Math.round(Backdrop.light() * 15) * 8 + kind) * 64 + Math.min(radius, Math.min(hw, hh));
        int color = Paint.alpha(Theme.active().accent(), alpha), size = Quads.pair(Math.round(hw * 8), Math.round(hh * 8));
        int normal = Math.round(Paint.clamp(hover) * 127) | Math.round(Paint.clamp(press) * 127) << 8 | Math.round(Paint.clamp(focus) * 127) << 16;
        for (int k = 0; k < 4; k++) {
            float lx = (k < 2 ? -1 : 1) * (hw + AROUND), ly = (k == 0 || k == 3 ? -1 : 1) * (hh + AROUND), px = x + hw + lx, py = y + hh + ly;
            float sx = m.m00 * px + m.m10 * py + m.m20, sy = m.m01 * px + m.m11 * py + m.m21;
            int mouse = Quads.pair(near(Backdrop.mouseX() - sx), near(Backdrop.mouseY() - sy));
            q.vertex(sx, sy, z, lx, ly, color, mouse, size, normal);
        }
        q.draw(g);
    }

    private static int near(float d) {
        return Math.round(Math.max(-8000, Math.min(8000, d)) * 4);
    }
}
