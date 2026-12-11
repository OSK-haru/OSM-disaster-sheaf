// Turn-by-turn text directions from a route polyline (for screen readers and quick reading).
//
// 曲がる向きは文のかけらを足し合わせず、1文ずつ辞書から引く（語順が言語ごとに違うため）。
// i18n はDOMに触らない純粋なモジュールなので、ここから読み込んでも core は DOM 非依存のまま。
import { haversine } from './graph.js';
import { t } from '../i18n/index.js';

function bearing(a, b) {
  const r = Math.PI / 180;
  const y = Math.sin((b[0] - a[0]) * r) * Math.cos(b[1] * r);
  const x = Math.cos(a[1] * r) * Math.sin(b[1] * r) - Math.sin(a[1] * r) * Math.cos(b[1] * r) * Math.cos((b[0] - a[0]) * r);
  return (Math.atan2(y, x) / r + 360) % 360;
}

const COMPASS = ['compass.n', 'compass.ne', 'compass.e', 'compass.se',
                 'compass.s', 'compass.sw', 'compass.w', 'compass.nw'];

/** 曲がり角の表現を、角度の符号と大きさから1つのキーに決める。 */
function turnKey(delta) {
  const side = delta > 0 ? 'Right' : 'Left';
  const size = Math.abs(delta) > 120 ? 'sharp' : Math.abs(delta) < 60 ? 'slight' : 'turn';
  return `dir.${size}${side}`;
}

/**
 * @param {number[][]} coords [[lon,lat],...]
 * @returns {{text: string, metres: number}[]}
 */
export function directions(coords, { minSegment = 8, turnAngle = 35 } = {}) {
  // Merge tiny segments so GPS-level wiggles do not become turns.
  const pts = [coords[0]];
  for (let i = 1; i < coords.length; i++) {
    const last = pts[pts.length - 1];
    if (i === coords.length - 1 || haversine(last[0], last[1], coords[i][0], coords[i][1]) >= minSegment) pts.push(coords[i]);
  }
  if (pts.length < 2) return [{ text: t('dir.veryClose'), metres: 0 }];
  const steps = [];
  let heading = bearing(pts[0], pts[1]);
  let run = 0;
  steps.push({ text: t('dir.head', { dir: t(COMPASS[Math.round(heading / 45) % 8]) }), metres: 0 });
  for (let i = 1; i < pts.length; i++) {
    run += haversine(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1]);
    if (i === pts.length - 1) break;
    const next = bearing(pts[i], pts[i + 1]);
    const delta = ((next - heading + 540) % 360) - 180;
    if (Math.abs(delta) >= turnAngle) {
      steps[steps.length - 1].metres = Math.round(run);
      steps.push({ text: t(turnKey(delta)), metres: 0 });
      run = 0;
    }
    heading = next;
  }
  steps[steps.length - 1].metres = Math.round(run);
  steps.push({ text: t('dir.arrive'), metres: 0 });
  return steps;
}
