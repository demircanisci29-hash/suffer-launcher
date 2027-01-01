package suffer.probe;

import com.mojang.blaze3d.pipeline.RenderTarget;
import com.mojang.blaze3d.platform.InputConstants;
import java.util.function.LongSupplier;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.screens.LoadingOverlay;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.client.input.MouseButtonInfo;
import net.minecraft.server.packs.resources.ReloadInstance;
import net.minecraft.util.Util;
import suffer.probe.mixin.MouseAccess;

/** The probe's hand on the mouse and its eye on the screen; differs between Minecraft versions. */
final class Hand {
    private Hand() {}

    static Screen screen(Minecraft mc) {
        return mc.screen;
    }

    static boolean free(Minecraft mc) {
        return mc.getOverlay() == null;
    }

    static RenderTarget picture(Minecraft mc) {
        return mc.getMainRenderTarget();
    }

    static void move(Minecraft mc, double x, double y) {
        ((MouseAccess) mc.mouseHandler).probe$move(mc.getWindow().handle(), x, y);
    }

    /** The game's own clock, so that a film shows even movements no matter how long the pictures take. */
    static void clock(LongSupplier nanos) {
        Util.timeSource = nanos::getAsLong;
    }

    static void hud(Minecraft mc, boolean on) {
        mc.options.hideGui = !on;
    }

    static void button(Minecraft mc, int action) {
        ((MouseAccess) mc.mouseHandler).probe$button(mc.getWindow().handle(), new MouseButtonInfo(InputConstants.MOUSE_BUTTON_LEFT, 0), action);
    }

    static void opening(Minecraft mc, ReloadInstance loading) {
        mc.setScreen(new TitleScreen());
        mc.setOverlay(new LoadingOverlay(mc, loading, problem -> {}, false));
    }

    /** Has Minecraft loaded everything, even if the loading screen is still there? */
    static boolean loaded(Minecraft mc) throws ReflectiveOperationException {
        if (mc.getOverlay() == null) return true;
        for (var field : LoadingOverlay.class.getDeclaredFields()) {
            if (field.getType() != ReloadInstance.class) continue;
            field.setAccessible(true);
            return ((ReloadInstance) field.get(mc.getOverlay())).isDone();
        }
        return false;
    }

    static void show(Minecraft mc, Screen s) {
        mc.setScreen(s);
    }

    static void quiet(Minecraft mc) {
        mc.getToastManager().clear();
    }
}
