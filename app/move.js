// Moving by hand: an arrow moves the telescope as long as a finger is on it. Whatever ends the finger ends the movement: the finger
// that goes up, another page, a phone that sleeps. For a phone that goes away there is a brake beside INDIGO (drivers/aux_brake): it
// ends the movement when we do not say, again and again, that the finger is still there.
// Where it may not go says the keeper: which arrows are off, at which speed and why (HAND, keeper/keeper.js). It also ends what goes too far, and keeps
// the speeds that he has chosen. Nothing in here judges anything.
// A game controller that is paired with the phone moves it too, whatever page is open: its cross as the arrows, its left stick faster
// the further it leans, also askew. Its B, a circle on some, is STOP; its A, a cross on some, says that the star is in the middle.
import { BRAKE, KEEPER, MOUNT, order } from './indigo.js';
import { awake, button, h, put } from './parts.js';
import { text } from './text.js';

const RA = 'MOUNT_MOTION_RA', DEC = 'MOUNT_MOTION_DEC', ARROWS = 'MOUNT_X_STARGO_ARROWS', TUNED = 'MOUNT_X_STARGO_SPEEDS', TOP = 'MOUNT_X_STARGO_TOP_SPEED';
const WAYS = { north: { [DEC]: 'NORTH' }, south: { [DEC]: 'SOUTH' }, east: { [RA]: 'EAST' }, west: { [RA]: 'WEST' } };
const SPEEDS = ['GUIDE', 'CENTERING', 'FIND', 'MAX'];
// Of a mount that lets us choose them, the first three. It has only the fastest one of each kind and a half, a third, a fourth... of it: these
// are those numbers, each clearly slower than the one before. The first speed is then no longer the one of the guide, which stays as it is.
const PARTS = [1, 2, 3, 4, 5, 6, 8, 10, 13, 16, 20, 26, 33, 44, 66, 88, 132];
const TOPS = [9, 8, 6];  // and the last one: these are all that there are
const STILL = 0.8, AGAIN = 200;  // the brake waits for so many seconds, and is told so often (ms)
// Of a controller with the "standard" order of the buttons (w3.org/TR/gamepad): the cross as the arrows stand on the page, and what is on the shoulders.
const CROSS = { 12: 'north', 13: 'south', 14: 'east', 15: 'west' }, A = 0, B = 1, SHOULDERS = { 4: -1, 5: 1 };
// A stick that nobody touches does not stand at 0. At its rim it is held without looking, so the fastest speed needs no more room than
// that, and the others share the rest. A speed is left only when it is left clearly.
const REST = 0.2, RIM = 0.92, CLEAR = 0.03;

export function moving(app) {
  const { indigo } = app;
  const speed = () => SPEEDS.includes(app.saved.speed) ? app.saved.speed : 'CENTERING';
  const top = () => indigo.mirror.value(TOP, 'TOP');
  const tuned = () => 'FIND' in indigo.mirror.items(TUNED), parts = () => SPEEDS.slice(0, 3).map(s => indigo.mirror.value('SPEEDS', s, KEEPER));
  const times = (n, part = parts()[n]) => indigo.mirror.items(TUNED)[n < 2 ? 'CENTERING' : 'FIND'].max / part;  // the speed of the stars
  // The next one in PARTS that is faster (-1) or slower (1), as long as the three stay in their order.
  function next(n, way) {
    const part = PARTS[PARTS.indexOf(parts()[n]) + way], speed = part && times(n, part);
    return speed && !(n > 0 && speed <= times(n - 1) || n < 2 && speed >= times(n + 1)) && parts().with(n, part);
  }
  // What − and + do to the speed n, or nothing when it is the last one.
  function change(n, way) {
    const to = n < 3 ? next(n, way) : TOPS[TOPS.indexOf(top()) + way];
    return to && (() => n < 3 ? indigo.change('SPEEDS', { GUIDE: to[0], CENTERING: to[1], FIND: to[2] }, KEEPER) : indigo.change(TOP, { TOP: to }));
  }
  const fast = n => n < 3 ? text.move.times(times(n)) : text.move.tops[top()];
  // A StarGO turns its motor always the same way for the same arrow, so past the pole its north goes south: the hand on the mount
  // wants that, the eye on the map does not. Our driver of it does either; of another mount INDIGO says north and means it.
  const choice = () => 'SKY' in indigo.mirror.items(ARROWS), arrows = () => indigo.mirror.value(ARROWS, 'SKY') ? 'SKY' : 'MOTOR';
  const turned = () => choice() && arrows() === 'MOTOR' && indigo.mirror.value('MOUNT_SIDE_OF_PIER', 'EAST');
  // Why the arrow is off, in words, or nothing. Of no arrow: why all of them are, at every speed.
  const hand = way => indigo.guarded() ? indigo.mirror.value('HAND', way, KEEPER).split(',') : SPEEDS.map(() => 'none');
  const say = why => why ? text.move[why] || text.refused[why]() : '';
  const no = (want, at = pace ?? speed()) => {
    if (want) return say(Object.values(want).map(way => hand(way)[SPEEDS.indexOf(at)]).find(Boolean));
    const [first, ...others] = ['NORTH', 'SOUTH', 'EAST', 'WEST'].flatMap(hand);
    return others.every(why => why === first) ? say(first) : '';
  };
  let held = {}, pace = null, beat = null;  // what moves: { property: item }
  let taken = new Set();                    // of these INDIGO has said that they move
  let began = 0, last = null;               // the last movement: { by, why, seconds }, who ended it and how long it was. The menu shows it
  let alone = false;                        // it turns for the page of the pole: no finger holds it, so none that goes up ends it

  const brake = seconds => indigo.tell(order(BRAKE, 'BRAKE', { SECONDS: seconds, STOPS: indigo.stops() ?? -1 }));

  // `by`: who ends it, when it wants nothing.
  function move(want, at = speed(), own = false, by = 'pad') {
    if (no(want, at)) [want, by] = [{}, 'no'];
    alone = own;
    ended(want, by);
    const ends = Object.keys(held).filter(name => !want[name]), moves = Object.keys(want), faster = at !== pace;
    const had = held;
    held = want;
    if (moves.length) {
      brake(STILL);  // before the order that moves
      beat ??= setInterval(brake, AGAIN, STILL);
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
  }

  // `why`, when it was not the finger: what the keeper says.
  function ended(want, by, why) {
    if (!Object.keys(held).length && Object.keys(want).length) began = performance.now();
    if (Object.keys(held).length && !Object.keys(want).length) last = { by, why: why || by === 'no' && (no() || no(held)), seconds: (performance.now() - began) / 1000 };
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

  // Somebody else has ended it: STOP, the keeper, or the brake. What the controller still says does not count until it is let go.
  let spent = false;
  function drop(by = 'STOP', why) {
    ended({}, by, why);
    held = {};
    taken.clear();
    spent = true;
    rest();
  }

  // Where the left stick leans: eight ways, and as many steps as there are speeds.
  let step = 0;
  function lean([x = 0, y = 0] = []) {
    const far = Math.min(1, Math.hypot(x, y)), all = SPEEDS.length, end = n => REST + n * (RIM - REST) / (all - 1);
    if (far < REST) { step = 0; return null; }
    if (!step || far > end(step) + CLEAR || far < end(step - 1) - CLEAR) step = 1 + SPEEDS.slice(1).filter((_, n) => far > end(n + 1)).length;
    const askew = Math.sin(Math.PI / 8) * far;
    return [{ ...(Math.abs(y) > askew && WAYS[y < 0 ? 'north' : 'south']), ...(Math.abs(x) > askew && WAYS[x < 0 ? 'east' : 'west']) }, SPEEDS[step - 1]];
  }

  // The browser tells nothing about buttons: somebody has to look. And always, also without a controller: an iPhone listens to it only
  // for a page that has just looked, and after a while in another app it would never be told of it again.
  // It also gives it only to a page that he has touched since he came back to it (UIGamepadProviderIOS.mm of WebKit): nothing in here
  // can ask for it, he has to be told. Then a button has to be pressed: the stick alone does not wake it (GameControllerGamepadProvider.mm).
  let down = [], pad = false, told = 'null', deaf = false;
  function look() {
    const found = navigator.getGamepads?.().find(p => p?.connected && p.mapping === 'standard'), before = down;
    down = found ? found.buttons.flatMap((b, n) => b.pressed ? [n] : []) : [];
    const pressed = n => down.includes(n) && !before.includes(n), way = CROSS[down.find(n => CROSS[n])];
    if (pressed(B)) document.getElementById('stop').click();
    else if (pressed(A)) app.here();
    for (const n in SHOULDERS) if (pressed(+n)) { app.save({ speed: SPEEDS[SPEEDS.indexOf(speed()) + SHOULDERS[n]] || speed() }); app.say(text.move.now(SPEEDS.indexOf(speed()) + 1, SPEEDS.length)); }
    const want = way ? [WAYS[way], speed()] : lean(found?.axes), now = JSON.stringify(want);
    if (!want) spent = false;
    if (now !== told && !spent) {
      if (want && told === 'null') app.say(no(...want));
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
    turn: way => move({ [RA]: way }, SPEEDS.at(-1), true), leave: () => move({ [DEC]: 'SOUTH' }, SPEEDS.at(-2), true), rest: () => release('done'), last: () => last, turns: () => alone && Object.keys(held).length > 0,
    // At every news from INDIGO: somebody else may have ended it, or the keeper has not let it begin.
    watch() {
      if (!Object.keys(held).length) return;
      if (!indigo.live) return release('line');
      if (indigo.mirror.value('COMMAND', 'OTHER', KEEPER)) return drop('other');
      if (indigo.refusal) return drop('no', app.refused(indigo.refusal));
      for (const [name, item] of Object.entries(held)) {
        if (indigo.mirror.value(name, item)) taken.add(name);
        else if (taken.has(name)) return drop(app.stopped() ? 'no' : 'mount', app.stopped());
      }
    },
    page: {
      what: () => indigo.live,
      // The arrows are made once: a button that is made again under a finger would not feel it go up.
      build: () => [app.tabs('move'), h('div', { className: 'rows' }, h('div', { className: 'verdict' }), h('div', { className: 'pad' }, ...Object.keys(WAYS).map(arrow)), h('div', { className: 'sets' }), h('div', { className: 'sets home' }), h('div', { className: 'sets touch' }))],
      fill(box) {
        const why = no(), ways = Object.values(WAYS).map(way => no(way)), [words, arrowPad, sets, home, touch] = ['.verdict', '.pad', '.sets', '.home', '.touch'].map(c => box.querySelector(c));
        const axes = app.axes();
        const shut = ways.find(Boolean);
        put(words, [why, shut, ways.every(Boolean), app.note(), app.where(), axes && text.move.axes(axes), pad, app.saved.pad, app.padWords()], () => [h('h1', {}, why || app.note() || text.move.hold), h('p', {}, app.where()), axes && h('p', {}, text.move.axes(axes)), why && !ways.every(Boolean) && h('p', {}, text.move.wayOut), !why && shut && h('p', { className: 'loud' }, shut),
          (pad || app.saved.pad) && h('p', {}, pad ? text.move.pad : text.move.noPad), app.padWords() && h('p', {}, app.padWords())]);
        for (const [way, e] of Object.keys(WAYS).map((way, n) => [way, arrowPad.children[n]])) {
          e.disabled = Boolean(no(WAYS[way]));
          const name = text.move[!turned() ? way : { north: 'south', south: 'north' }[way] || way];
          if (e.textContent !== name) e.textContent = name;
          e.classList.toggle('held', Object.entries(WAYS[way]).every(([name, item]) => held[name] === item));
        }
        const n = SPEEDS.indexOf(speed()), own = tuned(), { parked, moving, tracking } = app.mount(), here = app.parkHere();
        put(sets, [n, own && [0, 1, 2, 3].map(fast), tracking, choice() && arrows()], () => [
          h('section', {}, h('h2', {}, own ? text.move.inStars : text.move.speed), h('div', { className: own ? 'pair' : '' }, ...SPEEDS.map((s, i) => h('button', { onclick: () => app.save({ speed: s }), className: i === n ? 'chosen' : '' }, i + 1, own && h('small', {}, fast(i))))),
            own && h('div', {}, button('−', change(n, 1), '', !change(n, 1)), h('b', {}, fast(n)), button('+', change(n, -1), '', !change(n, -1))),
            own && n === 3 && h('p', { className: 'key' }, text.move.gotos)),
          h('section', {}, h('h2', {}, text.move.follow), h('div', {}, ...[true, false].map(on => button(on ? text.move.yes : text.move.no,
            () => indigo.change('MOUNT_TRACKING', { [on ? 'ON' : 'OFF']: true }), on === tracking ? 'chosen' : '')))),
          choice() && h('section', {}, h('h2', {}, text.move.arrows), h('div', {}, ...['MOTOR', 'SKY'].map(a => button(text.move[a], () => indigo.change(ARROWS, { [a]: true }), a === arrows() ? 'chosen' : '')))),
        ]);
        // The keeper has the marks, and takes the degrees from the mount itself. The buttons are off where it would refuse.
        const { marks, before, broken } = app.limits(), tell = (name, items) => () => indigo.change(name, items, KEEPER);
        put(touch, [marks, before, broken, Boolean(axes?.ra), moving], () => [
          h('section', {}, h('h2', {}, text.touch.title), h('p', { className: broken ? 'loud' : '' }, broken ? text.touch.broken : text.touch.how), h('div', {}, broken ? button(text.touch.forget, tell('SETTINGS', { FORGET: true })) : button(text.touch.here, tell('MARK', { HERE: true }), '', !axes?.ra || moving)),
            ...marks.map(m => h('div', { className: 'mark' }, h('span', {}, text.touch.mark(m)), button(text.touch.remove, tell('UNMARK', { RA: m.ra, DEC: m.dec }))))),
          marks.length > 0 && h('section', {}, h('h2', {}, text.touch.before), h('div', {}, button('−', tell('LIMITS', { BEFORE: before - 1 }), '', before <= 1), h('b', {}, `${before}°`), button('+', tell('LIMITS', { BEFORE: before + 1 }), '', before >= 10))),
        ]);
        put(home, [Boolean(here), parked, moving], () => here && h('section', {}, h('h2', {}, text.move.home), h('div', {}, button(text.move.parkHere, here, '', parked || moving))));
      },
    },
  };
}
