"""Getting a dataset in (celldata.intake): GEO's file names put in order, and the first draft of a dataset's yaml."""
import anndata as ad
import numpy as np
import pandas as pd
import pytest
import scipy.sparse as sp
import yaml

from celldata import dataset, intake
from celldata.cli import main
from celldata.testdata import write_10x_h5


def test_geo_files_into_sample_folders(tmp_path):
    for sample in ("GSM100_ctrl-1", "GSM101_Infected_2"):
        for kind in ("barcodes.tsv.gz", "features.tsv.gz", "matrix.mtx.gz"):
            (tmp_path / f"{sample}_{kind}").write_bytes(b"x")
    (tmp_path / "GSM102_old_genes.tsv.gz").write_bytes(b"x")  # no matrix: not a sample
    assert intake.arrange_10x(tmp_path) == ["ctrl-1", "infected-2", "old"]
    assert sorted(f.name for f in (tmp_path / "infected-2").iterdir()) == ["barcodes.tsv.gz", "features.tsv.gz", "matrix.mtx.gz"]
    assert (tmp_path / "ctrl-1" / "matrix.mtx.gz").read_bytes() == b"x" and not (tmp_path / "old").exists()
    with pytest.raises(SystemExit, match="GSE123456"):
        intake.fetch_geo("PRJNA1", tmp_path)


def test_init_from_an_h5ad(tmp_path, monkeypatch, capsys):
    rng = np.random.default_rng(0)
    obs = pd.DataFrame({"fish": pd.Categorical(rng.choice(["f1", "f2", "f3"], 60)),
                        "cell_type": pd.Categorical(rng.choice(["T cells", "B cells"], 60)),
                        "treatment": pd.Categorical(rng.choice(["control", "infected"], 60)),
                        "n_umi": rng.integers(100, 9000, 60)}, index=[f"c{i}" for i in range(60)])
    a = ad.AnnData(X=sp.csr_matrix(rng.random((60, 30))), obs=obs, var=pd.DataFrame(index=[f"ENSSSAG{i:011d}" for i in range(30)]))
    a.layers["counts"] = sp.csr_matrix(rng.poisson(1.0, (60, 30)).astype(np.float32))
    a.obsm["X_umap"] = rng.random((60, 2))
    (tmp_path / "in").mkdir()
    a.write_h5ad(tmp_path / "in" / "spleen.h5ad")
    monkeypatch.chdir(tmp_path)
    main(["init", "in/spleen.h5ad", "--id", "spleen-test-2026"])
    assert "finish the lines marked TODO" in capsys.readouterr().out
    spec = dataset.load_spec("celldata/datasets/spleen-test-2026.yaml")  # what could be read is filled in
    assert spec["input"] == {"format": "h5ad", "file": "spleen.h5ad", "counts_layer": "counts"}  # X holds decimals
    assert spec["sample"] == {"column": "fish"} and spec["labels"] == [{"name": "cell_type", "column": "cell_type"}]
    assert spec["conditions"] == {"treatment": {"column": "treatment", "order": ["control", "infected"]}}
    assert spec["embeddings"] == {"umap": "umap"} and spec["primary_label_set"] == "cell_type"
    text = open("celldata/datasets/spleen-test-2026.yaml").read()
    assert "Ensembl gene IDs" in text and text.count("TODO") >= 6
    assert (tmp_path / "data/submissions/spleen-test-2026/spleen.h5ad").is_file()  # the input's folder, linked
    with pytest.raises(SystemExit, match="already there"):
        main(["init", "in/spleen.h5ad", "--id", "spleen-test-2026"])


def test_init_from_folders(tmp_path, monkeypatch, spaceranger_dataset):
    monkeypatch.chdir(tmp_path)
    geo = tmp_path / "GSE1"
    geo.mkdir()
    for s in ("GSM1_ctrl", "GSM2_inf"):
        write_10x_h5(geo / f"{s}.h5", sp.csr_matrix(np.ones((3, 2))), ["a", "b", "c"], ["g1", "g2"], ["g1", "g2"])
    (geo / "series.txt").write_text("^SERIES = GSE1\n!Series_title = Spleen cells\n!Series_geo_accession = GSE1\n!Series_summary = What was done.\n")
    path, found = intake.init(geo, "spleen-geo-2026")
    spec = yaml.safe_load(path.read_text())
    assert spec["input"]["format"] == "10x_samples" and spec["input"]["samples"] == {"ctrl": "GSM1_ctrl.h5", "inf": "GSM2_inf.h5"}
    assert spec["title"] == "Spleen cells" and spec["raw_reads"] == "GEO GSE1" and spec["sample"]["order"] == ["ctrl", "inf"]
    assert spec["labels"] == [{"name": "clusters", "column": "seurat_clusters"}]
    path, found = intake.init(spaceranger_dataset["src"], "sections-test-2026")
    spec = yaml.safe_load(path.read_text())
    assert spec["input"] == {"format": "spaceranger_segmented", "sections": {"body1": "body1/segmented_outputs", "head1": "head1/segmented_outputs"}}
    assert spec["unit"] == "segmented_cell" and spec["sample"] == {"section": True, "order": ["body1", "head1"]}
