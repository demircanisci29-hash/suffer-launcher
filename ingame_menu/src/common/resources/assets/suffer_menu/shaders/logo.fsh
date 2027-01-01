#version 330
#extension GL_ARB_separate_shader_objects : require
// The Mojang logo in space, and how the black hole swallows it. For every pixel this looks up which place of the logo has flowed there: the same
// movement as in Pull.java, backwards. What is about to fall in gets hot. Lengths are fractions of the screen height, seen from the middle of the hole.
uniform sampler2D Sampler0;                                                // Minecraft's own picture: the left half above the right half
layout(location = 0) in vec2 at;
layout(location = 1) flat in vec4 place;                                   // middle of the logo, half its width and height
layout(location = 2) flat in vec4 hole;                                    // how far it has reached out, radius of its shadow, how blurred the logo is, how much it glows
layout(location = 3) in vec4 tint;
layout(location = 0) out vec4 fragColor;
const float TURN = 1.35, FLAT = 0.55;
float logo(vec2 o) {
    vec2 p = (o - place.xy) / place.zw;
    if (abs(p.x) >= 1.0 || abs(p.y) >= 1.0) return 0.0;
    float v = clamp(p.y * 0.25 + 0.25, 0.002, 0.498);
    return texture(Sampler0, p.x < 0.0 ? vec2(p.x + 1.0, v) : vec2(p.x, v + 0.5)).a;
}
float soft(vec2 o, float size) {
    float sum = 0.0, first = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) * 6.2832;       // every pixel looks in other directions: no pattern
    for (int i = 0; i < 20; i++) { float a = first + float(i) * 2.39996; sum += logo(o + vec2(cos(a), sin(a)) * sqrt((float(i) + 0.5) / 20.0) * size); }
    return sum / 20.0;
}
void main() {
    vec2 e = vec2(at.x, at.y / FLAT);
    float r = max(length(e), 1e-4), before = sqrt(r * r + hole.x * hole.x), turn = -TURN * log(before / r), c = cos(turn), s = sin(turn);
    vec2 o = vec2(c * e.x - s * e.y, s * e.x + c * e.y) * before / r; o.y *= FLAT;
    vec2 dx = dFdx(o), dy = dFdy(o);
    float v = 0.0;
    if (hole.z > 0.0005) v = soft(o, hole.z);
    else { for (int i = 0; i < 9; i++) v += logo(o + dx * (float(i % 3) - 1.0) / 3.0 + dy * (float(i / 3) - 1.0) / 3.0); v /= 9.0; }
    float moved = smoothstep(0.0, 0.05, hole.x), hot = moved * smoothstep(0.34, 0.05, r), around = hole.w * (soft(o, 0.075) + 0.6 * soft(o, 0.03)) * (1.0 - v);
    vec3 col = mix(vec3(1.0), tint.rgb, hot * 0.85) * (1.0 + 1.5 * hot * hot);
    fragColor = vec4(col * v + tint.rgb * around * 0.55, v) * tint.a;
}
