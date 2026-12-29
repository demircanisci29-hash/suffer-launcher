package suffer.menu;

import net.fabricmc.api.ClientModInitializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/** The Liquid Black Hole menu. It only draws: every button, screen and setting is still Minecraft's own (or that of another mod). */
public final class SufferMenu implements ClientModInitializer {
    public static final Logger LOG = LoggerFactory.getLogger("Suffer Menu");
    private static final int TRIES = 3;
    private static int failures;
    private static long again;

    @Override
    public void onInitializeClient() {
        LOG.info("Liquid Black Hole menu, theme {}", Theme.active().id());
    }

    public static boolean on() {
        return failures == 0 || failures < TRIES && System.nanoTime() - again > 0;
    }

    /** A drawing problem must never cost the player the game: Minecraft's own menu takes over. After ten seconds this one tries again, at most twice. */
    public static void failed(String what, Throwable t) {
        if (!on()) return;
        failures++;
        again = System.nanoTime() + 10_000_000_000L;
        LOG.error("{} failed, using Minecraft's own menu {}", what, failures < TRIES ? "for ten seconds" : "until the next start", t);
    }
}
