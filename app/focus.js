// How sharp the guide camera is, from its strongest star, also when that one is so far out of focus that it is a faint disc hundreds of points
// wide. No page in here. A picture is { data, width, height }, as the camera gave it, of 8 or 16 bits.
import { spots } from './spots.js';

const MIDDLE = 1000, FULL = 8191;  // where the sky comes to lie for spots(), two steps for each grain of the noise, and as far as it counts

// A star lights several points together, a hot one is alone: no point counts for more than the third of its neighbours, and then up to three hot
// ones in a heap are gone. A star stays as wide as it is, within a quarter of a point.
export function clean({ data, width, height }) {
  const out = data.slice();
  for (let y = 1; y < height - 1; y++) {
    for (let x = 1, n = y * width + 1; x < width - 1; x++, n++) {
      let a = 0, b = 0, c = 0;
      for (let j = -width; j <= width; j += width) for (let i = -1; i <= 1; i++) {
        const l = data[n + j + i];
        if (l <= c || !i && !j) continue;
        if (l > a) { c = b; b = a; a = l; } else if (l > b) { c = b; b = l; } else c = l;
      }
      if (out[n] > c) out[n] = c;
    }
  }
  // At the edge they have too few neighbours: there the next one in counts.
  for (let x = 0; x < width; x++) { out[x] = out[x + width]; out[out.length - width + x] = out[out.length - 2 * width + x]; }
  for (let n = 0; n < out.length; n += width) { out[n] = out[n + 1]; out[n + width - 1] = out[n + width - 2]; }
  return { data: out, width, height };
}

// The sky and the grain of its noise: the middle value, and how far under it the darker ones are. Between two whole numbers, too.
export function level({ data }) {
  const count = new Uint32Array(65536);
  for (const v of data) count[v]++;
  const part = f => { let sum = 0; for (let v = 0; ; v++) { if (sum + count[v] >= f * data.length) return v - 0.5 + (f * data.length - sum) / count[v]; sum += count[v]; } };
  const sky = part(0.5);
  return { sky, grain: sky - part(0.159) };
}

// The same picture with half the points each way, each of them the mean of four.
export function half({ data, width, height }) {
  const w = width >> 1, h = height >> 1, out = new Float32Array(w * h);
  for (let y = 0; y < h; y++) for (let x = 0, n = 2 * y * width; x < w; x++, n += 2) out[y * w + x] = (data[n] + data[n + 1] + data[n + width] + data[n + width + 1]) / 4;
  return { data: out, width: w, height: h };
}

// { x, y, wide, by } of the strongest star, or null: its place and its width, twice the mean distance of its light from the middle, in points. `picture`
// is already clean. A wide faint star is lost in the noise of single points, and not in the one of large ones: so points of 1, 2, 4... are tried, and
// the star is as large as the ones, `by`, among which it is furthest above the noise.
export function star(picture, { sky, grain }) {
  const { data, width, height } = picture;
  let best = null;
  for (let small = picture, by = 1; Math.min(small.width, small.height) > 32; small = half(small), by *= 2) {  // with two squares of spots() each way
    const units = new Uint16Array(small.data.length);
    for (let i = 0; i < units.length; i++) units[i] = Math.min(FULL, Math.max(0, MIDDLE + Math.round((small.data[i] - sky) * by * 2 / grain)));
    for (const [x, y, , points, sure] of spots({ data: units, width: small.width, height: small.height, full: FULL, least: 2 }, Infinity)) {
      if (sure > (best?.sure || 0)) best = { x: (x + 0.5) * by - 0.5, y: (y + 0.5) * by - 0.5, far: Math.sqrt(points / Math.PI) * by, sure, by };
    }
  }
  if (!best) return null;
  // Its light, out to half as far again as it was seen; the sky under it is the one of a ring around that, without the other stars.
  const { x, y, by } = best, r = 1.5 * best.far + 1, out = 2 * r + 8, inside = [];
  let ring = 0, n = 0, light = 0, moment = 0;
  for (let j = Math.max(0, Math.floor(y - out)); j < Math.min(height, y + out); j++) for (let i = Math.max(0, Math.floor(x - out)); i < Math.min(width, x + out); i++) {
    const d = Math.hypot(i - x, j - y), v = data[j * width + i];
    if (d <= r) inside.push([d, v]); else if (d <= out && v < sky + 5 * grain) { ring += v; n++; }
  }
  for (const [d, v] of inside) { light += v - ring / n; moment += d * (v - ring / n); }
  return { x, y, wide: 2 * moment / light, by };
}

// The picture as INDIGO sends it: a name for the kind, the width, the height, and the points, of which a colour one has three numbers. Null for a kind
// that we do not know.
export function raw(bytes) {
  const [, width, height] = new Uint32Array(bytes, 0, 3), kind = String.fromCharCode(...new Uint8Array(bytes, 0, 4));
  const [Numbers, each] = { RAW1: [Uint8Array, 1], RAW2: [Uint16Array, 1], RAW3: [Uint8Array, 3], RAW6: [Uint16Array, 3] }[kind] || [];
  if (!each) return null;
  const all = new Numbers(bytes, 12, width * height * each);
  return { data: each === 1 ? all : all.filter((_, i) => i % 3 === 1), width, height };  // of a colour one the green
}

// To be looked at: the picture with the sky black and everything that stands out of its noise bright, in points so large that the star stands out; and
// the star alone, enlarged, from the sky to its own brightest point. Both { data, width, height }, from 0 to 255.
export function shown(picture, { sky, grain }, found) {
  const grey = ({ data, ...size }, black, white) => ({ data: Uint8ClampedArray.from(data, v => (v - black) / (white - black) * 255), ...size });
  let small = picture, by = 1;
  while (by < (found?.by || 4)) { small = half(small); by *= 2; }
  const all = grey(small, sky, sky + 10 * grain / by);
  if (!found) return { all };
  let side = 32;
  while (side < 3 * found.wide) side *= 2;
  let near = { data: new Float32Array(side * side).fill(sky), width: side, height: side };
  const x0 = Math.round(found.x) - side / 2, y0 = Math.round(found.y) - side / 2;
  for (let y = Math.max(0, -y0); y < Math.min(side, picture.height - y0); y++) for (let x = Math.max(0, -x0); x < Math.min(side, picture.width - x0); x++) near.data[y * side + x] = picture.data[(y0 + y) * picture.width + x0 + x];
  while (near.width > 128) near = half(near);
  return { all, near: grey(near, sky, near.data.reduce((a, b) => Math.max(a, b))) };
}
