// The keeper's eyes: every position of the mount is judged, whoever has given the order, also the hand on the arrows.
import { fold, looks, refusal, sinks } from '../app/guard.js';

const READOUT = 1 / 240;  // degrees: an LX200 mount tells its right ascension in whole seconds of time
// How far the mount can still go when a position is good, in steps from one position to the next: one until we look again, and one until it
// stands after a STOP. MEASURED at full speed by hand: a StarGO went on for 1.0 to 4.1 degrees after the last position before the finger
// went up, with 3.3 degrees between two positions; the simulated mount stops with its next step.
const AHEAD = 2;
const apart = (a, b) => ((a - b + 36) % 24 - 12) * 15;  // two right ascensions, in degrees

export class Watch {
  #last = null;   // the position before
  #depth;         // of a telescope that stands in a forbidden place: how deep. null: it stands in a good one. undefined: nobody has looked yet

  // One position, of now: { at, moving, tracking, target }. The reason why it must stop, as refusal() says it, or null.
  // Judged is also the place that it can reach before it stands: AHEAD steps further on, or the target of a goto when that is nearer.
  look({ at, moving, tracking, target }, site, date, lowest) {
    const no = refusal(at, site, date, lowest), before = this.#last;
    this.#last = at;
    if (!moving) {
      this.#depth = no && looks(at, site, date);
      return tracking && no && !(no.why === 'low' && rises(at, site, date)) ? no : null;
    }
    // Whoever is in there already may leave, and go no deeper; whoever comes from outside may not go in.
    if (!no) this.#depth = null;
    else if (this.#depth === undefined) this.#depth = looks(at, site, date);
    const from = this.#depth && { away: this.#depth.away - READOUT, altitude: this.#depth.altitude - READOUT };
    return refusal(at, site, date, lowest, from) || before && refusal(ahead(before, at, target), site, date, lowest, from);
  }

  // It has been told that it looks somewhere else: that was no way.
  forget() { this.#last = null; this.#depth = undefined; }

  // Seconds until what follows this star is too low. 0: never, or it has not come up yet.
  lasts(at, site, date, lowest) {
    const end = sinks(at, site, date, lowest);
    return Math.max(0, end ? (end - date) / 1000 : 0);
  }
}

const rises = (at, site, date) => looks(at, site, new Date(+date + 60000)).altitude > looks(at, site, date).altitude;

function ahead(before, at, target) {
  const step = [apart(at.ra, before.ra), at.dec - before.dec], left = target ? [apart(target.ra, at.ra), target.dec - at.dec] : [Infinity, Infinity];
  const [h, d] = step.map((s, i) => Math.abs(AHEAD * s) < Math.abs(left[i]) ? AHEAD * s : left[i]);
  const [ra, dec] = fold([at.ra * 15 + h, at.dec + d]);
  return { ra: (ra / 15 + 48) % 24, dec };
}
