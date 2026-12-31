// The keeper's eyes: every position of the mount is judged, whoever has given the order, also the hand on the arrows.
//
// A place is { at, axes }: where it looks (J2000), and how far the axes are from home (app/reach.js), null when nobody knows. The limits are
// { site, date, lowest, marks, before }. The rules are the ones of app/guard.js and app/reach.js; in here is only what a movement adds to them.
import { fold, looks, refusal, sinks } from '../app/guard.js';
import { crosses, lasts, past, touches, turning } from '../app/reach.js';

const READOUT = 1 / 240;  // degrees: an LX200 mount tells its right ascension in whole seconds of time
// How far the mount can still go when a position is good: one step more, until we look again, and what it needs to stand after a STOP. MEASURED by hand
// at 3.7 degrees a second (docs/findings.md): a StarGO went on for 4.1 degrees at most after the last position before the finger went up.
const RUNS = 4.1;
export const STANDS = RUNS / 3.7;  // seconds
// The brake lets a movement go on for so many seconds after each position. The longest time between two of them was 2.0 s on a StarGO,
// where a goto begins (docs/findings.md).
export const MOVES = 3;
// Degrees that are no way into a mark: the last digit, and the sky, which a mount follows until the motors of a goto begin. Both in the place and in the step.
const REST = 2 * READOUT + (2 * MOVES + STANDS) * 15.041 / 3600;
const apart = (a, b) => ((a - b + 36) % 24 - 12) * 15;  // two right ascensions, in degrees

export class Watch {
  #last = null;   // the place before
  #depth;         // of a telescope that stands in a forbidden place: how deep. null: it stands in a good one. undefined: nobody has looked yet
  #least = null;  // of the marks: where this movement began, or the least deep place since

  // One place, of now: { at, axes, moving, tracking, goal }. The reason why it must stop, as refusal() and touches() say it, or null.
  // Judged is also the place that it can reach before it stands: one step further on and what it RUNS, or the goal, a place too, when that is nearer.
  look({ at, axes, moving, tracking, goal }, limits) {
    const { site, date, lowest, marks, before } = limits, no = refusal(at, site, date, lowest), last = this.#last;
    this.#last = { at, axes, date };
    if (!moving || !this.#least || !axes || past(axes, marks, before) < past(this.#least, marks, before)) this.#least = axes?.ra === null ? null : axes;
    if (!moving) {
      this.#depth = no && looks(at, site, date);
      if (!tracking) return null;
      return no && !(no.why === 'low' && rises(at, site, date)) ? no : axes && (lasts(axes, marks, before) ?? 1) <= 0 ? touches(axes, marks, before) || { why: 'touches' } : null;
    }
    // Whoever is in there already may leave, and go no deeper; whoever comes from outside may not go in.
    if (!no) this.#depth = null;
    else if (this.#depth === undefined) this.#depth = looks(at, site, date);
    const from = this.#depth && { away: this.#depth.away - READOUT, altitude: this.#depth.altitude - READOUT };
    return refusal(at, site, date, lowest, from) || last && (refusal(ahead(last.at, at, goal?.at, date - last.date), site, date, lowest, from) || this.#hits(last.axes, axes, goal?.axes, date - last.date, marks, before));
  }

  // The same for the marks. Whoever begins in front of one, or on it, may REST there. That counts from where he began and not from each position: a slow arrow
  // would go through the mark so, a last digit at a time.
  #hits(last, axes, goal, time, marks, before) {
    if (!axes || !last || axes.ra === null || last.ra === null) return null;
    const [ra, dec] = further([axes.ra - last.ra, axes.dec - last.dec], goal ? [goal.ra - axes.ra, goal.dec - axes.dec] : null, time);
    return crosses(axes, { ra: axes.ra + ra, dec: axes.dec + dec }, marks, before, past(this.#least, marks, before) + REST);
  }

  // Before the hand moves it: the way it turns, west and north, each -1, 0 or 1, and how many degrees it goes until it stands again.
  by_hand({ at, axes }, [west, north], degrees, { site, date, lowest, marks, before }) {
    const [ra, dec] = fold([at.ra * 15 - west * degrees, at.dec + north * degrees]);
    return refusal({ ra: (ra / 15 + 48) % 24, dec }, site, date, lowest, looks(at, site, date)) || (axes ? turning(axes, [west, north], marks, before, degrees) : null);
  }

  // When what follows this star must stop, and why: { when, why }, or null when it never has to. What is low already may be on its way up.
  until({ at, axes }, { site, date, lowest, marks, before }) {
    const low = sinks(at, site, date, lowest), hours = axes ? lasts(axes, marks, before) : null;
    const touch = hours === null ? null : new Date(+date + hours * 3600000);
    return low > date && !(touch < low && touch) ? { when: low, why: 'low' } : touch && { when: touch, why: 'touches' };
  }

  // It has been told that it looks somewhere else: that was no way.
  forget() { this.#last = this.#least = null; this.#depth = undefined; }
}

const rises = (at, site, date) => looks(at, site, new Date(+date + 60000)).altitude > looks(at, site, date).altitude;

// How far it still goes on both axes, after a step that took so many milliseconds; not past what is left to the goal. One digit is no speed.
function further(step, left, time) {
  const long = Math.max(...step.map(Math.abs)), more = long > READOUT ? 1 + Math.min(RUNS, STANDS * (long - READOUT) / (time / 1000)) / long : 1;
  return step.map((s, i) => left && Math.abs(left[i]) < Math.abs(s * more) ? left[i] : s * more);
}

function ahead(before, at, target, time) {
  const [h, d] = further([apart(at.ra, before.ra), at.dec - before.dec], target ? [apart(target.ra, at.ra), target.dec - at.dec] : null, time);
  const [ra, dec] = fold([at.ra * 15 + h, at.dec + d]);
  return { ra: (ra / 15 + 48) % 24, dec };
}
