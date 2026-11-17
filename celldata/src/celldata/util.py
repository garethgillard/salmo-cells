"""Small helpers shared by the builder."""
import datetime
import hashlib
from functools import cache
from pathlib import Path

import yaml


def lit(s):
    """A SQL string literal."""
    return "'" + str(s).replace("'", "''") + "'"


@cache
def settings():
    return yaml.safe_load((Path(__file__).parent / "settings.yaml").read_text())


def today():
    return datetime.date.today().isoformat()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def files_under(folder):
    """Every file under `folder` (Zarr stores included), as sorted relative paths, SHA256SUMS left out."""
    folder = Path(folder)
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*")
                  if p.is_file() and p.name != "SHA256SUMS" and p.name != ".DS_Store")


def sha256sums(folder):
    """Write folder/SHA256SUMS (sha256sum's format) for every file under it."""
    folder = Path(folder)
    lines = [f"{sha256(folder / rel)}  {rel}\n" for rel in files_under(folder)]
    (folder / "SHA256SUMS").write_text("".join(lines))


def check_sums(folder):
    """The files whose checksum doesn't match folder/SHA256SUMS (missing files included)."""
    folder = Path(folder)
    bad = []
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        digest, rel = line.split("  ", 1)
        p = folder / rel
        if not p.is_file() or sha256(p) != digest:
            bad.append(rel)
    return bad
