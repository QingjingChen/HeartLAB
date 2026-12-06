#!/usr/bin/env bash
# Launch the HeartLAB Benchmark Auditor demo.
set -euo pipefail
cd "$(dirname "$0")"

python3 -m pip install -q -r requirements.txt

# Rebuild item samples if the local corpus is present and the snapshot is missing.
[ -f data/item_samples.json ] || python3 build_data.py

exec python3 -m streamlit run app.py --server.port "${PORT:-8501}"
