"""The salmo-cells command: the portal on your own computer.

    salmo-cells serve [--data FOLDER] [--port 8000] [--host 127.0.0.1] [--edit [--atlas FOLDER]]

FOLDER is a data root (celldata publish): catalog.json, genes/, datasets/. It defaults to CELLPORTAL_DATA_ROOT, then
to data/published in a clone of the repository. Only this computer can reach the portal unless --host says otherwise.
--edit turns on the atlas editor, which writes the atlas sources of this clone (celldata/atlas, or --atlas): commit
what it changes and open a pull request. It runs only on this computer.
"""
import argparse
import os
import sys
from pathlib import Path


def main(argv=None):
    p = argparse.ArgumentParser(prog="salmo-cells", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="the portal on http://127.0.0.1:8000/cells/")
    s.add_argument("--data", default=os.environ.get("CELLPORTAL_DATA_ROOT"))
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--edit", action="store_true", help="the atlas editor (writes celldata/atlas in this clone)")
    s.add_argument("--atlas", default=None, help="the atlas sources the editor writes (default: celldata/atlas here)")
    a = p.parse_args(argv)
    if a.data:
        os.environ["CELLPORTAL_DATA_ROOT"] = str(Path(a.data).resolve())
    if a.edit:
        atlas = Path(a.atlas) if a.atlas else Path(__file__).resolve().parents[2] / "celldata" / "atlas"
        if not (atlas / "celltypes.yaml").is_file():
            sys.exit(f"salmo-cells: no atlas sources at {atlas} (celltypes.yaml): give --atlas <celldata/atlas>")
        if a.host not in ("127.0.0.1", "localhost", "::1"):
            sys.exit("salmo-cells: the editor writes files, so it runs on this computer only: leave out --host")
        os.environ["CELLPORTAL_ATLAS_DIR"] = str(atlas.resolve())
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cellsite.settings")
    os.environ.setdefault("DJANGO_DEBUG", "0")
    import django
    django.setup()
    from django.conf import settings
    from django.core.management import call_command
    if not (Path(settings.CELLPORTAL_DATA_ROOT) / "catalog.json").exists():
        sys.exit(f"salmo-cells: no catalog.json in {settings.CELLPORTAL_DATA_ROOT}: give --data <data root>")
    print(f"salmo-cells: http://{a.host}:{a.port}/cells/ (data: {settings.CELLPORTAL_DATA_ROOT}); Ctrl-C stops it",
          flush=True)
    if a.edit:
        print(f"salmo-cells: the atlas editor writes {settings.CELLPORTAL_ATLAS_DIR}", flush=True)
    call_command("runserver", f"{a.host}:{a.port}", use_reloader=False, insecure_serving=True)


if __name__ == "__main__":
    main()
