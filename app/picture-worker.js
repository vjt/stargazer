// Gets a picture from INDIGO in a thread of its own: millions of points must not hold up the finger on STOP. Gives back a
// small one, as wide as the screen, with the size that the true one has, and its stars if somebody wants them.
import { stars } from './shift.js';

const MOST = 4e6;  // points in which to look for stars; and a phone (iOS) refuses to hold more than 16 million in one piece

onmessage = async ({ data: { path, wide, look } }) => {
  try {
    const answer = await fetch(path);
    if (!answer.ok) throw answer.status;  // INDIGO goes on offering a picture that it has thrown away
    const jpeg = await answer.blob(), [width, height] = size(new DataView(await jpeg.arrayBuffer()));
    const scaled = scale => createImageBitmap(jpeg, { resizeWidth: Math.round(width * scale), resizeHeight: Math.round(height * scale), resizeQuality: 'medium' });
    const picture = await scaled(Math.min(1, wide / width));
    const found = look && find(await scaled(Math.min(1, Math.sqrt(MOST / (width * height)))), width);
    postMessage({ picture, width, height, stars: found }, [picture]);
  } catch (why) {
    postMessage({ why: String(why) });
  }
};

// A JPEG has its size in the block that begins with FF C0, FF C1 or FF C2: length, bits, height, width.
function size(jpeg) {
  for (let i = 2; ; i += 2 + jpeg.getUint16(i + 2)) {
    if (jpeg.getUint16(i) >= 0xffc0 && jpeg.getUint16(i) <= 0xffc2) return [jpeg.getUint16(i + 7), jpeg.getUint16(i + 5)];
  }
}

function find(picture, trueWidth) {
  const { width, height } = picture, ink = new OffscreenCanvas(width, height).getContext('2d', { willReadFrequently: true });
  ink.drawImage(picture, 0, 0);
  picture.close();
  const dots = ink.getImageData(0, 0, width, height).data, data = new Uint8Array(width * height);
  for (let i = 0; i < data.length; i++) data[i] = dots[4 * i + 1];
  return stars({ data, width, height }).map(([x, y]) => [x * trueWidth / width, y * trueWidth / width]);
}
