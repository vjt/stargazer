// What looks at the sky, by the file of the equipment and by the camera that is connected.
import assert from 'node:assert/strict';
import test from 'node:test';
import { setups } from '../app/setups.js';
import { text } from '../app/text.js';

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

// The page, as a list of its sections: the words in each, and its buttons.
globalThis.document = { createElement: tag => ({ tag, children: [], append(...all) { this.children.push(...all); } }) };
const words = e => typeof e === 'string' ? e : e.children.map(words).join('|'), buttons = e => e.tag === 'button' ? [e] : (e.children || []).flatMap(buttons);
function alignment({ way, count = 0, state = 'Ok', known = true, ...mount }) {
  const orders = [], it = { MOUNT_X_MOUNT_ALIGNMENT: way && { ONE: { value: way === 'ONE' }, MANY: { value: way === 'MANY' } }, MOUNT_X_MOUNT_ALIGNMENT_STARS: way && { COUNT: { value: count, max: 24 } } };
  const mirror = { value() {}, items: name => it[name] || {}, state: () => state };
  const { what, build } = setups({ indigo: { live: true, mirror, change: (...o) => orders.push(o) }, mount: () => ({ known, ...mount }), refused: no => text.refused[no.why](no), saved: { gear: GEAR }, save() {}, draw() {} }, { used() {}, focal: () => 0 }).pages.gear;
  const part = build().children.find(s => words(s).startsWith('Allineamento'));
  return { orders, what: JSON.stringify(what()), words: part && words(part), buttons: part && buttons(part) };
}

test('the way to align is there when the mount offers it, and says what the mount says', () => {
  assert.equal(alignment({}).words, undefined, 'this mount has no such thing');
  const one = alignment({ way: 'ONE', count: 1 }), many = alignment({ way: 'MANY', count: 3 });
  assert.deepEqual(one.buttons.map(b => [b.children[0], b.className, b.disabled]), [['Una stella', 'chosen', false], ['Più stelle', '', false]]);
  assert.doesNotMatch(one.words, / su /, 'what is left in a model that nobody uses');
  assert.match(many.words, /3 stelle su 24/);
  assert.deepEqual(many.buttons.map(b => b.className), ['', 'chosen']);
  assert.match(alignment({ way: 'MANY', count: 1 }).words, /1 stella su 24/);
  one.buttons[1].onclick();
  assert.deepEqual(one.orders, [['MOUNT_X_MOUNT_ALIGNMENT', { MANY: true }]]);
  assert.deepEqual(alignment({ way: 'neither' }).buttons.map(b => b.className), ['', '']);
});

test('it cannot be changed while the mount moves or follows, and the page says why', () => {
  for (const [now, why] of [[{ moving: true }, /Si muove ancora/], [{ tracking: true }, /Segue il cielo/]]) {
    const it = alignment({ way: 'ONE', ...now });
    assert.deepEqual(it.buttons.map(b => b.disabled), [true, true]);
    assert.match(it.words, why);
  }
  assert.match(alignment({ way: 'ONE', state: 'Alert' }).words, /non ha cambiato/);
  assert.match(alignment({ way: 'MANY', known: false }).words, /non sa dove guarda/, 'after a change');
  assert.notEqual(alignment({ way: 'MANY', count: 1 }).what, alignment({ way: 'MANY', count: 2 }).what, 'it is drawn again');
});
