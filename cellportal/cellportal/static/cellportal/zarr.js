// A small reader for the AnnData-Zarr stores celldata writes (celldata/README.md "Release format"): Zarr format 2,
// gzip or no compression, C order, consolidated metadata (.zmetadata). It reads whole arrays (cell metadata,
// embeddings) and single columns of X (one gene = one chunk of all cells x 10 genes). Other stores (Blosc, Zarr v3)
// are refused with a message rather than misread; Vitessce reads those.

const TYPED = {
  "|b1": Uint8Array, "|i1": Int8Array, "|u1": Uint8Array, "<i2": Int16Array, "<u2": Uint16Array,
  "<i4": Int32Array, "<u4": Uint32Array, "<f4": Float32Array, "<f8": Float64Array,
  "<i8": BigInt64Array, "<u8": BigUint64Array,
};

async function gunzip(buf, format) {
  const stream = new Blob([buf]).stream().pipeThrough(new DecompressionStream(format));
  return new Response(stream).arrayBuffer();
}

function decodeVlenUtf8(buf) {
  // numcodecs VLenUTF8: uint32 count, then per item uint32 byte length + UTF-8 bytes (little-endian)
  const dv = new DataView(buf);
  const n = dv.getUint32(0, true);
  const dec = new TextDecoder();
  const out = new Array(n);
  let p = 4;
  for (let i = 0; i < n; i++) {
    const len = dv.getUint32(p, true);
    p += 4;
    out[i] = dec.decode(new Uint8Array(buf, p, len));
    p += len;
  }
  return out;
}

export class Store {
  constructor(base, metadata) {
    this.base = base.endsWith("/") ? base : base + "/";
    this.metadata = metadata;
  }

  zarray(path) {
    const m = this.metadata[`${path}/.zarray`];
    if (!m) throw new Error(`no array ${path} in the store`);
    return m;
  }

  attrs(path) {
    return this.metadata[path ? `${path}/.zattrs` : ".zattrs"] || {};
  }

  has(path) {
    return `${path}/.zarray` in this.metadata || `${path}/.zattrs` in this.metadata;
  }

  async chunk(path, meta, idx) {
    const sep = meta.dimension_separator || ".";
    const res = await fetch(this.base + path + "/" + idx.join(sep));
    if (res.status === 404) return null; // a missing chunk is all fill_value
    if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
    let buf = await res.arrayBuffer();
    const c = meta.compressor;
    if (c) {
      if (c.id === "gzip") buf = await gunzip(buf, "gzip");
      else if (c.id === "zlib") buf = await gunzip(buf, "deflate");
      else throw new Error(`${path}: compressor ${c.id} is not supported here (rebuild with celldata, which writes gzip)`);
    }
    for (const f of meta.filters || []) {
      if (f.id === "vlen-utf8") return decodeVlenUtf8(buf);
      throw new Error(`${path}: filter ${f.id} is not supported`);
    }
    const T = TYPED[meta.dtype];
    if (!T) throw new Error(`${path}: dtype ${meta.dtype} is not supported`);
    if (meta.order && meta.order !== "C") throw new Error(`${path}: only C order is supported`);
    return new T(buf);
  }

  // A whole 1-D or 2-D array, C order; strings come back as an Array, numbers as a typed array.
  async read(path) {
    const meta = this.zarray(path);
    const [n, m = 1] = meta.shape;
    const [cn, cm = 1] = meta.chunks;
    const isStr = (meta.filters || []).some((f) => f.id === "vlen-utf8");
    const T = isStr ? Array : TYPED[meta.dtype];
    const out = isStr ? new Array(n * m).fill(null) : new T(n * m);
    if (!isStr && meta.fill_value) out.fill(typeof out[0] === "bigint" ? BigInt(meta.fill_value) : meta.fill_value);
    const jobs = [];
    for (let i = 0; i * cn < n; i++) {
      for (let j = 0; j * cm < m; j++) {
        const idx = meta.shape.length === 1 ? [i] : [i, j];
        jobs.push(this.chunk(path, meta, idx).then((c) => {
          if (!c) return;
          const rows = Math.min(cn, n - i * cn), cols = Math.min(cm, m - j * cm);
          for (let r = 0; r < rows; r++) {
            for (let k = 0; k < cols; k++) out[(i * cn + r) * m + j * cm + k] = c[r * cm + k];
          }
        }));
      }
    }
    await Promise.all(jobs);
    return out;
  }

  // Column j of a 2-D array chunked by columns (X: chunks of all rows x k columns) as a Float32Array.
  async column(path, j) {
    const meta = this.zarray(path);
    const [n, m] = meta.shape;
    const [cn, cm] = meta.chunks;
    if (j < 0 || j >= m) throw new Error(`${path}: no column ${j}`);
    const out = new Float32Array(n);
    const ci = Math.floor(j / cm), k = j % cm;
    const jobs = [];
    for (let i = 0; i * cn < n; i++) {
      jobs.push(this.chunk(path, meta, [i, ci]).then((c) => {
        if (!c) return;
        const rows = Math.min(cn, n - i * cn);
        for (let r = 0; r < rows; r++) out[i * cn + r] = c[r * cm + k];
      }));
    }
    await Promise.all(jobs);
    return out;
  }

  // An obs column as {codes, categories} (categorical) or {values} (numeric), following anndata's encodings.
  async obsColumn(name) {
    const path = `obs/${name}`;
    const a = this.attrs(path);
    if (a["encoding-type"] === "categorical") {
      const [codes, categories] = await Promise.all([this.read(`${path}/codes`), this.read(`${path}/categories`)]);
      return { codes, categories };
    }
    if (a["encoding-type"] === "nullable-string-array" || a["encoding-type"] === "string-array") {
      const values = await this.read(a["encoding-type"] === "string-array" ? path : `${path}/values`);
      return { values };
    }
    return { values: await this.read(path) };
  }
}

export async function openStore(base) {
  const url = (base.endsWith("/") ? base : base + "/") + ".zmetadata";
  const res = await fetch(url);
  if (!res.ok) throw new Error(`cannot read ${url} (HTTP ${res.status})`);
  const z = await res.json();
  if ((z.zarr_consolidated_format || 1) !== 1) throw new Error("unsupported consolidated metadata");
  return new Store(base, z.metadata);
}
