// Latency check on a city-sized random graph: node test/perf.mjs
import { buildGraph } from '../web/core/graph.js';
import { findRoutes } from '../web/core/route.js';
import { auditCity } from '../web/core/audit.js';
import { getCosts } from '../web/core/cost.js';

const W = 400, H = 400, STEP = 40; // 160k nodes, ~320k edges, 16 km x 16 km
const KX = 111320 * Math.cos(36.4 * Math.PI / 180), KY = 110950;
const nodeX = new Int32Array(W * H), nodeY = new Int32Array(W * H);
for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) { nodeX[j * W + i] = Math.round(((i * STEP) / KX) * 1e7); nodeY[j * W + i] = Math.round(((j * STEP) / KY) * 1e7); }
const U = [], V = [];
for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) { if (i + 1 < W) { U.push(j * W + i); V.push(j * W + i + 1); } if (j + 1 < H) { U.push(j * W + i); V.push((j + 1) * W + i); } }
const E = U.length;
const rnd = (() => { let s = 1; return () => ((s = (s * 16807) % 2147483647) / 2147483647); })();
const t0 = performance.now();
const g = buildGraph({ nodeCount: W * H, edgeCount: E, origin: [140.45, 36.33], scale: 1e7 }, {
  nodeX, nodeY, edgeU: Uint32Array.from(U), edgeV: Uint32Array.from(V), edgeLen: new Float32Array(E).fill(STEP),
  edgeGrade: Uint8Array.from({ length: E }, () => Math.floor(rnd() * 120)),
  edgeFlags: Uint16Array.from({ length: E }, () => (rnd() < 0.01 ? 1 : 0)),
  hz_tsunami: Uint8Array.from({ length: E }, (_, e) => (U[e] % W > 320 ? 2 : 0)),
  geomOff: new Uint32Array(E + 1),
});
const t1 = performance.now();
const shelters = Array.from({ length: 120 }, (_, k) => { const n = Math.floor(rnd() * W * H); return { id: 'x' + k, node: n, snapDist: 0, lon: 0, lat: 0, types: { tsunami: true } }; });
for (const s of shelters) { s.lon = g.lon[s.node]; s.lat = g.lat[s.node]; }
const t2 = performance.now(); getCosts(g, 'wheelchair', 'tsunami'); const t3 = performance.now();
const times = [];
for (let k = 0; k < 50; k++) {
  const n = Math.floor(rnd() * W * H);
  const a = performance.now();
  const r = findRoutes(g, shelters, { lon: g.lon[n] + 1e-5, lat: g.lat[n], profile: 'wheelchair', disaster: 'tsunami' });
  times.push(performance.now() - a);
  if (!r.routes) throw new Error(JSON.stringify(r));
}
times.sort((a, b) => a - b);
const a0 = performance.now(); const au = auditCity(g, shelters, { profile: 'wheelchair', disaster: 'tsunami' }); const a1 = performance.now();
console.log(JSON.stringify({ nodes: g.N, edges: g.E, loadIndexMs: Math.round(t1 - t0), costsMs: Math.round(t3 - t2),
  routeMedianMs: +times[25].toFixed(1), routeP95Ms: +times[47].toFixed(1), auditMs: Math.round(a1 - a0), critical: au.critical.length }));
