// The stars of a picture, the brightest first, with all the light that each has: [[x, y, light]]. No page in here. A picture is
// { data, width, height }, the light of each point from 0 to 255. shift.js looks for small round ones, to measure how they moved; here a
// star may be a disc burnt white, because which are the brightest has to be true.
const BLOCK = 32;  // points: the sky behind is taken from squares of this side, each large enough to have more sky than stars
const SURE = 5;    // times the noise: by chance, one point in three millions is as bright

export function spots({ data, width, height }, most) {
  // The sky: the middle value of each square, and how much its points differ from it.
  const across = Math.ceil(width / BLOCK), down = Math.ceil(height / BLOCK), sky = new Float32Array(across * down), noise = [];
  for (let j = 0; j < down; j++) for (let i = 0; i < across; i++) {
    const count = new Uint32Array(256), y1 = Math.min(height, (j + 1) * BLOCK), x1 = Math.min(width, (i + 1) * BLOCK);
    let all = 0;
    for (let y = j * BLOCK; y < y1; y++) for (let x = i * BLOCK; x < x1; x++) { count[data[y * width + x]]++; all++; }
    const part = f => { let sum = 0; for (let v = 0; v < 256; v++) { if (sum + count[v] >= f * all) return v - 0.5 + (f * all - sum) / count[v]; sum += count[v]; } };
    sky[j * across + i] = part(0.5);
    noise.push(sky[j * across + i] - part(0.159));  // below the middle there are no stars
  }
  const grain = noise.sort((a, b) => a - b)[noise.length >> 1], limit = SURE * Math.max(grain, 0.5);  // not less than the steps of the numbers
  // Above the sky, with a straight line from the middle of a square to the next.
  const over = new Float32Array(width * height);
  for (let y = 0; y < height; y++) {
    const v = Math.min(down - 1, Math.max(0, (y + 0.5) / BLOCK - 0.5)), j = Math.min(down - 2, Math.floor(v)), b = v - j;
    for (let x = 0; x < width; x++) {
      const u = Math.min(across - 1, Math.max(0, (x + 0.5) / BLOCK - 0.5)), i = Math.min(across - 2, Math.floor(u)), a = u - i, n = j * across + i;
      over[y * width + x] = data[y * width + x] - (1 - b) * ((1 - a) * sky[n] + a * sky[n + 1]) - b * ((1 - a) * sky[n + across] + a * sky[n + across + 1]);
    }
  }
  // What hangs together is one star.
  const found = [], open = [];
  for (let first = 0; first < over.length; first++) {
    if (over[first] < limit) continue;
    let light = 0, sx = 0, sy = 0, points = 0;
    for (open.push(first), light = 0; open.length;) {
      const n = open.pop(), l = over[n];
      if (l < limit) continue;
      const x = n % width, y = (n - x) / width;
      over[n] = 0; light += l; sx += l * x; sy += l * y; points++;
      for (let j = y && -1; j <= 1 && y + j < height; j++) for (let i = x && -1; i <= 1 && x + i < width; i++) if (over[n + j * width + i] >= limit) open.push(n + j * width + i);
    }
    if (points > 1) found.push([sx / light, sy / light, light]);  // a single point is the sensor's
  }
  return found.sort((a, b) => b[2] - a[2]).slice(0, most);
}
