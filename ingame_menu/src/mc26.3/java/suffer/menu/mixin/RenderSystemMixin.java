package suffer.menu.mixin;

import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.renderpearl.api.pipeline.CompiledRenderPipeline;
import com.mojang.renderpearl.api.pipeline.RenderPipeline;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;
import suffer.menu.Shaders;

@Mixin(RenderSystem.class)
abstract class RenderSystemMixin {
    @Inject(method = "getCompiledPipelineNullable", at = @At("HEAD"), cancellable = true)
    private static void suffer$own(RenderPipeline pipeline, CallbackInfoReturnable<CompiledRenderPipeline> cir) {
        CompiledRenderPipeline own = Shaders.compiled(pipeline);
        if (own != null) cir.setReturnValue(own);
    }
}
