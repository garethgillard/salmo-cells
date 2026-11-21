"""`celldata publish` and `celldata catalog`: put releases into a data root, the folder Apache serves.

<root>/catalog.json            every dataset version, genes release and atlas release (the portal reads it)
<root>/datasets/<id>/<version>/
<root>/genes/<version>/
<root>/atlas/<version>/
<root>/projects/<id>/           a project's description (project.json) and its logo: `publish <projects/id.yaml>`
A release is checked against its SHA256SUMS before it is copied, and the copy after. To put a local root on the
server: rsync -a --delete <root>/ <server>:<data folder>/ (AGENTS.md "Publishing").
"""
import json
import re
import shutil
from pathlib import Path

import yaml

from .util import check_sums, today


def _natural(v):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", str(v))]


def publish(release, root):
    release, root = Path(release), Path(root)
    m = json.loads((release / "manifest.json").read_text())
    bad = check_sums(release)
    if bad:
        raise SystemExit(f"{release}: {len(bad)} files don't match SHA256SUMS (e.g. {bad[0]}): rebuild it")
    if m["kind"] == "dataset":
        dest = root / "datasets" / m["id"] / str(m["version"])
    else:  # genes or atlas
        dest = root / m["kind"] / str(m["version"])
    if dest.resolve() != release.resolve():
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(release, dest)
        bad = check_sums(dest)
        if bad:
            raise SystemExit(f"{dest}: the copy doesn't match SHA256SUMS ({bad[0]})")
    catalog(root)
    return dest


def publish_project(spec_path, root, src=None):
    """A project (celldata/projects/<id>.yaml: what several datasets belong to, with its logo and what is still to
    come) into <root>/projects/<id>/. Its logo is read from `src` (default data/projects/<id>/): images are not in the
    repository."""
    p = yaml.safe_load(Path(spec_path).read_text())
    missing = [k for k in ("id", "name", "summary") if not p.get(k)]
    if missing or not re.match(r"^[a-z0-9][a-z0-9-]*$", str(p.get("id") or "")):
        raise SystemExit(f"{spec_path}: a project needs an id (lower-case letters, digits, hyphens), a name and a summary")
    dest = Path(root) / "projects" / p["id"]
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    if p.get("logo"):
        logo = Path(src or Path("data/projects") / p["id"]) / p["logo"]
        if not logo.is_file():
            raise SystemExit(f"{logo}: the project's logo is not there (the yaml's comment says where it comes from)")
        shutil.copy(logo, dest / logo.name)
    (dest / "project.json").write_text(json.dumps({"kind": "project", **p}, indent=1) + "\n")
    catalog(root)
    return dest


def catalog(root):
    """Rewrite <root>/catalog.json from the manifests under it."""
    root = Path(root)
    datasets = []
    for mf in sorted(root.glob("datasets/*/*/manifest.json")):
        m = json.loads(mf.read_text())
        md = m["metadata"]
        datasets.append({
            "id": m["id"], "version": m["version"], "path": mf.parent.relative_to(root).as_posix() + "/",
            "title": md.get("title"), "species": md.get("species"), "tissue": md.get("tissue"), "stage": md.get("stage"),
            "technology": md.get("technology"), "unit": md.get("unit"), "reference": md.get("reference"),
            "publication": md.get("publication"), "licence": md.get("licence"), "project": md.get("project"),
            "cells": m["counts"]["cells"], "samples": m["counts"]["samples"],
            "label_sets": list(m["label_sets"]), "conditions": list(m["conditions"]),
            "embeddings": m["embeddings"], "spatial": bool(m.get("spatial")), "genes": m["genes"], "built": m["built"],
        })
    latest = {}
    for d in datasets:
        if d["id"] not in latest or _natural(d["version"]) > _natural(latest[d["id"]]["version"]):
            latest[d["id"]] = d
    for d in datasets:
        d["latest"] = latest[d["id"]] is d
    genes, atlas = ([{"version": json.loads(mf.read_text())["version"], "path": mf.parent.relative_to(root).as_posix() + "/"}
                     for mf in sorted(root.glob(f"{kind}/*/manifest.json"), key=lambda p: _natural(p.parent.name))]
                    for kind in ("genes", "atlas"))
    projects = [{**json.loads(f.read_text()), "path": f.parent.relative_to(root).as_posix() + "/"}
                for f in sorted(root.glob("projects/*/project.json"))]
    cat = {"schema": 1, "updated": today(), "datasets": datasets, "genes": genes, "atlas": atlas, "projects": projects}
    (root / "catalog.json").write_text(json.dumps(cat, indent=1) + "\n")
    return cat
