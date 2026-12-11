import { test } from 'node:test';
import assert from 'node:assert/strict';
import { directions } from '../web/core/directions.js';
import { lonOf, latOf } from './fixture.js';

test('one right turn on an L-shaped route', () => {
  // north 300 m, then east 200 m
  const c = [[lonOf(0), latOf(0)], [lonOf(0), latOf(3)], [lonOf(2), latOf(3)]];
  const d = directions(c);
  assert.equal(d[0].text, '北へ進む');
  assert.ok(Math.abs(d[0].metres - 300) < 3);
  assert.equal(d[1].text, '右に曲がる');
  assert.ok(Math.abs(d[1].metres - 200) < 3);
  assert.equal(d.at(-1).text, '避難場所に到着');
});
