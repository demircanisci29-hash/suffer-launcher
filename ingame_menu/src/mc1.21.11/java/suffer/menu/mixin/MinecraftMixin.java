package suffer.menu.mixin;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.screens.Screen;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.ModifyVariable;
import suffer.menu.SufferTitleScreen;

/** Opens the new title screen instead of the old one, no matter who asks for it. */
@Mixin(Minecraft.class)
abstract class MinecraftMixin {
    @ModifyVariable(method = "setScreen", at = @At("HEAD"), argsOnly = true)
    private Screen suffer$asked(Screen s) {
        return SufferTitleScreen.instead(s);
    }

    /** `setScreen(null)` without a world creates a title screen itself. */
    @ModifyVariable(method = "setScreen", at = @At("STORE"), argsOnly = true)
    private Screen suffer$created(Screen s) {
        return SufferTitleScreen.instead(s);
    }
}
