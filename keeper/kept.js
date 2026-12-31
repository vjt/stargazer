// What stays when the keeper ends: one small file. Who cannot read it does not know where the tube touches, so it is never taken for an empty
// one: only a file that is not there is.
import { closeSync, fsyncSync, mkdirSync, openSync, readFileSync, renameSync, writeSync } from 'node:fs';

const number = (x, least, most) => typeof x === 'number' && x >= least && x <= most;
const marked = list => Array.isArray(list) && list.every(m => number(m?.ra, -360, 360) && number(m?.dec, -360, 360));

function read(file) {
  try { return JSON.parse(readFileSync(file, 'utf8')); } catch (error) {
    if (error.code === 'ENOENT') return null;
    throw error;
  }
}

export class Kept {
  #folder; #file; #gear; #boot; #log;
  #broken = false;

  // `gear`: the file in which the page once kept the marks. `boot`: which start of the machine this is.
  constructor(folder, gear, boot, log) {
    this.#folder = folder;
    this.#file = `${folder}/keeper.json`;
    this.#gear = gear;
    this.#boot = boot;
    this.#log = log;
  }

  // As Keeper takes it: all that was kept, {} when nothing was, or { broken: true }.
  read() {
    try {
      const { boot, ...kept } = read(this.#file) || {};
      if (!kept.marks && this.#gear) {
        const { marks = [], before = 2 } = read(this.#gear) || {};
        Object.assign(kept, { marks, before });
      }
      if (!marked(kept.marks || []) || !number(kept.lowest ?? 0, 0, 90) || !number(kept.before ?? 1, 1, 10)) throw Error('no such marks and limits can be');
      // The devices are loaded again only when INDIGO alone has started again: when the machine has, its clock and the place come first, and they
      // come from a phone.
      return { ...kept, devices: boot === this.#boot ? kept.devices || {} : {} };
    } catch (error) {
      this.#log('what was kept cannot be read:', error.message);
      this.#broken = true;
      return { broken: true };
    }
  }

  // Whether it lies on the disk. The old one is there until the new one is whole; one that nobody could read stays beside it.
  save(what) {
    try {
      mkdirSync(this.#folder, { recursive: true });
      const file = openSync(this.#file + '.new', 'w');
      try { writeSync(file, JSON.stringify({ ...what, boot: this.#boot })); fsyncSync(file); } finally { closeSync(file); }
      if (this.#broken) try { renameSync(this.#file, this.#file + '.broken'); } catch { /* it was the other file */ }
      renameSync(this.#file + '.new', this.#file);
      this.#broken = false;
      return true;
    } catch (error) {
      this.#log('it cannot be kept:', error.message);
      return false;
    }
  }
}
