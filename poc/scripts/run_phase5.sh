#!/usr/bin/env bash
set -euo pipefail

PYTHONPATH=. ./.venv/bin/python scripts/08_explain_failures.py

echo "Phase 5 outputs generated: failure reason geojson, map, report"
