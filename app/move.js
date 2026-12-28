// Moving by hand, for the last bit: an arrow moves the telescope as long as a finger is on it. Whatever ends the finger ends the
// movement: the finger that goes up, another page, a phone that sleeps. When the connection goes away INDIGO stops the mount
// by itself, a few seconds later (docs/findings.md): that is why only the two slow speeds of the mount are here.
import { MOUNT, order } from './indigo.js';
import { button, h, put } from './parts.js';
import { text } from './text.js';

const WAYS = {
  north: ['MOUNT_MOTION_DEC', 'NORTH'], south: ['MOUNT_MOTION_DEC', 'SOUTH'], east: ['MOUNT_MOTION_RA', 'EAST'], west: ['MOUNT_MOTION_RA', 'WEST'],
};
const SPEEDS = ['GUIDE', 'CENTERING'];

// `no` says why the telescope may not move from where it is, or nothing.
export function moving(app, no) {
  const { indigo } = app;
  const speed = () => SPEEDS.includes(app.saved.speed) ? app.saved.speed : 'CENTERING';
  let held = null;

  function press(way) {
    release();
    if (no()) return;
    held = way;
    indigo.change('MOUNT_SLEW_RATE', { [speed()]: true });
    indigo.change(WAYS[way][0], { [WAYS[way][1]]: true });
    app.draw();
  }

  function release() {
    if (!held) return;
    const [name, item] = WAYS[held];
    held = null;
    indigo.tell(order(MOUNT, name, { [item]: false }));
    indigo.until(m => m.state(name) !== 'Busy' && !m.value(name, item), 1).then(good => good || indigo.abort());
    app.draw();
  }
  for (const end of ['pointerup', 'pointercancel', 'blur', 'pagehide']) addEventListener(end, release);
  document.addEventListener('visibilitychange', release);

  const arrow = way => h('button', { className: way, onpointerdown: () => press(way) }, text.move[way]);

  return {
    // At every news from INDIGO: it may have come too low, or too near the Sun.
    watch() { if (held && (!indigo.live || no())) release(); },
    page: {
      what: () => indigo.live,
      // The arrows are made once: a button that is made again under a finger would not feel it go up.
      build: () => [app.tabs('move'), h('div', { className: 'rows' }, h('div', { className: 'verdict' }), h('div', { className: 'pad' }, ...Object.keys(WAYS).map(arrow)), h('div', { className: 'sets' }))],
      fill(box) {
        const why = no(), [words, pad, sets] = ['.verdict', '.pad', '.sets'].map(c => box.querySelector(c));
        put(words, [why, app.where()], () => [h('h1', {}, why || text.move.hold), h('p', {}, app.where())]);
        for (const [way, e] of Object.keys(WAYS).map((way, n) => [way, pad.children[n]])) {
          e.disabled = Boolean(why);
          e.classList.toggle('held', held === way);
        }
        put(sets, speed(), () => h('section', {}, h('h2', {}, text.move.speed), h('div', {}, ...SPEEDS.map(s => button(text.move[s], () => app.save({ speed: s }), s === speed() ? 'chosen' : '')))));
      },
    },
  };
}
