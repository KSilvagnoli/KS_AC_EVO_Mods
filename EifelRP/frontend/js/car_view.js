/**
 * EifelOS — A small 3D car for the Shop.
 * Plain WebGL, drawn only when something changes. The meshes come from `/api/car-mesh`, made by the
 * server from the player's own game; paint and occlusion are baked into their vertices.
 * Axes as in ACE: x to the car's left, y up, z forward, metres.
 */

const VERTEX = `
attribute vec3 aPosition; attribute vec3 aNormal; attribute vec4 aColor; attribute vec2 aCoord; attribute float aShade;
uniform mat4 uView; uniform mat4 uPlace; uniform vec4 uUnpack;
varying vec3 vWorld; varying vec3 vNormal; varying vec4 vColor; varying float vShade; varying vec2 vCoord;
void main() {
  vec4 world = uPlace * vec4(aPosition * uUnpack.w + uUnpack.xyz, 1.0);
  vWorld = world.xyz;
  vNormal = (uPlace * vec4(aNormal, 0.0)).xyz;
  vShade = aShade; vColor = aColor; vCoord = aCoord;
  gl_Position = uView * world;
}`;

const FRAGMENT = `
precision highp float;
varying vec3 vWorld; varying vec3 vNormal; varying vec4 vColor; varying float vShade; varying vec2 vCoord;
uniform vec3 uEye; uniform vec3 uPaint; uniform vec4 uLook; uniform float uGlow; uniform float uMode;
uniform sampler2D uSheet;
// A dark studio: a wide soft light overhead, strips on both sides, a faint floor.
vec3 studio(vec3 d, float rough) {
  float soft = mix(0.06, 0.6, rough);
  float top = smoothstep(0.62 - soft, 0.62 + soft, d.y) * smoothstep(-soft, soft, 0.62 - abs(d.x));
  float side = smoothstep(0.16 - soft * 0.4, 0.16 + soft * 0.4, d.y) * smoothstep(0.5 + soft * 0.4, 0.5 - soft * 0.4, d.y) * smoothstep(0.5 - soft, 0.5 + soft, abs(d.x));
  float front = smoothstep(0.75 - soft, 0.75 + soft, d.z) * smoothstep(0.02, 0.35, d.y);
  return vec3(0.045, 0.052, 0.066) * (0.6 + 0.8 * max(d.y, 0.0)) + vec3(1.0, 0.98, 0.95) * (top * 1.5 + side * 0.85 + front * 0.35);
}
void main() {
  if (uMode > 1.5) {  // the shadow on the floor
    float d = length(vCoord);
    gl_FragColor = vec4(0.0, 0.0, 0.0, 0.62 * smoothstep(1.0, 0.25, d));
    return;
  }
  vec4 paint = vColor;
  float alpha = uLook.z;
  if (uMode > 0.5) { paint = texture2D(uSheet, vCoord); alpha = paint.a; if (alpha < 0.02) discard; paint.a = 0.0; }
  vec3 base = pow(paint.rgb, vec3(2.2)) + uPaint * paint.a;
  base = max(base, vec3(0.0));
  vec3 n = normalize(vNormal);
  vec3 v = normalize(uEye - vWorld);
  if (dot(n, v) < 0.0) n = -n;
  float facing = max(dot(n, v), 0.0);
  float metal = uLook.x; float rough = uLook.y; float shade = mix(0.35, 1.0, vShade);
  float up = n.y * 0.5 + 0.5;
  vec3 light = mix(vec3(0.10, 0.105, 0.12), vec3(0.95, 0.96, 1.0), up * up);
  light += vec3(0.55, 0.53, 0.50) * max(dot(n, normalize(vec3(0.5, 0.45, 0.75))), 0.0);
  vec3 r = reflect(-v, n);
  vec3 f0 = mix(vec3(0.04), base, metal);
  vec3 fresnel = f0 + (max(vec3(1.0 - rough), f0) - f0) * pow(1.0 - facing, 5.0);
  vec3 color = base * (1.0 - metal) * light * shade + studio(r, rough) * fresnel * mix(shade, 1.0, 0.3);
  if (uLook.w > 0.0) color += studio(r, 0.03) * (0.04 + 0.5 * pow(1.0 - facing, 5.0)) * uLook.w * shade;
  if (alpha < 1.0 && uMode < 0.5) { color = studio(r, 0.05) * (0.06 + 0.7 * pow(1.0 - facing, 5.0)); alpha = clamp(alpha + pow(1.0 - facing, 4.0) * 0.4, 0.0, 1.0); }
  color += vec3(0.25, 0.55, 1.0) * uGlow * (0.25 + 0.75 * pow(1.0 - facing, 2.0));
  color = 1.0 - exp(-color * 1.3);
  gl_FragColor = vec4(pow(clamp(color, 0.0, 1.0), vec3(1.0 / 2.2)), alpha);
}`;

const FOV = 0.42;
const FRONT = { yaw: 0.72, pitch: 0.2 };
// ACE's CarPartType numbers of what sits around the driver: wheel, levers, mirror, dashboard, pedals and so on.
const CABIN = new Set([35, 36, 37, 38, 39, 40, 43, 44, 45, 46, 300, 301, 302, 303, 304]);

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const unit = (a) => {
  const l = Math.hypot(...a) || 1;
  return [a[0] / l, a[1] / l, a[2] / l];
};

/** Camera matrix for WebGL, column by column: looks from `eye` at `to`. */
function viewMatrix(eye, to, aspect) {
  const z = unit(sub(eye, to));
  const x = unit(cross([0, 1, 0], z));
  const y = cross(z, x);
  const near = 0.05;
  const far = 40;
  const f = 1 / Math.tan(FOV / 2);
  const a = f / aspect;
  const c = (far + near) / (near - far);
  const d = (2 * far * near) / (near - far);
  const t = [-dot(x, eye), -dot(y, eye), -dot(z, eye)];
  const out = [];
  for (let i = 0; i < 3; i += 1) out.push(a * x[i], f * y[i], c * z[i], -z[i]);
  out.push(a * t[0], f * t[1], c * t[2] + d, -t[2]);
  return out;
}

export class CarView {
  /** Throws when the phone has no WebGL. */
  constructor() {
    this.canvas = document.createElement("canvas");
    this.canvas.className = "cp-canvas";
    const gl = this.canvas.getContext("webgl", { antialias: true, alpha: true, premultipliedAlpha: false, powerPreference: "low-power" });
    if (!gl) throw new Error("no WebGL");
    this.gl = gl;
    this.lost = false;
    this.canvas.addEventListener("webglcontextlost", () => (this.lost = true));
    this.program = this._program();
    this.meshes = new Map();
    this.model = null;
    this.shown = { rim: "", parts: new Set(), paints: {} };
    this.cam = { ...FRONT, dist: 8, to: [0, 0.6, 0] };
    this.glow = { key: "", until: 0 };
    this.blank = this._texture(null);
    this.shadow = this._shadow();
    this._drag();
    new ResizeObserver(() => this.draw()).observe(this.canvas);
  }

  _program() {
    const gl = this.gl;
    const program = gl.createProgram();
    for (const [kind, text] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
      const shader = gl.createShader(kind);
      gl.shaderSource(shader, text);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader) || "shader");
      gl.attachShader(program, shader);
    }
    ["aPosition", "aNormal", "aColor", "aCoord", "aShade"].forEach((name, i) => gl.bindAttribLocation(program, i, name));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error("shader link");
    this.at = {};
    for (const name of ["uView", "uPlace", "uUnpack", "uEye", "uPaint", "uLook", "uGlow", "uMode", "uSheet"]) {
      this.at[name] = gl.getUniformLocation(program, name);
    }
    return program;
  }

  _texture(image) {
    const gl = this.gl;
    const texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    if (image) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
    else gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4));
    const size = image ? [image.width, image.height] : [1, 1];
    const even = size.every((n) => (n & (n - 1)) === 0);
    if (even) gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, even ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, even ? gl.REPEAT : gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, even ? gl.REPEAT : gl.CLAMP_TO_EDGE);
    return texture;
  }

  _shadow() {
    const gl = this.gl;
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, 0, -1, -1, -1, 1, 0, -1, 1, -1, -1, 0, 1, -1, 1, 1, 0, 1, 1, 1]), gl.STATIC_DRAW);
    return buffer;
  }

  /** Switch to another car; meshes of the old one are dropped. `load(number)` resolves to one mesh's ArrayBuffer. */
  setModel(model, load) {
    const gl = this.gl;
    for (const mesh of this.meshes.values()) {
      mesh.dropped = true;
      if (!mesh.ready) continue;
      gl.deleteBuffer(mesh.vertices);
      gl.deleteBuffer(mesh.indices);
      mesh.groups.forEach((g) => g.texture && gl.deleteTexture(g.texture));
    }
    this.meshes = new Map();
    this.model = model;
    this.load = load;
    this.size = null;
    this.cam = { ...FRONT, dist: 8, to: [0, 0.6, 0] };
  }

  /** What to show: the key of a wheel set, the keys of the fitted parts, and paint by material. */
  async show({ rim, parts, paints }) {
    const model = this.model;
    this.shown = { rim, parts: new Set(parts), paints: { ...model.paints, ...paints } };
    const wanted = [...new Set(this._items().map((i) => i.mesh))];
    // Two at a time: a browser keeps few connections per server, and the phone needs some for itself.
    const queue = wanted.filter((n) => !this.meshes.has(n));
    const next = async () => {
      while (queue.length && this.model === model) {
        const number = queue.shift();
        const slot = { ready: false };
        this.meshes.set(number, slot);
        try {
          const data = await this.load(number);
          if (this.model === model) this._upload(slot, data);
        } catch {
          slot.failed = true;
        }
      }
    };
    await Promise.all([next(), next()]);
    if (this.model !== model) return;
    this._measure();
    this.draw();
  }

  _items() {
    const { model, shown } = this;
    if (!model) return [];
    const rim = model.rims.find((r) => r.key === shown.rim) || model.rims.find((r) => r.key === model.rim) || model.rims[0];
    const hidden = this._hidden();
    const named = (thing) => thing.items.map((i) => ({ ...i, part: thing.key }));
    const kept = [...model.items.filter((i) => !i.line.some((b) => hidden.has(b))), ...(rim ? named(rim) : [])];
    return [...kept, ...model.parts.filter((p) => shown.parts.has(p.key)).flatMap(named)];
  }

  _hidden() {
    return new Set(this.model.parts.filter((p) => this.shown.parts.has(p.key)).flatMap((p) => p.hides));
  }

  _upload(slot, data) {
    const gl = this.gl;
    const view = new DataView(data);
    if (view.getUint32(0, true) !== 0x314d5245) throw new Error("not a mesh");
    const size = view.getUint32(4, true);
    const head = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 8, size)));
    const start = 8 + size;
    const length = head.vertices * (head.coords ? 24 : 16);
    slot.vertices = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, slot.vertices);
    gl.bufferData(gl.ARRAY_BUFFER, new Uint8Array(data, start, length), gl.STATIC_DRAW);
    slot.indices = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, slot.indices);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint8Array(data, start + length, head.indices * 2), gl.STATIC_DRAW);
    Object.assign(slot, { groups: head.groups, centre: head.centre, scale: head.scale, low: head.low, high: head.high, coords: head.coords, count: head.vertices, ready: true });
    for (const group of slot.groups) {
      if (!group.sheet) continue;
      const image = new Image();
      image.onload = () => {
        if (slot.dropped) return;
        group.texture = this._texture(image);
        this.draw();
      };
      image.src = `data:image/png;base64,${group.sheet}`;
      delete group.sheet;
      group.sticker = true;
    }
  }

  _box(items) {
    const low = [Infinity, Infinity, Infinity];
    const high = [-Infinity, -Infinity, -Infinity];
    for (const item of items) {
      const mesh = this.meshes.get(item.mesh);
      if (!mesh?.ready) continue;
      for (let corner = 0; corner < 8; corner += 1) {
        const p = [0, 1, 2].map((a) => (corner & (1 << a) ? mesh.high[a] : mesh.low[a]));
        for (let a = 0; a < 3; a += 1) {
          const v = item.at[a] * p[0] + item.at[4 + a] * p[1] + item.at[8 + a] * p[2] + item.at[12 + a];
          low[a] = Math.min(low[a], v);
          high[a] = Math.max(high[a], v);
        }
      }
    }
    return low[0] < high[0] ? { low, high, mid: low.map((v, a) => (v + high[a]) / 2) } : null;
  }

  _measure() {
    if (this.size || !this.model) return;
    const box = this._box(this._items());
    if (!box) return;
    this.size = box;
    this.home = { ...FRONT, to: [0, box.low[1] + (box.high[1] - box.low[1]) * 0.46, box.mid[2]], dist: this._fit(box) };
    this.cam = { ...this.home };
  }

  _fit(box) {
    const length = box.high[2] - box.low[2];
    const width = box.high[0] - box.low[0];
    return (Math.hypot(length * 0.78, width * 0.9) / 2 / Math.tan(FOV / 2)) * (1 / Math.max(1, Math.min(2.1, this._aspect()))) * 1.12 + width / 2;
  }

  _aspect() {
    return (this.canvas.clientWidth || 320) / (this.canvas.clientHeight || 170);
  }

  /** Turn to a part (or wheel set) and make it glow for a moment; without a key, back to the whole car. */
  focus(key) {
    if (!this.size) return;
    const items = key ? this._items().filter((i) => i.part === key) : [];
    const box = this._box(items);
    if (!box) {
      this._moveTo(this.home);
      return;
    }
    this.glow = { key, until: performance.now() + 1100 };
    const type = this.model.parts.find((p) => p.key === key)?.type ?? -1;
    const reach = Math.hypot(...sub(box.high, box.low));
    const middle = this.size.mid[2];
    const half = (this.size.high[2] - this.size.low[2]) / 2;
    const seats = type === 32 || type === 70;
    if (seats || CABIN.has(type)) {
      // In the cabin: look from the driver's head, or from the dashboard at the seats.
      this._moveTo({ yaw: seats ? 0.35 : Math.PI - 0.25, pitch: seats ? 0.78 : 0.62, to: box.mid, dist: Math.max(0.6, reach * (seats ? 0.95 : 1.75)), inside: true });
      return;
    }
    const along = (box.mid[2] - middle) / half;
    const wide = box.high[2] - box.low[2] > half;
    const wheels = this.model.rims.some((r) => r.key === key);
    const yaw = wheels ? 1.05 : wide ? 0.95 : along < -0.35 ? Math.PI - 0.7 : along > 0.35 ? 0.6 : 1.1;
    this._moveTo({ ...this.home, yaw, pitch: along < -0.35 && !wide ? 0.3 : 0.2, dist: this.home.dist * (wheels || wide ? 0.95 : 0.9) });
  }

  _moveTo(goal) {
    const from = { ...this.cam };
    const start = performance.now();
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const turn = (this._turn = (this._turn || 0) + 1);
    let around = goal.yaw - from.yaw;
    around -= Math.round(around / (2 * Math.PI)) * 2 * Math.PI;
    const step = (now) => {
      if (turn !== this._turn) return;
      const t = still ? 1 : Math.min(1, (now - start) / 550);
      const e = t * t * (3 - 2 * t);
      const mix = (a, b) => a + (b - a) * e;
      this.cam = {
        yaw: from.yaw + around * e,
        pitch: mix(from.pitch, goal.pitch),
        dist: mix(from.dist, goal.dist),
        to: from.to.map((v, i) => mix(v, goal.to[i])),
        inside: goal.inside && t > 0.5,
      };
      this._paint();
      if (t < 1 || performance.now() < this.glow.until) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  _drag() {
    const el = this.canvas;
    let last = null;
    el.addEventListener("pointerdown", (ev) => {
      last = [ev.clientX, ev.clientY];
      el.setPointerCapture(ev.pointerId);
    });
    el.addEventListener("pointermove", (ev) => {
      if (!last) return;
      this._turn = (this._turn || 0) + 1;
      this.cam.yaw -= (ev.clientX - last[0]) * 0.011;
      this.cam.pitch = Math.max(0.03, Math.min(1.2, this.cam.pitch + (ev.clientY - last[1]) * 0.006));
      last = [ev.clientX, ev.clientY];
      this.draw();
    });
    for (const name of ["pointerup", "pointercancel"]) el.addEventListener(name, () => (last = null));
  }

  draw() {
    if (this._asked) return;
    this._asked = true;
    requestAnimationFrame(() => {
      this._asked = false;
      this._paint();
    });
  }

  _paint() {
    const { gl, canvas, at, cam } = this;
    if (this.lost || !this.size || !canvas.clientWidth) return;
    const scale = Math.min(2, window.devicePixelRatio || 1);
    const [w, h] = [Math.round(canvas.clientWidth * scale), Math.round(canvas.clientHeight * scale)];
    if (canvas.width !== w || canvas.height !== h) Object.assign(canvas, { width: w, height: h });
    gl.viewport(0, 0, w, h);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.useProgram(this.program);
    const eye = [
      cam.to[0] + Math.sin(cam.yaw) * Math.cos(cam.pitch) * cam.dist,
      cam.to[1] + Math.sin(cam.pitch) * cam.dist,
      cam.to[2] + Math.cos(cam.yaw) * Math.cos(cam.pitch) * cam.dist,
    ];
    gl.uniformMatrix4fv(at.uView, false, viewMatrix(eye, cam.to, w / h));
    gl.uniform3fv(at.uEye, eye);
    gl.uniform1i(at.uSheet, 0);
    gl.activeTexture(gl.TEXTURE0);
    gl.enable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);
    gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.enableVertexAttribArray(0);

    this._floor();
    const left = Math.max(0, this.glow.until - performance.now()) / 1100;
    const hidden = this._hidden();
    const items = this._items();
    for (const pass of ["solid", "sticker", "glass"]) {
      gl.depthMask(pass === "solid");
      gl[pass === "sticker" ? "enable" : "disable"](gl.POLYGON_OFFSET_FILL);
      gl.polygonOffset(-2, -2);
      for (const item of items) {
        const mesh = this.meshes.get(item.mesh);
        if (!mesh?.ready) continue;
        const groups = mesh.groups.filter((g) => (g.sticker ? "sticker" : g.glass ? "glass" : "solid") === pass && !g.under.some((b) => hidden.has(b)));
        if (!groups.length || (pass === "glass" && cam.inside)) continue;
        this._bind(mesh, item.at);
        gl.uniform1f(at.uGlow, item.part && item.part === this.glow.key ? 0.9 * left * left : 0);
        for (const group of groups) this._group(group);
      }
    }
    gl.depthMask(true);
  }

  _bind(mesh, place) {
    const { gl, at } = this;
    gl.bindBuffer(gl.ARRAY_BUFFER, mesh.vertices);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, mesh.indices);
    gl.vertexAttribPointer(0, 3, gl.SHORT, false, 16, 0);
    gl.enableVertexAttribArray(1);
    gl.vertexAttribPointer(1, 3, gl.BYTE, true, 16, 8);
    gl.enableVertexAttribArray(4);
    gl.vertexAttribPointer(4, 1, gl.UNSIGNED_BYTE, true, 16, 11);
    gl.enableVertexAttribArray(2);
    gl.vertexAttribPointer(2, 4, gl.UNSIGNED_BYTE, true, 16, 12);
    if (mesh.coords) {
      gl.enableVertexAttribArray(3);
      gl.vertexAttribPointer(3, 2, gl.FLOAT, false, 8, mesh.count * 16);
    } else gl.disableVertexAttribArray(3);
    gl.uniformMatrix4fv(at.uPlace, false, place);
    gl.uniform4f(at.uUnpack, ...mesh.centre, mesh.scale);
  }

  _group(group) {
    const { gl, at } = this;
    const paint = this.shown.paints[group.material];
    const delta = paint ? paint.rgb.map((v, i) => v - group.base[i]) : [0, 0, 0];
    gl.uniform3fv(at.uPaint, delta);
    gl.uniform4f(at.uLook, paint ? paint.metal * 0.75 : group.metal, paint ? Math.max(0.2, paint.rough) : group.rough, group.alpha, group.coat || 0);
    gl.uniform1f(at.uMode, group.sticker ? 1 : 0);
    gl.bindTexture(gl.TEXTURE_2D, group.texture || this.blank);
    gl.drawElements(gl.TRIANGLES, group.count, gl.UNSIGNED_SHORT, group.start * 2);
  }

  _floor() {
    const { gl, at, size } = this;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.shadow);
    gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 20, 0);
    for (const i of [1, 2, 4]) gl.disableVertexAttribArray(i);
    gl.enableVertexAttribArray(3);
    gl.vertexAttribPointer(3, 2, gl.FLOAT, false, 20, 12);
    const wide = (size.high[0] - size.low[0]) * 0.62;
    const long = (size.high[2] - size.low[2]) * 0.56;
    gl.uniformMatrix4fv(at.uPlace, false, [wide, 0, 0, 0, 0, 1, 0, 0, 0, 0, long, 0, 0, size.low[1] + 0.005, size.mid[2], 1]);
    gl.uniform4f(at.uUnpack, 0, 0, 0, 1);
    gl.uniform1f(at.uMode, 2);
    gl.depthMask(false);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }
}
