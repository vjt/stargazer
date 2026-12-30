// The refusals, and the hour at which something sinks, against positions that others worked out.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { onward, refusal, sidereal, sinks, sun, horizon, today, distance, SUN_DISTANCE } from '../app/guard.js';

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
