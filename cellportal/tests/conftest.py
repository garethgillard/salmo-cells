"""The portal's tests run against a data root that celldata builds from its synthetic test data (celldata.testdata):
genes release salmon-test, the export dataset (240 cells, 3 cell types, 2 timepoints) and two Space Ranger sections."""
import os

import django
import pytest

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cellsite.settings")
django.setup()

from django.conf import settings  # noqa: E402
from django.test import Client  # noqa: E402


@pytest.fixture(scope="session")
def root(tmp_path_factory):
    from celldata import testdata
    r = testdata.data_root(tmp_path_factory.mktemp("data"))
    settings.CELLPORTAL_DATA_ROOT = str(r)
    return r


@pytest.fixture
def client(root):
    return Client()
