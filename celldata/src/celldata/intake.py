"""Getting a new dataset in: `celldata geo` downloads a GEO series' files, and `celldata init` looks at the input and
writes the first draft of its description (datasets/<id>.yaml), to be finished by hand and tested with `celldata check`.
docs/ADDING-A-DATASET.md walks through it."""
import re
import shutil
import tarfile
import urllib.request
from pathlib import Path

GEO_FTP = "https://ftp.ncbi.nlm.nih.gov/geo/series/{stub}nnn/{gse}/suppl/"
GEO_SOFT = "https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc={gse}&targ=self&form=text&view=brief"
TENX = ("barcodes.tsv.gz", "features.tsv.gz", "genes.tsv.gz", "matrix.mtx.gz")


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "celldata"}), timeout=120) as r:
        return r.read()


def fetch_geo(gse, out="data/raw/geo"):
    """A GEO series' supplementary files into <out>/<GSE>/: every file of its suppl/ folder (skipping the ones already
    there), its _RAW.tar unpacked, the samples' 10x files put into one folder per sample (arrange_10x), and the
    series' own description saved as series.txt. Returns the folder."""
    gse = gse.upper()
    if not re.fullmatch(r"GSE\d+", gse):
        raise SystemExit(f"{gse}: a GEO series accession looks like GSE123456")
    folder = Path(out) / gse
    folder.mkdir(parents=True, exist_ok=True)
    base = GEO_FTP.format(stub=gse[:-3] or "GSE", gse=gse)
    names = sorted(set(re.findall(r'href="([^"/?][^"/]*)"', _get(base).decode())))
    for name in names:
        dest = folder / name
        if dest.exists():
            print(f"  have {name}")
            continue
        print(f"  downloading {name}")
        with urllib.request.urlopen(base + name, timeout=600) as r, open(dest.with_suffix(dest.suffix + ".part"), "wb") as f:
            shutil.copyfileobj(r, f)
        dest.with_suffix(dest.suffix + ".part").rename(dest)
    for tar in folder.glob("*_RAW.tar"):
        with tarfile.open(tar) as t:
            t.extractall(folder, filter="data")
    try:
        (folder / "series.txt").write_bytes(_get(GEO_SOFT.format(gse=gse)))
    except OSError as e:  # the files are what matters
        print(f"  the series' description could not be fetched ({e})")
    samples = arrange_10x(folder)
    print(f"{gse}: {len(names)} files in {folder}" + (f"; 10x samples: {', '.join(samples)}" if samples else ""))
    return folder


def arrange_10x(folder):
    """GEO names a sample's 10x files GSM1234_<sample>_barcodes.tsv.gz (and so on): link each sample's three files
    into <folder>/<sample>/ under the names 10x readers expect. Returns the samples found (also the .h5 ones, which
    stay where they are)."""
    folder = Path(folder)
    found = {}
    for f in sorted(folder.iterdir()):
        m = re.fullmatch(r"(GSM\d+)_?(.*?)[_.]?(" + "|".join(re.escape(t) for t in TENX) + ")", f.name)
        if f.is_file() and m:
            found.setdefault(_slug(m[2]) or m[1], {})[m[3]] = f
    for sample, files in found.items():
        if "matrix.mtx.gz" not in files or "barcodes.tsv.gz" not in files:
            continue
        d = folder / sample
        d.mkdir(exist_ok=True)
        for kind, f in files.items():
            dest = d / ("features.tsv.gz" if kind == "genes.tsv.gz" else kind)
            if not dest.exists():
                dest.symlink_to(Path("..") / f.name)
    return sorted(found) + sorted(_slug(re.sub(r"^GSM\d+_", "", f.stem)) for f in folder.glob("*.h5"))


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def _series(folder):
    """What GEO says about the series (series.txt, from fetch_geo): its accession, title and summary."""
    f = Path(folder) / "series.txt"
    out = {}
    if f.is_file():
        for line in f.read_text(errors="replace").splitlines():
            m = re.match(r"!Series_(geo_accession|title|summary|pubmed_id) = (.*)", line)
            if m:
                out[m[1]] = (out.get(m[1], "") + " " + m[2]).strip()
    return out


SAMPLE = re.compile(r"sample|orig\.?ident|fish|replicate|donor|individual|animal|library|batch", re.I)
LABEL = re.compile(r"cell.?type|annotation|cluster|label|leiden|louvain|ident", re.I)


def _look_h5ad(path):
    """An .h5ad's cells, columns, layouts and gene IDs, read without loading its matrix."""
    import anndata as ad
    import numpy as np
    a = ad.read_h5ad(path, backed="r")
    cols = {}
    for c in a.obs.columns:
        n = a.obs[c].nunique()
        if 1 < n <= 200 and (a.obs[c].dtype.name in ("category", "object", "bool", "string") or n <= 60):
            cols[c] = [str(x) for x in (a.obs[c].cat.categories if a.obs[c].dtype.name == "category" else sorted(a.obs[c].dropna().unique()))]
    def integers(x):
        v = np.asarray(x[:200].todense() if hasattr(x[:200], "todense") else x[:200]).ravel()
        v = v[v != 0][:5000]
        return bool(len(v)) and bool(np.all(np.mod(v, 1) == 0))
    layers = [k for k in a.layers if integers(a.layers[k])]
    facts = {"cells": a.n_obs, "features": a.n_vars, "columns": cols, "obsm": [k for k in a.obsm],
             "ids": [str(x) for x in a.var_names[:200]], "counts_in_x": integers(a.X), "count_layers": layers}
    a.file.close()
    return facts


def _feature_ids(sample, n=200):
    """The first feature IDs of a 10x sample (a matrix folder or an .h5), to tell what kind they are."""
    import gzip
    try:
        if sample.is_dir():
            with gzip.open(sample / "features.tsv.gz", "rt") as f:
                return [line.split("\t")[0].removeprefix("gene:") for _, line in zip(range(n), f)]
        import h5py
        with h5py.File(sample) as f:
            return [x.decode().removeprefix("gene:") for x in f["matrix/features/id"][:n]]
    except (OSError, KeyError):
        return []


def _id_kind(ids):
    if not ids:
        return "unknown"
    share = lambda rx: sum(bool(re.match(rx, i)) for i in ids) / len(ids)  # noqa: E731
    if share(r"^ENS[A-Z]*G\d+") > 0.5:
        return "Ensembl gene IDs"
    if share(r"^(LOC)?\d+$") > 0.5:
        return "NCBI GeneIDs"
    return "gene symbols (LOC IDs among them map by their number)"


def describe(path):
    """What the input at `path` is: its format, the yaml's `input` block, and what could be read from it."""
    p = Path(path)
    if p.is_file() and p.suffix == ".h5ad":
        f = _look_h5ad(p)
        layer = None if f["counts_in_x"] else next(iter(f["count_layers"]), None)
        inp = {"format": "h5ad", "file": p.name} | ({"counts_layer": layer} if layer else {})
        return {"folder": p.parent, "input": inp, **f,
                "problems": [] if f["counts_in_x"] or layer else ["no raw counts found: X and the layers hold decimals; ask for the counts"]}
    if p.is_file() and p.suffix.lower() == ".rds":
        return {"folder": p.parent, "input": {"format": "seurat_rds", "file": p.name, "assay": "RNA"}, "columns": {}, "obsm": [],
                "problems": ["a Seurat object is opened only by the build (in R): fill in the columns from the object's meta.data"]}
    if p.is_file() and p.suffix == ".h5":
        return {"folder": p.parent, "input": {"format": "10x_h5", "file": p.name}, "columns": {}, "obsm": [], "problems": []}
    if p.is_dir():
        seg = sorted(d.parent for d in p.glob("**/segmented_outputs") if d.is_dir())
        if seg:
            secs = {(s.name if s != p else "section1"): str((s / "segmented_outputs").relative_to(p)) for s in seg}
            return {"folder": p, "input": {"format": "spaceranger_segmented", "sections": secs}, "columns": {}, "obsm": ["spatial"],
                    "problems": [], "sample": {"section": True, "order": list(secs)}}
        arrange_10x(p)
        samples = {d.name: d.name for d in sorted(p.iterdir()) if d.is_dir() and (d / "matrix.mtx.gz").exists()}
        samples |= {_slug(re.sub(r"^GSM\d+_", "", f.stem)): f.name for f in sorted(p.glob("*.h5"))}
        if samples:
            return {"folder": p, "input": {"format": "10x_samples", "samples": samples, "clustering": {"resolution": 0.8, "dims": 30, "min_genes": 200}},
                    "columns": {}, "obsm": ["umap"], "problems": [], "sample": {"column": "sample", "order": list(samples)},
                    "ids": _feature_ids(p / next(iter(samples.values()))),
                    "labels": [{"name": "clusters", "column": "seurat_clusters"}], "series": _series(p)}
    raise SystemExit(f"{path}: not an .h5ad, a Seurat .rds, a 10x .h5, a folder of 10x samples or Space Ranger outputs")


def _yaml(v):
    import yaml
    text = yaml.safe_dump(v, default_flow_style=True, width=1000, sort_keys=False, allow_unicode=True).strip()
    return text.removesuffix("...").strip()  # a bare string is dumped with the document's end mark


def init(path, id=None, out="celldata/datasets", submissions="data/submissions", force=False):
    """Write datasets/<id>.yaml for the input at `path`, with what could be read from it filled in and the rest marked
    TODO, and link the input's folder as <submissions>/<id> (where check and build look). Returns the yaml's path."""
    d = describe(path)
    series = d.get("series") or {}
    id = id or _slug(series.get("geo_accession") or Path(path).stem.replace(".", "-"))
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", id):
        raise SystemExit(f"{id}: an id is lower-case letters, digits and hyphens (tissue-topic-author-year, say)")
    dest = Path(out) / f"{id}.yaml"
    if dest.exists() and not force:
        raise SystemExit(f"{dest} is already there (--force overwrites it)")
    cols = d["columns"]
    sample = d.get("sample") or next(({"column": c} for c in cols if SAMPLE.search(c)), None)
    labels = d.get("labels") or [{"name": "cell_type" if re.search("type|annot", c, re.I) else c.lower().replace(".", "_"), "column": c}
                                 for c in cols if LABEL.search(c) and c != (sample or {}).get("column")]
    used = {(sample or {}).get("column")} | {lab["column"] for lab in labels}
    conditions = {c.lower().replace(".", "_"): {"column": c, "order": v} for c, v in cols.items() if c not in used and len(v) <= 12}
    emb = {k.removeprefix("X_"): k.removeprefix("X_") for k in d["obsm"] if k not in ("spatial",) and "pca" not in k.lower()}
    todo = "TODO"
    lines = [
        f"# {series.get('title') or todo + ': what the dataset is, in a line'}",
        f"# The files: {('GEO ' + series['geo_accession'] + ', ') if series.get('geo_accession') else ''}read from {submissions}/{id}/.",
        "# Drafted by `celldata init`: finish the lines marked TODO, then `celldata check` this file.",
        f"id: {id}", "version: 1", "status: provisional",
        f"title: {_yaml(series.get('title') or todo + ' (species, tissue, what was done, technology)')}",
        "description: >-", f"  {series.get('summary') or todo + ': two or three sentences on the animals, the design and how the cells were prepared.'}",
        "species: Salmo salar",
        f"technology: {todo}  # 10x Genomics Chromium 3' v3.1, say",
        f"unit: {'segmented_cell' if d['input']['format'] == 'spaceranger_segmented' else todo + '  # cell or nucleus'}",
        f"tissue: [{todo}]", f"stage: [{todo}]  # egg, alevin, fry, parr, smolt, post-smolt, adult",
        f"reference: {{assembly: Ssal_v3.1, annotation: {todo}}}  # what the reads were counted against; the IDs look like {_id_kind(d.get('ids'))}",
        f"input: {_yaml(d['input'])}",
        f"sample: {_yaml(sample) if sample else todo + '  # {column: <the column naming each fish or library>}'}",
    ]
    if conditions:
        lines += ["conditions:  # keep the ones that are part of the design; `ordinal: true` for timepoints and stages"] + \
                 [f"  {k}: {_yaml(v)}" for k, v in conditions.items()]
    else:
        lines += [f"# conditions:  # {todo} if there is a design: name: {{by_sample: {{<sample>: <level>}}, order: [...]}}"]
    lines += ["labels:"] + [f"  - {_yaml(lab)}" for lab in labels] if labels else \
        [f"# labels:  # {todo}: - {{name: cell_type, column: <the column with the authors' cell types>}}"]
    if any(lab["name"] == "cell_type" for lab in labels):
        lines += ["primary_label_set: cell_type"]
    lines += [f"embeddings: {_yaml(emb)}"] if emb else []
    lines += [f"publication: {{doi: {todo}}}" + (f"  # PubMed {series['pubmed_id']}" if series.get("pubmed_id") else "  # or leave the line out"),
              f"raw_reads: {('GEO ' + series['geo_accession']) if series.get('geo_accession') else todo}",
              f"licence: {todo}  # CC-BY-4.0, say; every dataset here is public",
              f"contact: {todo}"]
    for prob in d["problems"]:
        lines.insert(3, f"# NOTE: {prob}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(lines) + "\n")
    link = Path(submissions) / id
    if not link.exists():
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(Path(d["folder"]).resolve())
    return dest, d
