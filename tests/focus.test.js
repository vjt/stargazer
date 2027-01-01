// The focus of the guide camera: pictures of 8 bits with the sky, the noise and the hot points that were measured with the true one (docs/findings.md).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { clean, level, raw, shown, star } from '../app/focus.js';

const WIDTH = 1280, HEIGHT = 960;
function dice(seed) { return () => { seed = seed + 0x6d2b79f5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }

// `stars`: [x, y, light, wide], round ones under 6 points, above them discs. `sky`: the light behind, at each place.
function picture(seed, stars = [], { sky = () => 15.955, noise = 0.7, hot = 1500, times = 1, Numbers = Uint8ClampedArray } = {}) {
  const any = dice(seed), light = new Float32Array(WIDTH * HEIGHT), data = new Numbers(WIDTH * HEIGHT);
  for (const [cx, cy, all, wide] of stars) {
    const far = wide < 6 ? 3 * wide : wide / 2;
    for (let y = Math.max(0, Math.floor(cy - far)); y < Math.min(HEIGHT, cy + far); y++) for (let x = Math.max(0, Math.floor(cx - far)); x < Math.min(WIDTH, cx + far); x++) {
      const d = Math.hypot(x - cx, y - cy);
      light[y * WIDTH + x] += wide < 6 ? all * 0.8825 / wide ** 2 * Math.exp(-2.7726 * d * d / wide ** 2) : d < far ? all / (0.7854 * wide ** 2) : 0;
    }
  }
  for (let i = 0; i < hot; i++) light[Math.floor(any() * light.length)] += 2 * any() ** -0.8;
  for (let i = 0; i < data.length; i++) data[i] = Math.min(65535, times * (sky(i % WIDTH, Math.floor(i / WIDTH)) + light[i] + noise * Math.sqrt(-2 * Math.log(1 - any())) * Math.cos(6.2832 * any())));
  return { data, width: WIDTH, height: HEIGHT };
}
const look = p => { const clear = clean(p), noise = level(clear); return [star(clear, noise), clear, noise]; };
const finds = p => look(p)[0];

test('a sky without stars has none: not in its hot points, not where it is brighter', () => {
  for (let seed = 1; seed < 5; seed++) assert.equal(finds(picture(seed)), null);
  assert.equal(finds(picture(5, [], { sky: (x, y) => 60 + x / 64 - 6 * Math.hypot(x - 640, y - 480) / 800, noise: 1.6 })), null, 'the Moon on one side, and darker corners');
  assert.equal(finds(picture(6, [], { sky: () => 2000, noise: 30, Numbers: Uint16Array })), null, '16 bits');
});

test('up to three hot points in a heap are no star, also at the edge', () => {
  const p = picture(7, [], { hot: 0 });
  for (const [x, y] of [[0, 300], [1278, 500], [400, 0], [700, 958], [200, 200], [901, 702]]) for (const n of [0, 1, WIDTH]) p.data[y * WIDTH + x + n] = 200;
  assert.equal(finds(p), null);
});

test('a star is found from a faint disc to a sharp point, and its width follows the focus', () => {
  let last = Infinity;
  for (const [n, wide] of [300, 180, 90, 40, 20, 10, 5, 2.5].entries()) {
    const s = finds(picture(10 + n, [[700.3, 420.6, 30000, wide]]));
    assert.ok(s && Math.hypot(s.x - 700.3, s.y - 420.6) < 2, `${wide}: ${JSON.stringify(s)}`);
    assert.ok(s.wide < last, `${wide}: ${s.wide} after ${last}`);
    if (wide > 5) assert.ok(Math.abs(s.wide / wide - 2 / 3) < 0.05, `a disc ${wide} wide has half of its light within two thirds of it: ${s.wide}`);
    last = s.wide;
  }
  const faint = finds(picture(20, [[700.3, 420.6, 60, 2.5]]));
  assert.ok(faint && Math.hypot(faint.x - 700.3, faint.y - 420.6) < 2, 'its highest point is 8 above a sky of 16');
  const deep = finds(picture(21, [[300, 700, 60000, 12]], { sky: () => 500, noise: 20, Numbers: Uint16Array }));
  assert.ok(deep && Math.hypot(deep.x - 300, deep.y - 700) < 2, '16 bits');
});

test('the number stands still while nobody turns', () => {
  const all = Array.from({ length: 6 }, (_, n) => finds(picture(30 + n, [[700 + n / 3, 420.6, 900, 3]])).wide);
  assert.ok(Math.max(...all) - Math.min(...all) < 0.4, all.join(' '));
});

test('to be looked at: the star stands out, the noise does not', () => {
  const [found, clear, noise] = look(picture(40, [[400, 300, 40000, 180]])), { all, near } = shown(clear, noise, found);
  const by = WIDTH / all.width, at = (x, y) => all.data[Math.floor(y / by) * all.width + Math.floor(x / by)];
  assert.ok(at(400, 300) > 200 && at(1100, 800) < 60, `${at(400, 300)} ${at(1100, 800)}`);
  assert.ok(near.width <= 128 && near.data[near.data.length / 2 + near.width / 2] > 150);
  const [edge, sky, grain] = look(picture(41, [[3, 3, 900, 4]]));
  assert.equal(shown(sky, grain, edge).near.width, 32, 'a star in the corner');
  const [none, dark, still] = look(picture(42));
  assert.equal(shown(dark, still, none).near, undefined);
});

test('the raw pictures of INDIGO', () => {
  const file = (kind, ...dots) => { const numbers = kind === 'RAW2' || kind === 'RAW6' ? Uint16Array : Uint8Array, b = new ArrayBuffer(12 + dots.length * numbers.BYTES_PER_ELEMENT); new Uint32Array(b, 0, 3).set([0, 2, 1]); new Uint8Array(b).set([...kind].map(c => c.charCodeAt())); new numbers(b, 12).set(dots); return b; };
  assert.deepEqual([...raw(file('RAW1', 7, 250)).data], [7, 250]);
  assert.deepEqual([...raw(file('RAW2', 7, 60000)).data], [7, 60000]);
  assert.deepEqual([...raw(file('RAW3', 1, 2, 3, 4, 5, 6)).data], [2, 5]);
  assert.deepEqual([...raw(file('RAW6', 1, 2, 3, 4, 500, 6)).data], [2, 500]);
  assert.equal(raw(file('\xff\xd8\xff\xe0', 1, 2)), null, 'a JPEG');
});
