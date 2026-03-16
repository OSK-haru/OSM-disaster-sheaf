# Tone River Flood Evacuation Accessibility PoC

## Purpose
This repository hosts a phased PoC to test flood-time evacuation accessibility for wheelchair users in a local study window overlapping the Kanto Bureau Tone River official flood unit.

## Fixed scope
- Geography: Tone River official flood unit (`A31a-20-24_83_8303030001_10.geojson`) and a local overlapping study window
- Hazard: flood only
- Flood representation: polygons
- User profile: wheelchair users only
- Wheelchair rules:
  - flood affected edge = blocked
  - stairs = blocked
  - non-walkable edge = blocked
- Output format: GeoJSON

## Non-goals
- nationwide or multi-city expansion
- multi-hazard support
- production deployment
- polished frontend
- full accessibility realism

## Phase status
- Phase 0: completed (scope reset)
- Phase 1: ready

## Repository layout
- `tasks/`: phase task files
- `data/raw/`: raw datasets
- `data/processed/`: normalized datasets
- `scripts/`: runnable scripts
- `core/`: reusable modules
- `outputs/geojson/`: exported GeoJSON outputs
- `outputs/figures/`: exported figures

## How to run
1. Read `AGENTS.md` and `PROJECT_SCOPE.md`.
2. Check `tasks/TASK_CURRENT.md`.
3. Run only the active phase scripts.

Example for future phases:
```bash
./.venv/bin/python scripts/<phase_script>.py
```
