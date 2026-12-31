// What the tube must not touch: the axes from home, the marks, the way there.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { axes, crosses, goal, lasts, touches, turning } from '../app/reach.js';

const near = (a, b, what) => assert.ok(Math.abs(a - b) < 0.02, `${what}: ${a}, expected ${b}`);
// two marks of a real evening: the tripod in the one, the camera and a leg in the other
const MARKS = [{ ra: -89.5, dec: 30 }, { ra: 88.7, dec: -39.7 }];

test('the axes are what the mount said while it was led by hand', () => {
  // docs/findings.md: 31 December 2026, an M-Uno, position and sidereal time as INDIGO told them
  const at = axes({ ra: 5.48, dec: 88.147778 }, true, 6.4314);
  near(at.ra, -75.73, 'right ascension'); near(at.dec, 1.852, 'declination');
  const over = axes({ ra: 14.623611, dec: 89.599444 }, false, 7.3581);
  near(over.ra, -18.98, 'past the pole'); near(over.dec, -0.4, 'past the pole, declination');
  assert.equal(axes({ ra: 12.4, dec: 90 }, false, 6.4).ra, null);
});

test('a goto ends with the tube on the other side of the pier than the target', () => {
  near(goal({ ra: 4, dec: 20 }, 6).ra, -60, 'two hours past the south'); near(goal({ ra: 4, dec: 20 }, 6).dec, 70, 'its declination');
  near(goal({ ra: 8, dec: 20 }, 6).ra, 60, 'two hours before the south'); near(goal({ ra: 8, dec: 20 }, 6).dec, -70, 'its declination');
  near(goal({ ra: 23, dec: 0 }, 1).ra, -60, 'over midnight');
});

test('it stops in front of a mark, and only on that side', () => {
  assert.equal(touches({ ra: -87, dec: 30 }, MARKS, 2), null);
  const no = touches({ ra: -88, dec: 30 }, MARKS, 2);
  assert.equal(no.why, 'touches'); near(no.limit, -87.5, 'where it must stop');
  assert.equal(touches({ ra: -120, dec: 30 }, MARKS.slice(1), 2), null);
  assert.equal(touches({ ra: 120, dec: 30 }, [], 2), null);
});

test('between two marks the limit goes from one to the other, and beyond the last it stays', () => {
  const marks = [{ ra: 80, dec: 60 }, { ra: 60, dec: 20 }, { ra: 90, dec: 90 }], free = (ra, dec) => !touches({ ra, dec }, marks, 0);
  assert.ok(free(69.9, 40) && !free(70.1, 40)); assert.ok(free(84.9, 75) && !free(85.1, 75));
  assert.ok(free(59.9, -50) && !free(60.1, -50)); assert.ok(free(89.9, 120) && !free(90.1, 120)); assert.ok(free(79.9, 60) && !free(80.1, 60));
});

test('whoever is past the limit may leave, and go no deeper', () => {
  const at = { ra: -89, dec: 30 };
  assert.equal(turning(at, [1, 0], MARKS, 2, 0.5), null);
  assert.equal(turning(at, [-1, 0], MARKS, 2, 0.5).why, 'touches');
  assert.equal(turning(at, [0, 1], MARKS, 2, 0.5), null);
  assert.equal(turning({ ra: -85, dec: 30 }, [-1, 0], MARKS, 2, 2), null);
  assert.equal(turning({ ra: -85, dec: 30 }, [-1, 0], MARKS, 2, 3).why, 'touches');  // a fast one needs more room to stand
});

test('north leads both sides to the pole', () => {
  const marks = [{ ra: 60, dec: -10 }, { ra: 80, dec: -40 }];
  assert.equal(turning({ ra: 75, dec: -40 }, [0, 1], marks, 0, 10).why, 'touches');
  assert.equal(turning({ ra: 75, dec: -40 }, [0, -1], marks, 0, 10), null);
});

test('on the pole the right ascension waits, and the declination does not', () => {
  const at = { ra: null, dec: 0 };
  assert.equal(turning(at, [1, 0], MARKS, 2, 1).why, 'pole'); assert.equal(turning(at, [0, -1], MARKS, 2, 1), null); assert.equal(turning(at, [1, 0], [], 2, 1), null);
});

test('the way counts, not only its end', () => {
  const marks = [{ ra: 80, dec: -70 }, { ra: 40, dec: -40 }, { ra: 80, dec: -10 }];
  assert.equal(touches({ ra: 70, dec: -10 }, marks, 0), null);
  assert.equal(crosses({ ra: 70, dec: -70 }, { ra: 70, dec: -10 }, marks, 0).why, 'touches');
  assert.equal(crosses({ ra: 0, dec: -10 }, { ra: 70, dec: -10 }, marks, 0), null);
  assert.equal(crosses({ ra: null, dec: 0 }, { ra: 30, dec: -70 }, marks, 0), null);
});

test('the sky leads it to the mark in the west of home', () => {
  near(lasts({ ra: 56.7, dec: -39.7 }, MARKS, 2), 30 / 15.041, 'hours'); assert.ok(lasts({ ra: 87, dec: -39.7 }, MARKS, 2) < 0);
  near(lasts({ ra: -80, dec: 30 }, MARKS, 2), 166.7 / 15.041, 'from the other side of home');
  assert.equal(lasts({ ra: 10, dec: 30 }, MARKS.slice(0, 1), 2), null);
});
