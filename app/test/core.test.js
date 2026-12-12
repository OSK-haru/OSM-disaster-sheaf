import { test } from 'node:test';
import assert from 'node:assert/strict';
import { makeFixture, lonOf, latOf, nodeId } from './fixture.js';
import { findRoutes, allowsEarly } from '../web/core/route.js';
import { auditCity } from '../web/core/audit.js';
import { snapToEdge } from '../web/core/graph.js';
import { edgeCostDetail, getCosts } from '../web/core/cost.js';
import { DISASTERS } from '../web/core/profiles.js';

test('snaps a point to the nearest edge', () => {
  const { g } = makeFixture();
  const s = snapToEdge(g, lonOf(2.5), latOf(0) + 0.0001);
  assert.ok(s);
  assert.ok(s.dist < 15, `dist ${s.dist}`);
  assert.ok(Math.abs(s.t - 0.5) < 0.05);
});

test('general profile takes the stairs straight across', () => {
  const { g, shelters } = makeFixture();
  const r = findRoutes(g, shelters, { lon: lonOf(0), lat: latOf(0), profile: 'none', disaster: 'tsunami' });
  assert.equal(r.routes[0].shelter.id, 's1');
  assert.ok(Math.abs(r.routes[0].length - 900) < 5, `length ${r.routes[0].length}`);
  assert.equal(r.routes[0].warnings.stairs, 1);
});

test('wheelchair profile detours around the stairs', () => {
  const { g, shelters } = makeFixture();
  const r = findRoutes(g, shelters, { lon: lonOf(0), lat: latOf(0), profile: 'wheelchair', disaster: 'tsunami' });
  const best = r.routes[0];
  assert.equal(best.shelter.id, 's1');
  assert.equal(best.warnings.stairs, 0);
  assert.ok(Math.abs(best.length - 2700) < 5, `length ${best.length}`); // up 9, across 9, down 9
});

test('only shelters designated for the disaster are destinations', () => {
  const { g, shelters } = makeFixture();
  const flood = findRoutes(g, shelters, { lon: lonOf(0), lat: latOf(8), profile: 'none', disaster: 'flood' });
  assert.equal(flood.routes[0].shelter.id, 's2');
  const tsunami = findRoutes(g, shelters, { lon: lonOf(0), lat: latOf(8), profile: 'none', disaster: 'tsunami' });
  assert.ok(tsunami.routes.every((x) => x.shelter.id !== 's2'));
});

test('hazard areas are penalised and reported', () => {
  const { g, shelters } = makeFixture({ floodRows: [0, 1] });
  const e = 0; // (0,0)-(1,0), inside flood rows
  const d = edgeCostDetail(g, e, 'wheelchair', 'flood');
  assert.ok(d.cost > d.len * 9, 'wheelchair in 0.5-3m flood costs at least waterMin times length');
  const r = findRoutes(g, shelters, { lon: lonOf(5), lat: latOf(0), profile: 'none', disaster: 'flood' });
  assert.ok(r.routes[0].warnings.hazard.flood.length > 0);
});

test('route coordinates start at the snapped point and end at the shelter', () => {
  const { g, shelters } = makeFixture();
  const r = findRoutes(g, shelters, { lon: lonOf(0.3), lat: latOf(0), profile: 'none', disaster: 'tsunami' });
  const c = r.routes[0].coords;
  assert.ok(Math.abs(c[0][0] - lonOf(0.3)) < 1e-6);
  assert.deepEqual(c[c.length - 1], [shelters[0].lon, shelters[0].lat]);
});

test('off-network points are rejected', () => {
  const { g, shelters } = makeFixture();
  const r = findRoutes(g, shelters, { lon: lonOf(40), lat: latOf(40), profile: 'none', disaster: 'tsunami' });
  assert.equal(r.error, 'off_network');
});

test('audit ranks the stairs wall as the critical structure for wheelchairs', () => {
  const { g, shelters } = makeFixture();
  const a = auditCity(g, shelters, { profile: 'wheelchair', disaster: 'tsunami' });
  assert.equal(a.critical[0].reason, 'stairs');
  assert.ok(a.summary.shareOver15 > 0.2);
  assert.equal(a.summary.unreachable, 0);
  const none = auditCity(g, shelters, { profile: 'none', disaster: 'tsunami' });
  assert.equal(none.summary.shareOver3, 0);
});

test('audit flags a designated shelter inside the hazard area', () => {
  const { g, shelters } = makeFixture();
  const a = auditCity(g, shelters, { profile: 'none', disaster: 'flood' });
  assert.ok(a.shelterIssues.some((x) => x.shelter.id === 's2' && x.layer === 'flood'));
});

// --- Early evacuation (leave before the water comes) ---

test('early mode is offered for river floods only', () => {
  // Tsunami arrives in minutes and landslides give no warning: never route through them.
  assert.deepEqual(Object.keys(DISASTERS).filter(allowsEarly), ['flood']);
});

test('early mode drops the hazard factor from the cost but still reports it', () => {
  const { g } = makeFixture({ floodRows: [0, 1] });
  const e = 0; // inside the flood rows
  const normal = edgeCostDetail(g, e, 'wheelchair', 'flood');
  const early = edgeCostDetail(g, e, 'wheelchair', 'flood', { ignoreHazard: true });
  assert.ok(normal.cost > early.cost * 9);
  const hz = early.parts.find((p) => p.key === 'hazard');
  assert.ok(hz && hz.ignored && hz.layer === 'flood');
  assert.ok(Math.abs(early.cost - early.len * early.mult) < 1e-9);
  assert.notEqual(getCosts(g, 'none', 'flood'), getCosts(g, 'none', 'flood', { ignoreHazard: true }));
});

test('early mode takes the short way through the flood area and warns about it', () => {
  const { g, shelters } = makeFixture({ floodRows: [0, 1] });
  const o = { lon: lonOf(5), lat: latOf(0), profile: 'none', disaster: 'flood' };
  const normal = findRoutes(g, shelters, o);
  const early = findRoutes(g, shelters, { ...o, early: true });
  assert.equal(normal.early, false);
  assert.equal(early.early, true);
  assert.equal(early.routes[0].shelter.id, 's1');
  assert.ok(Math.abs(early.routes[0].length - 400) < 5, `early length ${early.routes[0].length}`);
  assert.ok(normal.routes[0].length > 600, `normal length ${normal.routes[0].length}`);
  assert.ok(early.routes[0].warnings.hazard.flood.length > 390);
});

test('early mode keeps the destinations and the mobility penalties', () => {
  const { g, shelters } = makeFixture({ floodRows: [0, 1] });
  const r = findRoutes(g, shelters, { lon: lonOf(0), lat: latOf(0), profile: 'wheelchair', disaster: 'flood', early: true });
  assert.ok(r.routes.length > 0);
  for (const x of r.routes) {
    assert.ok(x.shelter.types.flood, 'destination is a flood shelter');
    assert.equal(x.warnings.stairs, 0, 'wheelchair still avoids the stairs');
  }
});

test('early is ignored for disasters that do not offer it', () => {
  const { g, shelters } = makeFixture();
  const o = { lon: lonOf(0), lat: latOf(0), profile: 'none', disaster: 'tsunami' };
  const a = findRoutes(g, shelters, o);
  const b = findRoutes(g, shelters, { ...o, early: true });
  assert.equal(b.early, false);
  assert.equal(a.routes[0].cost, b.routes[0].cost);
});
