// What the night allows: when it is dark, where the Moon is and how much light it makes, when an object stands well, and how much of the
// sky an eyepiece or a camera sees. Only sums, no page: tests/night.test.js holds them against JPL's Horizons.
import { distance, horizon, sun, today } from './guard.js';

const D = Math.PI / 180, STEP = 10;  // minutes between two looks at the sky
const days = date => date / 86400000 - 10957.5;  // since 1 January 2000, 12:00 UTC

// The Moon in the sky of that day, seen from the middle of the Earth (Meeus, Astronomical Algorithms, chapter 47: its largest terms).
// Good to a few minutes of arc. `lit` is the part of its disc that shines, `phase` the angle between Sun and Earth as seen from it.
export function moon(date) {
  const t = days(date) / 36525, of = (a, b) => (a + b * t) * D;
  const L = of(218.3164477, 481267.88123421), E = of(297.8501921, 445267.1114034), S = of(357.5291092, 35999.0502909);
  const M = of(134.9633964, 477198.8675055), F = of(93.272095, 483202.0175233), sum = terms => terms.reduce((all, [size, angle]) => all + size * Math.sin(angle), 0) * D;
  const lon = L + sum([[6.288774, M], [1.274027, 2 * E - M], [0.658314, 2 * E], [0.213618, 2 * M], [-0.185116, S], [-0.114332, 2 * F], [0.058793, 2 * E - 2 * M],
    [0.057066, 2 * E - S - M], [0.053322, 2 * E + M], [0.045758, 2 * E - S], [-0.040923, S - M], [-0.03472, E], [-0.030383, S + M]]);
  const lat = sum([[5.128122, F], [0.280602, M + F], [0.277693, M - F], [0.173237, 2 * E - F], [0.055413, 2 * E - M + F], [0.046271, 2 * E - M - F], [0.032573, 2 * E + F]]);
  const tilt = (23.439 - 0.0000004 * days(date)) * D, [x, y, z] = [Math.cos(lat) * Math.cos(lon), Math.cos(lat) * Math.sin(lon), Math.sin(lat)];
  const v = y * Math.cos(tilt) - z * Math.sin(tilt), w = y * Math.sin(tilt) + z * Math.cos(tilt);
  const at = { ra: (Math.atan2(v, x) / D / 15 + 24) % 24, dec: Math.asin(w) / D };
  const phase = 180 - distance(at, sun(date));
  return { ...at, phase, lit: (1 + Math.cos(phase * D)) / 2 };
}

// How high it stands for somebody on the ground: up to a degree lower than from the middle of the Earth.
export function moonHeight(at, site, date) {
  const seen = horizon(at, site, date);
  return { ...seen, altitude: seen.altitude - 0.95 * Math.cos(seen.altitude * D) };
}

// The night that goes on, or the next one: { from, to, deep, steps, rises, sets }. It is dark when the Sun is 18 degrees under the horizon; where
// that never happens, 12, and `deep` is false; null where not even that. Of the Moon: when it comes up or goes down while it is dark.
export function night(site, now) {
  const noon = new Date(+now);  // the noon of this place that was last
  noon.setTime(+now - (((+now / 3600000 + site.lon / 15 - 12) % 24) + 24) % 24 * 3600000);
  const all = Array.from({ length: 24 * 60 / STEP }, (_, i) => new Date(+noon + i * STEP * 60000)).map(date => {
    const at = moon(date);
    return { date, sun: horizon(sun(date), site, date).altitude, moon: { ...at, altitude: moonHeight(at, site, date).altitude } };
  });
  for (const depth of [-18, -12]) {
    const steps = all.filter(s => s.sun < depth);
    if (!steps.length) continue;
    if (steps.at(-1).date < now) return night(site, new Date(+noon + 25 * 3600000));  // it is morning already
    const turn = up => steps.find((s, i) => i && s.moon.altitude > 0 === up && steps[i - 1].moon.altitude > 0 !== up)?.date;
    return { from: steps[0].date, to: steps.at(-1).date, deep: depth === -18, steps, rises: turn(true), sets: turn(false) };
  }
  return null;
}

// ---- how bright the sky itself is, in magnitudes per square second of arc: the larger, the darker

const LOST = 0.2;  // magnitudes that the air takes away straight up
const through = altitude => 1 / (Math.sin(altitude * D) + 0.15 * (altitude + 3.885) ** -1.253);  // how much air (Kasten 1965)
const glow = magnitude => 34.08 * Math.exp(20.7233 - 0.92104 * magnitude), magnitude = glow => (20.7233 - Math.log(glow / 34.08)) / 0.92104;

// Krisciunas and Schaefer, "A model of the brightness of moonlight" (1991). `dark` is the sky of this place straight up, without the Moon.
export function sky(at, altitude, light, dark) {
  const air = through(altitude), faint = 10 ** (-0.4 * LOST * (air - 1)) * air * glow(dark);
  if (light.altitude <= 0) return magnitude(faint);
  const far = Math.max(5, distance(at, light));
  const shine = 10 ** (-0.4 * (3.84 + 0.026 * light.phase + 4e-9 * light.phase ** 4));
  const spread = 10 ** 5.36 * (1.06 + Math.cos(far * D) ** 2) + 10 ** (6.15 - far / 40);
  return magnitude(faint + spread * shine * 10 ** (-0.4 * LOST * through(light.altitude)) * (1 - 10 ** (-0.4 * LOST * air)));
}

// ---- what is worth looking at. Everything is weighed in magnitudes, so that it can be summed

export const HIGH = 30;  // degrees: lower than that one looks through twice as much air as straight up, or more
const POINTS = '*', CLUSTERS = ['OpC', 'GlC', 'Cl*', 'As*'];
const spread = o => !o.type?.startsWith(POINTS) && !o.moves && !CLUSTERS.includes(o.type);  // nebulae and galaxies

// What the air and the light of the sky take from an object. What spreads its own light loses for an eye as much as the sky gains; single
// stars, and everything in a picture, lose half of that: there the noise counts, and it grows with the root. Planets and pairs of stars lose nothing.
function lost(o, at, altitude, light, { dark, camera }) {
  const share = o.moves || o.type?.startsWith(POINTS) ? 0 : spread(o) && !camera ? 1 : 0.5;
  return LOST * through(altitude) + (share && share * (dark - sky(at, altitude, light, dark)));
}

// When it stands well from `now` on: { best: { date, altitude, azimuth, lost }, from, to }, or null when it does not. It stands well when it is
// high, and not more than a magnitude worse than at its best: the Moon ends the good time of a galaxy, not the one of a planet.
export function chance(o, site, { steps }, now, sky) {
  const still = today(o, now), seen = steps.filter(s => s.date > now - STEP * 60000).map(s => {
    const at = o.id === 'Moon' ? s.moon : still, { altitude, azimuth } = o.id === 'Moon' ? { ...horizon(at, site, s.date), altitude: s.moon.altitude } : horizon(at, site, s.date);
    return { date: s.date, altitude, azimuth, lost: altitude >= HIGH ? lost(o, at, altitude, s.moon, sky) : Infinity };
  });
  const best = seen.reduce((a, b) => b.lost < a.lost ? b : a, { lost: Infinity });
  if (best.lost === Infinity) return null;
  let from = seen.indexOf(best), to = from;
  while (seen[from - 1]?.lost <= best.lost + 1) from--;
  while (seen[to + 1]?.lost <= best.lost + 1) to++;
  return { best, from: seen[from].date, to: seen[to].date, already: from === 0 };
}

// How bright a square second of arc of it is, on the average; null when nobody knows.
const surface = o => o.mag === null || !o.size ? null : o.mag + 2.5 * Math.log10(Math.PI / 4 * o.size * (o.small || o.size) * 3600);

// The `most` objects that are worth the most tonight, each with its chance. `fame` is how often people look an object up: nothing that is in a
// catalogue says that M 42 is a wonder and M 39 is not. `sky` is { dark, camera, field }: how dark the place is, whether a camera looks,
// and the short side of what is seen, in minutes of arc, when it is known.
export function tonight(objects, site, night, now, sky, most = 15) {
  return objects.map(o => {
    const good = chance(o, site, night, now, sky);
    if (!good) return null;
    let worth = 2.5 * Math.log10(o.fame) - good.best.lost;
    if (spread(o)) {
      const bright = surface(o);
      if (bright === null && !sky.camera) return null;  // nobody could measure it by eye: it is for a camera
      worth -= (bright === null ? 2 : Math.max(0, bright - sky.dark)) * (sky.camera ? 0.5 : 1);
    }
    const size = o.pair ? o.pair[0] / 60 : o.size;  // of two stars it is the room between them that must show
    if (sky.field && size) {
      const fills = Math.log2(size / sky.field);
      worth -= sky.camera ? Math.abs(fills + 1.5) / 2 : Math.max(0, fills);  // in a picture a third of the short side is right; an eye changes the eyepiece
    }
    return { object: o, worth, ...good };
  }).filter(Boolean).sort((a, b) => b.worth - a.worth).slice(0, most);
}

// ---- what a telescope sees with something behind it

// `tube` { aperture, focal } in millimetres, `factor` of a Barlow or a reducer, and an `eyepiece` { focal, field, stop } or a `camera` { width, height, pixel }.
// The field of an eyepiece is known best from the diameter of its stop (mm), else from the apparent one that is written on it (degrees).
// In minutes of arc: { width, height, round }, and { power, pupil } of an eyepiece, or `scale` of a camera, seconds of arc for each point.
export function view({ tube, factor = 1, eyepiece, camera }) {
  const focal = tube.focal * factor, angle = mm => 2 * Math.atan(mm / 2 / focal) / D * 60;
  if (camera) return { width: angle(camera.width * camera.pixel / 1000), height: angle(camera.height * camera.pixel / 1000), scale: angle(camera.pixel / 1000) * 60 };
  const power = focal / eyepiece.focal, wide = eyepiece.stop ? angle(eyepiece.stop) : eyepiece.field / power * 60;
  return { width: wide, height: wide, round: true, power, pupil: tube.aperture / power };
}
