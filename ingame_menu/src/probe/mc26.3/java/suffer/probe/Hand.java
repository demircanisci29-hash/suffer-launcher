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

/** The probe's hand on the mouse and its eye on the screen; differs between Minecraft versions. */
final class Hand {
    private Hand() {}

    static Screen screen(Minecraft mc) {
        return mc.gui.screen();
    }

    static boolean free(Minecraft mc) {
        return mc.gui.overlay() == null;
    }

    static RenderTarget picture(Minecraft mc) {
        return mc.gameRenderer.mainRenderTarget();
    }

    static void move(Minecraft mc, double x, double y) {
        mc.mouseHandler.onMove(mc.getWindow().handle(), x, y, x - mc.mouseHandler.xpos(), y - mc.mouseHandler.ypos());
    }

    /** The game's own clock, so that a film shows even movements no matter how long the pictures take. */
    static void clock(LongSupplier nanos) {
        Util.setTimeSource(nanos::getAsLong);
    }

    static void hud(Minecraft mc, boolean on) {
        if (mc.gui.hud.isHidden() == on) mc.gui.hud.toggle();
    }

    static void button(Minecraft mc, int action) {
        mc.mouseHandler.onButton(mc.getWindow().handle(), new MouseButtonInfo(InputConstants.MOUSE_BUTTON_LEFT, 0), action);
    }

    static void opening(Minecraft mc, ReloadInstance loading) {
        mc.gui.setScreen(new TitleScreen());
        mc.gui.setOverlay(new LoadingOverlay(mc, loading, problem -> {}, false));
    }

    /** Has Minecraft loaded everything, even if the loading screen is still there? */
    static boolean loaded(Minecraft mc) throws ReflectiveOperationException {
        if (mc.gui.overlay() == null) return true;
        for (var field : LoadingOverlay.class.getDeclaredFields()) {
            if (field.getType() != ReloadInstance.class) continue;
            field.setAccessible(true);
            return ((ReloadInstance) field.get(mc.gui.overlay())).isDone();
        }
        return false;
    }

    static void show(Minecraft mc, Screen s) {
        mc.gui.setScreen(s);
    }

    static void quiet(Minecraft mc) {
        mc.gui.toastManager().clear();
    }
}
