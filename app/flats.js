// The exposure of a flat, and whether its light is even. No page in here. Where the numbers come from: docs/app.md, "Flats".

export const ISO = 100;
const HALF = 0.5;             // how full the sensor should be: far from its grain and far from its end
export const EVEN = 0.085;    // MEASURED: 192 good flats of one night change by 5 to 8.4% from one edge to the other, 87 that were lit from one side by 33 to 38%

// The times of a shutter, a third of a stop apart. None is shorter than 1/200 s: there the curtain begins to leave a mark (MEASURED: 1.5% at 1/400 s).
const SHORTEST = 1 / 200, LONGEST = 30, STEP = 2 ** (1 / 3);
const TIMES = [30, 25, 20, 15, 13, 10, 8, 6, 5, 4, 3.2, 2.5, 2, 1.6, 1.3, 1, 0.8, 0.6, 0.5, 0.4, 0.3, ...[4, 5, 6, 8, 10, 13, 15, 20, 25, 30, 40, 50, 60, 80, 100, 125, 160, 200].map(n => 1 / n)];

// { seconds, item } for each time that can be used. A Canon has its own list (DSLR_SHUTTER: the labels are "1/200s", "0.5s", "Bulb").
export function times(shutter) {
  const own = Object.entries(shutter).map(([item, { label }]) => [item, label?.match(/^(1\/)?([\d.]+)s$/)]).filter(([, says]) => says)
    .map(([item, [, part, n]]) => ({ item, seconds: part ? 1 / n : Number(n) }));
  return (own.length ? own : TIMES.map(seconds => ({ seconds }))).filter(t => t.seconds >= SHORTEST && t.seconds <= LONGEST);
}

// The time for the next flat, after one of `seconds` that made the sensor `level` full. It is the right one already when it is the same again.
// 'bright' or 'dark' when it would have to be shorter, or longer, than any that can be used.
export function next(times, seconds, level) {
  const wanted = seconds * HALF / Math.max(level, 1e-6), off = t => Math.abs(Math.log(t.seconds / wanted));
  const best = times.reduce((a, b) => off(b) < off(a) ? b : a);
  return off(best) < Math.log(STEP) ? best : wanted < best.seconds ? 'bright' : 'dark';
}
