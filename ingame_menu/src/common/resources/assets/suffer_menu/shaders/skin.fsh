#version 330
#extension GL_ARB_separate_shader_objects : require
// Minecraft's own pixel pictures (Steve, blocks, grass) in the light that was calculated for every corner. uv.z is 1 / distance: the picture follows the perspective.
uniform sampler2D Sampler0;
layout(location = 0) in vec3 uv;
layout(location = 1) in vec4 tint;
layout(location = 0) out vec4 fragColor;
void main() {
    vec4 t = texture(Sampler0, uv.xy / uv.z);
    if (t.a < 0.1) discard;
    fragColor = vec4(t.rgb * tint.rgb, 1.0) * tint.a;
}
