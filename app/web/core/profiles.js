// Mobility profiles and hazard penalty tables.
//
// Every number here is a design parameter, not a measured value. The base objective is the
// walking distance to the nearest designated shelter; the multipliers below inflate the cost
// of edges that are slower, riskier or impassable for a given person. Keeping them in one data
// file lets the city (or a researcher) tune them without touching the routing code.
//
// slope: list of [maxGrade, multiplier]; the first entry whose maxGrade >= |grade| applies.
// Reference points: 1/12 (8.3%) is the steepest ramp allowed for wheelchairs indoors and 1/20
// (5%) the recommended outdoor gradient in Japan's barrier-free guidelines.

export const PROFILES = Object.freeze({
  none: {
    label: '特になし',
    speed: 1.0, // m/s, evacuation walking speed used for the time estimate
    stairs: 1.2,
    slope: [[0.08, 1], [0.12, 1.15], [Infinity, 1.3]],
    unpaved: 1.0,
    majorNoSidewalk: 1.2,
    crossingUnsignaled: 0, // additional metres
    tactile: 1.0,
    narrow: 1.0,
    wheelchairNo: 1.0,
    hazardScale: 1.0,
    waterMin: 1, // minimum multiplier for any edge in a water hazard area
  },
  wheelchair: {
    label: '車椅子',
    speed: 0.8,
    stairs: 200, // effectively impassable; kept finite so a route is still shown, with a warning
    slope: [[0.02, 1], [0.05, 1.5], [0.083, 4], [0.12, 15], [Infinity, 60]],
    unpaved: 3,
    majorNoSidewalk: 1.5,
    crossingUnsignaled: 20,
    tactile: 1.0,
    narrow: 3,
    wheelchairNo: 50,
    hazardScale: 2.0,
    waterMin: 10, // even shallow water stops a wheelchair
  },
  blind: {
    label: '視覚障害',
    speed: 0.7,
    stairs: 1.5,
    slope: [[0.08, 1], [0.12, 1.2], [Infinity, 1.5]],
    unpaved: 1.3,
    majorNoSidewalk: 4,
    crossingUnsignaled: 60,
    tactile: 0.85, // routes along tactile paving are preferred
    narrow: 1.5,
    wheelchairNo: 1.0,
    hazardScale: 1.5,
    waterMin: 4,
  },
  limited: {
    label: '歩行が困難（杖・高齢など）',
    speed: 0.6,
    stairs: 6,
    slope: [[0.03, 1], [0.05, 1.3], [0.083, 2.5], [0.12, 5], [Infinity, 10]],
    unpaved: 1.5,
    majorNoSidewalk: 1.5,
    crossingUnsignaled: 30,
    tactile: 1.0,
    narrow: 1.2,
    wheelchairNo: 1.0,
    hazardScale: 1.5,
    waterMin: 6,
  },
  stroller: {
    label: 'ベビーカー・乳幼児連れ',
    speed: 0.9,
    stairs: 40,
    slope: [[0.05, 1], [0.083, 2], [0.12, 6], [Infinity, 20]],
    unpaved: 2,
    majorNoSidewalk: 1.5,
    crossingUnsignaled: 15,
    tactile: 1.0,
    narrow: 2,
    wheelchairNo: 5,
    hazardScale: 1.5,
    waterMin: 8,
  },
});

// Disaster types offered in the UI.
//   shelterKey: which designation of 指定緊急避難場所 counts as a destination
//   layers: hazard layers applied as penalties, with their class -> multiplier table
const WATER = [1, 3, 8, 20, 40, 60, 80, 8];
const TSUNAMI = [1, 5, 15, 30, 50, 70, 90, 15];
export const DISASTERS = Object.freeze({
  tsunami: {
    label: '津波', shelterKey: 'tsunami',
    layers: { tsunami: TSUNAMI },
    note: '海から離れ、できるだけ高い場所へ。揺れたらすぐに避難してください。',
  },
  flood: {
    label: '洪水（川の氾濫）', shelterKey: 'flood',
    layers: { flood: WATER },
    note: '浸水が始まる前に避難してください。水が来てからの移動は危険です。',
  },
  takashio: {
    label: '高潮', shelterKey: 'takashio',
    layers: { takashio: WATER },
    note: '台風の接近前に避難してください。',
  },
  landslide: {
    label: '土砂災害', shelterKey: 'landslide',
    layers: { landslide: [1, 6, 20] },
    note: '崖や斜面から離れて避難してください。',
  },
  earthquake: {
    label: '地震', shelterKey: 'earthquake',
    // Earthquake routing penalises landslide warning areas (slope failure risk). Tsunami is a
    // separate choice: near the coast, choose 津波 instead.
    layers: { landslide: [1, 3, 8] },
    note: '海の近くでは津波のおそれがあります。その場合は「津波」を選んでください。',
  },
});

export function slopeMultiplier(profile, grade) {
  for (const [max, m] of profile.slope) if (grade <= max) return m;
  return profile.slope[profile.slope.length - 1][1];
}
