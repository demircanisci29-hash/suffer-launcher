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
layout(location = 1) flat out vec4 place;
layout(location = 2) flat out vec4 hole;
layout(location = 3) out vec4 tint;
void main() {
    gl_Position = ProjMat * ModelViewMat * vec4(Position.xy, 0.0, 1.0);
    at = UV0; place = vec4(vec2(UV1), vec2(UV2)) / 5000.0; hole = vec4(Position.z, Normal.x * 0.5, Normal.y * 0.1, Normal.z); tint = Color;
}
