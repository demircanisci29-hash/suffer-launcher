package suffer.menu.mixin;

import com.mojang.renderpearl.api.pipeline.RenderPipeline;
import java.util.ArrayDeque;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.navigation.ScreenRectangle;
import net.minecraft.client.renderer.state.gui.GuiRenderState;
import net.minecraft.resources.Identifier;
import org.joml.Matrix3x2fStack;
import org.spongepowered.asm.mixin.Final;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.Unique;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import suffer.menu.Canvas;
import suffer.menu.Element;
import suffer.menu.Quads;
import suffer.menu.Widgets;

/** Glass instead of Minecraft's widget sprites, and access to what the menu needs for drawing. */
@Mixin(GuiGraphicsExtractor.class)
abstract class GuiGraphicsExtractorMixin implements Canvas {
    @Shadow @Final private GuiRenderState guiRenderState;
    @Shadow @Final private Matrix3x2fStack pose;
    /** The same as Minecraft's scissor stack, whose class is not accessible from here. */
    @Unique private ArrayDeque<ScreenRectangle> suffer$clips;

    @Inject(method = "blitSprite(Lcom/mojang/renderpearl/api/pipeline/RenderPipeline;Lnet/minecraft/resources/Identifier;IIIII)V", at = @At("HEAD"), cancellable = true)
    private void suffer$glass(RenderPipeline pipeline, Identifier sprite, int x, int y, int w, int h, int color, CallbackInfo ci) {
        if (Widgets.sprite(this, sprite, x, y, w, h, color)) ci.cancel();
    }

    @Inject(method = "enableScissor", at = @At("HEAD"))
    private void suffer$clip(int x0, int y0, int x1, int y1, CallbackInfo ci) {
        if (suffer$clips == null) suffer$clips = new ArrayDeque<>();
        ScreenRectangle r = new ScreenRectangle(x0, y0, x1 - x0, y1 - y0).transformAxisAligned(pose), before = suffer$clips.peekLast();
        if (before != null) r = r.intersection(before);
        suffer$clips.addLast(r == null ? ScreenRectangle.empty() : r);
    }

    @Inject(method = "disableScissor", at = @At("HEAD"))
    private void suffer$unclip(CallbackInfo ci) {
        if (suffer$clips != null) suffer$clips.pollLast();
    }

    @Override
    public Matrix3x2fStack suffer$pose() {
        return pose;
    }

    @Override
    public ScreenRectangle suffer$clip() {
        return suffer$clips == null ? null : suffer$clips.peekLast();
    }

    @Override
    public void suffer$draw(Quads q) {
        guiRenderState.addGuiElement(new Element(q));
    }
}
