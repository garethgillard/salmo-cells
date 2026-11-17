#!/usr/bin/env bash
# What CI's tests job runs (.github/workflows/tests.yml calls this): pyflakes on the code, then the test suites. Run it
# before pushing; it needs no network and no data (the tests build from celldata/tests/fixture).
#   bash tools/check.sh
set -euo pipefail
cd "$(dirname "$0")/.."
python -m pyflakes celldata/src
(cd celldata && python -m pytest -q)
echo "check: all passed ($(python --version))"
