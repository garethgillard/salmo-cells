"""Pytest fixtures over celldata.testdata (synthetic data made at test time; no data files in the repository)."""
import pytest

from celldata import genes as genes_mod
from celldata import testdata


@pytest.fixture(scope="session")
def genes_release(tmp_path_factory):
    root = tmp_path_factory.mktemp("genes")
    testdata.gene_sources(root / "raw")
    genes_mod.build(root / "raw", root / "salmon-test", "salmon-test")
    return root / "salmon-test"


@pytest.fixture
def export_dataset(tmp_path):
    return testdata.export_dataset(tmp_path)


@pytest.fixture
def spaceranger_dataset(tmp_path):
    return testdata.spaceranger_dataset(tmp_path)


@pytest.fixture
def cache(tmp_path):
    return tmp_path / "cache"


@pytest.fixture
def gene_index(genes_release):
    return genes_mod.GeneIndex(genes_release)


def pytest_configure(config):
    config.addinivalue_line("markers", "r: needs R with SeuratObject >= 5 and hdf5r")
