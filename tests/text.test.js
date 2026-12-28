import { test } from 'node:test';
import assert from 'node:assert/strict';
import { text } from '../app/text.js';

test('coordinates, as an atlas writes them', () => {
  assert.equal(text.coords({ ra: 10.92416667, dec: 81.6925 }), 'AR 10h 55m 27s, dec +81° 41′ 33″');
  assert.equal(text.coords({ ra: 10.92416667, dec: 81.6925 }, true), '10h 55m, +81° 42′');
  assert.equal(text.coords({ ra: 5.5881, dec: -5.3911 }), 'AR 05h 35m 17s, dec −05° 23′ 28″');
  assert.equal(text.coords({ ra: 0, dec: -0.0042 }), 'AR 00h 00m 00s, dec −00° 00′ 15″');
});

test('a minute that is full goes to the next one, and 24 hours are none', () => {
  assert.equal(text.coords({ ra: 23.99999, dec: 9.99999 }), 'AR 00h 00m 00s, dec +10° 00′ 00″');
  assert.equal(text.coords({ ra: 23.995, dec: 89.995 }, true), '00h 00m, +90° 00′');
});
