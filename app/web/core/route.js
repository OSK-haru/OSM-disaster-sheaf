// Evacuee routing: lowest-cost path from a point to the nearest suitable shelter(s).
import { MinHeap } from './heap.js';
import { snapToEdge, splitEdge, edgeCoords } from './graph.js';
import { getCosts, edgeCostDetail } from './cost.js';
import { PROFILES, DISASTERS } from './profiles.js';
import { FLAG } from './flags.js';

/** Shelters that are designated for this disaster, grouped by graph node. Memoised per graph. */
export function shelterTargets(g, shelters, disasterId) {
  g._targets ??= new Map();
  let t = g._targets.get(disasterId);
  if (t) return t;
  const key = DISASTERS[disasterId].shelterKey;
  t = new Map();
  shelters.forEach((s, i) => {
    if (!s.types || !s.types[key] || s.node < 0) return;
    if (!t.has(s.node)) t.set(s.node, []);
    t.get(s.node).push(i);
  });
  g._targets.set(disasterId, t);
  return t;
}

// Reusable Dijkstra workspace: avoids re-allocating per query (an "epoch" marks valid entries).
function workspace(g) {
  if (!g._ws) {
    g._ws = {
      dist: new Float64Array(g.N), pred: new Int32Array(g.N), seen: new Uint32Array(g.N),
      done: new Uint32Array(g.N), epoch: 0, heap: new MinHeap(4096),
    };
  }
  const ws = g._ws;
  ws.epoch++;
  ws.heap.size = 0;
  return ws;
}

/** Whether "leave before the water comes" routing is offered for this disaster. */
export const allowsEarly = (disasterId) => !!DISASTERS[disasterId]?.early;

/**
 * Find up to k routes to distinct shelters, best first.
 *
 * `early`: the person leaves before the hazard materialises, so hazard areas are not avoided.
 * Destinations are still only shelters designated for this disaster, the mobility penalties
 * still apply, and the warnings still report how far the route runs through the hazard area.
 * Ignored for disasters that do not allow it (see DISASTERS[..].early).
 * @returns {{snap, early: boolean, routes: Array}|{error: string}}
 */
export function findRoutes(g, shelters, { lon, lat, profile, disaster, k = 3, maxSnap = 800, early = false }) {
  early = early && allowsEarly(disaster);
  const snap = snapToEdge(g, lon, lat, maxSnap);
  if (!snap) return { error: 'off_network', early };
  const targets = shelterTargets(g, shelters, disaster);
  if (targets.size === 0) return { error: 'no_shelters', early };
  const cost = getCosts(g, profile, disaster, { ignoreHazard: early });
  const ws = workspace(g);
  const { dist, pred, seen, done, heap } = ws;
  const ep = ws.epoch;
  const relax = (n, d, pe) => {
    if (seen[n] !== ep || d < dist[n]) { seen[n] = ep; dist[n] = d; pred[n] = pe; heap.push(d, n); }
  };
  const e0 = snap.edge, c0 = cost[e0];
  relax(g.eu[e0], c0 * snap.t, -1);
  relax(g.ev[e0], c0 * (1 - snap.t), -1);

  const found = []; // {shelter, node, total}
  const used = new Set();
  while (heap.size > 0) {
    const n = heap.pop();
    const d = heap.lastKey;
    if (done[n] === ep) continue;
    done[n] = ep;
    if (found.length >= k && d >= found[k - 1].total) break;
    if (found.length > 0 && d > found[0].total * 4 + 500) break; // alternatives too far to be useful
    const here = targets.get(n);
    if (here) {
      for (const si of here) {
        if (used.has(si)) continue;
        used.add(si);
        found.push({ shelter: si, node: n, total: d + shelters[si].snapDist });
        found.sort((a, b) => a.total - b.total);
      }
    }
    for (let j = g.adjOff[n]; j < g.adjOff[n + 1]; j++) {
      const e = g.adjEdge[j];
      const m = g.eu[e] === n ? g.ev[e] : g.eu[e];
      if (done[m] === ep) continue;
      relax(m, d + cost[e], e);
    }
  }
  if (found.length === 0) return { snap, early, error: 'unreachable' };
  const routes = found.slice(0, k).map((f) => buildRoute(g, shelters, snap, f, pred, profile, disaster));
  return { snap, early, routes };
}

function buildRoute(g, shelters, snap, f, pred, profile, disaster) {
  const edges = [];
  let n = f.node;
  while (pred[n] !== -1) {
    const e = pred[n];
    const prev = g.eu[e] === n ? g.ev[e] : g.eu[e];
    edges.push({ e, from: prev });
    n = prev;
  }
  edges.reverse();
  const startNode = n; // the endpoint of the snapped edge the path left from
  const e0 = snap.edge;
  const parts = splitEdge(g, e0, snap.t, snap.lon, snap.lat);
  const startFrac = startNode === g.eu[e0] ? snap.t : 1 - snap.t;
  const coords = startNode === g.eu[e0] ? parts.toU : parts.toV;

  const s = shelters[f.shelter];
  const summary = new Summary(g, profile, disaster);
  summary.add(e0, startFrac);
  for (const { e, from } of edges) {
    const c = edgeCoords(g, e, from);
    coords.push(...c.slice(1));
    summary.add(e, 1);
  }
  coords.push([s.lon, s.lat]);
  const length = summary.length + snap.dist + s.snapDist;
  return {
    shelter: s,
    cost: f.total,
    length,
    seconds: length / PROFILES[profile].speed,
    coords: [[snap.lon, snap.lat], ...coords], // starts on the network at the snapped point
    warnings: summary.warnings(),
    edges: [{ e: e0, frac: startFrac }, ...edges.map((x) => ({ e: x.e, frac: 1 }))],
  };
}

// Accumulates the reasons a route is costly, for the warnings shown with it.
class Summary {
  constructor(g, profile, disaster) {
    this.g = g; this.profile = profile; this.disaster = disaster;
    this.length = 0; this.byReason = new Map(); this.stairs = 0; this.maxGrade = 0; this.crossings = 0;
    this.hazard = new Map();
  }
  add(e, frac) {
    const g = this.g;
    const d = edgeCostDetail(g, e, this.profile, this.disaster);
    const l = d.len * frac;
    this.length += l;
    if (g.flags[e] & FLAG.STAIRS) this.stairs++;
    if (!(g.flags[e] & (FLAG.STAIRS | FLAG.SLOPE_UNKNOWN))) this.maxGrade = Math.max(this.maxGrade, d.grade);
    for (const p of d.parts) {
      if (p.key === 'tactile') continue;
      if (p.key === 'crossing') { this.crossings++; continue; }
      if (p.key === 'hazard') {
        const h = this.hazard.get(p.layer) || { length: 0, maxClass: 0 };
        h.length += l; h.maxClass = Math.max(h.maxClass, p.cls);
        this.hazard.set(p.layer, h);
        continue;
      }
      if (p.m < 1.5) continue; // minor factors are not worth a warning
      this.byReason.set(p.key, (this.byReason.get(p.key) || 0) + l);
    }
  }
  warnings() {
    return {
      stairs: this.stairs,
      maxGrade: this.maxGrade,
      crossings: this.crossings,
      reasons: Object.fromEntries(this.byReason),
      hazard: Object.fromEntries(this.hazard),
    };
  }
}
