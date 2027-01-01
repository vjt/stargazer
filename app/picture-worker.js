// Gets a picture from INDIGO in a thread of its own: millions of points must not hold up the finger on STOP. Gives back a
// small one, as wide as the screen, with the size that the true one has, and its stars if somebody wants them. Then, if somebody asks, where in the sky it is.
// Of a raw one, as the guide camera gives it, it finds how sharp it is instead, and shows its strongest star enlarged in a corner.
import { ENOUGH, place } from './axis.js';
import { clean, level, raw, shown, star } from './focus.js';
import { stars } from './shift.js';
import { catalogue, solve } from './solve.js';
import { spots } from './spots.js';

const MOST = 4e6;  // points in which to look for stars; and a phone (iOS) refuses to hold more than 16 million in one piece
const FEW = 1.5e6;  // enough for the bright ones: with these all the 67 pictures of the owner were recognised

// All that it says has the `when` of the picture of which it speaks: first how much of it has come, { got, all }, in bytes, `all` 0 when the server does not say it.
// A message without a `path`: it may go on, see where(); with `drop` nobody wants the picture any more.
let last = new AbortController(), goOn = () => {};
onmessage = async ({ data: { path, when, wide, look, sky, drop } }) => {
  if (drop) last.abort();
  if (!path) return goOn();
  last.abort();  // nobody wants to know any more where the one before looks
  goOn();
  const { signal } = last = new AbortController(), say = (what, ...more) => postMessage({ when, ...what }, ...more);
  try {
    const answer = await fetch(path, { signal });
    if (!answer.ok) throw answer.status;  // INDIGO goes on offering a picture that it has thrown away
    const bytes = await whole(answer, say), dark = raw(bytes);
    if (dark) { const seen = focus(dark, wide); return say(seen, [seen.picture]); }
    const [width, height] = size(new DataView(bytes)), jpeg = new Blob([bytes]);
    const scaled = scale => createImageBitmap(jpeg, { resizeWidth: Math.round(width * scale), resizeHeight: Math.round(height * scale), resizeQuality: 'medium' });
    const picture = await scaled(Math.min(1, wide / width));
    const found = look && find(await scaled(Math.min(1, Math.sqrt(MOST / (width * height)))), width);
    say({ picture, width, height, stars: found, id: new Uint8Array(bytes).reduce((sum, byte) => sum * 31 + byte | 0, 0) }, [picture]);  // the same picture, offered again, has the same `id`
    const at = sky && await where(await scaled(Math.min(1, Math.sqrt(FEW / (width * height)))), width, sky, signal, say);
    if (at && !signal.aborted) say({ where: at });
  } catch (why) {
    if (!signal.aborted) say({ why: String(why) });  // one that nobody wants may be asked for again meanwhile, and that one is not lost
  }
};

function focus(picture, wide) {
  const { width, height } = picture, clear = clean(picture), noise = level(clear), found = star(clear, noise), { all, near } = shown(clear, noise, found);
  const paper = new OffscreenCanvas(wide, Math.round(wide * height / width)), ink = paper.getContext('2d');
  const draw = ({ data, width, height }, ...where) => {
    const small = new OffscreenCanvas(width, height), dots = new ImageData(width, height);
    for (let i = 0; i < data.length; i++) dots.data.set([data[i], data[i], data[i], 255], 4 * i);
    small.getContext('2d').putImageData(dots, 0, 0);
    ink.drawImage(small, ...where);
  };
  draw(all, 0, 0, paper.width, paper.height);
  if (near) {  // in the corner that is furthest from it
    const side = paper.height * 0.45, x = found.x < width / 2 ? paper.width - side : 0, y = found.y < height / 2 ? paper.height - side : 0;
    draw(near, x, y, side, side);
    ink.strokeStyle = '#999';
    ink.lineWidth = 3;
    ink.strokeRect(x, y, side, side);
  }
  return { picture: paper.transferToImageBitmap(), width, height, stars: found };
}

async function whole(answer, say) {
  const all = Number(answer.headers.get('Content-Length')), parts = [], body = answer.body.getReader();
  let got = 0;
  for (;;) {
    say({ got, all });
    const { done, value } = await body.read();
    if (done) return new Blob(parts).arrayBuffer();
    parts.push(value);
    got += value.length;
  }
}

// A JPEG has its size in the block that begins with FF C0, FF C1 or FF C2: length, bits, height, width. In one before it, FF E1 and "Exif", a camera
// writes how it was held, and the browser would turn the picture: here it lies as on the sensor, always, and the word goes.
function size(jpeg) {
  for (let i = 2; ; i += 2 + jpeg.getUint16(i + 2)) {
    if (jpeg.getUint16(i) === 0xffe1) jpeg.setUint32(i + 4, 0);
    if (jpeg.getUint16(i) >= 0xffc0 && jpeg.getUint16(i) <= 0xffc2) return [jpeg.getUint16(i + 7), jpeg.getUint16(i + 5)];
  }
}

function light(picture) {
  const { width, height } = picture, ink = new OffscreenCanvas(width, height).getContext('2d', { willReadFrequently: true });
  ink.drawImage(picture, 0, 0);
  picture.close();
  const dots = ink.getImageData(0, 0, width, height).data, data = new Uint8Array(width * height);
  for (let i = 0; i < data.length; i++) data[i] = dots[4 * i + 1];
  return { data, width, height };
}
function find(picture, trueWidth) {
  const seen = light(picture);
  return stars(seen).map(([x, y]) => [x * trueWidth / seen.width, y * trueWidth / seen.width]);
}

// Where the picture looks. `sky`: { at, width, tries }: the place where the mount thinks it is, how many points the camera has side by side (its JPEG may have
// fewer), and what to try, one after the other: { lens, loose, sides, thorough, far }, see solve.js, the lens in points of the camera. Says how far
// it has got, in degrees: { search }; a try that `waits` goes on only when it is told so, each time. Gives { ra, dec, turn, lens, mirrored, look, focal },
// or { blind: how many stars it saw, enough: whether those could do }, { poor: true } without the faint stars, { cut } when the stars did not come.
const SETS = ['sky/data/stars/', 'stars/'];
const around = catalogue(SETS, async (set, path) => { const answer = await fetch(set + path); if (answer.ok) return new Uint8Array(await answer.arrayBuffer()); if (answer.status !== 404) throw answer.status; return null; });
async function where(picture, trueWidth, { at, width: dots, tries }, signal, say) {
  try {
    if (!(await fetch('stars/properties', { signal })).ok) return { poor: true };
    const seen = light(picture), { width, height } = seen, points = spots(seen, 40), part = width / dots;
    if (points.length < ENOUGH) return { blind: points.length };
    for (const { lens, far, waits, ...how } of tries) {
      const go = async (step, away) => {
        if (step % 32 === 0) {
          say({ search: away * 180 / Math.PI });
          await new Promise(done => { if (waits) goOn = done; else setTimeout(done); });  // and it hears of the next picture
        }
        return !signal.aborted;
      };
      const found = await solve(points, { width, height, lens: lens * part, ...how }, place(at.ra * Math.PI / 12, at.dec * Math.PI / 180), far, around, go);
      if (signal.aborted) break;
      if (!found) continue;
      const [x, y, z] = found.look[2], scale = trueWidth / width;
      return { ra: (Math.atan2(y, x) * 12 / Math.PI + 24) % 24, dec: Math.asin(z) * 180 / Math.PI, turn: found.turn, lens: found.focal / part, mirrored: found.mirrored, look: found.look, focal: found.focal * scale };
    }
    return { blind: points.length, enough: true };
  } catch (why) {
    return { cut: String(why) };
  }
}
