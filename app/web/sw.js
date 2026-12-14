// オフライン対応。アプリと経路データは通信なしでも動く。
//
// キャッシュ名を手で上げなくても更新が行き渡るようにしてある。種類ごとに扱いを分ける:
//
//   1. graph.meta.json  ネットワーク優先。小さい（7KB）ので毎回取りに行き、落ちたらキャッシュ。
//                       これだけ新しければ、新しい dataVersion が必ず画面に伝わる。
//   2. data/*?v=<hash>  内容ハッシュ付きURL。中身が変わればURLも変わるので、
//                       キャッシュ優先で再取得しない（2.4MBを毎回ダウンロードしない）。
//                       新しい版を入れたら古い版は捨てる。
//   3. それ以外の自分のファイル（HTML/JS/CSS）
//                       ネットワーク優先、つながらなければキャッシュ。以前はキャッシュ優先
//                       （stale-while-revalidate）だったが、ファイルごとに裏で更新されるため、
//                       古い app.js と新しい evacuee.js のように版の混ざった組み合わせになることがあり、
//                       そうなるとモジュールが読み込めず画面が「データを読み込んでいます」のまま止まった。
//                       HTTP キャッシュ（GitHub Pages は10分）が効くので、オンラインでも遅くはならない。
//   4. 国土地理院の地図タイル
//                       キャッシュ優先。上限を超えたら古いものから捨てる。
//
// 2 のおかげでデータ更新時にユーザーが手動で再読み込みする必要がなく、
// 3 のおかげでアプリ本体の更新もキャッシュ名の変更なしに届く。
//
// キャッシュは速くするためだけのもの。端末によっては Cache Storage が使えない・容量が足りない
// （プライベートブラウズ、ストレージの制限など）ので、キャッシュの読み書きで失敗しても
// 通信そのものは失敗させず、普通にネットワークから返す。
const APP_CACHE = 'evac-app';
const TILE_CACHE = 'evac-tiles';
const MAX_TILES = 1500;

// 起動に必要な最小限だけ先読みする。経路データは初回アクセス時に
// アプリが読み込んだものをキャッシュするので、ここには入れない（版が付くため）。
const SHELL = [
  './', 'index.html', 'manifest.webmanifest', 'ui/style.css', 'ui/app.js', 'ui/data.js', 'ui/map.js',
  'ui/format.js', 'ui/evacuee.js', 'ui/admin.js', 'core/flags.js', 'core/graph.js', 'core/profiles.js',
  'core/heap.js', 'core/cost.js', 'core/route.js', 'core/audit.js', 'core/directions.js',
  'vendor/leaflet/leaflet.js', 'vendor/leaflet/leaflet.css',
  // 辞書も入れる。オフラインでも言語を切り替えられるようにするため。
  'i18n/index.js', 'i18n/ja.js', 'i18n/en.js', 'i18n/zh.js', 'i18n/ko.js', 'i18n/th.js',
];

const VERSIONED = /\/data(-demo)?\/(graph\.bin|shelters\.json)$/;

self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(APP_CACHE)
      .then((c) => Promise.allSettled(SHELL.map((f) => c.add(f))))
      .catch(() => {}) // 先読みできない端末でも、ネットワークだけで動かす
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((ks) => Promise.all(ks.filter((k) => k !== APP_CACHE && k !== TILE_CACHE).map((k) => caches.delete(k))))
      .catch(() => {})
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET') return;
  const url = new URL(e.request.url);

  if (url.hostname === 'cyberjapandata.gsi.go.jp') return e.respondWith(safe(e, tile));
  if (url.origin !== location.origin) return;
  if (VERSIONED.test(url.pathname)) return e.respondWith(safe(e, immutable));
  // graph.meta.json もアプリ本体と同じくネットワーク優先
  e.respondWith(safe(e, networkFirst));
});

/** キャッシュ側の失敗（容量不足・使えない端末）で通信まで失敗させない。 */
async function safe(e, strategy) {
  try {
    return await strategy(e.request, e);
  } catch {
    return fetch(e.request);
  }
}

/** キャッシュへの書き込み。失敗しても応答には影響させない。 */
function save(e, cacheName, req, res, after) {
  const job = caches.open(cacheName)
    .then((c) => c.put(req, res).then(() => after && after(c)))
    .catch(() => {});
  e.waitUntil(job);
}

/** アプリ本体と graph.meta.json。つながればネットワーク、だめならキャッシュ。 */
async function networkFirst(req, e) {
  let res;
  try {
    res = await fetch(req);
  } catch (err) {
    const hit = await caches.match(req, { ignoreSearch: true }).catch(() => undefined);
    if (hit) return hit;
    throw err;
  }
  if (res.ok) save(e, APP_CACHE, req, res.clone());
  return res;
}

/** 版付きの大きいデータ。一度入れたら取り直さず、古い版を捨てる。 */
async function immutable(req, e) {
  // ignoreSearch は使わない（?v= で区別したいため）
  const hit = await caches.match(req).catch(() => undefined);
  if (hit) return hit;
  const res = await fetch(req);
  // 2.4MB の書き込みを待たずに返す
  if (res.ok) save(e, APP_CACHE, req, res.clone(), (c) => dropOtherVersions(c, new URL(req.url)));
  return res;
}

/** 同じファイルの別バージョンをキャッシュから消す（2.4MBが溜まらないように）。 */
async function dropOtherVersions(c, keep) {
  for (const k of await c.keys()) {
    const u = new URL(k.url);
    if (u.pathname === keep.pathname && u.search !== keep.search) await c.delete(k);
  }
}

async function tile(req, e) {
  const hit = await caches.match(req).catch(() => undefined);
  if (hit) return hit;
  const res = await fetch(req);
  if (res.ok) save(e, TILE_CACHE, req, res.clone(), trim);
  return res;
}

async function trim(c) {
  const keys = await c.keys();
  for (let i = 0; i < keys.length - MAX_TILES; i++) await c.delete(keys[i]);
}
