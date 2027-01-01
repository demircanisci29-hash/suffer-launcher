package suffer.menu.mixin;

import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.components.AbstractWidget;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import suffer.menu.Canvas;
import suffer.menu.Unseen;

/** The title screen draws the buttons itself. Making Minecraft's own ones transparent is not enough for that: other mods draw buttons of their own in their place. */
@Mixin(AbstractWidget.class)
abstract class AbstractWidgetMixin implements Unseen {
    @Unique private boolean suffer$unseen;

    @Shadow protected abstract void extractTooltipForNextRenderPass(GuiGraphicsExtractor g, int mx, int my);

    @Shadow protected abstract void handleCursor(GuiGraphicsExtractor g);

    @Inject(method = "extractRenderState", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/gui/components/AbstractWidget;extractWidgetRenderState(Lnet/minecraft/client/gui/GuiGraphicsExtractor;IIF)V"), cancellable = true)
    private void suffer$hide(GuiGraphicsExtractor g, int mx, int my, float partial, CallbackInfo ci) {
        if (!suffer$unseen) return;
        handleCursor(g);
        extractTooltipForNextRenderPass(g, mx, my);
        ci.cancel();
    }

    @Override
    public void suffer$notice(Canvas g, int mx, int my, float partial) {
        suffer$unseen = true;
        try {
            ((AbstractWidget) (Object) this).extractRenderState((GuiGraphicsExtractor) g, mx, my, partial);
        } finally {
            suffer$unseen = false;
        }
    }
}
