package suffer.menu.mixin;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.screens.Screen;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import suffer.menu.Backdrop;
import suffer.menu.Canvas;
import suffer.menu.SufferTitleScreen;
import suffer.menu.Transition;

/** The black hole behind the menus that show Minecraft's panorama, the lights above it, and a short movement when a menu opens.
 * The low number makes it the first to be asked, before other mods that put something behind the menus. */
@Mixin(value = Screen.class, priority = 900)
abstract class ScreenMixin {
    @Shadow @Final protected Minecraft minecraft;
    @Shadow public int width;
    @Shadow public int height;
    @Unique private boolean suffer$moved;

    @Shadow public abstract boolean isPauseScreen();

    @Inject(method = "renderWithTooltipAndSubtitles", at = @At("HEAD"))
    private void suffer$frame(GuiGraphics g, int mx, int my, float partial, CallbackInfo ci) {
        Backdrop.frame();
    }

    @Inject(method = "renderPanorama", at = @At("HEAD"), cancellable = true)
    private void suffer$video(GuiGraphics g, float partial, CallbackInfo ci) {
        if (Backdrop.behind((Canvas) g, width, height)) ci.cancel();
    }

    @Inject(method = "renderWithTooltipAndSubtitles", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/gui/screens/Screen;render(Lnet/minecraft/client/gui/GuiGraphics;IIF)V"))
    private void suffer$open(GuiGraphics g, int mx, int my, float partial, CallbackInfo ci) {
        Screen self = (Screen) (Object) this;
        suffer$moved = false;
        if (self instanceof SufferTitleScreen) return;
        Backdrop.shine((Canvas) g, height, .85f);
        float way = minecraft.level == null || isPauseScreen() ? Transition.way(self) : 0;
        if (way > 0) {
            suffer$moved = true;
            g.pose().pushMatrix();
            g.pose().translate(0, way);
        }
    }

    @Inject(method = "renderWithTooltipAndSubtitles", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/gui/screens/Screen;render(Lnet/minecraft/client/gui/GuiGraphics;IIF)V", shift = At.Shift.AFTER))
    private void suffer$opened(GuiGraphics g, int mx, int my, float partial, CallbackInfo ci) {
        if (suffer$moved) g.pose().popMatrix();
        suffer$moved = false;
    }
}
