// What the keeper does with every position that INDIGO tells: on the way, by hand, after the stars.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Watch } from '../keeper/watch.js';
import { horizon, looks, sidereal, sinks, sun, today } from '../app/guard.js';

const site = { lat: 45, lon: 10 }, night = new Date('2026-12-28T00:00:00Z'), noon = new Date('2026-03-20T11:27:30Z');
const later = (date, seconds) => new Date(+date + seconds * 1000);
const back = (h, dec, date) => {
  const ra = (sidereal(site.lon, date) - h / 15 + 48) % 24, there = today({ ra, dec }, date);
  return { ra: (2 * ra - there.ra + 48) % 24, dec: Math.min(90, 2 * dec - there.dec) };
};
const height = (at, date) => horizon(today(at, date), site, date).altitude;

// A run of the mount: positions in hour angle and declination, a second each. What stopped it, and where.
function run(watch, path, date, how = { moving: true }, lowest = 15) {
  for (const [n, [h, dec]] of path.entries()) {
    const when = later(date, n), at = back(h, dec, when), no = watch.look({ at, moving: false, tracking: false, ...how }, site, when, lowest);
    if (no) return { ...no, n, at, when };
  }
  return null;
}
const line = (from, to, steps) => Array.from({ length: steps + 1 }, (_, n) => from.map((a, i) => a + (to[i] - a) * n / steps));

test('a movement by hand to the horizon ends before the lowest height', () => {
  const no = run(new Watch(), line([0, 40], [0, -60], 50), night);  // 2 degrees a second, straight down
  assert.equal(no.why, 'low');
  assert.ok(height(no.at, no.when) >= 15 && height(no.at, no.when) < 19.1 && height(no.at, no.when) - 2 >= 15, `${height(no.at, no.when)}`);
});

test('a movement to the Sun ends before it is too near', () => {
  const s = today(sun(noon), noon), no = run(new Watch(), line([-60, 0], [0, 0], 30), noon);
  assert.equal(no.why, 'sun');
  assert.ok(looks(no.at, site, no.when).away >= 20, `${looks(no.at, site, no.when).away}`);
  assert.ok(looks(no.at, site, no.when).away < 24.1 && looks(no.at, site, no.when).away - 2 >= 20);
  assert.ok(s);
});

test('across the pole nothing is wrong with a movement', () => {
  const over = line([-90, 80], [-90, 100], 10).map(([h, d]) => d > 90 ? [h + 180, 180 - d] : [h, d]);
  assert.equal(run(new Watch(), over, night), null);
});

test('a goto that ends just above the lowest height is not stopped for the step that it does not make', () => {
  const goal = [0, -29.5], path = line([0, 20], goal, 20), when = later(night, 20);
  assert.ok(height(back(...goal, when), when) > 15 && height(back(...goal, when), when) < 16);
  assert.equal(run(new Watch(), path, night).why, 'low', 'by hand it might go on');
  assert.equal(run(new Watch(), path, night, { moving: true, target: back(...goal, night) }), null);
});

test('what follows the stars is left where it sinks, and may rise from below', () => {
  const watch = new Watch(), star = { ra: 5.588, dec: -5.39 }, end = sinks(star, site, night, 15), follow = { at: star, moving: false, tracking: true };
  assert.equal(watch.look(follow, site, later(end, -60), 15), null);
  assert.equal(watch.look(follow, site, later(end, 5), 15).why, 'low');
  // the same star in the evening, in the east
  const rise = new Date(+end - 86164000 + 3600000);
  let up = rise;
  while (height(star, up) > 14 || height(star, later(up, 60)) < height(star, up)) up = later(up, 600);
  assert.ok(height(star, up) < 15);
  assert.equal(new Watch().look(follow, site, up, 15), null, 'it rises');
});

test('how long it may still follow', () => {
  const watch = new Watch(), star = { ra: 5.588, dec: -5.39 }, end = sinks(star, site, night, 15);
  assert.ok(Math.abs(watch.lasts(star, site, night, 15) - (end - night) / 1000) < 1);
  assert.equal(watch.lasts({ ra: 2.53, dec: 89.26 }, site, night, 15), 0, 'never');
  // The clock of the machine jumps by hours: the next position tells another end.
  for (const hours of [-3, 2]) {
    const wrong = later(night, hours * 3600);
    assert.ok(Math.abs(watch.lasts(star, site, wrong, 15) - (end - wrong) / 1000) < 60, `${hours} hours`);
  }
});

test('from a forbidden place it may leave, and go no deeper', () => {
  const at = (h, dec) => [h, dec], low = [70, -10];
  const rest = watch => { watch.look({ at: back(...low, night), moving: false, tracking: false }, site, night, 15); return watch; };
  assert.ok(height(back(...low, night), night) < 15);
  assert.equal(run(rest(new Watch()), line(low, at(30, 10), 20), night), null, 'up');
  const no = run(rest(new Watch()), line(low, at(110, -10), 20), night);
  assert.equal(no.why, 'low');
  assert.ok(no.n <= 1, 'down: at once');
  // out, and in again
  assert.equal(run(rest(new Watch()), [...line(low, at(30, 10), 20), ...line(at(30, 10), low, 20)], night).why, 'low', 'it may not come back');
});

test('slowly out of a forbidden place, with positions in whole seconds as an LX200 gives them', () => {
  const watch = new Watch(), whole = at => ({ ra: Math.round(at.ra * 3600) / 3600, dec: Math.round(at.dec * 3600) / 3600 });
  for (let n = 0; n < 300; n++) {
    const when = later(night, n), at = whole(back(70 - Math.max(0, n - 5) * 0.002, -10, when));  // 7 seconds of arc a second
    assert.equal(watch.look({ at, moving: n > 5, tracking: false }, site, when, 15), null, `position ${n}`);
  }
});

test('nothing is judged when nothing moves', () => {
  assert.equal(new Watch().look({ at: back(0, -60, night), moving: false, tracking: false }, site, night, 15), null);
});
