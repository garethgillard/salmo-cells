"""The atlas (P4): the cell type vocabulary, each dataset's labels mapped to its terms, and the markers.

The sources are files in the repository (celldata/atlas/; changed by pull request and reviewed by G):
  celltypes.yaml            the vocabulary: terms as lineage -> type -> subtype, linked to CL and ZFA
  crosswalk/<dataset>.tsv   each dataset's labels -> terms: the match, the status, the markers found in the data
  markers.tsv               curated (canonical) markers, each with a DOI and an evidence type (CAS's rules)

`check` tests them against the published datasets of a data root. `build` makes an atlas release:
  atlas/<version>/  manifest.json  SHA256SUMS  terms.parquet  crosswalk.parquet  curated_markers.parquet
                    computed_markers.parquet  cas/<dataset>.cas.json (each dataset's annotation, Cell Annotation Schema)
`from_cas` reads a CAS file (from CAP, say) back into crosswalk rows.
"""
import io
import json
import re
import shutil
from pathlib import Path

import duckdb
import pandas as pd
import yaml

from . import __version__
from .build import write_parquet
from .util import lit, sha256sums, today

MATCH = ("exact", "broader", "narrower", "uncertain")  # the term against the label: the term is broader than it...
STATUS = ("suggested", "reviewed")  # a mapping by Claude or a tool is suggested until G reviews it
TERM_STATUS = ("provisional", "reviewed")
EVIDENCE = ("salmonid_in_situ", "salmonid_ihc", "teleost_literature", "zebrafish_homology", "mammal_homology")
CROSSWALK = ["label_set", "label", "term", "match", "status", "markers", "rationale", "source", "curator", "date"]
MARKERS = ["term", "key", "symbol", "direction", "evidence", "doi", "note", "curator", "date"]
COMPUTED_FROM = ("exact", "broader", "narrower")  # the cells of an uncertain mapping don't inform the term's markers
MIN_SHARE = 0.5  # a computed marker of a term in a dataset: a marker of at least half the labels mapped to it
CAS_VERSION = "1.1.0"


def default_dir():
    return Path(__file__).resolve().parents[2] / "atlas"


def _read_tsv(path):
    """A TSV whose leading lines starting with # are comments."""
    lines = [x for x in Path(path).read_text().splitlines() if not x.startswith("#")]
    return pd.read_csv(io.StringIO("\n".join(lines) + "\n"), sep="\t", dtype=str, keep_default_na=False)


def load(folder=None):
    folder = Path(folder or default_dir())
    voc = yaml.safe_load((folder / "celltypes.yaml").read_text())
    terms = pd.DataFrame(voc["terms"])
    for c in ("parent", "cl", "zfa", "definition", "status"):
        terms[c] = terms[c].fillna("") if c in terms else ""
    terms["synonyms"] = terms["synonyms"].apply(lambda s: list(s) if isinstance(s, list) else []) if "synonyms" in terms else [[]] * len(terms)
    parts = [_read_tsv(f).assign(dataset=f.stem) for f in sorted((folder / "crosswalk").glob("*.tsv"))]
    crosswalk = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=CROSSWALK + ["dataset"])
    markers = _read_tsv(folder / "markers.tsv") if (folder / "markers.tsv").exists() else pd.DataFrame(columns=MARKERS)
    return {"version": voc.get("version"), "terms": terms, "crosswalk": crosswalk, "markers": markers, "folder": folder}


def hierarchy(terms):
    """({term: its lineage}, {term: its level, 1 for a lineage}, errors): a term's chain of parents up to a lineage."""
    parent = dict(zip(terms["id"], terms["parent"]))
    lineage, level, errors = {}, {}, []
    for t in terms["id"]:
        chain = [t]
        while parent.get(chain[-1]):
            p = parent[chain[-1]]
            if p in chain:
                errors.append(f"term {t}: its parents loop ({' -> '.join(chain + [p])})")
                break
            if p not in parent:
                break  # reported by check
            chain.append(p)
        lineage[t], level[t] = chain[-1], len(chain)
    return lineage, level, errors


def latest_datasets(root):
    cat = json.loads((Path(root) / "catalog.json").read_text())
    return {d["id"]: d for d in cat["datasets"] if d.get("latest")}


def _genes_release(root):
    found = sorted(Path(root).glob("genes/*/manifest.json"))
    return found[-1].parent if found else None


def check(atlas, root):
    """{errors, warnings, facts} for the atlas sources against the published datasets of `root`."""
    errors, warnings = [], []
    T, X, M = atlas["terms"], atlas["crosswalk"], atlas["markers"]
    ids = list(T["id"])
    for t in sorted({t for t in ids if ids.count(t) > 1}):
        errors.append(f"term {t}: more than one term has this id")
    for _, t in T.iterrows():
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", str(t["id"])):
            errors.append(f"term {t['id']}: ids are lower-case words joined by hyphens")
        if t["parent"] and t["parent"] not in ids:
            errors.append(f"term {t['id']}: no term {t['parent']} (its parent)")
        for k, pat in (("cl", r"CL:\d{7}"), ("zfa", r"ZFA:\d{7}")):
            if t[k] and not re.fullmatch(pat, t[k]):
                errors.append(f"term {t['id']}: {k} {t[k]} is not an {k.upper()} id")
        if t["status"] not in TERM_STATUS:
            errors.append(f"term {t['id']}: status must be one of {TERM_STATUS}")
        if not t["definition"]:
            warnings.append(f"term {t['id']}: no definition")
    _, level, loops = hierarchy(T)
    errors += loops
    errors += [f"term {t}: {n} levels deep (lineage -> type -> subtype is three)" for t, n in level.items() if n > 3]

    latest = latest_datasets(root)
    for ds, rows in X.groupby("dataset"):
        where = f"crosswalk/{ds}.tsv"
        if ds not in latest:
            errors.append(f"{where}: no published dataset {ds}")
            continue
        m = json.loads((Path(root) / latest[ds]["path"] / "manifest.json").read_text())
        keys = set(duckdb.sql(f"SELECT key FROM read_parquet({lit(Path(root) / latest[ds]['path'] / 'var.parquet')}) "
                              "WHERE key IS NOT NULL").df()["key"])
        for i, r in rows.iterrows():
            at = f"{where}: {r['label_set']} / {r['label']}"
            if r["term"] not in ids:
                errors.append(f"{at}: no term {r['term']}")
            if r["match"] not in MATCH:
                errors.append(f"{at}: match must be one of {MATCH}")
            if r["status"] not in STATUS:
                errors.append(f"{at}: status must be one of {STATUS}")
            labels = m["label_sets"].get(r["label_set"])
            if labels is None:
                errors.append(f"{at}: the dataset has no label set {r['label_set']}")
            elif r["label"] not in labels:
                errors.append(f"{at}: the label set has no such label")
            bad = [k for k in r["markers"].split(",") if k and k not in keys]
            if bad:
                errors.append(f"{at}: marker keys not in the dataset: {', '.join(bad)}")
        dup = rows[rows.duplicated(["label_set", "label"])]
        errors += [f"{where}: {r['label_set']} / {r['label']} is mapped twice" for _, r in dup.iterrows()]
        for ls in rows["label_set"].unique():
            missing = [lab for lab in m["label_sets"].get(ls, {}) if lab not in set(rows.loc[rows["label_set"] == ls, "label"])]
            if missing:
                warnings.append(f"{where}: {len(missing)} labels of {ls} have no term ({', '.join(missing[:5])})")
    for ds in sorted(set(latest) - set(X["dataset"])):
        warnings.append(f"dataset {ds}: no crosswalk (atlas/crosswalk/{ds}.tsv)")

    gr = _genes_release(root)
    gene_keys = set(duckdb.sql(f"SELECT key FROM read_parquet({lit(gr / 'genes.parquet')})").df()["key"]) if gr else None
    for _, r in M.iterrows():
        at = f"markers.tsv: {r['term']} / {r['symbol'] or r['key']}"
        if r["term"] not in ids:
            errors.append(f"{at}: no term {r['term']}")
        if r["evidence"] not in EVIDENCE:
            errors.append(f"{at}: evidence must be one of {EVIDENCE}")
        if not re.fullmatch(r"10\.\d{4,9}/\S+", r["doi"]):
            errors.append(f"{at}: a curated marker needs a DOI (10.xxxx/...)")
        if r["direction"] not in ("+", "-"):
            errors.append(f"{at}: direction must be + or -")
        if gene_keys is not None and r["key"] not in gene_keys:
            errors.append(f"{at}: no gene key {r['key']} in genes release {gr.name}")
    facts = {"terms": len(T), "lineages": int((T["parent"] == "").sum()), "mapped_labels": len(X),
             "reviewed": int((X["status"] == "reviewed").sum()), "suggested": int((X["status"] == "suggested").sum()),
             "curated_markers": len(M), "datasets": sorted(X["dataset"].unique())}
    return {"errors": errors, "warnings": warnings, "facts": facts}


def _ancestor_with(terms, term, field):
    """The nearest term, from `term` up, that has `field` set (e.g. a CL link)."""
    row = terms.set_index("id")
    t = term
    while t:
        if row.at[t, field]:
            return t
        t = row.at[t, "parent"]
    return None


def computed_markers(atlas, root):
    """For each term and dataset: the genes that are markers (the dataset's markers.parquet) of at least MIN_SHARE of
    the labels mapped to the term (COMPUTED_FROM matches), with their mean log2 fold change and shares; n_datasets
    counts the datasets where a gene is one."""
    latest, out = latest_datasets(root), []
    X = atlas["crosswalk"][atlas["crosswalk"]["match"].isin(COMPUTED_FROM)]
    for ds, rows in X.groupby("dataset"):
        rel = Path(root) / latest[ds]["path"]
        mk = duckdb.sql(f"SELECT label_set, label, key, log2fc, pct_in, pct_out, rank FROM read_parquet({lit(rel / 'markers.parquet')}) "
                        "WHERE key IS NOT NULL AND key <> ''").df()
        for (ls, term), labels in rows.groupby(["label_set", "term"]):
            sub = mk[(mk["label_set"] == ls) & mk["label"].isin(labels["label"])]
            if sub.empty:
                continue
            g = sub.groupby("key").agg(n_labels=("label", "nunique"), log2fc=("log2fc", "mean"), pct_in=("pct_in", "mean"),
                                       pct_out=("pct_out", "mean"), best_rank=("rank", "min")).reset_index()
            g["share"] = g["n_labels"] / len(labels)
            g = g[g["share"] >= MIN_SHARE]
            out.append(g.assign(term=term, dataset=ds, version=str(latest[ds]["version"]), label_set=ls, labels=len(labels)))
    cols = ["term", "key", "dataset", "version", "label_set", "labels", "n_labels", "share", "log2fc", "pct_in", "pct_out",
            "best_rank", "n_datasets"]
    if not out:
        return pd.DataFrame(columns=cols)
    df = pd.concat(out, ignore_index=True)
    df["n_datasets"] = df.groupby(["term", "key"])["dataset"].transform("nunique").astype("int32")
    for c in ("labels", "n_labels", "best_rank"):
        df[c] = df[c].astype("int32")
    for c in ("share", "log2fc", "pct_in", "pct_out"):
        df[c] = df[c].astype("float32")
    return df.sort_values(["term", "n_datasets", "share", "log2fc"], ascending=[True, False, False, False])[cols]


def to_cas(atlas, root, dataset):
    """A dataset's mapped labels as a Cell Annotation Schema document (CAS 1.1: labelsets and annotations; terms without
    a CL link carry their nearest ancestor's, and the atlas term in author_annotation_fields)."""
    T = atlas["terms"].set_index("id")
    latest = latest_datasets(root)[dataset]
    rel = Path(root) / latest["path"]
    m = json.loads((rel / "manifest.json").read_text())
    names = dict(duckdb.sql(f"SELECT key, any_value(coalesce(nullif(feature_name, ''), feature_id)) FROM read_parquet({lit(rel / 'var.parquet')}) "
                            "WHERE key IS NOT NULL GROUP BY key").fetchall())
    canon = atlas["markers"][atlas["markers"]["direction"] == "+"].groupby("term")["symbol"].apply(list).to_dict()
    rows = atlas["crosswalk"][atlas["crosswalk"]["dataset"] == dataset]
    annotations = []
    for _, r in rows.iterrows():
        cl_term = _ancestor_with(atlas["terms"], r["term"], "cl")
        dois = sorted(set(re.findall(r"10\.\d{4,9}/[^\s);,]+", r["source"] + " " + r["rationale"])))
        annotations.append({
            "labelset": r["label_set"], "cell_label": r["label"], "cell_fullname": r["label"],
            "cell_ontology_term_id": T.at[cl_term, "cl"] if cl_term else None,
            "cell_ontology_term": T.at[cl_term, "name"] if cl_term else None,
            "rationale": r["rationale"], "rationale_dois": dois,
            "marker_gene_evidence": [names.get(k, k) for k in r["markers"].split(",") if k],
            "canonical_marker_genes": canon.get(r["term"], []),
            "author_annotation_fields": {"salmo_cells_term": r["term"], "salmo_cells_term_name": T.at[r["term"], "name"],
                                         "match": r["match"], "status": r["status"], "curator": r["curator"],
                                         "date": r["date"], "n_cells": str(m["label_sets"][r["label_set"]].get(r["label"], 0))},
        })
    labelsets = [{"name": ls, "description": f"{ls} of {dataset} version {latest['version']}", "rank": i,
                  "annotation_method": "manual"} for i, ls in enumerate(rows["label_set"].unique())]
    return {"matrix_file_id": f"salmo-cells:{dataset}/{latest['version']}", "title": m["metadata"].get("title"),
            "cellannotation_schema_version": CAS_VERSION, "cellannotation_timestamp": today(),
            "cellannotation_version": f"atlas {atlas['version']}", "author_name": "salmo-cells atlas curators",
            "labelsets": labelsets, "annotations": annotations}


def from_cas(cas, atlas, root, dataset, source):
    """Crosswalk rows from a CAS document: each annotation's atlas term from author_annotation_fields (a salmo-cells
    export), else the first term with its CL id (match uncertain); marker genes by name back to keys."""
    T = atlas["terms"]
    by_cl = {}
    for _, t in T.iterrows():
        if t["cl"]:
            by_cl.setdefault(t["cl"], t["id"])
    rel = Path(root) / latest_datasets(root)[dataset]["path"]
    keys = dict(duckdb.sql(f"SELECT coalesce(nullif(feature_name, ''), feature_id), any_value(key) FROM read_parquet({lit(rel / 'var.parquet')}) "
                           "WHERE key IS NOT NULL GROUP BY 1").fetchall())
    rows, problems = [], []
    for a in cas.get("annotations", []):
        f = a.get("author_annotation_fields") or {}
        term = f.get("salmo_cells_term") or by_cl.get(a.get("cell_ontology_term_id"))
        if not term:
            problems.append(f"{a.get('labelset')} / {a.get('cell_label')}: no atlas term for {a.get('cell_ontology_term_id')}")
            continue
        rows.append({"label_set": a["labelset"], "label": a["cell_label"], "term": term,
                     "match": f.get("match") if f.get("salmo_cells_term") else "uncertain",
                     "status": f.get("status") or "suggested",
                     "markers": ",".join(keys[g] for g in a.get("marker_gene_evidence", []) if g in keys),
                     "rationale": a.get("rationale", ""), "source": source,
                     "curator": f.get("curator") or cas.get("author_name", ""), "date": f.get("date") or today()})
    return pd.DataFrame(rows, columns=CROSSWALK), problems


def write_crosswalk(rows, path):
    """Write crosswalk rows (CROSSWALK columns) as atlas/crosswalk/<dataset>.tsv, with its header comment."""
    head = ("# The dataset's labels mapped to atlas terms (celldata/atlas/README.md). match: the term is exact, broader or\n"
            "# narrower than the label, or uncertain. status: suggested (not yet reviewed by G) or reviewed. markers: the gene\n"
            "# keys found in the data that support it (CAS's marker_gene_evidence).\n")
    buf = io.StringIO()
    rows[CROSSWALK].to_csv(buf, sep="\t", index=False, lineterminator="\n")
    Path(path).write_text(head + buf.getvalue())


def build(atlas, root, out_root, version):
    """Write the atlas release from the checked sources; returns its folder."""
    report = check(atlas, root)
    if report["errors"]:
        raise SystemExit("the atlas has errors (celldata atlas check):\n  " + "\n  ".join(report["errors"]))
    rel = Path(out_root) / str(version)
    if rel.exists():
        shutil.rmtree(rel)
    (rel / "cas").mkdir(parents=True)
    T = atlas["terms"].copy()
    lineage, level, _ = hierarchy(T)
    T["lineage"], T["level"] = T["id"].map(lineage), T["id"].map(level).astype("int32")
    T["synonyms"] = T["synonyms"].apply(lambda s: ", ".join(s))
    write_parquet(T[["id", "name", "parent", "lineage", "level", "cl", "zfa", "definition", "synonyms", "status"]],
                  rel / "terms.parquet")
    latest = latest_datasets(root)
    X = atlas["crosswalk"].copy()
    X["version"] = X["dataset"].map(lambda d: str(latest[d]["version"]))
    counts = {d: json.loads((Path(root) / latest[d]["path"] / "manifest.json").read_text())["label_sets"] for d in X["dataset"].unique()}
    X["n_cells"] = [int(counts[d][ls].get(lab, 0)) for d, ls, lab in zip(X["dataset"], X["label_set"], X["label"])]
    write_parquet(X[["dataset", "version"] + CROSSWALK + ["n_cells"]], rel / "crosswalk.parquet")
    write_parquet(atlas["markers"][MARKERS], rel / "curated_markers.parquet")
    write_parquet(computed_markers(atlas, root), rel / "computed_markers.parquet")
    for ds in sorted(X["dataset"].unique()):
        (rel / "cas" / f"{ds}.cas.json").write_text(json.dumps(to_cas(atlas, root, ds), indent=1) + "\n")
    gr = _genes_release(root)
    manifest = {
        "kind": "atlas", "schema": 1, "version": str(version), "built": today(), "celldata": __version__,
        "vocabulary": atlas["version"], "genes": gr.name if gr else None,
        "datasets": {d: str(latest[d]["version"]) for d in sorted(X["dataset"].unique())},
        "counts": report["facts"] | {"datasets": len(report["facts"]["datasets"])},
        "settings": {"computed_markers": {"from_matches": list(COMPUTED_FROM), "min_share": MIN_SHARE}},
        "warnings": report["warnings"],
    }
    (rel / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    sha256sums(rel)
    return rel
