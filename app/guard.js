// What the telescope is not allowed to look at: too low, or near the Sun.
// No page in here and nothing to load: a program on the server can use this file as it is.
//
// Positions are J2000, hours and degrees, as INDIGO wants them. A site is { lat, lon } in degrees,
// east positive. The sums are good to a hundredth of a degree until 2050; refraction is left out.

export const SUN_DISTANCE = 20;  // degrees, not to be switched off

const D = Math.PI / 180;
const days = date => date / 86400000 - 10957.5;  // since 1 January 2000, 12:00 UTC

const vector = (ra, dec) => [Math.cos(dec * D) * Math.cos(ra * 15 * D), Math.cos(dec * D) * Math.sin(ra * 15 * D), Math.sin(dec * D)];
const place = ([x, y, z]) => ({ ra: (Math.atan2(y, x) / D / 15 + 24) % 24, dec: Math.atan2(z, Math.hypot(x, y)) / D });

// Degrees between two places in the sky.
export function distance(a, b) {
  const u = vector(a.ra, a.dec), v = vector(b.ra, b.dec);
  const cross = Math.hypot(u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]);
  return Math.atan2(cross, u[0] * v[0] + u[1] * v[1] + u[2] * v[2]) / D;
}

// The axis of the Earth turns slowly: from J2000 to the sky of that day (Lieske 1977, first terms).
export function today({ ra, dec }, date) {
  const t = days(date) / 36525;
  const zeta = 0.640616 * t * D, z = 0.640616 * t * D, theta = 0.556753 * t * D;
  const [x, y, w] = vector(ra + zeta / D / 15, dec);
  const u = Math.cos(theta) * x - Math.sin(theta) * w, v = Math.sin(theta) * x + Math.cos(theta) * w;
  return place([u * Math.cos(z) - y * Math.sin(z), u * Math.sin(z) + y * Math.cos(z), v]);
}

// Where the Sun is, in the sky of that day (Astronomical Almanac, low precision).
export function sun(date) {
  const n = days(date), g = (357.528 + 0.9856003 * n) * D;
  const lambda = (280.46 + 0.9856474 * n + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * D;
  const tilt = (23.439 - 0.0000004 * n) * D;
  return place([Math.cos(lambda), Math.cos(tilt) * Math.sin(lambda), Math.sin(tilt) * Math.sin(lambda)]);
}

// Sidereal time in hours: the right ascension that is in the south now.
export function sidereal(lon, date) {
  return (((18.697374558 + 24.06570982441908 * days(date) + lon / 15) % 24) + 24) % 24;
}

// Degrees above the horizon, and the direction from north through east. `at` is of that day, not J2000.
export function horizon(at, site, date) {
  const h = (sidereal(site.lon, date) - at.ra) * 15 * D, dec = at.dec * D, lat = site.lat * D;
  return {
    altitude: Math.asin(Math.sin(lat) * Math.sin(dec) + Math.cos(lat) * Math.cos(dec) * Math.cos(h)) / D,
    azimuth: (Math.atan2(-Math.cos(dec) * Math.sin(h), Math.sin(dec) * Math.cos(lat) - Math.cos(dec) * Math.sin(lat) * Math.cos(h)) / D + 360) % 360,
  };
}

// When something in the sky goes under the lowest height: a Date, in the past if it is there already, or null when it never does.
export function sinks(target, site, date, lowest) {
  const at = today(target, date), dec = at.dec * D, lat = site.lat * D;
  const cosine = (Math.sin(lowest * D) - Math.sin(lat) * Math.sin(dec)) / (Math.cos(lat) * Math.cos(dec));
  if (!(Math.abs(cosine) < 1)) return null;
  const west = (sidereal(site.lon, date) - at.ra + 36) % 24 - 12;  // hours past the south, from -12 to 12
  return new Date(+date + (Math.acos(cosine) / D / 15 - west) / 1.00273791 * 3600000);
}

// How a place stands to what is forbidden: degrees from the Sun, and above the horizon.
export const looks = (target, site, date) => seen(today(target, date), site, date);
const seen = (at, site, date) => ({ away: distance(at, sun(date)), altitude: horizon(at, site, date).altitude });

const good = (x, least, most) => typeof x === 'number' && x >= least && x <= most;  // NaN is neither
const sited = site => site && good(site.lat, -90, 90) && good(site.lon, -180, 360);

// null when the telescope may look there, or the reason why not:
//   { why: 'target' }                     that is not a place in the sky
//   { why: 'site' }                       without a site nobody knows where the horizon is
//   { why: 'sun', distance }              less than SUN_DISTANCE from the Sun, day or night
//   { why: 'low', altitude, lowest }      under the horizon, or under the lowest altitude that was chosen
// `from`, what looks() said where the telescope was: whoever is in a forbidden place already may leave it, and go no deeper.
export function refusal(target, site, date, lowest, from) {
  if (!target || !good(target.ra, 0, 24) || !good(target.dec, -90, 90)) return { why: 'target' };
  if (!sited(site)) return { why: 'site' };
  return forbidden(looks(target, site, date), lowest, from);
}
function forbidden({ away, altitude }, lowest, from) {
  const least = good(lowest, 0, 90) ? lowest : 0;
  if (!(away >= Math.min(SUN_DISTANCE, from?.away ?? SUN_DISTANCE))) return { why: 'sun', distance: away };
  if (!(altitude >= Math.min(least, from?.altitude ?? least))) return { why: 'low', altitude, lowest: least };
  return null;
}

// ---- the way there. Both axes of a mount begin together and are equally fast, and the shorter one ends first (measured on a StarGO,
// 2.4 degrees a second each, docs/findings.md). So the telescope goes askew first and then along one axis.
// A mount on a pier has two ways to a place, the second one over the pole with the tube turned round. It takes that one when the tube is on
// the wrong side of the pier for the place: east of it for what is in the west, as INDIGO calls the sides. On its own side it stays there.

const STEP = 0.5;  // degrees between two places that are looked at: as wide as the Moon
const NEEDS = h => h < 0 ? 'WEST' : 'EAST';  // the side of the pier for an hour angle

const axes = (place, site, date) => { const { ra, dec } = today(place, date); return [((sidereal(site.lon, date) - ra + 36) % 24 - 12) * 15, dec]; };

// One step past the pole is on the other side of it.
export const fold = ([h, d]) => d > 90 ? [h + 180, 180 - d] : d < -90 ? [h + 180, -180 - d] : [h, d];

function* run([h, d], [toH, toD]) {
  const long = Math.max(Math.abs(toH - h), Math.abs(toD - d)), part = (from, to, gone) => from + Math.sign(to - from) * Math.min(gone, Math.abs(to - from));
  for (let gone = 0; gone < long;) {
    gone += STEP;
    yield [part(h, toH, gone), part(d, toD, gone)];
  }
}

function ways(from, to, side) {
  const [h, d] = to, over = [h > from[0] ? h - 180 : h + 180, 180 - d];
  return side === NEEDS(h) ? [to] : [to, over];
}

// null when the telescope may go from one place to the other, or the first reason why not: as in refusal(), and { way: true } when it is
// not the place itself. Or { why: 'lost' }: nobody knows where it is. `side`: 'EAST' or 'WEST', where the mount says that its tube is.
export function way(from, to, side, site, date, lowest) {
  const no = refusal(to, site, date, lowest);
  if (no) return no;
  if (refusal(from, site, date, 0)?.why === 'target') return { why: 'lost' };
  const start = looks(from, site, date), here = axes(from, site, date), lst = sidereal(site.lon, date);
  for (const end of ways(here, axes(to, site, date), side)) {
    for (const [h, d] of run(here, end)) {
      const [hour, dec] = fold([h, d]);
      const no = forbidden(seen({ ra: ((lst - hour / 15) % 24 + 24) % 24, dec }, site, date), lowest, start);
      if (no) return { ...no, way: true };
    }
  }
  return null;
}

// For a way that is refused: the one of these places from which it is allowed, and to which one may go from here. The shortest, or null.
export function via(from, to, side, places, site, date, lowest) {
  const far = (a, b) => { const [h, d] = axes(a, site, date), [j, e] = axes(b, site, date); return Math.max(Math.abs(h - j), Math.abs(d - e)); };
  return places.map(place => [far(from, place) + far(place, to), place]).sort((a, b) => a[0] - b[0])
    .find(([, place]) => !way(from, place, side, site, date, lowest) && !way(place, to, NEEDS(axes(place, site, date)[0]), site, date, lowest))?.[1] || null;
}

// By hand: null when the telescope may go on from `place` the way that it turns, west and north, each -1, 0 or 1. Everywhere that is allowed,
// and in a forbidden place only on the way out.
export function onward(place, [west, north], site, date, lowest) {
  const no = refusal(place, site, date, lowest);
  if (!no || no.why === 'target' || no.why === 'site') return no;
  const { ra, dec } = today(place, date), d = dec + north * STEP, over = Math.abs(d) > 90;  // over the pole it comes down on the other side
  const next = { ra: (ra - west * STEP / 15 + (over ? 12 : 0) + 24) % 24, dec: over ? Math.sign(d) * 180 - d : d };
  return forbidden(seen(next, site, date), lowest, seen({ ra, dec }, site, date));
}
