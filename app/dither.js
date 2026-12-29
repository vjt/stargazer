// Dithering: between two pictures the stars are moved a little, on purpose. What the sensor does wrong stays where it is, so it is spread
// out when the pictures are added up. When it is worth its time, how often and how far: docs/app.md, "Dithering". No page in here.

export const PATTERN = 0.1;  // what the sensor does wrong in every picture alike, against the noise of one picture. A guess: nobody has measured it
const POINTS = 3;            // of the main camera: around a dead point the colours are mixed from it
const STILL = 5;             // pictures of the guider, INDIGO's own number

// One dither, for INDIGO's guider: `far`, how far at most, in points of its camera; `pictures`, on how many of them the star has to stand still;
// `most`, the seconds after which INDIGO gives up; and about how many seconds it takes. A large jump does not count for INDIGO, so it can say that
// the star stands still while it is still on its way: `pictures` has room for the longest way, from one corner to the other, with a pulse after each.
// The sizes of a point are arc seconds, 0 when nobody knows. The speed is the one at the equator, and 0 without a calibration.
export function one({ EXPOSURE: { value: exposure }, MAX_PULSE: { value: pulse }, SPEED_RA: { value: speed } }, guide, camera, dec) {
  const far = Math.min(15, POINTS * (guide && camera ? camera / guide : 1)), step = Math.abs(speed) * pulse * Math.cos(dec * Math.PI / 180);
  const way = step ? 2 * far / step : 0, pictures = Math.min(50, STILL + Math.ceil(way));
  return { far, pictures, most: Math.min(300, 2 * pictures * (exposure + pulse)), seconds: pictures * exposure + Math.min(way / 2, pictures) * pulse };
}

// For a series: whether it is done (his wish, or else only when the series is long), after how many pictures each time, how many times, and the
// seconds that it takes in all.
export function plan(count, seconds, cost, wish) {
  const best = Math.max(1, Math.round(Math.sqrt(cost / seconds) / PATTERN)), on = wish ?? count > 2 * best;
  const every = Math.min(best, Math.ceil(count / 2)), times = on ? Math.ceil(count / every) - 1 : 0;
  return { on, every, times, seconds: times * cost };
}
