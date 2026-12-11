// Screen routing and start-up. Data starts loading immediately.
import { loadData, DEMO } from './data.js';
import { initAsk, restoreFromHash } from './evacuee.js';
import { initAdmin, resize as resizeAdmin } from './admin.js';

const SCREENS = ['home', 'ask', 'result', 'admin'];
const $ = (id) => document.getElementById(id);
const dataReady = loadData();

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
  $('data-status').textContent = `準備完了　避難場所 ${shelters.length}か所（データ ${meta.builtAt}）`;
}).catch((err) => {
  $('data-status').innerHTML = '';
  const t = document.createTextNode(`${err.message}。README の手順でデータを作成してください。`);
  const a = document.createElement('a'); a.href = '?demo=1'; a.textContent = 'デモデータで試す';
  $('data-status').append(t, document.createElement('br'), a);
  $('start').disabled = true;
});

route();

if ('serviceWorker' in navigator && location.protocol === 'https:') {
  navigator.serviceWorker.register('sw.js').catch(() => {});
}
