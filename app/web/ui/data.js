// Loads the routing data once and keeps it in memory. Starts on page load so it is ready by the
// time the person has chosen their conditions.
//
// graph.meta.json を先に読み、そこに書かれた dataVersion を graph.bin と shelters.json の
// `?v=` に付ける。meta は Service Worker がネットワーク優先で扱うので、データを更新すると
// 次に開いた時点で新しい版のURLになり、ユーザーの操作なしに新しいデータが読み込まれる。
// 逆に版が変わっていなければURLも同じままで、2.4MBを取り直さない。
import { decodeGraph } from '../core/graph.js';

export const DEMO = new URLSearchParams(location.search).has('demo');
const BASE = DEMO ? 'data-demo/' : 'data/';

let promise = null;
export function loadData() {
  promise ??= (async () => {
    const meta = await fetch(BASE + 'graph.meta.json').then(ok).then((r) => r.json());
    // dataVersion はデモデータや古い生成物にはないので、その場合は素のURLで読む。
    const v = meta.dataVersion ? `?v=${encodeURIComponent(meta.dataVersion)}` : '';
    const [bin, shelters] = await Promise.all([
      fetch(BASE + 'graph.bin' + v).then(ok).then((r) => r.arrayBuffer()),
      fetch(BASE + 'shelters.json' + v).then(ok).then((r) => r.json()),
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
