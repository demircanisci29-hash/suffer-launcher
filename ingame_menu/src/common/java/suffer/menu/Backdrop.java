package suffer.menu;

import com.mojang.blaze3d.platform.Window;
import java.nio.ByteBuffer;
import net.minecraft.client.Minecraft;
import net.minecraft.util.Util;
import org.lwjgl.system.MemoryUtil;

/** The black hole behind every menu that is not opened inside a world: the video, the lights and where the hole is on the screen. */
public final class Backdrop {
    private static Video video;
    private static Lights lights;
    private static Ink ink;
    private static Tex ramp;
    private static long last;
    private static float light, step, mouseX, mouseY, driftX, driftY, holeX, holeY, holeR;
    private static boolean visible;

    private Backdrop() {}

    /** A new frame begins. Nothing is behind the menu until the video has been drawn. */
    public static void frame() {
        visible = false;
        if (!SufferMenu.on()) return;
        try {
            Minecraft mc = Minecraft.getInstance();
            long now = Util.getNanos();
            step = last == 0 ? 0 : Math.min((now - last) / 1e9f, .1f);
            last = now;
            Window w = mc.getWindow();
            mouseX = (float) mc.mouseHandler.getScaledXPos(w);
            mouseY = (float) mc.mouseHandler.getScaledYPos(w);
            Widgets.frame();
        } catch (Throwable t) {
            SufferMenu.failed("The menu", t);
        }
    }

    static boolean visible() {
        return visible;
    }

    /** Brightness of the video in this frame. */
    static float light() {
        return Paint.clamp(light);
    }

    static float step() {
        return step;
    }

    static float mouseX() {
        return mouseX;
    }

    static float mouseY() {
        return mouseY;
    }

    static Ink ink() throws java.io.IOException {
        if (ink == null) ink = new Ink();
        return ink;
    }

    static Lights lights() {
        if (lights == null) lights = new Lights();
        return lights;
    }

    static Tex[] behindGlass() {
        return new Tex[] {video.blurred(), ramp};
    }

    /** Behind Minecraft's other menus (options, worlds, servers): darker, so that lists stay easy to read. */
    public static boolean behind(Canvas g, int w, int h) {
        if (!SufferMenu.on()) return false;
        try {
            draw(g, w, h, 0, .64f, 1);
            Compat.nextLayer(g);                                                           // Minecraft blurs what is below, as much as the player has set
            return true;
        } catch (Throwable t) {
            SufferMenu.failed("The black hole video", t);
            return false;
        }
    }

    /**
     * @param shade    how dark the left side is, for the buttons of the title screen
     * @param exposure 1 is the brightness of the video
     * @param zoom     1 shows the whole video
     */
    static boolean draw(Canvas g, int w, int h, float shade, float exposure, float zoom) throws java.io.IOException {
        Shaders.ready();
        if (video == null) {
            video = new Video();
            ByteBuffer px = Theme.active().pixels();
            ramp = new Tex("theme colours", 256, 1, true);
            ramp.write(px);
            MemoryUtil.memFree(px);
        }
        light = exposure;
        if (!video.advance(step)) {
            Compat.fill(g, w, h, 0xFF020206);
            return true;
        }
        driftX = Paint.ease(driftX, mouseX / w - .5f, 3, step);                         // the picture leans a little towards the pointer
        driftY = Paint.ease(driftY, mouseY / h - .5f, 3, step);
        float wide = (float) w / h / ((float) video.film.width / video.film.height), pu = Math.min(wide, 1) / (zoom * 1.02f), pv = Math.min(1 / wide, 1) / (zoom * 1.02f);
        float hx = video.hole(0), hy = video.hole(1), u0 = hx * (1 - pu) + driftX * .018f * pu, v0 = hy * (1 - pv) + driftY * .018f * pv;
        u0 = Math.max(0, Math.min(1 - pu, u0));
        v0 = Math.max(0, Math.min(1 - pv, v0));
        holeX = (hx - u0) / pu * w;
        holeY = (hy - v0) / pv * h;
        holeR = video.hole(2) / pv * h;
        float glow = 1 + .16f * lights().energy();
        int look = channel(shade) << 16 | channel(exposure * glow / 2) << 8 | channel(.55f) | channel(video.mix()) << 24;
        Quads q = new Quads(Quads.Look.VIDEO, 1, video.now(), video.next(), ramp);
        q.vertex(0, 0, u0, v0, look);
        q.vertex(0, h, u0, v0 + pv, look);
        q.vertex(w, h, u0 + pu, v0 + pv, look);
        q.vertex(w, 0, u0 + pu, v0, look);
        q.draw(g);
        lights().pointer(mouseX / h, mouseY / h, step);
        lights().step(step, holeX / h, holeY / h, holeR / h, (float) w / h);
        visible = true;
        return true;
    }

    private static int channel(float v) {
        return Math.round(Paint.clamp(v) * 255);
    }

    /** The lights, on top of the video. */
    public static void shine(Canvas g, int h, float strength) {
        if (!visible || !SufferMenu.on()) return;
        try {
            lights().draw(g, h, holeX / h, holeY / h, holeR / h, strength);
        } catch (Throwable t) {
            SufferMenu.failed("The light of the pointer", t);
        }
    }

    static void shower(int w, int h) {
        lights().shower((float) w / h, holeX / h, holeY / h, 90);
    }

    /** A mouse button was pressed in this window. */
    public static void click(long window) {
        if (!visible || !SufferMenu.on()) return;
        try {
            Window w = Minecraft.getInstance().getWindow();
            int h = w.getGuiScaledHeight();
            if (window == w.handle() && Compat.screen() != null) lights().burst(mouseX / h, mouseY / h, 26, .42f);
        } catch (Throwable t) {
            SufferMenu.failed("The light of a click", t);
        }
    }
}
