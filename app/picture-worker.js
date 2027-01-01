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

let latest = 0;
onmessage = async ({ data: { path, wide, look, sky } }) => {
  const mine = ++latest;
  try {
    const answer = await fetch(path);
    if (!answer.ok) throw answer.status;  // INDIGO goes on offering a picture that it has thrown away
    const jpeg = await answer.blob(), bytes = await jpeg.arrayBuffer(), dark = raw(bytes);
    if (dark) { const seen = focus(dark, wide); return postMessage(seen, [seen.picture]); }
    const [width, height] = size(new DataView(bytes));
    const scaled = scale => createImageBitmap(jpeg, { resizeWidth: Math.round(width * scale), resizeHeight: Math.round(height * scale), resizeQuality: 'medium' });
    const picture = await scaled(Math.min(1, wide / width));
    const found = look && find(await scaled(Math.min(1, Math.sqrt(MOST / (width * height)))), width);
    postMessage({ picture, width, height, stars: found }, [picture]);
    if (sky) postMessage({ where: await where(await scaled(Math.min(1, Math.sqrt(FEW / (width * height)))), width, sky, () => mine === latest) });
  } catch (why) {
    postMessage({ why: String(why) });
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

// A JPEG has its size in the block that begins with FF C0, FF C1 or FF C2: length, bits, height, width.
function size(jpeg) {
  for (let i = 2; ; i += 2 + jpeg.getUint16(i + 2)) {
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
// it has got, in degrees: { search }. Gives { ra, dec, turn, lens, mirrored, look, focal },
// or { blind: how many stars it saw, enough: whether those could do }, { poor: true } without the faint stars, or null when it could not look or nobody wants it any more.
const SETS = ['sky/data/stars/', 'stars/'];
const around = catalogue(SETS, async (set, path) => { const answer = await fetch(set + path); if (answer.ok) return new Uint8Array(await answer.arrayBuffer()); if (answer.status !== 404) throw answer.status; return null; });
async function where(picture, trueWidth, { at, width: dots, tries }, wanted) {
  try {
    if (!(await fetch('stars/properties')).ok) return { poor: true };
    const seen = light(picture), { width, height } = seen, points = spots(seen, 40), part = width / dots;
    const go = async (step, away) => {
      if (step % 32 === 0) await new Promise(done => setTimeout(done));  // so that it hears of the next picture
      if (step % 32 === 0 && wanted()) postMessage({ search: away * 180 / Math.PI });
      return wanted();
    };
    for (const { lens, far, ...how } of tries) {
      const found = points.length && await solve(points, { width, height, lens: lens * part, ...how }, place(at.ra * Math.PI / 12, at.dec * Math.PI / 180), far, around, go);
      if (!wanted()) return null;
      if (!found) continue;
      const [x, y, z] = found.look[2], scale = trueWidth / width;
      return { ra: (Math.atan2(y, x) * 12 / Math.PI + 24) % 24, dec: Math.asin(z) * 180 / Math.PI, turn: found.turn, lens: found.focal / part, mirrored: found.mirrored, look: found.look, focal: found.focal * scale };
    }
    return { blind: points.length, enough: points.length >= ENOUGH };
  } catch {
    return null;
  }
}
