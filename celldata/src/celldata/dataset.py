"""A dataset: its description (celldata/datasets/<id>.yaml, the contract of PLAN 4) and its cells.

`load` reads the input files into one AnnData of raw counts with the standard cell columns:
  sample                    the biological sample (fish, replicate or section): required
  <condition>               one column per entry of `conditions` (ordered categories)
  <label set>               one column per entry of `labels`, plus `spaceranger_graphclust` for Space Ranger input
`check` adds the gene mapping and returns a report of facts, warnings and errors; `celldata build` refuses errors.
"""
import re
from pathlib import Path

import anndata as ad
import numpy as np
import pandas as pd
import yaml

from . import readers
from .util import settings

REQUIRED = ["id", "title", "species", "technology", "unit", "tissue", "stage", "reference", "input", "sample",
            "licence", "contact"]
UNITS = ["cell", "nucleus", "spot", "bin", "segmented_cell"]
FORMATS = ["h5ad", "seurat_rds", "10x_h5", "export_dir", "spaceranger_segmented", "10x_samples"]


def load_spec(path):
    spec = yaml.safe_load(Path(path).read_text())
    spec.setdefault("version", 1)
    return spec


def spec_errors(spec):
    err = [f"missing `{k}`" for k in REQUIRED if not spec.get(k)]
    if spec.get("unit") and spec["unit"] not in UNITS:
        err.append(f"unit must be one of {UNITS}")
    fmt = (spec.get("input") or {}).get("format")
    if fmt not in FORMATS:
        err.append(f"input.format must be one of {FORMATS}")
    ref = spec.get("reference") or {}
    for k in ("assembly", "annotation"):
        if not ref.get(k):
            err.append(f"missing `reference.{k}`")
    if spec.get("id") and not re.match(r"^[a-z0-9][a-z0-9-]*$", spec["id"]):
        err.append("id: lower-case letters, digits and hyphens only")
    for lab in spec.get("labels") or []:
        if not lab.get("name") or not (lab.get("column") or lab.get("csv")):
            err.append(f"labels: each label set needs a `name` and a `column` or `csv` ({lab})")
    return err


def _read_input(spec, src, cache):
    inp = spec["input"]
    fmt = inp["format"]
    if fmt == "h5ad":
        return readers.read_h5ad(src / inp["file"], inp.get("counts_layer"))
    if fmt == "seurat_rds":
        return readers.read_seurat(src / inp["file"], inp.get("assay", "RNA"), cache / spec["id"] / "seurat_export")
    if fmt == "10x_h5":
        return readers.read_10x_h5(src / inp["file"])
    if fmt == "export_dir":
        return readers.read_export_dir(src / inp["file"])
    if fmt == "10x_samples":  # count matrices without the authors' clusters: we cluster them (readers.cluster_samples)
        c = inp.get("clustering") or {}
        return readers.cluster_samples({k: src / v for k, v in inp["samples"].items()}, cache / spec["id"] / "clustering",
                                       c.get("resolution", 0.8), c.get("dims", 30), c.get("min_genes", 200),
                                       c.get("max_mito", 100))
    # spaceranger_segmented: one folder per section, concatenated (the sections must share their features)
    parts = [readers.read_spaceranger_segmented(src / folder, section) for section, folder in inp["sections"].items()]
    for p in parts[1:]:
        if not p.var_names.equals(parts[0].var_names):
            raise SystemExit("the sections' feature lists differ: build them as separate datasets")
    a = ad.concat(parts, join="outer", merge="first", uns_merge="unique")
    a.var = parts[0].var.copy()
    a.uns["spatial"] = {k: v for p in parts for k, v in p.uns["spatial"].items()}
    a.obs["spaceranger_graphclust"] = (a.obs["section"].astype(str) + ":" + a.obs["spaceranger_graphclust"].astype(str)).where(
        a.obs["spaceranger_graphclust"].notna())
    c = inp.get("clustering")
    if c:  # the sections clustered together (Space Ranger clusters each on its own): one set of clusters, one UMAP
        t = readers.cluster_samples({s: src / f / "filtered_feature_cell_matrix.h5" for s, f in inp["sections"].items()},
                                    cache / spec["id"] / "clustering", c.get("resolution", 0.8), c.get("dims", 30),
                                    c.get("min_genes", 200), c.get("max_mito", 100), table=True).reindex(a.obs_names)
        a.obs["seurat_clusters"] = t["seurat_clusters"].to_numpy()  # none for the cells under `min_genes`
        a.obsm["umap"] = t[["x", "y"]].to_numpy(float)
    return a


def _names(spec_names, src):
    """A {old: new} mapping from a dict or a two-column TSV (old, new; with a header)."""
    if spec_names is None:
        return None
    if isinstance(spec_names, dict):
        return {str(k): str(v) for k, v in spec_names.items()}
    df = pd.read_csv(src / spec_names, sep="\t", dtype=str)
    return dict(zip(df.iloc[:, 0], df.iloc[:, 1]))


def _natural(x):
    return [(0, int(t), "") if t.isdigit() else (1, 0, t) for t in re.split(r"(\d+)", str(x)) if t]


def _categorical(values, order=None):
    """Ordered categories: `order` first, then the rest in natural order (2 before 10)."""
    s = pd.Series(values, dtype="object").where(pd.notna(values), None)
    present = [x for x in pd.unique(s.dropna())]
    order = [str(x) for x in order or []]
    cats = [x for x in order if x in set(present)] + sorted((x for x in present if x not in set(order)), key=_natural)
    return pd.Categorical(s, categories=cats)


def _from_csv(obs_names, lab, src):
    """A label set from CSV files keyed by barcode, as Loupe Browser exports a category (Barcode,<category>): one
    file, or one per section ({section: file}) for Space Ranger input, whose cells are named <section>_<barcode>.
    `column` picks the category when a file has several; cells missing from the files get no label."""
    files = lab["csv"] if isinstance(lab["csv"], dict) else {"": lab["csv"]}
    found = {}
    for section, f in files.items():
        df = pd.read_csv(src / f, dtype=str, keep_default_na=False, na_values=[""])
        col = lab.get("column") or df.columns[1]
        prefix = f"{section}_" if section else ""
        found.update(zip(prefix + df[df.columns[0]], df[col]))
    return pd.Series([found.get(b) for b in obs_names], index=obs_names, dtype="object")


def _column(col, spec, src):
    """A label or condition column as strings, renamed by `names`, with its order: `order`, else the source column's
    own order (a factor's levels, or natural order) carried through the renaming."""
    vals = col.astype("object").map(lambda x: None if pd.isna(x) else str(x))
    if isinstance(col.dtype, pd.CategoricalDtype):
        src_order = [str(x) for x in col.cat.categories]
    else:
        src_order = sorted(pd.unique(vals.dropna()), key=_natural)
    names = _names(spec.get("names"), src)
    if names:
        vals = vals.map(lambda x: names.get(x, x) if x is not None else None)
        src_order = list(dict.fromkeys(names.get(x, x) for x in src_order))
    return _categorical(vals.to_numpy(), spec.get("order") or src_order)


def load(spec, src, cache):
    """The dataset's cells: counts plus the standard columns (module docstring). `src` holds the input files."""
    src, cache = Path(src), Path(cache)
    a = _read_input(spec, src, cache)
    obs = a.obs
    std = pd.DataFrame(index=a.obs_names)

    s = spec["sample"]
    if s.get("column"):
        std["sample"] = obs[s["column"]].astype(str).to_numpy()
    elif s.get("from_barcode"):
        std["sample"] = pd.Series(a.obs_names, index=a.obs_names).str.extract(s["from_barcode"])[0].to_numpy()
    elif s.get("section"):
        std["sample"] = obs["section"].astype(str).to_numpy()
    std["sample"] = _categorical(std["sample"].to_numpy(), s.get("order"))

    for name, c in (spec.get("conditions") or {}).items():
        if c.get("by_sample"):
            vals = std["sample"].astype(str).map({str(k): v for k, v in c["by_sample"].items()})
            std[name] = _categorical(vals.to_numpy(), c.get("order"))
        else:
            std[name] = _column(obs[c["column"]], c, src)

    label_sets = []
    if "spaceranger_graphclust" in obs:
        std["spaceranger_graphclust"] = _categorical(obs["spaceranger_graphclust"].to_numpy())
        label_sets.append("spaceranger_graphclust")
    for lab in spec.get("labels") or []:
        values = _from_csv(a.obs_names, lab, src) if lab.get("csv") else obs[lab["column"]]
        std[lab["name"]] = _column(values, lab, src)
        label_sets.append(lab["name"])
    if "section" in obs:
        std["section"] = _categorical(obs["section"].astype(str).to_numpy(), list(spec["input"].get("sections") or []))

    embeddings = {}
    for out_name, src_name in (spec.get("embeddings") or {k: k for k in a.obsm if k != "spatial"}).items():
        if src_name in a.obsm:
            embeddings[out_name] = np.asarray(a.obsm[src_name], float)[:, :2]
    out = ad.AnnData(X=a.X.tocsr(), obs=std, var=a.var.copy())
    for k, v in embeddings.items():
        out.obsm[k] = v
    if "spatial" in a.obsm:
        out.obsm["spatial"] = np.asarray(a.obsm["spatial"], float)
    out.uns["label_sets"] = label_sets
    out.uns["conditions"] = list((spec.get("conditions") or {}).keys())
    if "spatial" in a.uns:
        out.uns["spatial"] = a.uns["spatial"]
    return out


def check(spec, src, cache, genes):
    """(cells, report): the cells with their gene mapping in var, and a report {facts, warnings, errors}."""
    errors = spec_errors(spec)
    if errors:
        return None, {"facts": {}, "warnings": [], "errors": errors}
    a = load(spec, src, cache)
    facts, warnings = {}, []
    X = a.X
    facts["cells"], facts["features"] = a.n_obs, a.n_vars
    integer = bool(np.all(np.mod(X.data[: 1_000_000], 1) == 0)) and (X.data.min() >= 0 if X.nnz else True)
    facts["counts_are_integers"] = integer
    if not integer:
        errors.append("the counts are not non-negative integers: point `input` at raw counts (not normalised, "
                      "integrated or SCT values)")
    if a.obs["sample"].isna().any():
        errors.append(f"{int(a.obs['sample'].isna().sum())} cells have no sample")
    facts["samples"] = {str(k): int(v) for k, v in a.obs["sample"].value_counts(sort=False).items()}
    for c in a.uns["conditions"]:
        facts.setdefault("conditions", {})[c] = {str(k): int(v) for k, v in a.obs[c].value_counts(sort=False).items()}
        if a.obs[c].isna().any():
            warnings.append(f"condition {c}: {int(a.obs[c].isna().sum())} cells have no value")
    for ls in a.uns["label_sets"]:
        facts.setdefault("label_sets", {})[ls] = len(a.obs[ls].cat.categories)
        if a.obs[ls].isna().any():
            warnings.append(f"label set {ls}: {int(a.obs[ls].isna().sum())} cells have no label")
    if not a.uns["label_sets"]:
        warnings.append("no labels: give cluster or cell type labels (`labels`) for markers and pseudobulk by label")
    facts["embeddings"] = [k for k in a.obsm if k != "spatial"]
    if not facts["embeddings"]:
        warnings.append("no 2-D embedding: the explorer will have only the spatial view (if any)")
    if "spatial" in a.obsm:
        facts["spatial_sections"] = [str(x) for x in a.obs["section"].cat.categories]
        missing = int(np.isnan(a.obsm["spatial"][:, 0]).sum())
        if missing:
            warnings.append(f"{missing} cells have no position (no polygon in the segmentation)")

    detected = np.asarray((X > 0).sum(axis=0)).ravel()
    keys, symbols, labels, hows = genes.map(list(a.var_names), list(a.var["feature_name"]))
    a.var["key"], a.var["symbol"], a.var["label"], a.var["how"] = keys, symbols, labels, hows
    a.var["n_cells_detected"] = detected
    expressed = detected > 0
    how = pd.Series(hows)[expressed].value_counts()
    facts["gene_mapping"] = {str(k): int(v) for k, v in how.items()}
    mapped = float(np.mean(pd.Series(keys)[expressed].notna())) if expressed.any() else 0.0
    facts["expressed_features_mapped"] = round(mapped, 4)
    geneid = pd.Series(keys)[expressed].str.fullmatch(r"\d+").fillna(False)
    facts["expressed_features_with_geneid"] = round(float(geneid.mean()) if expressed.any() else 0.0, 4)
    if mapped < settings()["min_mapped_share"]:
        errors.append(f"only {mapped:.0%} of the expressed features map to a gene key (genes release "
                      f"{genes.manifest['version']}): check `reference` and the feature IDs")
    dup = pd.Series(keys)[pd.Series(keys).notna()].duplicated().sum()
    if dup:
        warnings.append(f"{int(dup)} features share a gene key with another feature (kept apart, joined by key)")
    return a, {"facts": facts, "warnings": warnings, "errors": errors}
