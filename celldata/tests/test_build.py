import json
import shutil
import subprocess

import anndata as ad
import duckdb
import numpy as np
import pandas as pd
import pytest
import yaml
import zarr

from celldata import build, dataset, publish, readers
from celldata.cli import main
from celldata.util import check_sums
from celldata.testdata import EXPORT_FEATURES, EXPORT_MARKERS, write_10x_h5


def q(sql):
    return duckdb.sql(sql).fetchall()


def checked(fx, cache, gene_index):
    spec = dataset.load_spec(fx["spec"])
    cells, report = dataset.check(spec, fx["src"], cache, gene_index)
    return spec, cells, report


def test_check_export(export_dataset, cache, gene_index):
    spec, cells, report = checked(export_dataset, cache, gene_index)
    f = report["facts"]
    assert report["errors"] == []
    assert f["cells"] == 240 and f["counts_are_integers"]
    assert f["samples"] == {"T1_A1": 60, "T1_A2": 60, "T2_A3": 60, "T2_A4": 60}
    assert f["conditions"]["timepoint"] == {"T1FW": 120, "T8FW": 120}
    assert f["label_sets"] == {"author_clusters": 3, "cell_type": 3}
    assert list(cells.obs["cell_type"].cat.categories) == ["pavement cell", "ionocyte", "T cell"]  # the clusters' order
    assert f["gene_mapping"]["unmapped"] == 1 and f["gene_mapping"]["synonym"] == 1
    assert list(cells.var.loc[["LOC100", "999999"], "key"]) == ["100", "999999"]


def test_check_refuses_normalised_values(export_dataset, cache, gene_index):
    exp = export_dataset["src"] / "export"
    a = readers.read_10x_h5(exp / "counts.h5")

    X = a.X.astype(np.float32)
    X.data = X.data / 3
    write_10x_h5(exp / "counts.h5", X, list(a.obs_names), EXPORT_FEATURES, EXPORT_FEATURES)
    import h5py
    with h5py.File(exp / "counts.h5", "a") as h:
        del h["matrix/data"]
        h["matrix/data"] = X.T.tocsc().data.astype(np.float32)
    _, _, report = checked(export_dataset, cache, gene_index)
    assert any("not non-negative integers" in e for e in report["errors"])


def test_spec_errors():
    assert "missing `licence`" in dataset.spec_errors({"id": "x"})
    assert any("id:" in e for e in dataset.spec_errors({"id": "Bad_ID"}))


def test_build_export(export_dataset, cache, gene_index, tmp_path):
    spec, cells, report = checked(export_dataset, cache, gene_index)
    rel = build.build(spec, cells, report, gene_index, tmp_path / "out")
    X = export_dataset["X"].toarray().astype(float)
    clusters = export_dataset["clusters"]
    log = np.log1p(X / X.sum(1, keepdims=True) * 1e4)

    # stats: the mean and share expressing of gene0 in cluster 0, and per timepoint
    j = EXPORT_FEATURES.index("gene0")
    (mean, frac, n), = q(f"SELECT mean, frac, n_cells FROM '{rel}/stats.parquet' WHERE label_set = 'author_clusters' "
                         f"AND label = '0' AND condition = '' AND feature_id = 'gene0'")
    assert n == 80 and mean == pytest.approx(log[clusters == "0", j].mean(), rel=1e-5)
    assert frac == pytest.approx((X[clusters == "0", j] > 0).mean())
    t1 = np.array([s.startswith("T1") for s in export_dataset["samples"]])
    (m1,), = q(f"SELECT mean FROM '{rel}/stats.parquet' WHERE label_set = 'cell_type' AND label = 'pavement cell' "
               f"AND condition = 'timepoint' AND level = 'T1FW' AND feature_id = 'gene0'")
    assert m1 == pytest.approx(log[(clusters == "0") & t1, j].mean(), rel=1e-5)

    # pseudobulk: per sample x label sums equal the counts; groups carry the cell counts and the sample's condition
    total = q(f"SELECT label_set, sum(count) FROM '{rel}/pseudobulk.parquet' GROUP BY 1 ORDER BY 1")
    assert all(s == int(X.sum()) for _, s in total) and [t for t, _ in total] == ["all", "author_clusters", "cell_type"]
    (tc,), = q(f"SELECT total_counts FROM '{rel}/pseudobulk_groups.parquet' WHERE label_set = 'all' AND sample = 'T1_A1'")
    assert tc == int(X[np.array(export_dataset["samples"]) == "T1_A1"].sum())
    (c,), = q(f"SELECT count FROM '{rel}/pseudobulk.parquet' WHERE label_set = 'author_clusters' AND sample = 'T2_A3' "
              f"AND label = '1' AND feature_id = 'gene1'")
    s = np.array(export_dataset["samples"]) == "T2_A3"
    assert c == X[s & (clusters == "1"), EXPORT_FEATURES.index("gene1")].sum()
    assert q(f"SELECT n_cells, timepoint FROM '{rel}/pseudobulk_groups.parquet' WHERE label_set = 'all' AND sample = 'T2_A3'") == [(60, "T8FW")]

    # markers: each cluster's planted gene comes first
    for cl, jj in EXPORT_MARKERS.items():
        (fid, key, padj), = q(f"SELECT feature_id, key, padj FROM '{rel}/markers.parquet' WHERE label_set = 'author_clusters' "
                              f"AND label = '{cl}' AND rank = 1")
        assert fid == EXPORT_FEATURES[jj] and key == str(1000 + jj - 6) and padj < 1e-10

    # the browser's store: dense X by gene, equal to the log-normalised values; genes detected in < 3 cells left out
    g = zarr.open_group(rel / "cells.zarr", mode="r")
    assert g["X"].chunks == (240, 10) and g.metadata.zarr_format == 2
    assert json.loads((rel / "cells.zarr" / "X" / ".zarray").read_text())["compressor"]["id"] == "gzip"
    a = ad.read_zarr(rel / "cells.zarr")
    k = list(a.var_names).index("gene0")
    assert np.allclose(np.asarray(a.X[:, k]).ravel(), log[:, j], atol=1e-5)
    assert "X_umap" in a.obsm and list(a.obs["timepoint"].cat.categories) == ["T1FW", "T8FW"]
    assert (rel / "cells.zarr" / ".zmetadata").exists()
    zm = json.loads((rel / "cells.zarr" / ".zmetadata").read_text())["metadata"]
    arrays = {k: v for k, v in zm.items() if k.endswith(".zarray") and v["shape"]}
    assert arrays and all(v["compressor"]["id"] == "gzip" for v in arrays.values())  # what zarr.js reads
    web = dict(q(f"SELECT feature_id, web_index FROM '{rel}/var.parquet'"))
    assert web["gene0"] == k and list(a.var_names).index("LOC200") == web["LOC200"]

    # the download keeps the raw counts
    h = ad.read_h5ad(rel / "download" / "test-export.h5ad")
    assert np.array_equal(h.layers["counts"].toarray(), X.astype(np.int32))

    m = json.loads((rel / "manifest.json").read_text())
    assert m["counts"]["cells"] == 240 and m["label_sets"]["author_clusters"] == {"0": 80, "1": 80, "2": 80}
    assert m["metadata"]["licence"] == "CC-BY-4.0" and m["genes"] == "salmon-test"
    assert m["primary_label_set"] == "cell_type" and m["qc"]["T1_A1"]["cells"] == 60
    assert check_sums(rel) == []


def test_build_spaceranger(spaceranger_dataset, cache, gene_index, tmp_path):
    spec, cells, report = checked(spaceranger_dataset, cache, gene_index)
    assert report["errors"] == [] and report["facts"]["spatial_sections"] == ["head1", "body1"]
    assert list(cells.obs["spaceranger_graphclust"].cat.categories) == ["body1:1", "body1:2", "head1:1", "head1:2"]
    sec = spaceranger_dataset["sections"]["body1"]
    b = sec["barcodes"][7]
    assert np.allclose(cells[f"body1_{b}"].obsm["spatial"][0], sec["centres"][b])
    assert list(cells.obs["region"].cat.categories) == ["head", "body"]
    # the manual annotation from the Loupe exports, joined by barcode; every 5th cell was left out of the exports
    manual = cells.obs["manual"]
    assert list(manual.cat.categories) == ["muscle", "skin"] and int(manual.isna().sum()) == 20
    assert manual[f"body1_{sec['barcodes'][1]}"] == "muscle" and pd.isna(manual[f"body1_{sec['barcodes'][0]}"])
    assert "label set manual: 20 cells have no label" in report["warnings"]
    rel = build.build(spec, cells, report, gene_index, tmp_path / "out")
    for s in ("head1", "body1"):
        for f in ("tissue_hires_image.png", "tissue_lowres_image.png", "cell_segmentations.geojson.gz"):
            assert (rel / "spatial" / s / f).exists()
    m = json.loads((rel / "manifest.json").read_text())
    head1 = m["spatial"]["sections"]["head1"]
    assert head1["cells"] == 50 and head1["microns_per_unit"] == 0.5 and m["primary_label_set"] == "spaceranger_graphclust"
    assert head1["image"] == {"file": "spatial/head1/tissue_hires_image.png", "small": "spatial/head1/tissue_lowres_image.png",
                              "x": 0.0, "y": 0.0, "width": 4.0, "height": 4.0, "pixels": [1, 1]}  # a 1-pixel PNG at 1/4
    a = ad.read_zarr(rel / "cells.zarr")
    assert a.obsm["spatial"].shape == (100, 2)
    # outlines: the 4 corners of each 4-pixel square (the ring's closing vertex dropped), in cell order per section
    g = zarr.open_group(rel / "cells.zarr", mode="r")
    o = a.uns["outlines"]["body1"]
    assert list(o["offsets"][:3]) == [0, 4, 8] and o["xy"].shape == (200, 2)
    k = 7
    assert np.allclose(o["xy"][4 * k:4 * k + 4].mean(axis=0), sec["centres"][sec["barcodes"][k]])
    assert dict(g["uns/outlines/body1"].attrs) == {"encoding-type": "dict", "encoding-version": "0.1.0", "first": 50, "count": 50}


def test_publish_and_catalog(export_dataset, cache, gene_index, genes_release, tmp_path):
    spec, cells, report = checked(export_dataset, cache, gene_index)
    rel1 = build.build(spec, cells, report, gene_index, tmp_path / "out")
    root = tmp_path / "root"
    publish.publish(genes_release, root)
    publish.publish(rel1, root)
    spec["version"] = 2
    rel2 = build.build(spec, cells, report, gene_index, tmp_path / "out")
    publish.publish(rel2, root)
    cat = json.loads((root / "catalog.json").read_text())
    assert [(d["version"], d["latest"]) for d in cat["datasets"]] == [(1, False), (2, True)]
    assert cat["datasets"][1]["path"] == "datasets/test-export/2/" and cat["genes"][0]["version"] == "salmon-test"
    (rel2 / "stats.parquet").write_bytes(b"damaged")
    with pytest.raises(SystemExit):
        publish.publish(rel2, root)


def test_cli(export_dataset, genes_release, tmp_path, capsys):
    main(["check", str(export_dataset["spec"]), "--src", str(export_dataset["src"]), "--genes", str(genes_release),
          "--cache", str(tmp_path / "c")])
    assert "  ok" in capsys.readouterr().out
    spec = yaml.safe_load(export_dataset["spec"].read_text())
    spec.pop("licence")
    export_dataset["spec"].write_text(yaml.safe_dump(spec))
    with pytest.raises(SystemExit):
        main(["check", str(export_dataset["spec"]), "--src", str(export_dataset["src"]), "--genes", str(genes_release)])
    assert "missing `licence`" in capsys.readouterr().out


def _have_seurat():
    if not shutil.which("Rscript"):
        return False
    r = subprocess.run(["Rscript", "-e", "library(SeuratObject); library(hdf5r)"], capture_output=True)
    return r.returncode == 0


@pytest.mark.r
@pytest.mark.skipif(not _have_seurat(), reason="needs R with SeuratObject and hdf5r")
def test_seurat_export(tmp_path):
    rds = tmp_path / "obj.rds"
    subprocess.run(["Rscript", "-e", f"""
        suppressPackageStartupMessages(library(SeuratObject)); library(Matrix)
        set.seed(1); m <- Matrix(rpois(600, 1), nrow = 20, sparse = TRUE)
        rownames(m) <- c("LOC100", paste0("gene", 1:19)); colnames(m) <- paste0("S", rep(1:2, 15), "_c", 1:30)
        o <- CreateSeuratObject(counts = m, assay = "RNA")
        o$clust <- factor(rep(c("b", "a"), 15), levels = c("b", "a"))
        o[["umap"]] <- CreateDimReducObject(embeddings = matrix(rnorm(60), 30, 2, dimnames = list(colnames(m), c("u_1", "u_2"))), key = "u_", assay = "RNA")
        saveRDS(o, "{rds}")"""], check=True, capture_output=True)
    a = readers.read_seurat(rds, "RNA", tmp_path / "export")
    assert a.shape == (30, 20) and a.var_names[0] == "LOC100"
    assert list(a.obs["clust"].cat.categories) == ["b", "a"] and a.obsm["umap"].shape == (30, 2)
    assert np.issubdtype(a.X.dtype, np.integer)


def test_10x_samples_input(export_dataset, cache, monkeypatch):
    """The 10x_samples input hands each sample's matrix and the clustering settings to readers.cluster_samples."""
    seen = {}

    def fake(samples, folder, resolution, dims, min_genes, max_mito):
        seen.update(samples=samples, folder=folder, args=(resolution, dims, min_genes, max_mito))
        return readers.read_export_dir(export_dataset["src"] / "export")

    monkeypatch.setattr(readers, "cluster_samples", fake)
    spec = dataset.load_spec(export_dataset["spec"])
    spec["input"] = {"format": "10x_samples", "samples": {"fish-1": "a", "fish-2": "b"},
                     "clustering": {"min_genes": {"fish-1": 2000, "fish-2": 900}, "max_mito": 10}}
    assert dataset.spec_errors(spec) == []
    cells = dataset.load(spec, export_dataset["src"], cache)
    assert seen["samples"] == {"fish-1": export_dataset["src"] / "a", "fish-2": export_dataset["src"] / "b"}
    assert seen["args"] == (0.8, 30, {"fish-1": 2000, "fish-2": 900}, 10)
    assert seen["folder"] == cache / spec["id"] / "clustering" and cells.n_obs == 240


def _have_seurat5():
    if not shutil.which("Rscript"):
        return False
    return subprocess.run(["Rscript", "-e", "library(Seurat); library(hdf5r); stopifnot(packageVersion('Seurat') >= '5.0')"],
                          capture_output=True).returncode == 0


@pytest.mark.r
@pytest.mark.skipif(not _have_seurat5(), reason="needs R with Seurat >= 5 and hdf5r")
def test_cluster_samples(tmp_path):
    """seurat_cluster.R on two small samples: per-sample gene thresholds, the mitochondrial cap, clusters and a UMAP."""
    rng = np.random.default_rng(1)
    ids = [f"ENSSSAG{i:011d}" for i in range(39, 99)] + ["ENSSSAG00000000007"]
    names = [f"g{i}" for i in range(60)] + ["ND1"]
    samples = {}
    for s in ("a", "b"):
        groups = np.repeat([0, 1], 40)
        X = rng.poisson(0.6, size=(80, 61)).astype(np.int32)
        X[groups == 1, :10] += rng.poisson(6, size=((groups == 1).sum(), 10))
        X[:5, 60] = 500  # five cells mostly mitochondrial
        write_10x_h5(tmp_path / f"{s}.h5", X, [f"c{i}-1" for i in range(80)], ids, names)
        samples[s] = tmp_path / f"{s}.h5"
    a = readers.cluster_samples(samples, tmp_path / "clustering", resolution=0.5, dims=5, min_genes={"a": 1, "b": 1}, max_mito=50)
    assert a.n_obs == 150 and a.obsm["umap"].shape == (150, 2)  # 2 x 80 cells, less each sample's 5 mitochondrial ones
    assert set(a.obs["sample"]) == {"a", "b"} and a.obs["seurat_clusters"].nunique() >= 2
    assert a.var_names[0] == ids[0] and np.issubdtype(a.X.dtype, np.integer)
    assert (tmp_path / "clustering" / "clustering.txt").read_text().startswith("resolution 0.5")


def test_sections_clustered_together(spaceranger_dataset, cache, gene_index, tmp_path, monkeypatch):
    """`input.clustering` on Space Ranger sections: one set of clusters and one UMAP for all of them (the cells that
    the clustering left out have neither), so the UMAP is no longer drawn section by section."""
    fx = spaceranger_dataset
    spec = dataset.load_spec(fx["spec"])
    spec["input"]["clustering"] = {"min_genes": 20}
    spec["labels"].append({"name": "cell_type", "column": "seurat_clusters", "names": {"0": "Muscle", "1": "Skin"}})
    seen = {}

    def fake(samples, cache, resolution, dims, min_genes, max_mito, table=False):
        seen.update(samples=samples, args=(resolution, dims, min_genes, max_mito, table))
        names = [f"{s}_{b}" for s in fx["sections"] for b in fx["sections"][s]["barcodes"]][:-5]  # five cells left out
        return pd.DataFrame({"seurat_clusters": [str(i % 2) for i in range(len(names))],
                             "x": np.arange(len(names), dtype=float), "y": 1.0}, index=names)
    monkeypatch.setattr(readers, "cluster_samples", fake)
    cells, report = dataset.check(spec, fx["src"], cache, gene_index)
    assert not report["errors"], report["errors"]
    assert seen["args"] == (0.8, 30, 20, 100, True) and list(seen["samples"]) == ["head1", "body1"]
    assert str(seen["samples"]["head1"]).endswith("head1/segmented_outputs/filtered_feature_cell_matrix.h5")
    assert cells.obs["cell_type"].value_counts().to_dict() == {"Muscle": 48, "Skin": 47}
    assert int(np.isnan(cells.obsm["umap"][:, 0]).sum()) == 5
    m = json.loads((build.build(spec, cells, report, gene_index, tmp_path / "out") / "manifest.json").read_text())
    assert m["embedding_facets"] == {} and m["label_sets"]["cell_type"] == {"Muscle": 48, "Skin": 47}


def test_project_into_the_data_root(tmp_path):
    from celldata import testdata
    spec = testdata.project(tmp_path / "project")
    dest = publish.publish_project(spec, tmp_path / "root", tmp_path / "project")
    assert (dest / "logo.png").is_file()
    cat = json.loads((tmp_path / "root" / "catalog.json").read_text())
    assert [(p["id"], p["path"], p["logo"], p["featured"], p["group"]) for p in cat["projects"]] == \
        [("test-project", "projects/test-project/", "logo.png", True, "development")]
    (tmp_path / "project" / "logo.png").unlink()
    with pytest.raises(SystemExit, match="logo"):
        publish.publish_project(spec, tmp_path / "root", tmp_path / "project")
