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

// 表示名は言語ごとに web/i18n/ にある（キーは profile.<id>）。
export const PROFILES = Object.freeze({
  none: {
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

// Disaster types offered in the UI. 表示名と注意文は言語ごとに web/i18n/ にある
// （キーは disaster.<id> と disaster.<id>.note）。
//   shelterKey: which designation of 指定緊急避難場所 counts as a destination
//   layers: hazard layers applied as penalties, with their class -> multiplier table
//   early: offers "leave before the water comes" routing, which ignores the hazard penalties.
//          Only for river floods, which give hours of warning between heavy rain and overflow.
//          Not for tsunami (minutes), landslide (no warning) or takashio (no data in Ibaraki).
const WATER = [1, 3, 8, 20, 40, 60, 80, 8];
const TSUNAMI = [1, 5, 15, 30, 50, 70, 90, 15];
export const DISASTERS = Object.freeze({
  tsunami: { shelterKey: 'tsunami',
    layers: { tsunami: TSUNAMI },
  },
  flood: { shelterKey: 'flood', early: true,
    layers: { flood: WATER },
  },
  takashio: { shelterKey: 'takashio',
    layers: { takashio: WATER },
  },
  landslide: { shelterKey: 'landslide',
    layers: { landslide: [1, 6, 20] },
  },
  earthquake: { shelterKey: 'earthquake',
    // Earthquake routing penalises landslide warning areas (slope failure risk). Tsunami is a
    // separate choice: near the coast, choose 津波 instead.
    layers: { landslide: [1, 3, 8] },
  },
});

export function slopeMultiplier(profile, grade) {
  for (const [max, m] of profile.slope) if (grade <= max) return m;
  return profile.slope[profile.slope.length - 1][1];
}
