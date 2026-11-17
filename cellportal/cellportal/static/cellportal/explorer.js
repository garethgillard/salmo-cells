// The dataset explorer: cells on an embedding or the tissue (WebGL, regl-scatterplot), coloured by a label set, a
// condition, a QC value, a gene, two genes or a gene set; split into panels by a condition; with a violin of the
// colouring gene per label. Per-cell data come straight from the release's cells.zarr (zarr.js); the server answers
// only gene look-ups (config.api). The view's state is kept in the URL, so a view can be shared by its link.
//
// Colour rules (palette.py): identity uses at most three categorical colours at once on a scatter, so a label set with
// more categories draws every cell neutral, names the labels on the plot, and colours up to three chosen labels;
// magnitude uses the one-hue ramp, with cells not expressing the gene in neutral, drawn underneath.
import { createScatterplot } from "./vendor/regl-scatterplot-1.16.0.min.js";
import { openStore } from "./zarr.js";

const cfg = JSON.parse(document.getElementById("explorer-config").textContent);
const P = cfg.palette;
const $ = (id) => document.getElementById(id);
const el = {
  canvas: $("x-canvas"), wrap: $("x-wrap"), labels: $("x-labels"), tip: $("x-tip"), status: $("x-status"),
  emb: $("x-emb"), colour: $("x-colour"), split: $("x-split"), size: $("x-size"), legend: $("x-legend"),
  selection: $("x-selection"), violin: $("x-violin"), share: $("x-share"),
  gene: $("x-gene"), geneList: $("x-gene-list"), gene2: $("x-gene2"), gene2List: $("x-gene2-list"),
  set: $("x-set"), setGo: $("x-set-go"), setMsg: $("x-set-msg"), groupBy: $("x-group"),
};
const columns = Object.fromEntries(cfg.columns.map((c) => [c.name, c]));
const N = cfg.n_obs;

const state = {
  emb: cfg.initial.embedding || cfg.embeddings[0]?.name,
  colour: cfg.initial.colour || "",
  split: cfg.initial.split || "",
  highlight: [...(cfg.initial.highlight || [])],
  gene: cfg.initial.gene, gene2: cfg.initial.gene2, set: null,
  groupBy: cfg.primary,
};
if (!state.colour) state.colour = state.gene ? (state.gene2 ? "pair" : "gene") : (cfg.primary || cfg.columns[0]?.name);

let store, scatter, layout = null, spatialIndex = null, drawn = null, lastMouse = [0, 0];
const obs = {}, coords = {}, numeric = {}, geneValues = new Map();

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
const RAMP64 = Array.from({ length: 64 }, (_, i) => (i === 0 ? P.neutral : rampColour((i - 1) / 62)));

// Data ---------------------------------------------------------------------------------------------------------------
async function loadColumn(name) {
  if (!obs[name]) obs[name] = await store.obsColumn(name);
  return obs[name];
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
async function computeLayout() {
  const e = cfg.embeddings.find((x) => x.name === state.emb);
  const raw = await loadCoords(e.name);
  const facetName = e.facet || state.split || "";
  const fcol = facetName ? await loadColumn(facetName) : null;
  const facets = fcol ? fcol.categories : [""];
  const fcode = fcol ? fcol.codes : null;
  const nf = facets.length;
  const ncol = Math.ceil(Math.sqrt(nf * 1.6)), nrow = Math.ceil(nf / ncol);
  const flip = e.flip_y ? -1 : 1;
  // bounds: per panel for tissue sections (each its own image), shared for embeddings (same place, same cell type)
  const bounds = Array.from({ length: nf }, () => [Infinity, Infinity, -Infinity, -Infinity]);
  for (let i = 0; i < N; i++) {
    const x = raw[2 * i], y = flip * raw[2 * i + 1];
    if (!Number.isFinite(x) || !Number.isFinite(y)) continue;
    const b = bounds[e.facet && fcode ? Math.max(0, fcode[i]) : 0];
    if (x < b[0]) b[0] = x; if (y < b[1]) b[1] = y; if (x > b[2]) b[2] = x; if (y > b[3]) b[3] = y;
  }
  if (!e.facet) for (let k = 1; k < nf; k++) bounds[k] = bounds[0];
  const cellW = Math.max(...bounds.map((b) => b[2] - b[0])), cellH = Math.max(...bounds.map((b) => b[3] - b[1]));
  const gap = 0.08 * Math.max(cellW, cellH);
  const W = ncol * cellW + (ncol - 1) * gap, H = nrow * cellH + (nrow - 1) * gap;
  const x = new Float32Array(N), y = new Float32Array(N), panel = new Int16Array(N);
  for (let i = 0; i < N; i++) {
    const k = fcode ? fcode[i] : 0;
    const rx = raw[2 * i], ry = flip * raw[2 * i + 1];
    if (k < 0 || !Number.isFinite(rx) || !Number.isFinite(ry)) { x[i] = y[i] = 99; panel[i] = -1; continue; }
    const b = bounds[k], c = k % ncol, r = Math.floor(k / ncol);
    const ox = c * (cellW + gap) + (cellW - (b[2] - b[0])) / 2, oy = r * (cellH + gap) + (cellH - (b[3] - b[1])) / 2;
    const px = ox + (rx - b[0]), py = H - (oy + (b[3] - ry)); // panels fill rows from the top
    x[i] = (2 * px) / W - 1;
    y[i] = (2 * py) / H - 1;
    panel[i] = k;
  }
  const panels = facets.map((name, k) => {
    const c = k % ncol, r = Math.floor(k / ncol);
    const left = c * (cellW + gap), top = r * (cellH + gap);
    return { name, x: (2 * left) / W - 1, y: 1 - (2 * top) / H };
  });
  return { x, y, panel, panels, aspect: W / H, key: `${state.emb}|${facetName}` };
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

function orderBy(vals) { // indices, lowest first, so high values are drawn on top
  const idx = Array.from({ length: N }, (_, i) => i);
  idx.sort((i, j) => vals[i] - vals[j]);
  return idx;
}

// Drawing ------------------------------------------------------------------------------------------------------------
function initScatter() {
  scatter = createScatterplot({
    canvas: el.canvas, width: "auto", height: "auto", backgroundColor: P.surface,
    pointSize: Number(el.size.value), pointColorHover: P.ink, pointColorActive: P.ink, lassoColor: P.ink2,
    opacityInactiveMax: 1, deselectOnDblClick: true, deselectOnEscape: true, lassoMinDelay: 10,
  });
  scatter.subscribe("pointOver", showTip);
  scatter.subscribe("pointOut", () => { el.tip.hidden = true; });
  scatter.subscribe("select", ({ points }) => showSelection(points));
  scatter.subscribe("deselect", () => showSelection([]));
  scatter.subscribe("view", ({ view }) => placeLabels(view));
  el.canvas.addEventListener("mousemove", (ev) => { lastMouse = [ev.offsetX, ev.offsetY]; });
  new ResizeObserver(() => placeLabels()).observe(el.wrap);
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
    const key = `${state.emb}|${cfg.embeddings.find((x) => x.name === state.emb)?.facet || state.split || ""}`;
    let moved = false;
    if (!layout || layout.key !== key) {
      layout = await computeLayout();
      spatialIndex = null;
      moved = true;
    }
    drawn = await colouring();
    const isCat = drawn.kind !== "continuous";
    const pts = { x: layout.x, y: layout.y, z: isCat ? drawn.z : new Float32Array(N), w: isCat ? new Float32Array(N) : drawn.w };
    scatter.set({ aspectRatio: layout.aspect, colorBy: isCat ? "valueA" : "valueB", pointColor: drawn.colours });
    await scatter.draw(pts, { zDataType: "categorical", wDataType: "continuous", spatialIndex: spatialIndex || undefined });
    spatialIndex = scatter.get("spatialIndex");
    scatter.set({ pointOrder: drawn.order || null });
    if (moved) await scatter.zoomToArea({ x: -1.04, y: -1.04, width: 2.08, height: 2.08 });
    placeLabels();
    legend();
    violin();
    saveUrl();
    status("");
  } catch (err) {
    console.error(err);
    status(`Could not draw: ${err.message}`, true);
  }
}

// Screen position of a point in the layout's [-1, 1] coordinates (model: x * aspect; projection: x / view aspect)
function toScreen(x, y, view) {
  const r = el.canvas.getBoundingClientRect();
  const v = view || scatter.get("cameraView");
  const mx = x * layout.aspect, my = y;
  const cx = v[0] * mx + v[4] * my + v[12], cy = v[1] * mx + v[5] * my + v[13];
  return [((cx / (r.width / r.height)) + 1) / 2 * r.width, (1 - cy) / 2 * r.height];
}

function placeLabels(view) {
  if (!layout || !drawn || !scatter) return;
  const out = [];
  for (const p of layout.panels) {
    if (!p.name) continue;
    const [sx, sy] = toScreen(p.x, p.y, view);
    out.push(`<div class="sc-facet" style="left:${sx}px;top:${sy - 18}px">${esc(p.name)}</div>`);
  }
  if (drawn.kind === "categorical") {
    const anchors = labelAnchors();
    for (const a of anchors) {
      const [sx, sy] = toScreen(a.x, a.y, view);
      out.push(`<div class="sc-label${a.hl ? " sc-label-hl" : ""}" style="left:${sx}px;top:${sy}px">${esc(a.name)}</div>`);
    }
  }
  el.labels.innerHTML = out.join("");
}

let anchorCache = { key: "", anchors: [] };
function labelAnchors() {
  // the median position of each label's cells, per panel when split (then only the highlighted labels are named)
  const { col, mode, highlighted, name } = drawn;
  const key = `${layout.key}|${name}|${highlighted.join(",")}`;
  if (anchorCache.key === key) return anchorCache.anchors;
  const k = col.categories.length, np = layout.panels.length;
  const named = mode === "highlight" && np > 1 ? new Set(highlighted.map((h) => col.categories.indexOf(h))) : null;
  const xs = Array.from({ length: k * np }, () => []), ys = Array.from({ length: k * np }, () => []);
  for (let i = 0; i < N; i++) {
    const c = col.codes[i], p = layout.panel[i];
    if (c < 0 || p < 0 || (named && !named.has(c))) continue;
    xs[c * np + p].push(layout.x[i]);
    ys[c * np + p].push(layout.y[i]);
  }
  const anchors = [];
  const minCells = Math.max(5, N / 2000);
  for (let c = 0; c < k; c++) {
    for (let p = 0; p < np; p++) {
      const g = c * np + p;
      if (xs[g].length < minCells) continue;
      anchors.push({ name: col.categories[c], x: quantile(xs[g], 0.5), y: quantile(ys[g], 0.5),
                     hl: highlighted.includes(col.categories[c]) });
    }
  }
  anchorCache = { key, anchors: anchors.slice(0, 80) };
  return anchorCache.anchors;
}

// Legend, tooltip, selection -----------------------------------------------------------------------------------------
function legend() {
  const d = drawn;
  let html = "";
  if (d.kind === "categorical") {
    const title = columns[d.name]?.title || d.name;
    if (d.mode === "highlight") {
      html += `<p class="sc-small mb-1"><strong>${esc(title)}</strong>: click up to ${P.scatter_max} to colour them
        ${d.highlighted.length ? `· <a href="#" data-clear>clear</a>` : ""}</p>`;
    } else html += `<p class="sc-small mb-1"><strong>${esc(title)}</strong></p>`;
    html += `<ul class="sc-legend-list">`;
    d.col.categories.forEach((cat, j) => {
      let colour = P.neutral, on = false;
      if (d.mode === "highlight") { const h = d.highlighted.indexOf(cat); if (h >= 0) { colour = P.categorical[h]; on = true; } }
      else colour = d.colours[j];
      html += `<li><button type="button" class="sc-legend-item${on ? " on" : ""}" data-cat="${esc(cat)}" ${d.mode === "highlight" ? "" : "disabled"}>
        <span class="sc-swatch" style="background:${colour}"></span>${esc(cat)} <span class="sc-muted">${d.counts[j].toLocaleString()}</span></button></li>`;
    });
    html += `</ul>`;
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
el.selection.addEventListener("click", (ev) => { if (ev.target.closest("[data-deselect]")) { ev.preventDefault(); scatter.deselect(); } });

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
  options(el.emb, cfg.embeddings.map((e) => [e.name, e.title]), state.emb);
  const colourItems = cfg.columns.map((c) => [c.name, c.title]).concat(cfg.numeric.map((m) => [m.name, m.title]));
  if (state.gene) colourItems.push(["gene", `gene: ${nm(state.gene)}`]);
  if (state.gene && state.gene2) colourItems.push(["pair", `both genes: ${nm(state.gene)}, ${nm(state.gene2)}`]);
  if (state.set) colourItems.push(["set", "gene set score"]);
  options(el.colour, colourItems, state.colour);
  const e = cfg.embeddings.find((x) => x.name === state.emb);
  const splitItems = [["", "no split"]].concat(cfg.columns.filter((c) => c.kind !== "label").map((c) => [c.name, c.title]));
  options(el.split, e?.facet ? [[e.facet, `${e.facet} (always, for this layout)`]] : splitItems, e?.facet || state.split);
  el.split.disabled = Boolean(e?.facet);
  options(el.groupBy, cfg.columns.filter((c) => c.kind === "label" || c.kind === "condition").map((c) => [c.name, c.title]), state.groupBy);
  if (state.gene && !el.gene.value) el.gene.value = nm(state.gene);
  if (state.gene2 && !el.gene2.value) el.gene2.value = nm(state.gene2);
}

function saveUrl() {
  const q = new URLSearchParams();
  if (state.emb !== cfg.embeddings[0]?.name) q.set("emb", state.emb);
  if (state.colour && state.colour !== cfg.primary && state.colour !== "set") q.set("colour", state.colour);
  if (state.split) q.set("split", state.split);
  if (state.gene) q.set("gene", state.gene.key || state.gene.feature_id);
  if (state.gene2) q.set("gene2", state.gene2.key || state.gene2.feature_id);
  for (const h of state.highlight) q.append("hl", h);
  const url = `${location.pathname}${q.toString() ? "?" + q : ""}`;
  history.replaceState(null, "", url);
  el.share.href = url;
}

el.emb.addEventListener("change", () => { state.emb = el.emb.value; syncControls(); render(); });
el.colour.addEventListener("change", () => { state.colour = el.colour.value; render(); });
el.split.addEventListener("change", () => { state.split = el.split.value; render(); });
el.groupBy.addEventListener("change", async () => { state.groupBy = el.groupBy.value; await loadColumn(state.groupBy); violin(); });
el.size.addEventListener("input", () => scatter.set({ pointSize: Number(el.size.value) }));
el.share.addEventListener("click", async (ev) => {
  ev.preventDefault();
  try { await navigator.clipboard.writeText(location.href); el.share.textContent = "Link copied"; } catch { /* the address bar has it */ }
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
    el.size.value = N < 5000 ? 5 : N < 20000 ? 4 : N < 60000 ? 3 : N < 150000 ? 2.5 : 2;
    syncControls();
    initScatter();
    await render();
  } catch (err) {
    console.error(err);
    status(`Could not load the dataset: ${err.message}`, true);
  }
}
main();
