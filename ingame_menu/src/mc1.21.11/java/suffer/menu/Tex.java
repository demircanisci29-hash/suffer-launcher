package suffer.menu;

import com.mojang.blaze3d.platform.NativeImage;
import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.blaze3d.textures.GpuTexture;
import com.mojang.blaze3d.textures.GpuTextureView;
import com.mojang.blaze3d.textures.TextureFormat;
import java.nio.ByteBuffer;

/** A picture on the graphics card: grey (one byte per pixel) or in colour (RGBA). */
public final class Tex {
    private final GpuTexture texture;
    private final GpuTextureView view;
    private final NativeImage.Format format;

    Tex(String name, int width, int height, boolean colour) {
        texture = RenderSystem.getDevice().createTexture("suffer menu " + name, GpuTexture.USAGE_COPY_DST | GpuTexture.USAGE_TEXTURE_BINDING, colour ? TextureFormat.RGBA8 : TextureFormat.RED8, width, height, 1, 1);
        view = RenderSystem.getDevice().createTextureView(texture);
        format = colour ? NativeImage.Format.RGBA : NativeImage.Format.LUMINANCE;
    }

    void write(ByteBuffer pixels) {
        RenderSystem.getDevice().createCommandEncoder().writeToTexture(texture, pixels, format, 0, 0, 0, 0, texture.getWidth(0), texture.getHeight(0));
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
