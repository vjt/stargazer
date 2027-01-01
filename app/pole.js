// The axis of the mount to the pole, with a PoleMaster: a camera that turns with the right ascension and looks along the axis. From the first moment the
// page shows what the camera sees. When the stars are there the mount turns by itself to one side and to the other, and from two pictures on the page
// knows where the axis is in the camera. From then on one picture is enough to say how far it is from the pole, again and again, while he turns the
// knobs. The calculation is in axis.js.
// Who looks through the polar scope instead finds its light here, of a StarGO with our driver.
import { GUIDER } from './indigo.js';
import { axis, earth, sky, spot, wrong } from './axis.js';
import { awake, button, h, put, view } from './parts.js';
import { text } from './text.js';

const LENS = 25 / 0.00375;       // its focal length, in points of its sensor
const SECONDS = 1;               // of a picture. MEASURED between clouds: a star of magnitude 5 is 140 to 210 of 255 over the sky, and 20 are enough; clouds
                                 // over a town are in the middle of the scale, and in 2 s almost white
const FIRST = 3;                 // pictures, some ten seconds: when the stars come later than that, he may have gone to look at something else
const SIDE = 25;                 // degrees from home to each side: enough for some seconds of arc, and little for the cables
const COAST = 5;                 // degrees: so much before its place the motor is told to stop. MEASURED on a StarGO at its highest speed: it went 2.5 and 3.9 too far
const OFF = 1;                   // degrees that the declination is away from the pole while it turns
const APART = 10;                // degrees between two pictures that are enough for an answer: 27 gave 0.2 minutes of arc (MEASURED), so 10 give half a minute
const GOOD = 1;                  // minute of arc
const STILL = 0.1;               // the same, and the last digit that he sees. MEASURED: of an axis that nobody turns the answers are within 0.01
const RINGS = [2, 5, 10, 20, 50, 100, 200, 500];  // minutes of arc around the pole
const ZOOM = 600;                // thousandths of a second for another scale. A guess: long enough to be seen, short enough not to be waited for
const LIGHT = 'MOUNT_X_STARGO_POLAR_LIGHT';

export function polar(app, hand) {
  const { indigo } = app;
  const camera = () => app.saved.pole || Object.keys(indigo.mirror.items('FILTER_CCD_LIST', GUIDER)).find(name => name.includes('PoleMaster'));
  let device;        // the camera of what goes on. Its cable may come off, and then no list has it
  const value = (name, item) => indigo.mirror.value(name, item, device), state = name => indigo.mirror.state(name, device);
  const tell = (name, items) => indigo.change(name, items, device);

  // What goes on: { step, part } and what was seen last, { points, rings, found }; `failed`, how many pictures in a row the camera did not give; `late`, one that
  // did not reach the phone; { off }, where the axis was when it was seen last, and whether it `moves`. Or { why }, when it did not go well.
  let run = null;
  // How the camera sits on the axis, { camera, at, look, from, when }: true until somebody takes it off, so the phone keeps it.
  const seat = () => app.saved.seat?.camera === camera() ? app.saved.seat : null;

  // ---- one picture, and what is in it

  let seen = () => {}, asked = 0;
  const eye = view(app, { seen: (points, when, width, height) => seen({ points, when, width, height }), marks: (ink, at) => {
    // Of the picture before: this one is not read yet, and as long as the mount stands still they are the same.
    for (const [x, y] of run?.rings || []) { ink.beginPath(); ink.arc(...at(x, y), 7, 0, 7); ink.stroke(); }
  } });
  const within = (promise, time) => Promise.race([promise, new Promise(done => setTimeout(done, time * 1000, null))]);

  const ready = () => value('CONNECTION', 'CONNECTED') && state('CONNECTION') === 'Ok' && value('CCD_PREVIEW', 'ENABLED');
  // The camera, connected and with pictures for a phone. Also when its cable was off for a while.
  async function connect(mine) {
    indigo.know(device);
    await indigo.until(() => state('CONNECTION'), 5);
    if (run !== mine) return false;
    if (!value('CONNECTION', 'CONNECTED')) tell('CONNECTION', { CONNECTED: true });
    if (!await indigo.until(() => value('CONNECTION', 'CONNECTED') && state('CONNECTION') === 'Ok' && state('CCD_EXPOSURE'), 15) || run !== mine) return false;
    tell('CCD_JPEG_SETTINGS', { QUALITY: 90 });
    tell('CCD_PREVIEW', { ENABLED: true });
    return indigo.until(ready, 5);
  }

  // True when the camera has given a new picture.
  async function expose(mine) {
    if (!ready() && !await connect(mine)) return false;
    tell('CCD_EXPOSURE', { EXPOSURE: SECONDS });
    // A camera that was just connected offers the last picture of the time before (MEASURED). New is what comes once this order has been taken.
    if (!await indigo.until(() => state('CCD_EXPOSURE') === 'Busy', 5)) return false;
    const begun = Date.now(), fresh = () => state('CCD_PREVIEW_IMAGE') === 'Ok' && indigo.mirror.at('CCD_PREVIEW_IMAGE', device) > begun;
    await indigo.until(() => state('CCD_EXPOSURE') === 'Alert' || state('CCD_EXPOSURE') !== 'Busy' && fresh(), SECONDS + 8);
    return state('CCD_EXPOSURE') === 'Ok' && fresh();
  }

  // One picture of the camera: the moment at which INDIGO offered it, or null.
  async function shoot(mine) {
    if (!await indigo.until(() => true, 10)) return null;  // the phone was away
    const came = await expose(mine);
    if (run !== mine || !indigo.live) return null;
    if (came) { mine.failed = 0; return indigo.mirror.at('CCD_PREVIEW_IMAGE', device); }
    Object.assign(mine, { failed: mine.failed + 1, points: null, found: null, rings: [] });
    app.draw();
    return within(new Promise(() => {}), SECONDS);  // one that is refused at once is not asked for a hundred times in a second
  }

  const reader = new Worker('axis-worker.js', { type: 'module' });
  function read({ points, when, width, height }) {
    const id = ++asked;
    return within(new Promise(done => {
      reader.onmessage = ({ data }) => data.id === id && done(data.answer);
      reader.postMessage({ id, points, when, how: { width, height, lens: LENS, known: seat()?.look } });
    }), 20);
  }

  // What is in it: how the camera looks at the sky and the Earth, or null. `mine` keeps what was seen, for the page.
  async function look(mine, offered) {
    if (!offered) return null;
    const came = new Promise(done => { seen = found => found.when === offered && done(found); });
    eye.show(value('CCD_PREVIEW_IMAGE', 'IMAGE'), offered);
    const found = await within(came, 8), picture = found && { ...found, when: offered - SECONDS * 500 }, answer = found && await read(picture);
    Object.assign(mine, { late: !found, points: found?.points, found: answer?.found, rings: answer ? stars(picture, answer) : [] });
    app.draw();
    return answer && { ...answer, ground: earth(picture.when, app.site().lon) };
  }
  // The points that are stars of the list. Among lit clouds a third are not (MEASURED).
  function stars({ points, when, width, height }, answer) {
    const places = sky(when).map(star => answer.look.map(row => row[0] * star[0] + row[1] * star[1] + row[2] * star[2])).filter(at => at[2] > 0).map(at => spot(at, answer, { width, height }));
    return points.filter(([x, y]) => places.some(([a, b]) => Math.hypot(x - a, y - b) < 3));
  }

  // ---- the turning

  const away = () => 90 - Math.abs(indigo.mirror.value('MOUNT_EQUATORIAL_COORDINATES', 'DEC'));
  const turned = () => app.axes()?.ra ?? NaN;  // degrees from home to the west, as the mount counts them. So turns never add up, whoever ended the one before

  // To so many degrees from home. On the pole itself a StarGO says the same right ascension however far it turns, and nothing here would end that (MEASURED:
  // 76 degrees, not one of them told). So the declination goes a little away first. The camera sits on the axis and does not feel it.
  async function turn(to) {
    if (away() < OFF && !await until(() => away() >= OFF, () => hand.leave(), 20)) return false;
    await indigo.until(() => Number.isFinite(turned()), 5);  // the keeper says it a moment later
    const left = to - turned(), way = Math.sign(left);
    if (Math.abs(left) <= COAST) return true;
    return Number.isFinite(left) && until(() => way * (to - turned()) <= COAST, () => hand.turn(way > 0 ? 'WEST' : 'EAST'), 10 + Math.abs(left));  // a StarGO makes 2 degrees in a second
  }
  async function until(there, begin, seconds) {
    begin();
    await indigo.until(() => !hand.turns() || there(), seconds);
    const good = hand.turns() && there();
    hand.rest();
    return await indigo.until(() => !app.mount().moving, 5) && good;
  }

  // ---- all of it

  function end(why) {
    if (!run) return;
    if (run.step === 'turn') hand.rest();
    run = why ? { why } : null;
    awake('pole', false);
    tell('CONNECTION', { DISCONNECTED: true });
    app.draw();
  }

  async function start(again) {
    const no = !app.site() ? text.refused.site() : app.site().lat < 0 ? text.pole.south : again && (hand.no() || !app.mount().known && text.refused.lost());
    if (no) return app.say(no);
    app.say('');
    device = camera();
    const mine = run = { step: 'look', failed: 0 }, gone = () => run !== mine;
    const step = (what, part) => { Object.assign(mine, { step: what, part }); app.draw(); };
    eye.clear();
    awake('pole', true);
    app.draw();
    if (again && !await learn(mine, gone, step)) return;
    step('live');
    // He turns a knob and looks at the number. So the camera takes one picture after the other, and the newest is read meanwhile: a slow phone leaves some out.
    let newest = null, reads = false;
    async function follow() {
      reads = true;
      for (let last = null; last !== newest && !gone();) {
        last = newest;
        const answer = await look(mine, last);
        if (!answer || gone()) continue;
        const off = wrong(app.saved.seat.at, answer);
        mine.moves = mine.off && Math.hypot(off.up - mine.off.up, off.right - mine.off.right) > STILL;
        mine.off = off;
        app.draw();
      }
      reads = false;
    }
    while (!gone()) {
      newest = await shoot(mine) || newest;
      if (!reads) follow();
    }
  }

  // Where the axis is in the camera. False when it came to an end before.
  async function learn(mine, gone, step) {
    let answer = null;
    for (let n = 1; ; n++) {
      answer = await look(mine, await shoot(mine));
      if (gone()) return false;
      if (answer && (n <= FIRST || mine.go)) break;
      mine.go = false;
      step(answer ? 'ready' : 'look');
    }
    app.save({ seat: null });
    const answers = [answer];
    let known = false;
    for (const [n, to] of [Math.abs(turned()) > COAST && 0, SIDE, -SIDE, 0].entries()) {
      if (to === false) continue;
      Object.assign(mine, { points: null, rings: [] });
      step('turn', n);
      if (!await turn(to)) { if (!gone()) end(text.pole.halted); return false; }
      step('look');
      answer = null;
      // Without an answer it waits here for the stars. With one, a picture that is missing only makes it less exact.
      for (let tries = 1; !answer && !(known && tries > FIRST); tries++) {
        answer = await look(mine, await shoot(mine));
        if (gone()) return false;
      }
      if (!answer) continue;
      answers.push(answer);
      const { at, apart } = axis(answers), { focal, mirrored } = answer;
      if (apart < APART) continue;
      known = true;
      mine.off = wrong(at, answer);
      app.save({ seat: { camera: device, at, look: { focal, mirrored }, from: answers.length, when: Date.now() } });
    }
    return true;
  }

  // ---- the page

  const map = h('canvas', { className: 'view' });
  new ResizeObserver(aim).observe(map);
  // The scale follows him, and he sees it move: otherwise the cross seems to jump away from the pole when he comes near.
  let zoom = null, frame;
  function aim() {
    if (map.hidden || !run?.off) return;
    const far = Math.hypot(run.off.up, run.off.right), to = RINGS.find(r => r >= far) || far, now = performance.now();
    if (to !== zoom?.to) zoom = { from: zoom && !matchMedia('(prefers-reduced-motion: reduce)').matches ? zoom.edge : to, to, since: now };
    const part = Math.min((now - zoom.since) / ZOOM, 1);
    zoom.edge = zoom.from * (to / zoom.from) ** part;
    target(map, run.off, zoom.edge, app.saved.day);
    cancelAnimationFrame(frame);
    if (part < 1) frame = requestAnimationFrame(aim);
  }

  function verdict() {
    const { why, step, part, off, moves, failed, late, points, found } = run || {}, kept = seat(), stop = [text.pole.end, () => end()];
    const ahead = [Math.abs(turned()) > COAST && text.pole.back(turned()), text.pole.turns(SIDE)];
    if (!run || why) {
      if (!camera()) return { title: text.pole.title, lines: [text.pole.none] };
      return { title: why || text.pole.title, lines: [kept ? text.pole.known(kept.when) : text.pole.before, ...ahead],
        acts: kept ? [[text.pole.resume, () => start(false), true], [text.pole.again, () => start(true)]] : [[text.pole.start, () => start(true), true]] };
    }
    const said = off && text.pole[step === 'live' ? 'was' : 'sofar'](off);
    if (step === 'turn') return { title: text.pole.turn(part), lines: [said, text.pole.turnText], acts: [stop] };
    if (failed) return { title: text.pole.mute, lines: [text.pole.muteText(failed), said], acts: [stop] };
    if (step === 'ready') return { title: text.pole.ready, lines: [text.pole.found(found), ...ahead], acts: [[text.pole.go, () => { run.go = true; run.step = 'look'; app.draw(); }, true], stop] };
    if (late) return { title: text.pole.late, lines: [text.pole.lateText, said], acts: [stop] };
    if (step === 'live' && off && found) {
      const far = Math.hypot(off.up, off.right);
      return { title: far < GOOD ? text.pole.good : text.pole.up(off.up), second: far >= GOOD && text.pole.right(off.right),
        lines: [`${text.pole.left(far)} ${moves ? text.pole.moves : text.pole.still}`, far < GOOD ? text.pole.goodText : text.pole.side, `${text.pole.found(found)}${app.saved.seat.from < 3 ? ` ${text.pole.few}` : ''}`], acts: [stop] };
    }
    if (!points || found) return { title: ready() ? text.pole.look : text.pole.camera, lines: [text.pole.lookText, said], acts: [stop] };
    return { title: text.pole.blind, lines: [text.pole.blindText, said], acts: [stop] };
  }

  return {
    end, running: () => Boolean(run) && !run.why,
    page: {
      what: () => indigo.live,
      build: () => h('div', { className: 'rows' }, h('div', { className: 'verdict' }), map, eye.canvas, h('div', { className: 'sets' })),
      fill(box) {
        const words = box.querySelector('.verdict'), v = verdict();
        const off = run?.step === 'live' && run.found && run.off;
        map.hidden = !off;
        eye.canvas.hidden = !run || Boolean(off) || eye.empty();
        aim();
        put(words, [v.title, v.second, v.lines, app.note(), v.acts?.map(a => a[0])], () => [h('h1', {}, v.title), v.second && h('h1', {}, v.second), ...(v.lines || []).filter(Boolean).map(l => h('p', {}, l)),
          app.note() && h('p', { className: 'loud' }, app.note()), h('div', {}, ...(v.acts || []).map(([label, act, main]) => button(label, act, main ? 'main' : '')))]);
        const light = indigo.mirror.value(LIGHT, 'LIGHT');
        put(box.querySelector('.sets'), [light], () => [light !== undefined && h('section', {}, h('h2', {}, text.pole.light),
          h('div', { className: 'ten' }, ...Array.from({ length: 10 }, (_, n) => button(String(n), () => indigo.change(LIGHT, { LIGHT: n }), n === light ? 'chosen' : ''))), h('small', {}, text.pole.lightText))]);
      },
    },
  };
}

// The pole in the middle and the axis where it is now, as he sees them who looks north. `edge`: so many minutes of arc to the edge.
function target(paper, { up, right }, edge, day) {
  const { clientWidth: width, clientHeight: height } = paper, dots = Math.min(devicePixelRatio, 2), ink = paper.getContext('2d');
  paper.width = width * dots;
  paper.height = height * dots;
  ink.scale(dots, dots);
  ink.translate(width / 2, height / 2);
  const scale = (height / 2 - 16) / edge;
  const [strong, weak] = day ? ['#000', '#bbb'] : ['#ff3a28', '#5a140d'];
  ink.font = '16px -apple-system, system-ui, sans-serif';
  ink.strokeStyle = weak;
  ink.fillStyle = strong;
  for (const r of RINGS.filter(r => r >= edge / 4)) {
    ink.beginPath();
    ink.arc(0, 0, r * scale, 0, 7);
    ink.stroke();
    ink.fillText(`${text.number(r)}′`, 4, -r * scale + 16);
  }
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
