package suffer.menu;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.ByteBuffer;
import java.nio.IntBuffer;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;
import org.joml.Matrix3x2f;
import org.lwjgl.stb.STBImage;
import org.lwjgl.system.MemoryStack;
import org.lwjgl.system.MemoryUtil;

/** Smooth letters, icons and the word mark of the title screen (tools/make_menu_atlas.py). They are sharp at every GUI scale. */
final class Ink {
    /** Place in the atlas; for letters also the offset from the pen and the advance. */
    private record Shape(float x, float y, float w, float h, float dx, float dy, float advance) {}

    private final Map<Integer, Shape> letters = new HashMap<>();
    private final Map<String, Shape> icons = new HashMap<>(), mark = new HashMap<>();
    private final float em, space, iconSpread, markSpread, markHeight, width, height;
    final float capHeight;
    private final Tex atlas;

    Ink() throws IOException {
        JsonObject o;
        try (InputStream in = open("ui.json")) {
            o = JsonParser.parseReader(new InputStreamReader(in, StandardCharsets.UTF_8)).getAsJsonObject();
        }
        em = o.get("em").getAsFloat();
        space = o.get("space").getAsFloat() / em;
        capHeight = o.get("capHeight").getAsFloat() / em;
        iconSpread = o.get("iconSpread").getAsFloat();
        markSpread = o.get("markSpread").getAsFloat();
        markHeight = o.get("markHeight").getAsFloat();
        for (Map.Entry<String, JsonElement> e : o.getAsJsonObject("glyphs").entrySet()) letters.put(e.getKey().codePointAt(0), shape(e.getValue().getAsJsonArray()));
        for (Map.Entry<String, JsonElement> e : o.getAsJsonObject("icons").entrySet()) icons.put(e.getKey(), shape(e.getValue().getAsJsonArray()));
        for (Map.Entry<String, JsonElement> e : o.getAsJsonObject("mark").entrySet()) mark.put(e.getKey(), shape(e.getValue().getAsJsonArray()));
        ByteBuffer file;
        try (InputStream in = open("ui.png")) {
            byte[] b = in.readAllBytes();
            file = MemoryUtil.memAlloc(b.length).put(b).flip();
        }
        try (MemoryStack stack = MemoryStack.stackPush()) {
            IntBuffer w = stack.mallocInt(1), h = stack.mallocInt(1), c = stack.mallocInt(1);
            ByteBuffer px = STBImage.stbi_load_from_memory(file, w, h, c, 1);
            if (px == null) throw new IOException("ui.png: " + STBImage.stbi_failure_reason());
            width = w.get(0);
            height = h.get(0);
            atlas = new Tex("letters", w.get(0), h.get(0), false);
            atlas.write(px);
            STBImage.stbi_image_free(px);
        } finally {
            MemoryUtil.memFree(file);
        }
    }

    private static InputStream open(String name) throws IOException {
        InputStream in = Ink.class.getResourceAsStream("/assets/suffer_menu/" + name);
        if (in == null) throw new IOException(name + " is missing");
        return in;
    }

    private static Shape shape(JsonArray a) {
        float[] v = new float[7];
        for (int i = 0; i < a.size(); i++) v[i] = a.get(i).getAsFloat();
        return new Shape(v[0], v[1], v[2], v[3], v[4], v[5], a.size() == 5 ? v[4] : v[6]);
    }

    /** False if a letter is missing (for example Japanese); Minecraft's own font is used then. */
    boolean knows(String s) {
        return s.codePoints().allMatch(c -> c == ' ' || letters.containsKey(c));
    }

    float width(String s, float size, float tracking) {
        float w = 0;
        for (int i = 0; i < s.length(); i++) {
            Shape l = letters.get((int) s.charAt(i));
            w += (l == null ? space : l.advance / em) * size + tracking;
        }
        return w - tracking;
    }

    /** Text with its base line at y. `size` is the font size, `weight` makes it bolder (0 to 0.12), all in GUI pixels. */
    void text(Canvas g, String s, float x, float y, float size, int color, float weight, float tracking) {
        Quads q = new Quads(Quads.Look.INK, s.length(), atlas);
        Matrix3x2f m = g.suffer$pose();
        float k = size / em;
        int style = Quads.pair(Math.round(weight * 1000), 0);
        for (int i = 0; i < s.length(); i++) {
            Shape l = letters.get((int) s.charAt(i));
            if (l != null) q.rect(m, x + l.dx * k, y + l.dy * k, l.w * k, l.h * k, l.x / width, l.y / height, (l.x + l.w) / width, (l.y + l.h) / height, color, style);
            x += (l == null ? space : l.advance / em) * size + tracking;
        }
        q.draw(g);
    }

    void icon(Canvas g, String name, float x, float y, float size, int color) {
        Shape i = icons.get(name);
        float k = size / (i.w - 2 * iconSpread), s = iconSpread * k;
        Quads q = new Quads(Quads.Look.INK, 1, atlas);
        q.rect(g.suffer$pose(), x - s, y - s, i.w * k, i.h * k, i.x / width, i.y / height, (i.x + i.w) / width, (i.y + i.h) / height, color, Quads.pair(20, 0));
        q.draw(g);
    }

    float markWidth(char c, float size) {
        return mark.get(String.valueOf(c)).advance / markHeight * size;
    }

    /** One letter of the word mark. `glow` is the strength of the light around it. */
    void mark(Canvas g, char c, float x, float y, float size, int color, float weight, float glow) {
        Shape l = mark.get(String.valueOf(c));
        float k = size / markHeight, s = markSpread * k;
        Quads q = new Quads(Quads.Look.INK, 1, atlas);
        q.rect(g.suffer$pose(), x - s, y - s, l.w * k, l.h * k, l.x / width, l.y / height, (l.x + l.w) / width, (l.y + l.h) / height, color, Quads.pair(Math.round(weight * 1000), Math.round(glow * 1000)));
        q.draw(g);
    }
}
