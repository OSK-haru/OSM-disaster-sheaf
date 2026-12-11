// Graph loading and spatial lookup. Pure module: no DOM access.
import { HAZARD_LAYERS } from './flags.js';

const DTYPES = {
  int32: Int32Array, uint32: Uint32Array, float32: Float32Array,
  uint16: Uint16Array, uint8: Uint8Array,
};

/**
 * Decode a graph from its manifest (meta.json) and binary buffer (graph.bin).
 * Arrays are stored little-endian and 8-byte aligned by the build script.
 */
export function decodeGraph(meta, buffer) {
  const a = {};
  for (const [name, spec] of Object.entries(meta.arrays)) {
    const T = DTYPES[spec.dtype];
    if (!T) throw new Error(`unknown dtype ${spec.dtype}`);
    a[name] = new T(buffer, spec.offset, spec.length);
  }
  return buildGraph(meta, a);
}

/** Build a graph object from plain arrays (also used by tests). */
export function buildGraph(meta, a) {
  const N = meta.nodeCount;
  const E = meta.edgeCount;
  const [lon0, lat0] = meta.origin;
  const s = meta.scale;
  const lon = new Float64Array(N);
  const lat = new Float64Array(N);
  for (let i = 0; i < N; i++) {
    lon[i] = lon0 + a.nodeX[i] / s;
    lat[i] = lat0 + a.nodeY[i] / s;
  }
  const hz = {};
  for (const h of HAZARD_LAYERS) hz[h] = a[`hz_${h}`] || new Uint8Array(E);

  // CSR adjacency (undirected: each edge appears for both end points).
  const deg = new Uint32Array(N + 1);
  for (let e = 0; e < E; e++) { deg[a.edgeU[e] + 1]++; deg[a.edgeV[e] + 1]++; }
  for (let i = 0; i < N; i++) deg[i + 1] += deg[i];
  const adjOff = deg;
  const fill = adjOff.slice(0, N);
  const adjEdge = new Uint32Array(2 * E);
  for (let e = 0; e < E; e++) {
    adjEdge[fill[a.edgeU[e]]++] = e;
    adjEdge[fill[a.edgeV[e]]++] = e;
  }

  const g = {
    meta, N, E, lon, lat,
    eu: a.edgeU, ev: a.edgeV, len: a.edgeLen, grade: a.edgeGrade, flags: a.edgeFlags,
    wayId: a.edgeWay || new Uint32Array(E),
    inCity: a.nodeInCity || new Uint8Array(N).fill(1),
    hz,
    geomOff: a.geomOff || new Uint32Array(E + 1),
    geomX: a.geomX || new Int32Array(0),
    geomY: a.geomY || new Int32Array(0),
    adjOff, adjEdge,
  };
  g.index = buildSegmentIndex(g);
  return g;
}

/** Coordinates of edge e from u to v (including intermediate geometry) as [[lon,lat],...]. */
export function edgeCoords(g, e, fromNode) {
  const [lon0, lat0] = g.meta.origin;
  const s = g.meta.scale;
  const pts = [[g.lon[g.eu[e]], g.lat[g.eu[e]]]];
  for (let k = g.geomOff[e]; k < g.geomOff[e + 1]; k++) {
    pts.push([lon0 + g.geomX[k] / s, lat0 + g.geomY[k] / s]);
  }
  pts.push([g.lon[g.ev[e]], g.lat[g.ev[e]]]);
  if (fromNode !== undefined && fromNode === g.ev[e]) pts.reverse();
  return pts;
}

// Local equirectangular projection (metres) around the graph origin. Accurate to well under 1%
// over a city-sized area, which is enough for snapping and distance display.
const R = 6371008.8;
export function projector(lat0) {
  const kx = (Math.PI / 180) * R * Math.cos((lat0 * Math.PI) / 180);
  const ky = (Math.PI / 180) * R;
  return { kx, ky };
}

export function haversine(lon1, lat1, lon2, lat2) {
  const r = Math.PI / 180;
  const dLat = (lat2 - lat1) * r;
  const dLon = (lon2 - lon1) * r;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}

const CELL = 100; // metres

function buildSegmentIndex(g) {
  const { kx, ky } = projector(g.meta.origin[1]);
  const [lon0, lat0] = g.meta.origin;
  const cells = new Map();
  const key = (cx, cy) => cx * 100003 + cy;
  for (let e = 0; e < g.E; e++) {
    const pts = edgeCoords(g, e);
    let off = 0; // cumulative metres along edge
    for (let i = 0; i + 1 < pts.length; i++) {
      const x1 = (pts[i][0] - lon0) * kx, y1 = (pts[i][1] - lat0) * ky;
      const x2 = (pts[i + 1][0] - lon0) * kx, y2 = (pts[i + 1][1] - lat0) * ky;
      const segLen = Math.hypot(x2 - x1, y2 - y1);
      const cx0 = Math.floor(Math.min(x1, x2) / CELL), cx1 = Math.floor(Math.max(x1, x2) / CELL);
      const cy0 = Math.floor(Math.min(y1, y2) / CELL), cy1 = Math.floor(Math.max(y1, y2) / CELL);
      const seg = [e, x1, y1, x2, y2, off, segLen];
      for (let cx = cx0; cx <= cx1; cx++) for (let cy = cy0; cy <= cy1; cy++) {
        const k = key(cx, cy);
        let list = cells.get(k);
        if (!list) cells.set(k, (list = []));
        list.push(seg);
      }
      off += segLen;
    }
  }
  return { cells, key, kx, ky };
}

/**
 * Snap a point to the nearest edge. Returns {edge, t, dist, lon, lat} where t is the fraction
 * of the edge's geometric length from u, or null when nothing lies within maxDist metres.
 */
export function snapToEdge(g, lon, lat, maxDist = 800) {
  const { cells, key, kx, ky } = g.index;
  const [lon0, lat0] = g.meta.origin;
  const px = (lon - lon0) * kx, py = (lat - lat0) * ky;
  const cx = Math.floor(px / CELL), cy = Math.floor(py / CELL);
  let best = null;
  const maxRing = Math.ceil(maxDist / CELL);
  for (let ring = 0; ring <= maxRing; ring++) {
    for (let dx = -ring; dx <= ring; dx++) for (let dy = -ring; dy <= ring; dy++) {
      if (Math.max(Math.abs(dx), Math.abs(dy)) !== ring) continue;
      const list = cells.get(key(cx + dx, cy + dy));
      if (!list) continue;
      for (const [e, x1, y1, x2, y2, off, segLen] of list) {
        const vx = x2 - x1, vy = y2 - y1;
        const l2 = vx * vx + vy * vy;
        let u = l2 > 0 ? ((px - x1) * vx + (py - y1) * vy) / l2 : 0;
        u = Math.max(0, Math.min(1, u));
        const qx = x1 + u * vx, qy = y1 + u * vy;
        const d = Math.hypot(px - qx, py - qy);
        if (!best || d < best.dist) {
          best = { edge: e, along: off + u * segLen, dist: d, lon: lon0 + qx / kx, lat: lat0 + qy / ky };
        }
      }
    }
    // Any segment in a ring further out is at least (ring * CELL) away.
    if (best && best.dist <= ring * CELL) break;
  }
  if (!best || best.dist > maxDist) return null;
  const total = edgeGeomLength(g, best.edge);
  best.t = total > 0 ? Math.min(1, best.along / total) : 0;
  return best;
}

function edgeGeomLength(g, e) {
  const pts = edgeCoords(g, e);
  let s = 0;
  for (let i = 0; i + 1 < pts.length; i++) s += haversine(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]);
  return s;
}

/** Split edge e's polyline at fraction t. Returns {toU: coords from point to u, toV: coords from point to v}. */
export function splitEdge(g, e, t, lon, lat) {
  const pts = edgeCoords(g, e);
  const segs = [];
  let total = 0;
  for (let i = 0; i + 1 < pts.length; i++) {
    const d = haversine(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]);
    segs.push(d); total += d;
  }
  const target = t * total;
  let acc = 0, i = 0;
  while (i < segs.length - 1 && acc + segs[i] < target) { acc += segs[i]; i++; }
  const before = pts.slice(0, i + 1);
  const after = pts.slice(i + 1);
  return { toU: [[lon, lat], ...before.reverse()], toV: [[lon, lat], ...after] };
}
