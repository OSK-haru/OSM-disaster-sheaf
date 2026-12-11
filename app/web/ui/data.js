// Loads the routing data once and keeps it in memory. Starts on page load so it is ready by the
// time the person has chosen their conditions.
import { decodeGraph } from '../core/graph.js';

export const DEMO = new URLSearchParams(location.search).has('demo');
const BASE = DEMO ? 'data-demo/' : 'data/';

let promise = null;
export function loadData() {
  promise ??= (async () => {
    const [meta, bin, shelters] = await Promise.all([
      fetch(BASE + 'graph.meta.json').then(ok).then((r) => r.json()),
      fetch(BASE + 'graph.bin').then(ok).then((r) => r.arrayBuffer()),
      fetch(BASE + 'shelters.json').then(ok).then((r) => r.json()),
    ]);
    const graph = decodeGraph(meta, bin);
    return { meta, graph, shelters };
  })();
  return promise;
}

function ok(r) {
  if (!r.ok) throw new Error(`データを読み込めませんでした (${r.status})`);
  return r;
}
