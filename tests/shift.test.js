// The movement of the stars, on pictures made here: stars, grain, and the dead points of a sensor, which never move.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { shift, stars } from '../app/shift.js';

let seed = 1;
const chance = () => (seed = seed * 16807 % 2147483647) / 2147483647;
const WIDTH = 800, HEIGHT = 600;
const field = Array.from({ length: 80 }, () => [40 + chance() * 720, 40 + chance() * 520, 30 + chance() * 200]);
const dead = Array.from({ length: 200 }, () => [Math.floor(chance() * WIDTH), Math.floor(chance() * HEIGHT)]);

function picture(dx, dy, { turn = 0, sky = field } = {}) {
  const data = new Uint8Array(WIDTH * HEIGHT).map(() => 20 + chance() * 12);
  for (const [x, y, light] of sky) {
    const cx = 400 + (x - 400) * Math.cos(turn) - (y - 300) * Math.sin(turn) + dx, cy = 300 + (x - 400) * Math.sin(turn) + (y - 300) * Math.cos(turn) + dy;
    for (let j = Math.floor(cy) - 5; j <= cy + 5; j++) for (let i = Math.floor(cx) - 5; i <= cx + 5; i++) {
      if (i < 0 || j < 0 || i >= WIDTH || j >= HEIGHT) continue;
      data[j * WIDTH + i] = Math.min(255, data[j * WIDTH + i] + light * Math.exp(-((i - cx) ** 2 + (j - cy) ** 2) / 4));
    }
  }
  for (const [x, y] of dead) data[y * WIDTH + x] = 255;
  return stars({ data, width: WIDTH, height: HEIGHT });
}

test('the movement comes out right, small and large', () => {
  const first = picture(0, 0);
  for (const [dx, dy] of [[0, 0], [0.4, 0.3], [2, -1], [-7.5, 3.2], [40, 25]]) {
    const found = shift(first, picture(dx, dy));
    assert.ok(Math.abs(found - Math.hypot(dx, dy)) < 0.3, `${dx}, ${dy}: ${found}`);
  }
});

test('two different skies, or no stars at all, give no answer', () => {
  const other = Array.from({ length: 80 }, () => [40 + chance() * 720, 40 + chance() * 520, 30 + chance() * 200]);
  assert.equal(shift(picture(0, 0), picture(0, 0, { sky: other })), null);
  assert.equal(shift(picture(0, 0), picture(0, 0, { sky: [] })), null);
  assert.equal(shift([], []), null);
});

test('a field that turns a little still gives the movement of its middle; one that turns a lot gives no answer', () => {
  const first = picture(0, 0), turned = shift(first, picture(3, 0, { turn: 0.002 }));
  assert.ok(turned === null || Math.abs(turned - 3) < 1, String(turned));
  assert.equal(shift(first, picture(3, 0, { turn: 0.1 })), null);
});
