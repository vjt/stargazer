// The pictures of the main camera: a series that INDIGO takes and keeps by itself, a trial, and the last one to look at. Flats and darks are taken
// with the same orders, and have a page like this one: calibration.js.
import { place, spot } from './axis.js';
import { one, plan } from './dither.js';
import { distance, sidereal } from './guard.js';
import { GUIDER, IMAGER, MOUNT } from './indigo.js';
import { MOVES } from './mount.js';
import { awake, button, h, put, view } from './parts.js';
import { shift } from './shift.js';
import { text } from './text.js';

// The Canon's own code for RAW and a JPEG of half the width. INDIGO shows the JPEG: of a RAW alone it shows nothing, and to
// develop one takes the EAGLE CORE twenty seconds.
const RAW_JPEG = '1006000410010e03';

// How many hours the sky has gone on without a mount that said `then` and says `now`, { ra, dec, when }: none when it follows the stars, all that have passed when it
// stands still. Null when it has been moved: the same place is less than 0.1 degrees away, as everywhere in the app.
export function behind(then, now) {
  const passed = (now.when - then.when) / 3600000 * 1.0027, late = Math.min(passed, Math.max(0, (now.ra - then.ra + 36) % 24 - 12));
  return distance({ ra: then.ra + late, dec: then.dec }, now) < 0.1 ? late : null;
}

export function pictures(app, devices, guide) {
  const { indigo } = app;
  const items = name => indigo.mirror.items(name, IMAGER), value = (name, item) => items(name)[item]?.value;
  const stat = item => value('AGENT_IMAGER_STATS', item) || 0;

  function now() {
    const busy = indigo.live && indigo.mirror.works(IMAGER);
    const trial = value('CCD_UPLOAD_MODE', 'CLIENT'), frame = stat('FRAME'), frames = trial ? 0 : stat('FRAMES');
    const taken = indigo.mirror.state('CCD_IMAGE_FILE', IMAGER) === 'Busy' ? frame - 1 : frame;  // Busy until the picture is a file
    const broken = !busy && taken < frames;  // by him or by itself: INDIGO tells the two apart only in words, and only to who is there
    return { busy, trial: busy && trial, running: busy && !trial, kind: kind(), frame, frames, taken, broken, left: stat('EXPOSURE'),
             moves: busy && indigo.mirror.state('CCD_EXPOSURE', IMAGER) === 'Ok' && indigo.mirror.state('AGENT_GUIDER_DITHER', GUIDER) === 'Busy',  // the guider's own word: the imager's PHASE 4 can be lost on the way (docs/protocol.md)
             closing: value('AGENT_IMAGER_BREAKPOINT', 'PRE_DELAY'),
             failed: broken && (devices.gone('camera') || indigo.said(IMAGER).includes('Batch failed')) };
  }

  // What is being taken, or was: the folder says it. A picture that another program takes, without a folder, is one of the sky.
  const kind = () => ({ dark: 'dark', flat: 'flat', trial: 'flat' })[value('CCD_LOCAL_MODE', 'SUBDIR')?.split('/').at(-1)] || 'light';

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

  // ISO; for a camera that has none, its gain.
  const isos = () => Object.entries(items('DSLR_ISO')).map(([item, { label, value }]) => ({ item, value, iso: Number(label) })).filter(i => i.iso);
  const iso = () => isos().length ? isos().find(i => i.value)?.iso : value('CCD_GAIN', 'GAIN') || 0;
  const setIso = n => isos().length ? indigo.change('DSLR_ISO', { [isos().find(i => i.iso === n)?.item]: true }, IMAGER) : indigo.change('CCD_GAIN', { GAIN: n }, IMAGER);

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
  const name = () => app.goalCode() || 'sky';  // sky: a place without a name

  function start(trial) {
    const { count, seconds } = series(), { on, every } = dithering();
    app.ask(text.asking, () => shoot({
      folder: `${app.goalCode() ? '%o/' : ''}%-N/light`, name: '%o_%-N_%3S', object: name(), type: 'LIGHT', trial, count: trial ? 1 : count, seconds, dither: on && every,
    }), () => now().busy, 3, text.failed.pictures);
  }

  // The orders for a series of any kind. `folder` and `name` with INDIGO's own marks: %o the object, %-N the date of the evening, also after midnight, %3S a number.
  function shoot({ folder, name, object = '', type, trial, count, seconds, dither }) {
    const tell = (name, items, agent = IMAGER) => indigo.change(name, items, agent);
    tell('CCD_UPLOAD_MODE', { [trial ? 'CLIENT' : 'LOCAL']: true });  // files on the server, that need no phone. A trial is only shown
    if (canon()) {
      tell('DSLR_DELETE_IMAGE', { OFF: true });
      if (card()) tell('DSLR_CAPTURE_DESTINATION', { 6: true });
      if (items('CCD_MODE')[RAW_JPEG]) tell('CCD_MODE', { [RAW_JPEG]: true });
    }
    tell('CCD_IMAGE_FORMAT', { [canon() ? 'NATIVE' : 'FITS']: true });  // INDIGO forgets it at RAW, files without a header, when a camera that guided is pulled out
    tell('CCD_PREVIEW', { ENABLED: true });
    tell('CCD_JPEG_SETTINGS', { QUALITY: 20 });
    if (items('CCD_FRAME_TYPE')[type]) tell('CCD_FRAME_TYPE', { [type]: true });
    tell('CCD_LOCAL_MODE', { OBJECT: object, SUBDIR: folder, PREFIX: name });
    tell('AGENT_PROCESS_FEATURES', { ENABLE_DITHERING: Boolean(dither) });
    if (dither) {
      const { far, pictures, most } = once();
      tell('AGENT_GUIDER_DITHERING_STRATEGY', { RANDOM: true }, GUIDER);  // the spiral, as it comes, stays within one point of the guide camera the first four times
      tell('AGENT_GUIDER_SETTINGS', { DITHERING_MAX_AMOUNT: far, DITHERING_LIMIT: pictures, DITHERING_SETTLE_TIME_LIMIT: most }, GUIDER);
    }
    tell('AGENT_IMAGER_BATCH', { COUNT: count, EXPOSURE: seconds, DELAY: 0, FRAMES_TO_SKIP_BEFORE_DITHER: dither ? dither - 1 : 0 });
    tell('AGENT_START_PROCESS', { EXPOSURE: true });
  }

  // Flats and darks have an ISO of their own, and flats a time of the shutter. True when the camera has taken them. The ISO of the pictures comes back
  // afterwards, unless somebody has chosen another one meanwhile; at once when the camera cannot do what is wanted (some take the nearest they have).
  async function set(wanted, shutter) {
    if (wanted !== iso()) {
      app.save({ iso: { was: app.saved.iso?.was ?? iso(), now: wanted } });
      setIso(wanted);
    }
    if (shutter) indigo.change('DSLR_SHUTTER', { [shutter]: true }, IMAGER);
    const good = await indigo.until(() => iso() === wanted && (!shutter || value('DSLR_SHUTTER', shutter)), 5);
    if (!good && app.saved.iso) {
      setIso(app.saved.iso.was);
      app.save({ iso: undefined });
    }
    return good;
  }
  function giveBack() {
    const { was, now: set } = app.saved.iso;
    app.save({ iso: undefined });
    if (iso() === set) setIso(was);
  }

  // ---- how far the stars moved, from the first picture of a series that this phone saw to the last

  let last = {};  // { id, from, to, dots, pace }
  function compare(stars, when, width) {
    const { id, taken } = serial(), { mirror } = indigo;
    // It is the trial before the series, or another picture has come meanwhile, or the name of this one has not.
    if (kind() !== 'light' || !id || !taken || mirror.at('CCD_PREVIEW_IMAGE', IMAGER) !== when || mirror.at('CCD_IMAGE_FILE', IMAGER) < when) return;
    const first = JSON.parse(localStorage.firstPicture || '{}');
    if (first.id !== id) { localStorage.firstPicture = JSON.stringify({ id, taken, when, stars }); last = {}; }
    else if (taken > first.taken) {
      const moved = shift(first.stars, stars), points = value('CCD_FRAME', 'WIDTH') / value('CCD_BIN', 'HORIZONTAL') / width;  // the JPEG of a Canon has half of them
      last = { id, from: first.taken, to: taken, dots: moved === null ? null : moved * points, pace: ((when - first.when) / 1000 - dithers(first.taken, taken)) / (taken - first.taken) };
    }
  }

  // How the last series ended, if it was of what he looks at now, or of darks.
  function ended(of = 'light') {
    const { busy, frames, taken, broken } = now();
    if (busy || !frames || kind() !== of || of === 'light' && !file().startsWith(name() + '_')) return '';
    return broken ? text.pictures.broken(taken, frames, of) : text.pictures.done(frames, of);
  }

  // ---- the page

  // ---- where the last picture looks

  const DEGREE = Math.PI / 180, NEAR = 5;  // degrees: where a mount that knows something of the sky is looked for first, in every way
  let found = null, looking = null;  // what picture-worker.js says of the picture that is shown; how many degrees from where the mount believes to be it has looked, null when it does not look
  const points = () => value('CCD_FRAME', 'WIDTH') / value('CCD_BIN', 'HORIZONTAL'), isTrial = () => value('CCD_UPLOAD_MODE', 'CLIENT');
  // The focal length is the one that he typed, and may be wrong by some hundredths. Once a picture has measured it, it is that one: then a place takes
  // a tenth of the time. First around the place where the mount believes to be. Then the whole sky, from the zenith when it believes nothing: that takes minutes,
  // so only for a trial, which waits for an answer, and only while he looks at it.
  function sky() {
    const each = devices.pixel('camera'), { at } = app.mount(), here = app.site();
    if (!each || !points() || !(at || here)) return null;
    const typed = { lens: 206265 / each }, { lens: was } = app.saved, known = was?.camera === devices.used('camera') && was.said === each && { lens: was.lens, loose: 0.005, sides: [was.mirrored] };
    return { at: at || { ra: sidereal(here.lon, new Date()), dec: here.lat }, width: points(),
             tries: [...at ? [known && { ...known, far: NEAR * DEGREE }, { ...typed, far: NEAR * DEGREE }, { ...typed, far: DEGREE, thorough: true }] : [],
                     isTrial() && { ...(known || typed), far: at ? Math.PI : Math.PI / 2, waits: true }].filter(Boolean) };
  }
  function solved({ search, where }, { when, width, height }) {
    looking = search ?? null;
    if (!where) return;
    found = { ...where, when, width, height };
    if (where.look) app.save({ lens: { camera: devices.used('camera'), said: devices.pixel('camera'), lens: where.lens, mirrored: where.mirrored, turn: where.turn } });
  }

  // The picture says where the telescope looked when it was taken. The mount may learn from it only when it has not been moved since, and that is known only of a
  // picture that this phone has seen begin: INDIGO offers the last one again at every new connection, however old it is.
  const moved = since => MOVES.some(name => indigo.mirror.state(name) === 'Busy' || indigo.mirror.turned(name) > since);
  let offer = {}, seen = {};  // the last picture that was offered, { when, stood }, and the last one that was shown, { id, stood }: where the mount said that it was then, or nothing
  function stands() {
    const { RA, DEC } = indigo.mirror.items('MOUNT_EQUATORIAL_COORDINATES', MOUNT);
    return RA && DEC && { ra: RA.value, dec: DEC.value, when: Date.now() };
  }
  function shown(stars, when, width, height, id) {
    found = null;
    looking = sky() && 0;
    if (when === offer.when) {
      if (id === seen.id) offer.stood ||= seen.stood;  // it is the same, after a line that broke or a phone that was away
      seen = { id, stood: offer.stood };
    }
    compare(stars, when, width);
  }
  // Where the telescope looks now, or null.
  function looks() {
    const now = stands(), late = now && mayLearn() && offer.stood ? behind(offer.stood, now) : null;
    return late === null ? null : { ra: (found.ra + late) % 24, dec: found.dec };
  }

  // What he sent the telescope to, as long as it is that: a place in the picture, and a ring around it.
  const aim = () => app.mount().known && app.goal();
  function ring(ink, to) {
    const goal = found?.look && aim(), v = goal && place(goal.ra * Math.PI / 12, goal.dec * Math.PI / 180), at = v && found.look.map(row => row[0] * v[0] + row[1] * v[1] + row[2] * v[2]);
    if (!at || at[2] <= 0) return;
    ink.beginPath();
    ink.arc(...to(...spot(at, found, found)), 14, 0, 2 * Math.PI);
    ink.stroke();
  }

  // The mount learns where the picture looks. Then it goes again to what it was sent to, and takes another picture, so that he sees. A STOP on the way, or an order that is
  // refused, ends all of it. What he could press meanwhile is not offered: it would end the goto, or the goto it.
  let centring = false;
  async function center() {
    const goal = aim(), at = looks(), knew = indigo.stops(), stopped = () => indigo.refusal || indigo.stops() !== knew;
    centring = Boolean(goal);
    if (!at || !await app.learn(at, knew)) return;
    found = null;
    if (!goal) return app.say(text.pictures.learned);
    let began = false;  // it is near already: only this tells that it goes there
    const there = indigo.until(m => stopped() || (began ||= m.state('AGENT_START_PROCESS') === 'Busy' && m.value('AGENT_START_PROCESS', 'SLEW')) && !app.mount().moving, 120);
    if (await app.go(goal, true, knew) && await there && !stopped() && aim() === goal && distance(app.mount().at, goal) < 0.1) start(true);
  }
  const centre = () => center().finally(() => { centring = false; app.draw(); });

  function whereWords() {
    if (eye.empty() || kind() !== 'light') return '';
    if (looking !== null) return looking < NEAR ? text.pictures.looking : text.pictures.farther(Math.floor(looking), app.mount().known);
    if (!found) return devices.focal('camera') ? '' : text.pictures.focal;
    if (found.poor) return text.pictures.poor;
    if (found.cut) return text.pictures.cut;
    if (!found.look) return text.pictures.blind(found.blind, found.enough, isTrial());
    return aim() ? text.pictures.beside(app.goalName(), distance(found, aim())) : text.pictures.there(text.coords(found));
  }
  const mayLearn = () => !eye.empty() && found?.look && found.when === offer.when && app.mount().connected && !app.mount().parked;  // not while another one is on its way

  const eye = view(app, { seen: shown, sky, solved, marks: ring });
  // What the picture that comes is waiting for: [words, which part of it is here], the part undefined when nobody knows it.
  function coming() {
    const { busy, left: rest, moves } = now(), comes = eye.comes(), first = eye.empty();
    if (kind() !== 'light' || eye.canvas.hidden) return null;
    if (comes?.lost) return [text.pictures.lost, null];
    if (comes) return [text.pictures.fromThere(first, comes.got, comes.all), comes.got < comes.all ? comes.got / comes.all : undefined];
    return busy && !moves && rest <= 0 ? [text.pictures.fromCamera(first)] : null;
  }
  // Under the picture, and over its edge when there is more to say: what comes and goes here never moves a button from under a finger.
  const caption = h('div', { className: 'caption' }), glass = h('div', { className: 'eye' }, eye.canvas, caption);
  function captionWords() {
    const wait = coming(), part = wait ? wait[1] : null;
    const says = wait ? [wait[0]] : busyWords() ? [] : [whereWords(), mayLearn() && !looks() && text.pictures.stale].filter(Boolean);
    caption.hidden = !says.length;
    glass.classList.toggle('old', Boolean(wait));
    put(caption, [says, part], () => [...says.map(l => h('p', {}, l)), part !== null && h('i', { className: part === undefined ? 'moves' : '', style: `--part: ${part}` })]);
  }

  // While something is taken, on whatever page of the three.
  function busyWords() {
    const { busy, trial, kind, frame, frames, left: rest, moves, closing } = now();
    if (centring) return { title: text.pictures.centring };
    if (app.asking()) return { title: app.asking() };
    if (trial) return { title: text.pictures.trial, lines: [text.pictures.rest(rest)], acts: [[text.pictures.endTrial, end]] };
    return busy && {
      title: text.pictures.count(frame, frames, kind),
      lines: [closing ? text.pictures.last : text.pictures.left(left()), moves ? text.pictures.moves : text.pictures.rest(rest), kind === 'light' && !app.mount().tracking && text.pictures.still],
      acts: [!closing && frame < frames && [text.pictures.finish, finish], [kind === 'dark' ? text.darks.end : text.pictures.end, end]].filter(Boolean),
    };
  }
  function words() {
    const { broken, failed } = now(), before = ended(), busy = busyWords();
    if (busy) return busy;
    if (wrongDial()) return { title: text.pictures.dial, lines: [text.pictures.dialText] };
    const { count, seconds } = series(), dither = dithering();
    const keep = changes => app.save({ pictures: { count, seconds, ...changes } });  // what he said about the dithering was for the series as it was
    const type = (label, x, unit, done) => [label, text.number(x) + (unit && ' ' + unit), () => app.type(label, unit, x, done)];
    return {
      title: before || app.goalName(),
      lines: [broken && before && text.pictures.why(failed ? indigo.said(IMAGER) : []), before && app.evening.says(), !app.mount().tracking && text.pictures.still, canon() && !card() && text.pictures.noCard,
              text.pictures.long(count * seconds + dither.seconds)],
      fields: [type(text.pictures.many, count, '', n => keep({ count: Math.round(n) })), type(text.pictures.seconds, seconds, 's', n => keep({ seconds: n })),
               iso() !== undefined && [text.iso.name, String(iso()), () => app.open('iso')],
               guide.now().guides && count > 1 && [text.pictures.dither, dither.on ? text.pictures.yes : text.pictures.no, () => keep({ dither: !dither.on })]].filter(Boolean),
      why: dither.on ? text.pictures.dithering(dither) : dither.missed && text.pictures.unguided,  // under the fields: they stay under the finger when it comes and goes
      acts: [looks() && [aim() ? text.pictures.center : text.pictures.learn, centre],
             [text.pictures.try, () => start(true)], [text.pictures.start, () => start(false), true]].filter(Boolean),
    };
  }

  let plain = 0;  // when INDIGO offered the last one that is no picture of the sky
  // Every picture that comes while this phone is awake, on whatever page: the first one of a series is needed at its end.
  function watch() {
    if (offer.stood && moved(offer.stood.when)) offer.stood = seen.stood = null;
    awake('trial', now().trial || centring || looking !== null && eye.canvas.clientWidth > 0);
    if (indigo.live) finishing();
    if (app.saved.iso && devices.used('camera') && !now().busy && !app.asking() && !app.evening.works()) giveBack();
    if (!indigo.live || !devices.used('camera')) return eye.clear(!indigo.live && !eye.canvas.hidden);  // with the line the last picture comes back: to the same place
    const at = indigo.mirror.at('CCD_PREVIEW_IMAGE', IMAGER);
    if (kind() !== 'light') return void (plain = at);  // of a flat or a dark there is nothing to see
    if (now().busy || eye.comes()?.got) eye.waits();
    if (indigo.mirror.state('CCD_PREVIEW_IMAGE', IMAGER) === 'Ok' && at !== plain) {
      if (at !== offer.when) {
        const began = indigo.mirror.began('CCD_PREVIEW_IMAGE', IMAGER) && indigo.mirror.began('CCD_EXPOSURE', IMAGER);
        offer = { when: at, stood: began && !moved(began) && stands() };
      }
      eye.show(value('CCD_PREVIEW_IMAGE', 'IMAGE'), at);
    }
  }

  // A page: the order of the evening, the last picture, what there is to say and to press.
  const sheet = (id, words) => ({
    what: () => indigo.live,
    build: () => [app.tabs('pictures'), h('div', { className: 'rows' }, h('div', { className: 'steps pair' }), id === 'pictures' && glass, h('div', { className: 'verdict' }), h('p', { className: 'key' }), h('div', { className: 'sets' }))],
    fill(box) {
      const [steps, key, words_, sets] = ['.steps', '.key', '.verdict', '.sets'].map(c => box.querySelector(c));
      const missing = indigo.live && devices.missing('camera');
      if (id === 'pictures') captionWords();
      key.hidden = id !== 'pictures' || kind() !== 'light' || eye.empty();
      key.style.visibility = glass.classList.contains('old') ? 'hidden' : '';  // it is the name of the new one; the buttons below stay where they are
      steps.hidden = !indigo.live || Boolean(missing);
      if (!indigo.live) return put(words_, 0, () => [h('h1', {}, text.looking), h('p', {}, text.lookingText)]);
      if (missing) { put(words_, missing.what, missing.build); return sets.replaceChildren(); }
      const w = words(), label = now().frames ? file() : text.pictures.tried, moved = serial().id && last.id === serial().id && text.pictures.moved({ ...last, dithered: dithered() });
      put(steps, [id, app.evening.steps()], () => app.evening.steps().map(([to, label, says]) => h('button', { className: to === id ? 'chosen' : '', onclick: () => to === id || app.open(to) }, h('small', {}, label), says)));
      put(key, [label, moved], () => [label, moved && h('br'), moved]);
      put(words_, [w.title, w.lines, w.loud, app.note(), w.fields?.map(f => f[1]), w.why, w.acts?.map(a => a[0])], () => [h('h1', {}, w.title), ...(w.lines || []).filter(Boolean).map(l => h('p', {}, l)),
        ...[w.loud, app.note()].filter(Boolean).map(l => h('p', { className: 'loud' }, l)),
        w.fields && h('div', { className: 'pair' }, ...w.fields.map(([label, says, act]) => h('button', { onclick: act }, h('small', {}, label), says))),
        w.why && h('p', {}, w.why),
        h('div', {}, ...(w.acts || []).map(([label, act, main]) => button(label, () => act(), main ? 'main' : '')))]);
      put(sets, [w.rows, devices.used('camera'), devices.focal('camera'), now().busy], () => [...(w.rows || []).map(({ title, lines, acts }) =>
        h('section', {}, h('h2', {}, title), ...lines.filter(Boolean).map(l => h('p', {}, l)), acts?.length && h('div', {}, ...acts.map(([label, act, main]) => button(label, act, main ? 'main' : ''))))),
        ...devices.rows(now().busy, 'camera')]);
    },
  });

  return {
    now, serial, end, ended, left, watch, ready: () => devices.used('camera'), shoot, set, sheet, busyWords, file: () => value('CCD_IMAGE_FILE', 'FILE') || '', shutter: () => canon() ? items('DSLR_SHUTTER') : {},
    dial: { bulb: () => !wrongDial(), manual: () => !canon() || Boolean(value('DSLR_PROGRAM', '3')) },
    iso, isos: () => isos().map(i => i.iso), setIso, series, keep: changes => app.save({ pictures: { ...series(), ...changes } }),
    page: sheet('pictures', words),
  };
}
