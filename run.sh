#!/bin/bash
# Full run. Downloads raw data into data/raw (gitignored, about 80 MB) on first use.
set -e
cd "$(dirname "$0")"
python3 -m pytest -q tests
python3 -c "import sys; sys.path.insert(0,'src'); import load; load.fetch()"
python3 src/analyze.py
python3 src/model.py
python3 src/charts.py
