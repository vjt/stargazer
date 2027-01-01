// Where the axis of the mount points, from pictures of the stars around the north pole. No page in here.
// A camera that turns with the right ascension takes a picture, is turned, takes another: what does not move, in the camera and on
// the Earth, is the axis. The stars say how the camera looks at the sky, and the clock how the sky stands over the Earth.
import { STARS } from './pole-stars.js';

const { PI, sin, cos, hypot } = Math, RAD = PI / 180;
const NEAR = 3;     // points: a star of the catalogue and one of the picture, this near, may be the same
export const ENOUGH = 7;   // stars that must agree. Two make the guess, and the others agree by chance once in a thousand each (30 stars in
                    // 1280 x 960 points): five more never do, not even in the hundred thousand guesses of a picture.
const FIRST = 14;   // the brightest of a picture, from which the guesses come
const LENS = 0.05;  // how far the true focal length may be from the one that is written on the lens

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const unit = a => { const l = hypot(...a); return a.map(x => x / l); };
const turn = (m, v) => m.map(row => dot(row, v));                                      // a matrix is its three rows
const flip = m => [0, 1, 2].map(i => m.map(row => row[i]));
const times = (a, b) => { const c = flip(b); return a.map(row => c.map(col => dot(row, col))); };
const about = (axis, angle) => { const c = cos(angle), s = sin(angle);
  return axis === 'z' ? [[c, -s, 0], [s, c, 0], [0, 0, 1]] : [[c, 0, s], [0, 1, 0], [-s, 0, c]]; };
export const place = (ra, dec) => [cos(dec) * cos(ra), cos(dec) * sin(ra), sin(dec)];

const days = when => when / 86400000 - 10957.5;  // since noon of 1 January 2000

// The stars as they are seen at a moment: the pole has moved since 2000 (precession, 20" a year, and nutation, up to 9"), and the
// Earth runs under their light (aberration, up to 20"). Left out: their own motion, at most some seconds of arc by now.
export function sky(when) {
  const d = days(when), T = d / 36525, s = RAD / 3600;
  const [zeta, z, theta] = [[2306.2181, 0.30188], [2306.2181, 1.09468], [2004.3109, -0.42665]].map(([a, b]) => (a * T + b * T * T) * s);
  const date = times(times(about('z', z), about('y', -theta)), about('z', zeta));
  const node = (125.04452 - 0.0529537648 * d) * RAD, sun = (280.4665 + 0.98564736 * d) * RAD, tilt = 23.4393 * RAD;
  const long = (-17.2 * sin(node) - 1.32 * sin(2 * sun)) * s, lat = (9.2 * cos(node) + 0.57 * cos(2 * sun)) * s;
  const nods = [[1, -long * cos(tilt), -long * sin(tilt)], [long * cos(tilt), 1, -lat], [long * sin(tilt), lat, 1]];
  const g = (357.528 + 0.9856003 * d) * RAD, l = sun + (1.915 * sin(g) + 0.02 * sin(2 * g)) * RAD;  // where the Sun stands
  const speed = [20.4955 * s * sin(l), -20.4955 * s * cos(l) * cos(tilt), -20.4955 * s * cos(l) * sin(tilt)];
  const now = times(nods, date);
  return STARS.map(([ra, dec]) => unit(turn(now, place(ra * RAD, dec * RAD)).map((x, i) => x + speed[i])));
}

// From the sky to the Earth: x where the meridian crosses the equator, y to the east, z to the pole. `east`: longitude, degrees.
export function earth(when, east) {
  const star = (280.46061837 + 360.98564736629 * days(when) + east) * RAD;
  return about('z', -star);
}

// The eigenvector of the largest eigenvalue of a symmetric matrix (Jacobi).
function largest(m) {
  const n = m.length, a = m.map(row => [...row]), v = a.map((_, i) => a.map((_, j) => +(i === j)));
  for (let round = 0; round < 30; round++) {
    for (let p = 0; p < n; p++) for (let q = p + 1; q < n; q++) {
      if (!a[p][q]) continue;
      const angle = Math.atan2(2 * a[p][q], a[q][q] - a[p][p]) / 2, c = cos(angle), s = sin(angle);
      for (let k = 0; k < n; k++) [a[k][p], a[k][q]] = [c * a[k][p] - s * a[k][q], s * a[k][p] + c * a[k][q]];
      for (let k = 0; k < n; k++) [a[p][k], a[q][k]] = [c * a[p][k] - s * a[q][k], s * a[p][k] + c * a[q][k]];
      for (let k = 0; k < n; k++) [v[k][p], v[k][q]] = [c * v[k][p] - s * v[k][q], s * v[k][p] + c * v[k][q]];
    }
  }
  const best = a.reduce((b, row, i) => row[i] > a[b][b] ? i : b, 0);
  return v.map(row => row[best]);
}

// The turn that brings the second of each pair to the first, as near as it can for all of them (Wahba, by Davenport's way).
function attitude(pairs) {
  const b = [0, 1, 2].map(i => [0, 1, 2].map(j => pairs.reduce((sum, [to, from]) => sum + to[i] * from[j], 0)));
  const trace = b[0][0] + b[1][1] + b[2][2], z = [b[1][2] - b[2][1], b[2][0] - b[0][2], b[0][1] - b[1][0]];
  const k = [0, 1, 2].map(i => [...[0, 1, 2].map(j => b[i][j] + b[j][i] - (i === j ? trace : 0)), z[i]]);
  const [x, y, w, q] = largest([...k, [...z, trace]]);
  return [[q * q + x * x - y * y - w * w, 2 * (x * y + w * q), 2 * (x * w - y * q)],
          [2 * (x * y - w * q), q * q - x * x + y * y - w * w, 2 * (y * w + x * q)],
          [2 * (x * w + y * q), 2 * (y * w - x * q), q * q - x * x - y * y + w * w]];
}

// Of a guess how the camera looks at the sky, { look, focal, mirrored }, the exact answer: { look, focal, mirrored, found, off }, or null
// when fewer than ENOUGH stars agree. `points`, `stars`: see recognise().
export function agreed(points, { width, height }) {
  const seen = points.map(([x, y]) => [x - width / 2, y - height / 2]);
  const ray = ([x, y], f, m) => unit([m * x, y, f]);
  // Which point is near a place of the picture: a table of squares as wide as NEAR, each with the points in it and around it.
  const wide = Math.ceil(width / NEAR) + 2, high = Math.ceil(height / NEAR) + 2, table = Array(wide * high);
  const square = (x, y) => (Math.floor((x + width / 2) / NEAR) + 1) + wide * (Math.floor((y + height / 2) / NEAR) + 1);
  for (const p of seen) for (const i of [-1, 0, 1]) for (const j of [-1, 0, 1]) (table[square(...p) + i + j * wide] ||= []).push(p);
  // The pairs [point, star, points between them] that agree with an answer. It is asked a hundred thousand times.
  function agree({ look: [a, b, c], focal, mirrored }, stars) {
    const pairs = [];
    for (const star of stars) {
      const z = (c[0] * star[0] + c[1] * star[1] + c[2] * star[2]) / focal;
      if (z <= 0) continue;
      const x = mirrored * (a[0] * star[0] + a[1] * star[1] + a[2] * star[2]) / z;
      if (x < -width / 2 || x >= width / 2) continue;
      const y = (b[0] * star[0] + b[1] * star[1] + b[2] * star[2]) / z;
      if (y < -height / 2 || y >= height / 2) continue;
      for (const p of table[square(x, y)] || []) { const off = hypot(p[0] - x, p[1] - y); if (off < NEAR) { pairs.push([p, star, off]); break; } }
    }
    return pairs;
  }

  // All of them together, a few times: the more stars agree, the better the answer, and then more of them do.
  return (best, stars) => {
    let pairs = [];
    for (let k = 0; k < 8; k++) {
      pairs = agree(best, stars);
      if (pairs.length < ENOUGH) return null;
      const { focal, mirrored: m } = best, look = attitude(pairs.map(([p, star]) => [ray(p, focal, m), star]));
      let up = 0, down = 0;
      for (const [p, star] of pairs) {
        const z = dot(look[2], star), x = m * dot(look[0], star) / z, y = dot(look[1], star) / z;
        up += p[0] * x + p[1] * y;
        down += x * x + y * y;
      }
      best = { look, focal: up / down, mirrored: m };
    }
    return { ...best, found: pairs.length, off: Math.sqrt(pairs.reduce((sum, p) => sum + p[2] ** 2, 0) / pairs.length) };
  };
}

// Which stars are in a picture, and so how the camera looks at the sky. `points`: [x, y] of its stars, the brightest first; `lens`:
// the focal length in points. Gives { look, focal, mirrored, found, off } or null: `look` turns a direction of the sky into one of the
// camera (x to the right, y down, z forward), `off` is by how many points the stars are beside their places.
// `known` is an earlier answer of the same camera: it has the same lens and is mirrored in the same way.
export function recognise(points, { width, height, lens, known }, stars) {
  if (points.length < ENOUGH) return null;
  const seen = points.map(([x, y]) => [x - width / 2, y - height / 2]);
  const ray = ([x, y], f, m) => unit([m * x, y, f]);
  const exact = agreed(points, { width, height });

  // Two points of the picture are two stars that are as far from each other. Of the two the angle gives the focal length too.
  const [short, long] = known ? [known.focal * 0.998, known.focal * 1.002] : [lens * (1 - LENS), lens * (1 + LENS)];
  const far = stars.flatMap((a, i) => stars.slice(0, i).map((b, j) => [dot(a, b), i, j])).sort((a, b) => a[0] - b[0]);
  function from(value) {
    let low = 0, up = far.length;
    while (low < up) { const mid = (low + up) >> 1; if (far[mid][0] < value) low = mid + 1; else up = mid; }
    return low;
  }
  const frame = (a, b) => { const n = unit(cross(a, b)); return [a, n, cross(a, n)]; };
  function guess() {
    for (let two = 1; two < Math.min(FIRST, seen.length); two++) for (let one = 0; one < two; one++) {
      const p = seen[one], q = seen[two], angle = f => dot(ray(p, f, 1), ray(q, f, 1));
      for (let n = from(angle(short)), end = angle(long); n < far.length && far[n][0] <= end; n++) {
        let low = short, up = long;
        for (let k = 0; k < 12; k++) { const mid = (low + up) / 2; if (angle(mid) < far[n][0]) low = mid; else up = mid; }
        const focal = (low + up) / 2;
        for (const mirrored of known ? [known.mirrored] : [1, -1]) {
          const camera = flip(frame(ray(p, focal, mirrored), ray(q, focal, mirrored)));
          for (const [a, b] of [[far[n][1], far[n][2]], [far[n][2], far[n][1]]]) {
            const one = { look: times(camera, frame(stars[a], stars[b])), focal, mirrored };
            const found = exact(one, stars);
            if (found) return found;
          }
        }
      }
    }
    return null;
  }
  return guess();
}

// The axis in the camera, from answers at different angles of it: [{ look, ground }], `ground` is what earth() gave for that moment.
// How the camera stands on the Earth changes from one to the other; what the axis does there does not.
// `apart` is how much the camera was turned at most, in degrees: near 0 the axis can be anywhere.
export function axis(answers) {
  const stands = answers.map(({ look, ground }) => times(ground, flip(look)));  // from the camera to the Earth
  const mean = [0, 1, 2].map(i => [0, 1, 2].map(j => stands.reduce((sum, s) => sum + s[i][j], 0) / stands.length));
  const sum = [0, 1, 2].map(() => [0, 0, 0]);
  for (const s of stands) for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) for (let k = 0; k < 3; k++) sum[i][j] -= (s[k][i] - mean[k][i]) * (s[k][j] - mean[k][j]);
  let at = largest(sum);
  if (turn(stands[0], at)[2] < 0) at = at.map(x => -x);  // the end that looks north
  let apart = 0;
  for (const a of stands) for (const b of stands) { const t = times(flip(a), b); apart = Math.max(apart, Math.acos(Math.min(1, (t[0][0] + t[1][1] + t[2][2] - 1) / 2)) / RAD); }
  return { at, apart };
}

// What is wrong now, from one picture: minutes of arc by which the axis has to go up, and to the right for who looks north.
// The stars are where the air bends them to, and so is the pole of this answer: it is the one that a mount must follow.
export function wrong(at, { look, ground }) {
  const [x, y] = turn(times(ground, flip(look)), at);
  return { up: -Math.asin(x) / RAD * 60, right: -Math.asin(y) / RAD * 60 };
}

// Where a direction of the camera is in the picture, in points.
export const spot = ([x, y, z], { focal, mirrored }, { width, height }) => [width / 2 + mirrored * focal * x / z, height / 2 + focal * y / z];
// The pole, as a direction of the camera.
export const pole = ({ look }) => look.map(row => row[2]);
