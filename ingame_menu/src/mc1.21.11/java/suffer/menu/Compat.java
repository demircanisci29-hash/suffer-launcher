package suffer.menu;

import com.mojang.blaze3d.platform.InputConstants;
import java.io.IOException;
import java.io.InputStream;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.PlayerFaceRenderer;
import net.minecraft.client.gui.components.Renderable;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.client.resources.sounds.SimpleSoundInstance;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.util.Util;
import net.minecraft.world.entity.player.PlayerSkin;

/** The few calls that are named differently in the supported Minecraft versions. Every version has a class of this name. */
public final class Compat {
    private Compat() {}

    public static Screen screen() {
        return Minecraft.getInstance().screen;
    }

    /** Is the title screen the first menu? */
    static boolean title() {
        return screen() instanceof TitleScreen;
    }

    static void show(Canvas g, Renderable r, int mx, int my, float partial) {
        r.render((GuiGraphics) g, mx, my, partial);
    }

    static void text(Canvas g, Font font, Component text, int x, int y, int color) {
        ((GuiGraphics) g).drawString(font, text, x, y, color, false);
    }

    static void face(Canvas g, PlayerSkin skin, int x, int y, int size, int color) {
        PlayerFaceRenderer.draw((GuiGraphics) g, skin, x, y, size, color);
    }

    static void fill(Canvas g, int w, int h, int color) {
        ((GuiGraphics) g).fill(0, 0, w, h, color);
    }

    static void nextLayer(Canvas g) {
        ((GuiGraphics) g).nextStratum();
    }

    /** One of Minecraft's own files, no matter which resource packs are active. */
    static InputStream vanilla(String path) throws IOException {
        return Minecraft.getInstance().getVanillaPackResources().asProvider().open(Identifier.withDefaultNamespace(path));
    }

    /** Is one of the keys held down that people press when they do not want to wait? */
    static boolean hurry() {
        return InputConstants.isKeyDown(Minecraft.getInstance().getWindow(), InputConstants.KEY_SPACE) || InputConstants.isKeyDown(Minecraft.getInstance().getWindow(), InputConstants.KEY_ESCAPE) || InputConstants.isKeyDown(Minecraft.getInstance().getWindow(), InputConstants.KEY_RETURN);
    }

    /** The game's own clock. */
    static long now() {
        return Util.getNanos();
    }

    /** The pointer in GUI pixels. */
    static float mouseX() {
        Minecraft mc = Minecraft.getInstance();
        return (float) mc.mouseHandler.getScaledXPos(mc.getWindow());
    }

    static float mouseY() {
        Minecraft mc = Minecraft.getInstance();
        return (float) mc.mouseHandler.getScaledYPos(mc.getWindow());
    }

    /** One pixel of the screen in GUI pixels. */
    static float pixel() {
        return 1f / Minecraft.getInstance().getWindow().getGuiScale();
    }

    /** The player's own settings: no bright flashes, and how strongly effects may shake the picture. */
    static boolean calm() {
        return Minecraft.getInstance().options.hideLightningFlash().get();
    }

    static float effects() {
        return Minecraft.getInstance().options.screenEffectScale().get().floatValue();
    }

    /** One of Minecraft's own sounds. */
    static void sound(String id, float pitch, float volume) {
        Minecraft.getInstance().getSoundManager().play(SimpleSoundInstance.forUI(SoundEvent.createVariableRangeEvent(Identifier.withDefaultNamespace(id)), pitch, volume));
    }
}
