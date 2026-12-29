// The list of darks: lots, what is missing, and many writers at once.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fulfilled, join, lots, needs, news, parse, unwritten, write } from '../app/darks.js';
import { sort } from '../app/files.js';

const CAMERA = 'Canon EOS 6D', NIGHT = '2026-12-29';
const lot = (celsius, count, more) => ({ camera: CAMERA, iso: 1600, seconds: 300, celsius, count, night: NIGHT, ...more });

test('what is written is read again, also a temperature that nobody knows, and lines of more columns than ours', () => {
  const all = [lot(21, 12), lot(null, 3, { seconds: 0.5 }), lot(-10, 1)];
  assert.deepEqual(parse(write(all)), all);
  assert.equal(write([lot(21, 12)]), 'camera\tiso\tseconds\tcelsius\tcount\tnight\nCanon EOS 6D\t1600\t300\t21\t12\t2026-12-29\n');
  assert.deepEqual(parse('night\tcount\tcelsius\tplace\tseconds\tiso\tcamera\n2026-12-29\t12\t21\thome\t300\t1600\tCanon EOS 6D\n'), [lot(21, 12)]);
  assert.deepEqual(parse(''), []);
});

test('the same darks on two lists are the same darks: the larger count, never the sum', () => {
  const here = [lot(21, 12), lot(22, 3)], home = [lot(21, 12), lot(22, 5), lot(21, 9, { night: '2026-11-01' })];
  assert.deepEqual(join(here, home).map(l => [l.celsius, l.night, l.count]), [[21, NIGHT, 12], [22, NIGHT, 5], [21, '2026-11-01', 9]]);
  assert.deepEqual(new Set(join(join(home, here), here)), new Set(join(here, home)));
});

test('a series that cools down makes a lot for each degree, and the seconds are those that were asked for', () => {
  const series = [23, 22, 22, 21].map(celsius => ({ camera: CAMERA, iso: 1600, seconds: 300.4, celsius, night: NIGHT }));
  assert.deepEqual(lots(series), [lot(23, 1), lot(22, 2), lot(21, 1)]);
  assert.equal(lots([{ ...series[0], seconds: 2.51 }])[0].seconds, 2.5);
});

test('what the pictures need: the darks that fit, and by how much the worst picture misses them', () => {
  const [one, two] = needs([lot(28, 2), lot(24, 5), lot(21, 13), lot(25, 4, { seconds: 120 })], [lot(24, 12), lot(20, 12, { night: '2026-08-15' }), lot(21, 12, { iso: 800 }), lot(25, 12, { camera: 'Canon EOS 7D', seconds: 120 })]);
  assert.deepEqual([one.count, one.cold, one.warm, one.middle, one.far, one.darks.map(d => d.celsius)], [20, 21, 28, 21, 4, [20, 24]]);
  assert.deepEqual([two.seconds, two.count, two.far, two.darks], [120, 4, null, []]);
  assert.equal(needs([lot(null, 3)], [lot(21, 9)])[0].far, null);
});

test('a wish goes by itself only when there are as many of just that temperature', () => {
  assert.equal(fulfilled(lot(21, 20), [lot(21, 12), lot(21, 8, { night: '2026-12-30' })]), true);
  assert.equal(fulfilled(lot(21, 20), [lot(21, 12), lot(22, 20)]), false);
  assert.equal(fulfilled(lot(21, 20), [lot(21, 20, { night: '2020-08-15' })]), false);  // they were there before the wish
});

test('names: the kind is the folder, a JPEG is no raw picture, and what is not ours is nothing', () => {
  assert.deepEqual(sort('M31/2026-12-29/light/M31_2026-12-29_001.cr2'), { name: 'M31/2026-12-29/light/M31_2026-12-29_001.cr2', kind: 'light', night: NIGHT });
  assert.equal(sort('2026-12-29/light/sky_2026-12-29_001.fits').kind, 'light');
  const dark = sort('calibration/2026-12-29/dark/dark_0.5s_ISO1600_2026-12-29_012.cr2');
  assert.deepEqual([dark.kind, dark.seconds, dark.iso], ['dark', 0.5, 1600]);
  for (const name of ['M31/2026-12-29/light/M31_2026-12-29_001.jpeg', 'trial/trial_001.cr2', 'M31_2026-12-28_001.cr2', 'M31/2026-12-29/other/x.cr2']) assert.equal(sort(name), null);
});

test('darks that nobody has written down are found by their names, and those that are known are not read again', () => {
  const files = [1, 2, 3].map(n => sort(`calibration/2026-12-29/dark/dark_300s_ISO1600_2026-12-29_00${n}.cr2`));
  assert.deepEqual(unwritten(files, []), [files]);
  assert.deepEqual(unwritten(files, [lot(22, 1), lot(21, 1)]), [files]);
  assert.equal(unwritten(files, [lot(22, 1), lot(21, 2)]).length, 0);
  assert.deepEqual(news([lot(22, 1), lot(21, 2)], [lot(22, 1), lot(21, 1)]), [lot(21, 2)]);
});

// ---- many writers. The shelf does what nginx does (packaging/files/usr/share/stargazer/nginx.conf): the same against the true one is in scripts/app_darks.py

function shelf() {
  const files = new Map(), answer = (status, body = '') => new Response(status === 204 ? null : body, { status }), later = () => new Promise(done => setTimeout(done, Math.random() * 5));
  globalThis.fetch = async (path, { method = 'GET', body } = {}) => {
    await later();
    if (method === 'DELETE') return answer(files.delete(path) ? 204 : 404);
    if (method === 'PUT') { if (files.has(path) && path !== '/darks/archive.txt') return answer(409); files.set(path, body); return answer(201); }
    if (!path.endsWith('/')) return files.has(path) ? answer(200, files.get(path)) : answer(204);
    const names = [...files.keys()].filter(f => f.startsWith(path)).map(f => ({ name: f.slice(path.length) }));
    return names.length ? answer(200, JSON.stringify(names)) : answer(204);
  };
  return files;
}
const phone = name => import(`../app/darks.js?${name}`);  // a page of its own, with a memory of its own
const count = darks => darks.reduce((sum, d) => sum + d.count, 0);

test('two pages that write at the same moment, and one that is an hour old, lose nothing', async () => {
  const files = shelf(), [one, two, old] = await Promise.all(['one', 'two', 'old'].map(phone));
  assert.deepEqual(await one.load(), { darks: [], wanted: [] });
  await old.load();
  await Promise.all([one.add('made', [lot(21, 12)]), two.add('made', [lot(25, 9, { seconds: 120 })]), one.add('wanted', [lot(24, 20)]), two.add('wanted', [lot(18, 20)])]);
  await old.add('made', [lot(19, 7)]);
  for (const page of [one, two, old, await phone('new')]) {
    const { darks, wanted } = await page.load();
    assert.equal(count(darks), 28);
    assert.deepEqual(wanted.map(w => w.celsius).sort(), [18, 24]);
  }
  assert.equal(files.size, 5);
});

test('two pages that write down the same series, and Darkroom that has it too: it counts once', async () => {
  const files = shelf(), [one, two] = await Promise.all(['a', 'b'].map(phone));
  await Promise.all([one.add('made', [lot(21, 12), lot(22, 1)]), two.add('made', [lot(21, 12), lot(22, 1)])]);
  files.set('/darks/archive.txt', write([lot(21, 12), lot(22, 1), lot(20, 30, { night: '2020-08-15' })]));
  assert.equal(count((await one.load()).darks), 43);
});

test('a wish that one page takes back is gone for the other one too, and nothing else is', async () => {
  shelf();
  const [one, two] = await Promise.all(['c', 'd'].map(phone));
  await one.add('wanted', [lot(24, 20)]);
  await two.add('wanted', [lot(18, 20)]);
  const wish = (await two.load()).wanted.find(w => w.celsius === 24);
  await one.load();
  await two.forget(wish);
  assert.deepEqual((await one.load()).wanted.map(w => w.celsius), [18]);
});
