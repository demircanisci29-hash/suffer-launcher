package suffer.menu.mixin;

import net.fabricmc.loader.api.FabricLoader;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.AbstractButton;
import net.minecraft.client.gui.components.AbstractWidget;
import net.minecraft.network.chat.Component;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import suffer.menu.SufferMenu;

/**
 * MaceFlow ("spearswap") paints every button outside of a world itself, with letters that lack those of many languages: "G?r?nt? Ayarlar?". While this menu is switched on its buttons
 * stay Minecraft's own, which are glass here. Only for this mod, because others also come along here to add something to a button.
 */
@Mixin(value = AbstractButton.class, priority = 900)
abstract class AbstractButtonMixin extends AbstractWidget {
    @Unique private static final boolean suffer$painter = FabricLoader.getInstance().isModLoaded("spearswap");

    private AbstractButtonMixin() {
        super(0, 0, 0, 0, Component.empty());
    }

    @Shadow protected abstract void renderContents(GuiGraphics g, int mx, int my, float partial);

    @Inject(method = "renderWidget", at = @At("HEAD"), cancellable = true)
    private void suffer$first(GuiGraphics g, int mx, int my, float partial, CallbackInfo ci) {
        if (!suffer$painter || Minecraft.getInstance().level != null || !SufferMenu.on()) return;
        renderContents(g, mx, my, partial);
        handleCursor(g);
        ci.cancel();
    }
}
