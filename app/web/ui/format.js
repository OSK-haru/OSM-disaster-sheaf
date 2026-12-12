// Text formatting shared by the evacuee and admin screens.
// 表示名はすべて web/i18n/ の辞書から引く（core 側には言語依存の文字列を置かない）。
import { DISASTERS } from '../core/profiles.js';
import { t } from '../i18n/index.js';

export const minutes = (s) => Math.max(1, Math.round(s / 60));
export const metres = (m) => (m >= 1000
  ? t('unit.km', { n: (m / 1000).toFixed(1) })
  : t('unit.m', { n: Math.round(m / 10) * 10 }));
export const pct = (g) => `${(g * 100).toFixed(0)}%`;

export const profileLabel = (id) => t(`profile.${id}`);
export const disasterLabel = (id) => t(`disaster.${id}`);
export const disasterNote = (id) => t(`disaster.${id}.note`);
export const reasonLabel = (code) => (code ? t(`reason.${code}`) : '');

export function hazardText(layer, cls) {
  if (layer === 'landslide') return t(cls >= 2 ? 'hazard.landslideSpecial' : 'hazard.landslideWarn');
  return t('hazard.water', { layer: t(`layer.${layer}`), depth: t(`depth.${cls}`) });
}

/** Warnings for one route, most important first. `early`: hazard areas were not avoided. */
export function warningLines(w, profile, { early = false } = {}) {
  const out = [];
  for (const [layer, h] of Object.entries(w.hazard)) {
    out.push(t(early ? 'warn.hazardEarly' : 'warn.hazard', { hazard: hazardText(layer, h.maxClass), dist: metres(h.length) }));
  }
  if (w.stairs > 0) {
    out.push(t(profile === 'wheelchair' ? 'warn.stairsWheelchair' : 'warn.stairs', { n: w.stairs }));
  }
  if (w.reasons.slope) out.push(t('warn.slope', { pct: pct(w.maxGrade), dist: metres(w.reasons.slope) }));
  if (w.reasons.no_sidewalk) out.push(t('warn.noSidewalk', { dist: metres(w.reasons.no_sidewalk) }));
  if (w.reasons.unpaved) out.push(t('warn.unpaved', { dist: metres(w.reasons.unpaved) }));
  if (w.reasons.narrow) out.push(t('warn.narrow', { dist: metres(w.reasons.narrow) }));
  if (w.reasons.wheelchair_no) out.push(t('warn.wheelchairNo'));
  if (w.crossings > 0 && profile !== 'none') out.push(t('warn.crossings', { n: w.crossings }));
  return out;
}

export function disasterLayers(disaster) {
  return Object.keys(DISASTERS[disaster].layers);
}
