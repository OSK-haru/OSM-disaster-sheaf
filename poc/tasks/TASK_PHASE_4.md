# TASK_PHASE_4.md

Read `AGENTS.md` and `PROJECT_SCOPE.md` first.

## Phase 4 Goal
Compute reachability from sampled origins to shelters.

## Tasks
1. Define origin sampling strategy.
2. Compute reachability to any shelter under constrained network conditions.
3. Export reachability results as GeoJSON.
4. Save one figure showing reachable vs unreachable origins or areas.

## Expected outputs
- reachability_result.geojson
- reachability_map.png

## Acceptance criteria
- origins are classified as reachable or unreachable
- results are spatially inspectable
- output is reproducible

## Stop after
Baseline reachability is computed.
Do not yet implement detailed explanation ranking beyond what is necessary for Phase 5.

## Execution Log
- Status: completed
- Completion date: 2026-03-10
- Environment: WSL local Python (`.venv/bin/python`)
- Script/module used:
  - `scripts/07_compute_reachability.py`
  - `core/reachability.py`
- Outputs:
  - `outputs/geojson/reachability_result.geojson`
  - `outputs/geojson/origin_points.geojson`
  - `outputs/geojson/snapped_origins.geojson`
  - `outputs/figures/reachability_map.png`
  - `outputs/reports/phase4_reachability_report.md`
