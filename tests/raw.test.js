// The raw file, on files made here: nothing in them but what app/raw.js reads. On true ones it was compared with exiftool: docs/findings.md.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { light, lit, read, slope } from '../app/raw.js';

const WIDTH = 180, HEIGHT = 120;
let seed = 1;
const chance = () => (seed = seed * 16807 % 2147483647) / 2147483647, grain = size => (chance() + chance() + chance() - 1.5) * size;

// A file, and how much of it was asked for.
const file = view => { const bytes = async (at, n) => { bytes.most = Math.max(bytes.most, at + n); return new DataView(view.buffer, at, n); }; bytes.most = 0; return bytes; };

function canon({ camera = 'Canon EOS 6D', iso = 1600, seconds = [120, 1], celsius = 21, point = () => 0 } = {}) {
  const view = new DataView(new ArrayBuffer(1000 + WIDTH * HEIGHT * 6 + 5000)), letters = (at, s) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  const directory = (at, next, ...tags) => {
    view.setUint16(at, tags.length, true);
    tags.forEach(([tag, type, count, value], i) => { const t = at + 2 + 12 * i; view.setUint16(t, tag, true); view.setUint16(t + 2, type, true); view.setUint32(t + 4, count, true); type === 3 && count === 1 ? view.setUint16(t + 8, value, true) : view.setUint32(t + 8, value, true); });
    view.setUint32(at + 2 + 12 * tags.length, next, true);
  };
  letters(0, 'II*');
  view.setUint32(4, 16, true);
  directory(16, 200, [0x110, 2, camera.length + 1, 400], [0x8769, 4, 1, 100]);
  directory(100, 0, [0x829a, 5, 1, 440], [0x8827, 3, 1, iso], [0x927c, 7, 99, 150]);
  directory(150, 0, [4, 3, 34, 460]);
  directory(200, 220);
  directory(220, 0, [0x100, 3, 1, WIDTH], [0x101, 3, 1, HEIGHT], [0x111, 4, 1, 1000]);
  letters(400, camera);
  view.setUint32(440, seconds[0], true);
  view.setUint32(444, seconds[1], true);
  view.setUint16(460 + 24, celsius + 128, true);
  for (let i = 0; i < WIDTH * HEIGHT; i++) for (let c = 0; c < 3; c++) view.setUint16(1000 + 6 * i + 2 * c, c === 1 ? 2048 + point(i % WIDTH / WIDTH - 0.5, Math.floor(i / WIDTH) / HEIGHT - 0.5) : 9999, true);
  return file(view);
}

function fits(point, more = '') {
  const says = ['SIMPLE  =                    T', 'BITPIX  =                   16 / number of bits', 'NAXIS   =                    2', `NAXIS1  = ${WIDTH}`, `NAXIS2  = ${HEIGHT}`, 'BZERO   =                32768 / offset',
    'EXPTIME =                 2.50 / exposure time [s]', 'CCD-TEMP=                -9.80 / CCD temperature [C]', 'GAIN    =               100.00 / Sensor gain', "INSTRUME= 'Some Camera / 2'    / instrument name", ...Array(more ? 40 : 0).fill('COMMENT = nothing'), 'END'];
  const head = 2880 * Math.ceil(says.length / 36), view = new DataView(new ArrayBuffer(head + WIDTH * HEIGHT * 2));
  [...says.map(s => s.padEnd(80)).join('').padEnd(head)].forEach((c, i) => view.setUint8(i, c.charCodeAt(0)));
  for (let i = 0; i < WIDTH * HEIGHT; i++) view.setInt16(head + 2 * i, point(i % WIDTH / WIDTH - 0.5, Math.floor(i / WIDTH) / HEIGHT - 0.5) - 32768);
  return file(view);
}

const shade = (x, y) => 1 - 1.2 * (x * x + y * y);  // what a telescope does to its corners

test('a CR2 says what it is, and nothing behind what is needed is asked for', async () => {
  const bytes = canon({ point: () => 5790 });
  assert.deepEqual(await read(bytes), { camera: 'Canon EOS 6D', iso: 1600, seconds: 120, celsius: 21 });
  assert.ok(bytes.most <= 1000);
  assert.ok(Math.abs((await light(bytes)).level - 0.5) < 0.001);
  assert.equal(bytes.most, 1000 + WIDTH * HEIGHT * 6);
  assert.equal((await read(canon({ seconds: [1, 200], celsius: -3 }))).seconds, 0.005);
  assert.equal((await read(canon({ celsius: -3 }))).celsius, -3);
});

test('a FITS too, also when its words fill more than one block', async () => {
  for (const more of ['', 'more']) {
    const bytes = fits(() => 32767, more);
    assert.deepEqual(await read(bytes), { camera: 'Some Camera / 2', iso: 100, seconds: 2.5, celsius: -10 });
    assert.ok(Math.abs((await light(bytes)).level - 0.5) < 0.001);
  }
});

test('what is no raw file gives nothing', async () => assert.ok(!await read(file(new DataView(new Uint8Array([0xff, 0xd8, 0xff, 0xe0]).buffer)))));

test('the cap: a light that came through the telescope is brighter in the middle, a warm sensor at its edges, and grain is neither', async () => {
  for (const make of [point => canon({ point }), fits]) {
    assert.equal(lit(await light(make((x, y) => 200 * shade(x, y) + grain(40) + 60))), true);
    assert.equal(lit(await light(make((x, y) => 200 + 300 * Math.max(0, x + y - 0.5) + grain(40)))), false);
    for (let n = 0; n < 40; n++) assert.equal(lit(await light(make(() => 200 + grain(60)))), false);
  }
});

test('the light of a flat: what the telescope takes away on all sides alike is not uneven, a side is', async () => {
  assert.ok(slope(await light(canon({ point: (x, y) => 6000 * shade(x, y) }))) < 0.01);
  for (const [dx, dy] of [[0.3, 0], [0, -0.3], [0.18, 0.24]]) {
    const found = slope(await light(canon({ point: (x, y) => 6000 * shade(x, y) * (1 + dx * x + dy * y) })));
    assert.ok(Math.abs(found - 0.3) < 0.03, String(found));
  }
});
