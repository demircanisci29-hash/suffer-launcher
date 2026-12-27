package suffer.menu;

import java.nio.ByteBuffer;
import org.lwjgl.system.MemoryUtil;

/** The colours of the launcher themes. The video is grey; `ramp` turns its brightness into colour, from the dark of space to the hottest gas. */
public record Theme(String id, int accent, int accent2, int deep, int... ramp) {
    private static final float[] AT = {0, .12f, .32f, .56f, .78f, 1};
    private static final Theme[] ALL = {
        new Theme("liquid_blackhole", 0xA78BFA, 0x65BFFF, 0x6D45C5, 0x020206, 0x140C34, 0x4A34B2, 0x7A74F4, 0xB0D0FF, 0xFFFFFF),
        new Theme("blueshift", 0x7DB4FF, 0x5FE0FF, 0x2C5CC0, 0x010308, 0x061636, 0x144EB0, 0x3A9EF6, 0x96E2FF, 0xFFFFFF),
        new Theme("redshift", 0xFF9F7C, 0xFFC96B, 0xA8432F, 0x050204, 0x2C0A12, 0x9E301E, 0xF47E3A, 0xFFCE8A, 0xFFFCF2)};
    private static final Theme ACTIVE = find(System.getProperty("suffer.menu.theme", ""));

    private static Theme find(String id) {
        for (Theme t : ALL) if (t.id.equals(id)) return t;
        return ALL[0];
    }

    public static Theme active() {
        return ACTIVE;
    }

    /** 256 RGBA pixels. The caller frees the memory. */
    ByteBuffer pixels() {
        ByteBuffer b = MemoryUtil.memAlloc(256 * 4);
        for (int i = 0, k = 0; i < 256; i++) {
            float v = i / 255f;
            while (v > AT[k + 1]) k++;
            int c = Paint.mix(ramp[k], ramp[k + 1], (v - AT[k]) / (AT[k + 1] - AT[k]));
            b.put((byte) (c >> 16)).put((byte) (c >> 8)).put((byte) c).put((byte) 255);
        }
        return b.flip();
    }
}
