// Synthetic grid city for tests: 10 x 10 nodes, 100 m apart.
// A wall of stairs separates columns 4 and 5 on rows 0-8; row 9 is the only step-free crossing.
import { buildGraph } from '../web/core/graph.js';
import { FLAG } from '../web/core/flags.js';

export const W = 10, H = 10, STEP = 100;
export const LON0 = 140.55, LAT0 = 36.39;
const KX = (Math.PI / 180) * 6371008.8 * Math.cos((LAT0 * Math.PI) / 180);
const KY = (Math.PI / 180) * 6371008.8;
export const nodeId = (x, y) => y * W + x;
export const lonOf = (x) => LON0 + (x * STEP) / KX;
export const latOf = (y) => LAT0 + (y * STEP) / KY;

export function makeFixture({ floodRows = [] } = {}) {
  const nodeX = [], nodeY = [];
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    nodeX.push(Math.round((lonOf(x) - LON0) * 1e7));
    nodeY.push(Math.round((latOf(y) - LAT0) * 1e7));
  }
  const U = [], V = [], L = [], G = [], F = [], WAY = [], FL = [];
  const add = (a, b, flags = 0, grade = 10, way = 1) => {
    U.push(a); V.push(b); L.push(STEP); G.push(grade); F.push(flags); WAY.push(way);
    const ya = Math.floor(a / W), yb = Math.floor(b / W);
    FL.push(floodRows.includes(ya) && floodRows.includes(yb) ? 2 : 0);
  };
  for (let y = 0; y < H; y++) for (let x = 0; x + 1 < W; x++) {
    const stairs = x === 4 && y < 9;
    add(nodeId(x, y), nodeId(x + 1, y), stairs ? FLAG.STAIRS : 0, 10, stairs ? 1000 + y : 100 + y);
  }
  for (let y = 0; y + 1 < H; y++) for (let x = 0; x < W; x++) add(nodeId(x, y), nodeId(x, y + 1), 0, 10, 200 + x);
  const E = U.length, N = W * H;
  const meta = { nodeCount: N, edgeCount: E, origin: [LON0, LAT0], scale: 1e7 };
  const g = buildGraph(meta, {
    nodeX: Int32Array.from(nodeX), nodeY: Int32Array.from(nodeY),
    edgeU: Uint32Array.from(U), edgeV: Uint32Array.from(V), edgeLen: Float32Array.from(L),
    edgeGrade: Uint8Array.from(G), edgeFlags: Uint16Array.from(F), edgeWay: Uint32Array.from(WAY),
    hz_flood: Uint8Array.from(FL),
    geomOff: new Uint32Array(E + 1),
  });
  const all = { tsunami: true, flood: true, takashio: true, landslide: true, earthquake: true };
  const shelters = [
    { id: 's1', name: '東避難所', lon: lonOf(9), lat: latOf(0), node: nodeId(9, 0), snapDist: 0, types: all, hazardAt: {} },
    { id: 's2', name: '津波以外の避難所', lon: lonOf(0), lat: latOf(9), node: nodeId(0, 9), snapDist: 0,
      types: { ...all, tsunami: false }, hazardAt: { flood: 2 } },
  ];
  return { g, shelters };
}
