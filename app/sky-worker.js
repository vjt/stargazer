// The sky: Stellarium Web Engine in a thread of its own. However long a frame takes, the page
// and its STOP do not wait for it. The page talks to it through sky.js, with the messages at the end.
importScripts('sky/stellarium-web-engine.js');

const H = Math.PI / 12, D = Math.PI / 180;
let stel, core, size, words, ring, dot, sunRing, border, telescope, frame, night = true;
const BACK = 0.7;  // seconds
let follow = true;  // the telescope stays in the middle; only here is it decided, the page is told
let gliding = 0;     // until when the view is on its way back to the telescope: a new position does not cut it short
const setFollow = on => { if (follow !== on) say({ follow: follow = on }); };

// ---- drawing: only when there is something new to see, or the phone would be warm and empty in an hour

let awake = 0, asked = false, frames = [];

function draw() {
  asked = false;
  const start = performance.now();
  const shown = core.fov / 26;  // the mark keeps its size on the screen, whatever the zoom
  ring.size = [shown * 2, shown * 2];
  dot.size = [shown / 4, shown / 4];
  core.observer.view_offset_alt = core.fov / 5;  // the middle of what the card leaves free, not of the screen
  stel._core_update();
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

function look(at, seconds) {
  stel.lookAt(stel.convertFrame(core.observer, 'ICRF', 'OBSERVED', vector(at)), seconds);
  wake(seconds && seconds * 1000 + 500);
}

// What is seen through the telescope, as large as it is: a circle, or a rectangle. Nobody knows yet how the camera is turned: its long side lies east-west.
function drawFrame() {
  const sees = telescope && frame?.width ? frame : null, [x, y, z] = sees ? vector(telescope) : [], flat = Math.hypot(x, y) || 1;
  const east = [-y / flat, x / flat, 0], north = [-z * x / flat, -z * y / flat, flat];
  const to = (a, b) => { const [ra, dec] = stel.c2s([x, y, z].map((v, i) => v + east[i] * Math.tan(a) + north[i] * Math.tan(b))); return [ra / D, dec / D]; };
  const half = sees && [sees.width / 120 * D, sees.height / 120 * D];
  const line = !sees ? [] : sees.round ? Array.from({ length: 48 }, (_, i) => to(half[0] * Math.cos(i * Math.PI / 24), half[1] * Math.sin(i * Math.PI / 24)))
    : [[1, 1], [-1, 1], [-1, -1], [1, -1]].map(([a, b]) => to(a * half[0], b * half[1]));
  border.setData({ type: 'FeatureCollection', features: line.length ? [{ type: 'Feature', geometry: { type: 'Polygon', coordinates: [[...line, line[0]]] } }] : [] });
  if (line.length) border.filterAll(() => ({ fill: [0, 0, 0, 0], stroke: [1, 0.15, 0.1, 1] }));  // the engine takes the colours only like this
}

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

// ---- the clock: the sky is the one of now, by the phone's clock

function tick() {
  if (!core) return;
  core.observer.utc = stel.date2MJD(Date.now());
  const sun = stel.getObj('NAME Sun').getInfo('radec');
  sunRing.pos = [sun[0], sun[1], sun[2], 0];
  if (follow && telescope && !telescope.moving && performance.now() > gliding) look(telescope, 0);
  if (wanders) tellPicked();  // the Moon is not where it was a second ago
  wake(0);
}

const say = message => postMessage(message);

let wanders = false;
function tellPicked() {
  const picked = core.selection ? describe(core.selection) : null;
  wanders = Boolean(picked?.moves);
  say({ picked });
}

function tellPlanets() {
  if (core) say({ planets: BODIES.map(n => describe(stel.getObj('NAME ' + n))) });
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
  core.dsos.addDataSource({ url: data + 'dso' });
  core.milkyway.addDataSource({ url: data + 'surveys/milkyway' });
  core.skycultures.addDataSource({ url: data + 'skycultures/western', key: 'western' });
  for (const body of ['moon', 'sun']) core.planets.addDataSource({ url: data + 'surveys/' + body, key: body });
  Object.assign(core.constellations, { lines_visible: true, labels_visible: true, show_only_pointed: false });

  const marks = stel.createLayer({ id: 'marks', z: 50, visible: true });
  const circle = (color, border) => marks.add('circle', { frame: stel.FRAME_ICRF, color, border_color: border, pos: [0, 0, 1, 0] });
  sunRing = circle([1, 0.2, 0, 0.12], [1, 0.3, 0.1, 0.8]);
  sunRing.size = [40 * D, 40 * D];
  ring = circle([0, 0, 0, 0], [1, 0.15, 0.1, 0]);
  dot = circle([1, 0.15, 0.1, 0], [1, 0.15, 0.1, 0]);

  border = marks.add('geojson', { frame: stel.FRAME_ICRF });

  core.fov = 75 * D;
  core.observer.pitch = 35 * D;
  core.observer.yaw = Math.PI;  // south
  say({ ready: true });
  early.forEach(obey);
}

setInterval(tick, 1000);
setInterval(tellPlanets, 60000);

// ---- what the page may say

const orders = {
  start({ canvas, words: w, ...rest }) { size = rest; words = w; start(canvas); },
  size(s) { size = s; const c = stel?.canvas; if (c) { c.width = s.width * s.dpr; c.height = s.height * s.dpr; } },
  site({ lat, lon, elevation }) {
    Object.assign(core.observer, { latitude: lat * D, longitude: lon * D, elevation });
    tick();
    tellPlanets();
  },
  night(on) { night = on; },
  telescope(at) {  // null when it is not known
    telescope = at;
    ring.border_color = [1, 0.15, 0.1, at ? 1 : 0];
    dot.color = [1, 0.15, 0.1, at ? 1 : 0];
    drawFrame();
    if (!at) return;
    ring.pos = dot.pos = [...vector(at).slice(0, 3), 0];
    if (follow && performance.now() > gliding) look(at, at.moving ? 0.3 : 0);  // positions come five times a second: glide from one to the next
  },
  frame(sees) { frame = sees; drawFrame(); },
  follow() {
    setFollow(true);
    if (!telescope) return;
    gliding = performance.now() + BACK * 1000 + 300;  // the engine counts from its next frame
    look(telescope, BACK);
  },
  find(what) {  // an object of the catalogue, or null
    const object = what && (stel.getObj('NAME ' + what.id) || stel.getObj(what.id));
    core.selection = object || 0;
    wanders = false;
    if (object) tellPicked();
    if (!what) return;
    setFollow(false);
    look(what, 0.7);
  },
  touch([id, state, x, y]) {
    const { yaw, pitch } = core.observer, clicks = core.clicks;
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
