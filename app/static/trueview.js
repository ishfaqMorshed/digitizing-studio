// Realistic view: every stitch drawn as a real thread, on the graphics card.
//
// The thread model comes from the team's Embroidery Digitizer (static/trueview.js there), where it was matched
// side by side against Hatch's own TrueView. A thread is a little cylinder of twisted plies: dark along its sides,
// a highlight along the top (light from the top left), fine diagonal grooves from the twist. It dives into the cloth
// at both ends (rounded, darker there) and bows up off the cloth along its length, so satin reads as a raised,
// rounded cord and tatami as woven cloth. Each stitch lies over the ones sewn before it, with a soft contact shadow.
// The same model draws the engine's preview pictures (trueview.py), so the app and the proofs look alike.
//
//   const tv = TrueView.create();            // null when the browser has no WebGL2
//   tv.setStitches(Float32Array [ax, ay, bx, by, r, g, b, idx] per stitch, in mm, rgb 0..1)
//   tv.render(width, height, scale, tx, ty, count) -> canvas (transparent where there is no thread)
'use strict';
window.TrueView = (() => {
  const C = { THREAD_MM: 0.60, DIFF_FLOOR: 0.90, GROOVE: 0.08, GAIN: 1.40, PITCH: 0.65, SLOPE: 0.6, SPEC: 0.50,
              LIFT: 0.16, BULGE: 0.6, LIGHT_Z: 0.75, ALONG_FLOOR: 0.60, SHADOW: 0.15 };
  const f = v => v.toFixed(4);

  const VS = `#version 300 es
  precision highp float;
  layout(location=0) in vec2 corner;            // (0|1 along, -1|1 across)
  layout(location=1) in vec4 seg;               // a.xy, b.xy in mm
  layout(location=2) in vec4 col;               // rgb, stitch number
  uniform vec2 uView;                           // canvas size px
  uniform vec3 uXf;                             // scale px/mm, tx, ty
  uniform float uW;                             // thread width px
  out vec2 vP;
  flat out float vL; flat out vec3 vCol; flat out float vIdx; flat out vec2 vU;
  void main() {
    vec2 a = seg.xy * uXf.x + uXf.yz, b = seg.zw * uXf.x + uXf.yz;
    vec2 d = b - a; float L = length(d);
    vec2 u = L > 1e-4 ? d / L : vec2(1.0, 0.0);
    if (L < 0.8 * uW) { vec2 m = (a + b) * 0.5; L = 0.8 * uW; a = m - u * L * 0.5; }   // tiny stitch: a dot of thread
    vec2 n = vec2(-u.y, u.x);
    float pad = ceil(0.7 * uW) + 1.0;
    float x = mix(-pad, L + pad, corner.x), y = corner.y * (uW * 0.5 + pad);
    vec2 p = a + u * x + n * y;
    vP = vec2(x, y); vL = L; vCol = col.rgb; vIdx = col.a; vU = u;
    gl_Position = vec4(p.x / uView.x * 2.0 - 1.0, 1.0 - p.y / uView.y * 2.0, 0.0, 1.0);
  }`;

  const FS = `#version 300 es
  precision highp float;
  in vec2 vP; flat in float vL; flat in vec3 vCol; flat in float vIdx; flat in vec2 vU;
  uniform float uW;
  out vec4 o;
  const vec2 LIGHT = vec2(-0.6, -0.8);
  float hash(float n) { return fract(sin(n * 12.9898) * 43758.5453); }
  void main() {
    float W = uW, cap = W * 0.5, L = vL, x = vP.x, y = vP.y;
    float dx = min(x, L - x);                                   // rounded ends: a capsule
    float ex = dx < cap ? cap - dx : 0.0;
    float r = sqrt(y * y + ex * ex);
    float alpha = clamp(cap + 0.5 - r, 0.0, 1.0);
    float sh = 0.5 - 0.5 * tanh((r - cap) / (0.45 * W));       // soft contact shadow round the thread
    float v = clamp(y / (W * 0.5), -1.0, 1.0);                  // twisted plies on a little cylinder
    float nz = sqrt(max(0.0, 1.0 - v * v));
    float pitch = max(2.0, ${f(C.PITCH)} * W);
    float off = floor(hash(vIdx) * 3.0) * 7919.0;
    float phase = (x + off + (v + 1.0) * 0.5 * W * ${f(C.SLOPE)}) / pitch;
    float groove = pow(0.5 + 0.5 * cos(6.2831853 * phase), 1.5);
    float diffuse = (${f(C.DIFF_FLOOR)} + (1.0 - ${f(C.DIFF_FLOOR)}) * nz) * (1.0 - ${f(C.GROOVE)} + ${f(C.GROOVE)} * groove);
    float spec = exp(-((v + 0.2) * (v + 0.2)) / 0.22) * groove * groove;
    float e = clamp(dx / (0.8 * W), 0.0, 1.0);                  // darker where it dives into the cloth
    float dive = 0.7 + 0.3 * (e * (2.0 - e));
    float q = floor(dot(vU, LIGHT) * 4.0 + 0.5);                // bowed up off the cloth: lit like an arch
    float tt = (x - L * 0.5) / max(L * 0.5, 1.0);
    float slope = 2.0 * ${f(C.BULGE)} * tt;
    float nzA = 1.0 / sqrt(1.0 + slope * slope);
    float lxy = sqrt(max(0.0, 1.0 - ${f(C.LIGHT_Z)} * ${f(C.LIGHT_Z)}));
    float lit = (nzA * ${f(C.LIGHT_Z)} + slope * nzA * (q / 4.0) * lxy) / ${f(C.LIGHT_Z)};
    float along = clamp(lit, ${f(C.ALONG_FLOOR)}, 1.15);
    float glint = exp(-((tt - 0.35 * q / 4.0) * (tt - 0.35 * q / 4.0)) / 0.30);
    float face = abs(vU.x * LIGHT.y - vU.y * LIGHT.x);         // thread facing across the light looks brighter
    float jit = (hash(vIdx * 1.37 + 0.11) + hash(vIdx * 2.71 + 0.53) + hash(vIdx * 0.61 + 0.97) - 1.5) * 2.0;
    float bright = (0.88 + 0.18 * face) * (1.0 + 0.035 * jit);
    vec3 base = (${f(C.LIFT)} + (1.0 - ${f(C.LIFT)}) * vCol) * (${f(C.GAIN)} * bright);
    vec3 add = (diffuse * dive * along * base + ${f(C.SPEC)} * bright * spec * dive * glint) * alpha;
    float keep = (1.0 - alpha) * (1.0 - ${f(C.SHADOW)} * sh);
    o = vec4(add, 1.0 - keep);                                  // premultiplied: dst = add + dst * keep
  }`;

  function create() {
    const canvas = document.createElement('canvas');
    const gl = canvas.getContext('webgl2', { premultipliedAlpha: true, preserveDrawingBuffer: true, antialias: false, alpha: true });
    if (!gl) return null;
    const sh = (type, src) => {
      const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      return s;
    };
    let prog;
    try {
      prog = gl.createProgram();
      gl.attachShader(prog, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FS));
      gl.linkProgram(prog);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
    } catch (e) { console.warn('Realistic thread view unavailable:', e); return null; }
    const U = n => gl.getUniformLocation(prog, n);
    const uView = U('uView'), uXf = U('uXf'), uW = U('uW');
    const vao = gl.createVertexArray(); gl.bindVertexArray(vao);
    const quad = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, quad);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, -1, 1, -1, 0, 1, 1, 1]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const inst = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, inst);
    gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 4, gl.FLOAT, false, 32, 0); gl.vertexAttribDivisor(1, 1);
    gl.enableVertexAttribArray(2); gl.vertexAttribPointer(2, 4, gl.FLOAT, false, 32, 16); gl.vertexAttribDivisor(2, 1);
    let n = 0, lost = false;
    canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); lost = true; });
    const maxSize = gl.getParameter(gl.MAX_RENDERBUFFER_SIZE) || 4096;
    return {
      ok: () => !lost,
      maxSize,
      setStitches(data) {
        gl.bindBuffer(gl.ARRAY_BUFFER, inst);
        gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
        n = data.length / 8;
      },
      render(w, h, scale, tx, ty, count) {
        if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
        gl.viewport(0, 0, w, h);
        gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
        const k = Math.min(n, count == null ? n : count);
        if (k > 0) {
          gl.useProgram(prog); gl.bindVertexArray(vao);
          gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
          gl.uniform2f(uView, w, h); gl.uniform3f(uXf, scale, tx, ty);
          gl.uniform1f(uW, Math.max(1.6, C.THREAD_MM * scale));
          gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, k);
        }
        return canvas;
      },
    };
  }
  return { create, C };
})();
