// The keeper's eyes: every position of the mount is judged, whoever has given the order, also the hand on the arrows.
import { fold, looks, refusal, sinks } from '../app/guard.js';

const READOUT = 1 / 240;  // degrees: an LX200 mount tells its right ascension in whole seconds of time
const apart = (a, b) => ((a - b + 36) % 24 - 12) * 15;  // two right ascensions, in degrees

export class Watch {
  #last = null;   // the position before, while it moves
  #depth;         // of a telescope that stands in a forbidden place: how deep. null: it stands in a good one. undefined: nobody has looked yet

  // One position, of now: { at, moving, tracking, target }. The reason why it must stop, as refusal() says it, or null.
  // A position is as old as the time to the next one, and until then nobody looks: so the next one is judged too, one step further on,
  // or at the target of a goto when that is nearer.
  look({ at, moving, tracking, target }, site, date, lowest) {
    const no = refusal(at, site, date, lowest), before = this.#last;
    this.#last = moving ? at : null;
    if (!moving) {
      this.#depth = no && looks(at, site, date);
      return tracking && no && !(no.why === 'low' && rises(at, site, date)) ? no : null;
    }
    // Whoever is in there already may leave, and go no deeper; whoever comes from outside may not go in.
    if (!no) this.#depth = null;
    else if (this.#depth === undefined) this.#depth = looks(at, site, date);
    const from = this.#depth && { away: this.#depth.away - READOUT, altitude: this.#depth.altitude - READOUT };
    return refusal(at, site, date, lowest, from) || before && refusal(next(before, at, target), site, date, lowest, from);
  }

  // Seconds until what follows this star is too low. 0: never, or it has not come up yet.
  lasts(at, site, date, lowest) {
    const end = sinks(at, site, date, lowest);
    return Math.max(0, end ? (end - date) / 1000 : 0);
  }
}

const rises = (at, site, date) => looks(at, site, new Date(+date + 60000)).altitude > looks(at, site, date).altitude;

function next(before, at, target) {
  const on = (step, left) => left === undefined || Math.abs(step) < Math.abs(left) ? step : left;
  const h = on(apart(at.ra, before.ra), target && apart(target.ra, at.ra)), d = on(at.dec - before.dec, target && target.dec - at.dec);
  const [ra, dec] = fold([at.ra * 15 + h, at.dec + d]);
  return { ra: (ra / 15 + 48) % 24, dec };
}
