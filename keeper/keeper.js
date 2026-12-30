// What the keeper decides, without a network (that is main.js): which order goes on to INDIGO, for which phone, and when the mount
// must stop. The rules of the sky are the ones of the page, app/guard.js. What INDIGO's own side does when we are gone: drivers/aux_brake.
//
// To the phones it speaks as INDIGO does, as one more device, `Keeper`:
//   LIMITS   LOWEST                the lowest height, one for all phones
//   COMMAND  MINE, OTHER           who commands: this phone, another one, or nobody. The order TAKE takes it
//   PHONE    ID                    only an order: the name of a phone, so it is the same one after it has slept
//   REFUSED  NO, ORDER             why the last order of this phone did not go on: the words of refusal(), or one of these:
//                                  other, stopped, moves, blind, unknown
//   STOPPED  NO                    why the keeper has stopped the mount, until something is allowed to move again: the words of refusal(),
//                                  or unwatched (the brake has done it, nobody was here), and `what`: go, park, hand, follow
import { BRAKE, GUIDER, IMAGER, KEEPER, MOUNT, Mirror, order } from '../app/indigo.js';
import { mount, site } from '../app/mount.js';
import { refusal, way } from '../app/guard.js';
import { Watch } from './watch.js';

// The orders that the app gives. null: whatever item.
const LISTS = { FILTER_CCD_LIST: null, FILTER_RELATED_AGENT_LIST: null }, ABORT = { AGENT_ABORT_PROCESS: null };
const VIEW = { CCD_PREVIEW: null, CCD_JPEG_SETTINGS: null };
const ORDERS = {
  [MOUNT]: { ...LISTS, ...ABORT, FILTER_MOUNT_LIST: null, GEOGRAPHIC_COORDINATES: null, MOUNT_TRACKING: null, AGENT_MOUNT_EQUATORIAL_COORDINATES: null, AGENT_START_PROCESS: ['SLEW', 'SYNC', 'PARK'],
    MOUNT_PARK: ['UNPARKED'], MOUNT_HOME_SET: ['CURRENT'], MOUNT_SLEW_RATE: null, MOUNT_MOTION_RA: null, MOUNT_MOTION_DEC: null, MOUNT_X_STARGO_ARROWS: null, MOUNT_X_STARGO_POLAR_LIGHT: null, MOUNT_X_STARGO_TOP_SPEED: null, MOUNT_X_STARGO_SPEEDS: null },
  [GUIDER]: { ...LISTS, ...ABORT, ...VIEW, FILTER_GUIDER_LIST: null, CCD_LENS: null, CCD_UPLOAD_MODE: null, AGENT_GUIDER_SETTINGS: null, AGENT_PROCESS_FEATURES: null, AGENT_GUIDER_STARS: null, AGENT_GUIDER_SELECTION: null,
    AGENT_GUIDER_DITHERING_STRATEGY: null, AGENT_START_PROCESS: null },
  [IMAGER]: { ...LISTS, ...ABORT, ...VIEW, CCD_LENS: null, CCD_UPLOAD_MODE: null, DSLR_DELETE_IMAGE: null, DSLR_CAPTURE_DESTINATION: null, CCD_MODE: null, CCD_IMAGE_FORMAT: null, CCD_LOCAL_MODE: null, AGENT_PROCESS_FEATURES: null,
    AGENT_IMAGER_BATCH: null, AGENT_IMAGER_BREAKPOINT: null, CCD_FRAME_TYPE: null, DSLR_ISO: null, DSLR_SHUTTER: null, CCD_GAIN: null, AGENT_START_PROCESS: ['EXPOSURE'] },
  [BRAKE]: { STOP: null, BRAKE: null, KNOWS: null },
  [KEEPER]: { LIMITS: ['LOWEST'], COMMAND: ['TAKE'], PHONE: ['ID'] },
};
// The page of the pole speaks to its camera without an agent. SIMULATION_SETUP: only a simulated camera has it, for the scripts.
const CAMERA = { ...VIEW, CONNECTION: null, CCD_EXPOSURE: null, SIMULATION_SETUP: null };
const own = (o, k) => Object.hasOwn(o, k) ? o[k] : undefined;

export function passes(device, name, items, cameras) {
  const allowed = own(own(ORDERS, device) || (cameras.includes(device) ? CAMERA : {}), name);
  return allowed === null || Boolean(allowed) && items.length === 1 && allowed.includes(items[0]);
}

// What makes something stand still goes on for everybody, always.
const stills = (device, name, items) => name === 'AGENT_ABORT_PROCESS' || device === BRAKE && (name === 'STOP' || items.SECONDS === 0)
  || device === MOUNT && (name === 'MOUNT_TRACKING' && items.OFF === true || name.startsWith('MOUNT_MOTION_')) && !Object.entries(items).some(([item, on]) => on && item !== 'OFF');

// The devices that he has chosen, to be loaded again.
const CHOICES = { [MOUNT]: ['FILTER_MOUNT_LIST', 'FILTER_RELATED_AGENT_LIST'], [GUIDER]: ['FILTER_CCD_LIST', 'FILTER_GUIDER_LIST', 'FILTER_RELATED_AGENT_LIST'], [IMAGER]: ['FILTER_CCD_LIST', 'FILTER_RELATED_AGENT_LIST'] };

// The brake lets a movement go on for so many seconds after each position. The longest time between two of them was 2.0 s on a StarGO,
// where a goto begins (docs/findings.md).
const MOVES = 3;

const said = (kind, name, items, state = 'Ok') => {
  const type = { boolean: 'Switch', string: 'Text', number: 'Number' }[typeof Object.values(items)[0]];
  return { [`${kind}${type}Vector`]: { version: 512, device: KEEPER, name, group: 'Main', label: name, perm: 'rw', ...(type === 'Switch' && { rule: 'AnyOfMany' }), state, items: Object.entries(items).map(([name, value]) => ({ name, label: name, value })) } };
};

export class Keeper {
  mirror = new Mirror();
  live = false;       // our own mirror is whole, and of now
  lowest;
  #devices;           // { 'agent.list': [names] }
  #save;
  #date;
  #watch = new Watch();
  #commander = null;  // the name of a phone, or the client itself when it has none
  #clients = new Set();
  #let = null;        // what may go on by itself: { stops, target }
  #asked = new Set(); // what was loaded since INDIGO has started
  #stopped = '';
  #counted = null;    // the last STOP that we have looked at

  constructor({ lowest = 15, devices = {} }, save, date = () => new Date()) {
    Object.assign(this, { lowest });
    this.#devices = devices;
    this.#save = () => save({ lowest: this.lowest, devices: this.#devices });
    this.#date = date;
  }

  // ---- the phones

  joined() {
    const client = { id: null, knows: undefined, target: null };
    this.#clients.add(client);
    return client;
  }

  left(client) {
    this.#clients.delete(client);
    if (this.#commander === client) this.#commander = null;
  }

  command(client) {
    const mine = this.#commander !== null && this.#commander === (client.id || client);
    return { MINE: mine, OTHER: this.#commander !== null && !mine };
  }

  news(client) { return said('set', 'COMMAND', this.command(client)); }

  // Ourselves, as a client hears it when it asks what there is.
  state(client) {
    return [said('def', 'LIMITS', { LOWEST: this.lowest }), said('def', 'COMMAND', this.command(client)), said('def', 'REFUSED', { NO: '', ORDER: '' }, 'Idle'), said('def', 'STOPPED', { NO: this.#stopped }, this.#stopped ? 'Alert' : 'Idle')];
  }

  // An order of a phone. Answers { up: orders for INDIGO, back: news for this phone, all: news for every phone, commands: who commands has changed }.
  order(client, message) {
    const [kind, body] = Object.entries(message || {})[0] || [];
    if (kind === 'getProperties') return { up: body?.device === KEEPER ? [] : [JSON.stringify({ getProperties: body })], back: !body?.device || body.device === KEEPER ? this.state(client) : [] };
    const { device, name } = body || {}, items = Object.fromEntries((Array.isArray(body?.items) ? body.items : []).map(i => [i?.name, i?.value]));
    const on = Object.keys(items).filter(item => items[item] !== false), no = why => this.#no(client, why, `${device}.${name}.${on}`);
    if (!/^new(Switch|Number|Text)Vector$/.test(kind) || !passes(device, name, on, Object.keys(this.mirror.items('FILTER_CCD_LIST', GUIDER)).filter(c => c !== 'NONE'))) return no({ why: 'unknown' });
    const up = order(device, name, items);  // written again: INDIGO reads what we have read
    if (stills(device, name, items)) return { up: [up] };
    if (name === 'KNOWS') return client.knows = items.STOPS, {};
    if (name === 'PHONE') {
      if (!this.command(client).OTHER && this.#commander === client) this.#commander = items.ID;
      client.id = String(items.ID) || null;
      return { back: [this.news(client)] };
    }
    if (name === 'COMMAND') return this.#take(client);

    const { MINE, OTHER } = this.command(client);
    if (OTHER) return no({ why: 'other' });
    if (name === 'BRAKE' && items.STOPS >= 0) client.knows = items.STOPS;
    // He gave it before he knew of the last STOP, or before somebody else did.
    if (client.knows !== undefined && this.live && client.knows !== this.#stops()) return no({ why: 'stopped' });
    const answer = this.#let_go(client, device, name, items, on, up);
    if (answer.why) return no(answer);
    if (!MINE) Object.assign(answer, this.#commands(client));
    // Only an order for the mount that goes on ends the last STOP for the brake: after a STOP the page also puts the pictures in order, and
    // the mount may still be about to begin. For a program that says nothing of STOPs we say what we know.
    if (answer.up?.length && device === MOUNT) answer.up.unshift(order(BRAKE, 'KNOWS', { STOPS: client.knows ?? this.#stops() ?? -1 }));
    return answer;
  }

  #no(client, no, what) {
    client.target = null;
    return { back: [said('set', 'REFUSED', { NO: JSON.stringify(no), ORDER: what }, 'Alert')] };
  }

  #commands(client) {
    this.#commander = client.id || client;
    return { commands: true };
  }

  // The other one is told, and what its finger moves stands still.
  #take(client) {
    if (this.command(client).MINE) return {};
    return { up: [order(BRAKE, 'BRAKE', { SECONDS: 0 })], ...this.#commands(client) };
  }

  #stops() { return this.mirror.value('STOPS', 'COUNT', BRAKE); }

  // The order of the one who commands: what goes to INDIGO, or { why }.
  #let_go(client, device, name, items, on, up) {
    if (device === KEEPER) {
      if (!(items.LOWEST >= 0 && items.LOWEST <= 90)) return { why: 'unknown' };
      this.lowest = items.LOWEST;
      this.#save();
      return { all: [said('set', 'LIMITS', { LOWEST: this.lowest })] };
    }
    if (items.NONE && CHOICES[device]?.includes(name)) this.#remember(device, name, []);
    if (device !== MOUNT) return { up: [up] };
    // A target alone waits for what must be done with it. INDIGO takes one also while it drops the order for it.
    if (name === 'AGENT_MOUNT_EQUATORIAL_COORDINATES') {
      client.target = { ra: items.RA, dec: items.DEC };
      return {};
    }
    // What the hand moves away from there takes the word back, and so does what follows; a finger that is still down gives no such order.
    if (name !== 'AGENT_START_PROCESS') return { up: [up], ...(this.#stopped && /^MOUNT_(MOTION|TRACKING)/.test(name) && this.#still('')) };

    if (!this.live) return { why: 'blind' };
    const now = mount(this.mirror), here = site(this.mirror), date = this.#date(), { target } = client;
    client.target = null;
    if (!now.connected) return { why: 'mount' };
    if (now.moving) return { why: 'moves' };
    const [what] = on, aim = target && order(MOUNT, 'AGENT_MOUNT_EQUATORIAL_COORDINATES', { RA: target.ra, DEC: target.dec });
    const lease = follows => order(BRAKE, 'WATCH', { MOVES, FOLLOWS: follows, STOPS: client.knows ?? this.#stops() ?? -1 });
    if (what === 'SYNC') {
      const no = refusal(target, here, date, 0);
      return no || { up: [aim, up] };
    }
    if (!now.known) return { why: 'lost' };
    if (!here) return { why: 'site' };
    const no = what === 'SLEW' && way(now.at, target, now.side, here, date, this.lowest);
    if (no) return no;
    this.#let = { stops: this.#stops(), target };
    const quiet = this.#stopped ? this.#still('') : {};
    if (what === 'PARK') return { up: [lease(0), up], ...quiet };
    // A StarGO follows the stars after a goto only when it did before it, and a STOP has ended that.
    return { up: [lease(this.#watch.lasts(target, here, date, this.lowest)), order(MOUNT, 'MOUNT_TRACKING', { ON: true }), aim, up], ...quiet };
  }

  #still(why) {
    this.#stopped = why;
    return { all: [said('set', 'STOPPED', { NO: why }, why ? 'Alert' : 'Idle')] };
  }

  // ---- INDIGO

  opened() { this.mirror = new Mirror(); this.live = false; this.#counted = null; this.#asked.clear(); }
  closed() { this.live = false; this.#let = null; }

  // What INDIGO says to us. Answers as order() does; `up` goes out on our own line.
  heard(message) {
    this.mirror.apply(message);
    const [, body] = Object.entries(message)[0];
    if (body?.device === BRAKE && this.#let && this.#let.stops !== this.#stops()) this.#let = null;
    const begins = body?.device === 'Server' && !this.live;  // asked for after all the rest
    this.live ||= begins;
    if (begins || this.live && body?.device === BRAKE && body.name === 'STOP') return this.#braked(begins);
    if (CHOICES[body?.device]?.includes(body.name)) return { up: this.#load(body.device, body.name) };
    // INDIGO says a place only when it has changed: of a mount that follows a star it tells, at each look, only the sidereal time.
    if (body?.device === MOUNT && (body.name === 'MOUNT_EQUATORIAL_COORDINATES' || body.name === 'MOUNT_LST_TIME' && !mount(this.mirror).moving)) return this.#look();
    return {};
  }

  // What the brake has done by itself, while we were not here or a moment before us. The same STOP may be told twice.
  #braked(before) {
    const stops = this.#stops(), no = { unwatched: { why: 'unwatched' }, sinks: { why: 'low', what: 'follow', lowest: this.lowest } }[this.mirror.value('STOP', 'WHY', BRAKE)];
    const { connected, moving, tracking, parked } = mount(this.mirror), stands = connected && !moving && !tracking && !parked;
    if (this.#counted === stops) return {};
    this.#counted = stops;
    return no && !this.#stopped && (stands || !before) ? this.#still(JSON.stringify(no)) : {};
  }

  #look() {
    const now = mount(this.mirror), here = site(this.mirror), date = this.#date();
    const goes = this.mirror.state('AGENT_START_PROCESS') === 'Busy';
    if (!goes && this.#let?.began) this.#let = null;
    if (goes && this.mirror.value('AGENT_START_PROCESS', 'SYNC')) return this.#watch.forget(), {};
    if (!now.at || !here) return {};  // without them nobody can judge: then only a hand moves it
    const no = this.#watch.look({ ...now, target: goes ? this.#let?.target : null }, here, date, this.lowest);
    if (no) {
      this.#let = null;
      const what = goes ? this.mirror.value('AGENT_START_PROCESS', 'PARK') ? 'park' : 'go' : now.moving ? 'hand' : 'follow';
      const told = this.#stopped ? {} : this.#still(JSON.stringify({ ...no, what }));  // the first reason is the true one
      return { up: [order(BRAKE, 'STOP', { ID: '', WHY: no.why })], ...told };
    }
    const STOPS = this.#stops() ?? -1;
    if (goes && this.#let) {
      this.#let.began = true;
      return { up: [order(BRAKE, 'WATCH', { MOVES, STOPS })] };
    }
    if (now.tracking && !now.moving) return { up: [order(BRAKE, 'WATCH', { FOLLOWS: this.#watch.lasts(now.at, here, date, this.lowest), STOPS })] };
    return {};
  }

  // ---- what he has chosen

  // What is loaded, whoever has chosen it. A device that is gone stays in here, unless he has taken it out himself.
  #remember(agent, list, names) {
    const key = `${agent}.${list}`;
    if (String(this.#devices[key] || []) === String(names)) return;
    this.#devices[key] = names;
    this.#save();
  }

  // Once each time that INDIGO starts, as soon as the device is there. The one that has loaded may be taken out again by him.
  #load(agent, list) {
    const key = `${agent}.${list}`, there = this.mirror.items(list, agent), loaded = Object.keys(there).filter(name => name !== 'NONE' && there[name].value);
    if (loaded.length && this.mirror.state(list, agent) === 'Ok') this.#remember(agent, list, loaded);
    const want = (this.#devices[key] || []).filter(name => there[name] && !this.#asked.has(`${key}.${name}`));
    want.forEach(name => this.#asked.add(`${key}.${name}`));
    const missing = want.filter(name => !loaded.includes(name));
    return missing.length ? [order(agent, list, Object.fromEntries(missing.map(name => [name, true])))] : [];
  }
}
