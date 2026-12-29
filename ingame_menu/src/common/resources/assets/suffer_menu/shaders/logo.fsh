#version 330
#extension GL_ARB_separate_shader_objects : require
// The Mojang logo while the black hole swallows it. For every pixel this looks up which place of the logo has flowed there: the same movement as
// in Pull.java, backwards. What is about to fall in gets hot. Lengths are fractions of the screen height, seen from the middle of the hole.
uniform sampler2D Sampler0;                                                // Minecraft's own picture: the left half above the right half
layout(location = 0) in vec2 at;
layout(location = 1) flat in vec4 place;                                   // middle of the logo, half its width and height
layout(location = 2) flat in vec2 hole;                                    // how far it has reached out, radius of its shadow
layout(location = 3) in vec4 tint;
layout(location = 0) out vec4 fragColor;
const float TURN = 1.35, FLAT = 0.55;
float logo(vec2 p) {
    if (abs(p.x) >= 1.0 || abs(p.y) >= 1.0) return 0.0;
    float v = clamp(p.y * 0.25 + 0.25, 0.002, 0.498);
    return texture(Sampler0, p.x < 0.0 ? vec2(p.x + 1.0, v) : vec2(p.x, v + 0.5)).a;
}
void main() {
    vec2 e = vec2(at.x, at.y / FLAT);
    float r = max(length(e), 1e-4), before = sqrt(r * r + hole.x * hole.x), turn = -TURN * log(before / r), c = cos(turn), s = sin(turn);
    vec2 o = vec2(c * e.x - s * e.y, s * e.x + c * e.y) * before / r, p = (vec2(o.x, o.y * FLAT) - place.xy) / place.zw;
    vec2 dx = dFdx(p), dy = dFdy(p);
    float v = 0.0;
    for (int i = 0; i < 9; i++) v += logo(p + dx * (float(i % 3) - 1.0) / 3.0 + dy * (float(i / 3) - 1.0) / 3.0);
    v /= 9.0;
    float moved = smoothstep(0.0, 0.05, hole.x), hot = moved * smoothstep(0.34, 0.05, r);
    vec3 col = mix(vec3(1.0), tint.rgb, hot * 0.85) * (1.0 + 1.5 * hot * hot);
    fragColor = vec4(col, 1.0) * v * tint.a;
}
