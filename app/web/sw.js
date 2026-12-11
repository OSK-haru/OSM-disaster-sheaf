// Offline support: the app and its routing data keep working without a connection.
const APP_CACHE = 'evac-app-v1';
const TILE_CACHE = 'evac-tiles-v1';
const MAX_TILES = 1500;
const APP_FILES = [
  './', 'index.html', 'manifest.webmanifest', 'ui/style.css', 'ui/app.js', 'ui/data.js', 'ui/map.js', 'ui/format.js',
  'ui/evacuee.js', 'ui/admin.js', 'core/flags.js', 'core/graph.js', 'core/profiles.js', 'core/heap.js', 'core/cost.js',
  'core/route.js', 'core/audit.js', 'core/directions.js', 'vendor/leaflet/leaflet.js', 'vendor/leaflet/leaflet.css',
  'data/graph.meta.json', 'data/graph.bin', 'data/shelters.json',
];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(APP_CACHE).then((c) => Promise.allSettled(APP_FILES.map((f) => c.add(f)))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== APP_CACHE && k !== TILE_CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET') return;
  if (url.hostname === 'cyberjapandata.gsi.go.jp') {
    e.respondWith(caches.open(TILE_CACHE).then(async (c) => {
      const hit = await c.match(e.request);
      if (hit) return hit;
      const res = await fetch(e.request);
      if (res.ok) { c.put(e.request, res.clone()); trim(c); }
      return res;
    }));
    return;
  }
  if (url.origin !== location.origin) return;
  // Cache first for speed; refresh in the background so new data arrives on the next visit.
  e.respondWith(caches.open(APP_CACHE).then(async (c) => {
    const hit = await c.match(e.request, { ignoreSearch: true });
    const net = fetch(e.request).then((res) => { if (res.ok) c.put(e.request, res.clone()); return res; }).catch(() => hit);
    return hit || net;
  }));
});
async function trim(c) {
  const keys = await c.keys();
  for (let i = 0; i < keys.length - MAX_TILES; i++) await c.delete(keys[i]);
}
