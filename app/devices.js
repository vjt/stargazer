// The cameras, and what moves the mount for the guider. INDIGO forgets which ones after every start; this phone
// remembers, and offers the last one first.
import { GUIDER, IMAGER, MOUNT } from './indigo.js';
import { button, h } from './parts.js';
import { text } from './text.js';

const LISTS = {
  guide: [GUIDER, 'FILTER_CCD_LIST'], pulses: [GUIDER, 'FILTER_GUIDER_LIST'], camera: [IMAGER, 'FILTER_CCD_LIST'],
};

export function devices(app) {
  const { indigo } = app;

  function names(slot) {
    const [agent, list] = LISTS[slot];
    return Object.entries(indigo.mirror.items(list, agent)).filter(([name]) => name !== 'NONE').map(([name, { value }]) => ({ name, value }));
  }
  function used(slot) {
    const [agent, list] = LISTS[slot];
    return indigo.live && indigo.mirror.state(list, agent) === 'Ok' && names(slot).find(d => d.value)?.name;
  }
  // INDIGO took it away by itself: no power, or the cable.
  const gone = slot => indigo.live && indigo.mirror.state(LISTS[slot][1], LISTS[slot][0]) === 'Alert';

  async function connect(slot, name) {
    const [agent, list] = LISTS[slot];
    const good = await app.ask(text.connecting, () => {
      indigo.change(list, { [name]: true }, agent);
      // Agents that know each other: a slew or a limit of the mount then ends guiding and pictures without this page.
      indigo.change('FILTER_RELATED_AGENT_LIST', { [GUIDER]: true, [IMAGER]: true }, MOUNT);
      indigo.change('FILTER_RELATED_AGENT_LIST', { [MOUNT]: true, [GUIDER]: true }, IMAGER);
    }, () => used(slot) === name && (slot === 'pulses' || indigo.mirror.state('CCD_LENS', agent)), 15, text.failed.device);
    if (!good) return;
    app.save({ [slot]: name });
    if (slot !== 'pulses' && app.saved.focal?.[slot]) setFocal(slot, app.saved.focal[slot]);
    // Whoever connects the guide camera has touched it, or it is another evening: INDIGO still has the old calibration.
    if (slot !== 'camera') indigo.change('AGENT_GUIDER_SETTINGS', { SPEED_RA: 0, SPEED_DEC: 0 }, GUIDER);
  }

  const leave = slot => app.ask(text.asking, () => indigo.change(LISTS[slot][1], { NONE: true }, LISTS[slot][0]), () => !used(slot), 10, text.failed.device);

  // Millimetres; INDIGO keeps centimetres.
  const focal = slot => (indigo.mirror.value('CCD_LENS', 'FOCAL_LENGTH', LISTS[slot][0]) || 0) * 10;
  // How much of the sky is in one point of a picture: arc seconds, 0 when nobody knows. INDIGO has the same number in
  // CCD_LENS_FOV, but takes it away when the pulses are changed, until the camera is chosen again.
  function pixel(slot) {
    const agent = LISTS[slot][0], size = indigo.mirror.value('CCD_INFO', 'PIXEL_SIZE', agent), bin = indigo.mirror.value('CCD_BIN', 'HORIZONTAL', agent);
    return focal(slot) && size && bin ? 206.265 * size * bin / focal(slot) : 0;
  }
  function setFocal(slot, mm) {
    app.save({ focal: { ...app.saved.focal, [slot]: mm } });
    return app.ask(text.asking, () => indigo.change('CCD_LENS', { FOCAL_LENGTH: mm / 10 }, LISTS[slot][0]), () => Math.abs(focal(slot) - mm) < 0.1, 3, text.failed.setting);
  }

  return {
    used, gone, pixel, focal, setFocal,
    // The question that is still open among these, as the content of a box; nothing when all of them are there.
    missing(...slots) {
      const slot = slots.find(s => !used(s));
      if (!slot) return null;
      const others = Object.keys(LISTS).filter(s => s !== slot).map(used), last = app.saved[slot];
      const list = names(slot).map(d => d.name).filter(n => !others.includes(n)).sort((a, b) => (b === last) - (a === last));
      return { what: [slot, list, last, app.asking()], build: () => [
        h('h1', {}, app.asking() || text.which[slot]), h('p', {}, list.length ? text.whichText[slot] : text.whichNone),
        ...list.map(name => button(app.nameOf(name), () => connect(slot, name), name === last ? 'main' : '', Boolean(app.asking()))),
      ] };
    },
    // The rows that change them, for the bottom of a page. INDIGO does not change a device that is at work.
    rows: (busy, ...slots) => slots.flatMap(slot => [
      h('section', {}, h('h2', {}, text.device[slot]), used(slot) && app.nameOf(used(slot)), h('div', {}, button(text.change, () => leave(slot), '', busy))),
      slot !== 'pulses' && h('section', {}, h('h2', {}, text.focal[slot]), focal(slot) ? `${text.number(focal(slot))} mm` : text.unknown,
        h('div', {}, button(text.type, () => app.type(text.focal[slot], 'mm', focal(slot) || '', mm => setFocal(slot, mm))))),
    ]),
  };
}
