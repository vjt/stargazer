// The pictures of the main camera: a series that INDIGO takes and keeps by itself, a trial, and the last one to look at.
import { IMAGER } from './indigo.js';
import { button, h, put, view } from './parts.js';
import { shift } from './shift.js';
import { text } from './text.js';

export function pictures(app, devices) {
  const { indigo } = app;
  const items = name => indigo.mirror.items(name, IMAGER), value = (name, item) => items(name)[item]?.value;
  const stat = item => value('AGENT_IMAGER_STATS', item) || 0;

  function now() {
    const state = indigo.live && indigo.mirror.state('AGENT_START_PROCESS', IMAGER), busy = state === 'Busy';
    const frame = stat('FRAME'), frames = stat('FRAMES'), trial = busy && value('AGENT_START_PROCESS', 'PREVIEW_1');
    const taken = indigo.mirror.state('CCD_IMAGE_FILE', IMAGER) === 'Busy' ? frame - 1 : frame;  // Busy until the picture is a file
    const broken = !busy && taken < frames;  // by him or by itself: INDIGO tells the two apart only in words, and only to who is there
    return { busy, trial, running: busy && value('AGENT_START_PROCESS', 'EXPOSURE'), frame, frames, taken, broken, left: stat('EXPOSURE'),
             failed: broken && (devices.gone('camera') || indigo.said(IMAGER).includes('Batch failed')) };
  }

  // Which series this is, and how many of its pictures are on the server. The number in the name of a file goes up with the
  // pictures of a series: less those already taken, it is the same for all of them, and different for another series.
  const file = () => value('CCD_IMAGE_FILE', 'FILE')?.split('/').at(-1).replace(/\.\w+$/, '') || '';
  function serial() {
    const { frames, taken } = now(), [, name, number] = file().match(/^(.*_)(\d+)$/) || [];
    if (!frames || !name) return {};
    return { id: name + (number - taken), taken };
  }

  // Seconds until the series ends. A picture takes longer than its exposure, because the camera has to give it away: how
  // much longer is known when this phone has seen two of them.
  function left() {
    const { frame, frames, left } = now(), exposure = value('AGENT_IMAGER_BATCH', 'EXPOSURE');
    return left + (frames - frame) * (last.id === serial().id && last.pace || exposure);
  }

  // ---- orders

  const end = () => { if (now().busy) indigo.change('AGENT_ABORT_PROCESS', { ABORT: true }, IMAGER); };
  const series = () => ({ count: 20, seconds: 60, ...app.saved.pictures });

  function start(trial) {
    const { count, seconds } = series(), tell = (name, items) => indigo.change(name, items, IMAGER);
    app.ask(text.asking, () => {
      tell('CCD_UPLOAD_MODE', { LOCAL: true });          // they stay on the server: they need no phone
      // INDIGO takes trials as RAW, and leaves it so when the cable goes in the middle: files without a date and a place.
      if (value('CCD_IMAGE_FORMAT', 'RAW')) tell('CCD_IMAGE_FORMAT', { [items('CCD_IMAGE_FORMAT').NATIVE ? 'NATIVE' : 'FITS']: true });
      tell('CCD_PREVIEW', { ENABLED: true });
      tell('CCD_JPEG_SETTINGS', { QUALITY: 20 });
      tell('CCD_LOCAL_MODE', { OBJECT: app.goalCode(), PREFIX: '%o_%-N_%3S' });  // M31_2026-12-28_001: the evening's date, also after midnight
      tell('AGENT_PROCESS_FEATURES', { ENABLE_DITHERING: false });  // it moves the stars on purpose between the pictures
      tell('AGENT_IMAGER_BATCH', { COUNT: count, EXPOSURE: seconds, DELAY: 0 });
      tell('AGENT_START_PROCESS', { [trial ? 'PREVIEW_1' : 'EXPOSURE']: true });
    }, () => now().busy, 3, text.failed.pictures);
  }

  // ---- how far the stars moved, from the first picture of a series that this phone saw to the last

  let last = {};  // { id, from, to, dots, pace }
  function compare(stars, when) {
    const { id, taken } = serial(), { mirror } = indigo;
    // Another picture has come meanwhile, or the name of this one has not.
    if (!id || mirror.at('CCD_PREVIEW_IMAGE', IMAGER) !== when || mirror.at('CCD_IMAGE_FILE', IMAGER) < when) return;
    const first = JSON.parse(localStorage.firstPicture || '{}');
    if (first.id !== id) { localStorage.firstPicture = JSON.stringify({ id, taken, when, stars }); last = {}; }
    else if (taken > first.taken) last = { id, from: first.taken, to: taken, dots: shift(first.stars, stars), pace: (when - first.when) / 1000 / (taken - first.taken) };
  }

  // How the last series ended, if it was of what he looks at now.
  function ended() {
    const { busy, frames, taken, broken } = now();
    if (busy || !frames || !file().startsWith(app.goalCode() + '_')) return '';
    return broken ? text.pictures.broken(taken, frames) : text.pictures.done(frames);
  }

  // ---- the page

  const eye = view(app, { seen: compare });
  function words() {
    const { busy, trial, frame, frames, broken, left: rest } = now(), last = ended();
    if (app.asking()) return { title: app.asking() };
    if (trial) return { title: text.pictures.trial, lines: [text.pictures.rest(rest)], acts: [[text.pictures.endTrial, end]] };
    if (busy) return { title: text.pictures.count(frame, frames), lines: [text.pictures.left(left()), text.pictures.rest(rest), !app.mount().tracking && text.pictures.still], acts: [[text.pictures.end, end]] };
    const { count, seconds } = series();
    return {
      title: last || app.goalName(),
      lines: [broken && last && text.pictures.why(indigo.said(IMAGER)), !app.mount().tracking && text.pictures.still, text.pictures.long(count * seconds)],
      fields: [[text.pictures.many, count, '', n => app.save({ pictures: { ...series(), count: Math.round(n) } })],
               [text.pictures.seconds, seconds, 's', n => app.save({ pictures: { ...series(), seconds: n } })]],
      acts: [[text.pictures.try, () => start(true)], [text.pictures.start, () => start(false), true]],
    };
  }

  // Every picture that comes while this phone is awake, on whatever page: the first one of a series is needed at its end.
  function watch() {
    if (!indigo.live || !devices.used('camera')) eye.clear();
    else if (indigo.mirror.state('CCD_PREVIEW_IMAGE', IMAGER) === 'Ok') eye.show(value('CCD_PREVIEW_IMAGE', 'IMAGE'), indigo.mirror.at('CCD_PREVIEW_IMAGE', IMAGER));
  }

  return {
    now, end, ended, left, watch,
    page: {
      what: () => indigo.live,
      build: () => [app.tabs('pictures'), h('div', { className: 'rows' }, eye.canvas, h('p', { className: 'key' }), h('div', { className: 'verdict' }), h('div', { className: 'sets' }))],
      fill(box) {
        const [key, words_, sets] = ['.key', '.verdict', '.sets'].map(c => box.querySelector(c));
        const missing = indigo.live && devices.missing('camera'), w = words();
        key.hidden = eye.canvas.hidden;
        if (!indigo.live) return put(words_, 0, () => [h('h1', {}, text.looking), h('p', {}, text.lookingText)]);
        if (missing) { put(words_, missing.what, missing.build); return sets.replaceChildren(); }
        const label = now().frames ? file() : text.pictures.tried, moved = serial().id && last.id === serial().id && text.pictures.moved(last);
        put(key, [label, moved], () => [label, moved && h('br'), moved]);
        put(words_, [w.title, w.lines, app.note(), w.fields?.map(f => f[1]), w.acts?.map(a => a[0])], () => [h('h1', {}, w.title), ...(w.lines || []).filter(Boolean).map(l => h('p', {}, l)),
          app.note() && h('p', { className: 'loud' }, app.note()),
          w.fields && h('div', { className: 'pair' }, ...w.fields.map(([label, x, unit, done]) => h('button', { onclick: () => app.type(label, unit, x, done) }, h('small', {}, label), text.number(x) + (unit && ' ' + unit)))),
          h('div', {}, ...(w.acts || []).map(([label, act, main]) => button(label, () => act(), main ? 'main' : '')))]);
        put(sets, [devices.used('camera'), devices.focal('camera'), now().busy], () => devices.rows(now().busy, 'camera'));
      },
    },
  };
}
