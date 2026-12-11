// Text formatting shared by the evacuee and admin screens.
import { WATER_DEPTH_LABEL } from '../core/flags.js';
import { DISASTERS } from '../core/profiles.js';

export const minutes = (s) => Math.max(1, Math.round(s / 60));
export const metres = (m) => (m >= 1000 ? `${(m / 1000).toFixed(1)}km` : `${Math.round(m / 10) * 10}m`);
export const pct = (g) => `${(g * 100).toFixed(0)}%`;

const LAYER_LABEL = { flood: '洪水浸水想定区域', tsunami: '津波浸水想定区域', takashio: '高潮浸水想定区域', landslide: '土砂災害警戒区域' };

export function hazardText(layer, cls) {
  if (layer === 'landslide') return cls >= 2 ? '土砂災害特別警戒区域' : '土砂災害警戒区域';
  return `${LAYER_LABEL[layer]}（${WATER_DEPTH_LABEL[cls] || ''}）`;
}

/** Warnings for one route, most important first. */
export function warningLines(w, profile) {
  const out = [];
  for (const [layer, h] of Object.entries(w.hazard)) {
    out.push(`${hazardText(layer, h.maxClass)}を約${metres(h.length)}通ります`);
  }
  if (w.stairs > 0) out.push(profile === 'wheelchair' ? `階段が${w.stairs}か所あります。通れる経路が見つかりませんでした` : `階段が${w.stairs}か所あります`);
  if (w.reasons.slope) out.push(`急な坂（最大${pct(w.maxGrade)}）を約${metres(w.reasons.slope)}通ります`);
  if (w.reasons.no_sidewalk) out.push(`歩道のない幹線道路を約${metres(w.reasons.no_sidewalk)}通ります`);
  if (w.reasons.unpaved) out.push(`未舗装の道を約${metres(w.reasons.unpaved)}通ります`);
  if (w.reasons.narrow) out.push(`狭い通路を約${metres(w.reasons.narrow)}通ります`);
  if (w.reasons.wheelchair_no) out.push('車椅子通行不可と記録された区間があります');
  if (w.crossings > 0 && profile !== 'none') out.push(`信号のない横断が${w.crossings}か所あります`);
  return out;
}

export function disasterLayers(disaster) {
  return Object.keys(DISASTERS[disaster].layers);
}
