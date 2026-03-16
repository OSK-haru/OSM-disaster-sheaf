#!/usr/bin/env bash
set -euo pipefail

PYTHONPATH=. ./.venv/bin/python scripts/07_compute_reachability.py

echo "Phase 4 outputs generated: reachability geojson, map, report"
