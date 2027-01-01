#version 330
#extension GL_ARB_separate_shader_objects : require
// The look of a film, over everything else. look: dark corners, height of the two bars * 4, grain, black
layout(location = 0) in vec3 at;                                           // place on the screen (0 to 1), time
layout(location = 1) in vec4 look;
layout(location = 0) out vec4 fragColor;
float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
void main() {
    vec2 c = at.xy - 0.5;
    float edge = 0.5 - look.g * 0.25, soft = fwidth(at.y), bar = look.g > 0.002 ? smoothstep(edge - soft * 0.5, edge + soft * 0.5, abs(c.y)) : 0.0;
    float open = (1.0 - bar) * (1.0 - look.a), light = open * (1.0 - look.r * smoothstep(0.12, 1.05, dot(c, c) * 2.0));
    float grain = (hash(gl_FragCoord.xy + floor(at.z) * vec2(17.0, 59.0)) - 0.5) * 2.0 * look.b * open;
    fragColor = vec4(vec3(max(grain, 0.0)), clamp(1.0 - light + max(-grain, 0.0), 0.0, 1.0));
}
