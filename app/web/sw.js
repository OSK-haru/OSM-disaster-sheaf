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
//                       キャッシュ優先で即表示し、裏で取り直して次回に反映（stale-while-revalidate）。
//   4. 国土地理院の地図タイル
//                       キャッシュ優先。上限を超えたら古いものから捨てる。
//
// 2 のおかげでデータ更新時にユーザーが手動で再読み込みする必要がなく、
// 3 のおかげでアプリ本体の更新もキャッシュ名の変更なしに届く。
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
const META = /\/data(-demo)?\/graph\.meta\.json$/;

self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(APP_CACHE)
      .then((c) => Promise.allSettled(SHELL.map((f) => c.add(f))))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((ks) => Promise.all(ks.filter((k) => k !== APP_CACHE && k !== TILE_CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET') return;
  const url = new URL(e.request.url);

  if (url.hostname === 'cyberjapandata.gsi.go.jp') return e.respondWith(tile(e.request));
  if (url.origin !== location.origin) return;
  if (META.test(url.pathname)) return e.respondWith(networkFirst(e.request));
  if (VERSIONED.test(url.pathname)) return e.respondWith(immutable(e.request, url));
  e.respondWith(staleWhileRevalidate(e.request));
});

/** 小さく、常に新しくあってほしいもの（graph.meta.json）。 */
async function networkFirst(req) {
  const c = await caches.open(APP_CACHE);
  try {
    const res = await fetch(req);
    if (res.ok) c.put(req, res.clone());
    return res;
  } catch {
    const hit = await c.match(req, { ignoreSearch: true });
    if (hit) return hit;
    throw new Error('オフラインで、保存されたデータもありません');
  }
}

/** 版付きの大きいデータ。一度入れたら取り直さず、古い版を捨てる。 */
async function immutable(req, url) {
  const c = await caches.open(APP_CACHE);
  const hit = await c.match(req); // ignoreSearch は使わない（?v= で区別したいため）
  if (hit) return hit;
  const res = await fetch(req);
  if (res.ok) {
    await c.put(req, res.clone());
    await dropOtherVersions(c, url);
  }
  return res;
}

/** 同じファイルの別バージョンをキャッシュから消す（2.4MBが溜まらないように）。 */
async function dropOtherVersions(c, keep) {
  for (const k of await c.keys()) {
    const u = new URL(k.url);
    if (u.pathname === keep.pathname && u.search !== keep.search) await c.delete(k);
  }
}

/** アプリ本体。すぐ出して裏で更新する。 */
async function staleWhileRevalidate(req) {
  const c = await caches.open(APP_CACHE);
  const hit = await c.match(req, { ignoreSearch: true });
  const net = fetch(req).then((res) => {
    if (res.ok) c.put(req, res.clone());
    return res;
  }).catch(() => hit);
  return hit || net;
}

async function tile(req) {
  const c = await caches.open(TILE_CACHE);
  const hit = await c.match(req);
  if (hit) return hit;
  const res = await fetch(req);
  if (res.ok) { c.put(req, res.clone()); trim(c); }
  return res;
}

async function trim(c) {
  const keys = await c.keys();
  for (let i = 0; i < keys.length - MAX_TILES; i++) await c.delete(keys[i]);
}
