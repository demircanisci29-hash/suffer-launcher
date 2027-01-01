package suffer.menu;

import com.mojang.blaze3d.pipeline.BlendFunction;
import com.mojang.blaze3d.pipeline.RenderPipeline;
import com.mojang.blaze3d.platform.DepthTestFunction;
import com.mojang.blaze3d.shaders.ShaderType;
import com.mojang.blaze3d.shaders.UniformType;
import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.blaze3d.vertex.DefaultVertexFormat;
import com.mojang.blaze3d.vertex.VertexFormat;
import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.util.EnumMap;
import java.util.Map;
import net.minecraft.resources.Identifier;

/** The shaders of {@link Quads.Look}, compiled for Minecraft 1.21.11. */
final class Shaders {
    private static final Map<Quads.Look, RenderPipeline> ALL = new EnumMap<>(Quads.Look.class);

    static {
        ALL.put(Quads.Look.VIDEO, base("video", "video", DefaultVertexFormat.POSITION_TEX_COLOR).withoutBlend().withSampler("Sampler0").withSampler("Sampler1").withSampler("Sampler2").build());
        ALL.put(Quads.Look.GLOW, base("glow", "glow", DefaultVertexFormat.POSITION_TEX_COLOR).withBlend(BlendFunction.ADDITIVE).build());
        ALL.put(Quads.Look.INK, base("ink", "ink", DefaultVertexFormat.POSITION_COLOR_TEX_LIGHTMAP).withBlend(BlendFunction.TRANSLUCENT_PREMULTIPLIED_ALPHA).withSampler("Sampler0").build());
        ALL.put(Quads.Look.GLASS, base("glass", "glass", DefaultVertexFormat.NEW_ENTITY).withBlend(BlendFunction.TRANSLUCENT_PREMULTIPLIED_ALPHA).withSampler("Sampler0").withSampler("Sampler1").build());
        ALL.put(Quads.Look.GLASS_PLAIN, base("glass_plain", "glass", DefaultVertexFormat.NEW_ENTITY).withBlend(BlendFunction.TRANSLUCENT_PREMULTIPLIED_ALPHA).withShaderDefine("PLAIN").build());
        ALL.put(Quads.Look.ORB, base("orb", "orb", DefaultVertexFormat.NEW_ENTITY).withBlend(BlendFunction.TRANSLUCENT_PREMULTIPLIED_ALPHA).withSampler("Sampler0").withSampler("Sampler1").withSampler("Sampler2").build());
        ALL.put(Quads.Look.LOGO, base("logo", "logo", DefaultVertexFormat.NEW_ENTITY).withBlend(BlendFunction.TRANSLUCENT_PREMULTIPLIED_ALPHA).withSampler("Sampler0").build());
        ALL.put(Quads.Look.SKIN, base("skin", "skin", DefaultVertexFormat.POSITION_TEX_COLOR).withBlend(BlendFunction.TRANSLUCENT_PREMULTIPLIED_ALPHA).withSampler("Sampler0").build());
        ALL.put(Quads.Look.FILM, base("film", "film", DefaultVertexFormat.POSITION_TEX_COLOR).withBlend(BlendFunction.TRANSLUCENT_PREMULTIPLIED_ALPHA).build());
    }

    private Shaders() {}

    private static RenderPipeline.Builder base(String name, String shader, VertexFormat format) {
        Identifier id = Identifier.fromNamespaceAndPath("suffer_menu", shader);
        return RenderPipeline.builder().withLocation(Identifier.fromNamespaceAndPath("suffer_menu", "pipeline/" + name)).withVertexShader(id).withFragmentShader(id)
            .withUniform("DynamicTransforms", UniformType.UNIFORM_BUFFER).withUniform("Projection", UniformType.UNIFORM_BUFFER)
            .withVertexFormat(format, VertexFormat.Mode.QUADS).withDepthTestFunction(DepthTestFunction.NO_DEPTH_TEST).withDepthWrite(false).withCull(false);
    }

    /** Compiles everything before the menu appears. */
    static void ready() {
        for (Quads.Look look : Quads.Look.values()) pipeline(look);
    }

    /** Minecraft forgets compiled shaders when resource packs are reloaded, so this compiles it again if necessary. Normally it is only looked up. */
    static RenderPipeline pipeline(Quads.Look look) {
        RenderPipeline p = ALL.get(look);
        if (!RenderSystem.getDevice().precompilePipeline(p, Shaders::source).isValid()) throw new IllegalStateException("Shader " + p.getLocation() + " was rejected by the graphics driver");
        return p;
    }

    /** Written for the newer version; here places in the vertex are found by name, so the numbers are left out. */
    private static String source(Identifier id, ShaderType type) {
        String path = "/assets/" + id.getNamespace() + "/shaders/" + id.getPath() + (type == ShaderType.VERTEX ? ".vsh" : ".fsh");
        try (InputStream in = Shaders.class.getResourceAsStream(path)) {
            return in == null ? null : new String(in.readAllBytes(), StandardCharsets.UTF_8).replaceAll("layout\\(location = \\d+\\) ", "").replaceAll("#extension [^\\n]*\\n", "");
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }
}
