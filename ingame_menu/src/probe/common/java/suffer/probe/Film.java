package suffer.probe;

import com.mojang.blaze3d.platform.NativeImage;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.Channels;
import java.nio.channels.WritableByteChannel;
import java.nio.file.Files;
import java.nio.file.Path;
import net.minecraft.client.Minecraft;
import net.minecraft.client.Screenshot;
import org.lwjgl.system.MemoryUtil;

/**
 * Records a video of the game. While it runs, the game's clock moves on by exactly one picture per frame, so the result is smooth on every
 * computer. Needs ffmpeg (-Dsuffer.probe.ffmpeg=path). The pointer is not part of the pictures; where it was is written next to the video.
 */
final class Film {
    private final String name;
    private final int fps;
    private final long start = System.nanoTime();
    private final Process encoder;
    private final WritableByteChannel out;
    private final StringBuilder pointer = new StringBuilder();
    private final Path file;
    private int asked, written;
    private boolean stopped;
    private Exception problem;

    Film(Path folder, String name, int fps, Minecraft mc) throws IOException {
        this.name = name;
        this.fps = fps;
        Files.createDirectories(folder);
        file = folder.resolve(name + ".mkv");
        encoder = new ProcessBuilder(System.getProperty("suffer.probe.ffmpeg", "ffmpeg"), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", mc.getWindow().getWidth() + "x" + mc.getWindow().getHeight(),
            "-r", String.valueOf(fps), "-i", "-", "-c:v", "libx264", "-preset", "ultrafast", "-qp", "6", "-pix_fmt", "yuv444p", file.toString()).redirectErrorStream(true).redirectOutput(ProcessBuilder.Redirect.DISCARD).start();
        out = Channels.newChannel(encoder.getOutputStream());
        Hand.clock(this::now);
    }

    private long now() {
        return start + asked * 1_000_000_000L / fps;
    }

    /** Takes the picture of the last frame and lets the clock go on. */
    long frame(Minecraft mc, double x, double y, boolean pressed) throws Exception {
        if (problem != null) throw problem;
        if (!stopped) {
            Screenshot.takeScreenshot(Hand.picture(mc), this::write);
            pointer.append(String.format(java.util.Locale.ROOT, "%.5f %.5f %d%n", x, y, pressed ? 1 : 0));
        }
        asked++;
        return now();
    }

    private void write(NativeImage img) {
        try (img) {
            ByteBuffer b = MemoryUtil.memByteBuffer(img.getPointer(), img.getWidth() * img.getHeight() * 4);
            while (b.hasRemaining()) out.write(b);
            written++;
        } catch (Exception e) {
            problem = e;
        }
    }

    void stop() {
        stopped = true;
    }

    /** All pictures have come back from the graphics card and are in the file. */
    boolean finished() throws Exception {
        if (written < pointer.toString().lines().count()) return false;
        out.close();
        encoder.waitFor();
        Files.writeString(file.resolveSibling(name + ".txt"), pointer);
        Hand.clock(System::nanoTime);
        return true;
    }

    @Override
    public String toString() {
        return file.getFileName() + ", " + written + " pictures, " + fps + " per second";
    }
}
