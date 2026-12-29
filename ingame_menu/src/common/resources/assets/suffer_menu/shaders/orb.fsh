#version 330
#extension GL_ARB_separate_shader_objects : require
// The hole of the video as a ball: only what is near the hole, its shadow hides what is behind it. With full = 1 it is the same as video.fsh.
// look: menu shade, exposure / 2, vignette, position between the two frames
uniform sampler2D Sampler0;
uniform sampler2D Sampler1;
uniform sampler2D Sampler2;
layout(location = 0) in vec2 uv;
layout(location = 1) in vec2 at;                                           // from the middle of the hole; 1 is the radius of its shadow
layout(location = 2) in vec2 screen;
layout(location = 3) in vec4 look;
layout(location = 4) flat in vec2 state;                                   // full, opacity
layout(location = 0) out vec4 fragColor;
float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float grey(vec2 p) { return mix(texture(Sampler0, p).r, texture(Sampler1, p).r, look.a); }
void main() {
    float full = state.x, v = 0.0;
    vec2 dx = dFdx(uv), dy = dFdy(uv), size = vec2(textureSize(Sampler0, 0));
    float small = max(length(dx * size), length(dy * size));
    int n = small > 3.0 ? 4 : small > 1.4 ? 2 : 1;                                       // smaller than the video: take the average of what is under the pixel
    for (int i = 0; i < n * n; i++) v += grey(uv + dx * ((float(i % n) + 0.5) / float(n) - 0.5) + dy * ((float(i / n) + 0.5) / float(n) - 0.5));
    v /= float(n * n);
    vec2 c = screen - 0.5, edge = min(uv, 1.0 - uv);
    v *= 1.0 - look.r * (1.0 - smoothstep(0.06, 0.56, screen.x)) * (0.55 + 0.45 * smoothstep(1.0, 0.3, abs(c.y) * 2.0));
    v *= look.g * 2.0 * (1.0 - full * look.b * dot(c, c) * 1.5);
    float near = smoothstep(1.0, 0.30, length(at / mix(vec2(2.75, 2.05), vec2(5.0, 3.6), full))), inside = smoothstep(0.0, 0.24, edge.x) * smoothstep(0.0, 0.12, edge.y);
    float mask = mix(near, 1.0, full) * mix(inside, 1.0, smoothstep(0.86, 1.0, full)), cover = mix(smoothstep(1.12, 0.93, length(at)), 1.0, full);
    vec3 col = texture(Sampler2, vec2(clamp(v, 0.0, 1.0) * 0.99609375 + 0.001953125, 0.5)).rgb * mask;
    fragColor = vec4(col + (hash(gl_FragCoord.xy) + hash(gl_FragCoord.yx + 17.0) - 1.0) / 255.0 * full, cover) * state.y;
}
