// The refusals, and the hour at which something sinks, against positions that others worked out.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { onward, refusal, way, via, looks, sinks, sun, sidereal, horizon, today, distance, SUN_DISTANCE } from '../app/guard.js';

const near = (a, b, by, what) => assert.ok(Math.abs(a - b) <= by, `${what}: ${a}, expected ${b}`);
const site = { lat: 45, lon: 10 };
const night = new Date('2026-12-28T00:00:00Z');

test('the Sun is where the books say', () => {
  // Meeus, Astronomical Algorithms, example 25.a
  const at = sun(new Date('1992-10-13T00:00:00Z'));
  near(at.ra * 15, 198.38083, 0.02, 'right ascension');
  near(at.dec, -7.78507, 0.02, 'declination');
  // equinox and solstice of 2026
  near(sun(new Date('2026-03-20T14:46:00Z')).dec, 0, 0.01, 'equinox');
  near(sun(new Date('2026-06-21T08:24:00Z')).dec, 23.436, 0.01, 'solstice');
});

test('the height and the direction are what the books say', () => {
  // Meeus, example 13.b: Venus from the US Naval Observatory; his azimuth starts from the south
  const at = horizon({ ra: 347.3193375 / 15, dec: -6.719892 }, { lat: 38.92139, lon: -77.06556 }, new Date('1987-04-10T19:21:00Z'));
  near(at.altitude, 15.1249, 0.02, 'altitude');
  near(at.azimuth, 68.0337 + 180, 0.02, 'azimuth');
});

test('from J2000 to the sky of a day', () => {
  // Meeus, example 21.b: theta Persei on 13.19 November 2028, his own motion already added
  const at = today({ ra: 41.054063 / 15, dec: 49.227750 }, new Date('2028-11-13T04:33:36Z'));
  near(at.ra * 15, 41.547214, 0.003, 'right ascension');
  near(at.dec, 49.348483, 0.003, 'declination');
});

test('a target under the horizon, or under the chosen height, is refused', () => {
  const pole = { ra: 2.53, dec: 89.26 }, south = { ra: 6.4, dec: -52.7 };  // Polaris, Canopus
  assert.equal(refusal(pole, site, night, 15), null);
  near(refusal(pole, site, night, 50).altitude, 45, 1, 'the pole is as high as the latitude');
  assert.equal(refusal(pole, site, night, 50).why, 'low');
  assert.equal(refusal(south, site, night, 0).why, 'low');
  assert.ok(refusal(south, site, night, 0).altitude < 0);
  // a lowest height that makes no sense never opens what is under the horizon
  for (const lowest of [-30, NaN, undefined, '0', null]) assert.equal(refusal(south, site, night, lowest).why, 'low');
});

test('near the Sun is refused, day and night, whatever the height', () => {
  const noon = new Date('2026-06-21T11:20:00Z'), s = sun(noon);
  assert.ok(horizon(s, site, noon).altitude > 60);
  for (const [away, why] of [[0, 'sun'], [10, 'sun'], [SUN_DISTANCE - 0.5, 'sun'], [SUN_DISTANCE + 0.5, undefined]]) {
    assert.equal(refusal({ ra: s.ra, dec: s.dec - away }, site, noon, 0)?.why, why, `${away} degrees away`);
  }
  assert.equal(refusal(sun(night), site, night, 0).why, 'sun');
});

test('without a site, or with a target that is not one, nothing goes', () => {
  const pole = { ra: 2.53, dec: 89.26 };
  for (const none of [null, undefined, {}, { lat: NaN, lon: 10 }, { lat: 45 }, { lat: '45', lon: '10' }]) assert.equal(refusal(pole, none, night, 0).why, 'site');
  for (const bad of [null, {}, { ra: NaN, dec: 0 }, { ra: 25, dec: 0 }, { ra: 5, dec: 91 }]) assert.equal(refusal(bad, site, night, 0).why, 'target');
});

test('distances', () => {
  near(distance({ ra: 0, dec: 0 }, { ra: 6, dec: 0 }), 90, 1e-9, 'a quarter');
  near(distance({ ra: 23.9, dec: 0 }, { ra: 0.1, dec: 0 }), 3, 1e-9, 'across zero hours');
  near(distance({ ra: 1, dec: 90 }, { ra: 17, dec: 90 }), 0, 1e-9, 'the pole is one place');
});

test('when something reaches the lowest height', () => {
  const height = (at, when) => horizon(today(at, when), site, when).altitude;
  for (const [at, lowest] of [[{ ra: 5.588, dec: -5.39 }, 15], [{ ra: 0.712, dec: 41.27 }, 30], [{ ra: 12.45, dec: 12.7 }, 15]]) {
    const when = sinks(at, site, night, lowest);
    near(height(at, when), lowest, 0.02, 'the height at that hour');
    assert.ok(height(at, new Date(+when - 600000)) > lowest, 'it comes from above');
    assert.ok(Math.abs(when - night) <= 24 * 3600000);
    // half an hour later the answer is the same hour, now in the past
    near(sinks(at, site, new Date(+when + 1800000), lowest) - when, 0, 2000, 'the same hour afterwards');
  }
  assert.equal(sinks({ ra: 2.53, dec: 89.26 }, site, night, 15), null, 'the pole star never sinks');
  assert.equal(sinks({ ra: 6.4, dec: -52.7 }, site, night, 15), null, 'Canopus is never up there');
});

// ---- the way there. Places by hour angle (degrees, west positive) and declination of that day: so a way can be followed by hand.

const spring = new Date('2026-03-20T11:27:30Z');  // the Sun is on the equator, and in the south of this site
const back = (h, dec, date) => {  // J2000, near enough: the sum of today() turned round
  const ra = (sidereal(site.lon, date) - h / 15 + 48) % 24, there = today({ ra, dec }, date);
  return { ra: (2 * ra - there.ra + 48) % 24, dec: Math.max(-90, Math.min(90, 2 * dec - there.dec)) };
};
const EAST = 'WEST', WEST = 'EAST';  // where the telescope looks, and the side of the pier on which it stands then

test('a way past the Sun is refused, though both its ends are good', () => {
  const from = back(-40, 0, spring), to = back(40, 0, spring);
  near(horizon(sun(spring), site, spring).azimuth, 180, 0.5, 'the Sun is in the south');
  for (const end of [from, to]) assert.equal(refusal(end, site, spring, 15), null);
  assert.equal(way(from, to, EAST, site, spring, 15).why, 'sun');
  assert.equal(way(from, to, EAST, site, spring, 15).way, true);
  assert.equal(way(back(-40, 60, spring), back(40, 60, spring), EAST, site, spring, 15), null, 'far above the Sun');
  assert.equal(way(from, to, EAST, site, night, 0)?.why === 'sun', false, 'by night the Sun is elsewhere');
});

test('a way that dips under the lowest height is refused, though both its ends are good', () => {
  // From the north-east to low in the south: the declination is there first, and the telescope is still far in the east, where that is lower.
  const from = back(-100, 35, night), to = back(-10, -25, night);
  for (const end of [from, to]) assert.equal(refusal(end, site, night, 15), null);
  const no = way(from, to, EAST, site, night, 15);
  assert.equal(no.why, 'low');
  assert.ok(no.way && no.altitude < 15);
  assert.equal(way(to, from, EAST, site, night, 15), null, 'back again both axes rise together');
  assert.equal(way(back(-10, 35, night), to, EAST, site, night, 15), null, 'straight down');
});

test('over the pole is judged only when the mount may go there', () => {
  // The Sun near the pole as seen from here cannot be: a lowest height above the pole does the same.
  const a = back(-60, 40, night), b = back(-61, 40.5, night), c = back(60, 40, night);
  for (const at of [a, b, c]) assert.ok(looks(at, site, night).altitude > 44, 'they are up');
  const lowest = 43.9, pole = looks({ ra: 0, dec: 90 }, site, night).altitude;
  assert.ok(pole > 44.9 && pole < 45.1);
  assert.equal(way(a, b, EAST, site, night, lowest), null, 'a small correction');
  assert.equal(way(a, b, EAST, site, night, 0), null);
  // With a lowest height that the pole does not reach, only the ways over it are refused.
  const high = back(-20, 50, night), next = back(-20.1, 50.1, night), over = back(20, 50, night);
  assert.equal(way(high, next, EAST, site, night, 50), null, 'near the lowest height or not, it stays on its side');
  assert.equal(way(high, next, WEST, site, night, 50).why, 'low', 'it has followed the star over the meridian: this step turns it round');
  assert.equal(way(high, next, undefined, site, night, 50).why, 'low', 'a mount that does not say its side may do either');
  assert.equal(way(high, over, EAST, site, night, 50).why, 'low', 'the other side of the meridian');
});

test('whoever is in a forbidden place may leave it, and go no deeper', () => {
  const low = back(80, 0, night), up = back(40, 0, night), down = back(85, -5, night);
  assert.equal(refusal(low, site, night, 15).why, 'low');
  assert.equal(way(low, up, WEST, site, night, 15), null);
  assert.equal(way(low, down, WEST, site, night, 15).why, 'low');
  const inside = back(10, 0, spring), out = back(50, 0, spring), through = back(-50, 0, spring);
  assert.equal(refusal(inside, site, spring, 15).why, 'sun');
  assert.equal(way(inside, out, WEST, site, spring, 15), null);
  assert.equal(way(inside, through, WEST, site, spring, 15).why, 'sun');
});

test('a mount that does not know where it looks has no way', () => {
  assert.equal(way(null, back(0, 40, night), EAST, site, night, 15).why, 'lost');
});

test('for a way that is refused there is a place to go to first', () => {
  const from = back(-100, 35, night), to = back(-10, -25, night);
  const places = [['no better', -100, 40], ['far', -10, 80], ['up', -20, 30], ['under', 0, -60]].map(([name, h, dec]) => ({ name, ...back(h, dec, night) }));
  const first = via(from, to, EAST, places, site, night, 15);
  assert.equal(first.name, 'up');
  assert.equal(way(from, first, EAST, site, night, 15), null);
  assert.equal(way(first, to, EAST, site, night, 15), null);
  assert.equal(via(from, to, EAST, [places[0], places[3]], site, night, 15), null, 'none is better than a wrong one');
  assert.ok(way(from, to, EAST, site, night, 15), 'it is needed');
});

test('of the ways that are refused between good places, most have a place to go to first', () => {
  // Random pairs, always the same ones; the places are 60 spread evenly over the sky.
  let seed = 7;
  const random = () => (seed = seed * 48271 % 2147483647) / 2147483647;
  const good = at => refusal(at, site, night, 15) === null, some = () => { for (;;) { const at = { ra: random() * 24, dec: Math.asin(random() * 2 - 1) * 180 / Math.PI }; if (good(at)) return at; } };
  const places = Array.from({ length: 60 }, (_, n) => ({ ra: n * 0.618034 % 1 * 24, dec: Math.asin(1 - (2 * n + 1) / 60) * 180 / Math.PI })).filter(good);
  let refused = 0, helped = 0;
  for (let n = 0; n < 1500; n++) {
    const from = some(), to = some(), side = horizon(today(from, night), site, night).azimuth < 180 ? EAST : WEST;
    if (!way(from, to, side, site, night, 15)) continue;
    refused++;
    if (via(from, to, side, places, site, night, 15)) helped++;
  }
  assert.ok(refused > 30 && refused < 150, `${refused} of 1500 are refused`);
  assert.equal(helped, refused, `${helped} of ${refused} have one`);
});

test('by hand a telescope that is too low, or too near the Sun, may only go out of there', () => {
  const lst = sidereal(site.lon, night), hour = h => ({ ra: ((lst - h) % 24 + 24) % 24, dec: 20 });  // of that day and not of J2000: here the difference does not matter
  const west = hour(6.5), east = hour(-6.5), ways = (place, date, lowest) => [[1, 0], [-1, 0], [0, 1], [0, -1]].map(way => onward(place, way, site, date, lowest)?.why || '');
  assert.ok(horizon(west, site, night).altitude < 15 && horizon(west, site, night).altitude > 5);
  assert.deepEqual(ways(west, night, 15), ['low', '', '', 'low'], 'low in the west: back to the east, or north');
  assert.deepEqual(ways(east, night, 15), ['', 'low', '', 'low'], 'low in the east: on to the west, or north');
  assert.deepEqual(ways(west, night, 5), ['', '', '', ''], 'where it may be it may go anywhere');
  assert.equal(onward(west, [1, 1], site, night, 15) === null, horizon({ ra: west.ra - 0.5 / 15, dec: 20.5 }, site, night).altitude > horizon(west, site, night).altitude, 'askew: what comes out of the two');
  assert.equal(onward(west, [0, 0], site, night, 15), null, 'no way at all is not a wrong one');
  const noon = new Date('2026-06-21T11:20:00Z'), s = sun(noon), above = { ra: s.ra, dec: s.dec + 10 };
  assert.deepEqual(ways(above, noon, 0).slice(2), ['', 'sun'], 'north of the Sun: only north');
  // over the pole it comes down on the other side of it
  const pole = { ra: 3, dec: 89.8 };
  assert.equal(onward(pole, [0, 1], site, night, 60)?.why || '', horizon({ ra: 15, dec: 89.7 }, site, night).altitude >= horizon(pole, site, night).altitude ? '' : 'low');
  assert.equal(onward(null, [1, 0], site, night, 0).why, 'target');
  assert.equal(onward(west, [1, 0], null, night, 0).why, 'site');
});
