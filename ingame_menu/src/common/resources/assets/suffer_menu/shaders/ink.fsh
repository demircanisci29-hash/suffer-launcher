#version 330
#extension GL_ARB_separate_shader_objects : require
// Letters, icons and the word mark from distance fields. style: extra weight, strength of the glow around the shape.
uniform sampler2D Sampler0;
layout(location = 0) in vec2 uv;
layout(location = 1) in vec4 tint;
layout(location = 2) flat in vec2 style;
layout(location = 0) out vec4 fragColor;
void main() {
    float d = texture(Sampler0, uv).r, soft = max(fwidth(d) * 0.72, 0.004), edge = 0.5 - style.x;
    float shape = smoothstep(edge - soft, edge + soft, d), halo = style.y * pow(clamp(d / edge, 0.0, 1.0), 3.0) * (1.0 - shape);
    fragColor = vec4(tint.rgb * tint.a * (shape + halo), tint.a * shape);
}
