package suffer.menu;

import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.renderpearl.api.GpuFormat;
import com.mojang.renderpearl.api.textures.GpuTexture;
import com.mojang.renderpearl.api.textures.GpuTextureView;
import java.nio.ByteBuffer;

/** A picture on the graphics card: grey (one byte per pixel) or in colour (RGBA). */
public final class Tex {
    private final GpuTexture texture;
    private final GpuTextureView view;

    Tex(String name, int width, int height, boolean colour) {
        texture = RenderSystem.getDevice().createTexture("suffer menu " + name, GpuTexture.USAGE_COPY_DST | GpuTexture.USAGE_TEXTURE_BINDING, colour ? GpuFormat.RGBA8_UNORM : GpuFormat.R8_UNORM, width, height, 1, 1);
        view = RenderSystem.getDevice().createTextureView(texture);
    }

    void write(ByteBuffer pixels) {
        RenderSystem.getDevice().createCommandEncoder().writeToTexture(texture, pixels, 0, 0, 0, 0, texture.getWidth(0), texture.getHeight(0));
    }

    /** Not before the frame that shows it has been drawn. */
    void close() {
        view.close();
        texture.close();
    }

    public GpuTextureView view() {
        return view;
    }
}
