// Reads a celldata store with the portal's zarr.js, from disk (fetch is replaced by a file reader), and prints what
// the explorer would get: a categorical obs column, an embedding and one gene's column. Used by test_zarr_js.py.
//   node zarr_check.mjs <cells.zarr folder> <obs column> <embedding path> <X column>
import { readFile } from "node:fs/promises";
import { join } from "node:path";

const [store, column, embedding, col] = process.argv.slice(2);
globalThis.fetch = async (url) => {
  try {
    return new Response(await readFile(join(store, url.slice("store/".length))));
  } catch {
    return new Response(null, { status: 404 });
  }
};
const here = new URL(".", import.meta.url);
const { openStore } = await import(new URL("../cellportal/static/cellportal/zarr.js", here));
const s = await openStore("store/");
const obs = await s.obsColumn(column);
const emb = await s.read(embedding);
const x = await s.column("X", Number(col));
console.log(JSON.stringify({ codes: Array.from(obs.codes), categories: obs.categories,
  emb: Array.from(emb), x: Array.from(x), shape: s.zarray("X").shape }));
