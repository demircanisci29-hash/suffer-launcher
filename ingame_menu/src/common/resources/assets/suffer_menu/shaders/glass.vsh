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
layout(location = 0) out vec2 at;
layout(location = 1) out vec2 mouse;
layout(location = 2) out vec4 accent;
layout(location = 3) out vec2 screen;
layout(location = 4) flat out vec2 size;
layout(location = 5) flat out vec4 form;
layout(location = 6) flat out vec3 state;
void main() {
    gl_Position = ProjMat * ModelViewMat * vec4(Position.xy, 0.0, 1.0);
    at = UV0; mouse = vec2(UV1) / 4.0; size = vec2(UV2) / 8.0; accent = Color; state = Normal;
    int code = int(Position.z / 64.0); form = vec4(Position.z - float(code) * 64.0, float(code % 8), float(code / 8) / 15.0, 0.0);      // radius, kind, brightness of the video
    screen = vec2(gl_Position.x * 0.5 + 0.5, 0.5 - gl_Position.y * 0.5);
}
