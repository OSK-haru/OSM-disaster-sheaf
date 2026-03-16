# PROJECT_SCOPE.md

## Fixed scope for the current PoC

### Geography
- Target official unit: Kanto Bureau A31 assumed-maximum flood unit for Tone River
- Unit file: `A31a-20-24_83_8303030001_10.geojson`
- Study window: local window that intersects the Tone River official unit and has usable shelters/network context

### Hazard
- Flood only

### Flood representation
- Use flood polygons

### User profile
- Wheelchair users only

### Wheelchair edge rules
- flood affected edge = blocked
- stairs = blocked
- non-walkable edge = blocked

### Primary objective
Determine whether wheelchair users can reach evacuation shelters during flood conditions
in the Tone River unit study window, and identify unreachable zones and their causes.

### Required output format
- GeoJSON

### Minimum successful outputs
1. Shelter GeoJSON
2. Study area GeoJSON
3. Network edges GeoJSON
4. Flood-overlaid constrained edges GeoJSON
5. Reachability result GeoJSON
6. Failure reason GeoJSON
7. One intervention comparison GeoJSON

### Current non-goals
- nationwide support
- multi-hazard support
- polished frontend
- production deployment
- full accessibility realism
- multi-river generalization in this run
