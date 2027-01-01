// The mirror of the properties against real frames (tests/record.py says what is in them).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { Mirror } from '../app/indigo.js';

const frames = who => readFileSync(new URL('frames.txt', import.meta.url), 'utf8').split('\n')
  .filter(line => line.startsWith(who)).map(line => JSON.parse(line.slice(2)));
const replay = list => { const m = new Mirror(); list.forEach(f => m.apply(f)); return m; };

test('after connecting, a slew, a STOP and a park the mirror is what INDIGO tells a new client', () => {
  const ours = replay(frames('a')), theirs = replay(frames('b'));
  assert.deepEqual([...ours.props.keys()].sort(), [...theirs.props.keys()].sort());
  assert.ok(theirs.props.size > 50);
  for (const [key, { state, items }] of theirs.props) {
    const mine = ours.props.get(key);
    assert.equal(mine.state, state, key);
    assert.deepEqual(Object.keys(mine.items), Object.keys(items), key);
    for (const [name, item] of Object.entries(items)) {
      for (const field of ['value', 'target']) {
        const a = mine.items[name][field], b = item[field];
        // the sky turned a little between the two
        if (typeof b === 'number') assert.ok(Math.abs(a - b) < 0.02, `${key}.${name}.${field}: ${a}, ${b}`);
        else assert.equal(a, b, `${key}.${name}.${field}`);
      }
    }
  }
});

test('what the mirror shows on the way', () => {
  const m = new Mirror(), seen = [];
  for (const f of frames('a')) {
    m.apply(f);
    const now = [m.state('AGENT_START_PROCESS'), m.value('MOUNT_PARK', 'PARKED'), m.value('MOUNT_TRACKING', 'ON'), Boolean(m.value('FILTER_MOUNT_LIST', 'NONE'))].join();
    if (now !== seen.at(-1)) seen.push(now);
  }
  const at = (...what) => { const i = seen.indexOf(what.join()); assert.ok(i >= 0, `${what} is not in ${seen.join(' / ')}`); return i; };
  const gone = at('Ok', undefined, undefined, true);        // no mount: its properties are gone
  const slew = at('Busy', false, true, false);
  const stopped = at('Alert', false, true, false);          // after a STOP it still tracks
  assert.ok(gone < slew && slew < stopped);
  assert.equal(seen.at(-1), 'Ok,true,false,false');
});

test('a message that only carries a state changes nothing else', () => {
  const m = replay(frames('b')), before = structuredClone(m.items('MOUNT_EQUATORIAL_COORDINATES'));
  m.apply({ setNumberVector: { device: 'Mount Agent', name: 'MOUNT_EQUATORIAL_COORDINATES', state: 'Alert', items: [] } });
  assert.equal(m.state('MOUNT_EQUATORIAL_COORDINATES'), 'Alert');
  assert.deepEqual(m.items('MOUNT_EQUATORIAL_COORDINATES'), before);
});

test('a device that goes away takes its properties with it, and no others', () => {
  const m = replay(frames('b'));
  m.apply({ defTextVector: { device: 'Mount Agent 2', name: 'INFO', state: 'Ok', items: [] } });
  m.apply({ deleteProperty: { device: 'Mount Agent' } });
  assert.deepEqual([...m.props.keys()], ['Mount Agent 2.INFO']);
});

// Recorded at the simulators: 20 ms after every start of the mount, for 3 to 20 ms.
test('an agent that forgets its star because the mount starts is not at work', () => {
  const m = new Mirror(), says = (state, items) => m.apply({ setSwitchVector: { device: 'Imager Agent', name: 'AGENT_START_PROCESS', state, items } });
  m.apply({ defSwitchVector: { device: 'Imager Agent', name: 'AGENT_START_PROCESS', state: 'Ok', items: [{ name: 'EXPOSURE', value: false }, { name: 'CLEAR_SELECTION', value: false }] } });
  assert.equal(m.works('Imager Agent'), false);
  says('Busy', [{ name: 'CLEAR_SELECTION', value: true }]);
  assert.equal(m.works('Imager Agent'), false);
  says('Ok', [{ name: 'CLEAR_SELECTION', value: false }]);
  says('Busy', [{ name: 'EXPOSURE', value: true }]);
  assert.equal(m.works('Imager Agent'), true);
});

test('a picture is new when its value comes, not when INDIGO says that it takes the next one', () => {
  const m = new Mirror(), at = [], say = (kind, state, items) => { m.apply({ [`${kind}BLOBVector`]: { device: 'Guider Agent', name: 'CCD_IMAGE', state, items } }); at.push(m.given('CCD_IMAGE', 'Guider Agent')); };
  say('def', 'Ok', [{ name: 'IMAGE', value: '/blob/old.raw' }]);  // of who knows when
  say('set', 'Ok', [{ name: 'IMAGE', value: '/blob/1.raw' }]);
  say('set', 'Busy', [{ name: 'IMAGE' }]);
  assert.equal(at[0], undefined);
  assert.ok(at[1] && at[2] === at[1], at.join());
  assert.equal(m.value('CCD_IMAGE', 'IMAGE', 'Guider Agent'), '/blob/1.raw');
});

test('what has happened since we listen is told from what was so already', t => {
  t.mock.timers.enable({ apis: ['Date'] });
  const m = new Mirror(), say = (kind, state) => m.apply({ [`${kind}BLOBVector`]: { device: 'Imager Agent', name: 'CCD_PREVIEW_IMAGE', state, items: [{ name: 'IMAGE', value: '/blob/1.jpeg' }] } });
  const began = () => m.began('CCD_PREVIEW_IMAGE', 'Imager Agent'), turned = () => m.turned('CCD_PREVIEW_IMAGE', 'Imager Agent');
  assert.equal(began(), undefined);
  say('def', 'Ok');  // the last picture, however old
  say('set', 'Ok');
  assert.deepEqual([began(), turned()], [undefined, undefined]);
  t.mock.timers.tick(1000); say('set', 'Busy');
  t.mock.timers.tick(1000); say('set', 'Busy');  // it goes on
  t.mock.timers.tick(1000); say('set', 'Ok');
  assert.deepEqual([began(), turned()], [1000, 3000]);
  say('def', 'Ok');  // a new connection, or another camera
  assert.deepEqual([began(), turned()], [undefined, undefined]);
});
