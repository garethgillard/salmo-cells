"""The salmo-cells command: the portal on your own computer.

    salmo-cells serve [--data FOLDER] [--port 8000] [--host 127.0.0.1]

FOLDER is a data root (celldata publish): catalog.json, genes/, datasets/. It defaults to CELLPORTAL_DATA_ROOT, then
to data/published in a clone of the repository. Only this computer can reach the portal unless --host says otherwise.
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
    a = p.parse_args(argv)
    if a.data:
        os.environ["CELLPORTAL_DATA_ROOT"] = str(Path(a.data).resolve())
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
    call_command("runserver", f"{a.host}:{a.port}", use_reloader=False, insecure_serving=True)


if __name__ == "__main__":
    main()
