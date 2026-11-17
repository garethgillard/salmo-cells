import json

import duckdb

from celldata.testdata import ens


def q(sql):
    return duckdb.sql(sql).fetchall()


def test_bridges(genes_release):
    p = genes_release / "xref.parquet"
    got = dict(((i, (k, h)) for i, k, h in q(f"SELECT id, key, how FROM '{p}' WHERE namespace = 'ensembl'")))
    assert got[ens(1)] == ("100", "ensembl_xref")
    assert got[ens(2)] == ("200", "overlap")
    assert got[ens(3)] == ("300", "name_overlap")
    assert got[ens(4)] == (ens(4), "ensembl_only")
    assert got[ens(5)] == (ens(5), "ensembl_only")


def test_genes_table(genes_release):
    p = genes_release / "genes.parquet"
    rows = {r[0]: r for r in q(f"SELECT key, symbol, label, chrom, ncbi_gene_id, ensembl_id, source, description FROM '{p}'")}
    assert rows["100"][1:7] == ("vgll3", "vgll3", "ssa01", "100", ens(1), "ncbi")  # its Ensembl twin is bridged: one gene
    assert rows["300"][5] == ens(3)
    assert rows[ens(4)][6] == "ensembl" and rows[ens(4)][3] == "ssa02"
    assert rows[ens(5)][3] == "CAJNNT010000001.1"
    assert rows["100"][7] == 'a "quoted" description, with a comma'  # URL-decoded, stray quotes kept
    m = json.loads((genes_release / "manifest.json").read_text())
    assert m["ensembl_bridge"]["ensembl_xref"] == 31 and m["ensembl_bridge"]["overlap"] == 1
    assert (genes_release / "SHA256SUMS").exists()


def test_ohnologs_and_orthologs(genes_release):
    o = q(f"SELECT key, ohnolog_key, class FROM '{genes_release / 'ohnologs.parquet'}' ORDER BY 1")
    assert o == [("100", "200", "AORe"), ("200", "100", "AORe")]
    assert q(f"SELECT key, human, zebrafish FROM '{genes_release / 'orthologs.parquet'}' ORDER BY 1") == [
        ("100", "VGLL3", "vgll3"), ("1000", "ATP1A1", "atp1a1a.1")]


def test_gene_index(gene_index):
    assert gene_index.map_one("LOC100") == ("100", "ncbi_gene_id")
    assert gene_index.map_one("200") == ("200", "ncbi_gene_id")
    assert gene_index.map_one("999999") == ("999999", "ncbi_gene_id_not_in_main")
    assert gene_index.map_one("six6a") == ("300", "symbol")
    assert gene_index.map_one("apoa1old") == ("500", "synonym")
    assert gene_index.map_one("mystery") == (None, "unmapped")
    assert gene_index.map_one(ens(2)) == ("200", "overlap")
    assert gene_index.map_one("ENSSSAG99999999999") == ("ENSSSAG99999999999", "ensembl_not_in_release")
    keys, symbols, labels, hows = gene_index.map(["LOC100", "mystery"], ["x", "mystery"])
    assert keys == ["100", None] and symbols == ["vgll3", "mystery"] and labels[0] == "vgll3"
