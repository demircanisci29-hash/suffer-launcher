package suffer.probe.mixin;

import net.minecraft.client.Minecraft;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import suffer.probe.Probe;

@Mixin(Minecraft.class)
abstract class TickMixin {
    @Inject(method = "runTick", at = @At("HEAD"))
    private void probe$frame(boolean render, CallbackInfo ci) {
        Probe.frame((Minecraft) (Object) this);
    }
}
