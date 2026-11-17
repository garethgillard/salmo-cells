"""celldata: build salmo-cells releases.

  celldata genes fetch [--raw data/raw/genes]                 download the gene sources (genes.yaml)
  celldata genes build [--raw ...] [--out data/build/genes]   build the genes release (named after today)
  celldata check <datasets/id.yaml> [--src DIR] [--genes DIR] what the dataset holds, and what is missing
  celldata build <datasets/id.yaml> [--src DIR] [--genes DIR] [--out data/build/datasets]
  celldata publish <release folder> [--root data/published]  copy a release into the data root, update catalog.json
  celldata catalog [--root data/published]                    rewrite catalog.json

A dataset's input files are read from --src (default data/submissions/<id>/). --genes defaults to the newest genes
release under data/published/genes/.
"""
import argparse
import json
import sys
from pathlib import Path

from . import build as build_mod
from . import dataset, genes, publish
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
    for name in ("check", "build"):
        c = sub.add_parser(name, help=f"{name} a dataset")
        c.add_argument("spec")
        c.add_argument("--src", default=None)
        c.add_argument("--genes", default=None)
        c.add_argument("--cache", default="data/cache")
        if name == "build":
            c.add_argument("--out", default="data/build/datasets")
    pb = sub.add_parser("publish", help="copy a release into the data root")
    pb.add_argument("release")
    pb.add_argument("--root", default="data/published")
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
    elif a.cmd == "publish":
        dest = publish.publish(a.release, a.root)
        print(f"published {dest}; {Path(a.root) / 'catalog.json'} updated")
    elif a.cmd == "catalog":
        cat = publish.catalog(a.root)
        print(f"{len(cat['datasets'])} dataset versions, {len(cat['genes'])} genes releases")


if __name__ == "__main__":
    main()
