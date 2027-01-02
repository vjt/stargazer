// The equipment: telescopes, eyepieces, Barlow lenses and reducers, cameras; and the setups that he puts together from them. With a camera that is
// connected the telescope takes pictures; without one the setup that he chose last counts, with an eyepiece or with a camera that is not there: then
// the sky shows how much it would see. Nobody has to say which, but he may: a setup that he chooses while another camera is connected counts until he takes that one.
// In the file `eye` is the setup that counts when no camera does, and `byEye` says that it counts before the connected one (an older app reads them the same way).
//
// All of it is one small file on the telescope, /gear.json: every phone sees the same, and Safari cannot throw it away.
import { IMAGER } from './indigo.js';
import { button, h } from './parts.js';
import { text } from './text.js';
import { view } from './night.js';

// What is known of each thing: the numbers to be typed, and which of them may be missing. A camera gives its own.
const FIELDS = { tubes: ['aperture', 'focal'], eyepieces: ['focal', 'field', 'stop'], lenses: ['factor'], cameras: ['width', 'height', 'pixel'] };
const KINDS = Object.keys(FIELDS), MAY_LACK = ['stop'], ALIGNMENT = 'MOUNT_X_MOUNT_ALIGNMENT';

export function setups(app, gear) {
  const { indigo } = app;
  const mine = ({ marks, before, ...gear }) => gear;  // the marks were once in here: the keeper has them now
  let all = { tubes: [], eyepieces: [], lenses: [], cameras: [], setups: [], ...mine(app.saved.gear || {}) }, own = Boolean(app.saved.gear);
  let kind = 'tubes', open = null;   // the thing, or the setup, that has a page of its own now
  let failed = false, why = '';      // why this setup cannot be used, once he has asked
  let leaving = false;               // he has pressed "Elimina", and is asked whether he means it

  async function load() {
    const answer = await fetch('/gear.json', { cache: 'no-store' }).catch(() => null);
    if (answer?.status === 200) {
      all = { ...all, ...mine(await answer.json()) };
      app.save({ gear: all });
    } else if (answer?.status === 204 && own) keep();  // the telescope is new, and this phone remembers
    own = false;
  }
  async function keep() {
    app.save({ gear: all });
    const answer = await fetch('/gear.json', { method: 'PUT', body: JSON.stringify(all) }).catch(() => null);
    failed = !answer?.ok;
    app.draw();
  }
  const find = (kind, id) => all[kind].find(t => t.id === id);
  const put = (kind, thing) => { all[kind] = all[kind].some(t => t.id === thing.id) ? all[kind].map(t => t.id === thing.id ? thing : t) : [...all[kind], thing]; return keep(); };
  const add = kind => ({ id: 1 + Math.max(0, ...KINDS.concat('setups').flatMap(k => all[k].map(t => t.id))), ...(kind === 'setups' ? {} : { name: '' }) });

  const complete = (kind, t) => t && FIELDS[kind].every(f => t[f] > 0 || MAY_LACK.includes(f) || f === 'field' && t.stop > 0);
  const name = (kind, t) => t.name || text.gear.short[kind](t);
  // What a setup sees, or null while something is missing.
  function sees(setup) {
    const tube = find('tubes', setup.tube), lens = find('lenses', setup.lens), eyepiece = find('eyepieces', setup.eyepiece), camera = find('cameras', setup.camera);
    if (!complete('tubes', tube) || lens && !complete('lenses', lens) || !(complete('eyepieces', eyepiece) || complete('cameras', camera))) return null;
    return view({ tube, factor: lens?.factor, eyepiece, camera });
  }
  const title = s => ['tubes', 'lenses', 'eyepieces', 'cameras'].map((k, i) => { const t = find(k, s[['tube', 'lens', 'eyepiece', 'camera'][i]]); return t && name(k, t); }).filter(Boolean).join(' + ') || text.gear.empty;

  // The camera at work: its numbers are INDIGO's, and so is the focal length. While there is no line to INDIGO it is the last one that we know of.
  let known = null;
  function camera() {
    if (!indigo.live) return known;
    const id = gear.used('camera'), info = field => indigo.mirror.value('CCD_INFO', field, IMAGER);
    return known = id ? { name: id, width: info('WIDTH'), height: info('HEIGHT'), pixel: info('PIXEL_SIZE'), focal: gear.focal('camera') } : null;
  }

  // What looks at the sky now: { camera, away, title, width, height, round, … }; without a width when nobody knows it. `away`: it has a camera, which is not connected.
  function now() {
    const there = camera(), setup = find('setups', all.eye), wanted = setup && find('cameras', setup.camera);
    if (there && (!all.byEye || there.name === wanted?.name)) return { camera: true, title: there.name, ...(complete('cameras', there) && there.focal && view({ tube: there, camera: there })) };
    return { camera: Boolean(wanted), ...(wanted && { away: wanted.name }), title: setup ? title(setup) : '', ...(setup && sees(setup)) };
  }

  // A camera that is seen for the first time goes into the list by itself.
  function watch() {
    const { focal, ...it } = camera() || {};
    if (complete('cameras', it) && !all.cameras.some(c => c.name === it.name)) put('cameras', { ...add('cameras'), ...it });
  }

  // What keeps him from using it, in words, or nothing.
  function trouble(setup) {
    const parts = ['tubes', 'lenses', 'eyepieces', 'cameras'].map((k, i) => [k, find(k, setup[['tube', 'lens', 'eyepiece', 'camera'][i]])]), half = parts.find(([k, t]) => t && !complete(k, t));
    const [[, tube], , [, eyepiece], [, wanted]] = parts;
    if (!tube) return text.gear.noTube;
    if (!eyepiece && !wanted) return text.gear.noEye;
    if (half) return text.gear.half(name(...half));
  }
  const focal = s => Math.round(find('tubes', s.tube)?.focal * (find('lenses', s.lens)?.factor || 1));
  function use(setup) {
    if (why = trouble(setup)) return app.draw();
    const there = camera(), here = there && find('cameras', setup.camera)?.name === there.name;
    all.byEye = Boolean(there) && !here;
    if (!here) all.eye = setup.id;
    keep();
    // The one that INDIGO computes with: now, or when that camera is connected (devices.js).
    if (here) gear.setFocal('camera', focal(setup));
    else if (setup.camera) app.save({ focal: { ...app.saved.focal, camera: focal(setup) } });
    app.open('gear');
  }
  function used(s) {
    const it = now();
    return it.camera && !it.away ? find('cameras', s.camera)?.name === it.title && Math.abs(camera().focal - focal(s)) < 1 : s.id === all.eye;
  }

  // How the mount aligns, when it is one that lets him choose: what it says, and not what he has pressed.
  function alignment() {
    const { mirror } = indigo, { ONE, MANY } = mirror.items(ALIGNMENT), { COUNT } = mirror.items(`${ALIGNMENT}_STARS`);
    if (!MANY) return null;
    const { moving, tracking, known } = app.mount(), why = moving ? 'moves' : tracking ? 'follows' : '';
    return { ONE: ONE.value, MANY: MANY.value, state: mirror.state(ALIGNMENT), why, known, stars: MANY.value && COUNT && [COUNT.value, COUNT.max] };
  }

  // ---- the pages

  const row = (label, value, ...acts) => h('section', {}, h('h2', {}, label), value, acts.some(Boolean) && h('div', {}, ...acts));
  const choice = (label, act, on) => button(label, act, on ? 'chosen' : '');
  const show = (page, k, thing) => { kind = k; open = thing; why = ''; leaving = false; app.open(page); };
  // The last buttons of a page. "Elimina" asks first, and nothing moves meanwhile: a finger that presses twice finds "No, tienilo" in the same place.
  function last(kind, setups, label, act) {
    const mean = on => () => { leaving = on; app.draw(); };
    const gone = () => { all[kind] = all[kind].filter(t => t.id !== open.id); keep(); app.open('gear'); };
    return h('section', {}, why && h('p', { className: 'loud' }, why), h('div', {}, ...leaving
      ? [button(text.gear.removeYes(setups), gone), button(text.gear.removeNo, mean(false), 'main')]
      : [button(label, act, 'main'), button(text.gear.remove, mean(true))]));
  }
  const unsaved = () => failed && h('p', { className: 'loud' }, text.gear.failed);

  return {
    now, watch, load,
    dark: () => all.dark || 21,  // magnitudes per square second of arc straight up: the country, until he says otherwise
    pages: {
      gear: {
        what: () => [all, now(), failed, camera()?.name, alignment()],
        build: () => {
          const it = now(), there = camera(), idle = (it.away || !it.camera) && there, aligns = alignment();
          return h('div', { className: 'rows' }, unsaved(),
            row(text.gear.now, it.title ? h('b', {}, it.title) : text.gear.nothing, it.width && h('p', { className: 'key' }, text.gear.sees(it)),
              it.away && h('p', {}, text.gear.away(it.away)), idle && h('p', {}, text.gear.idle(idle.name, it.away)), idle && button(text.gear.take(idle.name), () => { all.byEye = false; keep(); })),
            aligns && h('section', {}, h('h2', {}, text.gear.align), aligns.stars && h('b', {}, text.gear.stars(...aligns.stars)), aligns.state === 'Alert' && h('p', { className: 'loud' }, text.gear.alignFailed),
              h('p', { className: 'key' }, aligns.why ? app.refused(aligns) : aligns.known ? text.gear.alignText : text.gear.alignLost),
              h('div', {}, ...['ONE', 'MANY'].map(way => button(text.gear[way], () => indigo.change(ALIGNMENT, { [way]: true }), aligns[way] ? 'chosen' : '', Boolean(aligns.why) || aligns.state === 'Busy')))),
            row(text.gear.setups, '', ...all.setups.map(s => choice(title(s), () => show('setup', 'setups', s), used(s))), button(text.gear.compose, () => show('setup', 'setups', { ...add('setups'), ...(all.tubes.length === 1 && { tube: all.tubes[0].id }) }), 'main', !all.tubes.length)),
            ...KINDS.map(k => row(text.gear.kinds[k], '', ...all[k].map(t => button(name(k, t), () => show('thing', k, t))), k !== 'cameras' && button(text.gear.add[k], () => show('thing', k, { ...add(k), ...(k === 'tubes' && !all.tubes.length && app.saved.focal?.camera && { focal: app.saved.focal.camera }) })),
              k === 'cameras' && !all.cameras.length && h('p', { className: 'key' }, text.gear.cameras))),
            row(text.gear.sky, h('p', { className: 'key' }, text.gear.skyText), ...text.gear.skies.map(([label, dark]) => choice(label, () => { all.dark = dark; keep(); }, (all.dark || 21) === dark))));
        },
      },
      thing: {
        what: () => [kind, open, failed, leaving],
        build: () => {
          const set = change => { open = { ...open, ...change }; put(kind, open); };
          return h('div', { className: 'rows' }, unsaved(), h('section', {}, h('h1', {}, name(kind, open) || text.gear.kinds[kind])),
            row(text.gear.name, open.name || text.gear.short[kind](open) || '…', button(text.type, () => app.write(text.gear.name, open.name, words => set({ name: words })))),
            ...FIELDS[kind].map(f => { const [label, unit, hint] = text.gear.fields[f]; return row(label, open[f] ? `${text.number(open[f], Number.isInteger(open[f]) ? 0 : 2)} ${unit}` : hint || '…',
              kind !== 'cameras' && button(text.type, () => app.type(label, unit, open[f] || '', x => set({ [f]: x })))); }),
            last(kind, all.setups.filter(s => [s.tube, s.lens, s.eyepiece, s.camera].includes(open.id)).length, text.gear.done, () => app.open('gear')));
        },
      },
      setup: {
        what: () => [open, all, failed, why, leaving, camera()?.name],
        build: () => {
          const set = change => { open = { ...open, ...change }; why = ''; put('setups', open); }, it = sees(open);
          const pick = (kind, slot, extra = {}) => all[kind].map(t => choice(name(kind, t), () => set({ [slot]: t.id, ...extra }), open[slot] === t.id));
          return h('div', { className: 'rows' }, unsaved(), h('section', {}, h('h1', {}, title(open)), h('p', { className: 'key' }, it ? text.gear.sees(it) : text.gear.missing)),
            row(text.gear.kinds.tubes, !all.tubes.length && text.gear.none, ...pick('tubes', 'tube')),
            row(text.gear.kinds.lenses, '', choice(text.gear.without, () => set({ lens: undefined }), !open.lens), ...pick('lenses', 'lens')),
            row(text.gear.behind, !all.eyepieces.length && !all.cameras.length && text.gear.none, ...pick('eyepieces', 'eyepiece', { camera: undefined }), ...pick('cameras', 'camera', { eyepiece: undefined })),
            last('setups', 0, text.gear.use, () => use(open)));
        },
      },
    },
  };
}
