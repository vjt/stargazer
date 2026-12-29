// The pictures of the main camera: a series that INDIGO takes and keeps by itself, a trial, and the last one to look at.
import { one, plan } from './dither.js';
import { GUIDER, IMAGER } from './indigo.js';
import { button, h, put, view } from './parts.js';
import { shift } from './shift.js';
import { text } from './text.js';

// The Canon's own code for RAW and a JPEG of half the width. INDIGO shows the JPEG: of a RAW alone it shows nothing, and to
// develop one takes the EAGLE CORE twenty seconds.
const RAW_JPEG = '1006000410010e03';

export function pictures(app, devices, guide) {
  const { indigo } = app;
  const items = name => indigo.mirror.items(name, IMAGER), value = (name, item) => items(name)[item]?.value;
  const stat = item => value('AGENT_IMAGER_STATS', item) || 0;

  function now() {
    const busy = indigo.live && indigo.mirror.works(IMAGER);
    const trial = value('CCD_UPLOAD_MODE', 'CLIENT'), frame = stat('FRAME'), frames = trial ? 0 : stat('FRAMES');
    const taken = indigo.mirror.state('CCD_IMAGE_FILE', IMAGER) === 'Busy' ? frame - 1 : frame;  // Busy until the picture is a file
    const broken = !busy && taken < frames;  // by him or by itself: INDIGO tells the two apart only in words, and only to who is there
    return { busy, trial: busy && trial, running: busy && !trial, frame, frames, taken, broken, left: stat('EXPOSURE'),
             moves: busy && stat('PHASE') === 4, closing: value('AGENT_IMAGER_BREAKPOINT', 'PRE_DELAY'),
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
    const { frame, frames, left } = now();
    return left + (frames - frame) * (last.id === serial().id && last.pace || value('AGENT_IMAGER_BATCH', 'EXPOSURE')) + dithers(frame, frames);
  }

  // ---- dithering. INDIGO does it only while it guides: without that it goes on with the next picture at once

  const once = () => one(indigo.mirror.items('AGENT_GUIDER_SETTINGS', GUIDER), devices.pixel('guide'), devices.pixel('camera'), app.mount().at?.dec || 0);
  const dithered = () => value('AGENT_PROCESS_FEATURES', 'ENABLE_DITHERING');
  // Seconds that it takes in this series between one picture and another.
  function dithers(from, to) {
    const before = n => Math.floor((n - 1) / (value('AGENT_IMAGER_BATCH', 'FRAMES_TO_SKIP_BEFORE_DITHER') + 1));
    return dithered() ? (before(to) - before(from)) * once().seconds : 0;
  }
  function dithering() {
    const { count, seconds, dither } = series(), each = once().seconds, wanted = plan(count, seconds, each, dither);
    return guide.now().guides ? wanted : { ...plan(count, seconds, each, false), missed: wanted.on };
  }

  // A Canon. Only with its dial on B an exposure lasts what was asked: on M the camera's own time counts, and INDIGO says nothing.
  // Its pictures go to the card and here (6); without a card there is no 6. INDIGO would delete them from the card.
  const canon = () => Boolean(items('DSLR_CAPTURE_DESTINATION')[4]);
  const card = () => Boolean(items('DSLR_CAPTURE_DESTINATION')[6]);
  const wrongDial = () => canon() && !value('DSLR_PROGRAM', '4') && !value('DSLR_SHUTTER', 'c');

  // ---- orders

  const end = () => { if (now().busy) indigo.change('AGENT_ABORT_PROCESS', { ABORT: true }, IMAGER); };
  // The picture that is being taken is the last one. INDIGO can only be told to wait in front of the next: it does that also without this
  // phone, and a page that sees it wait ends the series.
  const finish = () => indigo.change('AGENT_IMAGER_BREAKPOINT', { PRE_DELAY: true }, IMAGER);
  let finished = 0;  // the order that has been carried out already, by the moment at which INDIGO spoke of it
  function finishing() {
    const { busy, moves, closing } = now(), at = indigo.mirror.at('AGENT_IMAGER_BREAKPOINT', IMAGER);
    if (!closing || at === finished || busy && !moves && indigo.mirror.state('AGENT_PAUSE_PROCESS', IMAGER) !== 'Busy') return;
    finished = at;
    end();
    indigo.change('AGENT_IMAGER_BREAKPOINT', { PRE_DELAY: false }, IMAGER);
  }
  const series = () => ({ count: 20, seconds: 60, ...app.saved.pictures });

  function start(trial) {
    const { count, seconds } = series(), { on, every } = dithering(), tell = (name, items, agent = IMAGER) => indigo.change(name, items, agent);
    app.ask(text.asking, () => {
      tell('CCD_UPLOAD_MODE', { [trial ? 'CLIENT' : 'LOCAL']: true });  // files on the server, that need no phone. A trial is only shown
      if (canon()) {
        tell('DSLR_DELETE_IMAGE', { OFF: true });
        if (card()) tell('DSLR_CAPTURE_DESTINATION', { 6: true });
        if (items('CCD_MODE')[RAW_JPEG]) tell('CCD_MODE', { [RAW_JPEG]: true });
      }
      tell('CCD_PREVIEW', { ENABLED: true });
      tell('CCD_JPEG_SETTINGS', { QUALITY: 20 });
      tell('CCD_LOCAL_MODE', { OBJECT: app.goalCode(), PREFIX: '%o_%-N_%3S' });  // M31_2026-12-28_001: the evening's date, also after midnight
      tell('AGENT_PROCESS_FEATURES', { ENABLE_DITHERING: on });
      if (on) {
        const { far, pictures, most } = once();
        tell('AGENT_GUIDER_DITHERING_STRATEGY', { RANDOM: true }, GUIDER);  // the spiral, as it comes, stays within one point of the guide camera the first four times
        tell('AGENT_GUIDER_SETTINGS', { DITHERING_MAX_AMOUNT: far, DITHERING_LIMIT: pictures, DITHERING_SETTLE_TIME_LIMIT: most }, GUIDER);
      }
      tell('AGENT_IMAGER_BATCH', { COUNT: trial ? 1 : count, EXPOSURE: seconds, DELAY: 0, FRAMES_TO_SKIP_BEFORE_DITHER: every - 1 });
      tell('AGENT_START_PROCESS', { EXPOSURE: true });
    }, () => now().busy, 3, text.failed.pictures);
  }

  // ---- how far the stars moved, from the first picture of a series that this phone saw to the last

  let last = {};  // { id, from, to, dots, pace }
  function compare(stars, when, width) {
    const { id, taken } = serial(), { mirror } = indigo;
    // It is the trial before the series, or another picture has come meanwhile, or the name of this one has not.
    if (!id || !taken || mirror.at('CCD_PREVIEW_IMAGE', IMAGER) !== when || mirror.at('CCD_IMAGE_FILE', IMAGER) < when) return;
    const first = JSON.parse(localStorage.firstPicture || '{}');
    if (first.id !== id) { localStorage.firstPicture = JSON.stringify({ id, taken, when, stars }); last = {}; }
    else if (taken > first.taken) {
      const moved = shift(first.stars, stars), points = value('CCD_FRAME', 'WIDTH') / value('CCD_BIN', 'HORIZONTAL') / width;  // the JPEG of a Canon has half of them
      last = { id, from: first.taken, to: taken, dots: moved === null ? null : moved * points, pace: ((when - first.when) / 1000 - dithers(first.taken, taken)) / (taken - first.taken) };
    }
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
    const { busy, trial, frame, frames, broken, failed, left: rest, moves, closing } = now(), before = ended();
    if (app.asking()) return { title: app.asking() };
    if (trial) return { title: text.pictures.trial, lines: [text.pictures.rest(rest)], acts: [[text.pictures.endTrial, end]] };
    if (busy) return {
      title: text.pictures.count(frame, frames),
      lines: [closing ? text.pictures.last : text.pictures.left(left()), moves ? text.pictures.moves : text.pictures.rest(rest), !app.mount().tracking && text.pictures.still],
      acts: [!closing && frame < frames && [text.pictures.finish, finish], [text.pictures.end, end]].filter(Boolean),
    };
    if (wrongDial()) return { title: text.pictures.dial, lines: [text.pictures.dialText] };
    const { count, seconds } = series(), dither = dithering();
    const keep = changes => app.save({ pictures: { count, seconds, ...changes } });  // what he said about the dithering was for the series as it was
    const type = (label, x, unit, done) => [label, text.number(x) + (unit && ' ' + unit), () => app.type(label, unit, x, done)];
    return {
      title: before || app.goalName(),
      lines: [broken && before && text.pictures.why(failed ? indigo.said(IMAGER) : []), !app.mount().tracking && text.pictures.still, canon() && !card() && text.pictures.noCard,
              text.pictures.long(count * seconds + dither.seconds)],
      fields: [type(text.pictures.many, count, '', n => keep({ count: Math.round(n) })), type(text.pictures.seconds, seconds, 's', n => keep({ seconds: n })),
               guide.now().guides && count > 1 && [text.pictures.dither, dither.on ? text.pictures.yes : text.pictures.no, () => keep({ dither: !dither.on })]].filter(Boolean),
      why: dither.on ? text.pictures.dithering(dither) : dither.missed && text.pictures.unguided,  // under the fields: they stay under the finger when it comes and goes
      acts: [[text.pictures.try, () => start(true)], [text.pictures.start, () => start(false), true]],
    };
  }

  // Every picture that comes while this phone is awake, on whatever page: the first one of a series is needed at its end.
  function watch() {
    if (indigo.live) finishing();
    if (!indigo.live || !devices.used('camera')) return eye.clear();
    if (now().busy) eye.waits();
    if (indigo.mirror.state('CCD_PREVIEW_IMAGE', IMAGER) === 'Ok') eye.show(value('CCD_PREVIEW_IMAGE', 'IMAGE'), indigo.mirror.at('CCD_PREVIEW_IMAGE', IMAGER));
  }

  return {
    now, end, ended, left, watch,
    page: {
      what: () => indigo.live,
      build: () => [app.tabs('pictures'), h('div', { className: 'rows' }, eye.canvas, h('div', { className: 'verdict' }), h('p', { className: 'key' }), h('div', { className: 'sets' }))],
      fill(box) {
        const [key, words_, sets] = ['.key', '.verdict', '.sets'].map(c => box.querySelector(c));
        const missing = indigo.live && devices.missing('camera'), w = words();
        key.hidden = eye.empty();
        if (!indigo.live) return put(words_, 0, () => [h('h1', {}, text.looking), h('p', {}, text.lookingText)]);
        if (missing) { put(words_, missing.what, missing.build); return sets.replaceChildren(); }
        const label = now().frames ? file() : text.pictures.tried, moved = serial().id && last.id === serial().id && text.pictures.moved({ ...last, dithered: dithered() });
        put(key, [label, moved], () => [label, moved && h('br'), moved]);
        put(words_, [w.title, w.lines, app.note(), w.fields?.map(f => f[1]), w.why, w.acts?.map(a => a[0])], () => [h('h1', {}, w.title), ...(w.lines || []).filter(Boolean).map(l => h('p', {}, l)),
          app.note() && h('p', { className: 'loud' }, app.note()),
          w.fields && h('div', { className: 'pair' }, ...w.fields.map(([label, says, act]) => h('button', { onclick: act }, h('small', {}, label), says))),
          w.why && h('p', {}, w.why),
          h('div', {}, ...(w.acts || []).map(([label, act, main]) => button(label, () => act(), main ? 'main' : '')))]);
        put(sets, [devices.used('camera'), devices.focal('camera'), now().busy], () => devices.rows(now().busy, 'camera'));
      },
    },
  };
}
