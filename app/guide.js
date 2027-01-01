// The guiding: what INDIGO's guider does, in words, a picture and a graph, and the few orders for it. Before the first one of the evening comes the
// focus of the guide camera, turned by hand: live pictures, and a number that gets smaller (focus.js).
import { GUIDER } from './indigo.js';
import { button, h, put, view } from './parts.js';
import { text } from './text.js';

// Each one is a row with minus and plus: its items, the step, and the property when it is not AGENT_GUIDER_SETTINGS. Without a step: a tenth of all
// that the camera has.
const SETTINGS = {
  drift: [['I_GAIN_RA', 'I_GAIN_DEC'], 0.25],
  memory: [['STACK'], 5],
  strength: [['AGGRESSIVITY_RA', 'AGGRESSIVITY_DEC'], 10],
  exposure: [['EXPOSURE'], 0.5],
  gain: [['GAIN'], 0, 'CCD_GAIN'],
};
const TO_FOCUS = ['exposure', 'gain'];
const ORDERS = ['CALIBRATION_AND_GUIDING', 'CALIBRATION', 'GUIDING'];
const LEGS = [2, 3, 4, 5, 6, 7];  // the phases of a calibration: slack of each axis, then north, south, west, east
const LEG = 11;                   // pictures in each: INDIGO chooses its pulse for 8, then come the first one and some more (measured: 7 to 13)

export function guiding(app, devices) {
  const { indigo } = app;
  const items = name => indigo.mirror.items(name, GUIDER), value = (name, item) => items(name)[item]?.value;

  function now() {
    const phase = value('AGENT_GUIDER_STATS', 'PHASE'), frame = value('AGENT_GUIDER_STATS', 'FRAME') || 0;
    const busy = indigo.live && indigo.mirror.works(GUIDER), running = busy && ORDERS.some(o => value('AGENT_START_PROCESS', o));
    // While it learns, only a message says that the star is gone, and the numbers stand still from then on.
    const [, words, when] = indigo.complaints.findLast(([device]) => device === GUIDER) || [];
    const waits = /waiting for stars/.test(words) && when >= indigo.mirror.at('AGENT_GUIDER_STATS', GUIDER);
    // When the camera or the cable of the pulses goes away INDIGO stays busy and says nothing.
    const gone = running && (devices.gone('guide') || devices.gone('pulses'));
    const failed = indigo.live && !running && phase === 8;
    // A calibration that broke off can leave half of its numbers behind, with phase 8. A guiding that broke off leaves phase 8
    // too, and then the calibration is good: INDIGO said so, if this page was there, and the side of the pier, which a
    // calibration writes last, says it later. Without either we learn again: it costs two minutes, a wrong one costs the evening.
    const calibrated = Boolean(value('AGENT_GUIDER_SETTINGS', 'SPEED_RA'))
      && (phase !== 8 || Boolean(value('AGENT_GUIDER_SETTINGS', 'SIDE_OF_PIER')) || indigo.said(GUIDER).some(s => s.startsWith('Guiding failed')));
    return {
      busy, running, phase, frame, gone, failed, calibrated,
      looks: busy && Boolean(value('AGENT_START_PROCESS', 'PREVIEW')),  // only pictures, whoever wanted them
      broke: failed && calibrated,  // it was guiding, and gave up by itself
      guides: running && !gone && phase === 0,
      lost: running && (waits || phase === 0 && frame > 0 && value('AGENT_GUIDER_STATS', 'SNR') === 0),
    };
  }

  // ---- orders

  let since = 0;  // a picture that INDIGO offered before our last order is of another place
  const end = () => { if (now().busy) indigo.change('AGENT_ABORT_PROCESS', { ABORT: true }, GUIDER); };

  const tell = (name, items) => indigo.change(name, items, GUIDER);
  const free = async () => { end(); return await indigo.until(() => !now().busy, 5) || app.say(text.failed.guide); };  // INDIGO refuses an order while another one runs

  // Only pictures, one after the other, to turn the focus by hand. No star is needed for it.
  async function look() {
    if (!await free()) return;
    app.ask(text.asking, () => {
      tell('CCD_UPLOAD_MODE', { CLIENT: true });
      tell('AGENT_START_PROCESS', { PREVIEW: true });
      since = Date.now();
    }, () => now().looks, 3, text.failed.guide);
  }

  // Calibrates if it must, and guides. INDIGO finds the star by itself when there is none: a place of 0, 0 says that.
  async function start({ star, again } = {}) {
    if (!await free()) return;
    const order = again || !now().calibrated ? 'CALIBRATION_AND_GUIDING' : 'GUIDING';
    app.ask(text.asking, () => {
      tell('AGENT_PROCESS_FEATURES', { ENABLE_LOGGING: true });
      tell('CCD_UPLOAD_MODE', { CLIENT: true });  // one that was the main camera before keeps files: INDIGO goes back to that at the end, and its last picture lands among the others
      tell('CCD_PREVIEW', { ENABLED: true });
      tell('CCD_JPEG_SETTINGS', { QUALITY: 10 });
      if (value('AGENT_GUIDER_SETTINGS', 'STACK') < 5) tell('AGENT_GUIDER_SETTINGS', { STACK: 10 });  // 1, as it comes, switches the integral part off
      if (star) tell('AGENT_GUIDER_STARS', { [star]: true });
      else tell('AGENT_GUIDER_SELECTION', { X: 0, Y: 0 });
      tell('AGENT_START_PROCESS', { [order]: true });
      since = Date.now();
    }, () => now().running, 3, text.failed.guide);
  }

  function set(name, by) {
    const [parts, fixed, property = 'AGENT_GUIDER_SETTINGS'] = SETTINGS[name], { value: old, min, max } = items(property)[parts[0]], step = fixed || (max - min) / 10;
    const next = Math.round(old / step + by) * step, wanted = Math.min(max, Math.max(min, name === 'drift' ? 0 : fixed, fixed ? next : Math.round(next)));
    app.ask('', () => tell(property, Object.fromEntries(parts.map(p => [p, wanted]))), () => value(property, parts[0]) === wanted, 3, text.failed.setting);
  }

  // ---- the graph. Its past is in INDIGO's log, one line for each picture from the second on; what comes after is in the
  // mirror. Whenever the count of the pictures does not go on from ours, we read the log again.

  let points = [], upto = null, reading = false, whole = false, noLog = false;

  async function follow() {
    const { guides, frame } = now();
    if (!guides) { upto = null; points = []; return; }
    if (reading || !frame || upto !== null && (frame === upto || frame === upto - 1)) return;  // at 0 INDIGO has not opened the log yet: there is the one of before, or none
    if (frame === upto + 1 && upto !== null) {
      upto = frame;
      if (frame > 1) points.push({ when: Date.now(), ra: value('AGENT_GUIDER_STATS', 'DRIFT_RA_S'), dec: value('AGENT_GUIDER_STATS', 'DRIFT_DEC_S') });
      return graph();
    }
    reading = true;
    try {
      const answer = await fetch('/guiding', { cache: 'no-store' });
      noLog = !answer.ok;
      points = answer.ok ? past(await answer.text(), Date.parse(answer.headers.get('Date')), Date.now()) : [];
      upto = answer.ok ? points.length + 1 : now().frame;
    } catch { /* no line: the next drawing asks again */ }
    reading = false;
    graph();
    app.draw();
  }

  const paper = h('canvas', { className: 'graph', onclick: () => { whole = !whole; graph(); } });
  new ResizeObserver(graph).observe(paper);  // also when it comes into sight
  function graph() {
    const from = whole ? 0 : Date.now() - 300000;
    plot(paper, points.filter(p => p.when >= from), app.saved.day);
  }

  // ---- the page

  const stars = () => Object.entries(items('AGENT_GUIDER_STARS')).map(([name, { label }]) => [name, ...(label?.match(/[\d.]+/g) || []).map(Number)]).filter(s => s.length === 3);
  const eye = view(app, { faint: true, marks: (ink, at) => {
    ink.globalAlpha = 0.6;
    for (const [, x, y] of stars()) { ink.beginPath(); ink.arc(...at(x, y), 7, 0, 7); ink.stroke(); }
    ink.globalAlpha = 1;
    const x = value('AGENT_GUIDER_SELECTION', 'X'), y = value('AGENT_GUIDER_SELECTION', 'Y');
    if (x || y) { const [a, b] = at(x, y); ink.lineWidth = 3; ink.strokeRect(a - 13, b - 13, 26, 26); }
  }, pressed: (x, y) => {
    const [near] = stars().sort((a, b) => Math.hypot(a[1] - x, a[2] - y) - Math.hypot(b[1] - x, b[2] - y));
    if (near && now().running) start({ star: near[0] });
  } });

  // The focus: how wide the strongest star is, in each picture since it began, or null where there was none.
  let sharp = [];
  const lens = view(app, { marks: (ink, at) => {
    const star = sharp.at(-1);
    if (!star) return;
    const [x, y] = at(star.x, star.y), [side] = at(star.x + star.wide, star.y);
    ink.beginPath();
    ink.arc(x, y, Math.max(12, side - x), 0, 7);
    ink.stroke();
  }, seen: star => sharp.push(star) });
  // As the eye reads it. Better or worse is said against the last number that was another one, and so it can still be read when the hand has stopped.
  const width = star => Number(star.wide.toFixed(star.wide < 10 ? 1 : 0));
  // INDIGO guides only with a star that is not wider than this (indigo_raw_utils.c: half of its light within 1.8 times the radius in which it measures).
  const narrow = star => Boolean(star) && star.wide <= 1.8 * value('AGENT_GUIDER_SELECTION', 'RADIUS');
  function focus(box) {
    const star = sharp.at(-1), seen = sharp.filter(Boolean).map(width), mine = star && width(star), before = seen.findLast(n => n !== mine);
    const words = !sharp.length ? [text.guide.looking] : !star ? [text.guide.noStar, text.guide.turn]
      : [before === undefined ? '' : mine < before ? text.guide.better : text.guide.worse, text.guide.best(Math.min(...seen))];
    put(box, [mine, words], () => [star && h('b', {}, text.guide.width(mine)), h('div', {}, h('h1', {}, words[0]), words[1] && h('p', {}, words[1]))]);
  }

  // One plain verdict: { title, lines, acts }; for the focus the number is the title. Good is what a picture does not show: less than a pixel of the main camera.
  function verdict() {
    const { running, looks, phase, frame, guides, lost, failed, calibrated } = now();
    const stop = [text.guide.end, end], sharpen = [text.guide.sharpen, look], other = [text.guide.other, () => start()];
    if (app.asking()) return { title: app.asking() };
    const ready = app.mount().tracking;
    if (looks) {
      const star = sharp.at(-1), good = ready && narrow(star);
      return { lines: [!ready ? text.guide.still : !star ? text.guide.nowhere : good ? text.guide.enough : text.guide.tooWide],
        acts: [[text.guide.start, () => start(), true, !good], [text.guide.stop, end]] };
    }
    const reason = !running && text.guide.why(indigo.said(GUIDER));  // none when he ended it, or a new Vai, or while the phone was away
    if (reason) return { title: text.guide.failed, lines: [reason], acts: [[text.guide.retry, () => start(), true], sharpen] };
    if (!running) return { title: text.guide.off, lines: [failed && text.guide.broken, !ready ? text.guide.still : calibrated ? text.guide.ready : text.guide.first],
      acts: ready && calibrated ? [[text.guide.start, () => start(), true], [text.guide.again, () => start({ again: true })], sharpen] : [[...sharpen, true]] };
    if (lost) return { title: text.guide.lost, lines: [text.guide.lostText], acts: [[...other, true], stop] };
    if (!guides) {
      const leg = LEGS.indexOf(phase), { EXPOSURE: exposure, STEP0: pulse } = items('AGENT_GUIDER_SETTINGS');
      if (leg < 0) return { title: text.guide.searching, lines: [text.guide.searchingText], acts: [stop] };
      const left = (LEG * (LEGS.length - leg) - Math.min(frame, LEG - 1)) * (exposure.value + pulse.value);
      return { title: text.guide.calibrating(leg + 1, LEGS.length), lines: [text.guide.leg[leg], text.guide.left(left)], acts: [stop] };
    }
    const error = Math.hypot(value('AGENT_GUIDER_STATS', 'RMSE_RA_S_ST'), value('AGENT_GUIDER_STATS', 'RMSE_DEC_S_ST'));
    if (!devices.pixel('guide')) return { title: text.guide.guides, lines: [text.guide.noFocal], acts: [stop] };
    if (points.length < 2 || !error) return { title: text.guide.guides, lines: [text.guide.begins], acts: [stop] };
    const dots = devices.pixel('camera') && error / devices.pixel('camera');
    return { title: !dots ? text.guide.guides : dots < 1 ? text.guide.good : text.guide.bad, lines: [text.guide.error(error, dots), noLog && text.guide.noLog], acts: [stop] };
  }

  return {
    now, end,
    page: {
      what: () => indigo.live,
      build: () => [app.tabs('guide'), h('div', { className: 'rows' }, eye.canvas, lens.canvas, h('div', { className: 'wide' }), h('div', { className: 'verdict' }), paper, h('p', { className: 'key' }), h('div', { className: 'sets' }))],
      fill(box) {
        const [wide, verdictBox, key, sets] = ['.wide', '.verdict', '.key', '.sets'].map(c => box.querySelector(c));
        const missing = indigo.live && devices.missing('guide', 'pulses'), { busy, running, looks, guides } = now(), v = verdict();
        follow();
        const given = indigo.mirror.given('CCD_IMAGE', GUIDER);
        if (!looks || missing || !(given >= since)) lens.clear(looks && !missing);
        else lens.show(value('CCD_IMAGE', 'IMAGE'), given);
        if (!looks) sharp = [];
        wide.hidden = !looks || Boolean(missing);
        focus(wide);
        const at = indigo.mirror.at('CCD_PREVIEW_IMAGE', GUIDER);
        if (!running || missing || at < since) eye.clear(running && !missing);
        else if (indigo.mirror.state('CCD_PREVIEW_IMAGE', GUIDER) === 'Ok') eye.show(value('CCD_PREVIEW_IMAGE', 'IMAGE'), at);
        paper.hidden = key.hidden = !guides || points.length < 2;
        if (!indigo.live) return put(verdictBox, 0, () => [h('h1', {}, text.looking), h('p', {}, text.lookingText)]);
        if (missing) { put(verdictBox, missing.what, missing.build); return sets.replaceChildren(); }
        put(verdictBox, [v.title, v.lines, app.note(), v.acts?.map(a => a && [a[0], a[3]])], () => [v.title && h('h1', {}, v.title), ...(v.lines || []).filter(Boolean).map(l => h('p', {}, l)),
          app.note() && h('p', { className: 'loud' }, app.note()), h('div', {}, ...(v.acts || []).filter(Boolean).map(([label, act, main, off]) => button(label, () => act(), main ? 'main' : '', off)))]);
        put(key, whole, () => text.guide.key(whole));
        const settings = Object.entries(SETTINGS).map(([name, [[first], , property = 'AGENT_GUIDER_SETTINGS']]) => [name, items(property)[first]])
          .filter(([name, it]) => it && (!looks || TO_FOCUS.includes(name))).map(([name, it]) => [name, it.value, it.max]);
        put(sets, [settings, devices.used('guide'), devices.used('pulses'), devices.focal('guide'), busy], () => [
          ...settings.map(([name, x, most]) => h('section', {}, h('h2', {}, text.guide.set[name]), !looks && h('small', {}, text.guide.setText[name]),
            h('div', {}, button('−', () => set(name, -1)), h('b', {}, text.guide.unit[name](x, most)), button('+', () => set(name, 1))))),
          ...devices.rows(busy, 'guide', 'pulses')]);
      },
    },
  };
}

// The points of a log of INDIGO: { when, ra, dec }, arc seconds. Its times are of the clock of its machine, in that place's
// time and without saying which; time zones differ by whole quarters of an hour, so what is left over is how old the last line is.
export function past(log, sent, now) {
  const lines = log.split('\n').filter(l => /^"\d/.test(l)).map(l => l.split(','));
  const times = lines.map(l => Date.parse(l[0].slice(1, -1).replace(' ', 'T') + 'Z')), quarter = 900000;
  const age = sent ? ((sent + 999 - times.at(-1)) % quarter + quarter) % quarter : 0;
  return lines.map((l, i) => ({ when: now - age - (times.at(-1) - times[i]), ra: Number(l[5]), dec: Number(l[6]) }));
}

// Two strips, east-west above and north-south below, on the same scale.
function plot(paper, points, day) {
  const { clientWidth: width, clientHeight: height } = paper, dots = Math.min(devicePixelRatio, 2), ink = paper.getContext('2d');
  paper.width = width * dots;
  paper.height = height * dots;
  if (points.length < 2) return;
  ink.scale(dots, dots);
  const most = points.reduce((m, p) => Math.max(m, Math.abs(p.ra), Math.abs(p.dec)), 0), scale = [1, 2, 5, 10, 20, 50, 100, 200, 500].find(s => s >= most) || most;
  const from = points[0].when, span = points.at(-1).when - from, usual = span / (points.length - 1), room = height / 2;
  const [strong, weak] = day ? ['#000', '#bbb'] : ['#ff3a28', '#5a140d'];
  ink.font = '13px -apple-system, system-ui, sans-serif';
  for (const [n, axis] of ['ra', 'dec'].entries()) {
    const y = v => room * (n + 0.5) - v / scale * (room / 2 - 4);
    ink.strokeStyle = weak;
    ink.lineWidth = 1;
    ink.beginPath();
    for (const v of [-scale, 0, scale]) { ink.moveTo(0, y(v)); ink.lineTo(width, y(v)); }
    ink.stroke();
    ink.strokeStyle = strong;
    ink.lineWidth = 1.5;
    ink.beginPath();
    points.forEach((p, i) => ink[i && p.when - points[i - 1].when < 3 * usual ? 'lineTo' : 'moveTo']((p.when - from) / span * width, y(p[axis])));  // no line across a star that was lost
    ink.stroke();
    ink.fillStyle = strong;
    ink.fillText(`${text.guide.axis[axis]}  ±${scale}″`, 4, y(scale) + 14);
  }
}
