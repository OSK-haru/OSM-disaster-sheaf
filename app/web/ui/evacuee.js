// Evacuee flow: choose disaster and needs, then show the lowest-cost route from here.
import { PROFILES, DISASTERS } from '../core/profiles.js';
import { findRoutes } from '../core/route.js';
import { getCosts } from '../core/cost.js';
import { directions } from '../core/directions.js';
import { createMap, ll, dotIcon, labelIcon } from './map.js';
import { minutes, metres, warningLines } from './format.js';

const $ = (id) => document.getElementById(id);
const state = {
  disaster: localStorage.getItem('disaster') || null,
  profile: localStorage.getItem('profile') || 'none',
};

export function initAsk(dataReady, show) {
  renderChoices($('disaster-choices'), DISASTERS, () => state.disaster, (k) => {
    state.disaster = k; localStorage.setItem('disaster', k); warm(dataReady); updateAsk();
  });
  renderChoices($('profile-choices'), PROFILES, () => state.profile, (k) => {
    state.profile = k; localStorage.setItem('profile', k); warm(dataReady); updateAsk();
  });
  updateAsk();
  $('go-here').addEventListener('click', () => fromHere(dataReady, show));
  $('go-pick').addEventListener('click', () => pickOnMap(dataReady, show));
  $('pick-cancel').addEventListener('click', () => { stopPick(); show('ask'); });
}

function renderChoices(el, table, get, set) {
  el.innerHTML = '';
  for (const [k, v] of Object.entries(table)) {
    const b = document.createElement('button');
    b.className = 'choice'; b.type = 'button'; b.textContent = v.label; b.dataset.key = k;
    b.addEventListener('click', () => { set(k); for (const c of el.children) c.setAttribute('aria-pressed', String(c.dataset.key === get())); });
    b.setAttribute('aria-pressed', String(k === get()));
    el.appendChild(b);
  }
}

function updateAsk() {
  const ready = !!state.disaster;
  $('go-here').disabled = !ready;
  $('go-pick').disabled = !ready;
  $('disaster-note').textContent = state.disaster ? DISASTERS[state.disaster].note : '災害の種類を選んでください';
}

// Precompute edge costs for the chosen pair while the person is still on this screen.
function warm(dataReady) {
  if (!state.disaster) return;
  const run = () => dataReady.then(({ graph }) => getCosts(graph, state.profile, state.disaster)).catch(() => {});
  (window.requestIdleCallback || setTimeout)(run);
}

function fromHere(dataReady, show) {
  $('ask-error').textContent = '';
  if (!navigator.geolocation) { $('ask-error').textContent = 'この端末では現在地を取得できません。地図で地点を選んでください。'; return; }
  $('go-here').disabled = true;
  $('go-here').textContent = '現在地を確認中…';
  navigator.geolocation.getCurrentPosition(
    async (pos) => {
      resetHereButton();
      await routeFrom(dataReady, show, pos.coords.longitude, pos.coords.latitude, pos.coords.accuracy);
    },
    (err) => {
      resetHereButton();
      $('ask-error').textContent = err.code === 1
        ? '位置情報の利用が許可されていません。地図で地点を選んでください。'
        : '現在地を取得できませんでした。地図で地点を選んでください。';
    },
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 30000 },
  );
}
function resetHereButton() { $('go-here').disabled = false; $('go-here').textContent = '現在地から探す'; }

let map = null, layer = null, picking = false, current = null;

async function ensureMap(dataReady) {
  const { meta } = await dataReady;
  if (!map) {
    map = createMap($('map'), meta);
    layer = L.layerGroup().addTo(map);
    map.on('click', (e) => { if (picking) { stopPick(); routeFrom(dataReady, null, e.latlng.lng, e.latlng.lat); } });
  }
  setTimeout(() => map.invalidateSize(), 0);
  return map;
}

async function pickOnMap(dataReady, show) {
  show('result');
  await ensureMap(dataReady);
  picking = true;
  $('pick-banner').hidden = false;
  $('sheet').innerHTML = '<p class="fine">出発地点を地図で選ぶと、すぐに経路を表示します。</p>';
}
function stopPick() { picking = false; $('pick-banner').hidden = true; }

export async function routeFrom(dataReady, show, lon, lat, accuracy) {
  if (show) show('result');
  const { graph, shelters } = await dataReady;
  await ensureMap(dataReady);
  const t0 = performance.now();
  const res = findRoutes(graph, shelters, { lon, lat, profile: state.profile, disaster: state.disaster, k: 3 });
  const ms = performance.now() - t0;
  current = { res, idx: 0, lon, lat, accuracy, ms };
  history.replaceState(null, '', `#route=${lon.toFixed(6)},${lat.toFixed(6)},${state.disaster},${state.profile}`);
  render();
}

function render() {
  const { res, idx, lon, lat, accuracy, ms } = current;
  layer.clearLayers();
  L.marker([lat, lon], { icon: dotIcon(), title: '出発地点' }).addTo(layer);
  const sheet = $('sheet');
  if (res.error) {
    const msg = {
      off_network: 'この地点の近くに経路データがありません。ひたちなか市内の道路の近くを選んでください。',
      no_shelters: 'この災害に指定された避難場所のデータがありません。',
      unreachable: 'この地点から避難場所までつながる道が見つかりませんでした。',
    }[res.error];
    sheet.innerHTML = `<h2>経路が見つかりません</h2><p>${msg}</p>${againButtons()}`;
    bindAgain();
    map.setView([lat, lon], 16);
    return;
  }
  const r = res.routes[idx];
  const prof = PROFILES[state.profile];
  L.polyline(r.coords.map(ll), { color: '#fff', weight: 10, opacity: 1 }).addTo(layer);
  L.polyline(r.coords.map(ll), { color: '#000', weight: 6, opacity: 1 }).addTo(layer);
  L.marker(ll([r.shelter.lon, r.shelter.lat]), { icon: labelIcon(r.shelter.name), title: r.shelter.name }).addTo(layer);
  map.fitBounds(L.latLngBounds(r.coords.map(ll)).pad(0.15));

  const warns = warningLines(r.warnings, state.profile);
  const steps = directions(r.coords);
  sheet.innerHTML = `
    <h2></h2>
    <p class="headline">徒歩 約<b>${minutes(r.seconds)}</b>分・${metres(r.length)}</p>
    <p class="fine">${DISASTERS[state.disaster].label}／${prof.label}　所要時間は歩く速さ毎秒${prof.speed}mでの目安です。</p>
    ${warns.length ? `<ul class="warn">${warns.map((w) => `<li></li>`).join('')}</ul>` : '<p>経路上で特に注意する区間は見つかりませんでした。</p>'}
    ${res.routes.length > 1 ? `<div class="row" role="group" aria-label="避難場所の候補">${res.routes.map((x, i) =>
      `<button type="button" data-i="${i}" aria-pressed="${i === idx}">${i === 0 ? 'おすすめ' : `候補${i + 1}`}・約${minutes(x.seconds)}分</button>`).join('')}</div>` : ''}
    <details><summary>道順を文字で見る</summary><ol class="steps">${steps.map(() => '<li></li>').join('')}</ol></details>
    ${againButtons()}
    <p class="fine">地図やハザードマップのデータは古い場合があります。通れない場所があれば別の道を選び、市や消防の指示を優先してください。
    ${accuracy ? `現在地の誤差 約${Math.round(accuracy)}m。` : ''}計算 ${ms.toFixed(0)}ミリ秒。</p>`;
  // Text from data (names, warnings) is set with textContent, never as HTML.
  sheet.querySelector('h2').textContent = r.shelter.name;
  sheet.querySelectorAll('.warn li').forEach((li, i) => { li.textContent = warns[i]; });
  sheet.querySelectorAll('ol.steps li').forEach((li, i) => {
    li.textContent = steps[i].metres ? `${steps[i].text}（${metres(steps[i].metres)}）` : steps[i].text;
  });
  sheet.querySelectorAll('.row button[data-i]').forEach((b) => b.addEventListener('click', () => { current.idx = +b.dataset.i; render(); }));
  bindAgain();
}

function againButtons() {
  return '<div class="row"><button type="button" data-again="pick">別の地点から</button><button type="button" data-again="ask">条件を変える</button></div>';
}
function bindAgain() {
  const sheet = $('sheet');
  sheet.querySelector('[data-again="pick"]').addEventListener('click', () => { picking = true; $('pick-banner').hidden = false; });
  sheet.querySelector('[data-again="ask"]').addEventListener('click', () => { location.hash = '#ask'; });
}

/** Restore a route from a bookmarked link (#route=lon,lat,disaster,profile). */
export function restoreFromHash(dataReady, show) {
  const m = location.hash.match(/^#route=([-\d.]+),([-\d.]+),(\w+),(\w+)$/);
  if (!m || !DISASTERS[m[3]] || !PROFILES[m[4]]) return false;
  state.disaster = m[3]; state.profile = m[4];
  routeFrom(dataReady, show, +m[1], +m[2]);
  return true;
}
