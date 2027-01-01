// Where a picture of the sky looks, and how the camera is turned: its stars are found again among those of the tiles that the sky
// of the app draws (docker/sky, docker/stars). No page in here.
import { agreed, place, unit } from './axis.js';

const { PI, cos, sin, hypot } = Math, dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
// How many of the brightest stars of the picture make the guesses, and among how many of the catalogue, for each picture that the sky has room for.
// A few do nearly always. The thorough way finds the rest, and takes thirty times as long.
const QUICK = [6, 10], THOROUGH = [14, 30];
const ROUGH = 0.004;  // how far a guess from two stars may be wrong, for each point of distance: the sky is taken as flat there, and the two stars are not measured better
const KEPT = 300;     // tiles that stay in memory, the last used ones: a search through the whole sky opens thousands
const SOME = 5;       // stars that must be near their places before all of them are counted
// Seven stars that agree (axis.js) are only a guess: 2 of 82 small pictures (800 x 600) of nothing had them, and so had true pictures that were given a wrong focal length,
// with the right place and a wrong lens. So a guess is counted again among fainter stars, DEEPER of them for each point of the picture, and PART of the points must agree.
// MEASURED, 60 true pictures of 40 points, each with nine focal lengths from 20% too short to 20% too long: of a right guess 23 points agree or more, of a wrong one 11 or
// fewer. PART is 16 of 40: as many times more than the one as it is less than the other. With half of these fainter stars it was 15 against 9; with two or three times as
// many the gap grows little, and there are more tiles to get.
const DEEPER = 1.5, PART = 0.4;

// ---- the stars

// HEALPix, nested: the middle of a tile. Nothing of the tile is farther from it than 1.07 / 2^order (checked in tests/solve.test.js).
const ROWS = [2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4], TURNS = [1, 3, 5, 7, 0, 2, 4, 6, 1, 3, 5, 7];
export function middle(order, pix) {
  const side = 2 ** order, face = Math.floor(pix / side ** 2);
  let x = 0, y = 0;
  for (let bit = 0; bit < order; bit++) { x |= (Math.floor(pix / 4 ** bit) & 1) << bit; y |= (Math.floor(pix / 4 ** bit / 2) & 1) << bit; }
  const row = ROWS[face] * side - x - y - 1, cap = row < side ? row : row > 3 * side ? 4 * side - row : 0, ring = cap || side;
  const z = cap ? (1 - (cap / side) ** 2 / 3) * (row < side ? 1 : -1) : (2 * side - row) * 2 / 3 / side;
  const half = cap ? 0 : (row - side) & 1, along = (TURNS[face] * ring + x - y + 1 + half) / 2, angle = (along - (half + 1) / 2) * PI / 2 / ring, r = Math.sqrt(1 - z * z);
  return [r * cos(angle), r * sin(angle), z];
}

// A tile of stars (EPH, version 2, of Stellarium): { children, stars: [[x, y, z, magnitude]] }.
export async function tile(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength), word = at => String.fromCharCode(...bytes.subarray(at, at + 4)).replace(/\0+$/, '');
  let children = 0, stars = [];
  for (let at = 8; at < bytes.length; at += 12 + view.getInt32(at + 4, true)) {
    const from = at + 8, size = view.getInt32(at + 4, true);
    if (word(at) === 'JSON') children = JSON.parse(new TextDecoder().decode(bytes.subarray(from, from + size))).children_mask;
    if (word(at) !== 'STAR') continue;
    const [wide, columns, rows] = [16, 20, 24].map(n => view.getInt32(from + n, true)), start = {};
    for (let c = 0; c < columns; c++) start[word(from + 28 + 20 * c)] = view.getInt32(from + 40 + 20 * c, true);
    const packed = bytes.subarray(from + 36 + 20 * columns, from + size);
    const raw = new Uint8Array(await new Response(new Blob([packed]).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer());
    const four = new DataView(new ArrayBuffer(4));  // the first bytes of all rows, then the second ones: so they pack better
    const number = (name, row) => { for (let k = 0; k < 4; k++) four.setUint8(k, raw[(start[name] + k) * rows + row]); return four.getFloat32(0, true); };
    stars = Array.from({ length: rows }, (_, row) => [...place(number('ra', row), number('de', row)), number('vmag', row)]);
  }
  return { children, stars };
}

// The first star of a list, from south to north, that is not farther south than `z`.
function after(stars, z) {
  let low = 0, up = stars.length;
  while (low < up) { const mid = (low + up) >> 1; if (stars[mid][2] < z) low = mid + 1; else up = mid; }
  return low;
}

// The brightest stars around a place, the brightest first. `get(set, path)` gives the bytes of a tile or null, `sets` are the sets of tiles.
export function catalogue(sets, get) {
  const had = new Map(), middles = new Map();
  const center = (order, pix) => { const key = 4 ** (order + 1) + pix; if (!middles.has(key)) middles.set(key, middle(order, pix)); return middles.get(key); };
  const one = (set, order, pix) => {
    const path = `Norder${order}/Dir${Math.floor(pix / 10000) * 10000}/Npix${pix}.eph`, key = set + path;
    const it = had.get(key) || get(set, path).then(bytes => bytes ? tile(bytes) : { children: 0, stars: [] }).then(({ children, stars }) =>
      ({ children, stars: stars.sort((a, b) => a[2] - b[2]), faintest: stars.reduce((most, s) => Math.max(most, s[3]), -99) })).catch(why => { had.delete(key); throw why; });
    had.delete(key);
    had.set(key, it);  // the last one of the list
    if (had.size > KEPT) had.delete(had.keys().next().value);
    return it;
  };
  return async function around(at, radius, many) {
    const near = cos(radius), reach = Array.from({ length: 12 }, (_, order) => cos(Math.min(PI, radius + 1.07 / 2 ** order))), touches = (order, pix) => dot(center(order, pix), at) > reach[order];
    let found = [], open = sets.flatMap(set => Array.from({ length: 12 }, (_, pix) => [set, 0, pix])).filter(([, order, pix]) => touches(order, pix));
    const waiting = [];  // tiles with children: [the faintest star of their own, the children]. All stars of the children are fainter.
    for (;;) {
      await Promise.all(open.map(async ([set, order, pix]) => {
        const { children, stars, faintest } = await one(set, order, pix);
        for (let n = after(stars, at[2] - radius); n < stars.length && stars[n][2] < at[2] + radius; n++) if (dot(stars[n], at) > near) found.push(stars[n]);
        const below = [0, 1, 2, 3].filter(n => children >> n & 1).map(n => [set, order + 1, 4 * pix + n]).filter(([, o, p]) => touches(o, p));
        if (below.length) waiting.push([faintest, below]);
      }));
      found.sort((a, b) => a[3] - b[3]);
      const last = found.length < many ? 99 : found[many - 1][3];
      open = [];
      for (let n = waiting.length - 1; n >= 0; n--) if (waiting[n][0] < last) open.push(...waiting.splice(n, 1)[0][1]);
      if (!open.length) return found.slice(0, many);
    }
  };
}

// ---- the picture

// Where to look, one after the other: circles around the place where the telescope thinks it is, each `step` farther.
export function* places(at, step, far) {
  yield at;
  const side = unit(Math.abs(at[2]) < 0.9 ? [-at[1], at[0], 0] : [0, -at[2], at[1]]), up = [at[1] * side[2] - at[2] * side[1], at[2] * side[0] - at[0] * side[2], at[0] * side[1] - at[1] * side[0]];
  for (let away = step; away <= far; away += step) {
    const many = Math.max(1, Math.round(2 * PI * sin(away) / step));
    for (let n = 0; n < many; n++) {
      const a = 2 * PI * n / many;
      yield [0, 1, 2].map(i => at[i] * cos(away) + sin(away) * (side[i] * cos(a) + up[i] * sin(a)));
    }
  }
}

// One place of the sky: does the picture show it? `points`: [x, y] of its stars, the brightest first; `short`, `long`: between what the
// focal length is, in points; `sides`: 1 for a picture that is not mirrored, -1 for one that is, both when it is not known.
// The sky around the place is laid flat; of two stars of the picture and two of the sky, as far from each other, follows where all the others are.
function* guesses(points, { width, height, short, long, sides, first }, at, stars, accept) {
  const east = unit([-at[1], at[0], 0]), north = [-at[2] * east[1], at[2] * east[0], at[0] * east[1] - at[1] * east[0]];
  const flat = stars.map(s => { const z = s[0] * at[0] + s[1] * at[1] + s[2] * at[2]; return [(s[0] * east[0] + s[1] * east[1]) / z, (s[0] * north[0] + s[1] * north[1] + s[2] * north[2]) / z]; });
  const seen = points.map(([x, y]) => [x - width / 2, height / 2 - y]), wide = hypot(width, height);
  const near = 1.5 * ROUGH * wide / 2 / short;  // a star may be this far beside its place
  const table = new Map(), square = (x, y) => Math.floor(x / near) * 65536 + Math.floor(y / near);
  flat.forEach((s, n) => { for (const i of [-1, 0, 1]) for (const j of [-1, 0, 1]) { const key = (Math.floor(s[0] / near) + i) * 65536 + Math.floor(s[1] / near) + j; table.has(key) ? table.get(key).push(n) : table.set(key, [n]); } });
  const pairs = [];
  for (let a = 1; a < flat.length; a++) for (let b = 0; b < a; b++) { const d = hypot(flat[a][0] - flat[b][0], flat[a][1] - flat[b][1]); if (d * short < wide) pairs.push([d, a, b]); }
  pairs.sort((a, b) => a[0] - b[0]);
  const from = value => { let low = 0, up = pairs.length; while (low < up) { const mid = (low + up) >> 1; if (pairs[mid][0] < value) low = mid + 1; else up = mid; } return low; };

  for (let two = 1; two < Math.min(first, seen.length); two++) for (let one = 0; one < two; one++) {
    const p = seen[one], q = seen[two], dx = q[0] - p[0], dy = q[1] - p[1], apart = dx * dx + dy * dy;
    if (apart < (wide / 10) ** 2) continue;  // two stars that touch say nothing of the angle
    for (let n = from(Math.sqrt(apart) / long), end = Math.sqrt(apart) / short; n < pairs.length && pairs[n][0] <= end; n++) {
      for (const [a, b] of [[flat[pairs[n][1]], flat[pairs[n][2]]], [flat[pairs[n][2]], flat[pairs[n][1]]]]) for (const mirrored of sides) {
        const side = -mirrored;  // who looks at the sky has the east on the left
        // sky = first + (c, s) times the way from the first point, as complex numbers; mirrored: of the point seen in a mirror
        const ex = b[0] - a[0], ey = b[1] - a[1], mx = side * dx, c = (ex * mx + ey * dy) / apart, s = (ey * mx - ex * dy) / apart;
        let hits = 2;
        for (let k = 0; k < seen.length && hits + seen.length - k > SOME; k++) {
          if (k === one || k === two) continue;
          const x = side * (seen[k][0] - p[0]), y = seen[k][1] - p[1], u = a[0] + c * x - s * y, v = a[1] + s * x + c * y, there = table.get(square(u, v));
          if (there && there.some(i => hypot(flat[i][0] - u, flat[i][1] - v) < near)) hits++;
          if (k === 9 && hits === 2) break;  // the bright ones are in the catalogue if any is
        }
        if (hits < SOME) continue;
        // as axis.js has it: rows are right, down and forward in the sky
        const size = hypot(c, s), to = (x, y) => { const u = a[0] + c * side * (x - p[0]) - s * (y - p[1]), v = a[1] + s * side * (x - p[0]) + c * (y - p[1]); return [0, 1, 2].map(i => at[i] + u * east[i] + v * north[i]); };
        const middle = to(0, 0), forward = unit(middle);
        const dir = (x, y) => { const d = to(x, y).map((e, i) => e - middle[i]), along = d[0] * forward[0] + d[1] * forward[1] + d[2] * forward[2]; return unit(d.map((e, i) => e - along * forward[i])); };  // across the view, not in the flat sky
        const right = dir(mirrored, 0), down = dir(0, -1);
        const found = accept({ look: [right, down, forward], focal: 1 / size, mirrored });
        if (found) yield found;
      }
    }
  }
}

// How the camera is turned: the angle from the top of the picture to the north, in radians, to the west: as the hands of a clock go for who looks at the sky.
const turned = ({ look: [right, down, at] }) => { const up = [0, 1, 2].map(i => (i === 2) - at[2] * at[i]); return Math.atan2(dot(right, up), -dot(down, up)); };

// The whole of it. `lens`: the focal length in points, `loose`: by what part of it it may be wrong; `far`: radians, how far from `at` to look.
// `sides`: see above. Gives what axis.js `recognise` gives, `turn`, and `steps`, or null. Before each place it asks whether the answer is still
// `wanted`, and says which place it is and how far from `at`.
export async function solve(points, { width, height, lens, loose = 0.05, sides = [1, -1], thorough = false }, at, far, around, wanted = () => true) {
  const half = hypot(width, height) / 2 / lens, exact = agreed(points, { width, height }), [first, per] = thorough ? THOROUGH : QUICK;
  const frame = { width, height, short: lens * (1 - loose), long: lens * (1 + loose), sides, first }, many = Math.round(per * PI * (1.5 * half) ** 2 / (width * height / lens ** 2));
  const corner = hypot(width, height) / 2, deep = Math.round(points.length * DEEPER * PI * corner ** 2 / (width * height));
  let steps = 0;
  for (const place of places(at, 0.8 * half, far)) {
    if (!await wanted(steps++, Math.acos(Math.min(1, dot(place, at))))) return null;
    const stars = await around(place, 1.5 * half, many);
    for (const guess of guesses(points, frame, place, stars, one => exact(one, stars))) {
      const found = exact(guess, await around(guess.look[2], corner / guess.focal, deep));
      if (found?.found >= PART * points.length) return { ...found, turn: turned(found), steps };
    }
  }
  return null;
}
