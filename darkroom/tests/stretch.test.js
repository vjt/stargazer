// The stretch that the page calculates while a slider moves, against the recipe's own (stretch.json, made by finished.py).  node --test tests/*.test.js
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { stretch, paint, sky } from '../page/stretch.js';

const made = JSON.parse(readFileSync(new URL('stretch.json', import.meta.url)));
const bytes = Buffer.from(made.codes, 'base64'), codes = new Uint16Array(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length));
const levels = new Uint32Array(65536);
for (let i = 1; i < codes.length; i += 3) levels[codes[i]]++;

for (const { black, middle, recipe } of made.looks) test(`black ${black}, middle ${middle}`, () => {
  const his = Buffer.from(recipe, 'base64'), mine = new Uint8ClampedArray(codes.length / 3 * 4), off = [0, 0, 0];
  paint(codes, mine, stretch(levels, black, middle));
  for (let i = 0; i < codes.length; i++) off[Math.min(2, Math.abs(mine[Math.floor(i / 3) * 4 + i % 3] - his[i]))]++;
  console.log(`equal ${off[0]}, one level off ${off[1]}, more ${off[2]}`);
  assert.equal(off[2], 0);
  assert.ok(off[1] < codes.length * 0.06, 'the 16 bits of a code are at most 0.12 of a level away (fits.py): that makes 6 of 100 round to the other side at most');
});

test('the sky', () => assert.ok(Math.abs(sky(levels) - 0.0105) < 0.001, `${sky(levels)}`));
