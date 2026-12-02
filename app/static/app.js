/* Digitizing Studio - review screen (Release 1).
   Jobs list -> order form -> pipeline run -> review: canvas, stitch player, dockers, export. */
'use strict';

const $ = (sel, el = document) => el.querySelector(sel);
function h(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') e.className = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, '');
    else e.setAttribute(k, v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    e.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return e;
}
async function api(url, opts) {
  const r = await fetch(url, opts);
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).error || msg; } catch (_) { /* not json */ }
    throw new Error(msg);
  }
  return r.json();
}
const fmtInt = n => (n == null ? '-' : Number(n).toLocaleString('en-US'));
const chipClass = s => ({ 'Processing': 'processing', 'Needs review': 'review', 'Approved': 'approved', 'Delivered': 'delivered', 'Failed': 'failed' }[s] || '');
function toast(msg) {
  const t = $('#toast');
  t.textContent = msg;
  t.classList.add('show');
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => t.classList.remove('show'), 2600);
}

const state = {
  meta: null, jobs: [], view: 'jobs',
  jobId: null, detail: null, st: null,
  realistic: true, tf: { scale: 6, ox: 0, oy: 0 },
  player: { n: 0, playing: false, speed: 40, acc: 0 },
  outlines: true, misses: true, selEl: null, onlyBelow: false,
  cv: null, pollTimer: null,
};

/* ------------------------------------------------------------------ data */

function prepareStitches(data) {
  // flatten every stitch into typed arrays, in sewing order
  let total = 0;
  for (const c of data.colours) for (const s of c.segments) total += s.length / 2 - 1;
  const x1 = new Float32Array(total), y1 = new Float32Array(total), x2 = new Float32Array(total), y2 = new Float32Array(total);
  const brk = new Uint8Array(total);
  const el = new Int32Array(total).fill(-1), stg = new Uint8Array(total).fill(2);   // element and step of every stitch
  const runs = [];
  let i = 0;
  data.colours.forEach((c, ci) => {
    const a = i;
    let len = 0;
    c.segments.forEach((s, si) => {
      const rle = c.tags ? c.tags[si] : null;   // [[first point, element, step], ...]
      let r = 0;
      for (let k = 0; k + 3 < s.length; k += 2) {
        x1[i] = s[k]; y1[i] = s[k + 1]; x2[i] = s[k + 2]; y2[i] = s[k + 3];
        brk[i] = k === 0 ? 1 : 0;
        if (rle) {                                 // a stitch belongs to the point it goes into
          const p = k / 2 + 1;
          while (r + 1 < rle.length && rle[r + 1][0] <= p) r++;
          el[i] = rle[r][1]; stg[i] = rle[r][2];
        }
        len += Math.hypot(x2[i] - x1[i], y2[i] - y1[i]);
        i++;
      }
    });
    runs.push({ ci, a, b: i, mm: len });
  });
  const elements = (data.elements || []).map(e => ({ ...e, a: -1, b: -1, steps: {} }));
  for (let j = 0; j < total; j++) {
    const e = elements[el[j]];
    if (!e) continue;
    if (stg[j] !== 3) { if (e.a < 0) e.a = j; e.b = j + 1; }
    if (stg[j] !== 3 && e.steps[stg[j]] === undefined) e.steps[stg[j]] = j;
  }
  elements.forEach(e => { if (e.a < 0) { e.a = 0; e.b = 0; } });
  const colours = data.colours.map(c => {
    const v = [1, 3, 5].map(k => parseInt(c.hex.slice(k, k + 2), 16));
    return { hex: c.hex, name: c.name,
      dark: `rgb(${v.map(x => Math.round(x * 0.70)).join(',')})`,
      light: `rgb(${v.map(x => Math.min(255, Math.round(x * 0.97 + 10))).join(',')})`,
      text: (0.299 * v[0] + 0.587 * v[1] + 0.114 * v[2]) > 150 ? '#201d19' : '#ffffff' };
  });
  const tv = new Float32Array(total * 8);           // the realistic renderer's stitches: a, b (mm), rgb 0..1, number
  for (const run of runs) {
    const v = [1, 3, 5].map(k => parseInt(colours[run.ci].hex.slice(k, k + 2), 16) / 255);
    for (let j = run.a; j < run.b; j++) tv.set([x1[j], y1[j], x2[j], y2[j], v[0], v[1], v[2], j], j * 8);
  }
  return { x1, y1, x2, y2, brk, el, stg, runs, colours, total, bounds: data.bounds, elements, tv };
}

/* the realistic view: every stitch as a raised, shaded thread (trueview.js); null without WebGL2 */
function threadView(S) {
  if (state.tv === undefined) state.tv = (window.TrueView && TrueView.create()) || null;
  const tv = state.tv;
  if (!tv || !tv.ok()) return null;
  if (state.tvFor !== S) { tv.setStitches(S.tv); state.tvFor = S; }
  return tv;
}

const STEP_NAMES = ['Outline run', 'Underlay', 'Top stitching', 'Travel'];
const KIND_TOP = { 'fill': 'Fill', 'ground fill': 'Fill', 'satin column': 'Satin', 'letter': 'Satin', 'keyline': 'Satin', 'small lettering': 'Lettering' };
function stepName(e, s) { return s === 2 ? (KIND_TOP[e.kind] || 'Top stitching') : STEP_NAMES[s]; }

/* the element being sewn at stitch n (or the one picked in the Elements list) */
function currentElement() {
  const S = state.st;
  if (!S || !S.elements.length) return null;
  const n = Math.floor(state.player.n);
  if (state.selEl != null && n === S.elements[state.selEl].b) return state.selEl;
  if (n <= 0 || n >= S.total) return state.selEl;
  for (let j = n - 1; j >= 0; j--) if (S.el[j] >= 0) return S.el[j];
  return null;
}

/* ------------------------------------------------------------------ canvas */

function fit() {
  const S = state.st, cv = state.cv;
  if (!S || !cv) return;
  const w = cv.clientWidth, hh = cv.clientHeight, [x0, y0, x1, y1] = S.bounds;
  const bw = Math.max(x1 - x0, 1), bh = Math.max(y1 - y0, 1);
  const scale = Math.max(0.5, Math.min((w - 90) / bw, (hh - 90) / bh));
  state.tf = { scale, ox: w / 2 - (x0 + bw / 2) * scale, oy: hh / 2 - (y0 + bh / 2) * scale };
}

function draw() {
  const cv = state.cv;
  if (!cv) return;
  const ctx = cv.getContext('2d'), dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth, hh = cv.clientHeight;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(hh * dpr)) {
    cv.width = Math.round(w * dpr); cv.height = Math.round(hh * dpr);
  }
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, cv.width, cv.height);
  const S = state.st;
  if (!S) return;
  const { scale, ox, oy } = state.tf, n = Math.floor(state.player.n);
  const tv = state.realistic ? threadView(S) : null;
  if (tv && cv.width <= tv.maxSize && cv.height <= tv.maxSize) {   // threads drawn on the graphics card
    ctx.drawImage(tv.render(cv.width, cv.height, dpr * scale, dpr * ox, dpr * oy, n), 0, 0);
  }
  ctx.setTransform(dpr * scale, 0, 0, dpr * scale, dpr * ox, dpr * oy);
  ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  if (!(tv && cv.width <= tv.maxSize && cv.height <= tv.maxSize)) for (const run of S.runs) {
    if (run.a >= n) break;
    const end = Math.min(run.b, n), col = S.colours[run.ci];
    const path = new Path2D();
    for (let i = run.a; i < end; i++) {
      if (i === run.a || S.brk[i]) path.moveTo(S.x1[i], S.y1[i]);
      path.lineTo(S.x2[i], S.y2[i]);
    }
    if (state.realistic) {
      ctx.strokeStyle = col.dark; ctx.lineWidth = 0.42; ctx.stroke(path);
      ctx.strokeStyle = col.light; ctx.lineWidth = 0.22; ctx.stroke(path);
    } else {
      ctx.strokeStyle = col.hex === '#ffffff' ? '#8a857a' : col.hex; ctx.lineWidth = 1.1 / scale; ctx.stroke(path);
    }
  }
  if (S.elements.length) {
    const ring = (pts, close) => { const p = new Path2D(); pts.forEach(([x, y], k) => (k ? p.lineTo(x, y) : p.moveTo(x, y))); if (close) p.closePath(); return p; };
    if (state.misses) {                              // where a finished element's stitched edge misses its outline
      const done = n >= S.total ? S.elements : S.elements.filter(e => e.b <= n);
      ctx.strokeStyle = 'rgba(214, 28, 78, 0.95)'; ctx.lineWidth = 2.4 / scale;
      for (const e of done) for (const m of e.misses || []) if (m.length > 1) ctx.stroke(ring(m, false));
    }
    const ce = state.outlines ? currentElement() : null;
    if (ce != null) {                                // the element being made: its exact outline first, as in a digitizer's player
      const e = S.elements[ce];
      for (const r of e.outline) {
        const p = ring(r, true);
        ctx.strokeStyle = 'rgba(255,255,255,0.85)'; ctx.lineWidth = 3.2 / scale; ctx.stroke(p);
        ctx.strokeStyle = '#151311'; ctx.lineWidth = 1.3 / scale; ctx.stroke(p);
      }
    }
  }
  if (n > 0 && n < S.total) {                       // needle position while stepping through
    const x = S.x2[n - 1], y = S.y2[n - 1], r = 5 / scale;
    ctx.strokeStyle = '#201d19'; ctx.lineWidth = 1.5 / scale;
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(x - 2 * r, y); ctx.lineTo(x + 2 * r, y); ctx.moveTo(x, y - 2 * r); ctx.lineTo(x, y + 2 * r); ctx.stroke();
  }
  const tag = $('#zoomTag');
  if (tag) tag.textContent = `${(scale / (96 / 25.4) * 100).toFixed(0)}%  ·  ${state.realistic ? 'realistic view' : 'stitch view'}`;
}

function bindCanvas(wrap, cv) {
  let drag = null;
  wrap.addEventListener('wheel', e => {
    e.preventDefault();
    const r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    const k = Math.exp(-e.deltaY * 0.0015), t = state.tf;
    const ns = Math.min(80, Math.max(0.5, t.scale * k));
    t.ox = mx - (mx - t.ox) * (ns / t.scale); t.oy = my - (my - t.oy) * (ns / t.scale); t.scale = ns;
    draw();
  }, { passive: false });
  wrap.addEventListener('pointerdown', e => { drag = { x: e.clientX, y: e.clientY }; wrap.classList.add('dragging'); wrap.setPointerCapture(e.pointerId); });
  wrap.addEventListener('pointermove', e => {
    if (!drag) return;
    state.tf.ox += e.clientX - drag.x; state.tf.oy += e.clientY - drag.y;
    drag = { x: e.clientX, y: e.clientY };
    draw();
  });
  const stop = () => { drag = null; wrap.classList.remove('dragging'); };
  wrap.addEventListener('pointerup', stop);
  wrap.addEventListener('pointercancel', stop);
  new ResizeObserver(() => { if (state.cv === cv) draw(); }).observe(wrap);
}

function zoomBy(k) {
  const cv = state.cv;
  if (!cv) return;
  const t = state.tf, mx = cv.clientWidth / 2, my = cv.clientHeight / 2;
  const ns = Math.min(80, Math.max(0.5, t.scale * k));
  t.ox = mx - (mx - t.ox) * (ns / t.scale); t.oy = my - (my - t.oy) * (ns / t.scale); t.scale = ns;
  draw();
}

/* ------------------------------------------------------------------ stitch player */

function currentRun() {
  const S = state.st, n = Math.floor(state.player.n);
  if (!S) return null;
  return S.runs.find(r => n > r.a && n <= r.b) || S.runs[0];
}
function setN(n) {
  const S = state.st;
  if (!S) return;
  state.player.n = Math.max(0, Math.min(S.total, n));
  draw();
  syncPlayer();
}
function syncPlayer() {
  const S = state.st;
  if (!S) return;
  const n = Math.floor(state.player.n), run = currentRun();
  const slider = $('#seek'), count = $('#count'), now = $('#nowColour'), play = $('#playBtn');
  if (slider) slider.value = n;
  if (count) count.textContent = `${fmtInt(n)} / ${fmtInt(S.total)}`;
  if (now && run) { now.replaceChildren(h('span', { class: 'swatch', style: `background:${S.colours[run.ci].hex}` }), `${S.runs.indexOf(run) + 1}. ${S.colours[run.ci].name}`); }
  if (play) play.textContent = state.player.playing ? 'Pause' : 'Play';
  document.querySelectorAll('.seq button').forEach((b, i) => b.classList.toggle('now', run && S.runs.indexOf(run) === i));
  syncProcess();
}

/* the caption on the canvas: which element is being made, and which of its steps */
function syncProcess() {
  const S = state.st, tag = $('#procTag');
  if (!tag) return;
  if (!S || !S.elements.length) { tag.hidden = true; return; }
  const ce = currentElement(), n = Math.floor(state.player.n);
  if (ce == null) {
    const acc = state.detail && state.detail.result && state.detail.result.sheet.outline_accuracy;
    tag.hidden = false;
    tag.replaceChildren(h('b', {}, `${S.elements.length} elements`),
      acc ? h('span', {}, `Outlines ${acc.accurate_pct}% within ${acc.tolerance_mm} mm · ${acc.elements_at_100} of ${acc.elements_judged} at 100%`) : null,
      h('span', { class: 'hint' }, 'Play, or step element by element, to watch each one outlined and then filled.'));
    return;
  }
  const e = S.elements[ce], j = Math.max(0, n - 1), now = n > 0 && n < S.total && S.el[j] === ce ? S.stg[j] : null;
  const steps = [0, 1, 2].filter(s => e.steps[s] !== undefined);
  tag.hidden = false;
  tag.replaceChildren(
    h('b', {}, h('span', { class: 'swatch', style: `background:${e.hex}` }), `Element ${e.id} of ${S.elements.length}`, h('span', { class: 'kind' }, `${e.name} ${e.kind}`)),
    h('div', { class: 'steps' }, steps.map((s, k) => h('span', { class: 'step' + (now === s ? ' now' : (now != null && steps.indexOf(now) > k) || n >= e.b ? ' done' : '') }, `${k + 1}. ${stepName(e, s)}`)),
      now === 3 ? h('span', { class: 'step now' }, 'Travel') : null),
    h('span', { class: 'acc' + (e.accuracy != null && e.accuracy < 100 ? ' low' : '') },
      e.accuracy == null ? 'No visible edge to check' : `Outline accuracy ${e.accuracy}% (${e.edge_mm} mm of edge)`));
}

function stepElement(dir) {
  const S = state.st;
  if (!S || !S.elements.length) return;
  const n = Math.floor(state.player.n);
  state.player.playing = false;
  if (dir > 0) {                                     // to the end of the next element not yet finished
    const from = n >= S.total ? 0 : n;               // from the finished design: start again at the first element
    const e = S.elements.find(x => x.b > from);
    state.selEl = e ? S.elements.indexOf(e) : null;
    setN(e ? e.b : S.total);
  } else {
    const done = S.elements.filter(x => x.b < n);
    const e = done.length ? done[done.length - 1] : null;
    state.selEl = e ? S.elements.indexOf(e) : null;
    setN(e ? e.b : 0);
  }
}
function stepStage() {                               // to the next change of step (outline run -> underlay -> top)
  const S = state.st;
  if (!S) return;
  let n = Math.floor(state.player.n);
  state.player.playing = false; state.selEl = null;
  if (n >= S.total) n = 0;
  const key = j => S.el[j] * 4 + S.stg[j];
  let j = n;
  while (j < S.total && S.stg[j] === 3) j++;          // travel to the next step is part of it
  if (j < S.total) { const k = key(j); while (j < S.total && key(j) === k) j++; }
  setN(j);
}
function pickElement(i) {
  const S = state.st;
  state.player.playing = false; state.selEl = i;
  setN(S.elements[i].b);
  document.querySelectorAll('.elist button').forEach(b => b.classList.toggle('now', Number(b.dataset.i) === i));
}
function tick() {
  const p = state.player, S = state.st;
  if (!p.playing || !S) return;
  p.acc += (800 / 60 / 60) * p.speed;                   // a machine at 800 stitches a minute, times the speed
  const step = Math.floor(p.acc);
  if (step > 0) {
    p.acc -= step;
    p.n = Math.min(S.total, p.n + step);
    draw(); syncPlayer();
    if (p.n >= S.total) { p.playing = false; syncPlayer(); return; }
  }
  requestAnimationFrame(tick);
}
function togglePlay() {
  const p = state.player, S = state.st;
  if (!S) return;
  if (!p.playing && p.n >= S.total) p.n = 0;
  p.playing = !p.playing; p.acc = 0; state.selEl = null;
  syncPlayer();
  if (p.playing) requestAnimationFrame(tick);
}
function stepColour(dir) {
  const S = state.st;
  if (!S) return;
  const n = Math.floor(state.player.n);
  state.player.playing = false; state.selEl = null;
  if (dir > 0) { const r = S.runs.find(x => x.b > n); setN(r ? r.b : S.total); }
  else { const rs = S.runs.filter(x => x.a < n); setN(rs.length ? rs[rs.length - 1].a : 0); }
}

/* ------------------------------------------------------------------ regions */

function renderToolboxes() {
  const job = state.view === 'job' && state.detail ? state.detail.job : null;
  const done = job && state.detail.result;
  const soon = (name, tag, tools) => h('details', { class: 'box' },
    h('summary', {}, name, h('span', { class: 'tag' }, tag)),
    h('div', { class: 'box-body' }, tools.map(t => h('button', { class: 'tool', disabled: true, type: 'button' }, h('span', { class: 'glyph' }), t))));
  $('#toolboxes').replaceChildren(
    h('details', { class: 'box ours', open: true },
      h('summary', {}, 'Pipeline'),
      h('div', { class: 'box-body' },
        h('button', { class: 'tool', type: 'button', onclick: () => openOrder() }, h('span', { class: 'glyph run' }), 'New order'),
        h('button', { class: 'tool', type: 'button', disabled: !job || job.status === 'Processing', onclick: () => openOrder(state.detail) }, h('span', { class: 'glyph run' }), 'Re-run this job'),
        h('button', { class: 'tool', type: 'button', disabled: !done, onclick: () => openViewer('match') }, h('span', { class: 'glyph' }), 'Match report'),
        h('button', { class: 'tool', type: 'button', disabled: !job, onclick: () => openViewer('artwork') }, h('span', { class: 'glyph' }), 'Client artwork'))),
    h('details', { class: 'box', open: true },
      h('summary', {}, 'Jobs'),
      h('div', { class: 'box-body' },
        h('button', { class: 'tool', type: 'button', onclick: () => { location.hash = '#/jobs'; } }, h('span', { class: 'glyph list' }), 'All jobs'))),
    soon('Digitize', 'Release 2', ['Open and closed shape', 'Blocks', 'Stitch angles', 'Holes']),
    soon('Edit objects', 'Release 2', ['Reshape', 'Object properties', 'Sequence', 'Stitch edit']),
    soon('Lettering', 'Release 3', ['Lettering', 'Monogramming']),
    soon('Appliqué', 'Release 3', ['Digitize appliqué', 'Convert to appliqué']),
    soon('Layouts', 'Release 3', ['Mirror-copy', 'Array', 'Circle layout']));
}

function renderContextbar() {
  const bar = $('#contextbar');
  if (state.view !== 'job' || !state.st) {
    bar.replaceChildren(h('label', {}, state.view === 'job' ? 'Waiting for the pipeline result' : 'Open a job, or start a new order'), h('span', { class: 'spacer' }),
      h('button', { class: 'btn primary', type: 'button', onclick: () => openOrder() }, 'New order'));
    return;
  }
  const job = state.detail.job;
  const viewBtn = (label, on, key) => h('button', { class: 'btn' + (state.realistic === on ? ' on' : ''), type: 'button', 'aria-pressed': state.realistic === on,
    onclick: () => { state.realistic = on; renderContextbar(); draw(); } }, label, key ? h('kbd', {}, key) : null);
  const toggle = (label, key, title) => h('button', { class: 'btn' + (state[key] ? ' on' : ''), type: 'button', 'aria-pressed': state[key], title,
    onclick: () => { state[key] = !state[key]; renderContextbar(); draw(); } }, label);
  bar.replaceChildren(
    h('div', { class: 'group' }, h('label', {}, 'View'), viewBtn('Realistic', true, 'T'), viewBtn('Stitches', false)),
    state.st.elements.length ? h('div', { class: 'group' }, h('label', {}, 'Process'),
      toggle('Outlines', 'outlines', 'Show the exact outline of the element being made'),
      toggle('Misses', 'misses', 'Mark in red where a finished element’s stitched edge is more than 0.3 mm from its outline')) : null,
    h('div', { class: 'group' }, h('label', {}, 'Zoom'),
      h('button', { class: 'btn', type: 'button', onclick: () => { fit(); draw(); } }, 'Fit'),
      h('button', { class: 'btn', type: 'button', title: 'Actual size on a 96 dpi screen', onclick: () => { const cv = state.cv, S = state.st, s = 96 / 25.4; const [x0, y0, x1, y1] = S.bounds; state.tf = { scale: s, ox: cv.clientWidth / 2 - (x0 + x1) / 2 * s, oy: cv.clientHeight / 2 - (y0 + y1) / 2 * s }; draw(); } }, '1:1'),
      h('button', { class: 'btn', type: 'button', 'aria-label': 'Zoom out', onclick: () => zoomBy(1 / 1.25) }, '−'),
      h('button', { class: 'btn', type: 'button', 'aria-label': 'Zoom in', onclick: () => zoomBy(1.25) }, '+')),
    h('div', { class: 'group' },
      h('button', { class: 'btn', type: 'button', onclick: () => openViewer('match') }, 'Match report'),
      h('button', { class: 'btn', type: 'button', onclick: () => openViewer('artwork') }, 'Artwork')),
    h('span', { class: 'spacer' }),
    h('div', { class: 'group' }, h('label', { for: 'statusSel' }, 'Status'),
      h('select', { class: 'btn', id: 'statusSel', onchange: e => setStatus(e.target.value) },
        ['Needs review', 'Approved', 'Delivered'].map(s => h('option', { value: s, selected: job.status === s }, s))),
      job.status === 'Needs review' ? h('button', { class: 'btn primary', type: 'button', onclick: () => setStatus('Approved') }, 'Approve') : null));
}

function renderTitle() {
  const el = $('#jobTitle');
  if (state.view !== 'job' || !state.detail) { el.replaceChildren(); return; }
  const j = state.detail.job;
  el.replaceChildren(...[h('strong', {}, j.name), j.client ? h('span', {}, j.client) : null, h('span', { class: 'chip ' + chipClass(j.status) }, j.status)].filter(Boolean));
}

function renderStage() {
  const stage = $('#stage');
  state.cv = null;
  if (state.view === 'jobs') {
    const rows = state.jobs.map(j => h('tr', { tabindex: 0, onclick: () => { location.hash = '#/job/' + j.id; }, onkeydown: e => { if (e.key === 'Enter') location.hash = '#/job/' + j.id; } },
      h('td', {}, h('div', { class: 'thumb', style: j.stitches ? `background-image:url(/api/jobs/${j.id}/file/thumb?v=${encodeURIComponent(j.updated || '')})` : '' })),
      h('td', {}, h('strong', {}, j.name)), h('td', {}, j.client || '-'),
      h('td', { class: 'num' }, j.width_mm ? `${j.width_mm} × ${j.height_mm} mm` : '-'),
      h('td', { class: 'num' }, fmtInt(j.stitches)), h('td', { class: 'num' }, j.colours ?? '-'), h('td', { class: 'num' }, j.trims ?? '-'),
      h('td', {}, h('span', { class: 'chip ' + chipClass(j.status) }, j.status)), h('td', { class: 'num' }, j.created)));
    stage.replaceChildren(h('div', { class: 'jobs' },
      h('div', { class: 'jobs-head' }, h('h1', {}, 'Jobs'), h('span', {}, `${state.jobs.length} ${state.jobs.length === 1 ? 'order' : 'orders'}`),
        h('button', { class: 'btn primary', type: 'button', onclick: () => openOrder() }, 'New order')),
      state.jobs.length
        ? h('table', { class: 'joblist' }, h('thead', {}, h('tr', {}, ['', 'Design', 'Client', 'Size', 'Stitches', 'Threads', 'Trims', 'Status', 'Created'].map(t => h('th', {}, t)))), h('tbody', {}, rows))
        : h('div', { class: 'empty' }, h('strong', {}, 'No orders yet'), h('span', {}, 'Upload a client logo and the pipeline turns it into a stitch file.'),
            h('button', { class: 'btn primary', type: 'button', onclick: () => openOrder() }, 'New order'))));
    return;
  }
  const d = state.detail;
  if (!d) { stage.replaceChildren(h('div', { class: 'overlay' }, h('div', { class: 'card' }, h('div', { class: 'spool' })))); return; }
  if (d.job.status === 'Processing') {
    stage.replaceChildren(h('div', { class: 'overlay' }, h('div', { class: 'card' }, h('div', { class: 'spool' }),
      h('h2', {}, 'Running the pipeline'), h('p', {}, 'Separating colours, building the vector and generating stitches. A logo usually takes under ten seconds.'))));
    return;
  }
  if (d.job.status === 'Failed' || !state.st) {
    stage.replaceChildren(h('div', { class: 'overlay' }, h('div', { class: 'card' },
      h('h2', {}, 'This job did not finish'), h('p', {}, d.job.error || 'No result is stored for this job.'),
      h('button', { class: 'btn primary', type: 'button', onclick: () => openOrder(d) }, 'Change the order and run again'))));
    return;
  }
  const cv = h('canvas', { 'aria-label': 'Design canvas' });
  const wrap = h('div', { class: 'canvas-wrap' }, cv, h('div', { class: 'ruler-tag', id: 'zoomTag' }), h('div', { class: 'proc-tag', id: 'procTag', hidden: true }));
  const S = state.st, proc = S.elements.length > 0;
  stage.replaceChildren(wrap, h('div', { class: 'player' },
    h('button', { class: 'btn', type: 'button', id: 'playBtn', onclick: togglePlay, style: 'min-width:64px;justify-content:center' }, 'Play'),
    proc ? h('button', { class: 'btn', type: 'button', title: 'Back to the end of the previous element', onclick: () => stepElement(-1) }, '◂ Element') : null,
    proc ? h('button', { class: 'btn', type: 'button', title: 'Make the next element: outline run, underlay, then top stitching', onclick: () => stepElement(1) }, 'Element ▸') : null,
    proc ? h('button', { class: 'btn', type: 'button', title: 'Next step of the element: outline run, underlay, top stitching', onclick: stepStage }, 'Step ▸') : null,
    h('button', { class: 'btn', type: 'button', title: 'Previous colour', onclick: () => stepColour(-1) }, '◂ Colour'),
    h('button', { class: 'btn', type: 'button', title: 'Next colour', onclick: () => stepColour(1) }, 'Colour ▸'),
    h('input', { type: 'range', id: 'seek', min: 0, max: S.total, step: 1, value: S.total, 'aria-label': 'Stitch position', oninput: e => { state.player.playing = false; state.selEl = null; setN(Number(e.target.value)); } }),
    h('span', { class: 'now', id: 'nowColour' }),
    h('span', { class: 'count', id: 'count' }),
    h('select', { class: 'btn', 'aria-label': 'Playback speed', onchange: e => { state.player.speed = Number(e.target.value); } },
      [[1, 'Machine speed'], [10, '10×'], [40, '40×'], [150, '150×']].map(([v, t]) => h('option', { value: v, selected: state.player.speed === v }, t)))));
  state.cv = cv;
  bindCanvas(wrap, cv);
  requestAnimationFrame(() => { fit(); draw(); syncPlayer(); });
}

function renderDockers() {
  const el = $('#dockers');
  const d = state.view === 'job' ? state.detail : null;
  if (!d || !d.result || !state.st) {
    el.replaceChildren(h('details', { class: 'box', open: true }, h('summary', {}, 'Design information'),
      h('div', { class: 'box-body' }, h('p', { class: 'hint' }, state.view === 'jobs' ? 'Open a job to see its size, stitches, colours and checks.' : 'Nothing to show until the pipeline finishes.'))));
    return;
  }
  const s = d.result.sheet, S = state.st, o = d.order;
  const threadM = S.runs.reduce((a, r) => a + r.mm, 0) / 1000;
  const fact = (k, v) => [h('dt', {}, k), h('dd', {}, v)];
  const formats = state.meta.formats, preset = new Set(['dst', d.result.format]);
  const failed = d.result.checks.filter(c => c.ok === false).length;
  el.replaceChildren(
    h('details', { class: 'box', open: true }, h('summary', {}, 'Design information'),
      h('div', { class: 'box-body' }, h('dl', { class: 'facts' },
        fact('Width', `${s.width_mm} mm`), fact('Height', `${s.height_mm} mm`),
        fact('Inches', `${(s.width_mm / 25.4).toFixed(2)} × ${(s.height_mm / 25.4).toFixed(2)}`),
        fact('Stitches', fmtInt(s.stitches)), fact('Threads', new Set(s.colours.map(c => c.hex)).size),
        fact('Colour changes', s.colour_changes), fact('Trims', s.trims),
        fact('Thread stitched', `${threadM.toFixed(1)} m`),
        fact('Fabric', s.fabric || '-'), fact('Placement', o.placement || '-'),
        fact('Machine', o.machine || '-'), fact('Machine format', d.result.format.toUpperCase()),
        fact('Pipeline time', `${d.result.seconds} s`)),
        (s.notes || []).map(n => h('p', { class: 'note info' }, n)))),
    h('details', { class: 'box', open: true }, h('summary', {}, 'Colour sequence'),
      h('div', { class: 'box-body' }, h('div', { class: 'seq' }, S.runs.map((r, i) =>
        h('button', { type: 'button', title: 'Show the design up to the end of this colour', onclick: () => { state.player.playing = false; setN(r.b); } },
          h('span', { class: 'n' }, i + 1), h('span', { class: 'swatch', style: `background:${S.colours[r.ci].hex}` }),
          h('span', {}, S.colours[r.ci].name), h('span', { class: 'st' }, fmtInt(r.b - r.a))))))),
    S.elements.length ? elementsBox(S, s) : null,
    h('details', { class: 'box ours', open: true }, h('summary', {}, 'Checks', h('span', { class: 'tag' }, failed ? `${failed} failed` : 'all passed')),
      h('div', { class: 'box-body' },
        d.result.checks.map(c => h('div', { class: 'check ' + (c.ok === true ? 'pass' : c.ok === false ? 'fail' : '') },
          h('span', { class: 'dot', title: c.ok === true ? 'Pass' : c.ok === false ? 'Fail' : 'Information' }), h('span', {}, h('b', {}, c.name + ': '), c.value), h('small', {}, 'Target: ' + c.target))),
        (s.warnings || []).map(w => h('p', { class: 'note' }, w)),
        h('p', { class: 'note info' }, 'Checks are a simulation. Only a stitch-out shows puckering, gaps or thread breaks.'),
        h('div', { class: 'row' }, h('button', { class: 'btn', type: 'button', onclick: () => openViewer('match') }, 'Open match report')))),
    h('details', { class: 'box', open: true }, h('summary', {}, 'Export'),
      h('div', { class: 'box-body' },
        h('div', { class: 'formats', id: 'formats' }, formats.map(f => h('label', { title: f.machines }, h('input', { type: 'checkbox', value: f.id, checked: preset.has(f.id) }), f.id))),
        h('div', { class: 'row' },
          h('button', { class: 'btn primary', type: 'button', onclick: exportZip }, 'Download files'),
          h('a', { class: 'btn', href: `/api/jobs/${d.job.id}/worksheet.pdf`, target: '_blank', rel: 'noopener' }, 'Worksheet PDF')),
        h('p', { class: 'hint' }, 'The download holds the chosen machine files, the worksheet, the preview and the vector master.'))));
}

function elementsBox(S, sheet) {
  const acc = sheet.outline_accuracy, below = S.elements.filter(e => e.accuracy != null && e.accuracy < 100).length;
  const list = h('div', { class: 'elist' });
  const fill = () => {
    const shown = S.elements.map((e, i) => [e, i]).filter(([e]) => !state.onlyBelow || (e.accuracy != null && e.accuracy < 100));
    list.replaceChildren(...shown.map(([e, i]) => h('button', { type: 'button', 'data-i': i, class: state.selEl === i ? 'now' : '',
      title: `Show element ${e.id}: its outline and how it was made`, onclick: () => pickElement(i) },
      h('span', { class: 'n' }, e.id), h('span', { class: 'swatch', style: `background:${e.hex}` }),
      h('span', {}, e.kind, h('small', {}, [0, 1, 2].filter(s => e.steps[s] !== undefined).map(s => stepName(e, s)).join(' → '))),
      h('span', { class: 'pct' + (e.accuracy != null && e.accuracy < 100 ? ' low' : '') }, e.accuracy == null ? '–' : `${e.accuracy}%`))));
    if (!shown.length) list.append(h('p', { class: 'hint' }, 'Every element’s outline is within the tolerance.'));
  };
  fill();
  return h('details', { class: 'box ours', open: true },
    h('summary', {}, 'Elements', h('span', { class: 'tag' }, `${S.elements.length} · ${below} under 100%`)),
    h('div', { class: 'box-body' },
      acc ? h('p', { class: 'note info' }, `Each element is outlined first, then filled. Its exact outline comes from the vector; `,
        h('b', {}, `${acc.accurate_pct}%`), ` of all outline length has the stitched edge within ${acc.tolerance_mm} mm (${acc.elements_at_100} of ${acc.elements_judged} elements at 100%). Red marks on the canvas show the rest.`) : null,
      h('label', { class: 'check-field' }, h('input', { type: 'checkbox', checked: state.onlyBelow, onchange: e => { state.onlyBelow = e.target.checked; fill(); } }), 'Only elements under 100%'),
      list));
}

function renderPalette() {
  const el = $('#palette'), S = state.view === 'job' ? state.st : null;
  if (!S) { el.replaceChildren(h('span', { class: 'label' }, 'Design palette')); return; }
  const seen = new Map();
  S.runs.forEach(r => { const c = S.colours[r.ci]; if (!seen.has(c.hex)) seen.set(c.hex, c); });
  el.replaceChildren(h('span', { class: 'label' }, 'Design palette'),
    ...[...seen.values()].map((c, i) => h('span', { class: 'slot' }, h('i', { style: `background:${c.hex};color:${c.text}` }, i + 1), c.name, h('span', { style: 'color:var(--faint);font:500 11px var(--mono)' }, c.hex))));
}

function renderStatus() {
  const el = $('#statusbar'), d = state.view === 'job' ? state.detail : null;
  if (!d || !d.result) { el.replaceChildren(h('span', {}, state.view === 'jobs' ? `${state.jobs.length} jobs` : 'No result yet'), h('span', { class: 'right' }, 'Release 1 · pipeline and review')); return; }
  const s = d.result.sheet;
  el.replaceChildren(
    h('span', {}, 'W ', h('b', {}, `${s.width_mm} mm`)), h('span', {}, 'H ', h('b', {}, `${s.height_mm} mm`)),
    h('span', {}, 'Stitches ', h('b', {}, fmtInt(s.stitches))), h('span', {}, 'Trims ', h('b', {}, s.trims)),
    h('span', {}, 'Fabric ', h('b', {}, s.fabric || '-')), h('span', {}, 'Format ', h('b', {}, d.result.format.toUpperCase())),
    h('span', { class: 'right' }, 'Edge match ', h('b', {}, `${s.edge_match.match_within_tolerance_pct}%`)));
}

function renderAll() { document.body.classList.toggle('view-jobs', state.view === 'jobs'); renderTitle(); renderToolboxes(); renderContextbar(); renderStage(); renderDockers(); renderPalette(); renderStatus(); }

/* ------------------------------------------------------------------ actions */

async function setStatus(status) {
  try {
    state.detail.job = await api(`/api/jobs/${state.jobId}/status`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status }) });
    renderTitle(); renderContextbar();
    toast(`Marked as ${status.toLowerCase()}`);
  } catch (e) { toast(e.message); }
}

function exportZip() {
  const picked = [...document.querySelectorAll('#formats input:checked')].map(i => i.value);
  if (!picked.length) { toast('Choose at least one format'); return; }
  const a = h('a', { href: `/api/jobs/${state.jobId}/export?formats=${picked.join(',')}`, download: '' });
  document.body.append(a); a.click(); a.remove();
  toast(`Preparing ${picked.length} ${picked.length === 1 ? 'format' : 'formats'}`);
}

function openViewer(kind) {
  const dlg = $('#viewerDialog'), id = state.jobId;
  const tabs = [['match', 'Match report', 'Vector artwork, simulated stitch-out, and where they differ. Orange is within 0.3 mm; magenta is beyond.'],
    ['preview', 'Preview', 'Realistic rendering of the stitch file.'], ['vector', 'Vector master', 'The clean vector the stitches are generated from.'],
    ['artwork', 'Client artwork', 'The file uploaded with the order.']];
  const show = k => {
    const t = tabs.find(x => x[0] === k);
    dlg.replaceChildren(
      h('header', {}, h('h2', {}, t[1]), h('div', { class: 'tabs' }, tabs.map(x => h('button', { class: 'btn' + (x[0] === k ? ' on' : ''), type: 'button', onclick: () => show(x[0]) }, x[1]))),
        h('button', { class: 'btn ghost', type: 'button', onclick: () => dlg.close() }, 'Close')),
      h('div', { class: 'body' }, h('img', { src: `/api/jobs/${id}/file/${k}?t=${Date.now()}`, alt: t[1] })),
      h('p', {}, t[2]));
  };
  show(kind);
  if (!dlg.open) dlg.showModal();
}

function openOrder(detail) {
  const dlg = $('#orderDialog'), m = state.meta, rerun = !!detail;
  const o = rerun ? detail.order : {}, j = rerun ? detail.job : {};
  const err = h('div', { class: 'form-error', hidden: true });
  const fabricSel = h('select', { name: 'fabric' }, h('option', { value: '' }, 'Set from placement'), m.fabrics.map(f => h('option', { value: f, selected: o.fabric === f }, f)));
  const form = h('form', { novalidate: true },
    rerun ? null : h('label', { class: 'field wide' }, h('span', {}, 'Artwork'), h('input', { type: 'file', name: 'artwork', accept: '.png,.jpg,.jpeg,.webp,.bmp,.svg', required: true }),
      h('small', {}, 'PNG, JPG, WEBP, BMP or SVG. A sharp image at least 1,000 pixels wide traces best.')),
    h('div', { class: 'grid2' },
      h('label', { class: 'field' }, h('span', {}, 'Design name'), h('input', { name: 'name', value: j.name || '', placeholder: 'Taken from the file name', maxlength: 80 })),
      h('label', { class: 'field' }, h('span', {}, 'Client'), h('input', { name: 'client', value: j.client || '', maxlength: 80 })),
      h('label', { class: 'field' }, h('span', {}, 'Width (mm)'), h('input', { name: 'width_mm', type: 'number', min: 5, max: 400, step: 0.1, value: o.width_mm || '' })),
      h('label', { class: 'field' }, h('span', {}, 'Height (mm)'), h('input', { name: 'height_mm', type: 'number', min: 5, max: 400, step: 0.1, value: o.height_mm || '' }),
        h('small', {}, 'Give one and the other follows the artwork. With both, the design fits inside.')),
      h('label', { class: 'field' }, h('span', {}, 'Machine model'), h('input', { name: 'machine', value: o.machine || '', list: 'machineList', placeholder: 'e.g. Brother PE800' }),
        h('datalist', { id: 'machineList' }, m.machines.map(x => h('option', { value: x }))), h('small', {}, 'Picks the machine file format. Unknown brands get DST.')),
      h('label', { class: 'field' }, h('span', {}, 'Client’s machine software'), h('input', { name: 'software', value: o.software || '' })),
      h('label', { class: 'field' }, h('span', {}, 'Placement'), h('select', { name: 'placement' }, h('option', { value: '' }, 'Not given'), m.placements.map(p => h('option', { value: p, selected: o.placement === p }, p)))),
      h('label', { class: 'field' }, h('span', {}, 'Fabric'), fabricSel),
      h('label', { class: 'field wide' }, h('span', {}, 'Thread colours'), h('input', { name: 'thread_colours', value: (o.thread_colours || []).join(', '), placeholder: '#cc0000, #ffffff, #000000' }),
        h('small', {}, 'Optional. Hex values; the artwork is snapped to these colours. Leave empty to take them from the artwork.')),
      h('label', { class: 'field wide' }, h('span', {}, 'Tiny text to re-set (usually leave empty)'), h('input', { name: 'text', value: o.text || '' }),
        h('small', {}, 'Only for lettering under about 5 mm tall that is too small to stitch from the artwork. Normal lettering is stitched as drawn and needs nothing here.'))),
    h('fieldset', {}, h('legend', {}, 'House settings'),
      h('div', { class: 'grid2' },
        h('label', { class: 'field check-field' }, h('input', { type: 'checkbox', name: 'base_fill', checked: o.base_fill !== false }), h('span', {}, 'Base layer under a dominant colour')),
        h('label', { class: 'field' }, h('span', {}, 'Extra satin width per side (mm)'), h('input', { name: 'bold', type: 'number', min: 0, max: 1, step: 0.05, value: o.bold || 0 })))),
    err,
    h('div', { class: 'form-actions' },
      h('button', { class: 'btn', type: 'button', onclick: () => dlg.close() }, 'Cancel'),
      h('button', { class: 'btn primary', type: 'submit' }, rerun ? 'Run again' : 'Run the pipeline')));
  form.addEventListener('submit', async e => {
    e.preventDefault();
    const fd = new FormData(form);
    if (!fd.has('base_fill')) fd.set('base_fill', 'off');
    const btn = form.querySelector('[type=submit]');
    btn.disabled = true; err.hidden = true;
    try {
      const job = await api(rerun ? `/api/jobs/${j.id}/rerun` : '/api/jobs', { method: 'POST', body: fd });
      dlg.close();
      if (location.hash === '#/job/' + job.id) route(); else location.hash = '#/job/' + job.id;
    } catch (ex) { err.textContent = ex.message; err.hidden = false; btn.disabled = false; }
  });
  dlg.replaceChildren(h('header', {}, h('h2', {}, rerun ? 'Re-run this job' : 'New order'), h('button', { class: 'btn ghost', type: 'button', onclick: () => dlg.close() }, 'Close')), form);
  dlg.showModal();
}

/* ------------------------------------------------------------------ routing */

async function showJobs() {
  clearTimeout(state.pollTimer);
  state.view = 'jobs'; state.jobId = null; state.detail = null; state.st = null; state.player.playing = false;
  try { state.jobs = await api('/api/jobs'); } catch (e) { toast(e.message); }
  renderAll();
  if (state.jobs.some(j => j.status === 'Processing')) state.pollTimer = setTimeout(() => { if (state.view === 'jobs') showJobs(); }, 1500);
}

async function openJob(id) {
  clearTimeout(state.pollTimer);
  state.view = 'job'; state.jobId = id; state.player.playing = false; state.selEl = null;
  if (!state.detail || state.detail.job.id !== id) { state.detail = null; state.st = null; renderAll(); }
  let d;
  try { d = await api('/api/jobs/' + id); } catch (e) { toast('That job could not be opened: ' + e.message); location.hash = '#/jobs'; return; }
  if (state.jobId !== id) return;
  state.detail = d; state.st = null;
  if (d.job.status === 'Processing') {
    renderAll();
    state.pollTimer = setTimeout(() => { if (state.jobId === id) openJob(id); }, 1000);
    return;
  }
  if (d.result) {
    try { state.st = prepareStitches(await api(`/api/jobs/${id}/stitches`)); state.player.n = state.st.total; } catch (e) { toast(e.message); }
  }
  if (state.jobId === id) renderAll();
}

function route() {
  const m = location.hash.match(/^#\/job\/(\w+)/);
  return m ? openJob(m[1]) : showJobs();
}

document.addEventListener('click', e => {
  const act = e.target.closest('[data-act]');
  if (!act) return;
  if (act.dataset.act === 'jobs') location.hash = '#/jobs';
  if (act.dataset.act === 'new-order') openOrder();
});
document.addEventListener('keydown', e => {
  if (e.target.closest('input, select, textarea, dialog')) return;
  if (state.view !== 'job' || !state.st) return;
  if (e.key === 't' || e.key === 'T') { state.realistic = !state.realistic; renderContextbar(); draw(); }
  if (e.key === ' ') { e.preventDefault(); togglePlay(); }
  if (e.key === ']') stepElement(1);
  if (e.key === '[') stepElement(-1);
  if (e.key === 'o' || e.key === 'O') { state.outlines = !state.outlines; renderContextbar(); draw(); }
});
window.addEventListener('hashchange', route);

(async function init() {
  try { state.meta = await api('/api/meta'); } catch (e) { toast('The server did not answer: ' + e.message); return; }
  route();
})();
