// The list of darks: which ones there are, here and at home, and which ones are still to be made. The files and who writes them: docs/darks.md.
// No page in here. A lot is what is equal in camera, iso, seconds, celsius and night; its `count` says how many.

const FIELDS = ['camera', 'iso', 'seconds', 'celsius', 'count', 'night'], TAB = '\t';

export const write = lots => [FIELDS, ...lots.map(lot => FIELDS.map(f => lot[f] ?? ''))].map(line => line.join(TAB) + '\n').join('');

export function parse(words) {
  const [names, ...lines] = words.split('\n').map(line => line.split(TAB));
  return lines.filter(line => line.length === names.length).map(line => {
    const says = Object.fromEntries(names.map((name, i) => [name, line[i]])), number = f => says[f] === '' ? null : Number(says[f]);
    return { camera: says.camera, iso: number('iso'), seconds: number('seconds'), celsius: number('celsius'), count: number('count'), night: says.night };
  });
}

// The seconds that a camera writes are never those that it was asked for: a Canon on B says 120.1.
export const whole = seconds => seconds < 10 ? Math.round(seconds * 10) / 10 : Math.round(seconds);

const like = ({ camera, iso, seconds }) => [camera, iso, seconds].join(TAB);            // the darks that fit a picture, but for the warmth
const same = lot => [like(lot), lot.celsius ?? '', lot.night].join(TAB);

function gather(list, key) {
  const all = new Map();
  for (const one of list) all.has(key(one)) ? all.get(key(one)).push(one) : all.set(key(one), [one]);
  return [...all.values()];
}

// Several lists as one. The same lot in two of them is one lot, with the larger count and not the sum: what is made here is copied home, and then
// Darkroom writes it too; and two phones may have written down the same series.
export function join(...lists) {
  const all = new Map();
  for (const lot of lists.flat()) if (!(all.get(same(lot))?.count >= lot.count)) all.set(same(lot), lot);
  return [...all.values()];
}

// Pictures one by one ({ camera, iso, seconds, celsius, night }) as lots.
export function lots(pictures) {
  return gather(pictures.map(({ camera, iso, seconds, celsius, night }) => ({ camera, iso, seconds: whole(seconds), celsius, count: 1, night })), same)
    .map(some => ({ ...some[0], count: some.length }));
}

// What the pictures need, one entry for each camera, iso and seconds: how many pictures (`count`), their temperatures (`cold` to `warm`, `middle` is
// the one in the middle), the darks that fit (`darks`, by temperature) and by how many degrees the worst of the pictures misses the nearest of
// them (`far`: null without darks, or when nobody knows a temperature). Whether that is too far nobody has measured: the page shows it.
export function needs(pictures, darks) {
  return gather(pictures, like).map(group => {
    const warmth = group.flatMap(lot => Array(lot.count).fill(lot.celsius)).filter(c => c !== null).sort((a, b) => a - b);
    const fit = darks.filter(d => like(d) === like(group[0])).sort((a, b) => a.celsius - b.celsius), known = fit.map(d => d.celsius).filter(c => c !== null);
    const { camera, iso, seconds, night } = group[0];
    return {
      camera, iso, seconds, night, count: group.reduce((sum, lot) => sum + lot.count, 0), cold: warmth[0] ?? null, warm: warmth.at(-1) ?? null, middle: warmth[warmth.length >> 1] ?? null,
      darks: fit, far: warmth.length && known.length ? Math.max(...warmth.map(c => Math.min(...known.map(k => Math.abs(k - c))))) : null,
    };
  });
}

// The darks that were made for a wish: since that night.
export const since = (wish, darks) => darks.filter(d => like(d) === like(wish) && d.night >= wish.night);
// Whether it is fulfilled without a doubt: as many as were wanted, of just that temperature. All others he takes off by hand, with the difference before his eyes.
export const fulfilled = (wish, darks) => since(wish, darks).filter(d => d.celsius === wish.celsius).reduce((sum, d) => sum + d.count, 0) >= wish.count;

// Which of the darks on the telescope the list may not know yet, series by series, from their names alone: `files` as in files.js. A phone that slept when a series
// ended has not written it down; the next page that looks finds it here.
export function unwritten(files, list) {
  const key = ({ night, seconds, iso }) => [night, seconds, iso].join(TAB), sum = {};
  for (const lot of list) sum[key(lot)] = (sum[key(lot)] || 0) + lot.count;
  return gather(files, key).filter(some => some.length > (sum[key(some[0])] || 0));
}
// And what of these lots is new to it.
export const news = (lots, list) => lots.filter(lot => !list.some(l => same(l) === same(lot) && l.count >= lot.count));

// ---- on the telescope

const SHELF = '/darks/', kept = new Map();  // a file is never written again, so it is read once

async function ask(name) {
  const answer = await fetch(SHELF + name, { cache: 'no-store' });
  if (!answer.ok) throw answer.status;
  return answer;  // 204: there is nothing yet
}

async function folder(name) {
  const answer = await ask(name + '/'), files = answer.status === 204 ? [] : (await answer.json()).map(f => `${name}/${f.name}`);
  await Promise.all(files.filter(f => !kept.has(f)).map(async f => kept.set(f, parse(await (await ask(f)).text()))));
  return files.map(f => [f, kept.get(f)]);
}

// { darks, wanted }: all that there are, and the wishes that are open, each with the file it stands in.
export async function load() {
  const [archive, made, wanted] = await Promise.all([ask('archive.txt').then(answer => answer.text()), folder('made'), folder('wanted')]);
  return { darks: join(parse(archive), ...made.map(([, lots]) => lots)), wanted: wanted.flatMap(([file, lots]) => lots.map(lot => ({ ...lot, file }))) };
}

// Always a new file, with a name that nobody else has: there may be other phones, and this page may be an hour old.
export async function add(name, lots) {
  const own = `${new Date().toISOString().replace(/\D/g, '')}-${crypto.getRandomValues(new Uint32Array(1))[0]}`;
  const answer = await fetch(`${SHELF}${name}/${own}.txt`, { method: 'PUT', body: write(lots) });
  if (!answer.ok) throw answer.status;
}

export const forget = wish => fetch(SHELF + wish.file, { method: 'DELETE' });
