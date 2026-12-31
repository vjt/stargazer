// How far the mount may turn before the tube, or the camera behind it, hits the tripod. Nobody calculates that: whoever uses the telescope leads it
// there with the arrows and says "here", and these marks are the limits of the right ascension axis, one side each. How far it may go depends on the
// declination, so there can be several marks on a side: between two of them the limit goes straight from one to the other, and beyond the last one it stays.
// No page in here and nothing to load, as in guard.js: a program on the server can use this file as it is.
//
// The axes are { ra, dec }, in degrees from home, where the weights are down and the telescope looks at the pole, by the count of the mount. ra grows
// to the west; dec is negative with the tube in the west of the pier. A mark is the axes of the place where something touches.

const SECOND = 1 / 3600;  // the smallest step that a mount reports

// Where the axes are when it looks at `at` of that day, with the tube in the east of the pier or not, and `lst` in the south.
// On the pole itself the right ascension is null: a StarGO reports 0 there whatever its axis does (MEASURED: turned by 76 degrees it said 0.00).
export function axes(at, east, lst) {
  const hour = (lst - at.ra + 36) % 24 - 12, away = 90 - at.dec;
  return { ra: away < SECOND ? null : (((east ? hour - 6 : hour + 6) * 15 + 540) % 360) - 180, dec: east ? away : -away };
}

// The axes at the end of a goto: the tube goes to the east of the pier for what is in the west, and the other way round.
export function goal(at, lst) {
  return axes(at, (lst - at.ra + 36) % 24 - 12 >= 0, lst);
}

// Degrees of right ascension from home to the mark on that side, 'east' or 'west' of home, for a declination. Infinity when there is none.
function limit(marks, west, dec) {
  const side = marks.filter(m => west ? m.ra > 0 : m.ra < 0).sort((a, b) => a.dec - b.dec), n = side.findIndex(m => m.dec >= dec);
  if (!side.length) return Infinity;
  if (n <= 0) return Math.abs(side.at(n).ra);
  const [a, b] = [side[n - 1], side[n]];
  return Math.abs(a.ra + (b.ra - a.ra) * (dec - a.dec) / (b.dec - a.dec));
}

// How many degrees it is past the place where it must stop, `before` degrees in front of the marks. Negative: so many are left.
export const past = ({ ra, dec }, marks, before) => ra ? Math.abs(ra) - limit(marks, ra > 0, dec) + before : -Infinity;

// null when it may be there, or { why: 'touches', ra, limit }: where the axis would be, and where it must stop.
// `may`: whoever is past the limit already may leave it, and go no deeper than so many degrees.
export function touches(there, marks, before, may = 0) {
  const deep = past(there, marks, before);
  return deep > Math.max(0, may) ? { why: 'touches', ra: there.ra, limit: Math.sign(there.ra) * (Math.abs(there.ra) - deep) } : null;
}

// The whole way of a goto. Both axes begin together and are equally fast, and the shorter one ends first (docs/findings.md). On the pole, where nobody
// knows how far the right ascension is, the way is taken as one that begins at home.
const STEP = 0.5;
export function crosses(from, to, marks, before, may = past(from, marks, before)) {
  if (!marks.length) return null;
  const start = { ra: from.ra ?? 0, dec: from.dec }, long = Math.max(Math.abs(to.ra - start.ra), Math.abs(to.dec - start.dec));
  const part = (a, b, gone) => a + Math.sign(b - a) * Math.min(gone, Math.abs(b - a));
  for (let gone = STEP; gone < long + STEP; gone += STEP) {
    const no = touches({ ra: part(start.ra, to.ra, gone), dec: part(start.dec, to.dec, gone) }, marks, before, may);
    if (no) return no;
  }
  return null;
}

// By hand: null when it may go on for `ahead` degrees the way that it turns, west and north, each -1, 0 or 1.
// { why: 'pole' }: with marks, nobody can say where the right ascension is while it stands on the pole.
export function turning(from, [west, north], marks, before, ahead) {
  if (!marks.length) return null;
  if (from.ra === null) return west ? { why: 'pole' } : null;
  return crosses(from, { ra: from.ra + west * ahead, dec: from.dec - north * ahead * (from.dec < 0 ? -1 : 1) }, marks, before);
}

// Hours until the sky has led it to the limit, or null when it never does: from the east of home it leads away from the mark there.
export function lasts({ ra, dec }, marks, before) {
  const far = ra === null ? Infinity : limit(marks, true, dec) - before - ra;
  return Number.isFinite(far) ? far / 15.041 : null;
}
