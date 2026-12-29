// One picture, large: two fingers bring it nearer, one touch puts the raw frame in its place, and two sliders stretch it anew while one looks.
import { text, number } from './text.js';
import { stretch, paint, sky } from './stretch.js';

export const $ = id => document.getElementById(id);
export const make = (tag, more = {}, ...inside) => { const e = Object.assign(document.createElement(tag), more); e.append(...inside.filter(x => x)); return e; };

const stage = $('stage'), sheet = $('sheet'), whole = $('whole'), near = $('near'), black = $('black'), middle = $('middle');
let p = null, ask = null, side = 'after';
let came = false;  // from another place on this page: the way back leads there
addEventListener('hashchange', () => { came = true; });
let box = { x: 0, y: 0, w: 0 };  // where the picture lies on the stage, and how wide
let trial = null;  // another stretch: { black, middle, levels: of each side, kept: he wants it, it is being made }
$('close').ariaLabel = text.close;
$('blackword').textContent = text.black;
$('middleword').textContent = text.middle;

// ---- where it lies

const size = () => p.told?.size || [3, 2];  // one that was finished before there was this page does not say it
const fit = () => Math.min(stage.clientWidth, stage.clientHeight * size()[0] / size()[1]);
const wide = w => Math.min(Math.max(w, fit()), Math.max(fit(), size()[0] * 4 / devicePixelRatio));  // as near as 4 points of the screen for one of the picture
const inside = (at, length, room) => length <= room ? (room - length) / 2 : Math.min(0, Math.max(room - length, at));

function place() {
  const [w, h] = size();
  box.w = wide(box.w);
  box.x = inside(box.x, box.w, stage.clientWidth);
  box.y = inside(box.y, box.w * h / w, stage.clientHeight);
  Object.assign(sheet.style, { left: `${box.x}px`, top: `${box.y}px`, width: `${box.w}px`, height: `${box.w * h / w}px` });
}

function zoom(more, from, to) {
  const old = box.w;
  box.w = wide(old * more);
  box.x = to.x - (from.x - box.x) * box.w / old;
  box.y = to.y - (from.y - box.y) * box.w / old;
  place();
}

const fingers = new Map();
function spot() {
  const all = [...fingers.values()], mean = k => all.reduce((sum, f) => sum + f[k], 0) / all.length, r = stage.getBoundingClientRect();
  return { x: mean(0) - r.left, y: mean(1) - r.top, far: all.length > 1 ? Math.hypot(all[0][0] - all[1][0], all[0][1] - all[1][1]) : 1 };
}
stage.onpointerdown = e => { stage.setPointerCapture(e.pointerId); fingers.set(e.pointerId, [e.clientX, e.clientY]); };
stage.onpointermove = e => {
  if (!fingers.has(e.pointerId)) return;
  const was = spot();
  fingers.set(e.pointerId, [e.clientX, e.clientY]);
  const now = spot();
  zoom(now.far / was.far, was, now);
};
stage.onpointerup = stage.onpointercancel = e => { fingers.delete(e.pointerId); if (!fingers.size) closer(); };
let still;
stage.addEventListener('wheel', e => {
  e.preventDefault();
  const r = stage.getBoundingClientRect(), at = { x: e.clientX - r.left, y: e.clientY - r.top };
  zoom(2 ** (-e.deltaY / 300), at, at);
  clearTimeout(still);
  still = setTimeout(closer, 200);
}, { passive: false });
new ResizeObserver(() => { if (p) { place(); closer(); } }).observe(stage);

// ---- the finished picture and the raw frame

async function load(which, name, small) {
  const slot = $(which), url = `pictures/${p.id}/${name}.jpg?${p.made}`;
  if (slot.dataset.id !== String(p.id)) slot.replaceChildren(make('img', { src: `pictures/${p.id}/${small}.jpg?${p.made}`, alt: '' }));  // something at once
  slot.dataset.id = p.id;
  if (slot.dataset.url === url) return;
  slot.dataset.url = url;
  const image = make('img', { src: url, alt: '' });
  await image.decode().catch(() => {});
  if (slot.dataset.url !== url) return;
  slot.replaceChildren(image);  // the one from before stays until this one can be seen
  if (which === 'after' && trial?.kept) leave();
}

function turn(to) {
  side = to;
  $('after').hidden = side !== 'after';
  $('before').hidden = side !== 'before';
  $('side').hidden = side !== 'before';
  $('side').textContent = text.sides[side];
  if (side === 'before') load('before', 'before', 'before-small');
  if (trial) look();
  buttons();
}

// ---- another stretch

const points = async (of, ask = '') => {
  const r = await fetch(`pictures/${p.id}/${of === 'after' ? 'clean' : 'before'}.points?${ask}v=${p.made}`);
  if (!r.ok) throw new Error(r.status);
  return r.arrayBuffer();
};

// Real points of the picture, every step-th of them, never a mean of some: the stretch of a mean is not the mean of the stretch.
async function part(canvas, x, y, w, h, step) {
  const [width] = size(), mine = canvas.mine = {}, of = side;
  const codes = new Uint16Array(await points(of, `x=${x}&y=${y}&w=${w}&h=${h}&step=${step}&`));
  if (canvas.mine !== mine || !trial) return;
  canvas.width = Math.ceil(w / step);
  canvas.height = Math.ceil(h / step);
  Object.assign(canvas, { codes, of, image: new ImageData(canvas.width, canvas.height) });
  Object.assign(canvas.style, { left: `${x / width * 100}%`, top: `${y / size()[1] * 100}%`, width: `${canvas.width * step / width * 100}%`, height: `${canvas.height * step / size()[1] * 100}%` });
  draw();
}

const step = width => Math.max(1, Math.round(size()[0] / (width * devicePixelRatio)));  // about one point of the picture for one of the screen

// After the fingers have gone: what is on the stage now, as fine as the screen is.
function closer() {
  if (!trial) return;
  near.mine = null;
  if (step(box.w) === step(fit())) { near.codes = null; near.hidden = true; return; }
  const [w] = size(), k = w / box.w, x = Math.max(0, Math.floor(-box.x * k)), y = Math.max(0, Math.floor(-box.y * k));
  part(near, x, y, Math.min(w, Math.ceil((stage.clientWidth - box.x) * k)) - x, Math.min(size()[1], Math.ceil((stage.clientHeight - box.y) * k)) - y, step(box.w)).catch(() => {});
}

async function look() {
  const mine = trial, of = side;
  try {
    for (const which of ['after', of]) mine.levels[which] ||= new Uint32Array(await points(which));
    mine.sky = sky(mine.levels.after);
  } catch { return; }
  if (trial !== mine || side !== of) return;
  sliders();
  draw();
  part(whole, 0, 0, ...size(), step(fit())).catch(() => {});
  closer();
}

function draw() {
  if (!trial?.levels[side]) return;
  const how = stretch(trial.levels[side], trial.black, trial.middle);
  for (const canvas of [whole, near]) {
    canvas.hidden = !canvas.codes || canvas.of !== side;
    if (canvas.hidden) continue;
    paint(canvas.codes, canvas.image.data, how);
    canvas.getContext('2d').putImageData(canvas.image, 0, 0);
  }
}

// Black: from nothing to twice the sky, which is in the middle. The middle of the stretch: from 0.5, no stretch at all, in equal ratios, with the measured one half way.
// Six digits: another one is less than the page can show.
const six = ([low, mid]) => ({ black: Number(low.toFixed(6)), middle: Math.max(1e-6, Number(mid.toFixed(6))) });
const is = other => trial.black === other.black && trial.middle === other.middle;
function sliders() {
  black.value = trial.black / (2 * trial.sky);
  middle.value = Math.log(trial.middle / 0.5) / Math.log(4 * p.measured[1] ** 2);
  numbers();
}
function numbers() {
  $('blackvalue').textContent = number(trial.black, 4);
  $('middlevalue').textContent = number(trial.middle, 4);
  $('whose').textContent = is(six(p.measured)) ? text.mine : text.his;
}
let frame = 0;
black.oninput = middle.oninput = e => {
  const now = six([black.value * 2 * trial.sky, 0.5 * (4 * p.measured[1] ** 2) ** middle.value]);
  if (e.target === black) trial.black = now.black; else trial.middle = now.middle;
  numbers();
  frame ||= requestAnimationFrame(() => { frame = 0; draw(); });
};

function adjust() {
  trial = { ...six(p.said.stretch || p.measured), levels: {} };
  $('sliders').hidden = false;
  look();
  buttons();
}

function leave() {
  trial = null;
  for (const canvas of [whole, near]) Object.assign(canvas, { codes: null, mine: null, hidden: true });
  $('sliders').hidden = true;
  buttons();
}

function keep() {
  if (is(six(p.told.stretch))) return leave();  // it is so already
  trial.kept = true;  // what he sees stays until the new picture is there
  $('sliders').hidden = true;
  order(is(six(p.measured)) ? 'measured' : `stretch?low=${trial.black}&mid=${trial.middle}`);
}

// ---- what can be done with it

async function order(what) {
  const r = await fetch(`pictures/${p.id}/${what}`, { method: 'POST' }).catch(() => ({ ok: false }));
  await ask();
  if (!r.ok) $('state').textContent = text.refused;
}

function buttons() {
  const t = p.told || {}, busy = trial && !trial.kept, other = side === 'after' ? 'before' : 'after', done = p.state === 'done' && t.stretch;
  const all = [
    p.made && t.stretch && !t.notes.includes('no before') && [text[other], () => turn(other), busy ? '' : 'main'],
    busy && [text.keep, keep, 'main'],
    busy && [text.measured, () => { Object.assign(trial, six(p.measured)); sliders(); draw(); }],
    busy && [text.drop, leave],
    !busy && done && [text.adjust, adjust],
    !busy && ['done', 'failed'].includes(p.state) && [text.again, () => order('again')],
    !busy && p.made && p.state !== 'thrown' && [p.said.published ? text.unpublish : text.publish, () => order(p.said.published ? 'unpublish' : 'publish')],
    !busy && (p.state === 'thrown' ? [text.back, () => order('back')] : [text.throw, async () => { await order('throw'); close(); }]),
  ].filter(Boolean);
  const words = all.map(a => a[0]).join();
  if ($('acts').dataset.words !== words) {  // the same buttons stay under the finger
    $('acts').dataset.words = words;
    $('acts').replaceChildren(...all.map(([word, , className = '']) => make('button', { className }, word)), !busy && (p.made || p.state === 'failed') ? make('a', { target: '_blank' }, text.log) : '');
  }
  all.forEach(([, press], i) => { $('acts').children[i].onclick = press; });
  if (!busy && $('acts').lastChild?.tagName === 'A') $('acts').lastChild.href = `pictures/${p.id}/log.txt`;
}

function close() {
  if (came) history.back(); else location.hash = '';
}
$('close').onclick = close;

export function show(picture, state, again) {
  const fresh = !p || p.id !== picture.id, made = !fresh && p.made !== picture.made;
  p = picture;
  ask = again;
  $('view').hidden = false;
  document.body.classList.add('open');
  $('name').textContent = p.object;
  $('state').textContent = [state, p.said.published && p.state !== 'thrown' && text.published, p.said.stretch && text.his, p.made && !p.told?.size && p.state === 'done' && text.older].filter(Boolean).map(words => words.replace(/\.?$/, '.')).join(' ');
  if (fresh) {
    fingers.clear();
    box.w = 0;
    leave();
    turn('after');
  }
  place();
  if (p.made) load('after', 'picture', 'small'); else $('after').replaceChildren();
  if (side === 'before') load('before', 'before', 'before-small');
  if (trial && (trial.kept ? p.state !== 'done' : made)) leave();  // it failed, or the numbers under the sliders are of another picture now
  buttons();
}

export function hide() {
  if (!p) return;
  leave();
  p = null;
  $('view').hidden = true;
  document.body.classList.remove('open');
}
