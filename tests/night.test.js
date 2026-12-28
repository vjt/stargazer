// The Moon, the dark and the fields, against JPL's Horizons (asked on 28 December 2026) and against what is written on real eyepieces.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { distance } from '../app/guard.js';
import { chance, moon, night, sky, tonight, view } from '../app/night.js';

const ROME = { lat: 41.9, lon: 12.5 }, near = (a, b, by, what = '') => assert.ok(Math.abs(a - b) <= by, `${what} ${a}, should be ${b}`);
const minutes = (date, iso, by, what) => near((date - new Date(iso)) / 60000, 0, by, what);

test('the Moon is where Horizons has it, and as full', () => {
  for (const [when, ra, dec, lit] of [['2026-12-28T21:00Z', 163.90834, 4.76166, 70.26637], ['2027-01-22T12:00Z', 124.71669, 21.33256, 99.97851],
    ['2027-07-04T01:00Z', 101.85049, 25.69541, 0.06651], ['2029-03-10T18:00Z', 302.96212, -18.25569, 17.49793], ['2035-10-01T03:00Z', 183.26281, 1.18899, 0.25435]]) {
    const at = moon(new Date(when));
    near(distance(at, { ra: ra / 15, dec }), 0, 0.1, when);
    near(at.lit * 100, lit, 0.5, when);
  }
});

test('a night in Rome: when it is dark, and when the Moon rises', () => {
  for (const now of ['2026-12-28T13:00Z', '2026-12-28T22:00Z', '2026-12-29T04:00Z']) {  // before it, in it, and after midnight
    const n = night(ROME, new Date(now));
    minutes(n.from, '2026-12-28T17:27Z', 10, now);
    minutes(n.rises, '2026-12-28T21:21Z', 12, now);
    assert.equal(n.sets, undefined);
    assert.ok(n.deep);
  }
  minutes(night(ROME, new Date('2026-12-29T08:00Z')).from, '2026-12-29T17:28Z', 10, 'the next one, when the day has begun');
});

test('in the north the summer has a poor night, and then none', () => {
  assert.equal(night({ lat: 52, lon: 10 }, new Date('2027-06-21T12:00Z')).deep, false);
  assert.equal(night({ lat: 68, lon: 20 }, new Date('2027-06-21T12:00Z')), null);
});

const EYE = { dark: 21.5 }, evening = new Date('2026-12-28T13:00Z');
const M31 = { id: 'M 31', type: 'G', ra: 0.712, dec: 41.27, mag: 3.4, size: 178, small: 70, fame: 50000 };

test('when an object stands well', () => {
  const n = night(ROME, evening), cluster = { type: 'OpC', ra: 5.588, dec: -5.39 };  // where Orion's nebula is
  const orion = chance(cluster, ROME, { ...n, steps: n.steps.map(s => ({ ...s, moon: { ...s.moon, altitude: -5 } })) }, evening, EYE);
  near(orion.best.altitude, 90 - 41.9 - 5.36, 0.2);
  near(orion.best.azimuth, 180, 3);
  const andromeda = chance(M31, ROME, n, evening, EYE);
  assert.ok(andromeda.already && +andromeda.from === +n.from && andromeda.best.altitude > 85);
  assert.ok(andromeda.to > n.rises && andromeda.to < new Date('2026-12-28T22:40Z'), 'the Moon ends it before it is low');
  assert.equal(chance({ type: 'G', ra: 12, dec: -60 }, ROME, n, evening, EYE), null);
  const late = chance(M31, ROME, n, new Date('2026-12-28T21:00Z'), EYE);
  assert.ok(late.from >= new Date('2026-12-28T20:50Z'), 'what is past does not count');
});

test('the Moon takes the evening from a nebula, and not from a planet', () => {
  const n = night(ROME, evening), at = { ra: 8.5, dec: 20 };  // high at two in the morning, when the Moon is up
  const nebula = chance({ ...at, type: 'HII' }, ROME, n, evening, EYE), planet = chance({ ...at, type: 'Pla', moves: true }, ROME, n, evening, EYE);
  assert.ok(nebula.best.date <= n.rises, 'before the Moon');
  minutes(planet.best.date, '2026-12-29T01:15Z', 20, 'at its highest');
  const own = chance({ id: 'Moon', type: 'Moo', moves: true }, ROME, n, evening, EYE);
  minutes(own.best.date, '2026-12-29T03:50Z', 12, 'the Moon itself: Horizons');
});

test('what is worth the most', () => {
  const n = night(ROME, evening), at = { ra: 3, dec: 40, type: 'OpC', size: 30 }, dim = { ...M31, id: 'dim', mag: null, type: 'HII' };
  const order = (list, sky) => tonight(list, ROME, n, evening, sky).map(t => t.object.id);
  assert.deepEqual(order([{ ...at, id: 'known', fame: 100 }, { ...at, id: 'famous', fame: 1000 }, { ...at, dec: -80, id: 'never', fame: 1e6 }], EYE), ['famous', 'known']);
  assert.deepEqual(order([dim, M31], EYE), ['M 31'], 'for the eye it is nothing');
  assert.deepEqual(order([dim, M31], { ...EYE, camera: true }).sort(), ['M 31', 'dim']);
  assert.deepEqual(order([{ ...at, id: 'dot', size: 0.7, fame: 900 }, { ...at, id: 'fills', fame: 800 }], { ...EYE, camera: true, field: 73 }), ['fills', 'dot']);
  const pair = { ...at, type: '**', size: null, pair: [5.4, 1.9, 3], id: 'pair', fame: 1000 }, wide = { ...EYE, field: 73 };
  assert.deepEqual(order([pair, { ...at, id: 'fills', fame: 800 }], wide), ['pair', 'fills']);
  assert.deepEqual(order([pair, { ...at, id: 'fills', fame: 800 }], { ...wide, camera: true }), ['fills', 'pair'], 'in a wide picture two stars are one dot');
  assert.equal(tonight(Array.from({ length: 30 }, (_, i) => ({ ...at, id: i, fame: 1 })), ROME, n, evening, EYE).length, 15);
});

test('moonlight', () => {
  const up = { ra: 6, dec: 20 }, at = degrees => ({ ra: 6 + degrees / 15, dec: 20, altitude: 50 });
  const dark = sky(up, 70, { ...at(60), altitude: -5, phase: 0 }, 21.5), full = sky(up, 70, { ...at(60), phase: 0 }, 21.5), half = sky(up, 70, { ...at(60), phase: 90 }, 21.5);
  near(dark, 21.5, 0.1);
  near(full, 18.3, 0.5);   // the paper: the full Moon takes about three magnitudes from a dark sky
  assert.ok(half > full + 1.5 && half < dark);
  assert.ok(sky(up, 70, { ...at(20), phase: 0 }, 21.5) < full, 'nearer to it is brighter');
});

test('what is seen through an eyepiece, and by a camera', () => {
  const tube = { aperture: 160, focal: 1120 };
  const camera = view({ tube, camera: { width: 5472, height: 3648, pixel: 6.54 } });
  near(camera.width, 109.8, 0.3); near(camera.height, 73.2, 0.3); near(camera.scale, 1.204, 0.005);
  const nagler = view({ tube, eyepiece: { focal: 13, field: 82, stop: 17.6 } });  // Tele Vue gives this stop for the Nagler 13
  near(nagler.power, 86.2, 0.1); near(nagler.pupil, 1.86, 0.01); near(nagler.width, 54, 0.3);
  assert.ok(nagler.round);
  near(view({ tube, factor: 2, eyepiece: { focal: 13, field: 82 } }).width, 28.6, 0.1);
});
