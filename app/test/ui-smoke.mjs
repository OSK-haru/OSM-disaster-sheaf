// UI smoke test without a browser: runs the real UI modules in jsdom with a stub Leaflet and
// the demo data. Checks both flows end to end. Run: npm run test:ui  (needs `npm install`)
import { JSDOM } from 'jsdom';
import { readFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const web = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'web');
const html = readFileSync(path.join(web, 'index.html'), 'utf8').replace(/<script[\s\S]*?<\/script>/g, '');
// lang=ja で固定する。指定しないと jsdom の navigator.language (en-US) が効いて
// 下の日本語の期待値と食い違う。言語ごとの網羅は test/i18n.test.js が見る。
const dom = new JSDOM(html, { url: 'http://localhost/?demo=1&lang=ja', pretendToBeVisual: true });
const { window } = dom;
const drawn = { polylines: 0, markers: 0, rects: 0 };
let clickHandler = {};
function layerish() { return { addTo() { return this; }, bindTooltip() { return this; }, clearLayers() {} }; }
const mapObj = (key) => ({
  fitBounds() {}, setView() {}, invalidateSize() {}, getBounds: () => ({ getWest: () => 0, getSouth: () => 0, getEast: () => 999, getNorth: () => 999 }),
  on(ev, fn) { clickHandler[key] = fn; },
});
let mapCount = 0;
window.L = {
  map: () => mapObj(mapCount++ === 0 ? 'first' : 'second'),
  tileLayer: () => layerish(), geoJSON: () => layerish(), layerGroup: () => layerish(),
  marker: () => { drawn.markers++; return layerish(); },
  polyline: () => { drawn.polylines++; return layerish(); },
  rectangle: () => { drawn.rects++; return layerish(); },
  divIcon: () => ({}), latLngBounds: () => ({ pad: () => ({}) }),
};
window.fetch = async (u) => {
  // 本番は data/graph.bin?v=<hash> で読むので、クエリを落としてから探す
  const p = path.join(web, String(u).split('?')[0]);
  const buf = readFileSync(p);
  return { ok: true, status: 200, json: async () => JSON.parse(buf.toString('utf8')),
    arrayBuffer: async () => buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength) };
};
window.requestIdleCallback = (f) => setTimeout(f, 0);
window.requestAnimationFrame = (f) => setTimeout(f, 0);
window.scrollTo = () => {};
for (const k of ['window', 'document', 'location', 'history', 'localStorage', 'navigator', 'requestAnimationFrame', 'requestIdleCallback', 'L', 'fetch', 'Option', 'Blob', 'URL']) {
  try { globalThis[k] = window[k]; } catch { /* read-only in node */ }
}
globalThis.fetch = window.fetch;
const $ = (id) => window.document.getElementById(id);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const fail = (m) => { console.error('FAIL', m); process.exit(1); };

await import(pathToFileURL(path.join(web, 'ui', 'app.js')).href);
await sleep(300);
if (!$('data-status').textContent.includes('準備完了')) fail('data not ready: ' + $('data-status').textContent);
if ($('home').hidden) fail('home not shown');
if ($('demo-banner').hidden) fail('demo banner hidden');

$('start').click(); window.dispatchEvent(new window.HashChangeEvent('hashchange')); await sleep(20);
if ($('ask').hidden) fail('ask not shown');
if (!$('go-here').disabled && !window.localStorage.getItem('disaster')) fail('route buttons enabled before choosing a disaster');
$('disaster-choices').querySelector('[data-key="flood"]').click();
if ($('early-box').hidden) fail('early option not offered for floods');
$('early').checked = true; $('early').dispatchEvent(new window.Event('change'));
if (window.localStorage.getItem('early') !== '1') fail('early choice not saved');
$('disaster-choices').querySelector('[data-key="tsunami"]').click();
if (!$('early-box').hidden) fail('early option offered for tsunami');
$('profile-choices').querySelector('[data-key="wheelchair"]').click();
if ($('go-here').disabled) fail('route button still disabled');

$('go-pick').click(); await sleep(50);
if ($('result').hidden || $('pick-banner').hidden) fail('pick mode not shown');
const meta = JSON.parse(readFileSync(path.join(web, 'data-demo', 'graph.meta.json')));
const [w, s, e, n] = meta.bbox;
// A point in the east (tsunami zone), below the scarp: a wheelchair must avoid the stairs.
clickHandler.first({ latlng: { lng: w + (e - w) * 0.8, lat: s + (n - s) * 0.5 } });
await sleep(50);
const sheet = $('sheet').textContent;
if (!/約\d+分/.test(sheet)) fail('no route summary: ' + sheet.slice(0, 200));
if (!window.location.hash.startsWith('#route=')) fail('route not bookmarkable');
// The saved early choice must not leak into tsunami routing.
if (window.location.hash.endsWith(',early') || $('sheet').querySelector('.early-mode')) fail('early mode applied to tsunami');
console.log('evacuee OK:', $('sheet').querySelector('h2').textContent, '|', $('sheet').querySelector('.headline').textContent.trim());
console.log('  warnings:', [...$('sheet').querySelectorAll('.warn li')].map((l) => l.textContent).join(' / ') || 'none');

// A shared early-evacuation link restores the mode and says so on the result.
{
  const lon = w + (e - w) * 0.5, lat = s + (n - s) * 0.1; // early route crosses the flood area here
  window.location.hash = `#route=${lon.toFixed(6)},${lat.toFixed(6)},flood,none,early`;
  window.dispatchEvent(new window.HashChangeEvent('hashchange')); await sleep(80);
  const em = $('sheet').querySelector('.early-mode');
  if (!em || !em.textContent.includes('浸水想定区域を避けていません')) fail('early notice missing: ' + $('sheet').textContent.slice(0, 200));
  if (!window.location.hash.endsWith(',early')) fail('early not kept in the link');
  if (!$('early').checked) fail('checkbox not synced with the shared link');
  const hz = [...$('sheet').querySelectorAll('.warn li')].map((l) => l.textContent).filter((x) => x.includes('浸水想定区域'));
  if (hz.length === 0) fail("expected this early route to cross the flood area");
  if (hz.some((x) => !x.includes('水が来たら通れません'))) fail('hazard warning not in early wording: ' + hz.join(' / '));
  console.log('early OK:', $('sheet').querySelector('h2').textContent, '|', hz.join(' / ') || '(no flood area on this route)');
}

window.location.hash = '#admin'; window.dispatchEvent(new window.HashChangeEvent('hashchange')); await sleep(100);
if ($('admin').hidden) fail('admin not shown');
$('a-disaster').value = 'tsunami'; $('a-profile').value = 'wheelchair';
$('a-run').click(); await sleep(200);
if (!$('a-summary').textContent.includes('地点')) fail('no audit summary');
const crit = [...$('a-critical').querySelectorAll('li')].map((l) => l.textContent);
if (!crit.length) fail('no critical structures');
console.log('admin OK:', crit.slice(0, 3).join(' / '));
$('a-points').click();
clickHandler.second({ latlng: { lng: w + (e - w) * 0.8, lat: s + (n - s) * 0.5 } });
await sleep(50);
const rows = $('a-point-table').querySelectorAll('tbody tr').length;
if (rows !== 5) fail(`expected 5 profile rows, got ${rows}`);
console.log('points OK:', rows, 'rows; drawn', JSON.stringify(drawn));
process.exit(0);
