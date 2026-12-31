// What the keeper keeps: a file that cannot be read is never an empty one.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { Kept } from '../keeper/kept.js';

const MARKS = [{ ra: 60.5, dec: -40 }];
function folder(run) {
  const at = mkdtempSync(tmpdir() + '/kept-'), put = (name, text) => writeFileSync(`${at}/${name}`, typeof text === 'string' ? text : JSON.stringify(text));
  try { run({ at, put, kept: (boot = 'one') => new Kept(at, `${at}/gear.json`, boot, () => {}) }); } finally { rmSync(at, { recursive: true }); }
}

test('nothing there is a new telescope', () => folder(({ kept }) => assert.deepEqual(kept().read(), { marks: [], before: 2, devices: {} })));

test('what is saved is read again, the devices only while the machine runs', () => folder(({ kept }) => {
  const all = { lowest: 20, before: 3, marks: MARKS, devices: { x: ['Mount X'] }, alerts: [{ id: '1' }] };
  assert.equal(kept().save(all), true);
  assert.deepEqual(kept().read(), all);
  assert.deepEqual(kept('two').read(), { ...all, devices: {} });
}));

test('the marks that the page has made are taken once', () => folder(({ kept, put }) => {
  put('gear.json', { tubes: [], marks: MARKS, before: 5 });
  put('keeper.json', { lowest: 20, devices: {}, boot: 'one' });
  assert.deepEqual(kept().read(), { lowest: 20, marks: MARKS, before: 5, devices: {} });
  kept().save({ marks: [], before: 5 });  // he has taken them off
  assert.deepEqual(kept().read().marks, []);
}));

test('what cannot be read is broken, not empty', () => {
  for (const [name, text] of [['keeper.json', ''], ['keeper.json', '{"marks": [{"ra": 60'], ['keeper.json', { marks: [{ ra: 'x', dec: 1 }] }], ['keeper.json', { marks: 3 }], ['keeper.json', { lowest: '15', marks: [] }], ['gear.json', '{"marks": ['], ['gear.json', { marks: [null] }]])
    folder(({ kept, put }) => { put(name, text); assert.deepEqual(kept().read(), { broken: true }, `${name} ${text}`); });
  folder(({ at, kept }) => { mkdirSync(at + '/keeper.json'); assert.deepEqual(kept().read(), { broken: true }, 'no file at all'); });
});

test('who begins anew keeps the broken one', () => folder(({ at, kept, put }) => {
  put('keeper.json', 'rubbish');
  const it = kept();
  it.read();
  assert.equal(it.save({ marks: [] }), true);
  assert.deepEqual([kept().read().marks, readFileSync(at + '/keeper.json.broken', 'utf8')], [[], 'rubbish']);
  it.save({ marks: MARKS });
  assert.equal(readFileSync(at + '/keeper.json.broken', 'utf8'), 'rubbish');
}));

test('a disk that takes nothing is said, and what was there stays', () => folder(({ at, kept, put }) => {
  put('keeper.json', { marks: MARKS });
  mkdirSync(at + '/keeper.json.new');
  assert.equal(kept().save({ marks: [] }), false);
  assert.deepEqual(kept().read().marks, MARKS);
  assert.ok(!existsSync(at + '/keeper.json.broken'));
}));
