#version 330
#extension GL_ARB_separate_shader_objects : require
// Light is added to the picture. uv runs from -1 to 1: a round spot in a square, a soft-edged ray in a strip with uv.x = 0.
layout(location = 0) in vec2 uv;
layout(location = 1) in vec4 tint;
layout(location = 0) out vec4 fragColor;
void main() { float f = max(0.0, 1.0 - dot(uv, uv)); fragColor = vec4(tint.rgb * tint.a * f * f, 0.0); }
