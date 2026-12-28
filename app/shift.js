// How far the stars have moved from one picture to another. This is what the guider cannot see: a tube that bends, a field
// that turns. No page in here. A picture is { data, width, height }, the light of each point from 0 to 255.

const MOST = 30;   // stars, the brightest
const NEAR = 1.5;  // points: two stars that moved by the same way, within this on both sides, agree

// The brightest points that are higher than all those around them, and wider than one: a dead point of the sensor is not a
// star, it is in the same place in every picture and would always say that nothing moved.
export function stars({ data, width, height }) {
  const found = [], at = (x, y) => data[y * width + x];
  for (let y = 3; y < height - 3; y++) {
    for (let x = 3; x < width - 3; x++) {
      const v = at(x, y);
      if (v < at(x - 1, y) || v < at(x, y - 1) || v < at(x - 1, y - 1) || v < at(x + 1, y - 1) || v <= at(x + 1, y) || v <= at(x, y + 1) || v <= at(x + 1, y + 1) || v <= at(x - 1, y + 1)) continue;
      let edge = 0, light = 0, sx = 0, sy = 0;
      for (let k = -3; k <= 3; k++) edge += at(x + k, y - 3) + at(x + k, y + 3) + at(x - 3, y + k) + at(x + 3, y + k);
      edge /= 28;
      for (let j = -2; j <= 2; j++) for (let i = -2; i <= 2; i++) { const w = Math.max(0, at(x + i, y + j) - edge); light += w; sx += w * i; sy += w * j; }
      if (light > 2 * (v - edge)) found.push([x + sx / light, y + sy / light, light]);
    }
  }
  return found.sort((a, b) => b[2] - a[2]).slice(0, MOST).map(([x, y]) => [x, y]);
}

// Points by which the second list of stars is moved from the first, or null when they do not agree on one answer.
// Every pair of stars proposes a movement; the true one is proposed by many, the others by chance.
export function shift(first, second) {
  const pairs = first.flatMap(([a, b]) => second.map(([x, y]) => [x - a, y - b]));
  let most = 0, best = [];
  for (const one of pairs) {  // up to 900 times 900
    let friends = 0;
    for (const p of pairs) if (Math.abs(p[0] - one[0]) < NEAR && Math.abs(p[1] - one[1]) < NEAR) friends++;
    if (friends > most) { most = friends; best = one; }
  }
  best = pairs.filter(p => Math.abs(p[0] - best[0]) < NEAR && Math.abs(p[1] - best[1]) < NEAR);
  if (!best.length || best.length < Math.min(first.length, second.length) / 2) return null;
  const middle = i => best.map(p => p[i]).sort((a, b) => a - b)[best.length >> 1];
  return Math.hypot(middle(0), middle(1));
}
