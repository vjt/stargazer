// The sky: Stellarium Web Engine in a thread of its own. However long a frame takes, the page
// and its STOP do not wait for it. The page talks to it through sky.js, with the messages at the end.
importScripts('sky/stellarium-web-engine.js');

const H = Math.PI / 12, D = Math.PI / 180;
let stel, core, size, words, ring, dot, sunRing, border, edges, photos, telescope, frame, night = true;
const BACK = 0.7;  // seconds
const BRIGHT = 1.27;  // how large the stars are, and with it how faint the last one is: with this 6.5 in the view that the app opens with, and 15 in one and a half degrees (MEASURED)
let follow = true;  // the telescope stays in the middle; only here is it decided, the page is told
let gliding = 0;     // until when the view is on its way to the telescope or to what he has chosen: neither a new position nor the clock cuts it short
let finger = false;  // one is on the sky
const setFollow = on => { if (follow !== on) say({ follow: follow = on }); };

// ---- drawing: only when there is something new to see, or the phone would be warm and empty in an hour

let awake = 0, asked = false, frames = [];

function draw() {
  asked = false;
  const start = performance.now();
  // The mark keeps its size on the screen, whatever the zoom. Where the frame of what is seen is larger it says the same, and hides nothing: in an eyepiece Jupiter is smaller than the mark.
  const shown = telescope && frame?.width / 60 * D > core.fov / 13 ? 0 : core.fov / 26;
  ring.size = [shown * 2, shown * 2];
  dot.size = [shown / 4, shown / 4];
  core.observer.view_offset_alt = core.fov / 5;  // the middle of what the card leaves free, not of the screen
  stel._core_update();
  drawFrames();  // the engine has just moved the view
  drawPictures();
  stel._core_render(size.width, size.height, size.dpr);
  frames.push([start, performance.now() - start]);
  if (start < awake) ask();
}

function ask() {
  if (!asked) requestAnimationFrame(draw);
  asked = true;
}

function wake(ms = 1000) {
  awake = Math.max(awake, performance.now() + ms);
  if (core) ask();
}

// The engine looks at what it has loaded only when it draws.
const send = XMLHttpRequest.prototype.send;
XMLHttpRequest.prototype.send = function (body) {
  this.addEventListener('loadend', () => wake());
  send.call(this, body);
};

// ---- positions

const vector = ({ ra, dec }) => stel.convertFrame(core.observer, 'ASTROM', 'ICRF', stel.s2c(ra * H, dec * D));

const turn = (to, seconds) => stel.lookAt(stel.convertFrame(core.observer, 'ICRF', 'OBSERVED', to), seconds);
function look(at, seconds) {
  turn(vector(at), seconds);
  wake(seconds && seconds * 1000 + 500);
}
function glide(at) {
  gliding = performance.now() + BACK * 1000 + 300;  // the engine counts from its next frame
  look(at, BACK);
}
// The place in the sky that is in the middle of what the card leaves free.
const middle = () => stel.convertFrame(core.observer, 'OBSERVED', 'ICRF', stel.s2c(core.observer.yaw, core.observer.pitch));

// What is seen through the telescope, as large as it is, a circle or a rectangle: whole where the telescope looks, in dashes in the middle
// of the screen while he looks somewhere else, to see what would be in it there. As the camera is turned when a picture has said it (`turn`, solve.js); until then its long side lies east-west.
function drawFrames() {
  const sees = frame?.width;
  const whole = sees && telescope ? pieces(vector(telescope)) : [];
  const aside = sees && !(follow && telescope) ? pieces(middle()) : [];
  edges = { whole, dashes: aside.filter((_, i) => i % 2 === 0) };
  const features = [...edges.whole, ...edges.dashes].map(piece => ({ type: 'Feature', geometry: { type: 'Polygon', coordinates: [[...piece, piece[0]]] } }));
  border.setData({ type: 'FeatureCollection', features });
  if (features.length) border.filterAll(() => ({ fill: [1, 0.15, 0.1, 1], stroke: [0, 0, 0, 0] }));  // the engine takes the colours only like this
}

const ROUND = Array.from({ length: 48 }, (_, i) => [Math.cos(i * Math.PI / 24), Math.sin(i * Math.PI / 24)]);
const SQUARE = [[1, 1], [-1, 1], [-1, -1], [1, -1]].flatMap(([a, b], i, all) => {
  const [c, d] = all[(i + 1) % 4];
  return Array.from({ length: 12 }, (_, n) => [a + (c - a) * n / 12, b + (d - b) * n / 12]);
});
// The engine has lines of one width only, and no dashes: this line is made of 48 narrow pieces, as wide on the screen whatever the zoom.
function pieces([x, y, z]) {
  const flat = Math.hypot(x, y) || 1, east = [-y / flat, x / flat, 0], north = [-z * x / flat, -z * y / flat, flat], c = Math.cos(frame.turn || 0), s = Math.sin(frame.turn || 0);
  const edge = more => (frame.round ? ROUND : SQUARE).map(([a, b]) => {
    const [right, up] = [a * (Math.tan(frame.width / 120 * D) + more), b * (Math.tan(frame.height / 120 * D) + more)], e = up * s - right * c, n = up * c + right * s;
    return stel.c2s([x, y, z].map((v, i) => v + east[i] * e + north[i] * n)).slice(0, 2).map(v => v / D);
  });
  const inside = edge(0), outside = edge(core.fov / 260);
  return inside.map((at, i) => [at, inside[(i + 1) % 48], outside[(i + 1) % 48], outside[i]]);
}

// An object has its picture when he looks at it from near: it begins when the object takes a tenth of the sky on the screen, and is all there when it takes a third of it.
// It covers the stars that the engine draws, which are discs, with the true ones in the same places; the larger picture of a neighbour is below it. What he leaves gives its memory back.
let pictures = [];
function drawPictures() {
  const [x, y, z] = middle();
  const corner = core.fov * Math.hypot(size.width, size.height) / Math.min(size.width, size.height);  // from the middle that the card leaves free, farther than any corner
  for (const p of pictures) {
    const near = clamp((p.size / 60 * D / core.fov - BEGINS) / (WHOLE - BEGINS)), [a, b, c] = p.at;
    const seen = near > 0 && x * a + y * b + z * c > Math.cos(Math.min(Math.PI, corner + p.wide / 60 * D));
    if (seen && !p.photo) {
      p.photo = photos.add('photo', { url: new URL(p.url, location.href).href, calibration: { ra: p.ra * 15, dec: p.dec, orientation: 0, pixscale: p.wide * 60 / p.dots }, z: -p.wide, visible: true });
    }
    if (seen) {
      p.photo.opacity = near * near * (3 - 2 * near);
      p.photo.gray = night ? DIM : 0;  // gray, because in the red there is nothing of a blue nebula
    } else if (p.photo) {
      photos.remove(p.photo);
      p.photo.destroy();
      p.photo = null;
    }
  }
}
const BEGINS = 0.1, WHOLE = 0.35;  // the owner: 'when they take 30 or 40% of the field'; from 30% on he found it too late
const DIM = 0.6;  // at night the middle of a bright nebula is otherwise as red as red can be: no name can be read over it, and the eye loses the dark
const clamp = x => Math.min(1, Math.max(0, x));

function describe(object) {
  // The direction only (the 0): with its distance the Moon would be the one seen from the middle of the Earth, a degree away.
  const seen = object.getInfo('radec').slice(0, 3), far = Math.hypot(...seen);
  const place = stel.convertFrame(core.observer, 'ICRF', 'ASTROM', [...seen.map(x => x / far), 0]);
  const [ra, dec] = stel.c2s(place), mag = object.getInfo('vmag');
  const names = object.designations().map(clean), { model_data: data, types } = object.jsonData || {};
  return { id: names[0], names, type: types?.[0], ra: stel.anp(ra) / H, dec: dec / D,
           mag: mag < 90 ? mag : null, size: data?.dimx || null, ...(RADIUS[names[0]] && { moves: true, away: far, size: 2 * Math.asin(RADIUS[names[0]] / far / 149597870.7) / D * 60 }) };
}

function clean(name) {
  const buffer = stel._malloc(256);
  stel.ccall('designation_cleanup', null, ['string', 'number', 'number', 'number'], [name, buffer, 256, 2 | 8]);  // Iota Aurigae, not ι Aur
  const out = stel.UTF8ToString(buffer);
  stel._free(buffer);
  return out;
}

const RADIUS = { Sun: 695700, Moon: 1737, Mercury: 2440, Venus: 6052, Mars: 3396, Jupiter: 71492, Saturn: 136775, Uranus: 25559, Neptune: 24764 };  // km; Saturn with its rings
const BODIES = Object.keys(RADIUS);
const GLOBES = [...BODIES.map(name => name.toLowerCase()), 'moon-normal', 'io', 'europa', 'ganymede', 'callisto'];  // what has a surface to show; the rest stays a dot

// ---- the clock: the sky is the one of now, by the phone's clock
//
// The engine holds the view by the horizon, and the sky turns past it: from near it slides away under his eyes. So after each step of the clock the view goes back to the
// place in the sky that it showed, at every zoom, or to where the telescope looks when it follows that. The Moon and the planets, which go their own way, take the view with them
// when they are chosen. While a finger holds the sky the clock waits.

function tick() {
  if (!core || finger) return;
  const place = middle(), was = wanders;
  core.observer.utc = stel.date2MJD(Date.now());
  stel._observer_update(core.observer.v, true);  // else it would count with the sky of a second ago
  const sun = stel.getObj('NAME Sun').getInfo('radec');
  sunRing.pos = [sun[0], sun[1], sun[2], 0];
  if (was) tellPicked();  // the Moon is not where it was a second ago
  if (performance.now() > gliding) {
    if (!(follow && telescope)) turn(was ? stel.s2c(...stel.c2s(place.map((x, i) => x + wanders[i] - was[i]))) : place, 0);
    else if (!telescope.moving) look(telescope, 0);
  }
  wake(0);
}

const say = message => postMessage(message);

let wanders = null;  // where the chosen one is, when it moves among the stars
function tellPicked() {
  const picked = core.selection ? describe(core.selection) : null;
  wanders = picked?.moves ? vector(picked) : null;
  say({ picked });
}

function tellPlanets() {
  if (core) say({ planets: BODIES.map(n => describe(stel.getObj('NAME ' + n))) });
}

// Where he looks: the sky from side to side in minutes of arc, and its middle when that is not where the telescope looks. As exact as the page writes it, and only when
// that has changed: not at each frame of a hand that drags.
let viewed = '';
function tellView() {
  if (!core) return;
  const [ra, dec] = stel.c2s(stel.convertFrame(core.observer, 'ICRF', 'ASTROM', middle())), minute = x => Math.round(x * 60) / 60;
  const view = { width: Number((core.fov / D * 60).toPrecision(3)), at: follow && telescope ? null : { ra: minute(stel.anp(ra) / H), dec: minute(dec / D) } };
  if (viewed !== (viewed = JSON.stringify(view))) say({ view });
}

// ---- start

function start(canvas) {
  canvas.addEventListener('webglcontextlost', () => say({ lost: true }));  // sky.js makes a new sky
  StelWebEngine({
    wasmFile: 'sky/stellarium-web-engine.wasm',
    canvas,
    translateFn: (_, text) => words[text] || text,
    onReady(engine) {
      try { ready(engine, canvas); } catch (e) { core = null; say({ failed: String(e) }); }  // nobody else would hear it
    },
  });
}

function ready(engine, canvas) {
  stel = engine;
  core = stel.core;
  // Night: only the red of every point reaches the screen. It costs nothing, and nothing can escape it.
  const gl = canvas.getContext('webgl'), mask = gl.colorMask.bind(gl);
  gl.colorMask = (r, g, b, a) => mask(r, g && !night, b && !night, a);

  const data = new URL('sky/data/', location.href).href;
  core.landscapes.addDataSource({ url: data + 'zero', key: 'zero' });  // a plain ground: no file
  core.landscapes.fog_visible = false;
  core.atmosphere.visible = false;  // the stars are there by day too: he may want to choose before dark
  core.stars.addDataSource({ url: data + 'stars' });
  // Below magnitude 7 they are a package of their own. How many of them are drawn follows the zoom: that is the engine's own sum.
  fetch('stars/properties').then(answer => answer.ok && core.stars.addDataSource({ url: new URL('stars', location.href).href, key: 'faint' }));
  core.star_linear_scale = BRIGHT;
  core.dsos.addDataSource({ url: data + 'dso' });
  core.milkyway.addDataSource({ url: data + 'surveys/milkyway' });
  core.skycultures.addDataSource({ url: data + 'skycultures/western', key: 'western' });
  for (const body of GLOBES) core.planets.addDataSource({ url: data + 'surveys/' + body, key: body });
  Object.assign(core.constellations, { lines_visible: true, labels_visible: true, show_only_pointed: false });

  const marks = stel.createLayer({ id: 'marks', z: 50, visible: true });
  const circle = (color, border) => marks.add('circle', { frame: stel.FRAME_ICRF, color, border_color: border, pos: [0, 0, 1, 0] });
  sunRing = circle([1, 0.2, 0, 0.12], [1, 0.3, 0.1, 0.8]);
  sunRing.size = [40 * D, 40 * D];
  ring = circle([0, 0, 0, 0], [1, 0.15, 0.1, 0]);
  dot = circle([1, 0.15, 0.1, 0], [1, 0.15, 0.1, 0]);

  border = marks.add('geojson', { frame: stel.FRAME_ICRF });
  photos = stel.createLayer({ id: 'photos', z: 22, visible: true });  // over the stars (20), under names, lines and planets (25 and more)

  core.fov = 75 * D;
  core.observer.pitch = 35 * D;
  core.observer.yaw = Math.PI;  // south
  say({ ready: true });
  early.forEach(obey);
}

setInterval(tick, 1000);
setInterval(tellPlanets, 60000);
setInterval(tellView, 250);  // fast enough for an eye, by guess

// ---- what the page may say

const orders = {
  start({ canvas, words: w, ...rest }) { size = rest; words = w; start(canvas); },
  size(s) { size = s; const c = stel?.canvas; if (c) { c.width = s.width * s.dpr; c.height = s.height * s.dpr; } },
  site({ lat, lon, elevation }) {
    Object.assign(core.observer, { latitude: lat * D, longitude: lon * D, elevation });
    stel._observer_update(core.observer.v, true);  // he still looks south: another place has another sky there
    tick();
    tellPlanets();
  },
  night(on) { core.planets.gray = night = on; },  // in the red alone the spot of Jupiter is as bright as what is around it
  telescope(at) {  // null when it is not known
    telescope = at;
    ring.border_color = [1, 0.15, 0.1, at ? 1 : 0];
    dot.color = [1, 0.15, 0.1, at ? 1 : 0];
    if (!at) return;
    ring.pos = dot.pos = [...vector(at).slice(0, 3), 0];
    if (follow && performance.now() > gliding) look(at, at.moving ? 0.3 : 0);  // positions come five times a second: glide from one to the next
  },
  frame(sees) { frame = sees; },
  pictures(list) { pictures = list.map(p => ({ ...p, at: vector(p) })); },
  follow() {
    setFollow(true);
    if (telescope) glide(telescope);
  },
  find(what) {  // an object of the catalogue, or null
    const object = what && (stel.getObj('NAME ' + what.id) || stel.getObj(what.id));
    core.selection = object || 0;
    wanders = null;
    if (object || !what) tellPicked();  // also that nothing is chosen: a word about the Moon may still be on its way to the page
    if (!what) return;
    setFollow(false);
    glide(what);
  },
  touch([id, state, x, y]) {
    const { yaw, pitch } = core.observer, clicks = core.clicks;
    finger = state !== 0;
    stel._core_on_mouse(id, state, x, y, 1);
    if (yaw !== core.observer.yaw || pitch !== core.observer.pitch) setFollow(false);
    if (clicks !== core.clicks) tellPicked();
  },
  zoom([k, x, y]) { stel._core_on_zoom(k, x, y); },
  frames() { say({ frames }); frames = []; },  // for scripts/app_sky.py
};

const early = [];  // what the page says while the engine loads
function obey(message) {
  for (const [name, value] of Object.entries(message)) orders[name](value);
  wake(message.telescope || message.frames ? 0 : 1000);  // the engine fades things in and out
}
onmessage = ({ data }) => core || data.start ? obey(data) : early.push(data);
