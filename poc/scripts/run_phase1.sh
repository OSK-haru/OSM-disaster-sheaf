#!/usr/bin/env bash
set -euo pipefail

./.venv/bin/python scripts/02_select_area.py
./.venv/bin/python scripts/01_load_shelters.py
./.venv/bin/python scripts/03_build_network.py
./.venv/bin/python scripts/04_prepare_flood_polygons.py

echo "Phase 1 outputs generated under data/processed"
