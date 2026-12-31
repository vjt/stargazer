// The equipment: telescopes, eyepieces, Barlow lenses and reducers, cameras; and the setups that he puts together from them. With a camera that is
// connected the telescope takes pictures; without one he looks through it, with the setup that he chose last. Nobody has to say which,
// but he may: a setup with an eyepiece that he chooses while a camera is connected counts until he takes the camera again.
//
// All of it is one small file on the telescope, /gear.json: every phone sees the same, and Safari cannot throw it away.
import { IMAGER } from './indigo.js';
import { button, h } from './parts.js';
import { text } from './text.js';
import { view } from './night.js';

// What is known of each thing: the numbers to be typed, and which of them may be missing. A camera gives its own.
const FIELDS = { tubes: ['aperture', 'focal'], eyepieces: ['focal', 'field', 'stop'], lenses: ['factor'], cameras: ['width', 'height', 'pixel'] };
const KINDS = Object.keys(FIELDS), MAY_LACK = ['stop'];

export function setups(app, gear) {
  const { indigo } = app;
  let all = { tubes: [], eyepieces: [], lenses: [], cameras: [], setups: [], marks: [], ...app.saved.gear }, own = Boolean(app.saved.gear);
  let kind = 'tubes', open = null;   // the thing, or the setup, that has a page of its own now
  let failed = false, why = '';      // why this setup cannot be used, once he has asked

  async function load() {
    const answer = await fetch('/gear.json', { cache: 'no-store' }).catch(() => null);
    if (answer?.status === 200) {
      all = { ...all, ...await answer.json() };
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

  // The camera at work: its numbers are INDIGO's, and so is the focal length.
  function camera() {
    const id = gear.used('camera'), info = field => indigo.mirror.value('CCD_INFO', field, IMAGER);
    return id ? { name: id, width: info('WIDTH'), height: info('HEIGHT'), pixel: info('PIXEL_SIZE') } : null;
  }

  // What looks at the sky now: { camera, title, width, height, round, … }; without a width when nobody knows it.
  function now() {
    const it = !all.byEye && camera();
    if (it) return { camera: true, title: it.name, ...(complete('cameras', it) && gear.focal('camera') && view({ tube: { focal: gear.focal('camera') }, camera: it })) };
    const setup = find('setups', all.eye);
    return { camera: false, title: setup ? title(setup) : '', ...(setup && sees(setup)) };
  }

  // A camera that is seen for the first time goes into the list by itself.
  function watch() {
    const it = camera();
    if (it && complete('cameras', it) && !all.cameras.some(c => c.name === it.name)) put('cameras', { ...add('cameras'), ...it });
  }

  // What keeps him from using it, in words, or nothing.
  function trouble(setup) {
    const parts = ['tubes', 'lenses', 'eyepieces', 'cameras'].map((k, i) => [k, find(k, setup[['tube', 'lens', 'eyepiece', 'camera'][i]])]), half = parts.find(([k, t]) => t && !complete(k, t));
    const [[, tube], , [, eyepiece], [, wanted]] = parts, there = camera();
    if (!tube) return text.gear.noTube;
    if (!eyepiece && !wanted) return text.gear.noEye;
    if (half) return text.gear.half(name(...half));
    if (wanted && there?.name !== wanted.name) return there ? text.gear.another(there.name, wanted.name) : text.gear.notThere(wanted.name);
  }
  function use(setup) {
    const there = camera();
    if (why = trouble(setup)) return app.draw();
    all.byEye = !setup.camera && Boolean(there);
    if (!setup.camera) all.eye = setup.id;
    keep();
    if (setup.camera) gear.setFocal('camera', Math.round(find('tubes', setup.tube).focal * (find('lenses', setup.lens)?.factor || 1)));  // the one that INDIGO computes with
    app.open('gear');
  }
  const used = s => s.camera ? !all.byEye && camera()?.name === find('cameras', s.camera)?.name && Math.abs(gear.focal('camera') - find('tubes', s.tube)?.focal * (find('lenses', s.lens)?.factor || 1)) < 1 : (all.byEye || !camera()) && s.id === all.eye;

  // ---- the pages

  const row = (label, value, ...acts) => h('section', {}, h('h2', {}, label), value, acts.some(Boolean) && h('div', {}, ...acts));
  const choice = (label, act, on) => button(label, act, on ? 'chosen' : '');
  const show = (page, k, thing) => { kind = k; open = thing; why = ''; app.open(page); };
  const unsaved = () => failed && h('p', { className: 'loud' }, text.gear.failed);

  return {
    now, watch, load,
    // Where the tube or the camera touches (reach.js), as whoever uses the telescope has shown it. One list, for what is mounted now.
    marks: () => all.marks, before: () => all.before ?? 2,
    mark: ({ ra, dec }) => { all.marks = [...all.marks, { ra, dec }]; keep(); },
    unmark: mark => { all.marks = all.marks.filter(m => m !== mark); keep(); },
    stopBefore: degrees => { all.before = Math.min(10, Math.max(1, degrees)); keep(); },
    unsaved: () => failed && text.gear.failed,
    dark: () => all.dark || 21,  // magnitudes per square second of arc straight up: the country, until he says otherwise
    pages: {
      gear: {
        what: () => [all, now(), failed, camera()?.name],
        build: () => {
          const it = now(), idle = all.byEye && camera();
          return h('div', { className: 'rows' }, unsaved(),
            row(text.gear.now, it.title ? h('b', {}, it.title) : text.gear.nothing, it.width && h('p', { className: 'key' }, text.gear.sees(it)),
              idle && h('p', {}, text.gear.byEye(idle.name)), idle && button(text.gear.toCamera, () => { all.byEye = false; keep(); })),
            row(text.gear.setups, '', ...all.setups.map(s => choice(title(s), () => show('setup', 'setups', s), used(s))), button(text.gear.compose, () => show('setup', 'setups', { ...add('setups'), ...(all.tubes.length === 1 && { tube: all.tubes[0].id }) }), 'main', !all.tubes.length)),
            ...KINDS.map(k => row(text.gear.kinds[k], '', ...all[k].map(t => button(name(k, t), () => show('thing', k, t))), k !== 'cameras' && button(text.gear.add[k], () => show('thing', k, { ...add(k), ...(k === 'tubes' && !all.tubes.length && app.saved.focal?.camera && { focal: app.saved.focal.camera }) })),
              k === 'cameras' && !all.cameras.length && h('p', { className: 'key' }, text.gear.cameras))),
            row(text.gear.sky, h('p', { className: 'key' }, text.gear.skyText), ...text.gear.skies.map(([label, dark]) => choice(label, () => { all.dark = dark; keep(); }, (all.dark || 21) === dark))));
        },
      },
      thing: {
        what: () => [kind, open, failed],
        build: () => {
          const set = change => { open = { ...open, ...change }; put(kind, open); };
          return h('div', { className: 'rows' }, unsaved(), h('section', {}, h('h1', {}, name(kind, open) || text.gear.kinds[kind])),
            row(text.gear.name, open.name || text.gear.short[kind](open) || '…', button(text.type, () => app.write(text.gear.name, open.name, words => set({ name: words })))),
            ...FIELDS[kind].map(f => { const [label, unit, hint] = text.gear.fields[f]; return row(label, open[f] ? `${text.number(open[f], Number.isInteger(open[f]) ? 0 : 2)} ${unit}` : hint || '…',
              kind !== 'cameras' && button(text.type, () => app.type(label, unit, open[f] || '', x => set({ [f]: x })))); }),
            h('section', {}, h('div', {}, button(text.gear.done, () => app.open('gear'), 'main'),
              button(text.gear.remove, () => { all[kind] = all[kind].filter(t => t.id !== open.id); keep(); app.open('gear'); }))));
        },
      },
      setup: {
        what: () => [open, all, failed, why, camera()?.name],
        build: () => {
          const set = change => { open = { ...open, ...change }; why = ''; put('setups', open); }, it = sees(open);
          const pick = (kind, slot, extra = {}) => all[kind].map(t => choice(name(kind, t), () => set({ [slot]: t.id, ...extra }), open[slot] === t.id));
          return h('div', { className: 'rows' }, unsaved(), h('section', {}, h('h1', {}, title(open)), h('p', { className: 'key' }, it ? text.gear.sees(it) : text.gear.missing)),
            row(text.gear.kinds.tubes, !all.tubes.length && text.gear.none, ...pick('tubes', 'tube')),
            row(text.gear.kinds.lenses, '', choice(text.gear.without, () => set({ lens: undefined }), !open.lens), ...pick('lenses', 'lens')),
            row(text.gear.behind, !all.eyepieces.length && !all.cameras.length && text.gear.none, ...pick('eyepieces', 'eyepiece', { camera: undefined }), ...pick('cameras', 'camera', { eyepiece: undefined })),
            h('section', {}, why && h('p', { className: 'loud' }, why), h('div', {},
              button(text.gear.use, () => use(open), 'main'), button(text.gear.back, () => app.open('gear')),
              button(text.gear.remove, () => { all.setups = all.setups.filter(s => s.id !== open.id); keep(); app.open('gear'); }))));
        },
      },
    },
  };
}
