// What a picture of a moment ago says of where the telescope looks now.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { behind } from '../app/pictures.js';

const at = (ra, dec, minutes = 0) => ({ ra, dec, when: minutes * 60000 }), HOUR = 1.0027;
const near = (got, want) => assert.ok(got !== null && Math.abs(got - want) < 1e-4, `${got}, ${want}`);

test('a mount that follows the stars is where it was', () => {
  near(behind(at(3.5, 24), at(3.5, 24, 30)), 0);
  near(behind(at(3.5, 24), at(3.499, 24.01, 30)), 0);  // the guider
});

test('one that stands still has been left behind, for the whole time or for a part of it, also over the hour 24', () => {
  near(behind(at(3.5, 24), at(3.5 + HOUR / 2, 24, 30)), HOUR / 2);
  near(behind(at(23.9, 24), at(0.4014, 24, 30)), HOUR / 2);
  near(behind(at(3.5, 24), at(3.7, 24, 30)), 0.2);
  near(behind(at(18, 90), at(18 + HOUR, 90, 60)), HOUR);
});

test('one that was moved is somewhere else', () => {
  assert.equal(behind(at(3.5, 24), at(3.5, 24.2, 1)), null);
  assert.equal(behind(at(3.5, 24), at(3.4, 24, 1)), null);
  assert.equal(behind(at(3.5, 24), at(3.5 + HOUR, 24, 30)), null);  // ahead of the sky
  assert.equal(behind(at(3.5, 24), at(5.6, -5, 1)), null);
});
