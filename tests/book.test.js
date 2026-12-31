// The book of the night: what is written when INDIGO has a picture on the disk.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { Book } from '../keeper/book.js';
import { IMAGER, MOUNT, Mirror } from '../app/indigo.js';

const say = (kind, device, name, items, state = 'Ok') => ({ [`${kind}Vector`]: { device, name, state, items: Object.entries(items).map(([name, value]) => ({ name, value })) } });

test('one line for each picture, with the place of its beginning', async () => {
  const folder = mkdtempSync(tmpdir() + '/book-'), mirror = new Mirror();
  let date = new Date('2026-12-29T23:10:05Z');
  const book = new Book(folder, () => {}, () => date), hear = m => { mirror.apply(m); return book.heard(m, mirror); };
  try {
    for (const m of [say('defSwitch', MOUNT, 'FILTER_MOUNT_LIST', { 'Mount X': true }), say('defNumber', MOUNT, 'MOUNT_EQUATORIAL_COORDINATES', { RA: 0.7123456, DEC: 41.2691 }), say('defNumber', IMAGER, 'CCD_LENS', { FOCAL_LENGTH: 40 }),
      say('defSwitch', IMAGER, 'CCD_FRAME_TYPE', { LIGHT: true, DARK: false }), say('defNumber', IMAGER, 'CCD_EXPOSURE', { EXPOSURE: 0 }), say('defNumber', IMAGER, 'AGENT_IMAGER_BATCH', { EXPOSURE: 120 }),
      say('defNumber', IMAGER, 'CCD_TEMPERATURE', { TEMPERATURE: -9.98 }), say('defText', IMAGER, 'CCD_IMAGE_FILE', { FILE: folder + '/old/2026-12-28/light/old_1.fits' })]) await hear(m);
    const picture = async file => {
      mkdirSync(folder + file.replace(/\/[^/]*$/, ''), { recursive: true });
      writeFileSync(folder + file, 'no picture that anybody could read');
      await hear(say('setNumber', IMAGER, 'CCD_EXPOSURE', { EXPOSURE: 120 }, 'Busy'));
      await hear(say('setText', IMAGER, 'CCD_IMAGE_FILE', {}, 'Busy'));
      date = new Date(+date + 60000);
      await hear(say('setNumber', IMAGER, 'CCD_EXPOSURE', { EXPOSURE: 60 }, 'Busy'));
      await hear(say('setNumber', MOUNT, 'MOUNT_EQUATORIAL_COORDINATES', { RA: 0.8 }));
      date = new Date(+date + 60000);
      await hear(say('setNumber', IMAGER, 'CCD_EXPOSURE', { EXPOSURE: 0 }));
      await hear(say('setText', IMAGER, 'CCD_IMAGE_FILE', { FILE: folder + file }));
      await hear(say('setText', IMAGER, 'CCD_IMAGE_FILE', {}));  // said twice
    };
    await picture('/M31/2026-12-29/light/M31_2026-12-29_001.fits');
    await hear(say('setSwitch', IMAGER, 'CCD_FRAME_TYPE', { LIGHT: false, DARK: true }));
    await picture('/calibration/2026-12-29/dark/dark_120s_2026-12-29_001.fits');
    assert.deepEqual(readFileSync(folder + '/book/2026-12-29.txt', 'utf8').split('\n').map(l => l.split('\t')), [
      ['path', 'start', 'seconds', 'kind', 'object', 'ra', 'dec', 'celsius', 'focal'],
      ['M31/2026-12-29/light/M31_2026-12-29_001.fits', '2026-12-29T23:10:05Z', '120', 'light', 'M31', '10.68518', '41.26910', '-10', '400'],
      ['calibration/2026-12-29/dark/dark_120s_2026-12-29_001.fits', '2026-12-29T23:12:05Z', '120', 'dark', '', '12.00000', '41.26910', '-10', '400'],
      [''],
    ]);
  } finally { rmSync(folder, { recursive: true }); }
});

test('one line for each time that somebody was not there, in the night in which it began', async () => {
  const folder = mkdtempSync(tmpdir() + '/book-');
  try {
    await new Book(folder, () => {}).alert({ who: 'keeper', from: +new Date('2026-12-30T01:10:05.300Z'), to: +new Date('2026-12-30T01:10:06.100Z'), stopped: 'follow pictures' });
    assert.deepEqual(readFileSync(folder + '/book/2026-12-29.txt', 'utf8').split('\n')[1].split('\t'), ['', '2026-12-30T01:10:05Z', '1', 'alert', 'keeper follow pictures', '', '', '', '']);
  } finally { rmSync(folder, { recursive: true }); }
});
