#version 440
// Keeps text readable over any video: highlights are compressed, dark areas stay as they are.
//     out = c / (1 + limit * brightest channel)
// and the compressed highlights take on a little of the theme's accent colour (`tint`), otherwise they would look grey.
// With `limit` from contrast.required_limit() even a pure white pixel ends up dark enough for text on the glass above it.
// Rebuild after a change:
//     pyside6-qsb --glsl "100 es,120,150" --hlsl 50 --msl 12 -o BlackHoleCurve.frag.qsb BlackHoleCurve.frag
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float limit;
    vec4 tint;
};
layout(binding = 1) uniform sampler2D source;

void main()
{
    vec4 c = texture(source, qt_TexCoord0);
    float v = max(c.r, max(c.g, c.b));
    vec3 light = mix(vec3(1.0), tint.rgb, 0.42 * v * v);
    fragColor = vec4(c.rgb * light / (1.0 + limit * v), c.a) * qt_Opacity;
}
