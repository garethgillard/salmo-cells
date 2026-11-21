// The dataset explorer: cells on an embedding or the tissue (WebGL, regl-scatterplot), coloured by a label set, a
// condition, a QC value, a gene, two genes or a gene set; split into panels by a condition; with a violin of the
// colouring gene per label. A second view beside the first shows another layout of the same cells, linked: a
// selection or a hovered cell in one shows in the other. On the tissue, each section's image lies under its cells
// (a 2-D canvas under the WebGL one, moved with the camera), and the cells' outlines are drawn once they are large
// enough to see. Per-cell data come straight from the release's cells.zarr (zarr.js); the server answers only gene
// look-ups (config.api). The view's state is kept in the URL, so a view can be shared by its link.
//
// Colour rules (palette.py): identity uses at most three categorical colours at once on a scatter, so a label set with
// more categories draws every cell neutral, names the labels on the plot, and colours up to three chosen labels;
// magnitude uses the one-hue ramp, with cells not expressing the gene in neutral, drawn underneath. Over a tissue
// image the neutral cells are not drawn, so the tissue shows (their outlines appear when zoomed in). A dataset opens
// with its three largest cell types picked out, so the first view shows how the legend works.
import { createScatterplot } from "./vendor/regl-scatterplot-1.16.0.min.js";
import { openStore } from "./zarr.js";

const cfg = JSON.parse(document.getElementById("explorer-config").textContent);
const P = cfg.palette;
const $ = (id) => document.getElementById(id);
const el = {
  views: $("x-views"), tip: $("x-tip"), status: $("x-status"),
  layouts: $("x-layouts"), secs: $("x-sections"), image: $("x-image"), colour: $("x-colour"), split: $("x-split"),
  size: $("x-size"), legend: $("x-legend"), selection: $("x-selection"), violin: $("x-violin"), share: $("x-share"),
  png: $("x-png"),
  gene: $("x-gene"), geneList: $("x-gene-list"), gene2: $("x-gene2"), gene2List: $("x-gene2-list"),
  set: $("x-set"), setGo: $("x-set-go"), setMsg: $("x-set-msg"), groupBy: $("x-group"),
};
const columns = Object.fromEntries(cfg.columns.map((c) => [c.name, c]));
const N = cfg.n_obs;
const spatial = cfg.spatial || {}; // section -> {um: micrometres per coordinate unit, image}
const sections = Object.keys(spatial);
const hasImages = sections.some((s) => spatial[s].image);
const OUTLINE_PX = 7; // outlines are drawn, instead of points, once a 10 µm cell is this many pixels across
const UNNAMED = /unassigned|doublet|unknown|low quality|not annotated/i; // labels that are not a cell type

const state = {
  emb: cfg.initial.embedding || cfg.embeddings[0]?.name,
  emb2: cfg.initial.beside || "",
  only: sections.includes(cfg.initial.section) ? cfg.initial.section : "",
  image: cfg.initial.image ?? 0.6,
  colour: cfg.initial.colour || "",
  split: cfg.initial.split || "",
  highlight: [...(cfg.initial.highlight || [])], // null from the server: none asked for, so the default ones
  defaultHl: null,
  gene: cfg.initial.gene, gene2: cfg.initial.gene2, set: null,
  groupBy: cfg.primary,
  selected: [], hover: -1,
  sizeAuto: true, // the points' size follows the number of cells in view until the slider is moved
};
if (!cfg.embeddings.some((e) => e.name === state.emb2)) state.emb2 = "";
if (!state.colour) state.colour = state.gene ? (state.gene2 ? "pair" : "gene") : (cfg.primary || cfg.columns[0]?.name);

let store, drawn = null, lastMouse = [0, 0];
const obs = {}, coords = {}, numeric = {}, geneValues = new Map();

// The views: the main one and the one beside it, each with its own layout, camera and canvases
const views = [...el.views.querySelectorAll(".sc-view")].map((root, k) => ({
  k, root, under: root.querySelector(".sc-under"), canvas: root.querySelector(".sc-gl"),
  labels: root.querySelector(".sc-labels"), scatter: null, layout: null, spatialIndex: null, anchors: { key: "", list: [] },
}));
const embOf = (v) => (v.k === 0 ? state.emb : state.emb2);
const shown = () => views.filter((v) => embOf(v));

// Helpers ------------------------------------------------------------------------------------------------------------
const nm = (f) => f.display || f.label;
const units = cfg.dataset.units || "cells";
const fmt = (x, d = 2) => (x == null || Number.isNaN(x) ? "–" : Number(x).toFixed(d));
const pct = (x) => `${(100 * x).toFixed(x < 0.1 ? 1 : 0)}%`;
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
function status(msg, isError = false) {
  el.status.textContent = msg || "";
  el.status.hidden = !msg;
  el.status.classList.toggle("sc-error", isError);
}
function quantile(arr, q) {
  if (!arr.length) return 0;
  const s = Float32Array.from(arr).sort();
  return s[Math.min(s.length - 1, Math.floor(q * (s.length - 1)))];
}
function rampColour(t) { // t in [0, 1] on the documented steps
  const r = P.ramp, x = Math.max(0, Math.min(1, t)) * (r.length - 1), i = Math.min(Math.floor(x), r.length - 2);
  const a = hex(r[i]), b = hex(r[i + 1]), f = x - i;
  return "#" + [0, 1, 2].map((k) => Math.round(a[k] + (b[k] - a[k]) * f).toString(16).padStart(2, "0")).join("");
}
function hex(h) { return [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)); }
const rgba = (h, a) => `rgba(${hex(h).join(",")},${a})`;
const RAMP64 = Array.from({ length: 64 }, (_, i) => (i === 0 ? P.neutral : rampColour((i - 1) / 62)));

// Data ---------------------------------------------------------------------------------------------------------------
const loading = {};
function loadColumn(name) { // one fetch per column, however many ask for it at once
  loading[name] ||= (async () => {
    const c = columns[name];
    if (c?.from) { // an atlas column: the label set's labels mapped to atlas terms (or their lineages)
      const src = await loadColumn(c.from);
      const to = src.categories.map((lab) => c.categories.indexOf(c.map[lab] ?? ""));
      obs[name] = { categories: c.categories, codes: Int32Array.from(src.codes, (k) => (k >= 0 ? to[k] : -1)) };
    } else obs[name] = await store.obsColumn(name);
    return obs[name];
  })();
  return loading[name];
}
async function loadNumeric(name) {
  if (!numeric[name]) numeric[name] = Float32Array.from((await store.obsColumn(name)).values, Number);
  return numeric[name];
}
async function loadCoords(name) {
  if (!coords[name]) {
    const e = cfg.embeddings.find((x) => x.name === name);
    coords[name] = Float32Array.from(await store.read(e.path));
  }
  return coords[name];
}
async function loadGene(f) {
  if (!geneValues.has(f.web_index)) geneValues.set(f.web_index, await store.column("X", f.web_index));
  return geneValues.get(f.web_index);
}

// Layout: positions in [-1, 1] for the embedding, split into a grid of panels ------------------------------------------
const layoutKey = (name) => `${name}|${cfg.embeddings.find((x) => x.name === name)?.facet || state.split || ""}|${state.only}`;

async function computeLayout(name, v) {
  const e = cfg.embeddings.find((x) => x.name === name);
  const raw = await loadCoords(e.name);
  const facetName = e.facet || state.split || "";
  const fcol = facetName ? await loadColumn(facetName) : null;
  const only = state.only ? await loadColumn("section") : null;
  const onlyCode = only ? only.categories.indexOf(state.only) : -1;
  const names = fcol ? fcol.categories : [""];
  const flip = e.flip_y ? -1 : 1;
  const unit = names.map((n) => (e.scale && e.scale[n]) || 1); // µm per unit: every section at the same scale
  // the cells to show, and the panels that have any
  const show = new Uint8Array(N), used = new Uint8Array(names.length);
  for (let i = 0; i < N; i++) {
    const k = fcol ? fcol.codes[i] : 0;
    if (k < 0 || (onlyCode >= 0 && only.codes[i] !== onlyCode)) continue;
    if (!Number.isFinite(raw[2 * i]) || !Number.isFinite(raw[2 * i + 1])) continue;
    show[i] = 1;
    used[k] = 1;
  }
  const facets = names.map((_, k) => k).filter((k) => used[k]);
  if (!facets.length) facets.push(0);
  const slot = new Int16Array(names.length).fill(-1);
  facets.forEach((k, q) => { slot[k] = q; });
  const nf = facets.length;
  // bounds: per panel for tissue sections (each its own image), shared for embeddings (same place, same cell type)
  const bounds = Array.from({ length: nf }, () => [Infinity, Infinity, -Infinity, -Infinity]);
  for (let i = 0; i < N; i++) {
    if (!show[i]) continue;
    const k = fcol ? fcol.codes[i] : 0, s = unit[k];
    const x = s * raw[2 * i], y = flip * s * raw[2 * i + 1];
    const b = bounds[e.facet ? slot[k] : 0];
    if (x < b[0]) b[0] = x; if (y < b[1]) b[1] = y; if (x > b[2]) b[2] = x; if (y > b[3]) b[3] = y;
  }
  if (!e.facet) for (let q = 1; q < nf; q++) bounds[q] = bounds[0];
  for (const b of bounds) if (!(b[2] >= b[0])) b.splice(0, 4, -1, -1, 1, 1);
  const cellW = Math.max(...bounds.map((b) => b[2] - b[0])) || 1, cellH = Math.max(...bounds.map((b) => b[3] - b[1])) || 1;
  const gap = 0.08 * Math.max(cellW, cellH);
  // the grid of panels that draws them largest in this view (wide on a desktop, tall on a phone)
  const rect = v.root.getBoundingClientRect(), vw = rect.width || 4, vh = rect.height || 3;
  let ncol = 1, best = 0;
  for (let c = 1; c <= nf; c++) {
    const r = Math.ceil(nf / c), zoom = Math.min(vw / (c * cellW + (c - 1) * gap), vh / (r * cellH + (r - 1) * gap));
    if (zoom > best * 1.02) { best = zoom; ncol = c; }
  }
  const nrow = Math.ceil(nf / ncol);
  const W = ncol * cellW + (ncol - 1) * gap, H = nrow * cellH + (nrow - 1) * gap;
  const panels = facets.map((k, q) => {
    const b = bounds[q], c = q % ncol, r = Math.floor(q / ncol), s = unit[k];
    const ox = c * (cellW + gap) + (cellW - (b[2] - b[0])) / 2, oy = r * (cellH + gap) + (cellH - (b[3] - b[1])) / 2;
    return {
      name: fcol ? names[k] : "",
      x: (2 * c * (cellW + gap)) / W - 1, y: 1 - (2 * r * (cellH + gap)) / H, // the panel's top left, for its name
      // layout position = t.s * coordinate + t.t, on each axis
      t: { sx: (2 * s) / W, tx: (2 * (ox - b[0])) / W - 1, sy: (2 * flip * s) / H, ty: (2 * (H - oy - b[3])) / H - 1 },
      // the panel's cells (left, bottom, right, top), and the margin its image may fill around them
      box: [(2 * ox) / W - 1, (2 * (H - oy - (b[3] - b[1]))) / H - 1, (2 * (ox + b[2] - b[0])) / W - 1, (2 * (H - oy)) / H - 1],
      pad: [(0.8 * gap) / W, (0.8 * gap) / H],
      um: e.scale ? s : null,
    };
  });
  const x = new Float32Array(N).fill(99), y = new Float32Array(N).fill(99), panel = new Int16Array(N).fill(-1);
  for (let i = 0; i < N; i++) {
    if (!show[i]) continue;
    const q = slot[fcol ? fcol.codes[i] : 0], t = panels[q].t;
    x[i] = t.sx * raw[2 * i] + t.tx;
    y[i] = t.sy * raw[2 * i + 1] + t.ty;
    panel[i] = q;
  }
  let shownCells = 0;
  for (let i = 0; i < N; i++) shownCells += show[i];
  return { x, y, panel, panels, aspect: W / H, key: layoutKey(name), spatial: e.name === "spatial", viewAspect: vw / vh, shownCells };
}

// Colouring: z (categories) or w (continuous) per cell, the colours, the draw order, the legend ----------------------
async function colouring() {
  const c = state.colour;
  if (c === "gene" && state.gene) {
    const v = await loadGene(state.gene);
    return continuous(v, nm(state.gene), { zeroNeutral: true, unit: "log-normalised" });
  }
  if (c === "pair" && state.gene && state.gene2) return pair(await loadGene(state.gene), await loadGene(state.gene2));
  if (c === "set" && state.set) return continuous(state.set.values, `gene set (${state.set.features.length} genes)`, { zeroNeutral: true, unit: "mean log-normalised" });
  if (cfg.numeric.some((m) => m.name === c)) return continuous(await loadNumeric(c), cfg.numeric.find((m) => m.name === c).title, {});
  const col = columns[c] ? c : cfg.primary;
  return categorical(col, await loadColumn(col));
}

function defaultHighlight(col) { // the three largest cell types of the primary label set
  const counts = new Int32Array(col.categories.length);
  for (let i = 0; i < N; i++) if (col.codes[i] >= 0) counts[col.codes[i]]++;
  if (col.categories.length <= P.scatter_max) return [];
  return col.categories.map((c, j) => [c, counts[j]]).filter(([c]) => !UNNAMED.test(c))
    .sort((a, b) => b[1] - a[1]).slice(0, P.scatter_max).map(([c]) => c);
}

function categorical(name, col) {
  const k = col.categories.length;
  const counts = new Int32Array(k);
  for (let i = 0; i < N; i++) if (col.codes[i] >= 0) counts[col.codes[i]]++;
  const meta = columns[name] || {};
  const z = new Float32Array(N);
  let colours, mode, highlighted = [];
  if (meta.ordinal && P.ordinal[k]) {
    mode = "ordinal";
    colours = [...P.ordinal[k], P.neutral];
    for (let i = 0; i < N; i++) z[i] = col.codes[i] >= 0 ? col.codes[i] : k;
  } else if (k <= P.scatter_max) {
    mode = "few";
    colours = [...P.categorical.slice(0, k), P.neutral];
    for (let i = 0; i < N; i++) z[i] = col.codes[i] >= 0 ? col.codes[i] : k;
  } else {
    mode = "highlight";
    highlighted = state.highlight.filter((h) => col.categories.includes(h)).slice(-P.scatter_max);
    const slot = new Int8Array(k);
    highlighted.forEach((h, j) => { slot[col.categories.indexOf(h)] = j + 1; });
    colours = [P.neutral, ...P.categorical.slice(0, P.scatter_max)];
    for (let i = 0; i < N; i++) z[i] = col.codes[i] >= 0 ? slot[col.codes[i]] : 0;
  }
  const order = mode === "highlight" && highlighted.length ? orderBy(z) : null;
  return { kind: "categorical", mode, name, col, counts, z, colours, order, highlighted };
}

function continuous(v, title, { zeroNeutral = false, unit = "" }) {
  const nz = [];
  for (let i = 0; i < N; i++) if (v[i] > 0) nz.push(v[i]);
  const vmax = Math.max(quantile(nz, 0.99), 1e-6);
  const w = new Float32Array(N);
  const step = 1 / 63;
  for (let i = 0; i < N; i++) {
    if (zeroNeutral && !(v[i] > 0)) { w[i] = 0; continue; }
    w[i] = Math.min(1, step + (Math.min(v[i], vmax) / vmax) * (1 - step));
  }
  return { kind: "continuous", title, unit, v, w, vmax, colours: zeroNeutral ? RAMP64 : RAMP64.slice(1),
           zeroNeutral, expressing: nz.length, order: orderBy(w) };
}

function pair(a, b) {
  const z = new Float32Array(N);
  const counts = [0, 0, 0, 0];
  for (let i = 0; i < N; i++) {
    const k = (a[i] > 0 ? 1 : 0) + (b[i] > 0 ? 2 : 0); // 0 neither, 1 A only, 2 B only, 3 both
    z[i] = k;
    counts[k]++;
  }
  return { kind: "pair", z, counts, colours: [P.neutral, ...P.categorical.slice(0, 3)], order: orderBy(z) };
}

const sizeFor = (n) => (n < 5000 ? 5 : n < 20000 ? 4 : n < 45000 ? 3.5 : n < 80000 ? 3 : n < 150000 ? 2.5 : 2); // points' size, by how many

function orderBy(vals) { // indices, lowest first, so high values are drawn on top
  const idx = Array.from({ length: N }, (_, i) => i);
  idx.sort((i, j) => vals[i] - vals[j]);
  return idx;
}

// Each cell's index into drawn.colours (for the outlines, drawn on the 2-D canvas)
function colourIndex() {
  if (!drawn.idx) {
    const n = drawn.colours.length;
    drawn.idx = drawn.kind === "continuous" ? Uint8Array.from(drawn.w, (w) => Math.round(w * (n - 1))) : Uint8Array.from(drawn.z);
  }
  return drawn.idx;
}

// A view's points: over a tissue image the neutral ones are not drawn, so the tissue shows (they still answer the
// mouse); where the cells' outlines are drawn, no point is. Opacity goes by the colour's value: one entry per colour.
const overImage = (v) => Boolean(v.layout?.spatial && hasImages && state.image > 0);
function pointStyle(v) {
  const by = drawn.kind === "continuous" ? "valueB" : "valueA";
  const opacity = v.outlined ? drawn.colours.map(() => 0) : drawn.colours.map((c) => (overImage(v) && c === P.neutral ? 0 : 1));
  return { pointColor: drawn.colours, opacityBy: by, opacity };
}

// Drawing ------------------------------------------------------------------------------------------------------------
function initScatter(v) {
  v.scatter = createScatterplot({
    canvas: v.canvas, width: "auto", height: "auto", backgroundColor: P.surface,
    pointSize: Number(el.size.value), pointColorHover: P.ink, pointColorActive: P.ink, lassoColor: P.ink2,
    opacityInactiveMax: 1, deselectOnDblClick: true, deselectOnEscape: true, lassoMinDelay: 10,
  });
  const others = () => shown().filter((o) => o !== v && o.scatter);
  v.scatter.subscribe("pointOver", (i) => {
    showTip(i);
    state.hover = i;
    for (const o of others()) o.scatter.hover(i, { showReticleOnce: true, preventEvent: true });
    redrawUnder();
  });
  v.scatter.subscribe("pointOut", () => {
    el.tip.hidden = true;
    state.hover = -1;
    for (const o of others()) o.scatter.hover(-1, { preventEvent: true });
    redrawUnder();
  });
  v.scatter.subscribe("select", ({ points }) => {
    state.selected = points;
    for (const o of others()) o.scatter.select(points, { preventEvent: true });
    showSelection(points);
    redrawUnder();
  });
  v.scatter.subscribe("deselect", () => {
    state.selected = [];
    for (const o of others()) o.scatter.deselect({ preventEvent: true });
    showSelection([]);
    redrawUnder();
  });
  v.scatter.subscribe("view", ({ view }) => { placeLabels(v, view); redrawUnder(); });
  v.canvas.addEventListener("mousemove", (ev) => {
    const r = el.views.getBoundingClientRect();
    lastMouse = [ev.clientX - r.left, ev.clientY - r.top];
  });
  new ResizeObserver(() => {
    const r = v.root.getBoundingClientRect(), L = v.layout;
    if (L && L.panels.length > 1 && r.height && Math.abs(Math.log(r.width / r.height / L.viewAspect)) > 0.35) {
      v.layout = null; // the view changed shape: another grid of panels may fit it better
      render();
      return;
    }
    placeLabels(v);
    redrawUnder();
  }).observe(v.root);
}

// One redraw at a time: a change made while drawing redraws once more, with the newest state, when it ends
let busy = null, again = false;
async function render() {
  if (busy) { again = true; return busy; }
  busy = (async () => { do { again = false; await draw(); } while (again); })();
  try { await busy; } finally { busy = null; }
}

async function draw() {
  status("Drawing…");
  try {
    views[1].root.hidden = !state.emb2;
    el.views.classList.toggle("sc-two", Boolean(state.emb2));
    drawn = await colouring();
    for (const v of shown()) await drawView(v);
    legend();
    violin();
    syncImageControl();
    saveUrl();
    status("");
  } catch (err) {
    console.error(err);
    status(`Could not draw: ${err.message}`, true);
  }
}

async function drawView(v) {
  let moved = false;
  if (!v.layout || v.layout.key !== layoutKey(embOf(v))) {
    v.layout = await computeLayout(embOf(v), v);
    v.spatialIndex = null;
    moved = true;
  }
  if (!v.scatter) initScatter(v);
  const isCat = drawn.kind !== "continuous", L = v.layout;
  if (moved && v.k === 0 && state.sizeAuto) el.size.value = sizeFor(L.shownCells); // one section's cells can be larger
  const pts = { x: L.x, y: L.y, z: isCat ? drawn.z : new Float32Array(N), w: isCat ? new Float32Array(N) : drawn.w };
  v.scatter.set({ aspectRatio: L.aspect, colorBy: isCat ? "valueA" : "valueB", ...pointStyle(v),
                  pointSize: Number(el.size.value) });
  await v.scatter.draw(pts, { zDataType: "categorical", wDataType: "continuous", spatialIndex: v.spatialIndex || undefined });
  v.spatialIndex = v.scatter.get("spatialIndex");
  v.scatter.set({ pointOrder: drawn.order || null });
  if (moved) {
    v.scatter.set({ width: "auto", height: "auto" }); // the canvas's size now, should the library not have it yet
    await v.scatter.zoomToArea({ x: -1.04, y: -1.04, width: 2.08, height: 2.08 });
  }
  if (state.selected.length) v.scatter.select(state.selected, { preventEvent: true });
  placeLabels(v);
  redrawUnder();
}

// Screen position (CSS pixels) of a point in a view's layout coordinates (model: x * aspect; projection: / view aspect)
function toScreen(v, x, y, view, rect) {
  const r = rect || v.canvas.getBoundingClientRect();
  const m = view || v.scatter.get("cameraView");
  const mx = x * v.layout.aspect, my = y;
  const cx = m[0] * mx + m[4] * my + m[12], cy = m[1] * mx + m[5] * my + m[13];
  return [((cx / (r.width / r.height)) + 1) / 2 * r.width, (1 - cy) / 2 * r.height];
}

// A panel's coordinates (full-resolution pixels for a section) to the screen: screen = o + s * coordinate, per axis
function panelScreen(v, p, view, rect) {
  const [x0, y0] = toScreen(v, p.t.tx, p.t.ty, view, rect);
  const [x1, y1] = toScreen(v, p.t.tx + p.t.sx, p.t.ty + p.t.sy, view, rect);
  return { ox: x0, oy: y0, sx: x1 - x0, sy: y1 - y0 };
}

function placeLabels(v, view) {
  if (!v.layout || !drawn || !v.scatter) return;
  const out = [];
  for (const p of v.layout.panels) {
    if (!p.name) continue;
    const [sx, sy] = toScreen(v, p.x, p.y, view);
    out.push(`<div class="sc-facet" style="left:${sx}px;top:${sy - 18}px">${esc(p.name)}</div>`);
  }
  // the labels' names: the coloured label set's, or, when a gene or number colours the cells, the primary label set's
  // (so the clusters stay named; a picked label, from the URL's hl, in bold)
  const prim = cfg.primary && obs[cfg.primary];
  const src = drawn.kind === "categorical" ? drawn
    : prim ? { col: prim, mode: "names", name: cfg.primary, highlighted: state.highlight.filter((h) => prim.categories.includes(h)) } : null;
  if (src && !v.layout.spatial) { // not on the tissue: a cell type is spread over it, so its middle says nothing
    for (const a of labelAnchors(v, src)) {
      const [sx, sy] = toScreen(v, a.x, a.y, view);
      out.push(`<div class="sc-label${a.hl ? " sc-label-hl" : ""}" style="left:${sx}px;top:${sy}px">${esc(a.name)}</div>`);
    }
  }
  const bar = scaleBar(v, view);
  if (bar) out.push(`<div class="sc-scale" style="width:${bar.px.toFixed(1)}px"><span>${bar.label}</span></div>`);
  v.labels.innerHTML = out.join("");
}

function scaleBar(v, view) { // a round length that is 60 to 150 pixels long at this zoom
  const p = v.layout.panels[0];
  if (!v.layout.spatial || !p?.um) return null;
  const pxPerUm = Math.abs(panelScreen(v, p, view).sx) / p.um;
  const um = [5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000].find((x) => x * pxPerUm >= 60);
  return um ? { px: um * pxPerUm, label: um >= 1000 ? `${um / 1000} mm` : `${um} µm` } : null;
}

function labelAnchors(v, src) {
  // the median position of each label's cells, per panel when split
  const { col, mode, highlighted, name } = src, L = v.layout;
  const key = `${L.key}|${name}|${mode}|${highlighted.join(",")}`;
  if (v.anchors.key === key) return v.anchors.list;
  const k = col.categories.length, np = L.panels.length;
  // every label is named in one panel or two; in more, only the picked ones (the names would crowd the cells)
  const named = (mode === "highlight" || mode === "names") && np > 2 ? new Set(highlighted.map((h) => col.categories.indexOf(h))) : null;
  const xs = Array.from({ length: k * np }, () => []), ys = Array.from({ length: k * np }, () => []);
  for (let i = 0; i < N; i++) {
    const c = col.codes[i], p = L.panel[i];
    if (c < 0 || p < 0 || (named && !named.has(c))) continue;
    xs[c * np + p].push(L.x[i]);
    ys[c * np + p].push(L.y[i]);
  }
  const list = [];
  const minCells = Math.max(5, N / 2000);
  for (let c = 0; c < k; c++) {
    for (let p = 0; p < np; p++) {
      const g = c * np + p;
      if (xs[g].length < minCells) continue;
      list.push({ name: col.categories[c], x: quantile(xs[g], 0.5), y: quantile(ys[g], 0.5), hl: highlighted.includes(col.categories[c]) });
    }
  }
  v.anchors = { key, list: list.slice(0, 80) };
  return v.anchors.list;
}

// The tissue under the cells: each section's image, then the cells' outlines when zoomed in --------------------------
const images = {}, outlines = {};
let underQueued = false;
function redrawUnder() {
  if (underQueued) return;
  underQueued = true;
  requestAnimationFrame(() => { underQueued = false; for (const v of shown()) drawUnder(v); });
}

function sectionImage(name) { // the sharpest image of a section loaded so far; the first call starts loading both
  const s = spatial[name]?.image;
  if (!s) return null;
  if (!images[name]) {
    const e = (images[name] = { small: null, large: null });
    const load = (url, slot) => {
      const im = new Image();
      im.src = url;
      im.decode().then(() => { e[slot] = im; redrawUnder(); }).catch((err) => console.error(url, err));
    };
    if (s.small) load(s.small, "small");
    load(s.url, "large");
  }
  return images[name].large || images[name].small;
}

function sectionOutlines(name) { // {first, offsets, xy} once loaded; the first call starts loading them
  const path = `uns/outlines/${name}`;
  if (!outlines[name]) {
    const o = (outlines[name] = {});
    if (store.has(`${path}/xy`)) {
      Promise.all([store.read(`${path}/offsets`), store.read(`${path}/xy`)])
        .then(([offsets, xy]) => { Object.assign(o, { offsets, xy, first: store.attrs(path).first }); redrawUnder(); })
        .catch((err) => console.error(err));
    }
  }
  return outlines[name].offsets ? outlines[name] : null;
}

function drawUnder(v) {
  const c = v.under, rect = c.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
  const w = Math.round(rect.width * dpr), h = Math.round(rect.height * dpr);
  if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
  const ctx = c.getContext("2d");
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const L = v.layout;
  if (!L?.spatial || !drawn || !v.scatter) { setOutlined(v, false); return; }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const view = v.scatter.get("cameraView");
  let outlined = false;
  for (const p of L.panels) {
    const s = spatial[p.name];
    if (!s) continue;
    const [x0, y0] = toScreen(v, p.box[0] - p.pad[0], p.box[3] + p.pad[1], view, rect);
    const [x1, y1] = toScreen(v, p.box[2] + p.pad[0], p.box[1] - p.pad[1], view, rect);
    if (x1 < 0 || y1 < 0 || x0 > rect.width || y0 > rect.height) continue;
    const A = panelScreen(v, p, view, rect);
    ctx.save();
    ctx.beginPath();
    ctx.rect(x0, y0, x1 - x0, y1 - y0);
    ctx.clip();
    const im = state.image > 0 ? sectionImage(p.name) : null;
    if (im) {
      ctx.globalAlpha = state.image;
      ctx.drawImage(im, A.ox + A.sx * s.image.x, A.oy + A.sy * s.image.y, A.sx * s.image.width, A.sy * s.image.height);
      ctx.globalAlpha = 1;
    }
    if (p.um && Math.abs(A.sx) * (10 / p.um) >= OUTLINE_PX) outlined = drawOutlines(ctx, v, p, A, rect) || outlined;
    ctx.restore();
  }
  setOutlined(v, outlined);
}

// Where the outlines are drawn they show the cells, so the points hide (they still answer hovering and selecting)
function setOutlined(v, on) {
  if (v.outlined === on || !v.scatter) return;
  v.outlined = on;
  v.scatter.set(pointStyle(v));
}

function drawOutlines(ctx, v, p, A, rect) { // true once drawn (the outlines are loaded)
  const o = sectionOutlines(p.name);
  if (!o) return false;
  const { offsets, xy, first } = o, L = v.layout, n = offsets.length - 1;
  const idx = colourIndex(), cols = drawn.colours, m = 40;
  const paths = new Map(), sel = new Path2D(), selected = state.selected.length ? new Set(state.selected) : null;
  let hover = null;
  const trace = (path, a, b) => {
    path.moveTo(A.ox + A.sx * xy[2 * a], A.oy + A.sy * xy[2 * a + 1]);
    for (let j = a + 1; j < b; j++) path.lineTo(A.ox + A.sx * xy[2 * j], A.oy + A.sy * xy[2 * j + 1]);
    path.closePath();
  };
  for (let j = 0; j < n; j++) {
    const i = first + j, a = offsets[j], b = offsets[j + 1];
    if (b - a < 3 || L.panel[i] < 0) continue;
    const X = A.ox + A.sx * xy[2 * a], Y = A.oy + A.sy * xy[2 * a + 1];
    if (X < -m || Y < -m || X > rect.width + m || Y > rect.height + m) continue;
    if (!paths.has(idx[i])) paths.set(idx[i], new Path2D());
    trace(paths.get(idx[i]), a, b);
    if (selected?.has(i)) trace(sel, a, b);
    if (i === state.hover) trace((hover = new Path2D()), a, b);
  }
  ctx.lineWidth = 1;
  ctx.lineJoin = "round";
  // neutral cells first, then the coloured ones in colour order (the highest values last, on top)
  for (const k of [...paths.keys()].sort((a, b) => (cols[b] === P.neutral) - (cols[a] === P.neutral) || a - b)) {
    const path = paths.get(k);
    if (cols[k] === P.neutral) { // neutral cells: outline only, so the tissue shows
      ctx.strokeStyle = rgba(P.neutral, 0.9);
      ctx.stroke(path);
    } else {
      ctx.fillStyle = rgba(cols[k], 0.55);
      ctx.fill(path);
      ctx.strokeStyle = cols[k];
      ctx.stroke(path);
    }
  }
  ctx.strokeStyle = P.ink;
  ctx.lineWidth = 1.5;
  ctx.stroke(sel);
  if (hover) { ctx.lineWidth = 2.5; ctx.stroke(hover); }
  return true;
}

// Legend, tooltip, selection -----------------------------------------------------------------------------------------
function legend() {
  const d = drawn;
  let html = "";
  if (d.kind === "categorical") {
    const title = columns[d.name]?.title || d.name;
    if (d.mode === "highlight") {
      html += `<p class="sc-legend-h"><strong>${esc(title)}</strong> <span class="sc-muted">click to colour, up to ${P.scatter_max}</span>
        ${d.highlighted.length ? `<a href="#" data-clear>clear</a>` : ""}</p>`;
      // the picked ones first, in their colours: in a long list they may be out of sight
      if (d.highlighted.length) html += `<p class="sc-picked">${d.highlighted.map((h, j) => `<button type="button" class="sc-picked-item"
        data-cat="${esc(h)}" title="Stop colouring ${esc(h)}"><span class="sc-swatch" style="background:${P.categorical[j]}"></span>${esc(h)}<span aria-hidden="true">×</span></button>`).join("")}</p>`;
    } else html += `<p class="sc-legend-h"><strong>${esc(title)}</strong></p>`;
    html += `<ul class="sc-legend-list">`;
    d.col.categories.forEach((cat, j) => {
      let colour = P.neutral, on = false;
      if (d.mode === "highlight") { const h = d.highlighted.indexOf(cat); if (h >= 0) { colour = P.categorical[h]; on = true; } }
      else colour = d.colours[j];
      html += `<li><button type="button" class="sc-legend-item${on ? " on" : ""}" data-cat="${esc(cat)}" ${d.mode === "highlight" ? "" : "disabled"}>
        <span class="sc-swatch" style="background:${colour}"></span>${esc(cat)} <span class="sc-muted">${d.counts[j].toLocaleString()}</span></button></li>`;
    });
    html += `</ul>`;
    if (d.mode === "highlight" && d.highlighted.length && columns[d.name]?.kind === "label" && !columns[d.name]?.from)
      html += `<div class="sc-mk" data-for="${esc(d.highlighted[d.highlighted.length - 1])}"></div>`;
  } else if (d.kind === "continuous") {
    const stops = P.ramp.map((c, i) => `${c} ${(100 * i) / (P.ramp.length - 1)}%`).join(",");
    html += `<p class="sc-small mb-1"><strong>${esc(d.title)}</strong>${d.unit ? ` <span class="sc-muted">${esc(d.unit)}</span>` : ""}</p>
      <div class="sc-bar" style="background:linear-gradient(90deg,${stops})"></div>
      <div class="sc-bar-ticks sc-small"><span>0</span><span>${fmt(d.vmax)} (99th percentile)</span></div>`;
    if (d.zeroNeutral) html += `<p class="sc-small mt-1"><span class="sc-swatch" style="background:${P.neutral}"></span>not detected ·
      ${pct(d.expressing / N)} of ${N.toLocaleString()} ${esc(units)} express it</p>`;
  } else if (d.kind === "pair") {
    const names = ["neither", `${nm(state.gene)} only`, `${nm(state.gene2)} only`, "both"];
    html += `<p class="sc-small mb-1"><strong>Detected in each ${esc(cfg.dataset.unit || "cell")}</strong></p><ul class="sc-legend-list">`;
    names.forEach((nm, j) => { html += `<li><span class="sc-legend-item"><span class="sc-swatch" style="background:${d.colours[j]}"></span>${esc(nm)}
      <span class="sc-muted">${d.counts[j].toLocaleString()} (${pct(d.counts[j] / N)})</span></span></li>`; });
    html += `</ul>`;
  }
  el.legend.innerHTML = html;
  const mk = el.legend.querySelector(".sc-mk");
  if (mk) labelMarkers(mk, d.name, mk.dataset.for);
}

// The last picked label's best markers, as buttons that colour the cells by them
const markerCache = new Map();
async function labelMarkers(box, labelSet, label) {
  const key = `${labelSet}|${label}`;
  if (!markerCache.has(key)) {
    const q = new URLSearchParams({ labels: labelSet, label });
    markerCache.set(key, fetch(`${cfg.api_markers}?${q}`).then((r) => r.json()).then((j) => j.features).catch(() => []));
  }
  const feats = await markerCache.get(key);
  if (!box.isConnected || !feats.length) return;
  box.innerHTML = `<p class="sc-small mb-1">Markers of <strong>${esc(label)}</strong>: colour by</p>` +
    feats.map((f, i) => `<button type="button" class="sc-chip-btn" data-mk="${i}" title="Colour the ${esc(units)} by ${esc(nm(f))}">${esc(nm(f))}</button>`).join("");
  box.onclick = (ev) => {
    const b = ev.target.closest("[data-mk]");
    if (!b) return;
    state.gene = feats[Number(b.dataset.mk)];
    state.colour = state.gene2 ? "pair" : "gene";
    el.gene.value = nm(state.gene);
    syncControls();
    render();
  };
}

el.legend.addEventListener("click", (ev) => {
  const b = ev.target.closest("[data-cat]");
  if (ev.target.closest("[data-clear]")) { ev.preventDefault(); state.highlight = []; render(); return; }
  if (!b || b.disabled) return;
  const cat = b.dataset.cat;
  const i = state.highlight.indexOf(cat);
  if (i >= 0) state.highlight.splice(i, 1);
  else { state.highlight.push(cat); if (state.highlight.length > P.scatter_max) state.highlight.shift(); }
  render();
});

function cellSummary(i) {
  const rows = [];
  for (const c of cfg.columns) {
    const o = obs[c.name];
    if (o && o.codes[i] >= 0) rows.push([c.title, o.categories[o.codes[i]]]);
  }
  if (drawn.kind === "continuous") rows.push([drawn.title, fmt(drawn.v[i])]);
  if (drawn.kind === "pair") {
    rows.push([nm(state.gene), fmt(geneValues.get(state.gene.web_index)[i])]);
    rows.push([nm(state.gene2), fmt(geneValues.get(state.gene2.web_index)[i])]);
  }
  return rows;
}

function showTip(i) {
  el.tip.innerHTML = cellSummary(i).map(([k, v]) => `<div><span class="sc-muted">${esc(k)}</span> ${esc(v)}</div>`).join("");
  el.tip.style.left = `${lastMouse[0] + 14}px`;
  el.tip.style.top = `${lastMouse[1] + 14}px`;
  el.tip.hidden = false;
}

function showSelection(points) {
  if (!points || !points.length) { el.selection.innerHTML = ""; return; }
  const by = obs[state.groupBy] || obs[cfg.primary];
  let html = `<p class="sc-small mb-1"><strong>${points.length.toLocaleString()} selected</strong> · <a href="#" data-deselect>clear</a></p>`;
  if (by) {
    const counts = new Map();
    for (const i of points) { const c = by.codes[i]; if (c >= 0) counts.set(c, (counts.get(c) || 0) + 1); }
    const top = [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8);
    html += `<table class="sc-small sc-mini"><tbody>${top.map(([c, n]) => `<tr><td>${esc(by.categories[c])}</td><td>${n.toLocaleString()}</td><td class="sc-muted">${pct(n / points.length)}</td></tr>`).join("")}</tbody></table>`;
  }
  if (drawn.kind === "continuous") {
    let s = 0, e = 0;
    for (const i of points) { s += drawn.v[i]; if (drawn.v[i] > 0) e++; }
    html += `<p class="sc-small mb-0">${esc(drawn.title)}: mean ${fmt(s / points.length)}, ${pct(e / points.length)} expressing</p>`;
  }
  el.selection.innerHTML = html;
}
el.selection.addEventListener("click", (ev) => {
  if (!ev.target.closest("[data-deselect]")) return;
  ev.preventDefault();
  for (const v of shown()) v.scatter?.deselect({ preventEvent: true });
  state.selected = [];
  showSelection([]);
  redrawUnder();
});

// Violin of the colouring values per label ---------------------------------------------------------------------------
function violin() {
  const field = el.groupBy.closest(".sc-field");
  if (drawn.kind !== "continuous" || !drawn.zeroNeutral) { el.violin.innerHTML = ""; field.hidden = true; return; }
  field.hidden = false;
  const by = obs[state.groupBy];
  if (!by) return;
  let vmax = 0;
  for (let i = 0; i < N; i++) if (drawn.v[i] > vmax) vmax = drawn.v[i];
  vmax = vmax || 1;
  const k = by.categories.length, bins = 48;
  const hist = Array.from({ length: k }, () => new Float32Array(bins));
  const n = new Int32Array(k), e = new Int32Array(k), sum = new Float64Array(k);
  for (let i = 0; i < N; i++) {
    const c = by.codes[i];
    if (c < 0) continue;
    n[c]++;
    const v = drawn.v[i];
    sum[c] += v;
    if (v > 0) { e[c]++; hist[c][Math.min(bins - 1, Math.floor((v / vmax) * bins))]++; }
  }
  const kern = [0.06, 0.24, 0.4, 0.24, 0.06];
  const rowH = 20, labelW = Math.min(240, 16 + 6.6 * Math.max(...by.categories.map((s) => s.length))), plotW = 360, rightW = 120;
  const rows = by.categories.map((cat, c) => ({ cat, c })).filter((r) => n[r.c] > 0);
  const H = rows.length * rowH + 34, W = labelW + plotW + rightW;
  let body = "";
  for (let t = 0; t <= 4; t++) {
    const x = labelW + (t / 4) * plotW;
    body += `<line x1="${x}" x2="${x}" y1="0" y2="${rows.length * rowH}" stroke="${P.grid}"/>
      <text x="${x}" y="${rows.length * rowH + 14}" fill="${P.muted}" font-size="11" text-anchor="middle">${fmt((t / 4) * vmax, 1)}</text>`;
  }
  body += `<text x="${labelW + plotW / 2}" y="${rows.length * rowH + 30}" fill="${P.ink2}" text-anchor="middle">${esc(drawn.title)} in expressing cells</text>`;
  body += `<text x="${labelW + plotW + 8}" y="-6" fill="${P.muted}" font-size="11">expressing · mean</text>`;
  rows.forEach((r, j) => {
    const y0 = j * rowH, mid = y0 + rowH / 2;
    const h = hist[r.c];
    const sm = Float32Array.from(h, (_, b) => kern.reduce((s, kv, o) => s + kv * (h[b + o - 2] || 0), 0));
    const peak = Math.max(...sm) || 1;
    const half = (rowH / 2 - 2) * Math.sqrt(e[r.c] / n[r.c] || 0);
    let top = "", bot = "";
    for (let b = 0; b < bins; b++) {
      const x = labelW + ((b + 0.5) / bins) * plotW, d = (sm[b] / peak) * half;
      top += `${b ? "L" : "M"}${x.toFixed(1)},${(mid - d).toFixed(1)}`;
      bot = `L${x.toFixed(1)},${(mid + d).toFixed(1)}` + bot;
    }
    const tip = `${r.cat}: ${n[r.c].toLocaleString()} ${units}, ${pct(e[r.c] / n[r.c])} express it, mean ${fmt(sum[r.c] / n[r.c])}`;
    body += `<g><title>${esc(tip)}</title><rect x="0" y="${y0}" width="${W}" height="${rowH}" fill="transparent"/>
      <text x="8" y="${mid + 4}" fill="${P.ink2}">${esc(r.cat)}</text>
      ${e[r.c] ? `<path d="${top}${bot}Z" fill="${P.categorical[0]}" fill-opacity="0.12" stroke="${P.categorical[0]}" stroke-width="1.5" stroke-linejoin="round"/>` : ""}
      <text x="${labelW + plotW + 8}" y="${mid + 4}" fill="${P.ink2}" font-size="11">${pct(e[r.c] / n[r.c])} · ${fmt(sum[r.c] / n[r.c])}</text></g>`;
  });
  el.violin.innerHTML = `<svg class="chart" width="${W}" height="${H + 20}" viewBox="0 -20 ${W} ${H + 20}" font-family="system-ui, sans-serif" font-size="12"
    role="img" aria-label="${esc(drawn.title)} by ${esc(columns[state.groupBy]?.title || "")}">${body}</svg>`;
}

// Gene look-up -------------------------------------------------------------------------------------------------------
function suggest(input, list, onPick) {
  let timer = null, items = [];
  input.addEventListener("input", () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (!q) { list.innerHTML = ""; return; }
    timer = setTimeout(async () => {
      const res = await fetch(`${cfg.api}?q=${encodeURIComponent(q)}`);
      items = (await res.json()).features;
      list.innerHTML = items.length ? items.map((f, i) => `<li role="option" data-i="${i}">${esc(nm(f))}
        <span class="sc-muted">${f.n_cells_detected.toLocaleString()} ${esc(units)}</span></li>`).join("")
        : `<li class="sc-muted">not in this dataset</li>`;
    }, 180);
  });
  list.addEventListener("click", (ev) => {
    const li = ev.target.closest("[data-i]");
    if (!li) return;
    const f = items[Number(li.dataset.i)];
    input.value = nm(f);
    list.innerHTML = "";
    onPick(f);
  });
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && items.length) { ev.preventDefault(); list.querySelector("[data-i]")?.click(); }
    if (ev.key === "Escape") list.innerHTML = "";
  });
}

suggest(el.gene, el.geneList, (f) => { state.gene = f; state.colour = state.gene2 ? "pair" : "gene"; syncControls(); render(); });
suggest(el.gene2, el.gene2List, (f) => { state.gene2 = f; if (state.gene) state.colour = "pair"; syncControls(); render(); });
for (const [input, slot] of [[el.gene, "gene"], [el.gene2, "gene2"]]) {
  input.addEventListener("change", () => {
    if (input.value.trim()) return;
    state[slot] = null;
    if (state.colour === "pair" || (slot === "gene" && state.colour === "gene")) state.colour = state.gene ? "gene" : cfg.primary;
    syncControls();
    render();
  });
}

el.setGo.addEventListener("click", async () => {
  const text = el.set.value.trim();
  if (!text) return;
  el.setMsg.textContent = "Looking up…";
  const res = await (await fetch(`${cfg.api}?genes=${encodeURIComponent(text)}`)).json();
  if (!res.features.length) { el.setMsg.textContent = "None of these genes is in this dataset."; return; }
  const cols = await Promise.all(res.features.map(loadGene));
  const values = new Float32Array(N);
  for (const v of cols) for (let i = 0; i < N; i++) values[i] += v[i] / cols.length;
  state.set = { features: res.features, values };
  state.colour = "set";
  el.setMsg.textContent = `${res.features.length} genes scored (mean of their log-normalised values)` +
    (res.missing.length ? `; not found: ${res.missing.join(", ")}` : "");
  syncControls();
  render();
});

// Controls and URL ---------------------------------------------------------------------------------------------------
function options(select, items, value) {
  select.innerHTML = items.map(([v, t]) => `<option value="${esc(v)}" ${v === value ? "selected" : ""}>${esc(t)}</option>`).join("");
}

function syncControls() {
  // the layouts as buttons (when there is more than one), with "side by side" for two of them, linked
  const embs = cfg.embeddings;
  el.layouts.hidden = embs.length < 2;
  el.layouts.innerHTML = embs.map((e) => `<button type="button" class="${e.name === state.emb ? "on" : ""}" data-emb="${esc(e.name)}"
    title="${esc(e.title)}">${cfg.icons[e.name === "spatial" ? "tissue" : "explore"]}${esc(e.short)}</button>`).join("") +
    `<button type="button" class="sc-seg-side${state.emb2 ? " on" : ""}" data-beside aria-pressed="${Boolean(state.emb2)}"
      title="Two layouts side by side: a cell picked in one shows in the other">${cfg.icons.split}Side by side</button>`;
  // the sections as pictures: one of them, or all
  el.secs.hidden = sections.length < 2;
  el.secs.innerHTML = `<button type="button" class="${state.only ? "" : "on"}" data-sec="">All</button>` + sections.map((s) =>
    `<button type="button" class="${state.only === s ? "on" : ""}" data-sec="${esc(s)}" title="Only ${esc(s)}">${
      spatial[s].image?.small ? `<img src="${esc(spatial[s].image.small)}" alt="">` : ""}${esc(s)}</button>`).join("");
  const colourItems = cfg.columns.map((c) => [c.name, c.title]).concat(cfg.numeric.map((m) => [m.name, m.title]));
  if (state.gene) colourItems.push(["gene", `gene: ${nm(state.gene)}`]);
  if (state.gene && state.gene2) colourItems.push(["pair", `both genes: ${nm(state.gene)}, ${nm(state.gene2)}`]);
  if (state.set) colourItems.push(["set", "gene set score"]);
  options(el.colour, colourItems, state.colour);
  const e = cfg.embeddings.find((x) => x.name === state.emb);
  const splitItems = [["", "no split"]].concat(cfg.columns.filter((c) => c.kind !== "label").map((c) => [c.name, c.title]));
  options(el.split, splitItems, state.split);
  el.split.closest(".sc-field").hidden = Boolean(e?.facet) || splitItems.length < 2; // a layout drawn section by section
  options(el.groupBy, cfg.columns.filter((c) => c.kind === "label" || c.kind === "condition").map((c) => [c.name, c.title]), state.groupBy);
  el.image.value = Math.round(100 * state.image);
  if (state.gene && !el.gene.value) el.gene.value = nm(state.gene);
  if (state.gene2 && !el.gene2.value) el.gene2.value = nm(state.gene2);
}

function syncImageControl() { // the image slider shows while a view shows the tissue
  el.image.closest(".sc-field").hidden = !(hasImages && shown().some((v) => v.layout?.spatial));
}

// The view as a PNG: the tissue, the cells and the names on the plot, as they are on screen
function viewImage() {
  const vs = shown().filter((v) => v.scatter);
  if (!vs.length) return null;
  const dpr = window.devicePixelRatio || 1, gap = 8 * dpr;
  const rects = vs.map((v) => v.root.getBoundingClientRect());
  const out = document.createElement("canvas"), strip = 30 * dpr; // under the views: what the colours mean
  out.width = Math.round(rects.reduce((w, r) => w + r.width * dpr, 0) + gap * (vs.length - 1));
  const viewsH = Math.round(Math.max(...rects.map((r) => r.height * dpr)));
  out.height = viewsH + strip;
  const ctx = out.getContext("2d");
  ctx.fillStyle = P.surface;
  ctx.fillRect(0, 0, out.width, out.height);
  let x0 = 0;
  for (const [k, v] of vs.entries()) {
    const r = rects[k], w = Math.round(r.width * dpr), h = Math.round(r.height * dpr);
    ctx.drawImage(v.under, x0, 0, w, h);
    if (!v.outlined) { // where the outlines are drawn the points are hidden
      const im = v.scatter.export(), tmp = document.createElement("canvas");
      tmp.width = im.width; tmp.height = im.height;
      tmp.getContext("2d").putImageData(im, 0, 0);
      ctx.drawImage(tmp, x0, 0, w, h);
    }
    ctx.textBaseline = "middle";
    for (const d of v.labels.children) { // the names, the panels' titles and the scale bar
      const b = d.getBoundingClientRect(), cs = getComputedStyle(d);
      const tx = x0 + (b.left - r.left) * dpr, ty = (b.top - r.top + b.height / 2) * dpr;
      if (d.classList.contains("sc-scale")) {
        ctx.strokeStyle = P.ink; ctx.lineWidth = 2 * dpr;
        ctx.strokeRect(tx, (b.top - r.top) * dpr, b.width * dpr, b.height * dpr);
        ctx.fillStyle = P.ink; ctx.font = `${11 * dpr}px system-ui, sans-serif`;
        ctx.fillText(d.textContent, tx, (b.top - r.top - 8) * dpr);
        continue;
      }
      ctx.font = `${cs.fontWeight} ${parseFloat(cs.fontSize) * dpr}px system-ui, sans-serif`;
      ctx.lineWidth = 3 * dpr; ctx.strokeStyle = P.surface; ctx.lineJoin = "round";
      ctx.strokeText(d.textContent, tx, ty);
      ctx.fillStyle = cs.color;
      ctx.fillText(d.textContent, tx, ty);
    }
    x0 += w + gap;
  }
  // the legend's line
  const d = drawn, y = viewsH + strip / 2;
  let x = 10 * dpr;
  ctx.textBaseline = "middle";
  ctx.font = `${12 * dpr}px system-ui, sans-serif`;
  const text = (t, colour = P.ink) => { ctx.fillStyle = colour; ctx.fillText(t, x, y); x += ctx.measureText(t).width + 8 * dpr; };
  if (d.kind === "continuous") {
    text(d.title);
    const g = ctx.createLinearGradient(x, 0, x + 120 * dpr, 0);
    P.ramp.forEach((c, i) => g.addColorStop(i / (P.ramp.length - 1), c));
    text("0", P.muted);
    ctx.fillStyle = g; ctx.fillRect(x, y - 4 * dpr, 120 * dpr, 8 * dpr); x += 128 * dpr;
    text(`${fmt(d.vmax)} ${d.unit || ""}`, P.muted);
  } else {
    const items = d.kind === "pair" ? [1, 2, 3].map((k) => [d.colours[k], [`${nm(state.gene)} only`, `${nm(state.gene2)} only`, "both"][k - 1]])
      : d.mode === "highlight" ? d.highlighted.map((h, j) => [P.categorical[j], h]) : d.col.categories.map((c, j) => [d.colours[j], c]);
    for (const [colour, name] of items.slice(0, 8)) {
      ctx.fillStyle = colour; ctx.beginPath(); ctx.arc(x + 5 * dpr, y, 5 * dpr, 0, 2 * Math.PI); ctx.fill(); x += 16 * dpr;
      text(name); x += 6 * dpr;
    }
  }
  ctx.font = `${11 * dpr}px system-ui, sans-serif`;
  const credit = [`${cfg.dataset.title} · salmo-cells`, "salmo-cells"].find((t) => x + ctx.measureText(t).width + 20 * dpr < out.width);
  if (credit) { // where the legend leaves room
    ctx.fillStyle = P.muted; ctx.textAlign = "right";
    ctx.fillText(credit, out.width - 10 * dpr, y);
  }
  return out;
}

function savePng() {
  const out = viewImage();
  if (!out) return;
  const a = document.createElement("a");
  a.download = `${cfg.dataset.id}${state.gene ? "_" + (state.gene.symbol || state.gene.label || "gene") : ""}.png`;
  a.href = out.toDataURL("image/png");
  a.click();
}

function saveUrl() {
  const q = new URLSearchParams();
  if (state.emb !== cfg.embeddings[0]?.name) q.set("emb", state.emb);
  if (state.emb2) q.set("beside", state.emb2);
  if (state.only) q.set("section", state.only);
  const hl = state.highlight, dflt = state.defaultHl || [];
  if (state.colour && state.colour !== cfg.primary && state.colour !== "set") q.set("colour", state.colour);
  if (state.split) q.set("split", state.split);
  if (state.gene) q.set("gene", state.gene.key || state.gene.feature_id);
  if (state.gene2) q.set("gene2", state.gene2.key || state.gene2.feature_id);
  if (hl.length !== dflt.length || hl.some((h, i) => h !== dflt[i])) for (const h of hl.length ? hl : [""]) q.append("hl", h);
  if (hasImages && Math.abs(state.image - 0.6) > 0.001) q.set("img", Math.round(100 * state.image));
  const url = `${location.pathname}${q.toString() ? "?" + q : ""}`;
  history.replaceState(null, "", url);
  el.share.href = url;
}

el.layouts.addEventListener("click", (ev) => {
  const b = ev.target.closest("button");
  if (!b) return;
  const other = (name) => cfg.embeddings.find((e) => e.name !== name)?.name || "";
  if ("beside" in b.dataset) state.emb2 = state.emb2 ? "" : other(state.emb);
  else {
    if (state.emb2 === b.dataset.emb) state.emb2 = state.emb; // side by side: the two change places
    state.emb = b.dataset.emb;
  }
  syncControls();
  render();
});
el.secs.addEventListener("click", (ev) => {
  const b = ev.target.closest("button");
  if (!b) return;
  state.only = b.dataset.sec;
  syncControls();
  render();
});
el.png.addEventListener("click", () => {
  try { savePng(); } catch (err) { console.error(err); status(`Could not save the image: ${err.message}`, true); }
});
el.image.addEventListener("input", () => {
  state.image = Number(el.image.value) / 100;
  for (const v of shown()) v.scatter?.set(pointStyle(v));
  redrawUnder();
  saveUrl();
});
el.colour.addEventListener("change", () => { state.colour = el.colour.value; render(); });
el.split.addEventListener("change", () => { state.split = el.split.value; render(); });
el.groupBy.addEventListener("change", async () => { state.groupBy = el.groupBy.value; await loadColumn(state.groupBy); violin(); });
el.size.addEventListener("input", () => { state.sizeAuto = false; for (const v of shown()) v.scatter?.set({ pointSize: Number(el.size.value) }); });
el.share.addEventListener("click", async (ev) => {
  ev.preventDefault();
  try { await navigator.clipboard.writeText(location.href); (el.share.querySelector("span") || el.share).textContent = "Link copied"; } catch { /* the address bar has it */ }
});

// Start --------------------------------------------------------------------------------------------------------------
async function main() {
  status("Loading the dataset…");
  try {
    if (!("DecompressionStream" in window)) throw new Error("this browser cannot decompress the data (DecompressionStream)");
    store = await openStore(cfg.store);
    const shape = store.zarray("X").shape;
    if (shape[0] !== N) throw new Error(`the store has ${shape[0]} cells, the manifest ${N}`);
    await Promise.all(cfg.columns.map((c) => loadColumn(c.name)));
    if (cfg.primary && obs[cfg.primary]) {
      state.defaultHl = defaultHighlight(obs[cfg.primary]);
      if (cfg.initial.highlight === null) state.highlight = [...state.defaultHl];
    }
    el.size.value = sizeFor(N);
    syncControls();
    await render();
  } catch (err) {
    console.error(err);
    status(`Could not load the dataset: ${err.message}`, true);
  }
}
window.explorer = { state, views, viewImage }; // for looking into a view from the browser's console
main();
