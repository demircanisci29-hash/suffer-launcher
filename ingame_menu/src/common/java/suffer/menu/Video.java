package suffer.menu;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.IntBuffer;
import java.util.concurrent.ArrayBlockingQueue;
import org.lwjgl.stb.STBImage;
import org.lwjgl.system.MemoryStack;
import org.lwjgl.system.MemoryUtil;

/**
 * Plays the film. A thread of its own unpacks the images a little ahead and stops by itself when nobody takes them, so the video costs
 * nothing while the player is in a world. The render thread only uploads: two neighbouring images that are blended into each other, and a
 * small blurred copy that is seen through the glass.
 */
final class Video {
    private static final int SMALL_W = 100, SMALL_H = 56;

    private static final int PATIENCE = 20;

    private record Image(int number, ByteBuffer pixels, byte[] small) {}

    final Film film;
    private final ArrayBlockingQueue<Image> ready = new ArrayBlockingQueue<>(3);
    private volatile Throwable problem;
    private final ByteBuffer glass = MemoryUtil.memAlloc(SMALL_W * SMALL_H);
    private Tex a, b, blurred;
    private int damaged;                // images in a row that could not be shown
    private int first = -1;             // number of the image in `a`; `b` holds the next one
    private boolean second;
    private double time;                // in images

    Video() throws IOException {
        film = Film.open();
        Thread t = new Thread(this::unpack, "Suffer Menu video");
        t.setDaemon(true);
        t.setPriority(Thread.NORM_PRIORITY - 1);
        t.start();
    }

    private void unpack() {
        try {
            for (int i = 0, bad = 0; ; i = (i + 1) % film.count) {
                try {
                    ready.put(decode(i));
                    bad = 0;
                } catch (IOException e) {
                    if (++bad > PATIENCE) throw e;
                }
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        } catch (Throwable t) {
            problem = t;
        }
    }

    private Image decode(int i) throws IOException {
        try (MemoryStack stack = MemoryStack.stackPush()) {
            IntBuffer w = stack.mallocInt(1), h = stack.mallocInt(1), c = stack.mallocInt(1);
            ByteBuffer px = STBImage.stbi_load_from_memory(film.image(i), w, h, c, 1);
            if (px == null || w.get(0) != film.width || h.get(0) != film.height) throw new IOException("image " + i + " of the video: " + STBImage.stbi_failure_reason());
            return new Image(i, px, shrink(px, film.width, film.height));
        }
    }

    /** Average of blocks, then a soft blur: this is what frosted glass shows. */
    private static byte[] shrink(ByteBuffer px, int w, int h) {
        float[] s = new float[SMALL_W * SMALL_H], t = new float[s.length];
        for (int y = 0; y < SMALL_H; y++) {
            int y0 = y * h / SMALL_H, y1 = (y + 1) * h / SMALL_H;
            for (int x = 0; x < SMALL_W; x++) {
                int x0 = x * w / SMALL_W, x1 = (x + 1) * w / SMALL_W, sum = 0, n = 0;
                for (int j = y0; j < y1; j += 2) for (int i = x0; i < x1; i += 2, n++) sum += px.get(j * w + i) & 255;
                s[y * SMALL_W + x] = (float) sum / n;
            }
        }
        for (int pass = 0; pass < 2; pass++) {
            for (int y = 0; y < SMALL_H; y++) for (int x = 0; x < SMALL_W; x++) {
                int l = Math.max(x - 1, 0), r = Math.min(x + 1, SMALL_W - 1), u = Math.max(y - 1, 0) * SMALL_W, m = y * SMALL_W, d = Math.min(y + 1, SMALL_H - 1) * SMALL_W;
                t[m + x] = (s[u + l] + s[u + r] + s[d + l] + s[d + r] + 2 * (s[u + x] + s[d + x] + s[m + l] + s[m + r]) + 4 * s[m + x]) / 16;
            }
            float[] swap = s;
            s = t;
            t = swap;
        }
        byte[] out = new byte[s.length];
        for (int i = 0; i < out.length; i++) out[i] = (byte) Math.round(s[i]);
        return out;
    }

    /** Render thread, once per frame. False until the first image is on the graphics card. */
    boolean advance(float seconds) {
        if (problem != null) throw new IllegalStateException("The menu video cannot be played", problem);
        if (first < 0) {
            Image i = ready.poll();
            if (i == null) return false;
            if (a == null) {
                a = new Tex("video a", film.width, film.height, false);
                b = new Tex("video b", film.width, film.height, false);
                blurred = new Tex("video behind glass", SMALL_W, SMALL_H, false);
            }
            if (!show(i, a)) return false;
            first = i.number;
            time = first;
        }
        if (film.count == 1) return true;
        time += seconds * film.fps;
        if (second && time >= first + 1) {
            Tex t = a;
            a = b;
            b = t;
            first++;
            second = false;
        }
        if (!second) {
            Image i = ready.poll();
            if (i != null) second = show(i, b);
        }
        time = Math.min(time, first + (second ? .9999 : 0));             // the next image is not there yet: wait instead of skipping
        if (first >= film.count) {
            first -= film.count;
            time -= film.count;
        }
        return true;
    }

    /**
     * Sends an image to the graphics card. One damaged image is left out, it is not worth losing the menu for: that has happened in a real game,
     * where a buffer that was filled step by step had a wrong length. That is why `glass` is filled in one go and never moves its position.
     */
    private boolean show(Image i, Tex t) {
        try {
            t.write(i.pixels);
            blurred.write(glass.put(0, i.small));
            damaged = 0;
            return true;
        } catch (RuntimeException e) {
            if (++damaged > PATIENCE) throw e;
            if (damaged == 1) SufferMenu.LOG.warn("Image {} of the video was left out: {}", i.number, e.toString());
            return false;
        } finally {
            STBImage.stbi_image_free(i.pixels);
        }
    }

    float mix() {
        return second ? (float) (time - first) : 0;
    }

    float hole(int what) {
        return film.hole(first, what, mix());
    }

    Tex now() {
        return a;
    }

    Tex next() {
        return second ? b : a;
    }

    Tex blurred() {
        return blurred;
    }
}
