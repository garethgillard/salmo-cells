"""The atlas editor's files (local install only; `salmo-cells serve --edit`): it reads the atlas sources of a clone
(celldata/atlas: the vocabulary, the crosswalks, the curated markers) and writes one row of a dataset's crosswalk TSV.
The files' format is celldata's (celldata/atlas/README.md); the portal reads and writes them without celldata, which
it doesn't depend on. Without CELLPORTAL_ATLAS_DIR the editor is off and the site read-only (salmobase, the demo).
"""
import csv
import io
import os
from pathlib import Path

import yaml
from django.conf import settings

CROSSWALK = ["label_set", "label", "term", "match", "status", "markers", "rationale", "source", "curator", "date"]
MATCH = ("exact", "broader", "narrower", "uncertain")
STATUS = ("reviewed", "suggested")
HEAD = ("# The dataset's labels mapped to atlas terms (celldata/atlas/README.md). match: the term is exact, broader or\n"
        "# narrower than the label, or uncertain. status: suggested (not yet reviewed by G) or reviewed. markers: the gene\n"
        "# keys found in the data that support it (CAS's marker_gene_evidence).\n")


def folder():
    """The atlas sources the editor writes, or None when the editor is off."""
    d = getattr(settings, "CELLPORTAL_ATLAS_DIR", "")
    return Path(d) if d and (Path(d) / "celltypes.yaml").is_file() else None


def vocabulary(atlas):
    """{id: term} in the file's order, each with its lineage's id and name."""
    terms = {t["id"]: dict(t) for t in yaml.safe_load((atlas / "celltypes.yaml").read_text())["terms"]}
    for t in terms.values():
        top, seen = t, {t["id"]}
        while top.get("parent") in terms and top["parent"] not in seen:
            top = terms[top["parent"]]
            seen.add(top["id"])
        t["lineage"], t["lineage_name"] = top["id"], top["name"]
    return terms


def _read(path):
    """(the leading comment lines, the rows as dicts) of a TSV."""
    text = Path(path).read_text() if Path(path).is_file() else ""
    lines = text.splitlines(keepends=True)
    head = "".join(x for x in lines if x.startswith("#"))
    body = [x for x in lines if not x.startswith("#")]
    return head, list(csv.DictReader(io.StringIO("".join(body)), delimiter="\t"))


def crosswalk(atlas, dataset):
    return _read(atlas / "crosswalk" / f"{dataset}.tsv")[1]


def curated(atlas):
    return _read(atlas / "markers.tsv")[1]


def _clean(s):
    return " ".join(str(s or "").split())  # no tabs or line breaks in a TSV field


def save(atlas, dataset, row):
    """Write `row` into atlas/crosswalk/<dataset>.tsv: in place of the row for the same label (keeping the file's order
    and its header comment), else at the end. Written to a temporary file and renamed, so a failure leaves the old."""
    path = atlas / "crosswalk" / f"{dataset}.tsv"
    head, rows = _read(path)
    row = {k: _clean(row.get(k, "")) for k in CROSSWALK}
    at = next((i for i, r in enumerate(rows) if (r["label_set"], r["label"]) == (row["label_set"], row["label"])), None)
    if at is None:
        rows.append(row)
    else:
        rows[at] = row
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CROSSWALK, delimiter="\t", lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tsv.tmp")
    tmp.write_text((head or HEAD) + buf.getvalue())
    os.replace(tmp, path)
    return path
