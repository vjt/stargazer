// Flats and darks, and the order of an evening: flats while the sky is still light, pictures, darks. The app says what comes next, and forbids nothing.
// What there is comes from the files on the telescope and from the list of darks, not from this phone.
import { add, forget, fulfilled, join, load, needs, news, since, unwritten, whole } from './darks.js';
import { all, light, read, remove, sort } from './files.js';
import { EVEN, ISO, next, times } from './flats.js';
import { IMAGER } from './indigo.js';
import { awake, button, h } from './parts.js';
import { text } from './text.js';

const FOLDER = 'calibration/%-N/', TRIAL = 'trial';

// The date of the evening, also after midnight, as INDIGO has it in its names.
const tonight = () => { const d = new Date(Date.now() - 12 * 3600e3); return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map(n => String(n).padStart(2, '0')).join('-'); };

export function calibration(app, photos) {
  const { indigo } = app;
  let seen = null;       // { flats, pictures, darks, wanted, lit }: of tonight how many flats and which pictures; all darks; and those that have light in them
  let blind = false;     // the telescope did not say what lies on it
  let looked = 0;        // when INDIGO last spoke of a picture, as we looked. Not its name: in a folder that was emptied INDIGO counts from 1 again

  // ---- what there is

  let looking = Promise.resolve();
  const look = () => looking = looking.then(see).then(now => { seen = now; blind = false; }, why => { console.warn('calibration:', why); blind = true; }).then(app.draw);
  async function see() {
    const [files, list] = await Promise.all([all(), load()]), night = tonight(), lit = [];
    const known = files.map(f => ({ ...f, ...sort(f.name) })), of = (kind, all = known.filter(f => f.kind === kind)) => all;
    for (const some of unwritten(of('dark'), list.darks)) {
      const good = [...some];
      while (good.length && (await light(good.at(-1))).lit) lit.push(good.pop());  // from the last one back: when the cap was off, it was for the last series
      const fresh = news(await read(good), list.darks);
      if (fresh.length) await add('made', fresh);
      list.darks = join(list.darks, fresh);
    }
    const [done, wanted] = [true, false].map(is => list.wanted.filter(w => fulfilled(w, list.darks) === is));
    await Promise.all(done.map(forget));
    return { darks: list.darks, wanted, lit, flats: of('flat').filter(f => f.night === night).length, pictures: await read(of('light').filter(f => f.night === night)) };
  }

  // ---- darks

  const key = ({ night, camera, iso, seconds }) => [night, camera, iso, seconds].join();
  const groups = () => seen ? needs(seen.pictures, seen.darks) : [];
  // What nobody has answered yet: there are darks of tonight, or of just these temperatures, or he has said what he wants.
  const open = () => groups().filter(g => g.far !== 0 && !g.darks.some(d => d.night === g.night) && !seen.wanted.some(w => key(w) === key(g)) && !app.saved.enough?.includes(key(g)));

  const series = () => ({ count: 20, seconds: photos.series().seconds, iso: photos.iso() ?? ISO, ...app.saved.darks });
  const keep = changes => app.save({ darks: { ...series(), ...changes } });
  let capped = false;    // the question of the cap is on the page
  const make = ({ iso, seconds, count }) => { keep({ iso, seconds, ...(count && { count }) }); capped = true; app.draw(); };
  async function later(some) {
    await add('wanted', some.map(({ camera, iso, seconds, middle, night }) => ({ camera, iso, seconds, celsius: middle, count: series().count, night }))).catch(() => app.say(text.darks.unwritten));
    return look();
  }
  const enough = some => { app.save({ enough: [...app.saved.enough || [], ...some.map(key)].slice(-50) }); app.draw(); };

  let starting = false;
  async function startDarks() {
    const { count, seconds, iso } = series();
    capped = false;
    starting = true;
    if (!await photos.set(iso)) app.say(text.iso.failed);
    else await app.ask(text.asking, () => photos.shoot({ folder: FOLDER + 'dark', name: `dark_${whole(seconds)}s_ISO${iso}_%-N_%3S`, type: 'DARK', count, seconds }), () => photos.now().busy, 3, text.failed.pictures);
    starting = false;
  }

  // The first dark of a series tells whether the cap is on: nobody has to wait for twenty of them.
  const first = {};      // series that have been looked at
  async function checkFirst() {
    const { running, kind, taken, frames } = photos.now(), id = photos.serial().id;
    if (!running || kind !== 'dark' || !taken || taken === frames || first[id]) return;
    first[id] = true;
    const it = await raw(photos.file()).then(light).catch(() => null);
    if (it?.lit && photos.serial().id === id) photos.end();
  }
  async function throwAway() {
    await Promise.all(seen.lit.map(remove));
    await look();
    capped = true;
    app.draw();
  }
  async function keepLit() {
    await add('made', await read(seen.lit)).catch(() => app.say(text.darks.unwritten));
    return look();
  }

  function darkWords() {
    const busy = photos.busyWords();
    if (busy) return busy;
    const { count, seconds, iso } = series();
    if (seen?.lit.length) return { title: text.darks.lit, lines: [text.darks.litText(seen.lit.length)], acts: [[text.darks.throw, throwAway, true], [text.darks.keep, keepLit]] };
    if (!photos.dial.bulb()) return { title: text.pictures.dial, lines: [text.pictures.dialText] };
    if (capped) return { title: text.darks.cap, lines: [text.darks.capText(series()), text.pictures.long(count * seconds)], acts: [[text.darks.begin, startDarks, true], [text.darks.leave, () => { capped = false; app.draw(); }]] };
    const type = (label, x, unit, done) => [label, text.number(x, Number.isInteger(x) ? 0 : 1) + (unit && ' ' + unit), () => app.type(label, unit, x, done)], still = open();
    return {
      title: photos.ended('dark') || (still.length ? text.darks.ask : text.darks.title), loud: blind && text.darks.blind,
      fields: [type(text.flats.many, count, '', n => keep({ count: Math.round(n) })), ...still.length ? [] : [type(text.pictures.seconds, seconds, 's', n => keep({ seconds: n })), type(text.iso.name, iso, '', n => keep({ iso: n }))]],
      acts: still.length ? [] : [[text.pictures.start, () => make(series()), true]],  // first the question below; its numbers are those of the pictures
      rows: [
        ...groups().map(g => ({ title: text.darks.tonight, lines: [text.darks.pictures(g), text.darks.have(g)], acts: still.some(s => key(s) === key(g)) && [
          [text.darks.now, () => make({ iso: g.iso, seconds: g.seconds }), true], [text.darks.later, () => later([g])], g.darks.length && [text.darks.enough, () => enough([g])]].filter(Boolean) })),
        ...(seen?.wanted || []).map(w => ({ title: text.darks.home, lines: [text.darks.wish(w), text.darks.done(since(w, seen.darks))],
          acts: [[text.darks.now, () => make(w)], [text.darks.remove, () => forget(w).then(look)]] })),
      ],
    };
  }

  // ---- flats. This page takes them one by one, because each may need another time: the phone stays awake for them

  let work = null;       // { count, done, seconds, level, slope, stop }
  let told = null;       // what came out of it: { why: 'bright' | 'dark' | 'uneven' | 'failed', seconds, slope }

  // The raw file of a picture, among those of INDIGO: a Canon names its JPEG just as well.
  const raw = async file => (await all()).find(f => f.path.startsWith(`/files${file.replace(/\.\w+$/, '')}.`) && !/\.jpe?g$/.test(f.path));

  async function shot(folder, name, { seconds, item }) {
    if (!await photos.set(photos.isos().length ? ISO : photos.iso(), item)) return null;
    photos.shoot({ folder, name, type: 'FLAT', count: 1, seconds });
    if (!await indigo.until(() => photos.now().busy, 3)) return null;
    while (!await indigo.until(() => !photos.now().busy, 60));
    return ['AGENT_START_PROCESS', 'CCD_IMAGE_FILE'].every(name => indigo.mirror.state(name, IMAGER) === 'Ok') ? raw(photos.file()) : null;  // else somebody stopped it
  }
  const sweep = async () => Promise.all((await all()).filter(f => f.name.startsWith(TRIAL + '/')).map(remove));  // trials do not stay

  async function startFlats(anyway) {
    const list = times(photos.shutter()), { count, seconds } = { count: 20, seconds: 1, ...app.saved.flats }, mine = work = { count, done: 0 };
    let time = next(list, seconds, 0.5), right = false;  // `right`: the time was the same twice
    told = null;
    awake('flats', true);
    try {
      while (work === mine && work.done < count) {
        Object.assign(work, { trial: !right, seconds: time.seconds });
        app.draw();
        const file = await shot(right ? FOLDER + 'flat' : TRIAL, right ? 'flat_%-N_%3S' : 'trial_%3S', time), it = file && await light(file);
        if (!right) await sweep();
        if (work !== mine) break;
        if (!it) { told = { why: 'failed' }; break; }
        const better = next(list, time.seconds, it.level);
        Object.assign(work, { level: it.level, slope: it.slope, last: time.seconds });
        if (typeof better === 'string') { told = { why: better }; break; }
        if (right) work.done++;
        else if (better.seconds === time.seconds) {
          right = true;
          app.save({ flats: { count, seconds: time.seconds } });
          if (it.slope > EVEN && !anyway) { told = { why: 'uneven', slope: it.slope }; break; }
        }
        time = better;
      }
    } catch (why) {
      console.warn('flats:', why);
      told = { why: 'failed' };
    }
    if (work === mine) work = null;
    awake('flats', false);
    look();
  }
  const stopFlats = () => { work = null; photos.end(); };

  function flatWords() {
    if (work) {
      const { count, done, trial, seconds, last, level, slope } = work;
      return { title: trial ? text.flats.seeking : text.pictures.count(done + 1, count, 'flat'),
        lines: [text.flats.time(seconds), level !== undefined && text.flats.full(last, level), slope !== undefined && !trial && text.flats.slope(slope), text.flats.stay], acts: [[text.flats.end, stopFlats]] };
    }
    const busy = photos.busyWords(), again = [text.flats.again, () => startFlats(), true];
    if (busy) return busy;
    if (!photos.dial.manual()) return { title: text.flats.dial, lines: [text.flats.dialText] };
    if (told?.why === 'uneven') return { title: text.flats.uneven, lines: [text.flats.slope(told.slope), text.flats.unevenText], acts: [again, [text.flats.anyway, () => startFlats(true)]] };
    if (told) return { title: text.flats[told.why], lines: [text.flats[told.why + 'Text']], loud: told.why === 'failed' && indigo.said(IMAGER)[0], acts: [again] };
    const { count } = { count: 20, ...app.saved.flats }, there = seen?.flats;
    return {
      title: there ? text.flats.have(there) : text.flats.none, lines: there ? [text.flats.valid] : [], loud: blind && text.darks.blind,
      fields: [[text.flats.many, text.number(count), () => app.type(text.flats.many, '', count, n => app.save({ flats: { ...app.saved.flats, count: Math.round(n) } }))]],
      why: text.flats.how, acts: [[text.pictures.start, () => startFlats(), true]],
    };
  }

  // ---- the order of the evening

  function steps() {
    const { busy, kind } = photos.now(), flats = seen?.flats || 0, pictures = groups().reduce((sum, g) => sum + g.count, 0), made = groups().flatMap(g => g.darks).filter(d => d.night === tonight()).reduce((sum, d) => sum + d.count, 0);
    const coming = !flats && !pictures ? 'flats' : !pictures ? 'pictures' : open().length ? 'darks' : '';
    const says = (id, n, folder, missing) => (id === 'flats' ? work : busy && kind === folder) ? text.evening.runs : !seen ? '…' : id === coming ? text.evening.now : n ? text.number(n) : missing ? text.evening.missing : text.evening.later;
    return [['flats', text.evening.flats, says('flats', flats, 'flat', pictures)], ['pictures', text.evening.pictures, says('pictures', pictures, 'light')], ['darks', text.evening.darks, says('darks', made, 'dark')]];
  }

  return {
    steps, works: () => Boolean(work) || starting,
    end() { work = null; },
    // A line for whoever has just finished pictures.
    says: () => open().map(g => text.darks.have(g))[0],
    // The question before the telescope goes elsewhere: null when there is none.
    asks: () => open().length ? { title: text.darks.ask, lines: open().flatMap(g => [text.darks.pictures(g), text.darks.have(g)]), later: () => later(open()), enough: open().every(g => g.darks.length) && (() => enough(open())) } : null,
    // Only while no picture is taken: INDIGO, the line and the card of the telescope belong to the pictures.
    watch() {
      const { busy, running } = photos.now(), at = indigo.mirror.at('CCD_IMAGE_FILE', IMAGER);
      if (running) checkFirst();
      if (!indigo.live || !photos.ready() || busy || work || looked === at) return;
      looked = at;
      look();
    },
    look,
    pages: {
      flats: photos.sheet('flats', flatWords),
      darks: photos.sheet('darks', darkWords),
      // ISO by hand, or together with the seconds: whatever has its darks already.
      iso: {
        what: () => [photos.iso(), photos.isos(), photos.series().seconds, seen?.darks.length],
        build: () => {
          const all = new Map(), own = seen?.darks.filter(d => photos.ready().includes(d.camera)) || [];
          for (const d of own.length ? own : seen?.darks || []) all.set([d.iso, d.seconds].join(), [...all.get([d.iso, d.seconds].join()) || [], d]);
          const row = (title, ...rest) => h('section', {}, h('h2', {}, title), ...rest);
          return h('div', { className: 'rows' },
            photos.isos().length && row(text.iso.name, h('div', {}, ...photos.isos().map(n => button(String(n), () => { photos.setIso(n); app.open('pictures'); }, n === photos.iso() ? 'chosen' : '')))),
            row(text.iso.have, !all.size && h('p', {}, text.iso.none), ...[...all.values()].sort(([a], [b]) => a.seconds - b.seconds || a.iso - b.iso).map(some => h('div', {},
              button(text.darks.lot(some[0]), () => { photos.keep({ seconds: some[0].seconds }); photos.setIso(some[0].iso); app.open('pictures'); }, some[0].iso === photos.iso() && some[0].seconds === photos.series().seconds ? 'chosen' : ''),
              h('p', { className: 'key' }, text.darks.warmths(some))))));
        },
      },
    },
  };
}
