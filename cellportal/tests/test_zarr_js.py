"""The browser's Zarr reader (static/cellportal/zarr.js), run in Node against a store that celldata wrote, must give
the same values as anndata. Skipped where Node is missing."""
import json
import shutil
import subprocess
from pathlib import Path

import anndata as ad
import numpy as np
import pytest

HERE = Path(__file__).parent


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node 18 or newer")
def test_zarr_js_reads_a_celldata_store(root):
    store = root / "datasets" / "test-export" / "1" / "cells.zarr"
    a = ad.read_zarr(store)
    j = int(np.argmax(a.var["n_cells_detected"].to_numpy()))
    out = subprocess.run(["node", str(HERE / "zarr_check.mjs"), str(store), "cell_type", "obsm/X_umap", str(j)],
                         capture_output=True, text=True, check=True)
    got = json.loads(out.stdout)
    assert got["shape"] == [a.n_obs, a.n_vars]
    assert got["categories"] == list(a.obs["cell_type"].cat.categories)
    assert got["codes"] == a.obs["cell_type"].cat.codes.tolist()
    assert np.allclose(np.array(got["emb"]).reshape(-1, 2), a.obsm["X_umap"], atol=1e-5)
    assert np.allclose(got["x"], np.asarray(a.X[:, j]).ravel(), atol=1e-6)


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node 18 or newer")
def test_zarr_js_reads_outlines_and_missing_labels(root):
    store = root / "datasets" / "test-sections" / "1" / "cells.zarr"
    a = ad.read_zarr(store)
    out = subprocess.run(["node", str(HERE / "zarr_check.mjs"), str(store), "manual", "uns/outlines/body1/xy", "0"],
                         capture_output=True, text=True, check=True)
    got = json.loads(out.stdout)
    assert np.array_equal(np.array(got["emb"]).reshape(-1, 2), a.uns["outlines"]["body1"]["xy"])
    assert got["categories"] == ["muscle", "skin"] and got["codes"].count(-1) == 20  # cells left out of the exports
