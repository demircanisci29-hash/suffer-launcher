package suffer.menu;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import org.lwjgl.system.MemoryUtil;

/** The video: grey JPEG images one after the other, made by tools/make_menu_video.py. */
final class Film {
    final int width, height, count;
    final float fps;
    private final float[] hole;
    private final int[] offset, size;
    private final ByteBuffer data;

    private Film(ByteBuffer file) throws IOException {
        file.order(ByteOrder.LITTLE_ENDIAN);
        if (file.remaining() < 8 || file.getInt(0) != 0x31564653) throw new IOException("not a menu video");
        int head = file.getInt(4);
        byte[] json = new byte[head];
        file.get(8, json);
        JsonObject o = JsonParser.parseString(new String(json, StandardCharsets.UTF_8)).getAsJsonObject();
        JsonArray sizes = o.getAsJsonArray("sizes"), holes = o.getAsJsonArray("hole");
        width = o.get("width").getAsInt();
        height = o.get("height").getAsInt();
        fps = o.get("fps").getAsFloat();
        count = sizes.size();
        offset = new int[count];
        size = new int[count];
        hole = new float[count * 3];
        int at = 8 + head;
        for (int i = 0; i < count; i++) {
            offset[i] = at;
            at += size[i] = sizes.get(i).getAsInt();
            for (int k = 0; k < 3; k++) hole[i * 3 + k] = holes.get(i).getAsJsonArray().get(k).getAsFloat();
        }
        if (count == 0 || at > file.limit()) throw new IOException("the menu video is incomplete");
        data = file;
    }

    /** The video of the launcher, or the still image inside the mod if there is none. */
    static Film open() throws IOException {
        String path = System.getProperty("suffer.menu.video", "");
        if (!path.isEmpty()) {
            try (FileChannel c = FileChannel.open(Path.of(path), StandardOpenOption.READ)) {
                return new Film(c.map(FileChannel.MapMode.READ_ONLY, 0, c.size()));
            } catch (IOException | RuntimeException e) {
                SufferMenu.LOG.warn("No video, showing the still image instead: {}", e.toString());
            }
        }
        try (InputStream in = Film.class.getResourceAsStream("/assets/suffer_menu/still.sfv")) {
            byte[] b = in.readAllBytes();
            return new Film(MemoryUtil.memAlloc(b.length).put(b).flip());
        }
    }

    ByteBuffer image(int i) {
        return data.slice(offset[i], size[i]);
    }

    /** Centre x (0), centre y (1) or radius (2) of the hole, between image i and the next one. */
    float hole(int i, int what, float mix) {
        float a = hole[i % count * 3 + what], b = hole[(i + 1) % count * 3 + what];
        return a + (b - a) * mix;
    }
}
