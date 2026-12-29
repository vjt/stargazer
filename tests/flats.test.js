import { test } from 'node:test';
import assert from 'node:assert/strict';
import { next, times } from '../app/flats.js';

const CANON = { '0c': { label: 'Bulb' }, 10: { label: '30s' }, 38: { label: '1s' }, 40: { label: '0.5s' }, 43: { label: '0.4s' }, 75: { label: '1/200s' }, 78: { label: '1/250s' }, 98: { label: '1/4000s' } };

test('the times of a Canon are its own, without Bulb and without those that are too short', () => {
  assert.deepEqual(times(CANON).map(t => [t.item, t.seconds]).sort((a, b) => a[1] - b[1]), [['75', 0.005], ['43', 0.4], ['40', 0.5], ['38', 1], ['10', 30]]);
  assert.equal(Math.min(...times({}).map(t => t.seconds)), 1 / 200);
});

// A sensor in a light that fills it in `full` seconds. It goes on until the time stays the same, as the page does.
function settle(full, seconds = 1) {
  for (let tries = 1; ; tries++) {
    const best = next(times({}), seconds, Math.min(1, seconds / full));
    if (typeof best === 'string') return best;
    if (best.seconds === seconds) return { seconds, tries, level: seconds / full };
    seconds = best.seconds;
  }
}

test('the time settles in the middle of the range, from too bright (halving each time) and from too dark', () => {
  for (const full of [0.0105, 0.03, 0.4, 1, 2, 7, 55]) {
    const found = settle(full);
    assert.ok(found.level > 0.5 / 1.2 && found.level < 0.5 * 1.2 && found.tries <= 9, JSON.stringify([full, found]));
  }
});

test('a light that no time is right for is said', () => {
  assert.equal(settle(0.001), 'bright');
  assert.equal(settle(200), 'dark');
  assert.equal(next(times({}), 1, 0), 'dark');
});
