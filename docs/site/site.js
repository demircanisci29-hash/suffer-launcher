// The black hole of the page: the same video, colours and light as in the menu inside Minecraft (ingame_menu/src/common: Backdrop, Lights, Theme).
// Everything else on the page works without this file.
(() => {
  'use strict';
  const THEMES = {
    purple: { accent: 0xA78BFA, accent2: 0x65BFFF, deep: 0x6D45C5, ramp: [0x020206, 0x140C34, 0x4A34B2, 0x7A74F4, 0xB0D0FF, 0xFFFFFF] },
    blue: { accent: 0x7DB4FF, accent2: 0x5FE0FF, deep: 0x2C5CC0, ramp: [0x010308, 0x061636, 0x144EB0, 0x3A9EF6, 0x96E2FF, 0xFFFFFF] },
    orange: { accent: 0xFF9F7C, accent2: 0xFFC96B, deep: 0xA8432F, ramp: [0x050204, 0x2C0A12, 0x9E301E, 0xF47E3A, 0xFFCE8A, 0xFFFCF2] },
  };
  const AT = [0, .12, .32, .56, .78, 1];
  const calm = matchMedia('(prefers-reduced-motion: reduce)'), tall = matchMedia('(max-aspect-ratio: 23/20)');      // tall: as in site.css
  const clamp = v => v < 0 ? 0 : v > 1 ? 1 : v;
  const mix = (a, b, t) => {
    t = clamp(t);
    const r = (a >> 16 & 255) + ((b >> 16 & 255) - (a >> 16 & 255)) * t, g = (a >> 8 & 255) + ((b >> 8 & 255) - (a >> 8 & 255)) * t, c = (a & 255) + ((b & 255) - (a & 255)) * t;
    return r << 16 | g << 8 | c;
  };
  const between = (a, b) => a + (b - a) * Math.random();

  // ---------------------------------------------------------------------------------------------- shapes made of light
  const MAX_QUADS = 9000, STRIDE = 20;
  class Quads {
    constructor() {
      this.buffer = new ArrayBuffer(MAX_QUADS * 4 * STRIDE);
      this.f = new Float32Array(this.buffer);
      this.b = new Uint8Array(this.buffer);
      this.n = 0;
    }
    vertex(x, y, u, v, rgb, a) {
      const i = this.n * 5, k = this.n * STRIDE + 16;
      this.f[i] = x; this.f[i + 1] = y; this.f[i + 2] = u; this.f[i + 3] = v;
      this.b[k] = rgb >> 16 & 255; this.b[k + 1] = rgb >> 8 & 255; this.b[k + 2] = rgb & 255; this.b[k + 3] = clamp(a) * 255;
      this.n++;
    }
    spot(x, y, r, rgb, a) {
      if (this.n >= MAX_QUADS * 4 - 4) return;
      this.vertex(x - r, y - r, -1, -1, rgb, a); this.vertex(x - r, y + r, -1, 1, rgb, a); this.vertex(x + r, y + r, 1, 1, rgb, a); this.vertex(x + r, y - r, 1, -1, rgb, a);
    }
    strip(ax, ay, aw, ac, aa, bx, by, bw, bc, ba, nx, ny) {
      if (this.n >= MAX_QUADS * 4 - 4) return;
      this.vertex(ax + nx * aw, ay + ny * aw, 0, 1, ac, aa); this.vertex(ax - nx * aw, ay - ny * aw, 0, -1, ac, aa); this.vertex(bx - nx * bw, by - ny * bw, 0, -1, bc, ba); this.vertex(bx + nx * bw, by + ny * bw, 0, 1, bc, ba);
    }
    arc(cx, cy, r, w, from, to, parts, rgb, a, fade) {
      let px = 0, py = 0, pc = 0, ps = 0, pa = 0;
      for (let k = 0; k <= parts && this.n < MAX_QUADS * 4 - 4; k++) {
        const t = k / parts, v = from + (to - from) * t, c = Math.cos(v), s = Math.sin(v), edge = 2 * t - 1, al = fade ? a * (1 - edge * edge) : a, x = cx + c * r, y = cy + s * r;
        if (k) { this.vertex(px + pc * w, py + ps * w, 0, 1, rgb, pa); this.vertex(px - pc * w, py - ps * w, 0, -1, rgb, pa); this.vertex(x - c * w, y - s * w, 0, -1, rgb, al); this.vertex(x + c * w, y + s * w, 0, 1, rgb, al); }
        px = x; py = y; pc = c; ps = s; pa = al;
      }
    }
  }

  // Light that leaves the pointer and falls into the hole. All lengths are fractions of the height of the picture.
  const MAX = 300, TRAIL = 13;
  class Lights {
    constructor() {
      this.list = []; this.flares = Array.from({ length: 32 }, () => ({ at: 0, age: 9, power: 0 })); this.next = 0;
      this.energy = this.sample = this.carry = this.dust = this.stir = 0; this.mx = this.my = null;
    }
    add(x, y, vx, vy, size, power, hue) {
      if (this.list.length < MAX) this.list.push({ x, y, vx, vy, size, power, hue, age: 0, gone: false, trail: [x, y] });
    }
    pointer(px, py, dt) {
      if (this.mx === null) { this.mx = px; this.my = py; }
      const dx = px - this.mx, dy = py - this.my, way = Math.hypot(dx, dy), fast = way / Math.max(dt, .001);
      this.stir += ((Math.min(fast * .9, 1)) - this.stir) * (1 - Math.exp(-(way > 0 ? 9 : 2.2) * dt));
      this.carry += way / .0165;
      const k = Math.min(Math.floor(this.carry), 8);
      this.carry -= Math.floor(this.carry);
      for (let i = 0; i < k; i++) {
        const t = (i + Math.random()) / k, a = between(0, 6.2832), v = .075 * Math.sqrt(Math.random()), along = Math.min(.16, fast * .11) / Math.max(way, 1e-5);
        this.add(this.mx + dx * t, this.my + dy * t, dx * along + v * Math.cos(a), dy * along + v * Math.sin(a), between(.0011, .0031), between(.45, 1), Math.random());
      }
      this.mx = px; this.my = py;
    }
    burst(px, py, k, speed) {
      for (let i = 0; i < k; i++) { const a = (i + Math.random()) / k * 6.2832, v = speed * between(.45, 1); this.add(px, py, v * Math.cos(a), v * Math.sin(a), between(.0014, .0036), between(.6, 1), Math.random()); }
    }
    shower(wide, hx, hy, k) {
      for (let i = 0; i < k; i++) {
        const a = (i + Math.random()) / k * 6.2832, r = between(.62, 1.05), c = Math.cos(a), s = Math.sin(a);
        this.add(Math.max(-.05, Math.min(wide + .05, hx + c * r)), Math.max(-.05, Math.min(1.05, hy + s * r)), -c * .25 - s * .2, -s * .25 + c * .2, between(.0012, .0030), between(.4, .95), Math.random());
      }
    }
    step(dt, hx, hy, hr) {
      this.dust += dt * 5;
      if (this.dust > 1) {
        this.dust -= 1;
        const a = between(2.2, 4.1), r = between(.7, 1.1);
        this.add(Math.max(0, hx + Math.cos(a) * r), hy + Math.sin(a) * r * .55, 0, 0, between(.0007, .0014), between(.10, .26), Math.random());
      }
      this.sample += dt;
      const mark = this.sample >= 1 / 60;
      if (mark) this.sample %= 1 / 60;
      let swallowed = 0;
      this.list = this.list.filter(l => {
        l.age += dt;
        const steps = 1 + Math.floor(dt * 120);
        for (let k = 0; k < steps && !l.gone; k++) swallowed += this.move(l, dt / steps, hx, hy, hr);
        const t = l.trail;
        if (l.gone) { if (mark) t.length = Math.max(0, t.length - 4); }                         // the rest of the thread follows
        else if (mark) { t.unshift(l.x, l.y); if (t.length > TRAIL * 2) t.length = TRAIL * 2; }
        else { t[0] = l.x; t[1] = l.y; }
        return !(l.gone && t.length <= 2) && l.age <= 9;
      });
      this.energy = Math.min(1, this.energy + swallowed * .05) * Math.exp(-dt * 1.9);
      for (const f of this.flares) f.age += dt;
    }
    move(l, dt, hx, hy, hr) {
      let dx = hx - l.x, dy = hy - l.y;
      const r = Math.hypot(dx, dy);
      if (r < hr * .985) {
        l.gone = true;
        const f = this.flares[this.next = (this.next + 1) % this.flares.length];
        f.at = Math.atan2(-dy, -dx); f.age = 0; f.power = l.power * l.size / .0025;
        return l.power;
      }
      dx /= r; dy /= r;
      const s = Math.min(1, hr / r), inward = .21 + .46 * s * Math.sqrt(s), around = .06 + 1.16 * s * s, drag = 1 - Math.exp(-(.85 + 9 * s * s) * dt);      // faster the closer it is
      l.vx += (dx * inward + dy * around - l.vx) * drag;                                         // turns clockwise, like the gas
      l.vy += (dy * inward - dx * around - l.vy) * drag;
      l.x += l.vx * dt; l.y += l.vy * dt;
      return 0;
    }
    draw(q, hx, hy, hr, t, hand) {
      if (this.energy > .01) {
        q.arc(hx, hy, hr * 1.04, hr * .20, 0, 6.2832, 56, t.accent, this.energy * .34, false);
        q.arc(hx, hy, hr * 1.01, hr * .035, 0, 6.2832, 56, mix(t.accent2, 0xFFFFFF, .5), this.energy * .75, false);
      }
      for (const f of this.flares) {
        if (f.age > .75) continue;
        const fade = (1 - f.age / .75) ** 2, half = .10 + 1.5 * f.age, p = Math.min(f.power, 1.6) * fade, at = f.at + f.age * 1.1;
        q.arc(hx, hy, hr * 1.03, hr * .13, at - half, at + half, 12, t.accent, p * .42, true);
        q.arc(hx, hy, hr * 1.01, hr * .028, at - half * .7, at + half * .7, 12, 0xFFFFFF, p * .85, true);
      }
      for (const l of this.list) this.thread(q, l, hx, hy, hr, l.hue < .46 ? mix(t.accent, t.accent2, l.hue * 2.1) : l.hue < .82 ? t.accent2 : 0xFFFFFF, t.deep, l.power * clamp(l.age * 7));
      if (hand && this.mx !== null) {
        q.spot(this.mx, this.my, .10 + .05 * this.stir, t.accent, .10 + .16 * this.stir);
        q.spot(this.mx, this.my, .026, mix(t.accent2, 0xFFFFFF, .5), .16 + .34 * this.stir);
      }
    }
    thread(q, l, hx, hy, hr, base, deep, p) {
      const t = l.trail, n = t.length / 2;
      if (n < 2) { if (!l.gone) q.spot(l.x, l.y, l.size * 3, base, p * .8); return; }
      let px = 0, py = 0, pw = 0, nx = 0, ny = 0, pc = 0, pa = 0, pcore = 0, pca = 0;
      for (let k = 0; k < n; k++) {
        const x = t[k * 2], y = t[k * 2 + 1], a = Math.max(k - 1, 0) * 2, b = Math.min(k + 1, n - 1) * 2, dx = t[a] - t[b], dy = t[a + 1] - t[b + 1], d = Math.hypot(dx, dy);
        if (d > 1e-6) { nx = -dy / d; ny = dx / d; }
        const tail = 1 - k / (n - 1), near = hr / Math.max(Math.hypot(x - hx, y - hy), hr), gone = clamp((1 - near) * 9), hot = 1 + 1.1 * near * near;
        const head = Math.min(1, .25 + k * .45), w = l.size * (.30 + .70 * tail) * (1 + .4 * (1 - near)), al = p * tail * tail * gone * hot;
        const c = mix(base, deep, near ** 3 * .75), ca = k ? al * .30 : 0, core = mix(base, 0xFFFFFF, .55 * tail);
        if (k) {
          q.strip(px, py, pw * 3.6, pc, pa, x, y, w * head * 3.6, c, ca, nx, ny);
          q.strip(px, py, pw * 1.05, pcore, pca, x, y, w * head * 1.05, core, al, nx, ny);
        } else if (!l.gone) { q.spot(x, y, w * 5.2, base, al * .5); q.spot(x, y, w * 1.9, 0xFFFFFF, al * .9); }
        px = x; py = y; pw = w * head; pc = c; pa = ca; pcore = core; pca = al;
      }
    }
  }

  // ---------------------------------------------------------------------------------------------- the picture
  const VIDEO = `precision mediump float; varying vec2 uv; varying vec2 screen; uniform sampler2D film, ramp; uniform vec4 look;
    float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
    void main() {
      float v = texture2D(film, uv).r; vec2 c = screen - 0.5;
      v *= 1.0 - look.r * (1.0 - smoothstep(0.06, 0.60, screen.x)); v *= look.g * (1.0 - look.b * dot(c, c) * 1.5);
      vec3 col = texture2D(ramp, vec2(clamp(v, 0.0, 1.0) * 0.99609375 + 0.001953125, 0.5)).rgb;
      gl_FragColor = vec4(col + (hash(gl_FragCoord.xy) + hash(gl_FragCoord.yx + 17.0) - 1.0) / 255.0, 1.0);
    }`;
  const VIDEO_V = 'attribute vec2 at; uniform vec4 part; varying vec2 uv; varying vec2 screen; void main() { gl_Position = vec4(at * 2.0 - 1.0, 0.0, 1.0); screen = at; uv = part.xy + vec2(at.x, 1.0 - at.y) * part.zw; }';
  const GLOW = 'precision mediump float; varying vec2 uv; varying vec4 tint; void main() { float f = max(0.0, 1.0 - dot(uv, uv)); gl_FragColor = vec4(tint.rgb * tint.a * f * f, 0.0); }';
  const GLOW_V = 'attribute vec2 at; attribute vec2 place; attribute vec4 colour; uniform float wide; varying vec2 uv; varying vec4 tint; void main() { gl_Position = vec4(at.x / wide * 2.0 - 1.0, 1.0 - at.y * 2.0, 0.0, 1.0); uv = place; tint = colour; }';

  function hole() {
    const canvas = document.getElementById('sky'), hero = canvas.closest('.hero');
    const gl = canvas.getContext('webgl', { alpha: false, antialias: false, powerPreference: 'high-performance' });
    if (!gl) return null;                                                                       // the still picture behind the canvas stays
    const program = (v, f) => {
      const p = gl.createProgram();
      for (const [kind, code] of [[gl.VERTEX_SHADER, v], [gl.FRAGMENT_SHADER, f]]) { const s = gl.createShader(kind); gl.shaderSource(s, code); gl.compileShader(s); gl.attachShader(p, s); }
      gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p) || 'shader');
      return p;
    };
    const texture = unit => {
      gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
      for (const [k, v] of [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    };
    const pv = program(VIDEO_V, VIDEO), pg = program(GLOW_V, GLOW), corner = gl.createBuffer(), shape = gl.createBuffer(), order = gl.createBuffer(), at = (p, n) => gl.getUniformLocation(p, n);
    gl.bindBuffer(gl.ARRAY_BUFFER, corner); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), gl.STATIC_DRAW);
    const index = new Uint16Array(MAX_QUADS * 6);
    for (let i = 0, v = 0; v < MAX_QUADS * 4; v += 4) for (const k of [0, 1, 2, 0, 2, 3]) index[i++] = v + k;
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, order); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, index, gl.STATIC_DRAW);
    texture(0); texture(1);
    const film = document.createElement('video');
    Object.assign(film, { src: 'site/hole.mp4', muted: true, loop: true, playsInline: true, preload: 'auto' });
    const lights = new Lights(), quads = new Quads(), hand = { x: 0, y: 0, here: false, touch: 0 };
    let theme = THEMES.purple, ramp = theme.ramp.slice(), from = ramp, blend = 1, last = 0, light = 0, lean = [0, 0], W = 1, H = 1, shown = true, started = false, looked = false, alone = true;

    function colours() {
      const px = new Uint8Array(1024);
      for (let i = 0, k = 0; i < 256; i++) {
        const v = i / 255;
        while (v > AT[k + 1]) k++;
        const c = mix(ramp[k], ramp[k + 1], (v - AT[k]) / (AT[k + 1] - AT[k]));
        px.set([c >> 16 & 255, c >> 8 & 255, c & 255, 255], i * 4);
      }
      gl.activeTexture(gl.TEXTURE1); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 256, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, px);
    }
    function size() {
      const d = Math.min(devicePixelRatio || 1, 1.75), r = canvas.getBoundingClientRect();
      W = r.width; H = r.height; canvas.width = Math.max(1, Math.round(W * d)); canvas.height = Math.max(1, Math.round(H * d));
      if (started && calm.matches) paint(0);
    }
    function paint(dt) {
      if (blend < 1) { blend = Math.min(1, blend + dt * 1.8); ramp = from.map((c, i) => mix(c, theme.ramp[i], blend)); colours(); }
      const t = film.currentTime / 12 * 2 * Math.PI, hx = .6406 + .0034 * Math.cos(t), hy = .49 - .005 * Math.sin(t), hr = .2228 - .0049 * Math.sin(t);       // where the hole is in the video
      const wide = W / H, part = wide / (16 / 9), pu = Math.min(part, 1) / 1.02, pw = Math.min(1 / part, 1) / 1.02, upright = tall.matches, tx = upright ? .5 : hx, ty = upright ? .5 : hy;
      const k = 1 - Math.exp(-3 * dt), m = hand.here && !calm.matches ? [hand.x / W - .5, hand.y / H - .5] : [0, 0];
      lean = lean.map((v, i) => v + (m[i] - v) * k);                                             // the picture leans a little towards the pointer
      const u0 = Math.max(0, Math.min(1 - pu, hx - tx * pu + lean[0] * .018 * pu)), v0 = Math.max(0, Math.min(1 - pw, hy - ty * pw + lean[1] * .018 * pw));
      const X = (hx - u0) / pu * wide, Y = (hy - v0) / pw, R = hr / pw;
      if (!looked && !calm.matches) { looked = true; lights.shower(wide, X, Y, 70); }
      gl.viewport(0, 0, canvas.width, canvas.height); gl.disable(gl.BLEND);
      gl.useProgram(pv); gl.uniform1i(at(pv, 'film'), 0); gl.uniform1i(at(pv, 'ramp'), 1); gl.uniform4f(at(pv, 'part'), u0, v0, pu, pw); gl.uniform4f(at(pv, 'look'), upright ? 0 : .66, 1 + .16 * lights.energy, .5, 0);
      gl.activeTexture(gl.TEXTURE0); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, film);
      for (let i = 0; i < 3; i++) gl.disableVertexAttribArray(i);
      let a = gl.getAttribLocation(pv, 'at'); gl.bindBuffer(gl.ARRAY_BUFFER, corner); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      if (calm.matches) return;
      if (hand.here) lights.pointer(hand.x / H, hand.y / H, dt);
      else if (alone && light % 24 < 13) { const s = light * .62; lights.pointer(X + Math.sin(s * 1.7) * .52 * Math.min(1, wide), Y + Math.cos(s * 1.1) * .40, dt); }      // until the pointer comes, an unseen hand shows what happens
      lights.step(dt, X, Y, R); quads.n = 0; lights.draw(quads, X, Y, R, theme, hand.here && !hand.touch);
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); gl.useProgram(pg); gl.uniform1f(at(pg, 'wide'), wide); gl.bindBuffer(gl.ARRAY_BUFFER, shape); gl.bufferData(gl.ARRAY_BUFFER, quads.b.subarray(0, quads.n * STRIDE), gl.DYNAMIC_DRAW);
      for (const [n, c, type, norm, off] of [['at', 2, gl.FLOAT, false, 0], ['place', 2, gl.FLOAT, false, 8], ['colour', 4, gl.UNSIGNED_BYTE, true, 16]]) { a = gl.getAttribLocation(pg, n); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, c, type, norm, STRIDE, off); }
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, order); gl.drawElements(gl.TRIANGLES, quads.n / 4 * 6, gl.UNSIGNED_SHORT, 0);
    }
    function frame(now) {
      if (!shown || document.hidden || calm.matches) { last = 0; return; }
      const dt = last ? Math.min((now - last) / 1000, .1) : 0;
      last = now; light += dt;
      if (film.readyState >= 2) paint(dt);
      requestAnimationFrame(frame);
    }
    function go() {
      if (!started) return;
      if (calm.matches) { film.pause(); paint(0); return; }
      if (shown && !document.hidden) { film.play().catch(() => {}); last = 0; requestAnimationFrame(frame); } else film.pause();
    }
    film.addEventListener('loadeddata', () => { started = true; size(); colours(); paint(0); hero.classList.add('live'); go(); }, { once: true });
    new ResizeObserver(size).observe(canvas);
    new IntersectionObserver(e => { const now = e[0].isIntersecting; if (now !== shown) { shown = now; go(); } }).observe(hero);
    document.addEventListener('visibilitychange', go);
    calm.addEventListener('change', go);
    canvas.addEventListener('webglcontextlost', () => { shown = false; hero.classList.remove('live'); });
    const place = e => { const r = canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, inside = y > -20 && y < r.height + 20; if (inside && !hand.here) { lights.mx = x / H; lights.my = y / H; } hand.x = x; hand.y = y; hand.touch = e.pointerType === 'touch'; hand.here = inside; };
    addEventListener('pointermove', e => { alone = e.pointerType === 'touch'; place(e); }, { passive: true });
    for (const n of ['pointerup', 'pointercancel']) addEventListener(n, e => { if (e.pointerType === 'touch') hand.here = false; }, { passive: true });
    addEventListener('pointerdown', e => { place(e); if (hand.here && !calm.matches) lights.burst(hand.x / H, hand.y / H, 26, .42); }, { passive: true });
    document.documentElement.addEventListener('pointerleave', () => { hand.here = false; });
    film.load();
    return name => { from = ramp; theme = THEMES[name]; blend = calm.matches ? 1 : 0; if (calm.matches) { ramp = theme.ramp.slice(); colours(); if (started) paint(0); } };
  }

  // ---------------------------------------------------------------------------------------------- the page around it
  let colour = null;
  try { colour = hole(); } catch (e) { console.warn('The live black hole cannot be shown:', e.message); }
  for (const input of document.querySelectorAll('.colours input')) input.addEventListener('change', () => { document.documentElement.dataset.theme = input.value; if (colour) colour(input.value); });
  if (colour) document.querySelector('.colours').hidden = false;

  const tour = document.getElementById('tour'), chapters = [...document.querySelectorAll('.chapters button')];
  for (const b of chapters) b.addEventListener('click', () => { tour.currentTime = +b.dataset.at; tour.play().catch(() => {}); tour.scrollIntoView({ block: 'nearest' }); });
  tour.addEventListener('timeupdate', () => { let now = null; for (const b of chapters) if (tour.currentTime >= +b.dataset.at - .05) now = b; for (const b of chapters) if (b === now) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current'); });
})();
