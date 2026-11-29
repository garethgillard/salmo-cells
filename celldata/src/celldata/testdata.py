"""Synthetic test data, made at test time (no data files in the repository), for celldata's tests and the portal's.

A mini gene annotation: NCBI and Ensembl genes on two chromosomes, xrefs, an Ss4R pair (vgll3 on ssa01 and its copy
LOC200 on ssa02) and orthologs. Two datasets:
- an export folder as seurat_export.R writes it: 240 cells, 4 samples, 2 timepoints, 3 clusters;
- two Space Ranger 4 segmented sections of 50 cells, with 2 clusters each.
The planted signal: cluster k's cells express marker gene k strongly. `data_root` builds and publishes all of it.
"""
import gzip
import json
import struct
import zlib
from pathlib import Path

import h5py
import numpy as np
import scipy.sparse as sp
import yaml

# Generic genes: GeneID 1000+i, symbol gene<i>, on ssa01, each with an Ensembl twin joined by xref
N_GENERIC = 30


def ens(i):
    return f"ENSSSAG{i:011d}"


def write_gz(path, text):
    with gzip.open(path, "wt") as f:
        f.write(text)


def gene_sources(raw):
    """The five gene sources of genes.yaml, in miniature."""
    raw = Path(raw)
    raw.mkdir(parents=True, exist_ok=True)
    ncbi = ["##gff-version 3", "#!genome-build Ssal_v3.1",
            "NC_059442.1\tRefSeq\tregion\t1\t9000000\t.\t+\t.\tID=NC_059442.1:1..9000000;Name=ssa01;chromosome=ssa01",
            "NC_059443.1\tRefSeq\tregion\t1\t9000000\t.\t+\t.\tID=NC_059443.1:1..9000000;Name=ssa02;chromosome=ssa02"]
    ensl = ["##gff-version 3"]

    def ng(chrom, start, end, strand, gid, name, extra=""):
        ncbi.append(f"{chrom}\tGnomon\tgene\t{start}\t{end}\t.\t{strand}\t.\tID=gene-{name};Dbxref=GeneID:{gid};Name={name};"
                    f"description=a %22quoted%22 description, with a comma;gene_biotype=protein_coding{extra}")

    def eg(chrom, start, end, strand, eid, name=None):
        nm = f"Name={name};" if name else ""
        ensl.append(f"{chrom}\tensembl\tgene\t{start}\t{end}\t.\t{strand}\t.\tID=gene:{eid};{nm}biotype=protein_coding;"
                    f"description=thing [Source:ZFIN;Acc:1];gene_id={eid}")

    ng("NC_059442.1", 1000, 5000, "+", 100, "vgll3")                  # E1 joins by xref
    ng("NC_059443.1", 1000, 5000, "+", 200, "LOC200")                 # E2 joins by overlap (90%)
    ng("NC_059442.1", 10000, 20000, "-", 300, "six6a")                # E3 joins by name + any overlap
    ng("NC_059442.1", 30000, 31000, "+", 500, "apoa1", ";gene_synonym=apoa1old,apoa")
    eg("1", 1000, 5000, "+", ens(1), "vgll3")
    eg("2", 1100, 5000, "+", ens(2))
    eg("1", 15000, 30000, "-", ens(3), "six6a")
    eg("2", 50000, 60000, "+", ens(4), "novel")                       # Ensembl only
    eg("CAJNNT010000001.1", 1, 900, "+", ens(5))                      # an unplaced scaffold gene, Ensembl only
    xref = ["gene_stable_id\ttranscript_stable_id\tprotein_stable_id\txref\tdb_name\tinfo_type\tsource_identity\txref_identity\tlinkage_type",
            f"{ens(1)}\tT1\tP1\t100\tEntrezGene\tDEPENDENT\t-\t-\t-"]
    for i in range(N_GENERIC):
        s = 100000 + i * 10000
        ng("NC_059442.1", s, s + 2000, "+", 1000 + i, f"gene{i}")
        eg("1", s, s + 2000, "+", ens(100 + i), f"gene{i}")
        xref.append(f"{ens(100 + i)}\tT\tP\t{1000 + i}\tEntrezGene\tDEPENDENT\t-\t-\t-")
    write_gz(raw / "GCF_905237065.1_Ssal_v3.1_genomic.gff.gz", "\n".join(ncbi) + "\n")
    write_gz(raw / "Salmo_salar.Ssal_v3.1.116.gff3.gz", "\n".join(ensl) + "\n")
    write_gz(raw / "Salmo_salar.Ssal_v3.1.116.entrez.tsv.gz", "\n".join(xref) + "\n")
    (raw / "gene_orthologs.tsv").write_text("Gene stable ID\tHuman gene name\tZebrafish gene name\n"
                                            f"{ens(1)}\tVGLL3\tvgll3\n{ens(4)}\t\t\n{ens(100)}\tATP1A1\tatp1a1a.1\n")
    head = "subOG\tAB\tspc\tgeneID\tchr\tstart\tend\tstrand\tnSsal\tnOmyk\tsynteny\tphylogeny\tproxiSynteny\tproxiPhylogeny\treciprocal"
    q = "((Omy01,Ssa01),(Omy02,Ssa02))"
    (raw / "SalmonTroutOrthologs.tsv").write_text("\n".join([
        head,
        f"og1\tA\tSsal\t{ens(1)}\tSsa01\t1000\t5000\t+\t2\t1\t{q}\tAORe\tNA\tNA\tFALSE",
        f"og1\tB\tSsal\t{ens(2)}\tSsa02\t1100\t5000\t+\t2\t1\t{q}\tAORe\tNA\tNA\tFALSE",
        f"og1\tA\tOmyk\tENSOMYG00000000001\tOmy01\t1\t2\t+\t2\t1\t{q}\tAORe\tNA\tNA\tFALSE"]) + "\n")
    return raw


def write_10x_h5(path, X, barcodes, ids, names, ftypes=None):
    """X: cells x features counts (any sparse); writes Cell Ranger's HDF5 layout."""
    m = sp.csc_matrix(X.T)
    with h5py.File(path, "w") as f:
        g = f.create_group("matrix")
        g["data"] = m.data.astype(np.int32)
        g["indices"] = m.indices.astype(np.int64)
        g["indptr"] = m.indptr.astype(np.int64)
        g["shape"] = np.array(m.shape, np.int32)
        g["barcodes"] = np.array(barcodes, dtype="S")
        fg = g.create_group("features")
        fg["id"] = np.array(ids, dtype="S")
        fg["name"] = np.array(names, dtype="S")
        fg["feature_type"] = np.array(ftypes or ["Gene Expression"] * len(ids), dtype="S")


def planted_counts(rng, clusters, n_features, marker_of_cluster):
    """Poisson background counts, plus a strong marker gene per cluster."""
    X = rng.poisson(0.3, size=(len(clusters), n_features)).astype(np.int32)
    for c, j in marker_of_cluster.items():
        X[clusters == c, j] += rng.poisson(8, size=(clusters == c).sum())
    return sp.csr_matrix(X)


# The export-dir dataset's features: LOC IDs, a GeneID, a current symbol, an old synonym, an absent GeneID, a stray name
EXPORT_FEATURES = ["LOC100", "LOC200", "six6a", "apoa1old", "999999", "mystery"] + [f"gene{i}" for i in range(N_GENERIC)]
EXPORT_MARKERS = {"0": 6, "1": 7, "2": 8}  # cluster -> feature index (gene0, gene1, gene2)


def export_dataset(folder):
    """A dataset folder as seurat_export.R writes it, and its yaml: 240 cells, 4 samples, 2 timepoints, 3 clusters.
    vgll3 (LOC100) is high in cluster 1 and its Ss4R copy (LOC200) in cluster 2."""
    folder = Path(folder)
    rng = np.random.default_rng(1)
    src = folder / "src"
    exp = src / "export"
    (exp / "reductions").mkdir(parents=True)
    samples = np.repeat(["T1_A1", "T1_A2", "T2_A3", "T2_A4"], 60)
    clusters = np.tile(np.repeat(["0", "1", "2"], 20), 4)
    barcodes = [f"{s}_AAAC{i:06d}-1" for i, s in enumerate(samples)]
    X = planted_counts(rng, clusters, len(EXPORT_FEATURES), dict(EXPORT_MARKERS))
    X = X.tolil()
    X[np.flatnonzero(clusters == "1"), 0] = rng.poisson(4, size=(clusters == "1").sum()).reshape(-1, 1)
    X[np.flatnonzero(clusters == "2"), 1] = rng.poisson(4, size=(clusters == "2").sum()).reshape(-1, 1)
    X = X.tocsr()
    write_10x_h5(exp / "counts.h5", X, barcodes, EXPORT_FEATURES, EXPORT_FEATURES)
    obs = ["barcode\torig.ident\tseurat_clusters\tnCount_RNA"]
    for b, s, c, n in zip(barcodes, samples, clusters, np.asarray(X.sum(1)).ravel()):
        obs.append(f"{b}\t{s[:2]}\t{c}\t{n}")
    write_gz(exp / "obs.tsv.gz", "\n".join(obs) + "\n")
    (exp / "obs_levels.tsv").write_text("column\tlevel\nseurat_clusters\t0\nseurat_clusters\t1\nseurat_clusters\t2\n")
    um = rng.normal(size=(len(barcodes), 2))
    write_gz(exp / "reductions" / "umap.tsv.gz",
             "barcode\tx\ty\n" + "".join(f"{b}\t{x}\t{y}\n" for b, (x, y) in zip(barcodes, um)))
    (src / "names.tsv").write_text("cluster\tname\n0\tpavement cell\n1\tionocyte\n2\tT cell\n")
    spec = {
        "id": "test-export", "version": 1, "title": "Test export", "species": "Salmo salar",
        "technology": "10x Chromium 3'", "unit": "nucleus", "tissue": ["gill"], "stage": ["parr"],
        "reference": {"assembly": "ICSASG_v2", "annotation": "NCBI RefSeq 100"},
        "input": {"format": "export_dir", "file": "export"},
        "sample": {"from_barcode": r"^(T\d+_A\d+)_"},
        "conditions": {"timepoint": {"column": "orig.ident", "names": {"T1": "T1FW", "T2": "T8FW"}, "order": ["T1FW", "T8FW"],
                                     "ordinal": True}},
        "labels": [{"name": "cell_type", "column": "seurat_clusters", "names": "names.tsv"},
                   {"name": "author_clusters", "column": "seurat_clusters"}],
        "embeddings": {"umap": "umap"},
        "publication": {"doi": "10.0000/test"},
        "licence": "CC-BY-4.0", "contact": "test",
    }
    path = folder / "test-export.yaml"
    path.write_text(yaml.safe_dump(spec, sort_keys=False))
    return {"spec": path, "src": src, "X": X, "samples": samples, "clusters": clusters, "barcodes": barcodes}


def tiny_png(path):
    raw = b"\x00\xff\x00\x00"  # one red pixel, filter byte first

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


SR_FEATURES = [ens(1), ens(2), ens(3), ens(4), ens(5)] + [ens(100 + i) for i in range(N_GENERIC)]


def make_section(folder, rng, n=50, offset=0.0):
    """A Space Ranger 4 segmented_outputs folder: cells on a 10-wide grid of 4-pixel squares; 2 clusters."""
    folder = Path(folder)
    (folder / "analysis" / "clustering" / "gene_expression_graphclust").mkdir(parents=True)
    (folder / "analysis" / "umap" / "gene_expression_2_components").mkdir(parents=True)
    (folder / "spatial").mkdir(parents=True)
    ids = np.arange(1, n + 1) * 2  # Space Ranger's cell ids are not contiguous
    barcodes = [f"cellid_{i:09d}-1" for i in ids]
    clusters = np.where(np.arange(n) < n // 2, "1", "2")
    X = planted_counts(rng, clusters, len(SR_FEATURES), {"1": 5, "2": 6})
    write_10x_h5(folder / "filtered_feature_cell_matrix.h5", X, barcodes, SR_FEATURES, SR_FEATURES)
    feats, centres = [], {}
    for k, i in enumerate(ids):
        x0, y0 = offset + (k % 10) * 10, (k // 10) * 10
        ring = [[x0, y0], [x0 + 4, y0], [x0 + 4, y0 + 4], [x0, y0 + 4], [x0, y0]]
        feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]}, "properties": {"cell_id": int(i)}})
        centres[barcodes[k]] = (x0 + 2, y0 + 2)
    (folder / "cell_segmentations.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    (folder / "analysis/clustering/gene_expression_graphclust/clusters.csv").write_text(
        "Barcode,Cluster\n" + "".join(f"{b},{c}\n" for b, c in zip(barcodes, clusters)))
    um = rng.normal(size=(n, 2))
    (folder / "analysis/umap/gene_expression_2_components/projection.csv").write_text(
        "Barcode,UMAP-1,UMAP-2\n" + "".join(f"{b},{x},{y}\n" for b, (x, y) in zip(barcodes, um)))
    (folder / "spatial" / "scalefactors_json.json").write_text(json.dumps({"microns_per_pixel": 0.5, "tissue_hires_scalef": 0.25}))
    tiny_png(folder / "spatial" / "tissue_hires_image.png")
    tiny_png(folder / "spatial" / "tissue_lowres_image.png")
    return {"X": X, "barcodes": barcodes, "centres": centres, "clusters": clusters}


def loupe_csv(path, barcodes, clusters, every=5):
    """A Loupe Browser category export (Barcode,Manual): cluster 1 'muscle', 2 'skin', every `every`th cell left out."""
    path.parent.mkdir(parents=True, exist_ok=True)
    names = {"1": "muscle", "2": "skin"}
    path.write_text("Barcode,Manual\n" + "".join(f"{b},{names[c]}\n" for k, (b, c) in enumerate(zip(barcodes, clusters))
                                                  if k % every))


def spaceranger_dataset(folder):
    """Two Space Ranger 4 sections (head1, body1) with a manual annotation exported from Loupe, and their yaml."""
    folder = Path(folder)
    rng = np.random.default_rng(2)
    src = folder / "src"
    sections = {s: make_section(src / s / "segmented_outputs", rng, offset=o) for s, o in (("head1", 0.0), ("body1", 500.0))}
    for s, sec in sections.items():
        loupe_csv(src / "loupe" / f"{s}.csv", sec["barcodes"], sec["clusters"])
    spec = {
        "id": "test-sections", "title": "Test sections", "species": "Salmo salar", "project": "test-project",
        "summary": "Two test sections.", "description": "Two test sections. With more about them.",
        "technology": "Visium HD 3' (Space Ranger 4)", "unit": "segmented_cell", "tissue": ["head", "trunk"], "stage": ["to confirm"],
        "reference": {"assembly": "Ssal_v3.1", "annotation": "Ensembl 116"},
        "input": {"format": "spaceranger_segmented",
                  "sections": {"head1": "head1/segmented_outputs", "body1": "body1/segmented_outputs"}},
        "sample": {"section": True, "order": ["head1", "body1"]},
        "conditions": {"region": {"by_sample": {"head1": "head", "body1": "body"}, "order": ["head", "body"]}},
        "labels": [{"name": "manual", "csv": {"head1": "loupe/head1.csv", "body1": "loupe/body1.csv"}}],
        "primary_label_set": "spaceranger_graphclust",
        "licence": "CC-BY-4.0", "contact": "test",
    }
    path = folder / "test-sections.yaml"
    path.write_text(yaml.safe_dump(spec, sort_keys=False))
    return {"spec": path, "src": src, "sections": sections}


def project(folder):
    """A project's yaml with its logo beside it (the sections' project: featured, its group of datasets first on the
    home page, with a dataset still to come)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    tiny_png(folder / "logo.png")
    spec = {"id": "test-project", "name": "TESTPROJECT", "title": "A project to test with", "summary": "What the project asks.",
            "about": "What the project asks, at more length.", "url": "https://example.org/project", "logo": "logo.png",
            "featured": True, "group": "development",
            "upcoming": [{"title": "Its main dataset", "about": "Opens when it is released."}]}
    (folder / "test-project.yaml").write_text(yaml.safe_dump(spec, sort_keys=False))
    return folder / "test-project.yaml"


def atlas_sources(folder):
    """Atlas sources (celldata/atlas's layout) for the two test datasets: six terms in three lineages, both crosswalks
    and one curated marker; returns the folder."""
    folder = Path(folder)
    (folder / "crosswalk").mkdir(parents=True, exist_ok=True)
    terms = [
        {"id": "epithelial-cell", "name": "epithelial cell", "cl": "CL:0000066", "definition": "A cell of an epithelium.", "status": "provisional"},
        {"id": "pavement-cell", "name": "pavement cell", "parent": "epithelial-cell", "definition": "The gill's flat cell.", "status": "provisional"},
        {"id": "ionocyte", "name": "ionocyte", "parent": "epithelial-cell", "cl": "CL:0005006", "zfa": "ZFA:0005323",
         "synonyms": ["MRC", "chloride cell"], "definition": "An ion-pumping epithelial cell.", "status": "provisional"},
        {"id": "hematopoietic-cell", "name": "hematopoietic cell", "cl": "CL:0000988", "definition": "A blood cell.", "status": "provisional"},
        {"id": "t-cell", "name": "T cell", "parent": "hematopoietic-cell", "cl": "CL:0000084", "definition": "A lymphocyte.", "status": "reviewed"},
        {"id": "muscle-cell", "name": "muscle cell", "cl": "CL:0000187", "definition": "A contractile cell.", "status": "provisional"},
    ]
    (folder / "celltypes.yaml").write_text(yaml.safe_dump({"version": 0, "terms": terms}, sort_keys=False))
    head = "label_set\tlabel\tterm\tmatch\tstatus\tmarkers\trationale\tsource\tcurator\tdate\n"
    src = "Test et al. (doi:10.0000/test)"
    (folder / "crosswalk" / "test-export.tsv").write_text("# the test export's labels\n" + head + "".join(
        f"cell_type\t{lab}\t{t}\texact\t{st}\t{mk}\tplanted\t{src}\ttester\t2026-11-17\n" for lab, t, st, mk in (
            ("pavement cell", "pavement-cell", "suggested", "1000"), ("ionocyte", "ionocyte", "suggested", "1001,100"),
            ("T cell", "t-cell", "reviewed", "1002,200"))))
    (folder / "crosswalk" / "test-sections.tsv").write_text(head + "".join(
        f"spaceranger_graphclust\t{lab}\t{t}\t{m}\tsuggested\t\tfrom the markers\tClaude\tClaude\t2026-11-17\n" for lab, t, m in (
            ("head1:1", "muscle-cell", "exact"), ("body1:1", "muscle-cell", "exact"),
            ("head1:2", "epithelial-cell", "uncertain"), ("body1:2", "epithelial-cell", "uncertain"))))
    (folder / "markers.tsv").write_text("term\tkey\tsymbol\tdirection\tevidence\tdoi\tnote\tcurator\tdate\n"
                                        "ionocyte\t1001\tgene1\t+\tteleost_literature\t10.0000/test\tplanted\ttester\t2026-11-17\n")
    return folder


def data_root(folder):
    """A published data root with the test genes release, both test datasets, an atlas release (0.1) and the
    sections' project; returns its path."""
    from . import atlas, build, dataset, genes, publish  # here, so importing testdata stays light
    folder = Path(folder)
    genes_dir = folder / "genes" / "salmon-test"
    genes.build(gene_sources(folder / "raw"), genes_dir, "salmon-test")
    gi = genes.GeneIndex(genes_dir)
    root = folder / "root"
    publish.publish(genes_dir, root)
    for fx in (export_dataset(folder / "export"), spaceranger_dataset(folder / "sections")):
        spec = dataset.load_spec(fx["spec"])
        cells, report = dataset.check(spec, fx["src"], folder / "cache", gi)
        publish.publish(build.build(spec, cells, report, gi, folder / "build"), root)
    publish.publish(atlas.build(atlas.load(atlas_sources(folder / "atlas")), root, folder / "build" / "atlas", "0.1"), root)
    publish.publish_project(project(folder / "project"), root, folder / "project")
    return root
