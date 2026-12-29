#version 330
#extension GL_ARB_separate_shader_objects : require
layout(std140) uniform DynamicTransforms { mat4 ModelViewMat; };
layout(std140) uniform Projection { mat4 ProjMat; };
layout(location = 0) in vec3 Position;
layout(location = 1) in vec4 Color;
layout(location = 2) in vec2 UV0;
layout(location = 3) in ivec2 UV1;
layout(location = 4) in ivec2 UV2;
layout(location = 5) in vec3 Normal;
layout(location = 0) out vec2 uv;
layout(location = 1) out vec2 at;
layout(location = 2) out vec2 screen;
layout(location = 3) out vec4 look;
layout(location = 4) flat out vec2 state;
void main() {
    gl_Position = ProjMat * ModelViewMat * vec4(Position.xy, 0.0, 1.0);
    uv = UV0; at = vec2(UV1) / 2000.0; screen = gl_Position.xy * 0.5 + 0.5; look = Color; state = vec2(Position.z, clamp(Normal.x, 0.0, 1.0));
}
