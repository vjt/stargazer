// What the keeper does with every position that INDIGO tells: on the way, by hand, after the stars.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Watch } from '../keeper/watch.js';
import { horizon, looks, sidereal, sinks, sun, today } from '../app/guard.js';

const site = { lat: 45, lon: 10 }, night = new Date('2026-12-28T00:00:00Z'), noon = new Date('2026-03-20T11:27:30Z');
const limits = (date, more) => ({ site, date, lowest: 15, marks: [], before: 2, ...more });
const later = (date, seconds) => new Date(+date + seconds * 1000);
const back = (h, dec, date) => {
  const ra = (sidereal(site.lon, date) - h / 15 + 48) % 24, there = today({ ra, dec }, date);
  return { ra: (2 * ra - there.ra + 48) % 24, dec: Math.min(90, 2 * dec - there.dec) };
};
const height = (at, date) => horizon(today(at, date), site, date).altitude;

// A run of the mount: positions in hour angle and declination, a second each. What stopped it, and where.
function run(watch, path, date, how = { moving: true }, lowest = 15) {
  for (const [n, [h, dec]] of path.entries()) {
    const when = later(date, n), at = back(h, dec, when), no = watch.look({ at, moving: false, tracking: false, ...how }, limits(when, { lowest }));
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
  assert.equal(run(new Watch(), path, night, { moving: true, goal: { at: back(...goal, night) } }), null);
});

test('what follows the stars is left where it sinks, and may rise from below', () => {
  const watch = new Watch(), star = { ra: 5.588, dec: -5.39 }, end = sinks(star, site, night, 15), follow = { at: star, moving: false, tracking: true };
  assert.equal(watch.look(follow, limits(later(end, -60))), null);
  assert.equal(watch.look(follow, limits(later(end, 5))).why, 'low');
  // the same star in the evening, in the east
  const rise = new Date(+end - 86164000 + 3600000);
  let up = rise;
  while (height(star, up) > 14 || height(star, later(up, 60)) < height(star, up)) up = later(up, 600);
  assert.ok(height(star, up) < 15);
  assert.equal(new Watch().look(follow, limits(up)), null, 'it rises');
});

test('until when it may still follow, and what ends it', () => {
  const star = { ra: 5.588, dec: -5.39 }, end = sinks(star, site, night, 15), until = (date, more, at = star) => new Watch().until({ at }, limits(date, more));
  assert.ok(Math.abs(until(night).when - end) < 1000);
  assert.equal(until(night).why, 'low');
  assert.equal(until(night, {}, { ra: 2.53, dec: 89.26 }), null, 'never');
  // The clock of the machine jumps by hours: the next position tells the same end.
  for (const hours of [-3, 2]) assert.ok(Math.abs(until(later(night, hours * 3600)).when - end) < 60000, `${hours} hours`);
  // a mark that comes before the horizon: the axis is 20 degrees west of home, the mark at 60, and it stops 2 before
  const { when, why } = new Watch().until({ at: star, axes: { ra: 20, dec: 95 } }, limits(night, { marks: [{ ra: 60, dec: 95 }] }));
  assert.equal(why, 'touches');
  assert.ok(Math.abs(when - night - 38 / 15.041 * 3600000) < 1000);
});

// ---- the marks: the axes go somewhere, one position each second, or `every` so many

const MARKS = [{ ra: -89.5, dec: 30 }, { ra: 88.7, dec: -39.7 }];
function turns(watch, path, { every = 1, ...how } = { moving: true }, marks = MARKS) {
  for (const [n, [ra, dec]] of path.entries()) {
    const no = watch.look({ at: { ra: 5.588, dec: 60 }, axes: { ra, dec }, moving: false, tracking: false, ...how }, limits(later(night, n * every), { marks }));
    if (no) return { ...no, n, ra, dec };
  }
  return null;
}

test('by hand it ends in front of a mark, the earlier the faster it goes', () => {
  for (const speed of [0.05, 0.55, 2.5, 3.7]) for (const every of [0.2, 0.5, 0.9]) for (const begins of [0, 0.3, 0.7]) {
    const step = speed * every, from = 86.7 - 1.2 * speed - (9 + begins) * step, no = turns(new Watch(), line([from, -40], [from + 60 * step, -40], 60), { every, moving: true });
    assert.equal(no.why, 'touches');
    // It ran on for 4.1 degrees at 3.7 a second, measured: so it stands still where it must stop, 86.7, or a step earlier. One digit of a position is no speed.
    const stands = no.ra + speed * 4.1 / 3.7, digit = 4.1 / 3.7 / 240 / every;
    assert.ok(stands <= 86.7 + digit && stands + 2 * step + digit > 86.7, `${speed}, a position every ${every} s: ${no.ra}`);
  }
  assert.equal(turns(new Watch(), line([80, -40], [0, -40], 40)), null, 'the other way');
});

test('on a mark it may leave, and go no deeper', () => {
  const at = [88.7, -39.7], rest = () => { const watch = new Watch(); turns(watch, [at], {}); return watch; };
  assert.equal(turns(rest(), line(at, [60, -39.7], 30)), null, 'back');
  assert.equal(turns(rest(), line(at, [88.7, -20], 30)), null, 'the other axis, with the same limit');
  const no = turns(rest(), line(at, [95, -39.7], 30));
  assert.ok(no.why === 'touches' && no.n <= 1, 'deeper: at once');
  assert.equal(turns(rest(), [...line(at, [80, -39.7], 9), ...line([80, -39.7], at, 9)]).why, 'touches', 'it may not come back');
});

test('the last digit of a position is no movement', () => {
  const digit = 1 / 240, path = Array.from({ length: 60 }, (_, n) => [88.7 + (n % 3 - 1) * digit, -39.7 + n * 0.1]);
  assert.equal(turns(new Watch(), path), null);
});

test('a slow movement does not go through a mark, however often the positions come', () => {
  const sky = 15.041 / 3600;
  for (const step of [sky / 5, sky / 2, sky, 0.01]) for (const say of [ra => ra, ra => Math.floor(ra * 240) / 240]) {
    const path = Array.from({ length: Math.ceil(1.5 / step) }, (_, n) => [say(86 + n * step), -40]), no = turns(new Watch(), path);  // 0.2 to 2.4 times the stars
    assert.ok(no?.why === 'touches' && Math.abs(no.ra - 86.7) < 0.03, `${step}: ${no?.ra}`);
    // The sky does it too, while a goto hangs or a finger is on the other axis.
    assert.equal(turns(new Watch(), path, { moving: true, tracking: true, goal: { at: { ra: 5.588, dec: 60 }, axes: { ra: 20, dec: -40 } } })?.ra, no.ra);
  }
});

test('a goto out of the limit is not stopped for the sky, which it follows until the motors begin', () => {
  const sky = 15.041 / 3600, how = { moving: true, tracking: true, goal: { at: { ra: 5.588, dec: 60 }, axes: { ra: 60, dec: -40 } } };
  for (const from of [86.65, 86.69, 86.7, 86.71]) for (const every of [0.2, 0.5, 1, 1.5, 3]) {
    const watch = new Watch(), rests = Array.from({ length: 3 / every }, (_, n) => [from + n * every * sky, -40]);
    turns(watch, [[from, -40]], {});
    assert.equal(turns(watch, [...rests, ...line([from, -40], [60, -40], 30)], { every, ...how }), null, `${from}, a position every ${every} s`);
  }
});

test('a goto that ends in front of a mark is not stopped for the step that it does not make', () => {
  const end = { ra: 86, dec: -40 }, path = line([20, -40], [86, -40], 30);
  assert.equal(turns(new Watch(), path).why, 'touches', 'by hand it might go on');
  assert.equal(turns(new Watch(), path, { moving: true, goal: { at: { ra: 5.588, dec: 60 }, axes: end } }), null);
});

test('what follows the sky is stopped at the mark in the west, and not at the one in the east', () => {
  const follow = { tracking: true };
  assert.equal(turns(new Watch(), [[86.6, -40]], follow), null);
  assert.equal(turns(new Watch(), [[86.71, -40]], follow).why, 'touches');
  assert.equal(turns(new Watch(), [[-89, 30]], follow), null, 'the sky leads it away from there');
  assert.equal(turns(new Watch(), [[null, 0]], follow), null, 'on the pole nobody knows');
});

test('from a forbidden place it may leave, and go no deeper', () => {
  const at = (h, dec) => [h, dec], low = [70, -10];
  const rest = watch => { watch.look({ at: back(...low, night), moving: false, tracking: false }, limits(night)); return watch; };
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
    assert.equal(watch.look({ at, moving: n > 5, tracking: false }, limits(when)), null, `position ${n}`);
  }
});

test('by hand: what the arrow may do before it moves', () => {
  const place = (h, dec, a) => ({ at: back(h, dec, night), axes: a }), by = (p, way, degrees, more) => new Watch().by_hand(p, way, degrees, limits(night, more))?.why;
  assert.equal(by(place(0, -20), [0, -1], 1), undefined, 'at 25 degrees up');
  assert.equal(by(place(0, -20), [0, -1], 11), 'low');
  assert.equal(by(place(0, -40), [0, -1], 0.01), 'low', 'under it already: no deeper');
  assert.equal(by(place(0, -40), [0, 1], 0.01), undefined, 'and up');
  const marks = { marks: MARKS };
  assert.equal(by(place(0, 60, { ra: 84, dec: -40 }), [1, 0], 5, marks), 'touches');
  assert.equal(by(place(0, 60, { ra: 84, dec: -40 }), [1, 0], 1, marks), undefined, 'a slow one may');
  assert.equal(by(place(0, 60, { ra: null, dec: 0 }), [1, 0], 1, marks), 'pole');
  assert.equal(by(place(0, 60, { ra: null, dec: 0 }), [0, 1], 1, marks), undefined);
});

test('nothing is judged when nothing moves', () => {
  assert.equal(new Watch().look({ at: back(0, -60, night), moving: false, tracking: false }, limits(night)), null);
});
