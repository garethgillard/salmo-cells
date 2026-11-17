"""The genes release: one identity layer for every dataset (PLAN 5).

The key is the NCBI GeneID (as a string), with Ssal_v3.1 as the main assembly (G, 2026-11-17). An Ensembl gene with
no GeneID keeps its Ensembl ID as its key. Files written by `build`:
  genes.parquet      one row per key: symbol, label, description, biotype, location, NCBI GeneID, Ensembl IDs
  xref.parquet       namespace, id -> key, how (the bridges the datasets are mapped through)
  ohnologs.parquet   key -> its Ss4R copy (one row per copy), with the AORe/LORe class
  orthologs.parquet  key -> human and zebrafish ortholog names
  manifest.json, SHA256SUMS
"""
import json
import re
import urllib.request
from pathlib import Path

import duckdb
import yaml

from .util import lit, settings, sha256sums, today

SOURCES = yaml.safe_load((Path(__file__).parent / "genes.yaml").read_text())

ENSEMBL_ID = re.compile(r"^ENSSSAG\d{11}$")
LOC_ID = re.compile(r"^LOC(\d+)$")


def fetch(raw):
    """Download every source missing from `raw`."""
    raw = Path(raw)
    raw.mkdir(parents=True, exist_ok=True)
    for name, s in SOURCES["sources"].items():
        dest = raw / s["file"]
        if dest.exists():
            print(f"{name}: {dest.name} is there")
            continue
        url = s["url"]
        if s.get("query"):  # BioMart
            url += "?query=" + urllib.request.quote(" ".join(s["query"].split()))
        print(f"{name}: fetching {s['url']}")
        tmp = dest.with_suffix(dest.suffix + ".part")
        with urllib.request.urlopen(url, timeout=600) as r, open(tmp, "wb") as out:
            while chunk := r.read(1 << 20):
                out.write(chunk)
        tmp.rename(dest)


def _gff_attr(name):
    # one GFF attribute's value, URL-decoded (GFF3 escapes ; = , and others as %XX)
    return f"url_decode(regexp_extract(attrs, {lit('(?:^|;)' + name + '=([^;]*)')}, 1))"


def build(raw, out, version=None):
    """Build the genes release from the sources in `raw` into `out` (a folder named after the version)."""
    raw, out = Path(raw), Path(out)
    src = {k: raw / s["file"] for k, s in SOURCES["sources"].items()}
    missing = [str(p) for p in src.values() if not p.exists()]
    if missing:
        raise SystemExit("missing sources (celldata genes fetch): " + ", ".join(missing))
    out.mkdir(parents=True, exist_ok=True)
    min_overlap = settings()["gene_bridge"]["min_overlap"]
    con = duckdb.connect()
    con.execute("SET enable_progress_bar = false")
    # GFF: no quoting (NCBI's attributes hold stray quotes), and no sniffing (the ## header lines defeat it)
    gff = ("delim='\t', header=false, comment='#', quote='', escape='', auto_detect=false, columns={"
           "'seqid': 'VARCHAR', 'source': 'VARCHAR', 'type': 'VARCHAR', 'start': 'BIGINT', 'end': 'BIGINT', "
           "'score': 'VARCHAR', 'strand': 'VARCHAR', 'phase': 'VARCHAR', 'attrs': 'VARCHAR'}")

    # NCBI RefSeq genes; chromosome names from the region lines (NC_059442.1 -> ssa01), else the accession
    con.execute(f"""
        CREATE TABLE ncbi_raw AS SELECT * FROM read_csv({lit(str(src['ncbi_gff']))}, {gff})
        WHERE type IN ('gene', 'pseudogene', 'region')""")
    con.execute(f"""
        CREATE TABLE ncbi AS
        WITH chroms AS (SELECT seqid, {_gff_attr('chromosome')} AS chrom FROM ncbi_raw WHERE type = 'region')
        SELECT regexp_extract(attrs, 'GeneID:([0-9]+)', 1) AS gene_id, {_gff_attr('Name')} AS symbol,
               nullif({_gff_attr('description')}, '') AS description,
               coalesce(nullif({_gff_attr('gene_biotype')}, ''), type) AS biotype,
               coalesce(nullif(c.chrom, ''), g.seqid) AS chrom, g.start, g."end", g.strand,
               nullif({_gff_attr('gene_synonym')}, '') AS synonyms
        FROM ncbi_raw g LEFT JOIN chroms c USING (seqid)
        WHERE g.type IN ('gene', 'pseudogene') AND regexp_extract(attrs, 'GeneID:([0-9]+)', 1) <> ''
        QUALIFY row_number() OVER (PARTITION BY gene_id ORDER BY g.seqid, g.start) = 1""")

    # Ensembl genes: chromosomes "1".."29" become ssa01..ssa29 as in NCBI's names; scaffolds keep their names
    con.execute(f"""
        CREATE TABLE ens AS
        SELECT regexp_extract(attrs, 'ID=gene:(ENSSSAG[0-9]+)', 1) AS ensembl_id, nullif({_gff_attr('Name')}, '') AS name,
               nullif(trim(regexp_replace({_gff_attr('description')}, '\\s*\\[Source:.*\\]$', '')), '') AS description,
               {_gff_attr('biotype')} AS biotype,
               CASE WHEN regexp_matches(seqid, '^[0-9]+$') THEN 'ssa' || lpad(seqid, 2, '0') ELSE seqid END AS chrom,
               start, "end", strand
        FROM read_csv({lit(str(src['ensembl_gff']))}, {gff})
        WHERE regexp_matches(attrs, '^ID=gene:ENSSSAG')""")

    # The bridge: Ensembl's EntrezGene xref (the best-overlapping one when there are several), else the overlap rule,
    # else an overlapping NCBI gene with the same name (any overlap: the two annotations' spans differ for some genes)
    con.execute("""
        CREATE TABLE ov AS
        SELECT e.ensembl_id, n.gene_id,
               (least(e."end", n."end") - greatest(e.start, n.start) + 1)::DOUBLE AS ol,
               (e."end" - e.start + 1)::DOUBLE AS elen, (n."end" - n.start + 1)::DOUBLE AS nlen
        FROM ens e JOIN ncbi n ON e.chrom = n.chrom AND e.strand = n.strand AND n.start <= e."end" AND n."end" >= e.start""")
    con.execute(f"""
        CREATE TABLE bridge AS
        WITH x AS (SELECT DISTINCT gene_stable_id AS ensembl_id, xref AS gene_id
                   FROM read_csv({lit(str(src['ensembl_entrez']))}, delim='\t', header=true, all_varchar=true, quote='')
                   WHERE db_name = 'EntrezGene' AND xref IN (SELECT gene_id FROM ncbi)),
             xb AS (SELECT x.ensembl_id, x.gene_id, 'ensembl_xref' AS how FROM x LEFT JOIN ov USING (ensembl_id, gene_id)
                    QUALIFY row_number() OVER (PARTITION BY x.ensembl_id ORDER BY coalesce(ov.ol, 0) DESC, x.gene_id) = 1),
             ob AS (SELECT ensembl_id, gene_id, 'overlap' AS how FROM ov
                    WHERE ensembl_id NOT IN (SELECT ensembl_id FROM xb) AND ol / elen >= {min_overlap} AND ol / nlen >= {min_overlap}
                    QUALIFY row_number() OVER (PARTITION BY ensembl_id ORDER BY ol DESC, gene_id) = 1),
             nb AS (SELECT ov.ensembl_id, ov.gene_id, 'name_overlap' AS how
                    FROM ov JOIN ens e USING (ensembl_id) JOIN ncbi n USING (gene_id)
                    WHERE ov.ensembl_id NOT IN (SELECT ensembl_id FROM xb UNION ALL SELECT ensembl_id FROM ob)
                      AND lower(e.name) = lower(n.symbol)
                    QUALIFY row_number() OVER (PARTITION BY ov.ensembl_id ORDER BY ov.ol DESC, ov.gene_id) = 1)
        SELECT * FROM xb UNION ALL SELECT * FROM ob UNION ALL SELECT * FROM nb""")

    # genes: NCBI genes (key = GeneID), then Ensembl genes with no GeneID (key = Ensembl ID). label = symbol, with the
    # chromosome added when the symbol is shared (Ss4R copies, or a symbol on both an NCBI and an Ensembl-only gene)
    con.execute("""
        CREATE TABLE genes AS
        WITH g AS (
          SELECT n.gene_id AS key, n.symbol, n.description, n.biotype, n.chrom, n.start, n."end", n.strand,
                 n.gene_id AS ncbi_gene_id, nullif(string_agg(b.ensembl_id, ',' ORDER BY b.ensembl_id), '') AS ensembl_id,
                 'ncbi' AS source
          FROM ncbi n LEFT JOIN bridge b USING (gene_id) GROUP BY ALL
          UNION ALL
          SELECT e.ensembl_id, coalesce(e.name, e.ensembl_id), e.description, e.biotype, e.chrom, e.start, e."end", e.strand,
                 NULL, e.ensembl_id, 'ensembl'
          FROM ens e WHERE e.ensembl_id NOT IN (SELECT ensembl_id FROM bridge))
        SELECT *, CASE WHEN count(*) OVER (PARTITION BY symbol) > 1 THEN symbol || ' (' || chrom || ')' ELSE symbol END AS label
        FROM g ORDER BY source DESC, chrom, start""")

    # xref: every way a dataset may name a gene. Symbols and synonyms only where they name one gene
    con.execute("""
        CREATE TABLE xref AS
        SELECT 'ncbi_gene_id' AS namespace, gene_id AS id, gene_id AS key, 'self' AS how FROM ncbi
        UNION ALL
        SELECT 'ncbi_symbol', symbol, any_value(gene_id), 'symbol' FROM ncbi GROUP BY symbol HAVING count(*) = 1
        UNION ALL
        SELECT 'ncbi_synonym', s, any_value(gene_id), 'synonym'
        FROM (SELECT gene_id, unnest(string_split(synonyms, ',')) AS s FROM ncbi WHERE synonyms IS NOT NULL)
        WHERE s NOT IN (SELECT symbol FROM ncbi) GROUP BY s HAVING count(DISTINCT gene_id) = 1
        UNION ALL
        SELECT 'ensembl', e.ensembl_id, coalesce(b.gene_id, e.ensembl_id), coalesce(b.how, 'ensembl_only')
        FROM ens e LEFT JOIN bridge b USING (ensembl_id)""")

    # Ss4R copies: salmo-snp's rule (snpdata read_ss4r): the other salmon genes of a gene's clade on the paired
    # chromosome of its syntenic quartet ('((Omy03,Ssa25),(Omy22,Ssa21))': 25 <-> 21), or on any other chromosome when
    # the quartet is unknown; class AORe/LORe from the clade or its neighbours
    con.execute(f"""
        CREATE TABLE ohnologs AS
        WITH t AS (SELECT subOG AS og, geneID AS ensembl_id, ltrim(replace(chr, 'Ssa', ''), '0') AS c,
                          regexp_extract_all(coalesce(nullif(synteny, 'NA'), nullif(proxiSynteny, 'NA'), ''), 'Ssa0*([0-9]+)', 1) AS quartet,
                          CASE WHEN phylogeny IN ('AORe', 'LORe') THEN phylogeny
                               WHEN proxiPhylogeny IN ('AORe', 'LORe') THEN proxiPhylogeny END AS class
                   FROM read_csv({lit(str(src['ss4r']))}, delim='\t', header=true, all_varchar=true, quote='')
                   WHERE spc = 'Ssal'),
             p AS (SELECT DISTINCT a.ensembl_id AS a, b.ensembl_id AS b, a.class
                   FROM t a JOIN t b ON b.og = a.og AND b.c <> a.c
                        AND (NOT list_contains(a.quartet, a.c) OR len(a.quartet) <> 2 OR list_contains(a.quartet, b.c)))
        SELECT xa.key, xb.key AS ohnolog_key, p.a AS ensembl_id, p.b AS ohnolog_ensembl_id, any_value(p.class) AS class
        FROM p JOIN xref xa ON xa.namespace = 'ensembl' AND xa.id = p.a
               JOIN xref xb ON xb.namespace = 'ensembl' AND xb.id = p.b
        WHERE xa.key <> xb.key GROUP BY ALL ORDER BY 1, 2""")

    con.execute(f"""
        CREATE TABLE orthologs AS
        SELECT x.key, nullif(string_agg(DISTINCT nullif(o."Human gene name", ''), ','), '') AS human,
               nullif(string_agg(DISTINCT nullif(o."Zebrafish gene name", ''), ','), '') AS zebrafish
        FROM read_csv({lit(str(src['ensembl_orthologs']))}, delim='\t', header=true, all_varchar=true, quote='') o
        JOIN xref x ON x.namespace = 'ensembl' AND x.id = o."Gene stable ID"
        GROUP BY x.key HAVING human IS NOT NULL OR zebrafish IS NOT NULL ORDER BY x.key""")

    files = {}
    for t in ("genes", "xref", "ohnologs", "orthologs"):
        path = out / f"{t}.parquet"
        con.execute(f"COPY {t} TO {lit(str(path))} (FORMAT parquet, COMPRESSION zstd)")
        files[path.name] = con.execute(f"SELECT count(*) FROM {t}").fetchall()[0][0]
    counts = dict(con.execute("SELECT how, count(*) FROM xref WHERE namespace = 'ensembl' GROUP BY how").fetchall())
    manifest = {
        "kind": "genes", "schema": 1, "version": version or out.name, "built": today(),
        "species": SOURCES["species"], "assembly": SOURCES["assembly"], "key": "NCBI GeneID (Ensembl ID when none)",
        "settings": {"gene_bridge": settings()["gene_bridge"]}, "rows": files,
        "ensembl_bridge": counts,
        "sources": {k: {"file": s["file"], "citation": s["citation"]} for k, s in SOURCES["sources"].items()},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    sha256sums(out)
    return manifest


class GeneIndex:
    """Maps a dataset's features to gene keys, from a genes release folder."""

    def __init__(self, path):
        self.path = Path(path)
        con = duckdb.connect()
        p = lambda t: lit(str(self.path / f"{t}.parquet"))  # noqa: E731
        self.manifest = json.loads((self.path / "manifest.json").read_text())
        self.xref = {}
        for ns, i, key, how in con.execute(f"SELECT namespace, id, key, how FROM {p('xref')}").fetchall():
            self.xref[(ns, i)] = (key, how)
        self.genes = {k: (s, lab) for k, s, lab in con.execute(f"SELECT key, symbol, label FROM {p('genes')}").fetchall()}

    def map_one(self, fid, name=None):
        """(key, how) for a feature ID and its name (the symbol column of a 10x features file); key None if unmapped."""
        if ENSEMBL_ID.match(fid):
            return self.xref.get(("ensembl", fid), (fid, "ensembl_not_in_release"))
        m = LOC_ID.match(fid) or re.match(r"^(\d+)$", fid)
        if m:
            gid = m.group(1)
            return (gid, "ncbi_gene_id") if ("ncbi_gene_id", gid) in self.xref else (gid, "ncbi_gene_id_not_in_main")
        for s in (fid, name):
            if not s:
                continue
            for ns in ("ncbi_symbol", "ncbi_synonym"):
                if (ns, s) in self.xref:
                    return self.xref[(ns, s)][0], ns.replace("ncbi_", "")
        return None, "unmapped"

    def map(self, ids, names=None):
        """Lists of key, symbol, label and how for the features."""
        names = names if names is not None else [None] * len(ids)
        keys, symbols, labels, hows = [], [], [], []
        for fid, name in zip(ids, names):
            key, how = self.map_one(fid, name)
            sym, lab = self.genes.get(key, (name or fid, name or fid))
            keys.append(key)
            symbols.append(sym)
            labels.append(lab)
            hows.append(how)
        return keys, symbols, labels, hows
