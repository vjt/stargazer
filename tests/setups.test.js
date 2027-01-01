// What looks at the sky, by the file of the equipment and by the camera that is connected.
import assert from 'node:assert/strict';
import test from 'node:test';
import { setups } from '../app/setups.js';

const GEAR = {
  tubes: [{ id: 1, name: 'T', aperture: 160, focal: 1140 }], lenses: [], eyepieces: [{ id: 2, name: 'E', focal: 31, field: 82 }],
  cameras: [{ id: 3, name: 'A', width: 6000, height: 4000, pixel: 4 }, { id: 4, name: 'B', width: 1000, height: 1000, pixel: 3 }],
  setups: [{ id: 5, tube: 1, camera: 3 }, { id: 6, tube: 1, eyepiece: 2 }],
};
// `there`: the name of the camera that is connected, which has the numbers of A.
function kit(gear, there, indigo = { live: true }) {
  const info = { WIDTH: 6000, HEIGHT: 4000, PIXEL_SIZE: 4 };
  indigo.mirror = { value: (_, field) => info[field] };
  return setups({ indigo, saved: { gear: { ...GEAR, ...gear } }, save() {}, draw() {} }, { used: () => indigo.live && there, focal: () => indigo.live ? 1140 : 0 });
}
function sees(gear, there) {
  const { camera, away, title } = kit(gear, there).now();
  return [title, camera, away];
}

test('a setup whose camera is not connected counts until it is', () => {
  for (const byEye of [false, true]) {
    assert.deepEqual(sees({ eye: 5, byEye }, null), ['T + A', true, 'A']);
    assert.deepEqual(sees({ eye: 5, byEye }, 'A'), ['A', true, undefined], 'it is there now');
  }
  assert.deepEqual(sees({ eye: 5, byEye: true }, 'B'), ['T + A', true, 'A'], 'chosen while another one was connected');
  assert.deepEqual(sees({ eye: 5, byEye: false }, 'B'), ['B', true, undefined], 'another one that came later, or that he has taken');
});

test('with an eyepiece as before', () => {
  assert.deepEqual(sees({ eye: 6 }, null), ['T + E', false, undefined]);
  assert.deepEqual(sees({ eye: 6 }, 'A'), ['A', true, undefined]);
  assert.deepEqual(sees({ eye: 6, byEye: true }, 'A'), ['T + E', false, undefined]);
  assert.deepEqual(sees({}, null), ['', false, undefined]);
});

test('a line that is cut for a moment does not take the camera away', () => {
  const indigo = { live: true }, it = kit({ eye: 5 }, 'A', indigo), before = it.now();
  indigo.live = false;
  assert.deepEqual(it.now(), before);
  assert.ok(before.width > 0);
});
