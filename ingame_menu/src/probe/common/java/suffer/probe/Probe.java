package suffer.probe;

import com.mojang.blaze3d.platform.NativeImage;
import java.lang.management.ManagementFactory;
import java.nio.ByteBuffer;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import net.fabricmc.api.ClientModInitializer;
import net.minecraft.client.Minecraft;
import net.minecraft.client.Screenshot;
import net.minecraft.client.gui.components.AbstractWidget;
import net.minecraft.client.gui.components.events.GuiEventListener;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.server.packs.resources.ReloadInstance;
import net.minecraft.util.Util;

/**
 * Plays a small script in the running game and leaves pictures and measurements. Only used by tests, never part of the launcher.
 *
 * <p>-Dsuffer.probe="title; wait 1; path .2 .5 .7 .4 1.5; shot name; press menu.options; ..." and -Dsuffer.probe.out=folder
 */
public final class Probe implements ClientModInitializer {
    private static final String[] STEPS = System.getProperty("suffer.probe", "quit").split("\\s*;\\s*");
    private static final Path OUT = Path.of(System.getProperty("suffer.probe.out", "probe"));
    private static int at;
    private static double since = -1, x = .5, y = .5, fromX, fromY;
    private static long before, cpu, began, ready;
    private static boolean busy;                    // some buttons draw frames while they work
    private static final List<Float> FRAMES = new ArrayList<>();
    private static Film film;
    private static boolean pressed;

    @Override
    public void onInitializeClient() {
        say("script with " + STEPS.length + " steps");
    }

    private static void say(String s) {
        System.out.println("[probe] " + s);
    }

    public static void frame(Minecraft mc) {
        long now = System.nanoTime();
        if (before != 0) FRAMES.add((now - before) / 1e6f);
        before = now;
        if (busy) return;
        busy = true;
        try {
            if (film != null) now = film.frame(mc, x, y, pressed);
            while (at < STEPS.length && step(mc, STEPS[at].trim().split("\\s+"), now)) {
                at++;
                since = -1;
            }
        } catch (Throwable t) {
            say("ERROR in step '" + STEPS[at] + "': " + t);
            t.printStackTrace();
            mc.stop();
            at = STEPS.length;
        } finally {
            busy = false;
        }
    }

    private static boolean step(Minecraft mc, String[] s, long now) throws Exception {
        boolean first = since < 0;
        if (first) since = now / 1e9;
        double t = now / 1e9 - since;
        switch (s[0]) {
            case "title" -> {
                return Hand.screen(mc) instanceof TitleScreen && Hand.free(mc);
            }
            case "screen" -> {
                return Hand.screen(mc) != null && Hand.screen(mc).getClass().getSimpleName().equals(s[1]) || fail(t, 60, "screen " + s[1] + " did not open, there is " + name(Hand.screen(mc)));
            }
            case "world" -> {
                return mc.level != null && Hand.screen(mc) == null && Hand.free(mc) || fail(t, 60, "no world, there is " + name(Hand.screen(mc)));
            }
            case "wait" -> {
                return t >= Double.parseDouble(s[1]);
            }
            case "path" -> {
                double k = Math.min(1, t / Double.parseDouble(s[5]));
                double e = k * k * (3 - 2 * k), ax = Double.parseDouble(s[1]), ay = Double.parseDouble(s[2]), bx = Double.parseDouble(s[3]), by = Double.parseDouble(s[4]);
                move(mc, ax + (bx - ax) * e, ay + (by - ay) * e + .05 * Math.sin(k * 9));
                return k >= 1;
            }
            case "circle" -> {
                double k = Math.min(1, t / Double.parseDouble(s[4])), a = k * 6.2832 * 1.5;
                move(mc, Double.parseDouble(s[1]) + Double.parseDouble(s[3]) * Math.cos(a) * .5625, Double.parseDouble(s[2]) + Double.parseDouble(s[3]) * Math.sin(a));
                return k >= 1;
            }
            case "glide" -> {                                                     // smoothly to a button
                AbstractWidget w = widget(Hand.screen(mc), s[1]);
                if (first) {
                    fromX = x;
                    fromY = y;
                }
                double k = Math.min(1, t / Double.parseDouble(s[2])), e = k * k * (3 - 2 * k), bx = (w.getX() + w.getWidth() * .55) / mc.getWindow().getGuiScaledWidth(), by = (w.getY() + w.getHeight() * .5) / mc.getWindow().getGuiScaledHeight();
                move(mc, fromX + (bx - fromX) * e, fromY + (by - fromY) * e);
                return k >= 1;
            }
            case "over" -> {
                AbstractWidget w = widget(Hand.screen(mc), s[1]);
                move(mc, (w.getX() + w.getWidth() * .55) / mc.getWindow().getGuiScaledWidth(), (w.getY() + w.getHeight() * .5) / mc.getWindow().getGuiScaledHeight());
                return true;
            }
            case "click", "down", "up" -> {
                if (!s[0].equals("up")) Hand.button(mc, 1);
                if (!s[0].equals("down")) Hand.button(mc, 0);
                pressed = s[0].equals("down");
                return true;
            }
            case "press" -> {
                AbstractWidget w = widget(Hand.screen(mc), s[1]);
                move(mc, (w.getX() + w.getWidth() * .55) / mc.getWindow().getGuiScaledWidth(), (w.getY() + w.getHeight() * .5) / mc.getWindow().getGuiScaledHeight());
                Hand.button(mc, 1);
                Hand.button(mc, 0);
                return true;
            }
            case "back" -> {
                Hand.screen(mc).onClose();
                return true;
            }
            case "pause" -> {
                mc.pauseGame(false);
                return true;
            }
            case "list" -> {
                say("screen " + name(Hand.screen(mc)));
                if (Hand.screen(mc) != null) for (GuiEventListener l : Hand.screen(mc).children()) if (l instanceof AbstractWidget w) say("  " + w.getClass().getName() + " '" + w.getMessage().getString() + "' " + w.getX() + "," + w.getY() + " " + w.getWidth() + "x" + w.getHeight() + (w.visible ? "" : " hidden") + (w.active ? "" : " off"));
                return true;
            }
            case "shot" -> {
                Files.createDirectories(OUT);
                Screenshot.takeScreenshot(Hand.picture(mc), img -> save(img, OUT.resolve(s[1] + ".png")));
                return true;
            }
            case "film" -> {
                film = new Film(OUT, s[1], Integer.parseInt(s[2]), mc);
                return true;
            }
            case "cut" -> {
                if (first) film.stop();
                if (!film.finished()) return false;
                say("film " + film);
                film = null;
                return true;
            }
            case "run" -> {                                                       // a server command, for example "run time set noon"
                var server = mc.getSingleplayerServer();
                String command = String.join(" ", java.util.Arrays.copyOfRange(s, 1, s.length));
                server.execute(() -> server.getCommands().performPrefixedCommand(server.createCommandSourceStack().withSuppressedOutput(), command));
                return true;
            }
            case "hud" -> {
                Hand.hud(mc, s[1].equals("on"));
                return true;
            }
            case "measure" -> {
                if (first) {
                    FRAMES.clear();
                    cpu = cpu();
                    began = now;
                }
                if (t < Double.parseDouble(s[2])) return false;
                List<Float> f = new ArrayList<>(FRAMES.subList(1, FRAMES.size()));
                f.sort(null);
                Runtime r = Runtime.getRuntime();
                say(String.format(java.util.Locale.ROOT, "measure %s: %d frames, median %.1f ms, p99 %.1f ms, longest %.1f ms, cpu %.0f %% of one core, heap %d MB, gui scale %d, window %dx%d", s[1], f.size(), f.get(f.size() / 2), f.get((int) (f.size() * .99)), f.get(f.size() - 1),
                    (cpu() - cpu) * 100.0 / (now - began), (r.totalMemory() - r.freeMemory()) >> 20, mc.getWindow().getGuiScale(), mc.getWindow().getWidth(), mc.getWindow().getHeight()));
                return true;
            }
            case "loaded" -> {                              // the start of the game: when everything was loaded, when the menu came, how smooth it was
                if (first) FRAMES.clear();
                if (ready == 0 && Hand.loaded(mc)) ready = ManagementFactory.getRuntimeMXBean().getUptime();
                if (!(Hand.screen(mc) != null && Hand.free(mc))) return false;
                List<Float> f = new ArrayList<>(FRAMES.subList(1, FRAMES.size()));
                f.sort(null);
                say(String.format(java.util.Locale.ROOT, "start: loaded after %.1f s, menu after %.1f s, %d frames, median %.1f ms, p90 %.1f ms, longest %.0f ms", ready / 1e3, ManagementFactory.getRuntimeMXBean().getUptime() / 1e3, f.size(), f.get(f.size() / 2), f.get((int) (f.size() * .9)), f.get(f.size() - 1)));
                return true;
            }
            case "reload" -> {
                if (first) mc.reloadResourcePacks();
                return t > 1 && Hand.free(mc) || fail(t, 40, "the resource packs were not reloaded");
            }
            case "break" -> {
                suffer.menu.SufferMenu.failed("A test", new IllegalStateException("on purpose"));
                return true;
            }
            case "damage" -> {                              // the next images of the video get the fault that was seen in a real game: a buffer of 31 bytes
                Object video = hidden(suffer.menu.Backdrop.class, "video", null);
                ByteBuffer glass = (ByteBuffer) hidden(video.getClass(), "glass", video);
                if (first) glass.limit(31);
                int n = (int) hidden(video.getClass(), "damaged", video);
                if (n < Integer.parseInt(s[1]) && suffer.menu.SufferMenu.on()) return fail(t, 10, "the video did not go on");
                glass.clear();
                say(n + " images damaged, menu " + (suffer.menu.SufferMenu.on() ? "on" : "off"));
                return true;
            }
            case "opening" -> {                             // the opening of the game once more, as if loading took so many seconds
                var introduced = Class.forName("suffer.menu.TitleMenu").getDeclaredField("introduced");
                introduced.setAccessible(true);
                introduced.setBoolean(null, false);
                Hand.opening(mc, new Loading(Float.parseFloat(s[1])));
                return true;
            }
            case "quit" -> {
                say("done");
                mc.stop();
                return true;
            }
            default -> throw new IllegalArgumentException("unknown step " + s[0]);
        }
    }

    private static boolean fail(double t, double limit, String what) {
        if (t > limit) throw new IllegalStateException(what);
        return false;
    }

    private static String name(Object o) {
        return o == null ? "nothing" : o.getClass().getName();
    }

    private static long cpu() {
        return ((com.sun.management.OperatingSystemMXBean) ManagementFactory.getOperatingSystemMXBean()).getProcessCpuTime();
    }

    private static AbstractWidget widget(Screen screen, String key) {
        for (GuiEventListener l : screen.children()) {
            if (l instanceof AbstractWidget w && (w.getMessage().getContents() instanceof net.minecraft.network.chat.contents.TranslatableContents c && c.getKey().equals(key) || w.getMessage().getString().replace(' ', '_').equals(key))) return w;
        }
        throw new IllegalStateException("no widget " + key + " on " + name(screen));
    }

    private static void move(Minecraft mc, double nx, double ny) {
        x = nx;
        y = ny;
        Hand.move(mc, nx * mc.getWindow().getScreenWidth(), ny * mc.getWindow().getScreenHeight());
    }

    private static void save(NativeImage img, Path file) {
        try (img) {
            img.writeToFile(file);
            say("shot " + file.getFileName() + " " + img.getWidth() + "x" + img.getHeight());
        } catch (Exception e) {
            say("ERROR cannot save " + file + ": " + e);
        }
    }

    private static Object hidden(Class<?> c, String name, Object of) throws ReflectiveOperationException {
        var f = c.getDeclaredField(name);
        f.setAccessible(true);
        return f.get(of);
    }

    /** Pretends to load for some seconds of the game's clock. */
    private static final class Loading implements ReloadInstance {
        private final long start = Util.getNanos();
        private final float seconds;

        Loading(float seconds) {
            this.seconds = seconds;
        }

        @Override
        public CompletableFuture<?> done() {
            return isDone() ? CompletableFuture.completedFuture(null) : new CompletableFuture<>();
        }

        @Override
        public float getActualProgress() {
            return Math.min(1, (Util.getNanos() - start) / 1e9f / seconds);
        }

        @Override
        public boolean isDone() {
            return getActualProgress() >= 1;
        }

        @Override
        public void checkExceptions() {}
    }
}
