#version 330
#extension GL_ARB_separate_shader_objects : require
// Minecraft's own pixel pictures (Steve, blocks) in the light that was calculated for every corner.
uniform sampler2D Sampler0;
layout(location = 0) in vec2 uv;
layout(location = 1) in vec4 tint;
layout(location = 0) out vec4 fragColor;
void main() {
    vec4 t = texture(Sampler0, uv);
    if (t.a < 0.1) discard;
    fragColor = vec4(t.rgb * tint.rgb, 1.0) * tint.a;
}
