# TASK_PHASE_2.md

Read `AGENTS.md` and `PROJECT_SCOPE.md` first.

## Phase 2 Goal
Create baseline visualizations and verify spatial alignment.

## Tasks
1. Plot shelters over the network.
2. Plot network with flood polygons.
3. Save quick inspection figures.
4. Confirm CRS consistency and plausible geometry.

## Expected outputs
- baseline_shelters_network.png
- baseline_network_flood.png

## Acceptance criteria
- a human can visually confirm that shelters, network, and flood polygons align plausibly
- obvious data alignment issues are resolved or documented
- network edge count is non-trivial and explicitly logged (target threshold must be documented; default >= 100 edges)
- network source is confirmed as OSM-derived in logs/artifacts
- if synthetic/fallback geometry is used, this phase is treated as failed (not accepted)
- representative OSM attributes are present and checked (e.g., `highway`, `foot`, `access`, `osmid`)

## Stop after
Baseline spatial sanity checks are complete.
Do not yet compute full reachability if baseline alignment is still broken.

## Execution Log
- Status: completed (rerun after scope reset to Tone unit)
- Completion date: 2026-03-09
- Environment: WSL local Python (`.venv/bin/python`)
- Script used:
  - `scripts/05_plot_baseline.py`
- Outputs:
  - `outputs/figures/baseline_shelters_network.png`
  - `outputs/figures/revised_baseline_shelters_network.png`
  - `outputs/figures/baseline_network_flood.png`
  - `outputs/figures/revised_baseline_network_flood.png`
  - `outputs/figures/phase2_sanity_report.md`
- Compliance note:
  - OSM-origin and official-flood checks: pass
