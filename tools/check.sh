#!/usr/bin/env bash
# What CI's tests job runs (.github/workflows/tests.yml calls this): pyflakes on the code, then the test suites. Run it
# before pushing; it needs no network and no data (the tests build from celldata.testdata). The portal's zarr.js test
# runs where Node (18 or newer) is installed.
#   bash tools/check.sh
set -euo pipefail
cd "$(dirname "$0")/.."
python -m pyflakes celldata/src cellportal/cellportal cellportal/cellsite
(cd celldata && python -m pytest -q)
(cd cellportal && python -m pytest -q)
echo "check: all passed ($(python --version))"
