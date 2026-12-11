// City audit: where does a profile/disaster combination make evacuation costlier, and which
// structures cause it? Runs a multi-source shortest-path search from every suitable shelter.
import { MinHeap } from './heap.js';
import { getCosts, edgeCostDetail, mainReason } from './cost.js';
import { shelterTargets } from './route.js';
import { DISASTERS, PROFILES } from './profiles.js';
import { projector } from './graph.js';

function multiSource(g, cost, sources) {
  const dist = new Float64Array(g.N).fill(Infinity);
  const pred = new Int32Array(g.N).fill(-1);
  const order = new Uint32Array(g.N);
  let settled = 0;
  const done = new Uint8Array(g.N);
  const heap = new MinHeap(8192);
  for (const [n, d0] of sources) if (d0 < dist[n]) { dist[n] = d0; heap.push(d0, n); }
  while (heap.size > 0) {
    const n = heap.pop();
    if (done[n]) continue;
    done[n] = 1;
    order[settled++] = n;
    const d = dist[n];
    for (let j = g.adjOff[n]; j < g.adjOff[n + 1]; j++) {
      const e = g.adjEdge[j];
      const m = g.eu[e] === n ? g.ev[e] : g.eu[e];
      const nd = d + cost[e];
      if (nd < dist[m]) { dist[m] = nd; pred[m] = e; heap.push(nd, m); }
    }
  }
  return { dist, pred, order: order.subarray(0, settled) };
}

/**
 * @param {object} opts
 * @param {string} opts.profile
 * @param {string} opts.disaster
 * @param {number[]} [opts.bbox] [west, south, east, north] to restrict the analysed origins
 * @param {number} [opts.topK=30]
 * @param {number} [opts.cellSize=250] metres
 */
export function auditCity(g, shelters, { profile, disaster, bbox = null, topK = 30, cellSize = 250 }) {
  const t0 = typeof performance !== 'undefined' ? performance.now() : Date.now();
  const targets = shelterTargets(g, shelters, disaster);
  const sources = [];
  for (const [node, list] of targets) {
    sources.push([node, Math.min(...list.map((i) => shelters[i].snapDist))]);
  }
  const cost = getCosts(g, profile, disaster);
  const P = multiSource(g, cost, sources); // penalised
  const B = multiSource(g, g.len, sources); // plain walking distance (baseline)

  // Walking length along the penalised path, accumulated outward from the shelters.
  const lenP = new Float64Array(g.N).fill(Infinity);
  for (const [n, d0] of sources) lenP[n] = Math.min(lenP[n], d0);
  for (const n of P.order) {
    const e = P.pred[n];
    if (e < 0) continue;
    const parent = g.eu[e] === n ? g.ev[e] : g.eu[e];
    lenP[n] = lenP[parent] + g.len[e];
  }

  const inScope = new Uint8Array(g.N);
  let considered = 0;
  for (let n = 0; n < g.N; n++) {
    if (!g.inCity[n]) continue;
    if (bbox && (g.lon[n] < bbox[0] || g.lon[n] > bbox[2] || g.lat[n] < bbox[1] || g.lat[n] > bbox[3])) continue;
    inScope[n] = 1; considered++;
  }

  // How many analysed origins would use each edge on their plain shortest path (baseline tree).
  // A penalised edge on many baseline paths is a structure that forces detours or slows people.
  const sub = new Float64Array(g.N);
  for (let n = 0; n < g.N; n++) sub[n] = inScope[n];
  const usage = new Float64Array(g.E);
  for (let i = B.order.length - 1; i >= 0; i--) {
    const n = B.order[i];
    const e = B.pred[n];
    if (e < 0) continue;
    const parent = g.eu[e] === n ? g.ev[e] : g.eu[e];
    usage[e] += sub[n];
    sub[parent] += sub[n];
  }

  const speed = PROFILES[profile].speed;
  let unreachable = 0, over15 = 0, over3 = 0;
  const extras = [];
  const { kx, ky } = projector(g.meta.origin[1]);
  const [lon0, lat0] = g.meta.origin;
  const cells = new Map();
  for (let n = 0; n < g.N; n++) {
    if (!inScope[n]) continue;
    const cx = Math.floor(((g.lon[n] - lon0) * kx) / cellSize);
    const cy = Math.floor(((g.lat[n] - lat0) * ky) / cellSize);
    const key = `${cx},${cy}`;
    let c = cells.get(key);
    if (!c) cells.set(key, (c = { cx, cy, n: 0, unreachable: 0, ratios: [], extraMax: 0, timeMax: 0 }));
    c.n++;
    if (!isFinite(P.dist[n]) || !isFinite(B.dist[n])) { unreachable++; c.unreachable++; continue; }
    const ratio = B.dist[n] > 1 ? P.dist[n] / B.dist[n] : 1;
    const extra = Math.max(0, lenP[n] - B.dist[n]);
    if (ratio > 1.5) over15++;
    if (ratio > 3) over3++;
    extras.push(extra);
    c.ratios.push(ratio);
    c.extraMax = Math.max(c.extraMax, extra);
    c.timeMax = Math.max(c.timeMax, lenP[n] / speed);
  }
  const cellList = [];
  for (const c of cells.values()) {
    c.ratios.sort((a, b) => a - b);
    const med = c.ratios.length ? c.ratios[c.ratios.length >> 1] : Infinity;
    const toLon = (x) => lon0 + (x * cellSize) / kx;
    const toLat = (y) => lat0 + (y * cellSize) / ky;
    cellList.push({
      bounds: [toLon(c.cx), toLat(c.cy), toLon(c.cx + 1), toLat(c.cy + 1)],
      n: c.n, unreachable: c.unreachable, medianRatio: med,
      extraMax: c.extraMax, minutesMax: c.timeMax / 60,
    });
  }

  // Rank penalised edges by (origins using them) × (extra cost they add), grouped by OSM way and reason.
  const groups = new Map();
  for (let e = 0; e < g.E; e++) {
    if (usage[e] === 0) continue;
    const extra = cost[e] - g.len[e];
    if (extra <= 1) continue;
    const det = edgeCostDetail(g, e, profile, disaster);
    const r = mainReason(det);
    if (!r) continue;
    const reasonKey = r.key === 'hazard' ? `hazard:${r.layer}` : r.key;
    const gk = `${g.wayId[e]}|${reasonKey}`;
    let grp = groups.get(gk);
    if (!grp) groups.set(gk, (grp = { wayId: g.wayId[e], reason: r.key, layer: r.layer, cls: 0, maxGrade: 0, score: 0, users: 0, edges: [] }));
    grp.score += usage[e] * extra;
    grp.users = Math.max(grp.users, usage[e]);
    grp.cls = Math.max(grp.cls, r.cls || 0);
    grp.maxGrade = Math.max(grp.maxGrade, det.grade);
    grp.edges.push(e);
  }
  const critical = [...groups.values()].sort((a, b) => b.score - a.score).slice(0, topK);

  // Designated shelters that themselves lie in this disaster's hazard area.
  const shelterIssues = [];
  const key = DISASTERS[disaster].shelterKey;
  for (const s of shelters) {
    if (!s.types?.[key]) continue;
    for (const layer of Object.keys(DISASTERS[disaster].layers)) {
      const cls = s.hazardAt?.[layer] || 0;
      if (cls > 0) shelterIssues.push({ shelter: s, layer, cls });
    }
    if (s.node < 0 || !isFinite(B.dist[s.node])) shelterIssues.push({ shelter: s, layer: 'network', cls: 0 });
  }

  extras.sort((a, b) => a - b);
  const t1 = typeof performance !== 'undefined' ? performance.now() : Date.now();
  return {
    profile, disaster, bbox,
    summary: {
      considered, unreachable,
      shareOver15: considered ? over15 / considered : 0,
      shareOver3: considered ? over3 / considered : 0,
      medianExtra: extras.length ? extras[extras.length >> 1] : 0,
      p90Extra: extras.length ? extras[Math.floor(extras.length * 0.9)] : 0,
      shelters: sources.length,
      millis: t1 - t0,
    },
    cells: cellList,
    critical,
    shelterIssues,
    nodeCost: P.dist, nodeBase: B.dist,
  };
}
