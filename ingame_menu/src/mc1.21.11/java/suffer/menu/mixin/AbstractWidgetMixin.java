package suffer.menu.mixin;

import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.AbstractWidget;
import net.minecraft.client.gui.components.WidgetTooltipHolder;
import org.spongepowered.asm.mixin.Final;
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
    @Shadow @Final private WidgetTooltipHolder tooltip;
    @Unique private boolean suffer$unseen;

    @Shadow protected abstract void handleCursor(GuiGraphics g);

    @Inject(method = "render", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/gui/components/AbstractWidget;renderWidget(Lnet/minecraft/client/gui/GuiGraphics;IIF)V"), cancellable = true)
    private void suffer$hide(GuiGraphics g, int mx, int my, float partial, CallbackInfo ci) {
        if (!suffer$unseen) return;
        handleCursor(g);
        AbstractWidget self = (AbstractWidget) (Object) this;
        tooltip.refreshTooltipForNextRenderPass(g, mx, my, self.isHovered(), self.isFocused(), self.getRectangle());
        ci.cancel();
    }

    @Override
    public void suffer$notice(Canvas g, int mx, int my, float partial) {
        suffer$unseen = true;
        try {
            ((AbstractWidget) (Object) this).render((GuiGraphics) g, mx, my, partial);
        } finally {
            suffer$unseen = false;
        }
    }
}
