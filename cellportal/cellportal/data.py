"""Reading the data root (celldata's release format, celldata/README.md): the catalogue, manifests and Parquet tables,
through DuckDB. No matrix is ever loaded here: per-cell values are read by the browser from cells.zarr."""
import json
import re
from pathlib import Path

import duckdb
from django.conf import settings

_json_cache = {}


def root():
    return Path(settings.CELLPORTAL_DATA_ROOT)


def _json(path):
    """A JSON file, cached until it changes on disk (publish rewrites catalog.json)."""
    path = Path(path)
    try:
        mtime = path.stat().st_mtime
    except FileNotFoundError:
        return None
    hit = _json_cache.get(path)
    if hit and hit[0] == mtime:
        return hit[1]
    data = json.loads(path.read_text())
    _json_cache[path] = (mtime, data)
    return data


def lit(s):
    return "'" + str(s).replace("'", "''") + "'"


def sql(query, params=None):
    """Rows as dicts; a fresh in-memory connection per query (cheap, and no state shared between requests)."""
    con = duckdb.connect()
    try:
        con.execute("SET enable_progress_bar = false")
        memory, threads = (getattr(settings, k, None) for k in ("CELLPORTAL_DUCKDB_MEMORY", "CELLPORTAL_DUCKDB_THREADS"))
        if memory:
            con.execute(f"SET memory_limit = {lit(memory)}")
        if threads:
            con.execute(f"SET threads = {int(threads)}")
        cur = con.execute(query, params or {})
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
    finally:
        con.close()


def catalog():
    return _json(root() / "catalog.json") or {"datasets": [], "genes": []}


def _natural(v):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", str(v))]


UNITS = {"cell": ("cell", "cells"), "nucleus": ("nucleus", "nuclei"), "spot": ("spot", "spots"), "bin": ("bin", "bins"),
         "segmented_cell": ("segmented cell", "segmented cells")}


def display(label, zebrafish=None, human=None):
    """A gene's label for people: a LOC symbol says little, so its zebrafish (or human) ortholog's name is added."""
    if label and label.startswith("LOC"):
        other = (zebrafish or "").split(",")[0] or (human or "").split(",")[0]
        if other:
            return f"{label} ({other})"
    return label


class Dataset:
    def __init__(self, entry):
        self.entry = entry
        self.id, self.version = entry["id"], str(entry["version"])
        self.path = root() / entry["path"]
        self.manifest = _json(self.path / "manifest.json")
        self.meta = self.manifest["metadata"]
        self.label_sets = self.manifest["label_sets"]
        self.conditions = self.manifest["conditions"]
        self.primary = self.manifest.get("primary_label_set") or next(iter(self.label_sets), None)
        self.latest = entry.get("latest", False)
        self.unit = UNITS.get(self.meta.get("unit"), ("cell", "cells"))[0]
        self.units = UNITS.get(self.meta.get("unit"), ("cell", "cells"))[1]

    def table(self, name):
        return lit(str(self.path / f"{name}.parquet"))

    @property
    def url(self):
        """Where the browser fetches this release's files."""
        return f"{settings.CELLPORTAL_DATA_URL.rstrip('/')}/{self.entry['path']}"

    def condition_kind(self, name):
        return (self.manifest.get("condition_kinds") or {}).get(name, "nominal")


def datasets(latest_only=True):
    out = [Dataset(e) for e in catalog()["datasets"] if e.get("latest") or not latest_only]
    return [d for d in out if d.manifest]


def dataset(id, version=None):
    entries = [e for e in catalog()["datasets"] if e["id"] == id]
    if version is None:
        entries = [e for e in entries if e.get("latest")]
    else:
        entries = [e for e in entries if str(e["version"]) == str(version)]
    if not entries:
        return None
    d = Dataset(entries[0])
    return d if d.manifest else None


def versions(id):
    return sorted((str(e["version"]) for e in catalog()["datasets"] if e["id"] == id), key=_natural)


def genes_dir():
    """The newest genes release in the root."""
    rels = sorted(catalog().get("genes") or [], key=lambda g: _natural(g["version"]))
    return root() / rels[-1]["path"] if rels else None


def _g(name):
    return lit(str(genes_dir() / f"{name}.parquet"))


# Genes ---------------------------------------------------------------------------------------------------------------

def search_genes(q, limit=30):
    """Genes matching q: key (GeneID), Ensembl ID, LOC ID, symbol or synonym, a zebrafish or human ortholog name, a
    symbol prefix, or words of the description; best matches first."""
    q = (q or "").strip()
    if not q or genes_dir() is None:
        return []
    m = re.match(r"^LOC(\d+)$", q, re.I)
    digits = m.group(1) if m else q
    rows = sql(f"""
        WITH o AS (SELECT * FROM read_parquet({_g('orthologs')})),
             x AS (SELECT DISTINCT key FROM read_parquet({_g('xref')}) WHERE lower(id) = lower($q)),
             m AS (
          SELECT g.key, g.symbol, g.label, g.description, g.chrom, g.biotype, o.human, o.zebrafish,
                 CASE WHEN g.key = $q OR g.key = $digits THEN 0
                      WHEN lower(g.symbol) = lower($q) THEN 1
                      WHEN g.key IN (SELECT key FROM x) THEN 2
                      WHEN list_contains(string_split(lower(coalesce(o.zebrafish, '')), ','), lower($q))
                        OR list_contains(string_split(lower(coalesce(o.human, '')), ','), lower($q)) THEN 3
                      WHEN starts_with(lower(g.symbol), lower($q)) THEN 4
                      WHEN len(list_filter(string_split(lower(coalesce(o.zebrafish, '') || ',' || coalesce(o.human, '')), ','),
                                           lambda s: starts_with(s, lower($q)))) > 0 THEN 5
                      WHEN length($q) >= 4 AND contains(lower(coalesce(g.description, '')), lower($q)) THEN 6
                 END AS rank
          FROM read_parquet({_g('genes')}) g LEFT JOIN o USING (key))
        SELECT * FROM m WHERE rank IS NOT NULL ORDER BY rank, length(symbol), symbol LIMIT {int(limit)}""",
               {"q": q, "digits": digits})
    present = detected_in([r["key"] for r in rows])
    for r in rows:
        r["datasets"] = present.get(r["key"], 0)
        r["display"] = display(r["label"], r["zebrafish"], r["human"])
    return rows


def detected_in(keys):
    """{key: number of (latest) datasets where it is detected}."""
    keys = [k for k in keys if k]
    ds = datasets()
    if not keys or not ds:
        return {}
    union = " UNION ALL ".join(f"SELECT DISTINCT key, {lit(d.id)} AS ds FROM read_parquet({d.table('var')}) "
                               f"WHERE n_cells_detected > 0 AND key IN (SELECT unnest($keys))" for d in ds)
    return {r["key"]: r["n"] for r in sql(f"SELECT key, count(DISTINCT ds) AS n FROM ({union}) GROUP BY key", {"keys": keys})}


def gene(key):
    """The gene's row, orthologs and Ss4R copies (with labels), or None when the key is not in the genes release."""
    if genes_dir() is None:
        return None
    rows = sql(f"""SELECT g.*, o.human, o.zebrafish FROM read_parquet({_g('genes')}) g
                   LEFT JOIN read_parquet({_g('orthologs')}) o USING (key) WHERE g.key = $key""", {"key": key})
    if not rows:
        return None
    g = rows[0]
    g["display"] = display(g["label"], g["zebrafish"], g["human"])
    g["ensembl_id_list"] = (g.get("ensembl_id") or "").split(",") if g.get("ensembl_id") else []
    g["ohnologs"] = sql(f"""SELECT DISTINCT h.ohnolog_key AS key, g.label, g.symbol, g.chrom, h.class, o.zebrafish, o.human
                            FROM read_parquet({_g('ohnologs')}) h JOIN read_parquet({_g('genes')}) g ON g.key = h.ohnolog_key
                            LEFT JOIN read_parquet({_g('orthologs')}) o ON o.key = h.ohnolog_key
                            WHERE h.key = $key ORDER BY g.chrom, g.label""", {"key": key})
    for c in g["ohnologs"]:
        c["display"] = display(c["label"], c["zebrafish"], c["human"])
    return g


def _with_display(rows):
    """Adds `display` (the label with an ortholog's name for LOC genes) to feature rows."""
    gd = genes_dir()
    keys = [r["key"] for r in rows if r.get("key")]
    orth = {r["key"]: r for r in sql(f"SELECT key, human, zebrafish FROM read_parquet({_g('orthologs')}) "
                                     f"WHERE key IN (SELECT unnest($keys))", {"keys": keys})} if gd and keys else {}
    for r in rows:
        o = orth.get(r.get("key")) or {}
        r["display"] = display(r["label"], o.get("zebrafish"), o.get("human"))
    return rows


def features(ds, keys):
    """The dataset's features for these keys, the most detected first: feature_id, key, label, display,
    n_cells_detected, web_index."""
    if not keys:
        return []
    return _with_display(sql(f"""SELECT feature_id, feature_name, key, symbol, label, how, n_cells_detected, web_index
                   FROM read_parquet({ds.table('var')}) WHERE key IN (SELECT unnest($keys))
                   ORDER BY key, n_cells_detected DESC""", {"keys": list(keys)}))


def best_feature(ds, key):
    """The dataset's most detected feature for a key, or None."""
    rows = [f for f in features(ds, [key]) if f["n_cells_detected"] > 0]
    return rows[0] if rows else None


def find_features(ds, q, limit=20):
    """Features of one dataset matching q (for the explorer): through the gene search, then the dataset's own IDs and
    names (a gene missing from the genes release, or unmapped, is still found by its feature ID or name)."""
    keys = [r["key"] for r in search_genes(q, limit=max(limit, 40))]  # the best matches that this dataset has
    found = {f["key"]: f for f in features(ds, keys) if f["web_index"] >= 0}
    out = [found[k] for k in keys if k in found]
    seen = {f["feature_id"] for f in out}
    for f in _with_display(sql(f"""SELECT feature_id, feature_name, key, symbol, label, how, n_cells_detected, web_index
                     FROM read_parquet({ds.table('var')})
                     WHERE web_index >= 0 AND (lower(feature_id) = lower($q) OR lower(feature_name) = lower($q))""", {"q": q})):
        if f["feature_id"] not in seen:
            out.append(f)
    return out[:limit]


# Expression tables ---------------------------------------------------------------------------------------------------

def stats(ds, feature_ids, keys, label_set, condition=""):
    """{(feature_id, label, level): (mean, frac, n_cells)} for the features (keys prune the sorted table)."""
    rows = sql(f"""SELECT feature_id, label, level, mean, frac, n_cells FROM read_parquet({ds.table('stats')})
                   WHERE key IN (SELECT unnest($keys)) AND feature_id IN (SELECT unnest($fids))
                     AND label_set = $ls AND condition = $c""",
               {"keys": list(keys), "fids": list(feature_ids), "ls": label_set, "c": condition})
    return {(r["feature_id"], r["label"], r["level"]): (r["mean"], r["frac"], r["n_cells"]) for r in rows}


def label_counts(ds, label_set, condition=""):
    """[(label, level, n_cells)] in the label set's order (and the condition's level order), groups with cells only."""
    labels = list(ds.label_sets.get(label_set, {}))
    if not condition:
        return [(lab, "", ds.label_sets[label_set][lab]) for lab in labels if ds.label_sets[label_set][lab]]
    levels = ds.conditions[condition]
    rows = sql(f"""SELECT g.label, g."{condition}" AS level, sum(g.n_cells)::BIGINT AS n
                   FROM read_parquet({ds.table('pseudobulk_groups')}) g WHERE g.label_set = $ls GROUP BY ALL""",
               {"ls": label_set})
    n = {(r["label"], str(r["level"])): r["n"] for r in rows if r["level"] is not None}
    return [(lab, lev, n[(lab, lev)]) for lab in labels for lev in levels if n.get((lab, lev))]


def pseudobulk(ds, feature_id, key, label_set):
    """Per sample x label of the label set: the feature's summed counts, the group's cells and library size, its
    log2(CPM + 1), and the sample's condition values."""
    conds = list(ds.conditions)
    sel = "".join(f', g."{c}"' for c in conds)
    return sql(f"""
        SELECT g.sample, g.label, g.n_cells, g.total_counts, coalesce(p.count, 0) AS count,
               log2(coalesce(p.count, 0) * 1e6 / nullif(g.total_counts, 0) + 1) AS log2cpm{sel}
        FROM read_parquet({ds.table('pseudobulk_groups')}) g
        LEFT JOIN (SELECT sample, label, count FROM read_parquet({ds.table('pseudobulk')})
                   WHERE key = $key AND feature_id = $fid AND label_set = $ls) p USING (sample, label)
        WHERE g.label_set = $ls""", {"key": key, "fid": feature_id, "ls": label_set})


def composition(ds, label_set):
    return sql(f"""SELECT sample, label, n_cells FROM read_parquet({ds.table('pseudobulk_groups')})
                   WHERE label_set = $ls""", {"ls": label_set})


def markers(ds, label_set, label, limit=50):
    """The label's markers, with the genes' descriptions and orthologs (labels are often LOC IDs)."""
    gd = genes_dir()
    join = (f"LEFT JOIN read_parquet({_g('genes')}) g ON g.key = m.key LEFT JOIN read_parquet({_g('orthologs')}) o ON o.key = m.key"
            if gd else "")
    cols = ", g.description, o.human, o.zebrafish" if gd else ", NULL AS description, NULL AS human, NULL AS zebrafish"
    rows = sql(f"""SELECT m.rank, m.feature_id, m.key, m.symbol, m.log2fc, m.pct_in, m.pct_out, m.mean_in, m.padj{cols}
                   FROM read_parquet({ds.table('markers')}) m {join}
                   WHERE m.label_set = $ls AND m.label = $lab ORDER BY m.rank LIMIT {int(limit)}""",
               {"ls": label_set, "lab": label})
    return rows


def downloads(ds):
    files = ds.manifest.get("files") or {}
    return [{"name": f, "size": n, "url": f"{ds.url}{f}"} for f, n in files.items()
            if f.startswith("download/") or f.endswith(".parquet") or f == "manifest.json"]
