// Turn-by-turn text directions from a route polyline (for screen readers and quick reading).
import { haversine } from './graph.js';

function bearing(a, b) {
  const r = Math.PI / 180;
  const y = Math.sin((b[0] - a[0]) * r) * Math.cos(b[1] * r);
  const x = Math.cos(a[1] * r) * Math.sin(b[1] * r) - Math.sin(a[1] * r) * Math.cos(b[1] * r) * Math.cos((b[0] - a[0]) * r);
  return (Math.atan2(y, x) / r + 360) % 360;
}

const COMPASS = ['北', '北東', '東', '南東', '南', '南西', '西', '北西'];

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
  if (pts.length < 2) return [{ text: '目的地はすぐそばです', metres: 0 }];
  const steps = [];
  let heading = bearing(pts[0], pts[1]);
  let run = 0;
  steps.push({ text: `${COMPASS[Math.round(heading / 45) % 8]}へ進む`, metres: 0 });
  for (let i = 1; i < pts.length; i++) {
    run += haversine(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1]);
    if (i === pts.length - 1) break;
    const next = bearing(pts[i], pts[i + 1]);
    const delta = ((next - heading + 540) % 360) - 180;
    if (Math.abs(delta) >= turnAngle) {
      steps[steps.length - 1].metres = Math.round(run);
      const side = delta > 0 ? '右' : '左';
      const sharp = Math.abs(delta) > 120 ? 'に大きく' : Math.abs(delta) < 60 ? '斜め' : 'に';
      steps.push({ text: sharp === '斜め' ? `${side}斜め前へ曲がる` : `${side}${sharp}曲がる`, metres: 0 });
      run = 0;
    }
    heading = next;
  }
  steps[steps.length - 1].metres = Math.round(run);
  steps.push({ text: '避難場所に到着', metres: 0 });
  return steps;
}
