"""celldata: build salmo-cells releases.

  celldata genes fetch [--raw data/raw/genes]                 download the gene sources (genes.yaml)
  celldata genes build [--raw ...] [--out data/build/genes]   build the genes release (named after today)
  celldata geo <GSE accession> [--out data/raw/geo]           download a GEO series' files, one folder per 10x sample
  celldata init <input file or folder> [--id ID]              draft datasets/<id>.yaml from what the input holds
  celldata check <datasets/id.yaml> [--src DIR] [--genes DIR] what the dataset holds, and what is missing
  celldata build <datasets/id.yaml> [--src DIR] [--genes DIR] [--out data/build/datasets]
  celldata atlas check [--atlas DIR] [--root data/published]  the atlas sources against the published datasets
  celldata atlas build --version V [--out data/build/atlas]   build an atlas release (then publish it)
  celldata atlas import-cas <file.cas.json> --dataset ID      a CAS file's annotations into crosswalk/<ID>.tsv
  celldata publish <release folder> [--root data/published]  copy a release into the data root, update catalog.json
  celldata publish <projects/id.yaml> [--src DIR]             a project's description and logo into the data root
  celldata catalog [--root data/published]                    rewrite catalog.json

docs/ADDING-A-DATASET.md walks through a new dataset, from the files to the portal.
A dataset's input files are read from --src (default data/submissions/<id>/). --genes defaults to the newest genes
release under data/published/genes/. The atlas sources are celldata/atlas/ in the repository (--atlas).
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from . import atlas as atlas_mod
from . import build as build_mod
from . import dataset, genes, intake, publish
from .util import today


def _genes_dir(arg, root="data/published"):
    if arg:
        return Path(arg)
    found = sorted(Path(root).glob("genes/*/manifest.json"))
    if not found:
        raise SystemExit("no genes release: run `celldata genes build`, publish it, or give --genes")
    return found[-1].parent


def _print_report(spec, report):
    print(f"{spec.get('id')}: {spec.get('title')}")
    for k, v in report["facts"].items():
        print(f"  {k}: {json.dumps(v) if isinstance(v, (dict, list)) else v}")
    for w in report["warnings"]:
        print(f"  warning: {w}")
    for e in report["errors"]:
        print(f"  ERROR: {e}")
    print("  ok" if not report["errors"] else f"  {len(report['errors'])} error(s): fix them before building")


def main(argv=None):
    p = argparse.ArgumentParser(prog="celldata", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("genes", help="fetch or build the genes release")
    g.add_argument("action", choices=["fetch", "build"])
    g.add_argument("--raw", default="data/raw/genes")
    g.add_argument("--out", default="data/build/genes")
    g.add_argument("--version", default=None, help="release name (default: salmon-<today>)")
    geo = sub.add_parser("geo", help="download a GEO series' supplementary files")
    geo.add_argument("accession")
    geo.add_argument("--out", default="data/raw/geo")
    ini = sub.add_parser("init", help="draft a dataset's yaml from its input")
    ini.add_argument("input", help="an .h5ad, a Seurat .rds, a 10x .h5, or a folder of 10x samples or Space Ranger outputs")
    ini.add_argument("--id", default=None, help="the dataset's id (tissue-topic-author-year, say)")
    ini.add_argument("--out", default="celldata/datasets")
    ini.add_argument("--force", action="store_true", help="overwrite the yaml if it is there")
    for name in ("check", "build"):
        c = sub.add_parser(name, help=f"{name} a dataset")
        c.add_argument("spec")
        c.add_argument("--src", default=None)
        c.add_argument("--genes", default=None)
        c.add_argument("--cache", default="data/cache")
        if name == "build":
            c.add_argument("--out", default="data/build/datasets")
    at = sub.add_parser("atlas", help="check, build or import into the atlas")
    at.add_argument("action", choices=["check", "build", "import-cas"])
    at.add_argument("file", nargs="?", help="the CAS file (import-cas)")
    at.add_argument("--atlas", default=None, help="the atlas sources (default: celldata/atlas in the repository)")
    at.add_argument("--root", default="data/published")
    at.add_argument("--version", default=None)
    at.add_argument("--out", default="data/build/atlas")
    at.add_argument("--dataset", default=None)
    pb = sub.add_parser("publish", help="copy a release into the data root")
    pb.add_argument("release", help="a release folder, or a project's yaml (celldata/projects/<id>.yaml)")
    pb.add_argument("--root", default="data/published")
    pb.add_argument("--src", default=None, help="where a project's logo is (default data/projects/<id>/)")
    ct = sub.add_parser("catalog", help="rewrite catalog.json")
    ct.add_argument("--root", default="data/published")
    a = p.parse_args(argv)

    if a.cmd == "genes":
        if a.action == "fetch":
            genes.fetch(a.raw)
        else:
            version = a.version or f"salmon-{today()}"
            m = genes.build(a.raw, Path(a.out) / version, version)
            print(f"genes release {version}: {m['rows']}; Ensembl bridge {m['ensembl_bridge']} -> {Path(a.out) / version}")
    elif a.cmd == "geo":
        folder = intake.fetch_geo(a.accession, a.out)
        print(f"next: celldata init {folder} --id <tissue-topic-author-year>")
    elif a.cmd == "init":
        path, found = intake.init(a.input, a.id, a.out, force=a.force)
        print(f"wrote {path} ({found['input']['format']}" + (f", {found['cells']} cells" if found.get("cells") else "") + ")")
        for prob in found["problems"]:
            print(f"  note: {prob}")
        print(f"next: finish the lines marked TODO, then `celldata check {path}`")
    elif a.cmd in ("check", "build"):
        spec = dataset.load_spec(a.spec)
        src = Path(a.src) if a.src else Path("data/submissions") / str(spec.get("id"))
        gi = genes.GeneIndex(_genes_dir(a.genes))
        cells, report = dataset.check(spec, src, a.cache, gi)
        _print_report(spec, report)
        if report["errors"]:
            sys.exit(1)
        if a.cmd == "build":
            rel = build_mod.build(spec, cells, report, gi, a.out)
            print(f"built {rel}")
    elif a.cmd == "atlas":
        atl = atlas_mod.load(a.atlas)
        if a.action == "check":
            r = atlas_mod.check(atl, a.root)
            for k, v in r["facts"].items():
                print(f"  {k}: {v}")
            for w in r["warnings"]:
                print(f"  warning: {w}")
            for e in r["errors"]:
                print(f"  ERROR: {e}")
            print("  ok" if not r["errors"] else f"  {len(r['errors'])} error(s)")
            sys.exit(1 if r["errors"] else 0)
        elif a.action == "build":
            if not a.version:
                raise SystemExit("give the atlas release a --version (e.g. 0.1)")
            print(f"built {atlas_mod.build(atl, a.root, a.out, a.version)}")
        else:
            if not (a.file and a.dataset):
                raise SystemExit("import-cas needs the CAS file and --dataset")
            rows, problems = atlas_mod.from_cas(json.loads(Path(a.file).read_text()), atl, a.root, a.dataset, f"CAS file {Path(a.file).name}")
            for p in problems:
                print(f"  skipped: {p}")
            path = atl["folder"] / "crosswalk" / f"{a.dataset}.tsv"
            old = atlas_mod._read_tsv(path) if path.exists() else rows.iloc[0:0]
            keep = old[~old.set_index(["label_set", "label"]).index.isin(rows.set_index(["label_set", "label"]).index)]
            atlas_mod.write_crosswalk(pd.concat([keep, rows], ignore_index=True), path)
            print(f"{len(rows)} labels from {a.file} into {path}")
    elif a.cmd == "publish":
        if a.release.endswith((".yaml", ".yml")):
            dest = publish.publish_project(a.release, a.root, a.src)
        else:
            dest = publish.publish(a.release, a.root)
        print(f"published {dest}; {Path(a.root) / 'catalog.json'} updated")
    elif a.cmd == "catalog":
        cat = publish.catalog(a.root)
        print(f"{len(cat['datasets'])} dataset versions, {len(cat['genes'])} genes releases")


if __name__ == "__main__":
    main()
