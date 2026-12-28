// A camera on a mount whose axis is off by a known amount, under the true stars: what comes back must be that amount.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { axis, earth, pole, recognise, sky, spot, wrong } from '../app/axis.js';
import { stars as find } from '../app/shift.js';
import { STARS } from '../app/pole-stars.js';

const RAD = Math.PI / 180, EAST = 12.5, WHEN = Date.UTC(2026, 11, 28, 20), SIZE = { width: 1280, height: 960 };
let seed = 1;
const chance = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
const around = () => Math.sqrt(-2 * Math.log(chance())) * Math.cos(2 * Math.PI * chance());
const dot = (a, b) => a.reduce((s, x, i) => s + x * b[i], 0);
const flip = m => [0, 1, 2].map(i => m.map(r => r[i]));
const times = (a, b) => a.map(r => flip(b).map(c => dot(r, c)));
const about = (n, angle) => { const c = Math.cos(angle), s = Math.sin(angle), [x, y, z] = n, t = 1 - c;
  return [[t * x * x + c, t * x * y - s * z, t * x * z + s * y], [t * x * y + s * z, t * y * y + c, t * y * z - s * x], [t * x * z - s * y, t * y * z + s * x, t * z * z + c]]; };

// The camera at `angle` (degrees) of right ascension. `up`, `right`: what the axis has to do, in minutes. `beside`: how far, in degrees, the
// camera looks from the axis. Gives how it turns the sky into what it sees.
function camera({ up, right, angle, when, beside = [2, -1], roll = 40 }) {
  const sits = times(about([0, 0, 1], roll * RAD), times(about([1, 0, 0], beside[0] * RAD), about([0, 1, 0], beside[1] * RAD)));  // on the axis
  const x = -Math.sin(up / 60 * RAD), y = -Math.sin(right / 60 * RAD), far = Math.hypot(x, y);
  const knobs = far ? about([-y / far, x / far, 0], Math.asin(far)) : about([0, 0, 1], 0);
  return flip(times(flip(earth(when, EAST)), times(knobs, times(about([0, 0, 1], angle * RAD), sits))));
}

const FOCAL = 6750;
// What it sees: [x, y, magnitude]. `faint`: stars that are not in the catalogue.
function points(look, { noise = 0.3, faint = 40, focal = FOCAL, mirrored = 1, hidden = 0, when = WHEN } = {}) {
  const list = sky(when).map((v, i) => [...spot(look.map(r => dot(r, v)), { focal, mirrored }, SIZE), STARS[i][2], look.map(r => dot(r, v))[2]])
    .filter(([x, y, , z]) => z > 0.9 && x > 5 && x < 1275 && y > 5 && y < 955 && chance() >= hidden)
    .map(([x, y, m]) => [x + noise * around(), y + noise * around(), m + 0.3 * around()]);
  for (let i = 0; i < faint; i++) list.push([5 + 1270 * chance(), 5 + 950 * chance(), 6.6 + 1.4 * Math.sqrt(chance())]);
  return list.sort((a, b) => a[2] - b[2]).slice(0, 30);
}

function evening(what, how = {}) {
  const answers = [0, 35, -35].map((angle, i) => {
    const when = WHEN + i * 25000, look = camera({ ...what, angle, when });
    const answer = recognise(points(look, { ...how, when }), { ...SIZE, lens: 6667 }, sky(when));
    return answer && { ...answer, ground: earth(when, EAST) };
  });
  if (answers.includes(null)) return null;
  const { at, apart } = axis(answers);
  return { answers, at, apart, ...wrong(at, answers[2]) };
}

test('the axis comes back, wherever it is and however the camera sits on it', () => {
  for (const [up, right, beside, roll, mirrored] of [[12, 5, [2, -1], 40, 1], [-90, 45, [0.5, 0.2], 200, -1], [3, -2, [3, 2], 310, 1], [0, 0, [1, 1], 90, -1], [150, -150, [1, -2], 0, 1]]) {
    const found = evening({ up, right, beside, roll }, { mirrored });
    assert.ok(found, `recognised ${up} ${right}`);
    assert.ok(Math.hypot(found.up - up, found.right - right) < 10 / 60, `${up} ${right}: ${found.up} ${found.right}`);
    assert.ok(Math.abs(found.apart - 70) < 0.3, `turned ${found.apart}`);
    for (const a of found.answers) { assert.equal(a.mirrored, mirrored); assert.ok(Math.abs(a.focal / FOCAL - 1) < 1e-3); }
  }
});

test('stars that are not in the catalogue, and thin clouds', () => {
  const found = evening({ up: 20, right: -8 }, { faint: 80, hidden: 0.3, noise: 0.5 });
  assert.ok(found && Math.hypot(found.up - 20, found.right + 8) < 15 / 60, JSON.stringify([found?.up, found?.right]));
});

test('then one picture is enough, also after the knobs have moved the axis', () => {
  const { at, answers } = evening({ up: 12, right: 5 }), when = WHEN + 120000;
  const look = camera({ up: 1, right: -0.5, angle: -35, when });
  const answer = recognise(points(look, { when }), { ...SIZE, lens: 6667, known: answers[0] }, sky(when));
  const { up, right } = wrong(at, { ...answer, ground: earth(when, EAST) });
  assert.ok(Math.hypot(up - 1, right + 0.5) < 10 / 60, `${up} ${right}`);
  const [x, y] = spot(pole(answer), answer, SIZE);
  assert.ok(x > 0 && x < 1280 && y > 0 && y < 960);
});

test('points that are not these stars are never taken for them', () => {
  for (let n = 0; n < 5; n++) {
    const list = Array.from({ length: 30 }, () => [1280 * chance(), 960 * chance()]);
    assert.equal(recognise(list, { ...SIZE, lens: 6667 }, sky(WHEN)), null);
  }
  assert.equal(recognise([], { ...SIZE, lens: 6667 }, sky(WHEN)), null);
});

test('the pole of today is where the almanac has Polaris', () => {
  const [x, y, z] = sky(Date.UTC(2026, 11, 28))[0];
  const dec = Math.asin(z) / RAD, ra = (Math.atan2(y, x) / RAD + 360) % 360 / 15;
  assert.ok(Math.abs(dec - 89.375) < 0.01, `dec ${dec}`);
  assert.ok(Math.abs(ra - 3.1) < 0.1, `ra ${ra}`);
});

test('from a picture made of points of light, not from numbers', () => {
  const when = WHEN, look = camera({ up: 12, right: 5, angle: 0, when }), data = new Uint8Array(1280 * 960);
  for (let i = 0; i < data.length; i++) data[i] = Math.max(0, 20 + 3 * around());
  for (const [x, y, m] of points(look, { noise: 0, when })) {
    const light = 200 * 10 ** (-0.4 * (m - 5));
    for (let j = -4; j <= 4; j++) for (let i = -4; i <= 4; i++) {
      const a = Math.round(x) + i, b = Math.round(y) + j;
      if (a >= 0 && a < 1280 && b >= 0 && b < 960) data[b * 1280 + a] = Math.min(255, data[b * 1280 + a] + light * Math.exp(-((a - x) ** 2 + (b - y) ** 2) / 2));
    }
  }
  const answer = recognise(find({ data, ...SIZE }), { ...SIZE, lens: 6667 }, sky(when));
  assert.ok(answer?.found >= 10, JSON.stringify(answer));
});
