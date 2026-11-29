"""`celldata build`: a dataset release (PLAN 4.6) from a checked dataset.

<out>/<id>/<version>/
  manifest.json  SHA256SUMS
  cells.zarr/              AnnData-Zarr for the browser: X log-normalised float32, dense, stored by gene
                           (chunks of n_obs x chunk_genes); obs; var; obsm (embeddings, spatial). No raw counts.
  var.parquet              the features: feature_id, feature_name, key, symbol, label, how, n_cells_detected,
                           in_web_store, web_index (the feature's column in cells.zarr's X; -1 when left out)
  stats.parquet            label_set, label, condition, level, feature_id, key, mean, frac, n_cells (frac > 0 only;
                           condition '' = all cells of the label); sorted by key, so one gene reads one row group
  pseudobulk.parquet       label_set, sample, label, feature_id, key, count (count > 0 only); label_set 'all' = whole
                           sample; sorted by key
  pseudobulk_groups.parquet  label_set, sample, label, n_cells, total_counts (the group's library size), and each
                           condition's value for the sample
  markers.parquet          label_set, label, rank, feature_id, key, symbol, log2fc, pct_in, pct_out, mean_in, mean_out, t, p, padj
  download/<id>.h5ad       counts (layers['counts']), log-normalised X, all cell columns, embeddings
  spatial/<section>/       tissue_hires_image.png, scalefactors_json.json, cell_segmentations.geojson.gz
"""
import gzip
import json
import shutil
import struct
from pathlib import Path

import anndata as ad
import duckdb
import numcodecs
import numpy as np
import pandas as pd
import scipy.sparse as sp
import zarr
from scipy import stats as sps

from . import __version__
from .util import files_under, lit, settings, sha256sums, today


def onehot(codes, n_groups):
    """cells x groups indicator matrix from integer codes (-1 = no group)."""
    ok = codes >= 0
    rows = np.flatnonzero(ok)
    return sp.csr_matrix((np.ones(len(rows), np.float64), (rows, codes[ok])), shape=(len(codes), n_groups))


def write_parquet(df, path, order=None):
    """A DataFrame to Parquet (zstd); `order` sorts it (e.g. by key, so a lookup by key reads few row groups)."""
    con = duckdb.connect()
    con.execute("SET enable_progress_bar = false")
    con.register("t", df)
    src = f"(SELECT * FROM t ORDER BY {order})" if order else "t"
    con.execute(f"COPY {src} TO {lit(str(path))} (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 100000)")
    con.close()


def normalise(counts, target_sum):
    """(normalised counts, log1p of them): counts / cell total x target_sum, as float32 CSR."""
    total = np.asarray(counts.sum(axis=1)).ravel().astype(np.float64)
    scale = np.divide(target_sum, total, out=np.zeros_like(total), where=total > 0)
    norm = sp.diags(scale.astype(np.float32)) @ counts.astype(np.float32)
    norm = sp.csr_matrix(norm, dtype=np.float32)
    log = norm.copy()
    np.log1p(log.data, out=log.data)
    return norm, log


def _long(mat_by_group, groups, var, value_names, extra):
    """Rows for the nonzero entries of a features x groups matrix (the first of `mat_by_group`), as a DataFrame."""
    first = mat_by_group[0]
    fi, gi = np.nonzero(first)
    df = pd.DataFrame({k: v[gi] for k, v in groups.items()})
    df["feature_id"] = pd.Categorical.from_codes(fi, categories=var.index)
    df["key"] = var["key"].to_numpy()[fi]
    for name, m in zip(value_names, mat_by_group):
        df[name] = m[fi, gi]
    for k, v in extra.items():
        df[k] = v[gi]
    return df


def stats_table(log, obs, label_sets, conditions, var):
    """Mean of the log-normalised values and the share of cells expressing, per label (and label x condition level)."""
    out = []
    nz = log.copy()
    nz.data = np.ones_like(nz.data)
    for ls in label_sets:
        lab = obs[ls]
        for cond in [None] + conditions:
            if cond is None:
                codes = lab.cat.codes.to_numpy().astype(np.int64)
                names = np.array(lab.cat.categories, dtype=object)
                levels = np.array([""] * len(names), dtype=object)
                gl, gc = names, levels
            else:
                cc = obs[cond].cat.codes.to_numpy().astype(np.int64)
                nl = len(obs[cond].cat.categories)
                lc = lab.cat.codes.to_numpy().astype(np.int64)
                codes = np.where((lc >= 0) & (cc >= 0), lc * nl + cc, -1)
                gl = np.repeat(np.array(lab.cat.categories, dtype=object), nl)
                gc = np.tile(np.array(obs[cond].cat.categories, dtype=object), len(lab.cat.categories))
            G = onehot(codes, len(gl))
            n = np.asarray(G.sum(axis=0)).ravel()
            S = (log.T @ G).toarray()
            F = (nz.T @ G).toarray()
            with np.errstate(divide="ignore", invalid="ignore"):
                mean, frac = S / n, F / n
            df = _long([frac, mean], {"label": gl, "level": gc}, var, ["frac", "mean"], {"n_cells": n.astype(np.int32)})
            df.insert(0, "label_set", ls)
            df.insert(2, "condition", cond or "")
            out.append(df)
    df = pd.concat(out, ignore_index=True) if out else pd.DataFrame()
    for c in ("mean", "frac"):
        if c in df:
            df[c] = df[c].astype(np.float32)
    return df


def pseudobulk_tables(counts, obs, label_sets, conditions, var):
    """Summed raw counts per sample x label (and per sample), with the groups' cell counts and conditions."""
    rows, groups = [], []
    cell_totals = np.asarray(counts.sum(axis=1), dtype=np.float64).ravel()
    sample = obs["sample"]
    sc = sample.cat.codes.to_numpy().astype(np.int64)
    ns = len(sample.cat.categories)
    sample_cond = {}
    for cond in conditions:  # a condition's value for a sample, when all its cells agree
        per = obs.groupby("sample", observed=False)[cond].agg(lambda x: x.iloc[0] if x.nunique(dropna=False) == 1 and len(x) else None)
        sample_cond[cond] = per.reindex(sample.cat.categories).to_numpy(dtype=object)
    for ls in ["all"] + label_sets:
        if ls == "all":
            codes, labels = sc, np.array(["all"], dtype=object)
            gl = np.full(ns, "all", dtype=object)
            gs = np.array(sample.cat.categories, dtype=object)
        else:
            lc = obs[ls].cat.codes.to_numpy().astype(np.int64)
            labels = np.array(obs[ls].cat.categories, dtype=object)
            codes = np.where((lc >= 0) & (sc >= 0), sc * len(labels) + lc, -1)
            gs = np.repeat(np.array(sample.cat.categories, dtype=object), len(labels))
            gl = np.tile(labels, ns)
        G = onehot(codes, len(gl))
        n = np.asarray(G.sum(axis=0)).ravel().astype(np.int32)
        C = np.rint((counts.T.astype(np.float64) @ G).toarray()).astype(np.int64)
        df = _long([C], {"sample": gs, "label": gl}, var, ["count"], {})
        df.insert(0, "label_set", ls)
        rows.append(df)
        g = pd.DataFrame({"label_set": ls, "sample": gs, "label": gl, "n_cells": n,
                          "total_counts": np.rint(G.T @ cell_totals).astype(np.int64)})
        si = np.repeat(np.arange(ns), len(labels)) if ls != "all" else np.arange(ns)
        for cond in conditions:
            g[cond] = sample_cond[cond][si]
        groups.append(g[g["n_cells"] > 0])
    return pd.concat(rows, ignore_index=True), pd.concat(groups, ignore_index=True)


def bh(p):
    """Benjamini-Hochberg adjusted p-values."""
    p = np.asarray(p, float)
    n = len(p)
    if n == 0:
        return p
    order = np.argsort(p)
    q = p[order] * n / np.arange(1, n + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.minimum(q, 1)
    return out


def markers_table(norm, log, obs, label_sets, var):
    """Each label against the rest of its label set (settings.yaml `markers`)."""
    cfg = settings()["markers"]
    min_cells = settings()["min_cells_per_label"]
    nz = log.copy()
    nz.data = np.ones_like(nz.data)
    sq = log.copy()
    sq.data = sq.data.astype(np.float64) ** 2
    out = []
    for ls in label_sets:
        lab = obs[ls]
        codes = lab.cat.codes.to_numpy().astype(np.int64)
        G = onehot(codes, len(lab.cat.categories))
        n = np.asarray(G.sum(axis=0)).ravel()
        S1, S2 = (log.T @ G).toarray(), (sq.T @ G).toarray()
        N, F = (norm.T @ G).toarray(), (nz.T @ G).toarray()
        T1, T2, TN, TF, nt = S1.sum(1), S2.sum(1), N.sum(1), F.sum(1), n.sum()
        for j, name in enumerate(lab.cat.categories):
            n_in, n_out = n[j], nt - n[j]
            if n_in < min_cells or n_out < 3:
                continue
            with np.errstate(divide="ignore", invalid="ignore"):
                m_in, m_out = S1[:, j] / n_in, (T1 - S1[:, j]) / n_out
                v_in = np.maximum(S2[:, j] - n_in * m_in ** 2, 0) / (n_in - 1)
                v_out = np.maximum((T2 - S2[:, j]) - n_out * m_out ** 2, 0) / (n_out - 1)
                se2 = v_in / n_in + v_out / n_out
                t = (m_in - m_out) / np.sqrt(se2)
                df = se2 ** 2 / ((v_in / n_in) ** 2 / (n_in - 1) + (v_out / n_out) ** 2 / (n_out - 1))
                log2fc = np.log2(N[:, j] / n_in + 1) - np.log2((TN - N[:, j]) / n_out + 1)
            pct_in, pct_out = F[:, j] / n_in, (TF - F[:, j]) / n_out
            ok = (pct_in >= cfg["min_pct_in"]) & (log2fc >= cfg["min_log2fc"]) & np.isfinite(t) & np.isfinite(df)
            idx = np.flatnonzero(ok)
            if not len(idx):
                continue
            p = sps.t.sf(t[idx], df[idx])
            padj = bh(p)
            top = np.argsort(-t[idx], kind="stable")[: cfg["max_per_label"]]
            sel = idx[top]
            out.append(pd.DataFrame({
                "label_set": ls, "label": str(name), "rank": np.arange(1, len(sel) + 1, dtype=np.int32),
                "feature_id": var.index[sel], "key": var["key"].to_numpy()[sel], "symbol": var["symbol"].to_numpy()[sel],
                "log2fc": log2fc[sel].astype(np.float32), "pct_in": pct_in[sel].astype(np.float32),
                "pct_out": pct_out[sel].astype(np.float32), "mean_in": m_in[sel].astype(np.float32),
                "mean_out": m_out[sel].astype(np.float32), "t": t[sel].astype(np.float32), "p": p[top], "padj": padj[top]}))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(
        columns=["label_set", "label", "rank", "feature_id", "key", "symbol", "log2fc", "pct_in", "pct_out",
                 "mean_in", "mean_out", "t", "p", "padj"])


def _plain_obs(obs):
    """obs for writing: categories as strings."""
    o = obs.copy()
    for c in o.columns:
        if isinstance(o[c].dtype, pd.CategoricalDtype):
            o[c] = o[c].cat.rename_categories([str(x) for x in o[c].cat.categories])
    return o


def write_web_store(path, log, obs, var, obsm, outlines=None):
    """cells.zarr: AnnData-Zarr with X dense float32 written by gene blocks (settings.yaml `web_store`), and the
    cells' outlines per section in uns/outlines/<section>/ (offsets, xy; attrs: the section's first cell and count)."""
    cfg = settings()["web_store"]
    keep = var["n_cells_detected"].to_numpy() >= cfg["min_cells_detected"]
    v = var.loc[keep, ["feature_name", "key", "symbol", "label", "n_cells_detected"]].copy()
    v["key"] = v["key"].fillna("")
    a = ad.AnnData(obs=_plain_obs(obs), var=v)
    for k, m in obsm.items():
        a.obsm[k if k == "spatial" else f"X_{k}"] = np.asarray(m, np.float32)
    if outlines:
        a.uns["outlines"] = {s: {"offsets": o["offsets"], "xy": o["xy"]} for s, o in outlines.items()}
    # gzip for every array: 3x smaller than zarr's default (Blosc lz4) on the mostly-zero expression columns, and
    # browsers decode it natively, so the portal's own reader (static/cellportal/zarr.js) needs no codec library
    gz = numcodecs.GZip(level=6)
    g = zarr.open_group(path, mode="w", zarr_format=cfg["zarr_format"])
    with ad.settings.override(zarr_write_format=cfg["zarr_format"]):
        ad.io.write_elem(g, "/", a, dataset_kwargs={"compressor": gz})
    k = cfg["chunk_genes"]
    X = g.create_array("X", shape=(a.n_obs, a.n_vars), chunks=(a.n_obs, k), dtype="float32", fill_value=0.0,
                       compressors=gz)
    X.attrs.update({"encoding-type": "array", "encoding-version": "0.2.0"})
    csc = log[:, np.flatnonzero(keep)].tocsc()
    for j in range(0, a.n_vars, k):
        X[:, j:j + k] = csc[:, j:j + k].toarray()
    for s, o in (outlines or {}).items():
        g[f"uns/outlines/{s}"].attrs.update({"first": o["first"], "count": len(o["offsets"]) - 1})
    zarr.consolidate_metadata(path, zarr_format=cfg["zarr_format"])
    return keep


def section_outlines(obs, spatial):
    """{section: first cell, offsets, xy} from the reader's outlines; a section's cells are together in the cell order."""
    out = {}
    for s, info in spatial.items():
        o = info.get("outlines")
        if o is None:
            continue
        idx = np.flatnonzero((obs["section"] == s).to_numpy())
        if len(idx) != len(o["offsets"]) - 1 or (len(idx) and idx[-1] - idx[0] + 1 != len(idx)):
            raise SystemExit(f"section {s}: its outlines don't match its cells")
        out[s] = {"first": int(idx[0]) if len(idx) else 0, "offsets": o["offsets"], "xy": o["xy"]}
    return out


def png_size(path):
    """A PNG's (width, height), from its header."""
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit(f"{path}: not a PNG")
    return struct.unpack(">II", head[16:24])


def tissue_image(section, info, sf, folder):
    """The section's tissue image for the explorer: Space Ranger's hires PNG, and its lowres PNG drawn first while the
    other loads (both cover the whole capture area), copied into `folder`. Returns where the image lies in the cells'
    coordinates (full-resolution pixels), or None without a hires image and its scale factor."""
    hires, lowres = Path(info["hires_image"]), Path(info.get("lowres_image") or "")
    if not hires.is_file() or not sf.get("tissue_hires_scalef"):
        return None
    shutil.copy(hires, folder / "tissue_hires_image.png")
    w, h = png_size(hires)
    img = {"file": f"spatial/{section}/tissue_hires_image.png", "x": 0.0, "y": 0.0,
           "width": w / sf["tissue_hires_scalef"], "height": h / sf["tissue_hires_scalef"], "pixels": [w, h]}
    if lowres.is_file():
        shutil.copy(lowres, folder / "tissue_lowres_image.png")
        img["small"] = f"spatial/{section}/tissue_lowres_image.png"
    return img


def build(spec, cells, report, genes, out_root):
    """Write the release of a checked dataset (`cells` and `report` from dataset.check); returns its folder."""
    rel = Path(out_root) / spec["id"] / str(spec["version"])
    if rel.exists():
        shutil.rmtree(rel)
    rel.mkdir(parents=True)
    cfg = settings()
    obs, var = cells.obs, cells.var
    label_sets, conditions = list(cells.uns["label_sets"]), list(cells.uns["conditions"])
    counts = cells.X.tocsr()
    norm, log = normalise(counts, cfg["normalise"]["target_sum"])
    obs = obs.copy()
    obs["n_counts"] = np.asarray(counts.sum(axis=1)).ravel().astype(np.int32)
    obs["n_genes"] = np.diff(counts.indptr).astype(np.int32)

    spatial = cells.uns.get("spatial") or {}
    keep = write_web_store(rel / "cells.zarr", log, obs, var, cells.obsm, section_outlines(obs, spatial) if spatial else None)
    v = var.reset_index()[["feature_id", "feature_name", "key", "symbol", "label", "how", "n_cells_detected"]]
    v["in_web_store"] = keep
    v["web_index"] = np.where(keep, np.cumsum(keep) - 1, -1).astype(np.int32)
    write_parquet(v, rel / "var.parquet")
    write_parquet(stats_table(log, obs, label_sets, conditions, var), rel / "stats.parquet",
                  "key, feature_id, label_set, condition, level, label")
    pb, pbg = pseudobulk_tables(counts, obs, label_sets, conditions, var)
    write_parquet(pb, rel / "pseudobulk.parquet", "key, feature_id, label_set, sample, label")
    write_parquet(pbg, rel / "pseudobulk_groups.parquet")
    mk = markers_table(norm, log, obs, label_sets, var)
    write_parquet(mk, rel / "markers.parquet", "label_set, label, rank")

    (rel / "download").mkdir()
    full = ad.AnnData(X=log, obs=_plain_obs(obs), var=var.assign(key=var["key"].fillna("")),
                      layers={"counts": counts.astype(np.int32)})
    for k, m in cells.obsm.items():
        full.obsm[k if k == "spatial" else f"X_{k}"] = np.asarray(m, np.float32)
    full.uns["salmo_cells"] = json.dumps({"id": spec["id"], "version": spec["version"], "normalise": cfg["normalise"]})
    full.write_h5ad(rel / "download" / f"{spec['id']}.h5ad", compression="gzip")

    sections = {}
    for section in (obs["section"].cat.categories if spatial else []):
        info, sf = spatial[section], dict(spatial[section]["scalefactors"])
        d = rel / "spatial" / section
        d.mkdir(parents=True)
        sections[section] = {"cells": int((obs["section"] == section).sum()), "microns_per_unit": sf.get("microns_per_pixel")}
        image = tissue_image(section, info, sf, d)
        if image:
            sections[section]["image"] = image
        (d / "scalefactors_json.json").write_text(json.dumps(sf, indent=1) + "\n")
        with open(info["segmentation"], "rb") as f, gzip.open(d / "cell_segmentations.geojson.gz", "wb") as g:
            shutil.copyfileobj(f, g)

    meta_keys = ["title", "summary", "description", "species", "technology", "unit", "tissue", "stage", "reference",
                 "publication", "raw_reads", "licence", "contact", "status", "project", "group"]
    primary = spec.get("primary_label_set") or next((lab["name"] for lab in spec.get("labels") or []), None) \
        or (label_sets[0] if label_sets else None)
    qc = {}
    for s_name, idx in obs.groupby("sample", observed=True).indices.items():
        nc, ng = obs["n_counts"].to_numpy()[idx], obs["n_genes"].to_numpy()[idx]
        qc[str(s_name)] = {"cells": int(len(idx)),
                           "counts": [int(x) for x in np.percentile(nc, [10, 50, 90])],
                           "genes": [int(x) for x in np.percentile(ng, [10, 50, 90])]}
    manifest = {
        "kind": "dataset", "schema": 1, "id": spec["id"], "version": spec["version"], "built": today(),
        "celldata": __version__, "genes": genes.manifest["version"],
        "metadata": {k: spec[k] for k in meta_keys if k in spec},
        "settings": {k: cfg[k] for k in ("normalise", "markers", "min_cells_per_label", "web_store")},
        "counts": {"cells": int(cells.n_obs), "features": int(cells.n_vars), "features_in_web_store": int(keep.sum()),
                   "samples": len(obs["sample"].cat.categories)},
        "samples": report["facts"]["samples"],
        "conditions": {c: [str(x) for x in obs[c].cat.categories] for c in conditions},
        "label_sets": {ls: {str(k): int(n) for k, n in obs[ls].value_counts(sort=False).items()} for ls in label_sets},
        "primary_label_set": primary,
        "condition_kinds": {c: "ordinal" if (spec.get("conditions") or {}).get(c, {}).get("ordinal") else "nominal"
                            for c in conditions},
        "qc": qc,
        "embeddings": [k for k in cells.obsm if k != "spatial"],
        # Space Ranger computes a UMAP per section: those coordinates only make sense section by section (sections
        # clustered together, `input.clustering`, share one)
        "embedding_facets": {k: "section" for k in cells.obsm if k != "spatial"}
        if spec["input"]["format"] == "spaceranger_segmented" and len(spec["input"].get("sections") or {}) > 1
        and not spec["input"].get("clustering") else {},
        "spatial": {"sections": sections} if sections else None,
        "gene_mapping": report["facts"]["gene_mapping"],
        "expressed_features_mapped": report["facts"]["expressed_features_mapped"],
        "expressed_features_with_geneid": report["facts"]["expressed_features_with_geneid"],
        "warnings": report["warnings"],
    }
    (rel / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    manifest["files"] = {f: (rel / f).stat().st_size for f in files_under(rel) if not f.startswith("cells.zarr/")}
    manifest["files"]["cells.zarr/"] = sum((rel / f).stat().st_size for f in files_under(rel) if f.startswith("cells.zarr/"))
    (rel / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    sha256sums(rel)
    return rel
