package suffer.menu;

import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.blaze3d.vertex.VertexConsumer;
import com.mojang.renderpearl.api.pipeline.RenderPipeline;
import com.mojang.renderpearl.api.textures.FilterMode;
import com.mojang.renderpearl.api.textures.GpuSampler;
import net.minecraft.client.gui.navigation.ScreenRectangle;
import net.minecraft.client.gui.render.TextureSetup;
import net.minecraft.client.renderer.state.gui.GuiElementRenderState;

/** Hands quads to Minecraft's GUI renderer. */
public record Element(Quads quads, RenderPipeline pipeline, TextureSetup textureSetup) implements GuiElementRenderState {
    public Element(Quads q) {
        this(q, Shaders.pipeline(q.look()), textures(q.textures(), q.look() == Quads.Look.SKIN ? FilterMode.NEAREST : FilterMode.LINEAR));
    }

    private static TextureSetup textures(Tex[] t, FilterMode filter) {
        GpuSampler s = RenderSystem.getSamplerCache().getClampToEdge(filter);
        return switch (t.length) {
            case 0 -> TextureSetup.noTexture();
            case 1 -> TextureSetup.singleTexture(t[0].view(), s);
            case 2 -> TextureSetup.doubleTexture(t[0].view(), s, t[1].view(), s);
            default -> new TextureSetup(t[0].view(), t[1].view(), t[2].view(), s, s, s);
        };
    }

    @Override
    public void buildVertices(VertexConsumer c) {
        quads.write(c);
    }

    @Override
    public ScreenRectangle scissorArea() {
        return quads.clip();
    }

    @Override
    public ScreenRectangle bounds() {
        return quads.bounds();
    }
}
