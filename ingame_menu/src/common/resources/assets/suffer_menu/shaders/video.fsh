#version 330
#extension GL_ARB_separate_shader_objects : require
// Two neighbouring frames of the grey video are blended, darkened where the menu is and coloured with the ramp of the theme.
// look: menu shade, exposure / 2, vignette, position between the two frames
uniform sampler2D Sampler0;
uniform sampler2D Sampler1;
uniform sampler2D Sampler2;
layout(location = 0) in vec2 uv;
layout(location = 1) in vec2 screen;
layout(location = 2) in vec4 look;
layout(location = 0) out vec4 fragColor;
float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
void main() {
    float v = mix(texture(Sampler0, uv).r, texture(Sampler1, uv).r, look.a);
    vec2 c = screen - 0.5;
    v *= 1.0 - look.r * (1.0 - smoothstep(0.06, 0.56, screen.x)) * (0.55 + 0.45 * smoothstep(1.0, 0.3, abs(c.y) * 2.0));
    v *= look.g * 2.0 * (1.0 - look.b * dot(c, c) * 1.5);
    vec3 col = texture(Sampler2, vec2(clamp(v, 0.0, 1.0) * 0.99609375 + 0.001953125, 0.5)).rgb;
    fragColor = vec4(col + (hash(gl_FragCoord.xy) + hash(gl_FragCoord.yx + 17.0) - 1.0) / 255.0, 1.0);
}
