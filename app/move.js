// Moving by hand: an arrow moves the telescope as long as a finger is on it. Whatever ends the finger ends the movement: the finger
// that goes up, another page, a phone that sleeps. For a phone that goes away there is a brake beside INDIGO (drivers/aux_brake): it
// ends the movement when we do not say, again and again, that the finger is still there. Without it only the two slow speeds are here.
// A game controller that is paired with the phone moves it too, whatever page is open: its cross as the arrows, its left stick faster
// the further it leans, also askew. Its B, a circle on some, is STOP; its A, a cross on some, says that the star is in the middle.
import { BRAKE, KEEPER, MOUNT, order } from './indigo.js';
import { awake, button, h, put } from './parts.js';
import { text } from './text.js';

const RA = 'MOUNT_MOTION_RA', DEC = 'MOUNT_MOTION_DEC', ARROWS = 'MOUNT_X_STARGO_ARROWS';
const WAYS = { north: { [DEC]: 'NORTH' }, south: { [DEC]: 'SOUTH' }, east: { [RA]: 'EAST' }, west: { [RA]: 'WEST' } };
const SPEEDS = ['GUIDE', 'CENTERING', 'FIND', 'MAX'];
const STILL = 0.8, AGAIN = 200;  // the brake waits for so many seconds, and is told so often (ms)
// Of a controller with the "standard" order of the buttons (w3.org/TR/gamepad): the cross as the arrows stand on the page, and what is on the shoulders.
const CROSS = { 12: 'north', 13: 'south', 14: 'east', 15: 'west' }, A = 0, B = 1, SHOULDERS = { 4: -1, 5: 1 };
const REST = 0.2;  // a stick that nobody touches does not stand at 0

// `no` says why the telescope may not move from where it is, or nothing.
export function moving(app, no) {
  const { indigo } = app;
  const speeds = () => indigo.mirror.state('BRAKE', BRAKE) ? SPEEDS : SPEEDS.slice(0, 2);
  const speed = () => speeds().includes(app.saved.speed) ? app.saved.speed : 'CENTERING';
  // A StarGO turns its motor always the same way for the same arrow, so past the pole its north goes south: the hand on the mount
  // wants that, the eye on the map does not. Our driver of it does either; of another mount INDIGO says north and means it.
  const choice = () => 'SKY' in indigo.mirror.items(ARROWS), arrows = () => app.saved.arrows === 'SKY' ? 'SKY' : 'MOTOR';
  const turned = () => choice() && arrows() === 'MOTOR' && indigo.mirror.value('MOUNT_SIDE_OF_PIER', 'EAST');
  let held = {}, pace = null, beat = null;  // what moves: { property: item }
  let taken = new Set();                    // of these INDIGO has said that they move
  let began = 0, last = null;               // the last movement: { by, why, seconds }, who ended it and how long it was. The menu shows it
  let alone = false;                        // it turns for the page of the pole: no finger holds it, so none that goes up ends it

  const brake = seconds => indigo.tell(order(BRAKE, 'BRAKE', { SECONDS: seconds, STOPS: indigo.stops() ?? -1 }));

  // `by`: who ends it, when it wants nothing.
  function move(want, at = speed(), own = false, by = 'pad') {
    if (no()) [want, by] = [{}, 'no'];
    alone = own;
    ended(want, by);
    const ends = Object.keys(held).filter(name => !want[name]), moves = Object.keys(want), faster = at !== pace;
    const had = held;
    held = want;
    if (moves.length) {
      brake(STILL);  // before the order that moves
      beat ??= setInterval(brake, AGAIN, STILL);
      if (choice() && !indigo.mirror.value(ARROWS, arrows())) indigo.change(ARROWS, { [arrows()]: true });
      if (faster) indigo.change('MOUNT_SLEW_RATE', { [pace = at]: true });
    }
    for (const name of ends) end(name, had[name]);
    // The mount takes a new speed with the next movement: the old one is given again.
    for (const name of moves) if (faster || had[name] !== want[name]) { taken.delete(name); indigo.change(name, { [want[name]]: true }); }
    if (!moves.length) rest();
    app.draw();
  }

  function end(name, item) {
    taken.delete(name);
    indigo.tell(order(MOUNT, name, { [item]: false }));
    indigo.until(m => held[name] || m.state(name) !== 'Busy' && !m.value(name, item), 1).then(good => good || indigo.abort());
  }

  function ended(want, by) {
    if (!Object.keys(held).length && Object.keys(want).length) began = performance.now();
    if (Object.keys(held).length && !Object.keys(want).length) last = { by, why: by === 'no' && no(), seconds: (performance.now() - began) / 1000 };
  }

  function rest() {
    if (beat) brake(0);
    clearInterval(beat);
    beat = pace = null;
  }

  const release = by => { if (Object.keys(held).length) move({}, pace, false, by); };
  for (const end of ['pointerup', 'pointercancel']) addEventListener(end, () => alone || release('finger'));
  for (const end of ['blur', 'pagehide']) addEventListener(end, () => release(end));
  document.addEventListener('visibilitychange', () => release('hidden'));

  // Somebody else has ended it: STOP, or the brake. What the controller still says does not count until it is let go.
  let spent = false;
  function drop(by = 'STOP') {
    ended({}, by);
    held = {};
    taken.clear();
    spent = true;
    rest();
  }

  // Where the left stick leans: eight ways, and four steps of speed. A step is left only when it is left clearly.
  let step = 0;
  function lean([x = 0, y = 0] = []) {
    const far = Math.min(1, Math.hypot(x, y)), all = speeds().length, at = (far - REST) / (1 - REST) * all;
    if (far < REST) { step = 0; return null; }
    if (!step || at > step + 0.15 || at < step - 1.15) step = Math.min(all, Math.floor(at) + 1);
    const askew = Math.sin(Math.PI / 8) * far;
    return [{ ...(Math.abs(y) > askew && WAYS[y < 0 ? 'north' : 'south']), ...(Math.abs(x) > askew && WAYS[x < 0 ? 'east' : 'west']) }, SPEEDS[step - 1]];
  }

  // The browser tells nothing about buttons: somebody has to look. And always, also without a controller: an iPhone listens to it only
  // for a page that has just looked, and after a while in another app it would never be told of it again.
  // It also gives it only to a page that he has touched since he came back to it (UIGamepadProviderIOS.mm of WebKit): nothing in here
  // can ask for it, he has to be told.
  let down = [], pad = false, told = 'null', deaf = false;
  function look() {
    const found = navigator.getGamepads?.().find(p => p?.connected && p.mapping === 'standard'), before = down;
    down = found ? found.buttons.flatMap((b, n) => b.pressed ? [n] : []) : [];
    const pressed = n => down.includes(n) && !before.includes(n), way = CROSS[down.find(n => CROSS[n])];
    if (pressed(B)) document.getElementById('stop').click();
    else if (pressed(A)) app.here();
    for (const n in SHOULDERS) if (pressed(+n)) { app.save({ speed: speeds()[speeds().indexOf(speed()) + SHOULDERS[n]] || speed() }); app.say(text.move.now(speeds().indexOf(speed()) + 1, speeds().length)); }
    const want = way ? [WAYS[way], speed()] : lean(found?.axes), now = JSON.stringify(want);
    if (!want) spent = false;
    if (now !== told && !spent) {
      if (want && told === 'null') app.say(no());
      if (want || told !== 'null') move(...want || [{}]);
    }
    told = now;
    if (pad !== Boolean(found)) { pad = !pad; awake('pad', pad); if (pad) app.save({ pad }); app.draw(); }
    const mute = Boolean(app.saved.pad) && !document.hidden && !document.hasFocus();
    if (deaf !== mute) { deaf = mute; app.draw(); }
  }
  setInterval(look, 30);

  const arrow = way => h('button', { className: way, onpointerdown: () => move(WAYS[way]) }, text.move[way]);

  return {
    drop, no, deaf: () => deaf, pad: () => pad,
    // The right ascension by itself, as fast as it can, until rest(): 'EAST' or 'WEST'. turns() is over as soon as anybody else ends it.
    turn: way => move({ [RA]: way }, speeds().at(-1), true), rest: () => release('done'), last: () => last, turns: () => alone && Boolean(held[RA]),
    // At every news from INDIGO: it may have come too low, or too near the Sun.
    watch() {
      if (!indigo.live || no()) return release(indigo.live ? 'no' : 'line');
      if (indigo.mirror.value('COMMAND', 'OTHER', KEEPER)) { if (Object.keys(held).length) drop('other'); return; }
      for (const [name, item] of Object.entries(held)) {
        if (indigo.mirror.value(name, item)) taken.add(name);
        else if (taken.has(name)) return drop('mount');
      }
    },
    page: {
      what: () => indigo.live,
      // The arrows are made once: a button that is made again under a finger would not feel it go up.
      build: () => [app.tabs('move'), h('div', { className: 'rows' }, h('div', { className: 'verdict' }), h('div', { className: 'pad' }, ...Object.keys(WAYS).map(arrow)), h('div', { className: 'sets' }))],
      fill(box) {
        const why = no(), [words, pad, sets] = ['.verdict', '.pad', '.sets'].map(c => box.querySelector(c));
        put(words, [why, app.note(), app.where(), pad, app.padWords()], () => [h('h1', {}, why || app.note() || text.move.hold), h('p', {}, app.where()),
          pad && h('p', {}, text.move.pad), app.padWords() && h('p', {}, app.padWords())]);
        for (const [way, e] of Object.keys(WAYS).map((way, n) => [way, pad.children[n]])) {
          e.disabled = Boolean(why);
          const name = text.move[!turned() ? way : { north: 'south', south: 'north' }[way] || way];
          if (e.textContent !== name) e.textContent = name;
          e.classList.toggle('held', Object.entries(WAYS[way]).every(([name, item]) => held[name] === item));
        }
        put(sets, [speed(), speeds(), app.mount().tracking, choice() && arrows()], () => [
          h('section', {}, h('h2', {}, text.move.speed), h('div', {}, ...speeds().map((s, n) => button(n + 1, () => app.save({ speed: s }), s === speed() ? 'chosen' : '')))),
          h('section', {}, h('h2', {}, text.move.follow), h('div', {}, ...[true, false].map(on => button(on ? text.move.yes : text.move.no,
            () => indigo.change('MOUNT_TRACKING', { [on ? 'ON' : 'OFF']: true }), on === app.mount().tracking ? 'chosen' : '')))),
          choice() && h('section', {}, h('h2', {}, text.move.arrows), h('div', {}, ...['MOTOR', 'SKY'].map(a => button(text.move[a], () => app.save({ arrows: a }), a === arrows() ? 'chosen' : '')))),
        ]);
      },
    },
  };
}
