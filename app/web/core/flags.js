// Edge attribute bit flags. Shared contract between build/build_data.py and the JS core.
// Keep in sync with FLAG_* constants in build/graph_build.py.
export const FLAG = Object.freeze({
  STAIRS: 1 << 0,            // highway=steps or stairs=yes
  MAJOR_NO_SIDEWALK: 1 << 1, // trunk/primary/secondary/tertiary carriageway without a mapped sidewalk
  TACTILE: 1 << 2,           // tactile_paving=yes
  CROSSING_UNSIGNALED: 1 << 3, // footway=crossing without traffic signals
  UNPAVED: 1 << 4,           // gravel, dirt, grass, ...
  RAMP: 1 << 5,              // ramp / ramp:wheelchair=yes (stairs with a ramp)
  BRIDGE: 1 << 6,            // bridge: DEM slope unreliable, grade from end points only
  TUNNEL: 1 << 7,
  FOOTWAY: 1 << 8,           // dedicated pedestrian way (footway, pedestrian, path, sidewalk)
  MAJOR_ROAD: 1 << 9,        // trunk/primary/secondary
  WHEELCHAIR_NO: 1 << 10,    // wheelchair=no
  WHEELCHAIR_YES: 1 << 11,   // wheelchair=yes
  SLOPE_UNKNOWN: 1 << 12,    // no elevation available
  NARROW: 1 << 13,           // width < 1.0 m
});

// Hazard layers stored per edge as a class code (Uint8).
// Water layers (flood, tsunami, takashio): 0 none, 1 <0.5m, 2 0.5-3m, 3 3-5m, 4 5-10m, 5 10-20m, 6 >=20m, 7 present/depth unknown
// landslide: 0 none, 1 土砂災害警戒区域, 2 土砂災害特別警戒区域
export const HAZARD_LAYERS = Object.freeze(['flood', 'tsunami', 'takashio', 'landslide']);
export const WATER_DEPTH_LABEL = Object.freeze([
  'なし', '0.5m未満', '0.5〜3m', '3〜5m', '5〜10m', '10〜20m', '20m以上', '深さ不明',
]);
