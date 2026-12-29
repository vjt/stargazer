// When the stars are moved on purpose between two pictures, how often, and what it costs.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { one, plan, PATTERN } from '../app/dither.js';

// The noise of the sum of a series (squared; one picture has 1), when the dithers take their time from the pictures. The pattern of the
// sensor does not become less with more pictures, only with more places.
const noise = (count, seconds, cost, times) => times * cost < count * seconds ? 1 / (count - times * cost / seconds) + PATTERN ** 2 / (times + 1) : Infinity;

// The loop of INDIGO's imager, as it is in its source.
function moves(count, skip) {
  let times = 0;
  for (let remaining = count, next = skip; remaining; remaining--) if (remaining > 1) { if (next > 0) next--; else { next = skip; times++; } }
  return times;
}

test('an evening: a long series on by itself, with its cost; a short one off', () => {
  assert.deepEqual(plan(20, 60, 15), { on: true, every: 5, times: 3, seconds: 45 });
  assert.deepEqual(plan(9, 3, 15), { on: false, every: 5, times: 0, seconds: 0 });
  assert.equal(plan(24, 300, 15).every, 2);
  assert.equal(plan(1, 3600, 15).on, false);
});

test('his word counts more than the rule, and then at least one is made', () => {
  assert.deepEqual(plan(20, 60, 15, false), { on: false, every: 5, times: 0, seconds: 0 });
  assert.deepEqual(plan(9, 3, 15, true), { on: true, every: 5, times: 1, seconds: 15 });
  assert.equal(plan(2, 3, 15, true).times, 1);
});

test('it counts as INDIGO does', () => {
  for (let count = 1; count < 150; count++) for (const seconds of [1, 10, 60, 600]) {
    const { every, times } = plan(count, seconds, 15, true);
    assert.equal(times, moves(count, every - 1), `${count} of ${seconds} s`);
  }
});

test('never a tenth noisier than the best of all ways to share the same time', () => {
  for (const seconds of [2, 10, 30, 60, 180, 600]) for (const count of [5, 10, 20, 50, 100, 300]) for (const each of [8, 15, 40]) {
    const all = Array.from({ length: count }, (_, times) => Math.sqrt(noise(count, seconds, each, times)));
    const ours = all[plan(count, seconds, each).times];
    assert.ok(ours < Math.min(...all) * 1.1, `${count} of ${seconds} s, ${each} s each: ${ours} against ${Math.min(...all)}`);
  }
});

const settings = (exposure, speed) => Object.fromEntries(Object.entries({ EXPOSURE: exposure, MAX_PULSE: 1, SPEED_RA: speed }).map(([name, value]) => [name, { value }]));

test('one dither: time for the longest way, and then five pictures of a star that stands still', () => {
  assert.deepEqual(one(settings(1, 0.5), 1, 1, 0), { far: 3, pictures: 17, most: 68, seconds: 23 });
  assert.deepEqual(one(settings(2, -0.5), 1, 1, 0), { far: 3, pictures: 17, most: 102, seconds: 40 });
  assert.equal(one(settings(1, 0.5), 1, 1, 60).pictures, 29);  // half as fast
  assert.deepEqual(one(settings(1, 0), 1, 1, 0), { far: 3, pictures: 5, most: 20, seconds: 5 });
  assert.deepEqual(one(settings(4, 0.5), 1, 1, 90), { far: 3, pictures: 50, most: 300, seconds: 250 });
});

test('how far: three points of the main camera, in those of the guide camera, and never more than INDIGO takes', () => {
  const far = (guide, camera) => one(settings(1, 1), guide, camera, 0).far;
  assert.equal(far(4, 2), 1.5);
  assert.equal(far(1, 2), 6);
  assert.equal(far(1, 40), 15);
  assert.equal(far(0, 1), 3);
  assert.equal(far(2, 0), 3);
});
