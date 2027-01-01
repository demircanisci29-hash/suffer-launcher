#version 330
#extension GL_ARB_separate_shader_objects : require
layout(std140) uniform DynamicTransforms { mat4 ModelViewMat; };
layout(std140) uniform Projection { mat4 ProjMat; };
layout(location = 0) in vec3 Position;
layout(location = 1) in vec2 UV0;
layout(location = 2) in vec4 Color;
layout(location = 0) out vec3 at;
layout(location = 1) out vec4 look;
void main() { gl_Position = ProjMat * ModelViewMat * vec4(Position.xy, 0.0, 1.0); at = vec3(UV0, Position.z); look = Color; }
