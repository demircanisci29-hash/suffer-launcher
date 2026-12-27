"""Renders the built-in black hole backgrounds (assets/backgrounds/blackhole/).

Original footage, no third-party material: a fragment shader follows light rays around a Schwarzschild black hole and lights an
accretion disk (gravitational lensing, Doppler beaming, gravitational redshift), then bloom and tone mapping are applied and the
frames are piped into ffmpeg. Every clip loops seamlessly: anything that depends on time is periodic over the clip length.

    python tools/make_blackhole_videos.py                       # all clips + the still fallback image
    python tools/make_blackhole_videos.py --scene event-horizon # one clip
    python tools/make_blackhole_videos.py --preview out_dir     # one PNG per scene, no video

Needs PySide6 (already a launcher dependency), an OpenGL 3.3 GPU and ffmpeg with libx264 on PATH."""
from __future__ import annotations
import argparse
import math
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QGuiApplication, QImage, QOffscreenSurface, QOpenGLContext, QSurfaceFormat, QVector2D, QVector3D
from PySide6.QtOpenGL import QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat, QOpenGLShader, QOpenGLShaderProgram, QOpenGLVertexArrayObject

OUT = Path(__file__).resolve().parent.parent / "assets" / "backgrounds" / "blackhole"
GL_TRIANGLES, GL_TEXTURE_2D, GL_TEXTURE0, GL_BLEND, GL_ONE = 0x0004, 0x0DE1, 0x84C0, 0x0BE2, 1
GL_LINEAR, GL_CLAMP, GL_MIN, GL_MAG, GL_WRAP_S, GL_WRAP_T = 0x2601, 0x812F, 0x2801, 0x2800, 0x2802, 0x2803
RGBA16F, RGBA8, COLOR_BIT = 0x881A, 0x8058, 0x4000


@dataclass(frozen=True)
class Scene:
    name: str
    distance: float            # camera distance in Schwarzschild radii
    elevation: float           # degrees above the disk plane
    azimuth: float
    fov: float
    roll: float
    shift: tuple               # where the hole sits, in half-heights from the centre (x right, y up)
    spin: float                # disk rotation over one loop (radians at r = 1; Kepler: slower further out)
    hot: tuple                 # disk colours from the inner edge outwards (linear RGB)
    mid: tuple
    cool: tuple
    edge: tuple
    gain: float = 1.0
    nebula: float = 1.0
    seed: float = 0.0


PURPLE, DEEP = (0.392, 0.262, 0.956), (0.153, 0.060, 0.558)
SCENES = (
    Scene("01-event-horizon", 17.5, 6.5, 32, 43, -9, (0.34, 0.02), 30, (0.80, 0.90, 1.0), (0.42, 0.52, 1.0), PURPLE, DEEP, 1.0, 1.0, 0.0),
    Scene("02-accretion-tide", 13.0, 21, 118, 52, 13, (-0.42, -0.10), 26, (0.74, 0.86, 1.0), (0.17, 0.40, 1.0), (0.21, 0.19, 0.93), DEEP, 0.62, 1.0, 11.0),
    Scene("03-photon-ring", 24.0, 3.2, 250, 36, 21, (0.08, 0.10), 34, (0.93, 0.86, 1.0), (0.62, 0.40, 1.0), (0.42, 0.14, 0.92), (0.16, 0.05, 0.46), 1.05, 1.5, 23.0),
)

VERT = """#version 330 core
void main(){ vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0); }"""

TRACE = """#version 330 core
uniform vec2 uRes; uniform vec2 uJit; uniform float uPhase; uniform vec3 uCam; uniform vec3 uFrame; uniform float uFov; uniform float uSpin;
uniform vec3 uHot; uniform vec3 uMid; uniform vec3 uCool; uniform vec3 uEdge; uniform float uGain; uniform float uNebula; uniform float uSeed; uniform float uWeight;
out vec4 frag;
const float RIN = 2.7, ROUT = 13.5, TAU = 6.2831853;
float hash(vec3 p){ p = fract(p * .1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
vec3 hash3(vec3 p){ p = fract(p * vec3(.1031, .1030, .0973)); p += dot(p, p.yxz + 33.33); return fract((p.xxy + p.yxx) * p.zyx); }
float noise(vec3 p){ vec3 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x), mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x), mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z); }
float fbm(vec3 p, int n){ float s = 0., a = .5, t = 0.; for (int i = 0; i < n; i++){ s += a * noise(p); t += a; p = p * 2.03 + 17.1; a *= .5; } return s / t; }
// gas filaments: long along the orbit, fine across it
float gas(float r, float a){ vec2 c = vec2(cos(a), sin(a));
  float big = fbm(vec3(c * 2.6, r * 1.15 + uSeed), 4), fine = fbm(vec3(c * 7.0, r * 5.2 + uSeed * 1.7), 4), hair = noise(vec3(c * 15., r * 21. + uSeed));
  return clamp(big * .62 + fine * .46 + hair * .12 - .10, 0., 1.); }
// two copies of the rotating pattern, half a loop apart, faded so that each one restarts while it is invisible: a seamless loop
float swirl(float r, float a){ float om = uSpin / pow(r, 1.5), p1 = fract(uPhase), p2 = fract(uPhase + .5), w1 = 1. - abs(2. * p1 - 1.), w2 = 1. - w1;
  float n1 = gas(r, a - om * (p1 - .5)), n2 = gas(r + 3.7, a + 1.9 - om * (p2 - .5));
  return clamp(.5 + ((n1 - .5) * w1 + (n2 - .5) * w2) / sqrt(w1 * w1 + w2 * w2), 0., 1.); }
vec3 ramp(float t){ vec3 c = mix(uEdge, uCool, smoothstep(.10, .34, t)); c = mix(c, uMid, smoothstep(.30, .62, t)); return mix(c, uHot, smoothstep(.60, 1.02, t)); }
vec4 disk(vec3 p, vec3 dir){ float r = length(p.xz); if (r < RIN || r > ROUT) return vec4(0.);
  float a = atan(p.z, p.x), n = swirl(r, a), x = RIN / r;
  float beta = sqrt(.5 / (r - 1.)), ct = dot(vec3(-sin(a), 0., cos(a)), -dir);                        // orbital speed and its direction towards us
  float g = sqrt(1. - beta * beta) / (1. - beta * ct) * sqrt(1. - 1. / r);                            // Doppler x gravitational shift
  float shape = smoothstep(RIN, RIN + .55, r) * (1. - smoothstep(ROUT * .50, ROUT, r));
  float body = pow(n, 2.1) * 2.5, glow = pow(x, 1.75) * shape * body;
  float t = clamp(pow(x, .85) * mix(1., g, .75) * (.62 + .62 * n), 0., 1.2);
  return vec4(ramp(t) * glow * pow(g, 2.3) * 5.2 * uGain, clamp(shape * (.22 + 1.5 * n * n) * (.45 + .75 * x), 0., .97)); }
vec3 sky(vec3 d){ vec3 c = vec3(0.);
  for (int l = 0; l < 3; l++){ float s = 46. * pow(2.05, float(l)); vec3 q = d * s, id = floor(q), h = hash3(id + float(l) * 19. + uSeed); if (h.x > .952){
      vec3 o = (hash3(id + 7.) - .5) * .5; float m = pow(h.y, 7.) * 5. + .10; float k = length(fract(q) - .5 - o); c += mix(vec3(.62,.74,1.), vec3(.86,.72,1.), h.z) * m * exp(-k * k * (240. - 70. * float(l))); } }
  vec3 w = vec3(fbm(d * 1.9 + uSeed, 4), fbm(d.zxy * 1.9 + uSeed + 31., 4), fbm(d.yzx * 1.9 + uSeed + 57., 4)) - .5;          // domain warp: wispy instead of blocky
  float n = fbm(d * 2.6 + w * 3.4 + uSeed + 4., 6), m = fbm(d * 3.9 - w * 3.0 - uSeed + 9., 6);
  c += uNebula * (uEdge * pow(smoothstep(.46, .90, n), 1.7) * .26 + uMid * pow(smoothstep(.52, .94, m), 2.) * .08) + vec3(.0016, .0014, .0032); return c; }
void main(){
  vec2 uv = (2. * (gl_FragCoord.xy + uJit) - uRes) / uRes.y - uFrame.xy; float cr = cos(uFrame.z), sr = sin(uFrame.z); uv = mat2(cr, -sr, sr, cr) * uv;
  vec3 p = uCam.x * vec3(cos(uCam.z) * cos(uCam.y), sin(uCam.z), cos(uCam.z) * sin(uCam.y)), f = normalize(-p), rt = normalize(cross(f, vec3(0,1,0))), up = cross(rt, f);
  vec3 v = normalize(f + tan(uFov * .5) * (uv.x * rt + uv.y * up)); vec3 L = cross(p, v); float h2 = dot(L, L); vec3 col = vec3(0.); float tr = 1.; bool fell = false;
  for (int i = 0; i < 340; i++){ float r = length(p), dt = .045 + .085 * max(r - 1.45, 0.); vec3 o = p;
    vec3 a0 = -1.5 * h2 * p / pow(r, 5.); v += a0 * dt * .5; p += v * dt; float r1 = length(p); v += -1.5 * h2 * p / pow(r1, 5.) * dt * .5;
    if (r1 < 1.01){ fell = true; break; }
    if (o.y * p.y < 0.){ vec3 hit = mix(o, p, o.y / (o.y - p.y)); vec4 e = disk(hit, normalize(v)); col += tr * e.rgb * e.a; tr *= 1. - e.a; if (tr < .015) break; }
    float rr = length(p.xz); if (rr > RIN && rr < ROUT) col += tr * dt * exp(-abs(p.y) * 3.2) * pow(RIN / rr, 2.4) * ramp(pow(RIN / rr, .9)) * .030 * uGain;    // thin glowing haze above the disk
    if (r1 > uCam.x * 1.6 && dot(p, v) > 0.) break; }
  if (!fell && tr > .015) col += tr * sky(normalize(v));
  frag = vec4(min(col, vec3(24.)) * uWeight, uWeight); }"""

DOWN = """#version 330 core
uniform sampler2D uTex; uniform vec2 uPx; uniform float uFirst; out vec4 frag; vec3 s(vec2 u, vec2 o){ return texture(uTex, u + o * uPx).rgb; }
void main(){ vec2 u = gl_FragCoord.xy * 2. * uPx; vec3 c = s(u, vec2(0)) * .125 + (s(u, vec2(-1,-1)) + s(u, vec2(1,-1)) + s(u, vec2(-1,1)) + s(u, vec2(1,1))) * .125
  + (s(u, vec2(-2,0)) + s(u, vec2(2,0)) + s(u, vec2(0,-2)) + s(u, vec2(0,2))) * .0625 + (s(u, vec2(-2,-2)) + s(u, vec2(2,-2)) + s(u, vec2(-2,2)) + s(u, vec2(2,2))) * .03125;
  if (uFirst > .5) c = c / (1. + max(c.r, max(c.g, c.b)) * .12); frag = vec4(c, 1.); }"""

UP = """#version 330 core
uniform sampler2D uTex; uniform vec2 uPx; uniform vec2 uOut; uniform float uAmt; out vec4 frag;
void main(){ vec2 u = gl_FragCoord.xy / uOut; vec3 c = vec3(0.); for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++){ float w = (x == 0 ? 2. : 1.) * (y == 0 ? 2. : 1.); c += w * texture(uTex, u + vec2(x, y) * uPx).rgb; }
  frag = vec4(c / 16. * uAmt, 1.); }"""

GRADE = """#version 330 core
uniform sampler2D uTex; uniform sampler2D uBloom; uniform vec2 uRes; uniform float uFrameNo; out vec4 frag;
float hash(vec2 p){ vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
void main(){ vec2 u = gl_FragCoord.xy / uRes; vec4 t = texture(uTex, u); vec3 c = t.rgb / max(t.a, 1e-4); c = c + texture(uBloom, u).rgb * .055; c *= .92;
  c = (c * (2.51 * c + .03)) / (c * (2.43 * c + .59) + .14); float l = dot(c, vec3(.2126, .7152, .0722)); c = mix(vec3(l), c, 1.10); vec2 q = u - .5; c *= 1. - dot(q, q) * .55;
  c = pow(clamp(c, 0., 1.), vec3(1. / 2.2)); c = max(c, vec3(5., 5., 9.) / 255.); float n = hash(gl_FragCoord.xy + uFrameNo * 13.7) + hash(gl_FragCoord.yx + uFrameNo * 7.1 + 41.) - 1.; frag = vec4(c + n * 1.1 / 255., 1.); }"""


class Renderer:
    def __init__(self, w: int, h: int, samples: int = 4):
        fmt = QSurfaceFormat(); fmt.setVersion(3, 3); fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
        self.ctx = QOpenGLContext(); self.ctx.setFormat(fmt)
        if not self.ctx.create():
            raise SystemExit("OpenGL 3.3 is not available on this machine")
        self.surf = QOffscreenSurface(); self.surf.setFormat(self.ctx.format()); self.surf.create()
        if not self.ctx.makeCurrent(self.surf):
            raise SystemExit("cannot activate the OpenGL context")
        self.f = self.ctx.functions(); self.w, self.h, self.n = w, h, samples
        self.vao = QOpenGLVertexArrayObject(); self.vao.create(); self.vao.bind()
        self.p = {k: self._prog(src) for k, src in (("trace", TRACE), ("down", DOWN), ("up", UP), ("grade", GRADE))}
        self.hdr = self._fbo(w, h, RGBA16F)
        self.mips = [self._fbo(max(2, w >> i), max(2, h >> i), RGBA16F) for i in range(1, 8)]
        self.out = self._fbo(w, h, RGBA8)

    @staticmethod
    def _prog(src: str) -> QOpenGLShaderProgram:
        p = QOpenGLShaderProgram()
        if not (p.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, VERT) and p.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, src) and p.link()):
            raise SystemExit("shader error:\n" + p.log())
        return p

    def _fbo(self, w: int, h: int, internal: int) -> QOpenGLFramebufferObject:
        ff = QOpenGLFramebufferObjectFormat(); ff.setInternalTextureFormat(internal); fbo = QOpenGLFramebufferObject(QSize(w, h), ff)
        self.f.glBindTexture(GL_TEXTURE_2D, fbo.texture())
        for k, v in ((GL_MIN, GL_LINEAR), (GL_MAG, GL_LINEAR), (GL_WRAP_S, GL_CLAMP), (GL_WRAP_T, GL_CLAMP)):
            self.f.glTexParameteri(GL_TEXTURE_2D, k, v)
        return fbo

    def _pass(self, name: str, target, uniforms: dict, textures=(), add: bool = False, clear: bool = True):
        f, p = self.f, self.p[name]
        target.bind(); f.glViewport(0, 0, target.width(), target.height())
        if clear:
            f.glClearColor(0, 0, 0, 0); f.glClear(COLOR_BIT)
        if add:
            f.glEnable(GL_BLEND); f.glBlendFunc(GL_ONE, GL_ONE)
        p.bind()
        for i, (uname, fbo) in enumerate(textures):
            f.glActiveTexture(GL_TEXTURE0 + i); f.glBindTexture(GL_TEXTURE_2D, fbo.texture()); p.setUniformValue1i(p.uniformLocation(uname), i)
        for k, v in uniforms.items():
            loc = p.uniformLocation(k)
            if isinstance(v, (tuple, list)):
                p.setUniformValue(loc, QVector2D(*v) if len(v) == 2 else QVector3D(*v))
            else:
                p.setUniformValue1f(loc, float(v))
        f.glDrawArrays(GL_TRIANGLES, 0, 3)
        if add:
            f.glDisable(GL_BLEND)

    def frame(self, s: Scene, phase: float, number: int = 0) -> QImage:
        a = 2 * math.pi * phase                                                       # slow, periodic camera drift
        cam = (s.distance * (1 + .022 * math.sin(a)), math.radians(s.azimuth + 2.2 * math.sin(a + .6)), math.radians(s.elevation + .7 * math.cos(a)))
        frame = (s.shift[0] + .012 * math.cos(a), s.shift[1] + .010 * math.sin(a), math.radians(s.roll + .5 * math.sin(a + 1.1)))
        offs = [(-.125, -.375), (.375, -.125), (.125, .375), (-.375, .125)][:self.n] if self.n > 1 else [(0.0, 0.0)]
        for i, j in enumerate(offs):                                                  # one draw per sample keeps every GPU job short
            self._pass("trace", self.hdr, {"uRes": (self.w, self.h), "uJit": j, "uPhase": phase, "uCam": cam, "uFrame": frame, "uFov": math.radians(s.fov), "uSpin": s.spin, "uHot": s.hot, "uMid": s.mid,
                                           "uCool": s.cool, "uEdge": s.edge, "uGain": s.gain, "uNebula": s.nebula, "uSeed": s.seed, "uWeight": 1 / len(offs)}, add=True, clear=i == 0)
        src = self.hdr
        for i, m in enumerate(self.mips):
            self._pass("down", m, {"uPx": (1 / src.width(), 1 / src.height()), "uFirst": 1.0 if i == 0 else 0.0}, [("uTex", src)]); src = m
        for i in range(len(self.mips) - 2, -1, -1):
            lo, hi = self.mips[i + 1], self.mips[i]
            self._pass("up", hi, {"uPx": (1 / lo.width(), 1 / lo.height()), "uOut": (hi.width(), hi.height()), "uAmt": .85}, [("uTex", lo)], add=True, clear=False)
        self._pass("grade", self.out, {"uRes": (self.w, self.h), "uFrameNo": number % 64}, [("uTex", self.hdr), ("uBloom", self.mips[0])])
        img = self.out.toImage().convertToFormat(QImage.Format.Format_RGB888)
        self.out.release()
        return img


def encode(r: Renderer, s: Scene, dest: Path, fps: int, seconds: float, crf: int) -> None:
    n = int(round(fps * seconds)); tmp = dest.with_suffix(".part.mp4"); t0 = time.time()
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{r.w}x{r.h}", "-r", str(fps), "-i", "-", "-an", "-vf", "scale=out_color_matrix=bt709:out_range=tv",
           "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-profile:v", "high", "-pix_fmt", "yuv420p", "-x264-params", "aq-mode=3:aq-strength=0.9:keyint=60",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", str(tmp)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(n):
        img = r.frame(s, i / n, i); p.stdin.write(bytes(img.constBits())[: r.w * 3 * r.h])
        if i % (fps * 2) == 0:
            print(f"  {s.name}: {i}/{n} frames, {time.time() - t0:.0f}s", flush=True)
    p.stdin.close()
    if p.wait() != 0:
        tmp.unlink(missing_ok=True); raise SystemExit("ffmpeg failed")
    tmp.replace(dest); print(f"{dest.name}: {dest.stat().st_size / 1e6:.1f} MB, {n} frames in {time.time() - t0:.0f}s", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--size", default="1920x1080"); ap.add_argument("--fps", type=int, default=30); ap.add_argument("--seconds", type=float, default=12); ap.add_argument("--crf", type=int, default=23)
    ap.add_argument("--scene", help="only scenes whose name contains this text"); ap.add_argument("--out", type=Path, default=OUT); ap.add_argument("--preview", type=Path, help="write one PNG per scene and stop")
    ap.add_argument("--phase", type=float, default=0.3); ap.add_argument("--still-only", action="store_true")
    a = ap.parse_args(); w, h = (int(x) for x in a.size.split("x")); scenes = [s for s in SCENES if not a.scene or a.scene in s.name]
    if not a.preview and not a.still_only and not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg was not found on PATH")
    app = QGuiApplication(sys.argv[:1]); r = Renderer(w, h)  # noqa: F841 - the application object must stay alive
    if a.preview:
        a.preview.mkdir(parents=True, exist_ok=True)
        for s in scenes:
            r.frame(s, a.phase).save(str(a.preview / f"{s.name}.png"))
        return 0
    (a.out / "video").mkdir(parents=True, exist_ok=True); (a.out / "still").mkdir(parents=True, exist_ok=True)
    if not a.scene or a.still_only:
        r.frame(SCENES[0], 0.3).save(str(a.out / "still" / "blackhole.jpg"), "JPG", 92)
    if not a.still_only:
        for s in scenes:
            encode(r, s, a.out / "video" / f"{s.name}.mp4", a.fps, a.seconds, a.crf)
    return 0


if __name__ == "__main__":
    sys.exit(main())
