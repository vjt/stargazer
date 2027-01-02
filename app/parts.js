// The pieces that the pages are made of.
import { text } from './text.js';

export function h(tag, props = {}, ...children) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...children.filter(Boolean));
  return e;
}

// Fills a box, and only when what it says has changed, so that a button never moves away from a finger.
export function put(box, what, build) {
  const key = JSON.stringify(what);
  if (box.says === key) return;
  box.says = key;
  box.replaceChildren(...[build(what)].flat().filter(Boolean));
}

export const button = (label, onclick, className = '', disabled = false) => h('button', { onclick, className, disabled }, label);

export const keys = (list, columns, press) => h('div', { className: 'keys', style: `grid-template-columns: repeat(${columns}, 1fr)` },
  ...list.map(([label, wide = 1, name = label, from = 'auto']) => h('button', { style: `grid-column: ${from} / span ${wide}`, onclick: () => press(label), ariaLabel: name }, label)));

// Where the next letter goes.
export const caret = () => h('i', { className: 'caret' });

// While there is a reason the screen stays on: nobody touches it then, and a phone that falls asleep ends what it was doing.
// An iPhone gives this to a page only after a tap, and any phone may take it back: what is not there is asked for again at the next tap.
const reasons = new Set();
let lock = null;
export function awake(why, on) {
  if (why) reasons[on ? 'add' : 'delete'](why);
  const wanted = reasons.size > 0 && !document.hidden;
  if (wanted === Boolean(lock)) return;
  if (!wanted) {
    lock.then(l => l?.release());
    lock = null;
    return;
  }
  const mine = lock = Promise.resolve(navigator.wakeLock?.request('screen')).catch(() => null);
  const gone = () => { if (lock === mine) lock = null; };
  mine.then(l => l ? l.addEventListener('release', gone) : gone());
}

// A picture from INDIGO, as wide as the page. At night only its red is left. `marks` draws over it, in the points of the
// picture itself; `pressed` hears a finger, in the same points. `faint`: the sky behind the stars does not matter, it may go
// dark. `seen` gets the stars that are in each new picture (of a raw one the strongest, focus.js), the moment at which INDIGO offered it, its size, and its `id`.
// `sky` says where a picture should be looked for, or nothing (picture-worker.js, where()); `solved` gets how far it has got, and the answer. Far away it is
// looked for only while he sees the picture.
export function view(app, { marks = () => {}, pressed = () => {}, faint = false, seen, sky = () => null, solved } = {}) {
  const canvas = h('canvas', { className: 'view', hidden: true }), worker = new Worker('picture-worker.js', { type: 'module' });
  const sharp = Math.min(devicePixelRatio, 2);
  let image = null, at = 0, wanted = null, comes = null, waits = false, scale = 1, left = 0, top = 0;

  function paint() {
    const { clientWidth: width, clientHeight: height } = canvas, ink = canvas.getContext('2d');
    canvas.width = width * sharp;
    canvas.height = height * sharp;
    canvas.ariaBusy = !image;
    if (!image) return;
    scale = Math.min(width / image.width, height / image.height);
    left = (width - image.width * scale) / 2;
    top = (height - image.height * scale) / 2;
    ink.scale(sharp, sharp);
    if (!app.saved.day) ink.fillRect(0, 0, width, height);  // black: red times nothing would be red
    const draw = () => ink.drawImage(image.picture, left, top, image.width * scale, image.height * scale);
    draw();
    ink.globalCompositeOperation = 'multiply';
    if (faint) draw();
    if (!app.saved.day) {
      ink.fillStyle = '#f00';
      ink.fillRect(0, 0, width, height);
    }
    ink.globalCompositeOperation = 'source-over';
    ink.strokeStyle = app.saved.day ? '#d3120a' : '#ff3a28';
    ink.lineWidth = 2;
    marks(ink, (x, y) => [left + x * scale, top + y * scale]);
  }
  function goOn() {
    if (!waits || !canvas.clientWidth) return;
    waits = false;
    worker.postMessage({});
  }
  new ResizeObserver(() => { paint(); goOn(); }).observe(canvas);  // also when it comes into sight
  canvas.onclick = e => image && pressed((e.offsetX - left) / scale, (e.offsetY - top) / scale);

  worker.onmessage = ({ data }) => {
    if ('search' in data || 'where' in data) {
      if (image?.when !== data.when) return;  // it was cleared, or there is another one
      waits = 'search' in data;
      goOn();
      solved(data, image);
      if (data.where) paint();
      return app.draw();
    }
    if (data.when !== wanted) return;  // it was cleared meanwhile
    if ('got' in data) {
      comes = data;
      return app.draw();
    }
    wanted = null;
    comes = data.picture ? null : { lost: true };
    image = data.picture ? data : null;
    if (image) {
      canvas.hidden = false;
      seen?.(data.stars, data.when, data.width, data.height, data.id);  // before it is painted: the marks are of this one
    }
    paint();
    app.draw();
  };

  return {
    canvas,
    // The path is the same for every picture, and nothing says how old it is: `when`, the moment at which INDIGO offered it,
    // makes the browser ask again. One at a time: a slow line gets fewer pictures, not a queue of them. And once each:
    // INDIGO goes on offering a picture that it has thrown away, and after a line that broke there is a new offer.
    show(path, when) {
      if (wanted !== null || at === when) return;
      at = wanted = when;
      comes = { got: 0, all: 0 };
      worker.postMessage({ path: `${path}?${when}`, when, wide: innerWidth * sharp, look: Boolean(seen), sky: sky() });
    },
    // What it shows is of another place, or of who knows when. With `coming` it keeps its room, empty, for the picture that will
    // come: otherwise that one would push the buttons away from under a finger.
    clear(coming = false) {
      canvas.hidden = !coming;
      if (!image && !at) return;
      if (wanted !== null) worker.postMessage({ drop: true });
      image = wanted = comes = null;
      at = 0;
      paint();
    },
    waits() { canvas.hidden = false; },
    empty: () => !image,
    comes: () => comes,  // of the one that is on its way { got, all }, in bytes; { lost: true } when it did not come
  };
}
