// Screen routing and start-up. Data starts loading immediately.
//
// 言語は画面を組み立てる前に決める（applyStatic より先に setLang する）。
// 切り替えたらページを読み込み直す: 画面の状態は URL のハッシュに入っているので失われない。
import { LANGS, t, setLang, detectLang, applyStatic, getLang } from '../i18n/index.js';
import { loadData, DEMO } from './data.js';
import { initAsk, restoreFromHash } from './evacuee.js';
import { initAdmin, resize as resizeAdmin } from './admin.js';

// index.html の起動確認に、モジュールが全部読み込めて動き出したことを知らせる。
window.__evacStarted = true;

const SCREENS = ['home', 'ask', 'result', 'admin'];
const $ = (id) => document.getElementById(id);

setLang(detectLang(), { persist: false });
applyStatic();
initLangPicker();
renderCredit();

const dataReady = loadData();

function initLangPicker() {
  const sel = $('lang');
  for (const { code, name } of LANGS) sel.add(new Option(name, code));
  sel.value = getLang();
  sel.addEventListener('change', () => {
    setLang(sel.value);
    // ?lang= が付いていると選択より優先されてしまうので、付いていたら消して読み込み直す。
    const u = new URL(location.href);
    if (u.searchParams.has('lang')) { u.searchParams.set('lang', sel.value); location.replace(u); return; }
    location.reload();
  });
}

/** 出典の表示。リンク先URLはここだけに置き、文面だけを翻訳する。 */
function renderCredit() {
  const link = (href, key) => `<a href="${href}" target="_blank" rel="noopener">${t(key)}</a>`;
  $('credit').innerHTML = [
    t('credit.line1', {
      osm: link('https://www.openstreetmap.org/copyright', 'credit.osm'),
      gsi: link('https://maps.gsi.go.jp/development/ichiran.html', 'credit.gsi'),
      hazard: link('https://disaportal.gsi.go.jp/hazardmapportal/hazardmap/copyright/opendata.html', 'credit.hazard'),
    }),
    t('credit.line2', {
      licenses: link('https://github.com/OSK-haru/OSM-disaster-sheaf/blob/main/LICENSES.md', 'credit.licenses'),
    }),
  ].join('<br>');
}

function show(name) {
  for (const s of SCREENS) $(s).hidden = s !== name;
  const want = name === 'home' ? '' : `#${name}`;
  if (name !== 'result' && location.hash !== want) history.replaceState(null, '', want || location.pathname + location.search);
  if (name === 'admin') startAdmin();
  window.scrollTo(0, 0);
}

let adminStarted = false;
function startAdmin() {
  if (!adminStarted) { adminStarted = true; initAdmin(dataReady); }
  resizeAdmin();
}

function route() {
  const h = location.hash;
  if (h.startsWith('#route=')) { if (restoreFromHash(dataReady, show)) return; }
  if (h === '#ask') return show('ask');
  if (h === '#admin') return show('admin');
  show('home');
}

if (DEMO) { $('demo-banner').hidden = false; }
$('start').addEventListener('click', () => { location.hash = '#ask'; });
for (const b of document.querySelectorAll('[data-go]')) b.addEventListener('click', () => { location.hash = ''; show(b.dataset.go); });
$('to-admin').addEventListener('click', (e) => { e.preventDefault(); location.hash = '#admin'; });
window.addEventListener('hashchange', route);
initAsk(dataReady, show);

dataReady.then(({ meta, shelters }) => {
  $('data-status').textContent = t('app.ready', { n: shelters.length, date: meta.builtAt });
}).catch((err) => {
  $('data-status').innerHTML = '';
  const msg = document.createTextNode(t('app.loadError', { msg: err.message }));
  const a = document.createElement('a');
  a.href = `?demo=1&lang=${getLang()}`; a.textContent = t('app.tryDemo');
  $('data-status').append(msg, document.createElement('br'), a);
  $('start').disabled = true;
});

route();

if ('serviceWorker' in navigator && location.protocol === 'https:') {
  // sw.js 自体は HTTP キャッシュを使わずに確認させ、修正がすぐ全端末に届くようにする。
  navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).catch(() => {});
}
