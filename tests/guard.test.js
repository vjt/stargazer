// The refusals, and the hour at which something sinks, against positions that others worked out.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { axes, goal } from '../app/reach.js';
import { refusal, way, via, looks, sinks, sun, sidereal, horizon, today, distance, SUN_DISTANCE } from '../app/guard.js';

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

// ---- the way begins where the axes are, by the count of the mount

const dusk = new Date('2026-12-27T16:50:00Z');  // the sidereal time of this site is nearly 0: seen from today, the pole of J2000 is in the north then, half a turn from home
const counts = (h, dec, date) => ({ ra: (sidereal(site.lon, date) - h / 15 + 48) % 24, dec });  // as the mount says it

test('from home, at the pole, the way begins at home', () => {
  // The owner's telescope, 1 January 2027: parked, its hour angle 85 degrees before the south, Neptune nearly in the south. It was refused: "under 15 degrees".
  const home = counts(-85.4, 90, dusk), neptune = { ra: 0.05, dec: -1.3 };
  assert.equal(refusal(neptune, site, dusk, 15), null);
  assert.equal(way(home, neptune, EAST, site, dusk, 15), null);
  // The same with the axis turned by 76 degrees to the east, which a StarGO on the pole does not say (docs/findings.md): that way is truly too low.
  const no = way(counts(-166, 90, dusk), neptune, EAST, site, dusk, 15);
  assert.deepEqual([no?.why, no?.way], ['low', true]);
});

test('from home it goes to everything that is high enough, at any hour', () => {
  let n = 0;
  for (let hours = 0; hours < 24; hours += 3) for (let h = -175; h < 180; h += 14) for (let dec = -28; dec < 90; dec += 13) {
    const date = new Date(+night + hours * 3600000), to = counts(h, dec, date);
    if (refusal(to, site, date, 15)) continue;
    const no = way(counts(h < 0 ? -90 : 90, 90, date), to, h < 0 ? EAST : WEST, site, date, 15);
    if (no?.why === 'sun') continue;  // that one may stand on the way
    n++;
    assert.equal(no, null, `${h} ${dec} at ${hours}`);
  }
  assert.ok(n > 700, `${n}`);
});

test('the other side of the pier is reached through home, also when it has followed a star past the south', () => {
  // The tube in the west, 5 degrees past the south: its axis is 95 degrees west of home. For a place 2 degrees past the south it goes to 88 east of home (reach.js),
  // over the pole, and comes down in the west. The other way round, which no mount takes, comes down in the east.
  const morning = new Date('2026-06-21T06:42:00Z'), evening = new Date('2026-06-21T16:02:00Z');
  for (const [date, why] of [[morning, undefined], [evening, 'sun']]) {
    const way_ = way(counts(5, 30, date), counts(2, 30, date), EAST, site, date, 15);
    assert.equal(way_?.why, why, `${date}`);
  }
});

test('no way is allowed on which the axes, as reach.js counts them, lead to a forbidden place', () => {
  let seed = 11, low = 0, sunny = 0, free = 0;
  const random = (a, b) => a + (b - a) * (seed = seed * 48271 % 2147483647) / 2147483647, part = (a, b, gone) => a + Math.sign(b - a) * Math.min(gone, Math.abs(b - a));
  for (let n = 0; n < 4000; n++) {
    // Near the pole more often than elsewhere, with the tube on the side where it belongs or up to 15 degrees past the south.
    const date = new Date(+night + random(0, 365) * 86400000), lst = sidereal(site.lon, date), east = random(0, 1) < 0.5, turned = random(-90, 90) + (east ? 1 : -1) * random(-15, 0);
    const from = { ra: turned, dec: (east ? 1 : -1) * (n % 2 ? random(0.001, 2) : random(2, 110)) }, to = counts(random(-180, 180), random(-30, 90), date), end = goal(to, lst);
    const at = ({ ra, dec }) => ({ ra: ((lst - ra / 15 + (dec < 0 ? 6 : -6)) % 24 + 24) % 24, dec: 90 - Math.abs(dec) }), start = at(from);  // where the axes look
    near(axes(start, east, lst).ra, turned, 1e-6, 'the axis of that place');
    if (refusal(start, site, date, 15) || refusal(to, site, date, 15)) continue;
    let no = null;
    for (let gone = 0; gone < Math.max(Math.abs(end.ra - from.ra), Math.abs(end.dec - from.dec)) && !no; gone += 0.5) no = refusal(at({ ra: part(from.ra, end.ra, gone), dec: part(from.dec, end.dec, gone) }), site, date, 15);
    const judged = way(start, to, east ? 'EAST' : 'WEST', site, date, 15);
    if (no) { assert.ok(judged, `${JSON.stringify([from, to, end, no])} at ${date}`); no.why === 'low' ? low++ : sunny++; } else if (!judged) free++;
  }
  assert.ok(low > 20 && sunny > 20 && free > 500, `${low} too low, ${sunny} at the Sun, ${free} free`);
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
