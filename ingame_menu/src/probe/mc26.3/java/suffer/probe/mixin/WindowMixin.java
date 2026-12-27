package suffer.probe.mixin;

import com.mojang.blaze3d.platform.Window;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.ModifyArg;

/** The game runs in a window nobody sees, so a test never disturbs the person at the computer. */
@Mixin(Window.class)
abstract class WindowMixin {
    @ModifyArg(method = "createWindow", at = @At(value = "INVOKE", target = "Lcom/mojang/renderpearl/api/device/GpuBackend;createWindow(Ljava/lang/String;IIJ)J"), index = 3)
    private long probe$hidden(long flags) {
        return flags | 8;                      // SDL_WINDOW_HIDDEN
    }
}
