// Edge cost model: cost = length × (product of multipliers) + additive penalties.
import { FLAG } from './flags.js';
import { PROFILES, DISASTERS, slopeMultiplier } from './profiles.js';

const WATER_LAYERS = new Set(['flood', 'tsunami', 'takashio']);

function hazardMultiplier(g, e, disaster, profile) {
  let m = 1;
  let worst = null;
  for (const [layer, table] of Object.entries(disaster.layers)) {
    const cls = g.hz[layer][e];
    if (!cls) continue;
    let hm = table[Math.min(cls, table.length - 1)];
    hm = 1 + (hm - 1) * profile.hazardScale;
    if (WATER_LAYERS.has(layer)) hm = Math.max(hm, profile.waterMin);
    if (hm > m) { m = hm; worst = { layer, cls }; }
  }
  return { m, worst };
}

/**
 * Break an edge's cost into factors. Used for explanations; the hot loop uses edgeCosts().
 * With `ignoreHazard` the hazard factor is still reported in `parts` (so warnings can say how
 * far a route runs through a hazard area) but is not applied to the cost.
 */
export function edgeCostDetail(g, e, profileId, disasterId, { ignoreHazard = false } = {}) {
  const p = PROFILES[profileId];
  const d = DISASTERS[disasterId];
  const f = g.flags[e];
  const len = g.len[e];
  const grade = g.grade[e] / 1000; // stored in 0.1% units
  const parts = [];
  let mult = 1;
  const apply = (key, m) => { if (m !== 1) { mult *= m; parts.push({ key, m }); } };

  const isStairs = (f & FLAG.STAIRS) && !((f & FLAG.RAMP) && profileId !== 'none');
  if (isStairs) apply('stairs', p.stairs);
  else if (!(f & FLAG.SLOPE_UNKNOWN)) apply('slope', slopeMultiplier(p, grade));
  if (f & FLAG.UNPAVED) apply('unpaved', p.unpaved);
  if (f & FLAG.MAJOR_NO_SIDEWALK) apply('no_sidewalk', p.majorNoSidewalk);
  if (f & FLAG.TACTILE) apply('tactile', p.tactile);
  if (f & FLAG.NARROW) apply('narrow', p.narrow);
  if ((f & FLAG.WHEELCHAIR_NO) && !(f & FLAG.WHEELCHAIR_YES)) apply('wheelchair_no', p.wheelchairNo);
  const hz = hazardMultiplier(g, e, d, p);
  if (hz.m !== 1) {
    if (!ignoreHazard) mult *= hz.m;
    parts.push({ key: 'hazard', m: hz.m, ...hz.worst, ignored: ignoreHazard });
  }
  let add = 0;
  if (f & FLAG.CROSSING_UNSIGNALED) { add += p.crossingUnsignaled; if (p.crossingUnsignaled) parts.push({ key: 'crossing', add: p.crossingUnsignaled }); }
  return { len, grade, cost: len * mult + add, mult, add, parts };
}

/** Cost of every edge for (profile, disaster) as a Float64Array. */
export function edgeCosts(g, profileId, disasterId, opts = {}) {
  const out = new Float64Array(g.E);
  for (let e = 0; e < g.E; e++) out[e] = edgeCostDetail(g, e, profileId, disasterId, opts).cost;
  return out;
}

const cache = new Map();
/** Memoised edgeCosts; costs for one graph and one (profile, disaster, mode) are computed once. */
export function getCosts(g, profileId, disasterId, { ignoreHazard = false } = {}) {
  const key = `${profileId}|${disasterId}${ignoreHazard ? '|nohz' : ''}`;
  let byGraph = cache.get(g);
  if (!byGraph) cache.set(g, (byGraph = new Map()));
  let c = byGraph.get(key);
  if (!c) byGraph.set(key, (c = edgeCosts(g, profileId, disasterId, { ignoreHazard })));
  return c;
}

// 警告と行政向け分析で使う理由コード。表示名は web/i18n/ の reason.<code>。
export const REASONS = Object.freeze(['stairs', 'slope', 'unpaved', 'no_sidewalk', 'tactile',
                                      'narrow', 'wheelchair_no', 'hazard', 'crossing']);

/** The factor that adds the most cost to edge e (for explanations), or null. */
export function mainReason(detail) {
  let best = null, bestExtra = 0;
  for (const p of detail.parts) {
    const extra = p.add !== undefined ? p.add : detail.len * (p.m - 1);
    if (extra > bestExtra) { bestExtra = extra; best = p; }
  }
  return best;
}
