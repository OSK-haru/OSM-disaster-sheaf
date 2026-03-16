#!/usr/bin/env bash
set -euo pipefail

PYTHONPATH=. ./.venv/bin/python scripts/09_run_intervention.py

echo "Phase 6 outputs generated: intervention comparison geojson, map, report"
