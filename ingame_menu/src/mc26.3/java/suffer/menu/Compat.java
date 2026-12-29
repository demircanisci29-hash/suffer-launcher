package suffer.menu;

import com.mojang.blaze3d.platform.InputConstants;
import java.io.IOException;
import java.io.InputStream;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.Font;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.components.PlayerFaceExtractor;
import net.minecraft.client.gui.components.Renderable;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.world.entity.player.PlayerSkin;

/** The few calls that are named differently in the supported Minecraft versions. Every version has a class of this name. */
public final class Compat {
    private Compat() {}

    public static Screen screen() {
        return Minecraft.getInstance().gui.screen();
    }

    static void show(Canvas g, Renderable r, int mx, int my, float partial) {
        r.extractRenderState((GuiGraphicsExtractor) g, mx, my, partial);
    }

    static void text(Canvas g, Font font, Component text, int x, int y, int color) {
        ((GuiGraphicsExtractor) g).text(font, text, x, y, color, false);
    }

    static void face(Canvas g, PlayerSkin skin, int x, int y, int size, int color) {
        PlayerFaceExtractor.extractRenderState((GuiGraphicsExtractor) g, skin, x, y, size, color);
    }

    static void fill(Canvas g, int w, int h, int color) {
        ((GuiGraphicsExtractor) g).fill(0, 0, w, h, color);
    }

    static void nextLayer(Canvas g) {
        ((GuiGraphicsExtractor) g).nextStratum();
    }

    /** One of Minecraft's own files, no matter which resource packs are active. */
    static InputStream vanilla(String path) throws IOException {
        return Minecraft.getInstance().getVanillaPackResources().asResourceManager().open(Identifier.withDefaultNamespace(path));
    }

    /** Is one of the keys held down that people press when they do not want to wait? */
    static boolean hurry() {
        return InputConstants.isKeyDown(InputConstants.KEY_SPACE) || InputConstants.isKeyDown(InputConstants.KEY_ESCAPE) || InputConstants.isKeyDown(InputConstants.KEY_RETURN);
    }
}
