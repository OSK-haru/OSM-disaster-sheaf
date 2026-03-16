#!/usr/bin/env bash
set -euo pipefail

PYTHONPATH=. ./.venv/bin/python scripts/06_apply_feasibility.py

echo "Phase 3 outputs generated: constrained edges, blocked figure, reports"
