package suffer.menu;

import com.mojang.blaze3d.pipeline.PipelineCache;
import com.mojang.blaze3d.systems.RenderSystem;
import com.mojang.blaze3d.vertex.DefaultVertexFormat;
import com.mojang.renderpearl.api.pipeline.BindGroupLayout;
import com.mojang.renderpearl.api.pipeline.BlendFunction;
import com.mojang.renderpearl.api.pipeline.ColorTargetState;
import com.mojang.renderpearl.api.pipeline.CompiledRenderPipeline;
import com.mojang.renderpearl.api.pipeline.PrimitiveTopology;
import com.mojang.renderpearl.api.pipeline.RenderPipeline;
import com.mojang.renderpearl.api.pipeline.ShaderSource;
import com.mojang.renderpearl.api.pipeline.ShaderType;
import com.mojang.renderpearl.api.vertex.VertexFormat;
import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.util.EnumMap;
import java.util.IdentityHashMap;
import java.util.Map;
import net.minecraft.client.renderer.BindGroupLayouts;
import net.minecraft.resources.Identifier;

/** The shaders of {@link Quads.Look}, compiled for Minecraft 26.3 (OpenGL or Vulkan). */
public final class Shaders {
    private static final Map<Quads.Look, RenderPipeline> ALL = new EnumMap<>(Quads.Look.class);
    private static final Map<RenderPipeline, CompiledRenderPipeline> COMPILED = new IdentityHashMap<>();

    static {
        BlendFunction ink = BlendFunction.TRANSLUCENT_PREMULTIPLIED_ALPHA;
        ALL.put(Quads.Look.VIDEO, base("video", "video", DefaultVertexFormat.POSITION_TEX_COLOR, BindGroupLayouts.SAMPLER0_SAMPLER1_SAMPLER2).withColorTargetState(ColorTargetState.DEFAULT).build());
        ALL.put(Quads.Look.GLOW, base("glow", "glow", DefaultVertexFormat.POSITION_TEX_COLOR, null).withColorTargetState(new ColorTargetState(BlendFunction.ADDITIVE)).build());
        ALL.put(Quads.Look.INK, base("ink", "ink", DefaultVertexFormat.POSITION_COLOR_TEX_LIGHTMAP, BindGroupLayouts.SAMPLER0).withColorTargetState(new ColorTargetState(ink)).build());
        ALL.put(Quads.Look.GLASS, base("glass", "glass", DefaultVertexFormat.ENTITY, BindGroupLayouts.SAMPLER0_SAMPLER1).withColorTargetState(new ColorTargetState(ink)).build());
        ALL.put(Quads.Look.GLASS_PLAIN, base("glass_plain", "glass", DefaultVertexFormat.ENTITY, null).withColorTargetState(new ColorTargetState(ink)).withShaderDefine("PLAIN").build());
        ALL.put(Quads.Look.ORB, base("orb", "orb", DefaultVertexFormat.ENTITY, BindGroupLayouts.SAMPLER0_SAMPLER1_SAMPLER2).withColorTargetState(new ColorTargetState(ink)).build());
        ALL.put(Quads.Look.LOGO, base("logo", "logo", DefaultVertexFormat.ENTITY, BindGroupLayouts.SAMPLER0).withColorTargetState(new ColorTargetState(ink)).build());
        ALL.put(Quads.Look.SKIN, base("skin", "skin", DefaultVertexFormat.POSITION_TEX_COLOR, BindGroupLayouts.SAMPLER0).withColorTargetState(new ColorTargetState(ink)).build());
        ALL.put(Quads.Look.FILM, base("film", "film", DefaultVertexFormat.POSITION_TEX_COLOR, null).withColorTargetState(new ColorTargetState(ink)).build());
    }

    private Shaders() {}

    private static RenderPipeline.Builder base(String name, String shader, VertexFormat format, BindGroupLayout textures) {
        Identifier id = Identifier.fromNamespaceAndPath("suffer_menu", shader);
        RenderPipeline.Builder b = RenderPipeline.builder().withLocation(Identifier.fromNamespaceAndPath("suffer_menu", "pipeline/" + name)).withVertexShader(id).withFragmentShader(id)
            .withBindGroupLayout(BindGroupLayouts.PROJECTION).withBindGroupLayout(BindGroupLayouts.DYNAMIC_TRANSFORMS).withVertexBinding(0, format).withPrimitiveTopology(PrimitiveTopology.QUADS).withCull(false);
        return textures == null ? b : b.withBindGroupLayout(textures);
    }

    static RenderPipeline pipeline(Quads.Look look) {
        ready();
        return ALL.get(look);
    }

    /** Compiles everything when something of the menu is drawn for the first time. */
    static void ready() {
        if (!COMPILED.isEmpty()) return;
        PipelineCache cache = new PipelineCache(RenderSystem.getDevice(), new Source());
        for (RenderPipeline p : ALL.values()) {
            CompiledRenderPipeline c = cache.get(p);
            if (c == null) throw new IllegalStateException("Shader " + p.getLocation() + " was rejected by the graphics driver");
            COMPILED.put(p, c);
        }
    }

    /** Minecraft looks for compiled shaders in its resource packs; these are only known here. Null for all others. */
    public static CompiledRenderPipeline compiled(RenderPipeline p) {
        return COMPILED.get(p);
    }

    private static final class Source implements ShaderSource {
        @Override
        public String getShader(Identifier id, ShaderType type) {
            String path = "/assets/" + id.getNamespace() + "/shaders/" + id.getPath() + (type == ShaderType.VERTEX ? ".vsh" : ".fsh");
            try (InputStream in = Shaders.class.getResourceAsStream(path)) {
                return in == null ? null : new String(in.readAllBytes(), StandardCharsets.UTF_8);
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        }

        @Override
        public CachedIncludeSource getInclude(Identifier id) {
            return CachedIncludeSource.createError("the menu has no includes");
        }

        @Override
        public void close() {}
    }
}
