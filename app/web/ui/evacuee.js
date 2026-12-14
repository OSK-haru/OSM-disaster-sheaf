// Evacuee flow: choose disaster and needs, then show the lowest-cost route from here.
import { PROFILES, DISASTERS } from '../core/profiles.js';
import { findRoutes, allowsEarly } from '../core/route.js';
import { getCosts } from '../core/cost.js';
import { directions } from '../core/directions.js';
import { createMap, ll, dotIcon, labelIcon } from './map.js';
import { minutes, metres, warningLines, profileLabel, disasterLabel, disasterNote } from './format.js';
import { t } from '../i18n/index.js';

const $ = (id) => document.getElementById(id);

// 選んだ条件の保存。ブラウザの設定（Cookie・サイトデータをブロック、一部のアプリ内ブラウザなど）で
// localStorage に触っただけで例外になる端末がある。ここで例外が出るとモジュール全体が読み込めず、
// 画面が「データを読み込んでいます」のまま止まるので、保存できなくても動くようにする。
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* 保存できなくても続ける */ } },
};

const state = {
  disaster: store.get('disaster') || null,
  profile: store.get('profile') || 'none',
  early: store.get('early') === '1', // leave before the water comes (flood only)
};
// The early option only counts for disasters that offer it.
const earlyOn = () => state.early && allowsEarly(state.disaster);

export function initAsk(dataReady, show) {
  renderChoices($('disaster-choices'), DISASTERS, () => state.disaster, (k) => {
    state.disaster = k; store.set('disaster', k); warm(dataReady); updateAsk();
  }, disasterLabel);
  renderChoices($('profile-choices'), PROFILES, () => state.profile, (k) => {
    state.profile = k; store.set('profile', k); warm(dataReady); updateAsk();
  }, profileLabel);
  $('early').checked = state.early;
  $('early').addEventListener('change', (e) => {
    state.early = e.target.checked; store.set('early', state.early ? '1' : '0'); warm(dataReady);
  });
  updateAsk();
  $('go-here').addEventListener('click', () => fromHere(dataReady, show));
  $('go-pick').addEventListener('click', () => pickOnMap(dataReady, show));
  $('pick-cancel').addEventListener('click', () => { stopPick(); show('ask'); });
}

function renderChoices(el, table, get, set, label) {
  el.innerHTML = '';
  for (const k of Object.keys(table)) {
    const b = document.createElement('button');
    b.className = 'choice'; b.type = 'button'; b.textContent = label(k); b.dataset.key = k;
    b.addEventListener('click', () => { set(k); for (const c of el.children) c.setAttribute('aria-pressed', String(c.dataset.key === get())); });
    b.setAttribute('aria-pressed', String(k === get()));
    el.appendChild(b);
  }
}

function updateAsk() {
  const ready = !!state.disaster;
  $('go-here').disabled = !ready;
  $('go-pick').disabled = !ready;
  $('disaster-note').textContent = state.disaster ? disasterNote(state.disaster) : t('ask.pickDisaster');
  $('early-box').hidden = !allowsEarly(state.disaster);
}

// Precompute edge costs for the chosen pair while the person is still on this screen.
function warm(dataReady) {
  if (!state.disaster) return;
  const run = () => dataReady.then(({ graph }) => getCosts(graph, state.profile, state.disaster, { ignoreHazard: earlyOn() })).catch(() => {});
  if (window.requestIdleCallback) window.requestIdleCallback(run); else setTimeout(run, 0);
}

function fromHere(dataReady, show) {
  $('ask-error').textContent = '';
  if (!navigator.geolocation) { $('ask-error').textContent = t('ask.noGeo'); return; }
  $('go-here').disabled = true;
  $('go-here').textContent = t('ask.locating');
  navigator.geolocation.getCurrentPosition(
    async (pos) => {
      resetHereButton();
      await routeFrom(dataReady, show, pos.coords.longitude, pos.coords.latitude, pos.coords.accuracy);
    },
    (err) => {
      resetHereButton();
      $('ask-error').textContent = err.code === 1
        ? t('ask.geoDenied')
        : t('ask.geoFailed');
    },
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 30000 },
  );
}
function resetHereButton() { $('go-here').disabled = false; $('go-here').textContent = t('ask.here'); }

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
  $('sheet').innerHTML = `<p class="fine">${t('pick.hint')}</p>`;
}
function stopPick() { picking = false; $('pick-banner').hidden = true; }

export async function routeFrom(dataReady, show, lon, lat, accuracy) {
  if (show) show('result');
  const { graph, shelters } = await dataReady;
  await ensureMap(dataReady);
  const t0 = performance.now();
  const res = findRoutes(graph, shelters, { lon, lat, profile: state.profile, disaster: state.disaster, k: 3, early: earlyOn() });
  const ms = performance.now() - t0;
  current = { res, idx: 0, lon, lat, accuracy, ms };
  history.replaceState(null, '', `#route=${lon.toFixed(6)},${lat.toFixed(6)},${state.disaster},${state.profile}${res.early ? ',early' : ''}`);
  render();
}

function render() {
  const { res, idx, lon, lat, accuracy, ms } = current;
  layer.clearLayers();
  L.marker([lat, lon], { icon: dotIcon(), title: t('pick.origin') }).addTo(layer);
  const sheet = $('sheet');
  if (res.error) {
    sheet.innerHTML = `<h2>${t('result.notFound')}</h2><p></p>${againButtons()}`;
    sheet.querySelector('p').textContent = t(`error.${res.error}`);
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

  const warns = warningLines(r.warnings, state.profile, { early: res.early });
  const steps = directions(r.coords);
  sheet.innerHTML = `
    <h2></h2>
    <p class="headline">${t('result.headline', { min: minutes(r.seconds), dist: metres(r.length) })}</p>
    <p class="fine">${t('result.fine', { disaster: disasterLabel(state.disaster), profile: profileLabel(state.profile), speed: prof.speed })}</p>
    ${res.early ? `<p class="early-mode">${t('result.earlyMode')}</p>` : ''}
    ${warns.length ? `<ul class="warn">${warns.map(() => '<li></li>').join('')}</ul>` : `<p>${t('result.noWarnings')}</p>`}
    ${res.routes.length > 1 ? `<div class="row" role="group" aria-label="${t('result.candidates')}">${res.routes.map((x, i) =>
      `<button type="button" data-i="${i}" aria-pressed="${i === idx}">${t('result.candidateLabel', {
        label: i === 0 ? t('result.recommended') : t('result.candidate', { n: i + 1 }), min: minutes(x.seconds),
      })}</button>`).join('')}</div>` : ''}
    <details><summary>${t('result.steps')}</summary><ol class="steps">${steps.map(() => '<li></li>').join('')}</ol></details>
    ${againButtons()}
    <p class="fine">${t('result.disclaimer')}
    ${accuracy ? t('result.accuracy', { m: Math.round(accuracy) }) : ''}${t('result.calcTime', { ms: ms.toFixed(0) })}</p>`;
  // Text from data (names, warnings) is set with textContent, never as HTML.
  sheet.querySelector('h2').textContent = r.shelter.name;
  sheet.querySelectorAll('.warn li').forEach((li, i) => { li.textContent = warns[i]; });
  sheet.querySelectorAll('ol.steps li').forEach((li, i) => {
    li.textContent = steps[i].metres ? t('result.stepWithDist', { text: steps[i].text, dist: metres(steps[i].metres) }) : steps[i].text;
  });
  sheet.querySelectorAll('.row button[data-i]').forEach((b) => b.addEventListener('click', () => { current.idx = +b.dataset.i; render(); }));
  bindAgain();
}

function againButtons() {
  return `<div class="row"><button type="button" data-again="pick">${t('result.againPick')}</button><button type="button" data-again="ask">${t('result.againAsk')}</button></div>`;
}
function bindAgain() {
  const sheet = $('sheet');
  sheet.querySelector('[data-again="pick"]').addEventListener('click', () => { picking = true; $('pick-banner').hidden = false; });
  sheet.querySelector('[data-again="ask"]').addEventListener('click', () => { location.hash = '#ask'; });
}

/** Restore a route from a bookmarked link (#route=lon,lat,disaster,profile[,early]). */
export function restoreFromHash(dataReady, show) {
  const m = location.hash.match(/^#route=([-\d.]+),([-\d.]+),(\w+),(\w+)(,early)?$/);
  if (!m || !DISASTERS[m[3]] || !PROFILES[m[4]]) return false;
  state.disaster = m[3]; state.profile = m[4];
  state.early = !!m[5]; // a shared link decides the mode; it is not saved as this person's choice
  const box = document.getElementById('early'); if (box) box.checked = state.early;
  routeFrom(dataReady, show, +m[1], +m[2]);
  return true;
}
