#version 330
#extension GL_ARB_separate_shader_objects : require
// Liquid glass: a rounded lens over the blurred video, brighter towards the light of the pointer.
// kinds: 0 button, 1 disabled button, 2 text field, 3 slider knob, 4 panel, 5 main button of the title screen
#ifndef PLAIN
uniform sampler2D Sampler0;                                                // the video, small and blurred
uniform sampler2D Sampler1;                                                // the colour ramp of the theme
#endif
layout(location = 0) in vec2 at;
layout(location = 1) in vec2 mouse;
layout(location = 2) in vec4 accent;
layout(location = 3) in vec2 screen;
layout(location = 4) flat in vec2 size;
layout(location = 5) flat in vec4 form;
layout(location = 6) flat in vec3 state;
layout(location = 0) out vec4 fragColor;
float box(vec2 p, vec2 b, float r) { vec2 q = abs(p) - b + r; return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - r; }
void main() {
    float radius = form.x, light = form.z; int kind = int(form.y + 0.5);
    float hover = clamp(state.x, 0.0, 1.0), press = clamp(state.y, 0.0, 1.0), focus = clamp(state.z, 0.0, 1.0), on = kind == 1 ? 0.35 : 1.0;
    float d = box(at, size, radius), px = max(fwidth(d), 1e-4), inside = 1.0 - smoothstep(-0.5 * px, 0.5 * px, d);
    vec2 e = vec2(0.25, 0.0), n = normalize(vec2(box(at + e.xy, size, radius) - box(at - e.xy, size, radius), box(at + e.yx, size, radius) - box(at - e.yx, size, radius)) + 1e-5);
    float rim = smoothstep(-min(size.y, 7.0), 0.0, d), y = at.y / size.y * 0.5 + 0.5;                 // rim: 0 in the middle, 1 at the edge
    vec3 body; float cover;
#ifdef PLAIN
    body = vec3(0.035, 0.035, 0.055); cover = kind == 2 ? 0.62 : 0.46;
#else
    vec2 per = vec2(dFdx(screen.x) / dFdx(at.x), dFdy(screen.y) / dFdy(at.y));                              // one gui pixel as a part of the screen
    vec2 u = screen - n * rim * rim * 13.0 * abs(per);                                                    // light is bent at the edge of the lens
    float wide = abs(per.y / per.x) / 1.7777778; vec2 part = vec2(min(wide, 1.0), min(1.0 / wide, 1.0));
    u = vec2(0.64, 0.49) * (1.0 - part) + u * part;
    float v = texture(Sampler0, u).r * light * (kind == 2 ? 0.45 : 1.0 + 0.2 * hover); v /= 1.0 + 1.45 * v;      // highlights are held back: white text stays readable
    body = texture(Sampler1, vec2(clamp(v, 0.0, 1.0) * 0.99609375 + 0.001953125, 0.5)).rgb * 0.86 + 0.012; cover = kind == 4 ? 0.80 : 0.90;
#endif
    float veil = kind == 2 ? 0.015 : mix(0.105, 0.028, smoothstep(0.0, 0.85, y));                        // frosted, lighter at the top
    veil = veil * on + 0.075 * hover + (kind == 3 ? 0.16 : 0.0) - 0.05 * press;
    float near = exp(-dot(mouse, mouse) / 2600.0) * on;                                                   // light of the pointer
    vec3 col = body + veil + accent.rgb * (0.10 * hover + 0.05 * focus + 0.10 * near + (kind == 5 ? 0.02 : 0.0));
    col += (0.05 + 0.05 * hover) * on * smoothstep(0.34, 0.0, y) * smoothstep(0.0, 0.10, y);                // reflection near the top edge
    float line = smoothstep(-1.15 - px, -0.35, d) * inside;                                               // the bright edge
    float bright = mix(0.46, 0.14, smoothstep(0.0, 1.0, y)) * on + 0.20 * hover + 0.75 * near;
    vec3 edge = mix(vec3(1.0), accent.rgb, clamp(0.12 + 0.55 * hover + 0.8 * focus, 0.0, 1.0));
    float a = max(cover, line * bright);
    vec3 glass = mix(col * a, edge, line * clamp(bright, 0.0, 1.0));
    float out_ = max(d, 0.0), shade = 0.34 * exp(-out_ / 3.2) * on, aura = (0.42 * hover + 0.30 * focus) * exp(-out_ / 4.5) * on;   // shadow and glow outside
    vec4 around = vec4(accent.rgb * aura, shade * (1.0 - aura));
    fragColor = mix(around * (1.0 - smoothstep(6.0, 10.0, out_)), vec4(glass, max(a, line * clamp(bright, 0.0, 1.0))), inside) * accent.a;
}
