// A camera under a made sky: what the solver says must be where it looks. The sky is cut into tiles like the true one.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { deflateSync } from 'node:zlib';
import { catalogue, middle, places, solve, tile } from '../app/solve.js';
import { spots } from '../app/spots.js';

const { PI, hypot } = Math, RAD = PI / 180;
let seed = 1;
const chance = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
const around = () => Math.sqrt(-2 * Math.log(chance())) * Math.cos(2 * PI * chance());
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], unit = a => a.map(x => x / hypot(...a));
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const apart = (a, b) => 2 * Math.asin(hypot(...a.map((x, i) => x - b[i])) / 2);

// Tiles as docker/stars/recipe.py makes them: the brightest `room` stars stay, the others go to the children.
const DEEP = 11;
function pack(stars, children) {
  const names = ['gaia', 'vmag', 'ra\0\0', 'de\0\0'], wide = 20, raw = Buffer.alloc(wide * stars.length);
  stars.forEach(({ ra, dec, mag }, n) => [[8, mag], [12, ra], [16, dec]].forEach(([at, x]) => { const four = Buffer.alloc(4); four.writeFloatLE(x); for (let k = 0; k < 4; k++) raw[(at + k) * stars.length + n] = four[k]; }));
  const int = (...all) => { const b = Buffer.alloc(4 * all.length); all.forEach((x, i) => b.writeInt32LE(x, 4 * i)); return b; };
  const columns = names.map((name, i) => Buffer.concat([Buffer.from(name), Buffer.from('f\0\0\0'), int(0, i && 4 + 4 * i, i ? 4 : 8)])), packed = deflateSync(raw);
  const chunk = (kind, data) => Buffer.concat([Buffer.from(kind), int(data.length), data, int(0)]);
  return new Uint8Array(Buffer.concat([Buffer.from('EPHE'), int(2), chunk('JSON', Buffer.from(JSON.stringify({ children_mask: children }))),
    chunk('STAR', Buffer.concat([int(3, 4, 0, 1, wide, names.length, stars.length), ...columns, int(raw.length, packed.length), packed]))]));
}
function sky(many, room) {
  const stars = Array.from({ length: many }, () => { const pix = Math.floor(chance() * 12 * 4 ** DEEP), v = middle(DEEP, pix); return { pix, v, ra: Math.atan2(v[1], v[0]), dec: Math.asin(v[2]), mag: 12 + 2 * Math.log10(chance()) }; }).sort((a, b) => a.mag - b.mag);
  const files = new Map();
  const cut = (order, pix, all) => {
    const parts = [0, 1, 2, 3].map(n => all.slice(room).filter(s => Math.floor(s.pix / 4 ** (DEEP - order - 1)) === 4 * pix + n));
    files.set(`Norder${order}/Dir${Math.floor(pix / 10000) * 10000}/Npix${pix}.eph`, pack(all.slice(0, room), parts.reduce((mask, p, n) => mask | (p.length ? 1 << n : 0), 0)));
    parts.forEach((p, n) => p.length && cut(order + 1, 4 * pix + n, p));
  };
  for (let pix = 0; pix < 12; pix++) cut(0, pix, stars.filter(s => Math.floor(s.pix / 4 ** DEEP) === pix));
  let asked = 0;
  return { stars, files, asked: () => asked, around: catalogue([''], async (set, path) => { asked++; return files.get(path) || null; }) };
}
const made = sky(60000, 300);  // 1.5 in a square degree

const SIZE = { width: 1500, height: 1000 }, LENS = 20000;  // 4.3 by 2.9 degrees: some 18 stars
function camera(at, turn, mirrored = 1) {
  const east = unit([-at[1], at[0], 0]), north = cross(at, east), right = [0, 1, 2].map(i => -Math.cos(turn) * east[i] + Math.sin(turn) * north[i]), down = cross(at, right);
  return v => dot(at, v) > 0.9 ? [SIZE.width / 2 + mirrored * LENS * dot(right, v) / dot(at, v), SIZE.height / 2 + LENS * dot(down, v) / dot(at, v)] : [-1, -1];
}
function points(sees, { noise = 0.5, hidden = 0.2, false: wrong = 8 } = {}) {
  const list = made.stars.map(s => [...sees(s.v), s.mag]).filter(([x, y]) => x > 0 && y > 0 && x < SIZE.width && y < SIZE.height && chance() >= hidden).map(([x, y, m]) => [x + noise * around(), y + noise * around(), m + 0.3 * around()]);
  for (let n = 0; n < wrong; n++) list.push([SIZE.width * chance(), SIZE.height * chance(), 8 + 4 * chance()]);
  return list.sort((a, b) => a[2] - b[2]).slice(0, 40);
}
const beside = (at, degrees) => { const side = unit([-at[1], at[0], 0]); return at.map((x, i) => x * Math.cos(degrees * RAD) + side[i] * Math.sin(degrees * RAD)); };

test('the middle of a tile', () => {
  const near = (got, [z, angle]) => assert.ok(apart(got, [Math.sqrt(1 - z * z) * Math.cos(angle * RAD), Math.sqrt(1 - z * z) * Math.sin(angle * RAD), z]) < 1e-7, String(got));
  near(middle(0, 0), [2 / 3, 45]); near(middle(0, 4), [0, 0]); near(middle(0, 7), [0, 270]); near(middle(0, 8), [-2 / 3, 45]);
  near(middle(1, 3), [11 / 12, 45]); near(middle(1, 0), [1 / 3, 45]); near(middle(1, 1), [2 / 3, 67.5]); near(middle(1, 2), [2 / 3, 22.5]); near(middle(1, 32), [-11 / 12, 45]);
  for (let order = 0; order < 4; order++) for (let pix = 0; pix < 12 * 4 ** order; pix++) for (let n = 0; n < 4 ** (6 - order); n += 7) {
    assert.ok(apart(middle(order, pix), middle(6, pix * 4 ** (6 - order) + n)) < 1.07 / 2 ** order);
  }
});

test('the brightest stars around a place, and no more files than that takes', async () => {
  for (const at of [[0, 0, 1], unit([1, 0.2, 0.1]), unit([-1, 0.5, -3])]) {
    const before = made.asked(), got = await made.around(at, 0.1, 40), true_ = made.stars.filter(s => apart(s.v, at) < 0.1).slice(0, 40);
    assert.equal(got.length, 40);
    got.forEach((s, n) => assert.ok(apart(s.slice(0, 3), true_[n].v) < 1e-6 && Math.abs(s[3] - true_[n].mag) < 1e-5));
    assert.ok(made.asked() - before < 30, `${made.asked() - before} files of ${made.files.size}`);
  }
});

test('the places to look at leave no gap', () => {
  const at = unit([0.3, -0.5, 0.8]), all = [...places(at, 0.02, 0.1)];
  for (let n = 0; n < 2000; n++) {
    const v = unit(at.map(x => x + 0.06 * (2 * chance() - 1)));
    if (apart(v, at) < 0.1) assert.ok(all.some(p => apart(p, v) < 0.016));
  }
});

test('a picture says where it looks, how it is turned, and how long the lens is', async () => {
  for (let n = 0; n < 12; n++) {
    const at = unit([around(), around(), around()]), turn = 2 * PI * chance(), mirrored = n % 3 ? 1 : -1, sees = camera(at, turn, mirrored);
    const how = { ...SIZE, lens: LENS * (n % 2 ? 1.03 : 0.97) }, seen = points(sees), look = thorough => solve(seen, { ...how, thorough }, beside(at, 3), 6 * RAD, made.around);
    const got = await look(false) || await look(true);
    assert.ok(got, `nothing at ${at}`);
    assert.ok(apart(got.look[2], at) * LENS < 0.6, `${apart(got.look[2], at) * LENS} points beside`);
    assert.ok(Math.abs(got.focal / LENS - 1) < 0.001 && got.mirrored === mirrored && got.found >= 7);
    const north = cross(at, unit([-at[1], at[0], 0])), [x, y] = sees(unit(at.map((v, i) => v + 0.01 * north[i])));
    assert.ok(Math.abs(Math.sin(got.turn - Math.atan2(mirrored * (x - SIZE.width / 2), SIZE.height / 2 - y))) < 0.002, `${got.turn}`);
  }
});

test('what is no picture of this sky is not taken for one', async () => {
  for (let n = 0; n < 5; n++) {
    const list = Array.from({ length: 40 }, () => [SIZE.width * chance(), SIZE.height * chance()]);
    const place = unit([around(), around(), around()]);
    for (const thorough of [false, true]) assert.equal(await solve(list, { ...SIZE, lens: LENS, thorough }, place, 4 * RAD, made.around), null);
  }
});

test('nor what shares some stars with it: that happens by chance, and with a wrong lens', async () => {
  for (let n = 0; n < 4; n++) {
    const at = unit([around(), around(), around()]), stars = points(camera(at, n), { false: 0, hidden: 0 }).slice(0, 10);
    const list = [...stars, ...Array.from({ length: 30 }, () => [SIZE.width * chance(), SIZE.height * chance()])];
    assert.equal(await solve(list, { ...SIZE, lens: LENS }, at, 0, made.around), null);
    assert.ok(await solve(stars, { ...SIZE, lens: LENS }, at, 0, made.around), 'ten stars, and nothing else: that is the sky');
  }
});

test('the brightest spots first, also those that are burnt white, and no dead point', () => {
  const width = 400, height = 300, data = new Uint8Array(width * height), true_ = [];
  for (let n = 0; n < data.length; n++) data[n] = 30 + 20 * (n % width) / width + 2 * around();
  for (const [x, y, light] of [[100.3, 80.6, 4000], [250, 200, 900], [301.5, 50.2, 400], [60, 250, 200]]) {
    true_.push([x, y]);
    for (let j = -12; j <= 12; j++) for (let i = -12; i <= 12; i++) { const at = (Math.round(y) + j) * width + Math.round(x) + i; data[at] = Math.min(255, data[at] + light * Math.exp(-((Math.round(x) + i - x) ** 2 + (Math.round(y) + j - y) ** 2) / 4.5)); }
  }
  data[150 * width + 150] = 255;
  const found = spots({ data, width, height }, 4);
  assert.equal(found.length, 4);
  found.forEach(([x, y], n) => assert.ok(hypot(x - true_[n][0], y - true_[n][1]) < 0.3, `${x} ${y}`));
});
