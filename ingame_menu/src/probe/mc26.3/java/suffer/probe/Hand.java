package suffer.probe;

import com.mojang.blaze3d.pipeline.RenderTarget;
import com.mojang.blaze3d.platform.InputConstants;
import java.util.function.LongSupplier;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.input.MouseButtonInfo;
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
}
