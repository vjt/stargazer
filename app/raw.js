// What a raw picture says of itself: the camera, ISO, seconds, the temperature of the sensor; and how bright it is, and where. No page in here.
// It reads a CR2 of Canon, and the FITS that INDIGO writes for any other camera. `bytes(at, n)` gives a DataView of n bytes of the file, as soon as
// they are there: of a CR2 of the 6D the words need the first 2 kB, the light the first 1 to 11 MB, 3 as a rule. The file has 19 and more.

// { camera, iso, seconds, celsius }, the last one null when the file does not say it. Null for a file that we do not know.
export async function read(bytes) {
  const make = await maker(bytes);
  return make && make.words(bytes);
}

async function maker(bytes) {
  return { 0x49492a00: CANON, 0x53494d50: FITS }[(await bytes(0, 4)).getUint32(0)];  // "II*", "SIMP"
}

// ---- Canon: a TIFF, with the small byte first. Its third directory has a small picture, three colours with 16 bits, as the sensor saw them:
// no curve, only each colour times a number. The large JPEG in the same file lies: docs/findings.md, "How bright a raw picture is"

const FULL = 13629;  // of the green in the small picture, where the sensor is full. MEASURED on a 6D at ISO 100, where all flats are made

const CANON = {
  async words(bytes) {
    const { all: main } = await first(bytes), { all: exif } = await directory(bytes, main[0x8769].value), { all: maker } = await directory(bytes, exif[0x927c].value);
    const time = await bytes(exif[0x829a].value, 8), shot = await bytes(maker[4].value, 26);
    return {
      camera: letters(await bytes(main[0x110].value, main[0x110].count)), iso: exif[0x8827].value,
      seconds: time.getUint32(0, true) / time.getUint32(4, true), celsius: shot.getUint16(24, true) - 128,
    };
  },
  async picture(bytes) {
    const second = await directory(bytes, (await first(bytes)).next), { all: small } = await directory(bytes, second.next);
    return { at: small[0x111].value, width: small[0x100].value, height: small[0x101].value, step: 6, green: 2, little: true, black: 2048, full: FULL };
  },
};
const first = async bytes => directory(bytes, (await bytes(4, 4)).getUint32(0, true));

async function directory(bytes, at) {
  const n = (await bytes(at, 2)).getUint16(0, true), list = await bytes(at + 2, 12 * n + 4), all = {};
  for (let i = 0; i < 12 * n; i += 12) {
    const short = list.getUint16(i + 2, true) === 3, count = list.getUint32(i + 4, true);
    all[list.getUint16(i, true)] = { count, value: short && count === 1 ? list.getUint16(i + 8, true) : list.getUint32(i + 8, true) };
  }
  return { all, next: list.getUint32(12 * n, true) };
}

const letters = view => new TextDecoder('latin1').decode(view).replace(/\0.*$/s, '').trim();

// ---- FITS: blocks of 2880 bytes with a word every 80, then the points, 16 bits with their sign, the large byte first

const FITS = {
  async words(bytes) {
    const { says } = await head(bytes), celsius = says['CCD-TEMP'];
    return { camera: says.INSTRUME, iso: Number(says.GAIN || 0), seconds: Number(says.EXPTIME), celsius: celsius === undefined ? null : Math.round(celsius) };
  },
  async picture(bytes) {
    const { says, at } = await head(bytes);
    if (says.BITPIX !== '16' || says.NAXIS !== '2') throw 'not 16 bits';
    return { at, width: Number(says.NAXIS1), height: Number(says.NAXIS2), step: 2, green: 0, zero: Number(says.BZERO || 0), black: 0, full: 65535 };
  },
};

async function head(bytes) {
  const says = {};
  for (let at = 0; ; at += 2880) {
    const lines = letters(await bytes(at, 2880)).match(/.{1,80}/gs);
    for (const line of lines) if (line[8] === '=') says[line.slice(0, 8).trim()] = line.slice(9).split(line.includes("'") ? "'" : '/')[line.includes("'") ? 1 : 0].trim();
    if (lines.some(line => /^END *$/.test(line))) return { says, at: at + 2880 };
  }
}

// ---- how bright, and where: the picture in SIDE x SIDE parts, of each one the mean and how uncertain the grain makes it. `level`: how full the
// sensor is in the middle of the picture, 1 is full

const SIDE = 9, MIDDLE = [30, 31, 32, 39, 40, 41, 48, 49, 50], CORNERS = [0, 8, 72, 80];

export async function light(bytes) {
  const { at, width, height, step, green, little, zero, black, full } = await (await maker(bytes)).picture(bytes);
  const view = await bytes(at, width * height * step), sum = new Float64Array(SIDE * SIDE), square = new Float64Array(SIDE * SIDE), count = new Float64Array(SIDE * SIDE);
  for (let y = 0, i = green; y < height; y++) for (let x = 0; x < width; x++, i += step) {
    const part = Math.floor(y * SIDE / height) * SIDE + Math.floor(x * SIDE / width), v = (zero === undefined ? view.getUint16(i, little) : view.getInt16(i, little) + zero) - black;
    sum[part] += v;
    square[part] += v * v;
    count[part]++;
  }
  const parts = [...sum].map((s, i) => s / count[i]), errors = parts.map((mean, i) => Math.sqrt(Math.max(0, square[i] / count[i] - mean * mean) / count[i]));
  return { level: middle(parts) / (full - black), parts, errors };
}
const middle = parts => MIDDLE.reduce((sum, i) => sum + parts[i], 0) / MIDDLE.length;

// Whether light came through the telescope, that is: whether the cap is off. A telescope gives its middle more light than any of its corners; the
// warmth of a sensor does not, it glows from the edges. "More" is what the grain does not do by itself: three times its error.
export const lit = ({ parts, errors }) => CORNERS.every(i => middle(parts) - parts[i] > 3 * Math.hypot(errors[i], ...MIDDLE.map(m => errors[m] / MIDDLE.length)));

// By which part of itself the light changes from one edge to the other, along the line on which it changes most. Without the outermost parts,
// where the telescope itself takes light away, and not on all sides alike.
export function slope({ parts }) {
  let sum = 0, across = 0, down = 0, far = 0;
  for (let y = 1; y < SIDE - 1; y++) for (let x = 1; x < SIDE - 1; x++) {
    const v = parts[y * SIDE + x], dx = x - (SIDE - 1) / 2, dy = y - (SIDE - 1) / 2;
    sum += v;
    across += v * dx;
    down += v * dy;
    far += dx * dx;
  }
  return Math.hypot(across, down) / far * SIDE / (sum / (SIDE - 2) ** 2);
}
