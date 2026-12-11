// City (行政) view: find structures that raise evacuation cost for a disaster and a need.
import { PROFILES, DISASTERS } from '../core/profiles.js';
import { auditCity } from '../core/audit.js';
import { findRoutes } from '../core/route.js';
import { edgeCoords } from '../core/graph.js';
import { REASON_LABEL } from '../core/cost.js';
import { createMap, ll, numIcon } from './map.js';
import { minutes, metres, pct, hazardText } from './format.js';

const $ = (id) => document.getElementById(id);
let map, cellLayer, critLayer, issueLayer, pointLayer, data, last = null, addingPoints = false;
const points = [];

export async function initAdmin(dataReady) {
  for (const [k, v] of Object.entries(DISASTERS)) $('a-disaster').add(new Option(v.label, k));
  for (const [k, v] of Object.entries(PROFILES)) $('a-profile').add(new Option(v.label, k));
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
    $('a-points').textContent = addingPoints ? '地点の指定を終える' : '地点を指定して比較する';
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
  $('a-run').disabled = true; $('a-run').textContent = '計算中…';
  requestAnimationFrame(() => setTimeout(() => {
    last = auditCity(data.graph, data.shelters, { profile, disaster, bbox });
    $('a-run').disabled = false; $('a-run').textContent = '分析する';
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
    }).bindTooltip(unreachable ? '避難場所に到達できない区域' : `避難コストが通常の約${r.toFixed(1)}倍　最長 約${minutes(c.minutesMax * 60)}分`).addTo(cellLayer);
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
      <div>避難コストが1.5倍を超える地点<b>${(s.shareOver15 * 100).toFixed(1)}%</b></div>
      <div>3倍を超える地点<b>${(s.shareOver3 * 100).toFixed(1)}%</b></div>
      <div>到達できない地点<b>${s.unreachable}</b></div>
      <div>迂回距離（上位10%）<b>${metres(s.p90Extra)}</b></div>
    </div>
    <p class="fine">分析した地点（道路の交点）${s.considered.toLocaleString()}か所、対象の避難場所${s.shelters}か所、計算${Math.round(s.millis)}ミリ秒。地図の濃い四角ほど、通常の最短距離に比べて避難コストが大きい区域です。</p>`;
  const ul = document.createElement('ol');
  ul.className = 'crit';
  a.critical.forEach((c, i) => {
    const li = document.createElement('li');
    li.tabIndex = 0;
    li.textContent = `${i + 1}. ${critLabel(c)}　最短経路で通る地点 ${Math.round(c.users)}か所`;
    const go = () => map.setView(ll(c.at), 17);
    li.addEventListener('click', go);
    li.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') go(); });
    if (c.wayId && !data.meta.demo) {
      const a2 = document.createElement('a');
      a2.href = `https://www.openstreetmap.org/way/${c.wayId}`; a2.target = '_blank'; a2.rel = 'noopener';
      a2.textContent = ' OSMで確認'; a2.className = 'fine';
      li.appendChild(a2);
    }
    ul.appendChild(li);
  });
  $('a-critical').innerHTML = a.critical.length ? '<h3>避難を遅らせる構造（影響の大きい順）</h3>' : '<p>避難コストを大きく上げる構造は見つかりませんでした。</p>';
  $('a-critical').appendChild(ul);
  const sh = $('a-shelters');
  sh.innerHTML = a.shelterIssues.length ? '<h3>確認が必要な避難場所</h3>' : '';
  const ul2 = document.createElement('ul');
  ul2.className = 'crit';
  for (const s2 of a.shelterIssues) {
    const li = document.createElement('li');
    li.textContent = `${s2.shelter.name}：${issueLabel(s2)}`;
    li.addEventListener('click', () => map.setView([s2.shelter.lat, s2.shelter.lon], 17));
    ul2.appendChild(li);
  }
  sh.appendChild(ul2);
}

function critLabel(c) {
  if (c.reason === 'hazard') return hazardText(c.layer, c.cls);
  if (c.reason === 'slope') return `急な坂（最大${pct(c.maxGrade)}）`;
  return REASON_LABEL[c.reason] || c.reason;
}
function issueLabel(s) {
  if (s.layer === 'network') return '道路網から離れているか、つながる道が見つかりません';
  return `避難場所自体が${hazardText(s.layer, s.cls)}にあります`;
}

function addPoint(lon, lat) {
  points.push({ lon, lat });
  renderPoints();
}

function renderPoints() {
  pointLayer.clearLayers();
  const box = $('a-point-table');
  if (!points.length) { box.innerHTML = '<p class="fine">地図をクリックした地点ごとに、配慮の種類別の避難経路を比較します。</p>'; return; }
  const disaster = $('a-disaster').value;
  const table = document.createElement('table');
  table.innerHTML = '<thead><tr><th>#</th><th>配慮</th><th>距離</th><th>目安</th><th>主な注意</th></tr></thead>';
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
      const cells = [`P${i + 1}`, PROFILES[prof].label,
        route ? metres(route.length) : '—', route ? `${minutes(route.seconds)}分` : '—',
        route ? mainWarning(route.warnings) : '経路なし'];
      for (const t of cells) { const td = document.createElement('td'); td.textContent = t; tr.appendChild(td); }
      tb.appendChild(tr);
    }
  });
  table.appendChild(tb);
  box.innerHTML = '';
  box.appendChild(table);
  const clear = document.createElement('button');
  clear.className = 'outline'; clear.textContent = '地点をすべて消す';
  clear.addEventListener('click', () => { points.length = 0; renderPoints(); });
  box.appendChild(clear);
}

function mainWarning(w) {
  const h = Object.entries(w.hazard);
  if (h.length) return hazardText(h[0][0], h[0][1].maxClass);
  if (w.stairs) return `階段${w.stairs}か所`;
  if (w.reasons.slope) return `急坂 最大${pct(w.maxGrade)}`;
  if (w.reasons.no_sidewalk) return '歩道なし幹線';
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
      data_built: data.meta.builtAt, osm_base: data.meta.osmBase, note: '確認と支援のための参考情報。データは古い場合がある。' },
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
  const lines = [`データ作成日: ${m.builtAt}`, `OpenStreetMap時点: ${m.osmBase || '不明'}`,
    `標高のない区間: ${m.unknownSlopeEdges ?? 0}`];
  for (const s of m.sources || []) lines.push(`${s.name}: ${s.source}（${s.license}）`);
  box.innerHTML = '';
  for (const t of lines) { const p = document.createElement('p'); p.textContent = t; box.appendChild(p); }
}
