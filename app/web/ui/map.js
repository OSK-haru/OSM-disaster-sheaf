// Thin wrapper around Leaflet (global L). Black-and-white basemap from 国土地理院 淡色地図.
// 出典の表示はODbLと国土地理院コンテンツ利用規約の条件なので、言語を変えても必ず出す。
import { t } from '../i18n/index.js';

const TILE = 'https://cyberjapandata.gsi.go.jp/xyz/pale/{z}/{x}/{y}.png';
const link = (href, key) => `<a href="${href}" target="_blank" rel="noopener">${t(key)}</a>`;
const attribution = () => t('map.attr', {
  gsi: link('https://maps.gsi.go.jp/development/ichiran.html', 'credit.gsi'),
  routeData: t('credit.routeData'),
  osm: link('https://www.openstreetmap.org/copyright', 'credit.osm'),
});

export function createMap(el, meta) {
  const map = L.map(el, { preferCanvas: true, zoomControl: true, attributionControl: true });
  L.tileLayer(TILE, { maxZoom: 18, minZoom: 10, attribution: attribution() }).addTo(map);
  const b = meta.bbox;
  map.fitBounds([[b[1], b[0]], [b[3], b[2]]]);
  if (meta.boundary) {
    L.geoJSON(meta.boundary, { style: { color: '#000', weight: 1.5, dashArray: '4 4', fill: false }, interactive: false }).addTo(map);
  }
  return map;
}

export const ll = ([lon, lat]) => [lat, lon];

export function dotIcon() {
  return L.divIcon({ className: '', html: '<div class="marker-dot"></div>', iconSize: [18, 18], iconAnchor: [9, 9] });
}
export function labelIcon(text) {
  const span = document.createElement('span');
  span.className = 'marker-goal';
  span.textContent = text;
  return L.divIcon({ className: '', html: span.outerHTML, iconSize: null, iconAnchor: [0, 24] });
}
export function numIcon(n, dark = false) {
  return L.divIcon({ className: '', html: `<div class="marker-num${dark ? ' dark' : ''}">${n}</div>`, iconSize: [24, 24], iconAnchor: [12, 12] });
}
