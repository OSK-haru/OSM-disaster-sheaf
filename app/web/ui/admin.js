// City (行政) view: find structures that raise evacuation cost for a disaster and a need.
import { PROFILES, DISASTERS } from '../core/profiles.js';
import { auditCity } from '../core/audit.js';
import { findRoutes } from '../core/route.js';
import { edgeCoords } from '../core/graph.js';
import { createMap, ll, numIcon } from './map.js';
import { minutes, metres, pct, hazardText, profileLabel, disasterLabel, reasonLabel } from './format.js';
import { t } from '../i18n/index.js';

const $ = (id) => document.getElementById(id);
let map, cellLayer, critLayer, issueLayer, pointLayer, data, last = null, addingPoints = false;
const points = [];

export async function initAdmin(dataReady) {
  for (const k of Object.keys(DISASTERS)) $('a-disaster').add(new Option(disasterLabel(k), k));
  for (const k of Object.keys(PROFILES)) $('a-profile').add(new Option(profileLabel(k), k));
  $('a-profile').value = 'wheelchair';
  data = await dataReady;
  map = createMap($('admin-map'), data.meta);
  cellLayer = L.layerGroup().addTo(map);
  critLayer = L.layerGroup().addTo(map);
  issueLayer = L.layerGroup().addTo(map);
  pointLayer = L.layerGroup().addTo(map);
  $('a-run').addEventListener('click', run);
  $('a-export').addEventListener('click', exportGeoJSON);
  $('a-points').addEventListener('click', () => {
    addingPoints = !addingPoints;
    $('a-points').textContent = t(addingPoints ? 'admin.pointsDone' : 'admin.points');
    $('a-points').setAttribute('aria-pressed', String(addingPoints));
  });
  map.on('click', (e) => { if (addingPoints) addPoint(e.latlng.lng, e.latlng.lat); });
  renderSources();
}

export function resize() { if (map) setTimeout(() => map.invalidateSize(), 0); }

function run() {
  const disaster = $('a-disaster').value, profile = $('a-profile').value;
  let bbox = null;
  if ($('a-view').checked) { const b = map.getBounds(); bbox = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()]; }
  $('a-run').disabled = true; $('a-run').textContent = t('admin.running');
  requestAnimationFrame(() => setTimeout(() => {
    last = auditCity(data.graph, data.shelters, { profile, disaster, bbox });
    $('a-run').disabled = false; $('a-run').textContent = t('admin.run');
    $('a-export').disabled = false;
    draw();
    renderPoints();
  }, 0));
}

function draw() {
  const a = last, g = data.graph;
  cellLayer.clearLayers(); critLayer.clearLayers(); issueLayer.clearLayers();
  for (const c of a.cells) {
    const r = c.medianRatio;
    const unreachable = c.unreachable === c.n;
    const op = unreachable ? 0.75 : Math.min(0.6, Math.max(0, (r - 1.1) / 3));
    if (op <= 0.02) continue;
    L.rectangle([[c.bounds[1], c.bounds[0]], [c.bounds[3], c.bounds[2]]], {
      stroke: unreachable, color: '#000', weight: 1, dashArray: '3 3', fillColor: '#000', fillOpacity: op,
    }).bindTooltip(unreachable ? t('admin.unreachableArea')
      : t('admin.cellTip', { r: r.toFixed(1), min: minutes(c.minutesMax * 60) })).addTo(cellLayer);
  }
  a.critical.forEach((c, i) => {
    for (const e of c.edges) {
      L.polyline(edgeCoords(g, e).map(ll), { color: '#000', weight: 6 }).addTo(critLayer);
    }
    const mid = edgeCoords(g, c.edges[Math.floor(c.edges.length / 2)]);
    const p = mid[Math.floor(mid.length / 2)];
    c.at = p;
    L.marker(ll(p), { icon: numIcon(i + 1, true), title: `${i + 1}. ${critLabel(c)}` }).addTo(critLayer);
  });
  for (const s of a.shelterIssues) {
    L.marker([s.shelter.lat, s.shelter.lon], { icon: numIcon('!'), title: s.shelter.name }).bindTooltip(issueLabel(s)).addTo(issueLayer);
  }

  const s = a.summary;
  $('a-summary').innerHTML = `
    <div class="kpi">
      <div>${t('admin.over15')}<b>${(s.shareOver15 * 100).toFixed(1)}%</b></div>
      <div>${t('admin.over3')}<b>${(s.shareOver3 * 100).toFixed(1)}%</b></div>
      <div>${t('admin.unreachable')}<b>${s.unreachable}</b></div>
      <div>${t('admin.detour')}<b>${metres(s.p90Extra)}</b></div>
    </div>
    <p class="fine">${t('admin.summaryFine', { n: s.considered.toLocaleString(), s: s.shelters, ms: Math.round(s.millis) })}</p>`;
  const ul = document.createElement('ol');
  ul.className = 'crit';
  a.critical.forEach((c, i) => {
    const li = document.createElement('li');
    li.tabIndex = 0;
    li.textContent = t('admin.critItem', { i: i + 1, label: critLabel(c), n: Math.round(c.users) });
    const go = () => map.setView(ll(c.at), 17);
    li.addEventListener('click', go);
    li.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') go(); });
    if (c.wayId && !data.meta.demo) {
      const a2 = document.createElement('a');
      a2.href = `https://www.openstreetmap.org/way/${c.wayId}`; a2.target = '_blank'; a2.rel = 'noopener';
      a2.textContent = ` ${t('admin.osmLink')}`; a2.className = 'fine';
      li.appendChild(a2);
    }
    ul.appendChild(li);
  });
  $('a-critical').innerHTML = a.critical.length ? `<h3>${t('admin.critHeading')}</h3>` : `<p>${t('admin.critNone')}</p>`;
  $('a-critical').appendChild(ul);
  const sh = $('a-shelters');
  sh.innerHTML = a.shelterIssues.length ? `<h3>${t('admin.shelterHeading')}</h3>` : '';
  const ul2 = document.createElement('ul');
  ul2.className = 'crit';
  for (const s2 of a.shelterIssues) {
    const li = document.createElement('li');
    li.textContent = t('admin.shelterItem', { name: s2.shelter.name, issue: issueLabel(s2) });
    li.addEventListener('click', () => map.setView([s2.shelter.lat, s2.shelter.lon], 17));
    ul2.appendChild(li);
  }
  sh.appendChild(ul2);
}

function critLabel(c) {
  if (c.reason === 'hazard') return hazardText(c.layer, c.cls);
  if (c.reason === 'slope') return t('admin.slopeLabel', { pct: pct(c.maxGrade) });
  return reasonLabel(c.reason) || c.reason;
}
function issueLabel(s) {
  if (s.layer === 'network') return t('admin.issueNetwork');
  return t('admin.issueHazard', { hazard: hazardText(s.layer, s.cls) });
}

function addPoint(lon, lat) {
  points.push({ lon, lat });
  renderPoints();
}

function renderPoints() {
  pointLayer.clearLayers();
  const box = $('a-point-table');
  if (!points.length) { box.innerHTML = `<p class="fine">${t('admin.pointsHint')}</p>`; return; }
  const disaster = $('a-disaster').value;
  const table = document.createElement('table');
  table.innerHTML = `<thead><tr><th>${t('admin.thNum')}</th><th>${t('admin.thProfile')}</th><th>${t('admin.thDist')}</th><th>${t('admin.thTime')}</th><th>${t('admin.thWarn')}</th></tr></thead>`;
  const tb = document.createElement('tbody');
  points.forEach((p, i) => {
    L.marker([p.lat, p.lon], { icon: numIcon(`P${i + 1}`) }).addTo(pointLayer);
    p.results = {};
    for (const prof of Object.keys(PROFILES)) {
      const r = findRoutes(data.graph, data.shelters, { lon: p.lon, lat: p.lat, profile: prof, disaster, k: 1 });
      const route = r.routes?.[0];
      p.results[prof] = route ? { shelter: route.shelter.name, length: route.length, minutes: minutes(route.seconds), warnings: route.warnings } : { error: r.error };
      if (route && prof === $('a-profile').value) {
        L.polyline(route.coords.map(ll), { color: '#000', weight: 3, dashArray: '6 4' }).addTo(pointLayer);
      }
      const tr = document.createElement('tr');
      const cells = [`P${i + 1}`, profileLabel(prof),
        route ? metres(route.length) : '—', route ? t('admin.minutes', { n: minutes(route.seconds) }) : '—',
        route ? mainWarning(route.warnings) : t('admin.noRoute')];
      for (const t of cells) { const td = document.createElement('td'); td.textContent = t; tr.appendChild(td); }
      tb.appendChild(tr);
    }
  });
  table.appendChild(tb);
  box.innerHTML = '';
  box.appendChild(table);
  const clear = document.createElement('button');
  clear.className = 'outline'; clear.textContent = t('admin.clearPoints');
  clear.addEventListener('click', () => { points.length = 0; renderPoints(); });
  box.appendChild(clear);
}

function mainWarning(w) {
  const h = Object.entries(w.hazard);
  if (h.length) return hazardText(h[0][0], h[0][1].maxClass);
  if (w.stairs) return t('admin.warnStairs', { n: w.stairs });
  if (w.reasons.slope) return t('admin.warnSlope', { pct: pct(w.maxGrade) });
  if (w.reasons.no_sidewalk) return t('admin.warnNoSidewalk');
  return '—';
}

function exportGeoJSON() {
  if (!last) return;
  const g = data.graph;
  const features = [];
  last.critical.forEach((c, i) => features.push({
    type: 'Feature',
    geometry: { type: 'MultiLineString', coordinates: c.edges.map((e) => edgeCoords(g, e)) },
    properties: { kind: 'critical_structure', rank: i + 1, reason: critLabel(c), users: Math.round(c.users), score: Math.round(c.score), osm_way: c.wayId || null },
  }));
  for (const c of last.cells) features.push({
    type: 'Feature',
    geometry: { type: 'Polygon', coordinates: [[[c.bounds[0], c.bounds[1]], [c.bounds[2], c.bounds[1]], [c.bounds[2], c.bounds[3]], [c.bounds[0], c.bounds[3]], [c.bounds[0], c.bounds[1]]]] },
    properties: { kind: 'cell', points: c.n, unreachable: c.unreachable, median_cost_ratio: isFinite(c.medianRatio) ? +c.medianRatio.toFixed(3) : null, max_minutes: +c.minutesMax.toFixed(1) },
  });
  for (const s of last.shelterIssues) features.push({
    type: 'Feature', geometry: { type: 'Point', coordinates: [s.shelter.lon, s.shelter.lat] },
    properties: { kind: 'shelter_issue', name: s.shelter.name, issue: issueLabel(s) },
  });
  points.forEach((p, i) => features.push({
    type: 'Feature', geometry: { type: 'Point', coordinates: [p.lon, p.lat] },
    properties: { kind: 'point', id: `P${i + 1}`, results: p.results },
  }));
  const fc = {
    type: 'FeatureCollection',
    properties: { disaster: last.disaster, profile: last.profile, bbox: last.bbox, summary: last.summary,
      data_built: data.meta.builtAt, osm_base: data.meta.osmBase, note: t('admin.exportNote') },
    features,
  };
  const blob = new Blob([JSON.stringify(fc)], { type: 'application/geo+json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `hitachinaka_${last.disaster}_${last.profile}.geojson`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function renderSources() {
  const m = data.meta;
  const box = $('a-sources');
  const lines = [t('admin.builtAt', { d: m.builtAt }),
    t('admin.osmBase', { d: m.osmBase || t('admin.unknown') }),
    t('admin.unknownSlope', { n: m.unknownSlopeEdges ?? 0 })];
  // 出典名はデータ側の日本語をそのまま出す（国土地理院の表記を変えないため）
  for (const s of m.sources || []) lines.push(t('admin.sourceLine', { name: s.name, source: s.source, license: s.license }));
  box.innerHTML = '';
  for (const t of lines) { const p = document.createElement('p'); p.textContent = t; box.appendChild(p); }
}
