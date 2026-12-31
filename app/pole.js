// The axis of the mount to the pole, with a PoleMaster: a camera that turns with the right ascension and looks along the axis. The mount turns
// by itself to one side and to the other, and from three pictures the page knows where the axis is in the camera. From then on one picture
// is enough to say how far it is from the pole, again and again, while he turns the knobs. The calculation is in axis.js.
// Who looks through the polar scope instead finds its light here, of a StarGO with our driver.
import { GUIDER } from './indigo.js';
import { axis, earth, pole, spot, wrong } from './axis.js';
import { awake, button, h, put, view } from './parts.js';
import { text } from './text.js';

const LENS = 25 / 0.00375;       // its focal length, in points of its sensor
const SIDE = 25;                 // degrees to each side: enough for some seconds of arc, and little for the cables
const OFF = 1;                   // degrees that the declination is away from the pole while it turns
const EXPOSURES = [1, 2, 4];     // seconds, until the stars are there
const GOOD = 1;                  // minute of arc
const LIGHT = 'MOUNT_X_STARGO_POLAR_LIGHT';

export function polar(app, hand) {
  const { indigo } = app;
  const camera = () => app.saved.pole || Object.keys(indigo.mirror.items('FILTER_CCD_LIST', GUIDER)).find(name => name.includes('PoleMaster'));
  const value = (name, item) => indigo.mirror.value(name, item, camera()), state = name => indigo.mirror.state(name, camera());
  const tell = (name, items) => indigo.change(name, items, camera());

  // What goes on: { step, part } while it learns, { off } when the axis is known, { why } when it did not go well.
  let run = null;
  let seat = null;   // how the camera sits on the axis, from the last time: { at, look }. True until somebody takes it off
  let seconds = EXPOSURES[0];

  // ---- one picture, and what is in it

  let seen = () => {}, asked = 0;
  const eye = view(app, { faint: true, seen: (points, when, width, height) => seen({ points, width, height }), marks: (ink, at) => {
    const all = run?.last?.points || [];
    for (const [x, y] of all) { ink.beginPath(); ink.arc(...at(x, y), 7, 0, 7); ink.stroke(); }
  } });
  const within = (promise, time) => Promise.race([promise, new Promise(done => setTimeout(done, time * 1000, null))]);

  async function photo() {
    const before = Date.now(), came = m => m.state('CCD_PREVIEW_IMAGE', camera()) === 'Ok' && m.at('CCD_PREVIEW_IMAGE', camera()) > before;
    tell('CCD_EXPOSURE', { EXPOSURE: seconds });
    if (!await indigo.until(m => came(m) || state('CCD_EXPOSURE') === 'Alert' && m.at('CCD_EXPOSURE', camera()) > before, seconds + 8) || !came(indigo.mirror)) return null;
    const offered = indigo.mirror.at('CCD_PREVIEW_IMAGE', camera()), stars = new Promise(done => { seen = done; });
    eye.show(value('CCD_PREVIEW_IMAGE', 'IMAGE'), offered);
    const found = await within(stars, 8);
    return found && { ...found, when: offered - seconds * 500 };
  }

  const reader = new Worker('axis-worker.js', { type: 'module' });
  function read({ points, when, width, height }) {
    const id = ++asked;
    return within(new Promise(done => {
      reader.onmessage = ({ data }) => data.id === id && done(data.answer);
      reader.postMessage({ id, points, when, how: { width, height, lens: LENS, known: seat?.look } });
    }), 20);
  }

  // How the camera looks at the sky and the Earth, or null. `mine` keeps what was seen, for the page.
  async function look(mine) {
    const picture = await photo();
    mine.last = picture;
    const answer = picture && await read(picture);
    return answer && { ...answer, ground: earth(picture.when, app.site().lon) };
  }

  // ---- the turning

  const ra = () => indigo.mirror.value('MOUNT_EQUATORIAL_COORDINATES', 'RA') * 15;
  const away = () => 90 - Math.abs(indigo.mirror.value('MOUNT_EQUATORIAL_COORDINATES', 'DEC'));
  const between = (a, b) => ((a - b + 540) % 360 + 360) % 360 - 180;

  // On the pole itself a StarGO says the same right ascension however far it turns, and nothing here would end that (MEASURED: 76 degrees, not one
  // of them told). So the declination goes a little away first. The camera sits on the axis and does not feel it.
  async function turn(way, by) {
    if (away() < OFF && !await until(() => away() >= OFF, () => hand.leave(), 20)) return false;
    const from = ra();
    return until(() => away() > 0 && Math.abs(between(ra(), from)) >= by, () => hand.turn(way), 60);
  }
  async function until(there, begin, seconds) {
    begin();
    await indigo.until(() => !hand.turns() || there(), seconds);
    const good = hand.turns() && there();
    hand.rest();
    return await indigo.until(() => !app.mount().moving, 5) && good;
  }

  // ---- all of it

  const leave = () => { if (camera()) tell('CONNECTION', { DISCONNECTED: true }); };

  function end(why) {
    if (!run) return;
    if (run.step === 'turn') hand.rest();
    run = why ? { why } : null;
    awake('pole', false);
    leave();
    app.draw();
  }

  async function start(again) {
    const no = !app.site() ? text.refused.site() : app.site().lat < 0 ? text.pole.south : again && hand.no();
    if (no) return app.say(no);
    app.say('');
    const mine = run = { step: 'camera' }, gone = () => run !== mine, name = camera();
    const step = (what, part) => { mine.step = what; mine.part = part; app.draw(); };
    awake('pole', true);
    app.draw();
    indigo.know(name);
    await indigo.until(m => m.state('CONNECTION', name), 5);
    if (!value('CONNECTION', 'CONNECTED')) tell('CONNECTION', { CONNECTED: true });
    const ready = await indigo.until(() => value('CONNECTION', 'CONNECTED') && state('CONNECTION') === 'Ok' && state('CCD_EXPOSURE'), 15);
    if (gone()) return;
    if (!ready) return end(text.failed.device);
    tell('CCD_PREVIEW', { ENABLED: true });
    tell('CCD_JPEG_SETTINGS', { QUALITY: 90 });
    if (again) {
      seat = null;
      const answers = [];
      for (const [n, turning] of [null, ['WEST', SIDE], ['EAST', 2 * SIDE], ['WEST', SIDE]].entries()) {
        if (turning) {
          step('turn', n);
          if (!await turn(...turning)) return gone() || end(text.pole.halted);
        }
        if (gone()) return;
        step('look', n + 1);
        let answer = null;
        for (const s of n ? [seconds] : EXPOSURES) {
          seconds = s;
          answer = await look(mine);
          if (answer || gone()) break;
        }
        if (gone()) return;
        if (!answer) return end(n ? text.pole.covered : text.pole.dark(mine.last?.points.length || 0));
        answers.push(answer);
      }
      const { at } = axis(answers);
      seat = { at, look: answers[0] };
    }
    step('live');
    while (!gone()) {
      const answer = await look(mine);
      if (gone()) return;
      mine.off = answer && { ...wrong(seat.at, answer), found: answer.found };
      app.draw();
      if (!answer) await indigo.until(() => true, 10);  // the phone was away
    }
  }

  // ---- the page

  const map = h('canvas', { className: 'view' });
  new ResizeObserver(() => run?.off && target(map, run.off, app.saved.day)).observe(map);

  function verdict() {
    const stop = [text.pole.end, () => end()], begin = [text.pole.start, () => start(true), true];
    if (!camera()) return { title: text.pole.title, lines: [text.pole.none] };
    if (!run || run.why) {
      return { title: run?.why || text.pole.title, lines: run?.why ? [] : seat ? [text.pole.known] : [text.pole.before, text.pole.turns(SIDE)],
        acts: seat ? [[text.pole.resume, () => start(false), true], [text.pole.again, () => start(true)]] : [begin] };
    }
    const { step, part, off } = run;
    if (step !== 'live') return { title: text.pole[step](part), lines: [text.pole[`${step}Text`]], acts: [stop] };
    if (!off) return { title: text.pole.blind, lines: [text.pole.blindText], acts: [stop] };
    const far = Math.hypot(off.up, off.right);
    return { title: far < GOOD ? text.pole.good : text.pole.up(off.up), second: far >= GOOD && text.pole.right(off.right),
      lines: [text.pole.left(far), far < GOOD ? text.pole.goodText : text.pole.side, text.pole.found(off.found)], acts: [stop] };
  }

  return {
    end, running: () => Boolean(run) && !run.why,
    page: {
      what: () => indigo.live,
      build: () => h('div', { className: 'rows' }, h('div', { className: 'verdict' }), map, eye.canvas, h('div', { className: 'sets' })),
      fill(box) {
        const words = box.querySelector('.verdict'), v = verdict();
        map.hidden = !run?.off;
        eye.canvas.hidden = !run || Boolean(run.off) || eye.empty();
        if (run?.off) target(map, run.off, app.saved.day);
        put(words, [v.title, v.second, v.lines, app.note(), v.acts?.map(a => a[0])], () => [h('h1', {}, v.title), v.second && h('h1', {}, v.second), ...(v.lines || []).filter(Boolean).map(l => h('p', {}, l)),
          app.note() && h('p', { className: 'loud' }, app.note()), h('div', {}, ...(v.acts || []).map(([label, act, main]) => button(label, act, main ? 'main' : '')))]);
        const light = indigo.mirror.value(LIGHT, 'LIGHT');
        put(box.querySelector('.sets'), [light], () => [light !== undefined && h('section', {}, h('h2', {}, text.pole.light),
          h('div', { className: 'ten' }, ...Array.from({ length: 10 }, (_, n) => button(String(n), () => indigo.change(LIGHT, { LIGHT: n }), n === light ? 'chosen' : ''))), h('small', {}, text.pole.lightText))]);
      },
    },
  };
}

// The pole in the middle and the axis where it is now, as he sees them who looks north. The rings come nearer as he does.
function target(paper, { up, right }, day) {
  const { clientWidth: width, clientHeight: height } = paper, dots = Math.min(devicePixelRatio, 2), ink = paper.getContext('2d');
  paper.width = width * dots;
  paper.height = height * dots;
  ink.scale(dots, dots);
  ink.translate(width / 2, height / 2);
  const far = Math.hypot(up, right), ring = [2, 5, 10, 20, 50, 100, 200, 500].find(r => r >= far) || far, scale = (height / 2 - 16) / ring;
  const [strong, weak] = day ? ['#000', '#bbb'] : ['#ff3a28', '#5a140d'];
  ink.font = '13px -apple-system, system-ui, sans-serif';
  ink.strokeStyle = weak;
  for (const r of [ring / 2, ring]) { ink.beginPath(); ink.arc(0, 0, r * scale, 0, 7); ink.stroke(); }
  ink.fillStyle = strong;
  ink.fillText(`${text.number(ring)}′`, 4, -ring * scale + 14);
  ink.strokeStyle = strong;
  ink.lineWidth = 3;
  ink.beginPath();
  ink.arc(0, 0, 9, 0, 7);
  ink.stroke();
  const x = -right * scale, y = up * scale;
  ink.beginPath();
  for (const [a, b] of [[1, 0], [0, 1]]) for (const s of [-1, 1]) { ink.moveTo(x + 4 * s * a, y + 4 * s * b); ink.lineTo(x + 16 * s * a, y + 16 * s * b); }
  ink.stroke();
}
