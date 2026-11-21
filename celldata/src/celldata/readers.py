"""Readers: each input format becomes an AnnData of raw counts (cells x features), with whatever cell metadata,
embeddings and spatial data the format carries (PLAN 4.3).

var: index `feature_id` (the dataset's own IDs), column `feature_name`.
obsm: 2-D embeddings under their own names (`umap`, `tsne`...), and `spatial` (x, y in full-resolution image pixels).
"""
import gzip
import json
import shutil
import subprocess
from pathlib import Path

import anndata as ad
import h5py
import numpy as np
import pandas as pd
import scipy.sparse as sp


def _str(a):
    return [x.decode() if isinstance(x, bytes) else str(x) for x in a]


def read_10x_h5(path):
    """Cell Ranger / Space Ranger HDF5 matrix (also what seurat_export.R writes); 'Gene Expression' features only."""
    with h5py.File(path, "r") as f:
        m = f["matrix"]
        n_feat, n_cell = (int(x) for x in m["shape"][:])
        X = sp.csc_matrix((m["data"][:], m["indices"][:], m["indptr"][:]), shape=(n_feat, n_cell)).T.tocsr()
        barcodes = _str(m["barcodes"][:])
        ids = np.array(_str(m["features/id"][:]))
        names = np.array(_str(m["features/name"][:]))
        types = np.array(_str(m["features/feature_type"][:])) if "feature_type" in m["features"] else None
    keep = types == "Gene Expression" if types is not None else np.ones(len(ids), bool)
    return ad.AnnData(X=X[:, keep], obs=pd.DataFrame(index=pd.Index(barcodes, name="barcode")),
                      var=pd.DataFrame({"feature_name": names[keep]}, index=pd.Index(ids[keep], name="feature_id")))


def _read_tsv(path):
    df = pd.read_csv(path, sep="\t", dtype=str, keep_default_na=False, na_values=[""])
    return df


def read_export_dir(folder):
    """The folder seurat_export.R writes: counts.h5, obs.tsv.gz, obs_levels.tsv, reductions/*.tsv.gz."""
    folder = Path(folder)
    a = read_10x_h5(folder / "counts.h5")
    obs = _read_tsv(folder / "obs.tsv.gz").set_index("barcode").reindex(a.obs_names)
    levels = _read_tsv(folder / "obs_levels.tsv") if (folder / "obs_levels.tsv").exists() else None
    for col in obs.columns:
        lev = [] if levels is None else list(levels.loc[levels["column"] == col, "level"])
        if lev:
            obs[col] = pd.Categorical(obs[col], categories=[x for x in lev if x in set(obs[col])])
        else:
            num = pd.to_numeric(obs[col], errors="coerce")
            if num.notna().sum() == obs[col].notna().sum():
                obs[col] = num
    a.obs = obs
    for p in sorted((folder / "reductions").glob("*.tsv.gz")):
        e = _read_tsv(p).set_index("barcode").reindex(a.obs_names)
        a.obsm[p.name.removesuffix(".tsv.gz")] = e[["x", "y"]].astype(float).to_numpy()
    return a


def export_seurat(rds, assay, folder):
    """Run seurat_export.R into `folder`, unless an export newer than the .rds is there already."""
    folder = Path(folder)
    if (folder / "counts.h5").exists() and (folder / "counts.h5").stat().st_mtime > Path(rds).stat().st_mtime:
        return folder
    if not shutil.which("Rscript"):
        raise SystemExit("reading a Seurat .rds needs R (Rscript) with SeuratObject >= 5 and hdf5r")
    script = Path(__file__).parent / "r" / "seurat_export.R"
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(["Rscript", str(script), str(rds), assay, str(folder)], check=True)
    return folder


def read_seurat(rds, assay, cache):
    return read_export_dir(export_seurat(rds, assay, cache))


def cluster_samples(samples, cache, resolution=0.8, dims=30, min_genes=200, max_mito=100, table=False):
    """Clusters and a UMAP for 10x count matrices deposited without the authors' (seurat_cluster.R: Seurat 5, the
    samples integrated by RPCA), into `cache`; reused while a complete run with the same inputs and settings is newer
    than the inputs. `samples`: {sample: a 10x matrix folder or .h5}; `min_genes`: one threshold, or {sample: threshold}
    (raw matrices differ in their empty droplets); `max_mito`: the largest share of mitochondrial UMIs, in %. Returns
    the export folder's AnnData, or with `table` only its cells' clusters and UMAP (for input with its own counts:
    Space Ranger sections clustered together)."""
    read = cluster_table if table else read_export_dir
    cache = Path(cache)
    each = min_genes if isinstance(min_genes, dict) else {}
    default = 200 if isinstance(min_genes, dict) else min_genes
    stamp = f"resolution {resolution}\ndims {dims}\nmin_genes {min_genes}\n" + (f"max_mito {max_mito}\n" if max_mito < 100 else "") + "".join(f"{k}\t{Path(v).resolve()}\n" for k, v in samples.items())
    done = cache / "counts.h5"
    newest = max(Path(v).stat().st_mtime for v in samples.values())
    if done.exists() and (cache / "inputs.txt").exists() and (cache / "inputs.txt").read_text() == stamp \
            and done.stat().st_mtime > newest:
        return read(cache)
    if not shutil.which("Rscript"):
        raise SystemExit("clustering 10x samples needs R (Rscript) with Seurat >= 5 and hdf5r")
    if cache.exists():
        shutil.rmtree(cache)
    cache.mkdir(parents=True)
    (cache / "samples.tsv").write_text("sample\tpath\tmin_genes\n" + "".join(
        f"{k}\t{Path(v).resolve()}\t{each.get(k, '')}\n" for k, v in samples.items()))
    script = Path(__file__).parent / "r" / "seurat_cluster.R"
    subprocess.run(["Rscript", str(script), str(cache / "samples.tsv"), str(cache), str(resolution), str(dims), str(default),
                    str(max_mito)],
                   check=True)
    (cache / "inputs.txt").write_text(stamp)
    return read(cache)


def cluster_table(cache):
    """A clustering's cells (seurat_cluster.R's export): their cluster and their place in its UMAP (x, y)."""
    cache = Path(cache)
    obs = _read_tsv(cache / "obs.tsv.gz").set_index("barcode")
    xy = _read_tsv(cache / "reductions" / "umap.tsv.gz").set_index("barcode")[["x", "y"]].astype(float)
    return obs[["seurat_clusters"]].join(xy)


def read_h5ad(path, counts_layer=None):
    """An .h5ad; counts from `counts_layer` (e.g. 'counts') or X, and 2-D obsm entries kept (X_umap -> umap)."""
    a = ad.read_h5ad(path)
    X = a.layers[counts_layer] if counts_layer else a.X
    out = ad.AnnData(X=sp.csr_matrix(X), obs=a.obs.copy(), var=pd.DataFrame(index=a.var_names.rename("feature_id")))
    out.var["feature_name"] = a.var["gene_symbols"] if "gene_symbols" in a.var else a.var_names
    for k, v in a.obsm.items():
        v = np.asarray(v)
        if v.ndim == 2 and v.shape[1] >= 2:
            out.obsm[k.removeprefix("X_")] = v[:, :2].astype(float)
    return out


def _centroid(ring):
    """Area-weighted centroid of a polygon's exterior ring (shoelace); the vertex mean for a degenerate one."""
    p = np.asarray(ring, float)
    x, y = p[:, 0], p[:, 1]
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    c = x * y1 - x1 * y
    area = c.sum() / 2
    if abs(area) < 1e-12:
        return x.mean(), y.mean()
    return ((x + x1) * c).sum() / (6 * area), ((y + y1) * c).sum() / (6 * area)


def _outlines(rings, barcodes):
    """Each cell's outline as two arrays: `offsets` (one per cell, plus one) into `xy`, the vertices in whole
    full-resolution pixels without the ring's closing vertex. A cell without a polygon has none."""
    parts = []
    for b in barcodes:
        p = np.rint(np.asarray(rings[b], float)).astype(np.int32) if b in rings else np.empty((0, 2), np.int32)
        parts.append(p[:-1] if len(p) > 1 and (p[0] == p[-1]).all() else p)
    offsets = np.zeros(len(parts) + 1, np.int32)
    offsets[1:] = np.cumsum([len(p) for p in parts])
    return {"offsets": offsets, "xy": np.concatenate(parts) if parts else np.empty((0, 2), np.int32)}


def read_spaceranger_segmented(folder, section):
    """One Visium HD section's Space Ranger 4 `segmented_outputs/`: the filtered cell matrix, cell centroids and
    outlines from cell_segmentations.geojson (full-resolution pixels), Space Ranger's graph clusters and UMAP. Cells
    are named <section>_<barcode>; uns['spatial'][section] has the scale factors, the outlines and the source paths
    of the image and the segmentation."""
    folder = Path(folder)
    a = read_10x_h5(folder / "filtered_feature_cell_matrix.h5")
    gj = folder / "cell_segmentations.geojson"
    opener = gzip.open if gj.suffix == ".gz" else open
    with opener(gj, "rt") as f:
        feats = json.load(f)["features"]
    rings = {f"cellid_{ft['properties']['cell_id']:09d}-1": ft["geometry"]["coordinates"][0] for ft in feats}
    a.obsm["spatial"] = np.array([_centroid(rings[b]) if b in rings else (np.nan, np.nan) for b in a.obs_names])
    clusters = folder / "analysis" / "clustering" / "gene_expression_graphclust" / "clusters.csv"
    if clusters.exists():
        c = pd.read_csv(clusters, dtype=str).set_index("Barcode")["Cluster"].reindex(a.obs_names)
        a.obs["spaceranger_graphclust"] = c.to_numpy()
    umap = next((folder / "analysis" / "umap").glob("*/projection.csv"), None) if (folder / "analysis" / "umap").exists() else None
    if umap:
        u = pd.read_csv(umap).set_index("Barcode").reindex(a.obs_names)
        a.obsm["umap"] = u.iloc[:, :2].to_numpy(float)
    sf = folder / "spatial" / "scalefactors_json.json"
    a.uns["spatial"] = {section: {
        "scalefactors": json.loads(sf.read_text()) if sf.exists() else {},
        "hires_image": str(folder / "spatial" / "tissue_hires_image.png"),
        "lowres_image": str(folder / "spatial" / "tissue_lowres_image.png"),
        "segmentation": str(gj),
        "outlines": _outlines(rings, a.obs_names),
    }}
    a.obs_names = [f"{section}_{b}" for b in a.obs_names]
    a.obs["section"] = section
    return a
