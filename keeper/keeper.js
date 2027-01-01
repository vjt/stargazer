// What the keeper decides, without a network (that is main.js): which order goes on to INDIGO, for which phone, and when the mount
// must stop. The rules of the sky are the ones of the page, app/guard.js. What INDIGO's own side does when we are gone: drivers/aux_brake.
//
// To the phones it speaks as INDIGO does, as one more device, `Keeper`. Text that is more than a word is JSON.
//   LIMITS   LOWEST, BEFORE        the lowest height, and how many degrees before a mark it stops. One order sets one of them
//   MARKS    LIST                  where the tube touches (app/reach.js). Orders: MARK.HERE, "here": the axes are the ones that we know, not the
//                                  phone; UNMARK.RA .DEC
//   SPEEDS   GUIDE, CENTERING, FIND   the first three speeds of the arrows, each as a part of the greatest one that the mount has for it
//   COMMAND  MINE, OTHER           who commands: this phone, another one, or nobody. The order TAKE takes it
//   PHONE    ID                    only an order: the name of a phone, so it is the same one after it has slept
//   REFUSED  NO, ORDER             why the last order of this phone did not go on: the words of refusal() and touches(), or one of these:
//                                  other, stopped, moves, follows, busy, parked, lost, blind, mount, settings, settling, side, pole, unknown
//   ASK      TARGET, PLACES        only an order: may it go there, [RA, DEC] or "PARK"? The answer is MAY: TARGET again, NO, why not; FIRST, which one
//                                  of the PLACES it can go to first, when only the way is wrong
//   HAND     NORTH, SOUTH, EAST, WEST   for each arrow and each of the four speeds why it is off, or nothing: "", "", "low", "low"
//   AXES     AT                    how far the axes are from home, in degrees
//   UNTIL    WHEN, WHY             what it follows goes on until then
//   STOPPED  NO                    why the keeper has stopped the mount, until something is allowed to move again: the words of refusal() and
//                                  touches(), or unwatched (the brake has done it, nobody was here), and `what`: go, park, hand, follow
//   SETTINGS NO                    broken: what is kept cannot be read, so nothing moves until somebody gives the order FORGET; unsaved
//   ALERTS   LIST                  who of the two that can stop the mount was gone, the keeper or INDIGO, until somebody has read it: READ.ID
import { BRAKE, GUIDER, IMAGER, KEEPER, MOUNT, Mirror, order } from '../app/indigo.js';
import { mount, site } from '../app/mount.js';
import { refusal, sidereal, via, way } from '../app/guard.js';
import { axes, crosses, goal } from '../app/reach.js';
import { MOVES, STANDS, Watch } from './watch.js';

// The orders that the app gives. null: whatever item.
const LISTS = { FILTER_CCD_LIST: null, FILTER_RELATED_AGENT_LIST: null }, ABORT = { AGENT_ABORT_PROCESS: null };
const VIEW = { CCD_PREVIEW: null, CCD_JPEG_SETTINGS: null };
const ORDERS = {
  [MOUNT]: { ...LISTS, ...ABORT, FILTER_MOUNT_LIST: null, GEOGRAPHIC_COORDINATES: null, MOUNT_TRACKING: null, AGENT_MOUNT_EQUATORIAL_COORDINATES: null, AGENT_START_PROCESS: ['SLEW', 'SYNC', 'PARK'],
    MOUNT_PARK: ['UNPARKED'], MOUNT_HOME_SET: ['CURRENT'], MOUNT_SLEW_RATE: null, MOUNT_MOTION_RA: null, MOUNT_MOTION_DEC: null, MOUNT_X_STARGO_ARROWS: null, MOUNT_X_STARGO_POLAR_LIGHT: null, MOUNT_X_STARGO_TOP_SPEED: null, MOUNT_X_MOUNT_ALIGNMENT: null },
  [GUIDER]: { ...LISTS, ...ABORT, ...VIEW, FILTER_GUIDER_LIST: null, CCD_GAIN: null, CCD_LENS: null, CCD_UPLOAD_MODE: null, AGENT_GUIDER_SETTINGS: null, AGENT_PROCESS_FEATURES: null, AGENT_GUIDER_STARS: null, AGENT_GUIDER_SELECTION: null,
    AGENT_GUIDER_DITHERING_STRATEGY: null, AGENT_START_PROCESS: null },
  [IMAGER]: { ...LISTS, ...ABORT, ...VIEW, CCD_LENS: null, CCD_UPLOAD_MODE: null, DSLR_DELETE_IMAGE: null, DSLR_CAPTURE_DESTINATION: null, CCD_MODE: null, CCD_IMAGE_FORMAT: null, CCD_LOCAL_MODE: null, AGENT_PROCESS_FEATURES: null,
    AGENT_IMAGER_BATCH: null, AGENT_IMAGER_BREAKPOINT: null, CCD_FRAME_TYPE: null, DSLR_ISO: null, DSLR_SHUTTER: null, CCD_GAIN: null, AGENT_START_PROCESS: ['EXPOSURE'] },
  [BRAKE]: { STOP: null, BRAKE: null, KNOWS: null },
  [KEEPER]: { LIMITS: ['LOWEST', 'BEFORE'], MARK: ['HERE'], UNMARK: null, SPEEDS: null, COMMAND: ['TAKE'], PHONE: ['ID'], ASK: null, READ: ['ID'], SETTINGS: ['FORGET'] },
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

const TOP = 'MOUNT_X_STARGO_TOP_SPEED', TUNED = 'MOUNT_X_STARGO_SPEEDS', ARROWS = 'MOUNT_X_STARGO_ARROWS', ALIGNMENT = 'MOUNT_X_MOUNT_ALIGNMENT';
const PACES = ['GUIDE', 'CENTERING', 'FIND', 'MAX'];
const STARS = 15.041 / 3600;  // degrees a second
const FASTEST = 885;          // by hand, in times the stars, on a mount that does not say how fast it is
const TOPS = { 6: 600, 8: 600, 9: 600 };  // and with the top speed 9 of a StarGO; what 6 and 8 make was not measured, and is not more
const SILENCE = 1.02;         // seconds between two positions of a StarGO that moves, at most. Both MEASURED on the mount (docs/findings.md)
const WAYS = { NORTH: [0, 1], SOUTH: [0, -1], EAST: [-1, 0], WEST: [1, 0] };

const said = (kind, name, items, state = 'Ok') => {
  const type = { boolean: 'Switch', string: 'Text', number: 'Number' }[typeof Object.values(items)[0]];
  return { [`${kind}${type}Vector`]: { version: 512, device: KEEPER, name, group: 'Main', label: name, perm: 'rw', ...(type === 'Switch' && { rule: 'AnyOfMany' }), state, items: Object.entries(items).map(([name, value]) => ({ name, label: name, value })) } };
};
const whole = (x, least, most) => typeof x === 'number' && x >= least && x <= most;
const NEW = { lowest: 15, before: 2, marks: [], speeds: [132, 33, 3], top: null, arrows: null, alignment: 'ONE', devices: {}, alerts: [] };

export class Keeper {
  mirror = new Mirror();
  live = false;       // our own mirror is whole, and of now
  #kept;              // what stays: as NEW, and what of it he has chosen
  #broken;            // what was kept is there and cannot be read: nobody knows the marks
  #unsaved = false;
  #save; #date; #lease;
  #watch = new Watch();
  #commander = null;  // the name of a phone, or the client itself when it has none
  #clients = new Set();
  #let = null;        // what may go on by itself: { stops, target }
  #stars = null;      // it may follow the stars: how many STOPs there were when somebody wanted that
  #pace = null;       // the speed of the arrows, as it was ordered
  #place = null;      // the last position with the side of the pier that belongs to it: { ra, dec, east }
  #home = null;       // on the pole, where the mount does not say it: how many degrees its right ascension is from home, or null when nobody knows
  #rested = 0;        // when we last worked that out
  #given = new Set(); // the settings that the mount has got back since it was connected
  #asked = new Set(); // what was loaded since INDIGO has started
  #stopped = '';
  #counted = null;    // the last STOP that we have looked at
  #told = new Map();  // of ourselves, to every phone
  #fell;              // we were not there, or did nothing: { from, stops, clean }, since when, how many STOPs there were then, and whether we were told to end
  #left;              // what the end of INDIGO has left behind: { from, clean, stands }, see main.js
  #open = null;       // that alert, while nobody knows what was stopped
  #lost = null;       // INDIGO went away: { from, did }, when, and what went on
  #seen = null;       // when the mount last said something, which it does each second

  // `kept`: what save() was given last, or { broken }. `lease`: for how many seconds what follows the stars may go on without us.
  // `fell` and `left`: see #fell and #left; left() is asked each time that INDIGO is there again.
  constructor({ broken = false, ...kept } = {}, save, { date = () => new Date(), lease = () => MOVES, fell = null, left = () => null } = {}) {
    this.#kept = { ...NEW, ...kept };
    this.#broken = broken;
    this.#save = () => { this.#unsaved = !save(this.#kept); };
    this.#date = date;
    this.#lease = lease;
    this.#fell = fell;
    this.#left = left;
    if (!broken) this.#save();  // what was taken over from elsewhere stays from now on, and a disk that takes nothing is known at once
    this.#news();
  }

  // In one word, for the scripts of the machine: the clock may be set only while there is no mount, and it goes off when the mount stands still.
  get stands() {
    const now = this.live ? mount(this.mirror) : null;
    return !now ? 'unknown' : !now.connected ? 'none' : now.moving || now.tracking && !now.parked ? 'moves' : 'stands';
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
    this.#news();
    return [...[...this.#told].map(([name, [items, state]]) => said('def', name, items, state)), said('def', 'COMMAND', this.command(client)), said('def', 'REFUSED', { NO: '', ORDER: '' }, 'Idle'), said('def', 'MAY', { TARGET: '', NO: '', FIRST: '' }, 'Idle')];
  }

  // What every phone sees of us: only what has changed.
  #news() {
    const { lowest, before, marks, speeds, alerts } = this.#kept, now = this.live ? mount(this.mirror) : {}, axes = this.#axes();
    const until = now.tracking && !now.moving && !now.parked && now.at && site(this.mirror) && !this.#broken ? this.#watch.until({ at: now.at, axes }, this.#limits()) : null;
    const settings = this.#broken ? 'broken' : this.#unsaved ? 'unsaved' : '', [guide, centering, find] = speeds;
    const facts = [
      ['LIMITS', { LOWEST: lowest, BEFORE: before }], ['MARKS', { LIST: JSON.stringify(marks) }], ['SPEEDS', { GUIDE: guide, CENTERING: centering, FIND: find }],
      ['SETTINGS', { NO: settings }, settings ? 'Alert' : 'Ok'], ['STOPPED', { NO: this.#stopped }, this.#stopped ? 'Alert' : 'Idle'], ['ALERTS', { LIST: JSON.stringify(alerts) }, alerts.length ? 'Alert' : 'Idle'],
      ['AXES', { AT: axes ? JSON.stringify({ ra: axes.ra === null ? null : +axes.ra.toFixed(1), dec: +axes.dec.toFixed(1) }) : '' }],
      ['UNTIL', { WHEN: until ? new Date(Math.floor(until.when / 60000) * 60000).toISOString() : '', WHY: until?.why || '' }],
      ['HAND', Object.fromEntries(Object.keys(WAYS).map(way => [way, PACES.map(pace => this.#by_hand([way], pace)?.why || '').join()]))],
    ];
    return facts.filter(([name, items, state = 'Ok']) => {
      const now = JSON.stringify([items, state]), same = JSON.stringify(this.#told.get(name)) === now;
      if (!same) this.#told.set(name, JSON.parse(now));
      return !same;
    }).map(([name, items, state]) => said('set', name, items, state));
  }

  // An order of a phone. Answers { up: orders for INDIGO, back: news for this phone, all: news for every phone, commands: who commands has changed,
  // book: what the book of the night must hear }.
  order(client, message) {
    const answer = this.#order(client, message), all = this.#news();
    return all.length ? { ...answer, all } : answer;
  }

  #order(client, message) {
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
    // Whoever only looks may ask, and read.
    if (name === 'ASK') return { back: [said('set', 'MAY', this.#may(items))] };
    if (name === 'READ') return this.#read(items.ID), {};

    const { MINE, OTHER } = this.command(client);
    if (OTHER) return no({ why: 'other' });
    if (name === 'BRAKE' && items.STOPS >= 0) client.knows = items.STOPS;
    // He gave it before he knew of the last STOP, or before somebody else did.
    if (client.knows !== undefined && this.live && client.knows !== this.stops) return no({ why: 'stopped' });
    const answer = this.#let_go(client, device, name, items, on, up);
    if (answer.why) return no(answer);
    if (!MINE) Object.assign(answer, this.#commands(client));
    // Only an order for the mount that goes on ends the last STOP for the brake: after a STOP the page also puts the pictures in order, and
    // the mount may still be about to begin. For a program that says nothing of STOPs we say what we know.
    if (answer.up?.length && device === MOUNT) answer.up.unshift(order(BRAKE, 'KNOWS', { STOPS: client.knows ?? this.stops ?? -1 }));
    return answer;
  }

  #no(client, { up, ...no }, what) {
    client.target = null;
    return { up, back: [said('set', 'REFUSED', { NO: JSON.stringify(no), ORDER: what }, 'Alert')] };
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

  get stops() { return this.mirror.value('STOPS', 'COUNT', BRAKE); }

  // ---- what is allowed

  // The side of the pier is told right before the position, so the two are taken together when the position comes: at any other moment they may
  // be of two readings, and near the pole that is a place 180 degrees away.
  #reads() {
    const { RA: ra, DEC: dec } = this.mirror.items('MOUNT_EQUATORIAL_COORDINATES'), { EAST: east, WEST: west } = this.mirror.items('MOUNT_SIDE_OF_PIER');
    this.#place = ra && dec && (east?.value || west?.value) ? { ra: ra.value, dec: dec.value, east: east.value } : null;
  }

  // How far they are from home now: while it follows a star no position comes, but the axis turns.
  #axes() {
    const here = site(this.mirror);
    return this.live && this.#place && here ? axes(this.#place, this.#place.east, sidereal(here.lon, this.#date())) : null;
  }

  // What nobody can read on the pole we know from what has happened there: it is home after a parking, and when it is told so; a mount that follows the stars
  // turns; after any other movement nobody knows, until it says a place beside the pole.
  #rests(told) {
    const now = mount(this.mirror), date = +this.#date();
    if (now.moving) this.#home = null;
    else if (now.parked || told) this.#home = 0;
    else if (this.#home !== null && now.tracking) this.#home += STARS * (date - this.#rested) / 1000;
    this.#rested = date;
  }

  // Where a way begins: the axes; and the place, or null on the pole when nobody knows how far the axis has turned.
  #start() {
    const at = this.#axes();
    return { ...at, ra: at.ra ?? this.#home };
  }
  #from(now) {
    const { site, date } = this.#limits(), lst = sidereal(site.lon, date), east = now.side === 'EAST';
    if (axes(now.at, east, lst).ra !== null) return now.at;
    return this.#home === null ? null : { ra: (lst - this.#home / 15 + (east ? -6 : 6) + 48) % 24, dec: now.at.dec };
  }

  #limits() {
    const { lowest, marks, before } = this.#kept;
    return { site: site(this.mirror), date: this.#date(), lowest, marks, before };
  }

  // Why nothing at all may move it now, or null: the brake must be there to stop it, and the marks must be known.
  #bars(now) {
    return this.#broken ? { why: 'settings' } : !this.live || !this.mirror.state('WATCH', BRAKE) ? { why: 'blind' } : !now.connected ? { why: 'mount' } : null;
  }

  // Why it may not begin to go somewhere by itself, or to follow the stars, from where it is.
  #stays(now) {
    return this.#bars(now) || (now.moving ? { why: 'moves' } : now.parked ? { why: 'parked' } : !now.known ? { why: 'lost' } : !site(this.mirror) ? { why: 'site' }
      : this.#kept.marks.length && !this.#axes() ? { why: 'side' } : null);
  }
  #busy() { return this.mirror.works(GUIDER) || this.mirror.works(IMAGER) ? { why: 'busy' } : null; }

  // Why it may not go there, the end or the way, or null. No target: home, where the mount is parked. It does not say where that is.
  #way(now, target) {
    const { site, date, lowest, marks, before } = this.#limits();
    if (!target) return marks.length && crosses(this.#start(), { ra: 0, dec: 0 }, marks, before) || null;
    const from = this.#from(now);
    if (!from) return refusal(target, site, date, lowest) || { why: 'pole' };
    return way(from, target, now.side, site, date, lowest) || marks.length && crosses(this.#start(), goal(target, sidereal(site.lon, date)), marks, before) || null;
  }

  // By hand, all the ways that it turns. A mount that is lost goes anywhere: there is a finger on it, and no other way out of there.
  #by_hand(ways, pace, now = mount(this.mirror, this.live)) {
    const process = this.mirror.state('AGENT_START_PROCESS') === 'Busy';
    const no = this.#bars(now) || (now.parked || now.parking ? { why: 'parked' } : process ? { why: 'moves' } : this.#busy());
    if (no || !now.known) return no;
    if (!site(this.mirror)) return { why: 'site' };
    if (this.#kept.marks.length && !this.#axes()) return { why: 'side' };
    return this.#turns(now, ways, pace);
  }

  // Whether it can still stand in time when it turns that way at that speed: asked before the arrow begins, and at each position while it is held.
  #turns(now, ways, pace) {
    const [west, north] = ways.map(way => WAYS[way]).reduce(([w, n], [x, y]) => [w + x, n + y], [0, 0]);
    return this.#watch.by_hand({ at: now.at, axes: this.#axes() }, [west, this.#turned() ? -north : north], this.#fast(pace) * (SILENCE + STANDS), this.#limits());
  }

  // A StarGO turns its motor always the same way for the same arrow, so with the tube in the east of the pier its north goes south.
  #turned() { return Boolean(this.mirror.value(ARROWS, 'MOTOR') && this.mirror.value('MOUNT_SIDE_OF_PIER', 'EAST')); }

  #chosen() { return this.#pace || PACES.find(p => this.mirror.value('MOUNT_SLEW_RATE', p)) || 'MAX'; }

  // Of a mount that lets us choose them: the first two speeds are parts of one, the third of another one.
  #times(n) { return this.mirror.items(TUNED)[n < 2 ? 'CENTERING' : 'FIND']?.max / this.#kept.speeds[n]; }
  #fast(pace) { return (pace !== 'MAX' && this.#times(PACES.indexOf(pace)) || TOPS[this.mirror.value(TOP, 'TOP')] || FASTEST) * STARS; }

  // What he has chosen and the mount does not have: it forgets it when it is switched off, and a goto uses the greatest speed.
  #forgot() {
    const { top, arrows, alignment } = this.#kept, has = (name, item) => this.mirror.value(name, item);
    return [
      top && has(TOP, 'TOP') !== undefined && has(TOP, 'TOP') !== top && [TOP, { TOP: top }],
      arrows && has(ARROWS, arrows) === false && [ARROWS, { [arrows]: true }],
      // In another way to align the mount takes its place for another one: not while it follows a star.
      has(ALIGNMENT, alignment) === false && !has('MOUNT_TRACKING', 'ON') && [ALIGNMENT, { [alignment]: true }],
      has(TUNED, 'FIND') === 0 && [TUNED, { CENTERING: this.#times(1), FIND: this.#times(2) }],  // 0: nobody has told it since it was connected
    ].filter(Boolean);
  }
  // What of it a movement waits for. A mount that was told how to align, and has answered that it goes on in its own way, may go all the same.
  #waits() { return this.#forgot().filter(([name]) => name !== ALIGNMENT || this.mirror.state(name) === 'Busy'); }
  #gives(all) { return all.filter(([name]) => this.mirror.state(name) !== 'Busy').map(([name, items]) => (this.#given.add(name), order(MOUNT, name, items))); }

  // The order of the one who commands: what goes to INDIGO, or { why }.
  #let_go(client, device, name, items, on, up) {
    if (device === KEEPER) return this.#sets(name, items);
    if (device === MOUNT && this.#broken) return { why: 'settings' };
    const now = mount(this.mirror, this.live), [what] = on, stops = client.knows ?? this.stops ?? -1;
    if (name === 'FILTER_MOUNT_LIST' && (now.moving || now.tracking && !now.parked)) return { why: 'moves' };  // nobody could stop it any more
    if (items.NONE && CHOICES[device]?.includes(name)) this.#remember(device, name, []);
    if (device !== MOUNT) return { up: [up] };
    const lease = seconds => order(BRAKE, 'WATCH', { SECONDS: seconds, STOPS: stops });
    switch (name) {
      // A target alone waits for what must be done with it. INDIGO takes one also while it drops the order for it.
      case 'AGENT_MOUNT_EQUATORIAL_COORDINATES': client.target = { ra: items.RA, dec: items.DEC }; return {};
      case TOP: case ARROWS:
        Object.assign(this.#kept, name === TOP ? { top: items.TOP } : { arrows: what });
        this.#save();
        this.#given.delete(name);  // it gets it as soon as it stands still, also when it does not take this order
        return now.moving ? {} : { up: [up] };
      case ALIGNMENT:
        if (now.moving || now.tracking) return { why: now.moving ? 'moves' : 'follows' };
        this.#kept.alignment = what;
        this.#save();
        this.#given.add(name);  // what the mount makes of it is its answer: nobody tells it again until it is connected anew
        return { up: [up] };
      // The speed that the guiding uses stays as it is: the first one of ours is the second one of the mount, made slower.
      case 'MOUNT_SLEW_RATE':
        this.#pace = what;
        return { up: this.#times(0) ? [order(MOUNT, TUNED, { CENTERING: this.#times(what === 'GUIDE' ? 0 : 1), FIND: this.#times(2) }), order(MOUNT, name, { [what === 'GUIDE' ? 'CENTERING' : what]: true })] : [up] };
      case 'MOUNT_PARK': this.#stars = null; return this.#bars(now) || { up: [up] };
      case 'MOUNT_HOME_SET': return this.#bars(now) || (now.moving ? { why: 'moves' } : { up: [up] });
      case 'MOUNT_MOTION_RA': case 'MOUNT_MOTION_DEC': case 'MOUNT_TRACKING': case 'AGENT_START_PROCESS': break;
      default: return { up: [up] };
    }

    const { target } = client;
    if (name === 'AGENT_START_PROCESS') client.target = null;
    if (what === 'SYNC') {
      const no = this.#bars(now) || (now.moving ? { why: 'moves' } : refusal(target, site(this.mirror), this.#date(), 0));
      return no || { up: [order(MOUNT, 'AGENT_MOUNT_EQUATORIAL_COORDINATES', { RA: target.ra, DEC: target.dec }), up] };
    }
    const goes = () => { this.#stopped = ''; return { up: [up] }; };
    const forgot = this.#bars(now) ? [] : this.#waits(), late = forgot.length && !now.moving ? { why: 'settling', up: this.#gives(forgot) } : null;
    if (name.startsWith('MOUNT_MOTION_')) {
      const other = name.endsWith('RA') ? 'MOUNT_MOTION_DEC' : 'MOUNT_MOTION_RA', turns = this.mirror.items(other);
      const no = this.#by_hand([what, ...Object.keys(turns).filter(way => turns[way].value)], this.#chosen(), now) || late;
      return no || { up: [lease(MOVES), ...goes().up] };
    }
    if (name === 'MOUNT_TRACKING') {
      const no = this.#stays(now) || this.#watch.look({ at: now.at, axes: this.#axes(), tracking: true }, this.#limits());
      if (no) return no;
      this.#stars = this.stops;
      return { up: [lease(this.#lease()), ...goes().up] };
    }
    const no = this.#stays(now) || this.#busy() || (what === 'SLEW' && !target ? { why: 'target' } : this.#way(now, what === 'SLEW' ? target : null)) || late;
    if (no) return no;
    this.#let = { stops: this.stops, target };
    goes();
    if (what === 'PARK') return { up: [lease(MOVES), up] };
    // A StarGO follows the stars after a goto only when it did before it, and a STOP has ended that.
    this.#stars = this.stops;
    return { up: [lease(MOVES), order(MOUNT, 'MOUNT_TRACKING', { ON: true }), order(MOUNT, 'AGENT_MOUNT_EQUATORIAL_COORDINATES', { RA: target.ra, DEC: target.dec }), up] };
  }

  // What he chooses here, and not on the mount.
  #sets(name, items) {
    const kept = this.#kept;
    if (name === 'SETTINGS') {
      if (!this.#broken) return {};
      this.#broken = false;
    } else if (this.#broken) return { why: 'settings' };
    else if (name === 'LIMITS') {
      if (!('LOWEST' in items ? whole(items.LOWEST, 0, 90) : whole(items.BEFORE, 1, 10))) return { why: 'unknown' };
      Object.assign(kept, 'LOWEST' in items ? { lowest: items.LOWEST } : { before: items.BEFORE });
    } else if (name === 'SPEEDS') {
      const speeds = PACES.slice(0, 3).map(pace => items[pace]);
      if (!speeds.every(part => Number.isInteger(part) && whole(part, 1, 999))) return { why: 'unknown' };
      Object.assign(kept, { speeds });
    } else if (name === 'MARK') {
      const now = mount(this.mirror, this.live), at = this.#axes(), no = this.#bars(now) || (now.moving ? { why: 'moves' } : !now.known ? { why: 'lost' } : !at ? { why: 'side' } : !at.ra ? { why: 'pole' } : null);
      if (no) return no;
      kept.marks = [...kept.marks, { ra: at.ra, dec: at.dec }];
    } else kept.marks = kept.marks.filter(m => m.ra !== items.RA || m.dec !== items.DEC);
    this.#save();
    return {};
  }

  // May it go there? The judgement is the one of the order.
  #may({ TARGET, PLACES }) {
    const read = text => { try { return JSON.parse(text); } catch { return null; } }, place = p => ({ ra: p?.[0], dec: p?.[1] });
    const now = mount(this.mirror, this.live), target = TARGET === 'PARK' ? null : place(read(TARGET)), { site: here, date, lowest, marks, before } = this.#limits();
    const no = target && refusal(target, here, date, lowest) || this.#stays(now) || this.#way(now, target);
    let first = -1;
    if (no?.way) {
      const lst = sidereal(here.lon, date), free = (from, to) => !marks.length || !crosses(from, to, marks, before), end = goal(target, lst);
      const places = (read(PLACES) || []).map(place).filter(p => !refusal(p, here, date, lowest) && free(this.#start(), goal(p, lst)) && free(goal(p, lst), end));
      const found = via(this.#from(now), target, now.side, places, here, date, lowest);
      first = found ? (read(PLACES)).findIndex(p => p[0] === found.ra && p[1] === found.dec) : -1;
    }
    return { TARGET: String(TARGET), NO: no ? JSON.stringify(no) : '', FIRST: String(first) };
  }

  // ---- INDIGO

  opened() { this.mirror = new Mirror(); this.live = false; this.#counted = null; this.#place = this.#home = null; this.#seen = null; this.#asked.clear(); this.#given.clear(); }

  // It is gone, or the line to it. What goes on is stopped by others: the brake, when it is still there; the end of INDIGO, when it is not.
  closed() {
    if (this.live && !this.#fell) this.#lost = { from: +(this.#seen || this.#date()), did: this.#does() };
    this.live = false;
    this.#let = this.#stars = null;
    return { all: this.#news() };
  }

  #does() {
    const { moving, parking, byHand, tracking, parked } = mount(this.mirror);
    return [moving && (parking ? 'park' : byHand ? 'hand' : 'go'), tracking && !moving && !parked && 'follow', this.mirror.works(GUIDER) && 'guide', this.mirror.works(IMAGER) && 'pictures'].filter(Boolean).join(' ');
  }

  // What INDIGO says to us. Answers as order() does; `up` goes out on our own line.
  heard(message) {
    this.mirror.apply(message);
    const [, body] = Object.entries(message)[0], { device, name } = body || {};
    if (device === MOUNT && (name === 'MOUNT_EQUATORIAL_COORDINATES' || !name)) this.#reads();
    const begins = device === 'Server' && !this.live;  // asked for after all the rest
    this.live ||= begins;
    if (!this.live) return CHOICES[device]?.includes(name) ? { up: this.#load(device, name) } : {};
    if (begins || device === MOUNT) this.#rests(name === 'MOUNT_HOME_SET' && 'setSwitchVector' in message && body.state === 'Ok');
    const answers = [];
    if (begins) answers.push(this.#begins());
    else if (device === BRAKE && name === 'STOP') answers.push(this.#braked());
    if (CHOICES[device]?.includes(name)) answers.push({ up: this.#load(device, name) });
    // INDIGO says a place only when it has changed: of a mount that follows a star, and of one that turns on the pole, it tells at each look only
    // the sidereal time.
    const looks = begins || device === MOUNT && ['MOUNT_EQUATORIAL_COORDINATES', 'MOUNT_LST_TIME'].includes(name);
    if (looks) answers.push(this.#look(name !== 'MOUNT_LST_TIME'));
    const all = looks || [MOUNT, GUIDER, IMAGER, BRAKE].includes(device) && /^(def|delete)|START_PROCESS|FILTER|STOP|WATCH|PARK|TRACKING|ARROWS|SPEED|SIDE|COORDINATES/.test(`${Object.keys(message)[0]} ${name}`) ? this.#news() : [];
    const list = key => answers.flatMap(a => a[key] || []);
    return { ...(list('up').length && { up: list('up') }), ...(list('book').length && { book: list('book') }), ...(all.length && { all }) };
  }

  // We see INDIGO, for the first time or again. What follows the stars now is what somebody wanted: a mount that does so by itself was told
  // to stand by the brake.
  #begins() {
    const now = mount(this.mirror), left = this.#left(), lost = this.#lost, did = lost?.did || '', book = [];
    this.#lost = null;
    if (now.tracking && !now.parked) this.#stars = this.stops;
    // INDIGO that somebody ended while nothing went on is no news.
    if ((left || lost) && (did || !left?.clean)) book.push(this.#alert({ who: 'indigo', from: lost?.from ?? left.from, stopped: did, stands: left?.stands }));
    if (this.#fell) this.#open = { who: 'keeper', ...this.#fell };
    this.#fell = null;
    return { book: [...book, ...this.#braked(true).book || []] };
  }

  // We did nothing for a while. Whoever calls this begins anew with INDIGO: what still waits on the line is from before.
  slept(from) { this.#fell ||= { from: +from, stops: this.stops }; }

  // The alert of our own fall is whole when we know what the brake has stopped, or that it has stopped nothing.
  #settles(stopped) {
    const { who, from, clean } = this.#open || {};
    this.#open = null;
    return who && (stopped || !clean) ? [this.#alert({ who, from, stopped })] : [];
  }

  // One for each of the two, until somebody has read it: when it falls again before that, it is the same one with more in it.
  #alert(alert) {
    const { alerts } = this.#kept, to = +this.#date(), one = { times: 1, ...alert, from: +alert.from, to }, old = alerts.find(a => a.who === one.who);
    const both = old && { ...one, from: old.from, times: old.times + 1, stopped: [...new Set(`${old.stopped} ${one.stopped}`.split(' ').filter(Boolean))].join(' ') };
    this.#kept.alerts = [...alerts.filter(a => a !== old), { ...(both || one), id: String(to) }];
    this.#save();
    return one;
  }
  #read(id) {
    this.#kept.alerts = this.#kept.alerts.filter(a => a.id !== id);
    this.#save();
  }

  // What the brake has done by itself, while we were not here or a moment before us. The same STOP may be told twice.
  #braked(before) {
    const stops = this.stops, why = this.mirror.value('STOP', 'WHY', BRAKE), what = this.mirror.value('STOP', 'WHAT', BRAKE) || '';
    const { connected, moving, tracking, parked } = mount(this.mirror), stands = connected && !moving && !tracking && !parked;
    if (this.#counted === stops) return {};
    this.#counted = stops;
    if (why !== 'unwatched') return before && this.#open && this.#open.stops !== stops ? { book: this.#settles(what) } : {};  // after it somebody has pressed STOP too
    if (!this.#stopped && (stands || !before)) this.#stopped = JSON.stringify({ why, what: what.split(' ')[0] });
    return { book: before && this.#open?.stops === stops ? [] : this.#settles(what) };
  }

  // `place`: a position has come, and not only the time.
  #look(place) {
    const now = mount(this.mirror), limits = this.#limits(), axes = this.#axes(), stops = this.stops, STOPS = stops ?? -1;
    const goes = this.mirror.state('AGENT_START_PROCESS') === 'Busy', ways = now.byHand ? ['MOUNT_MOTION_RA', 'MOUNT_MOTION_DEC'].flatMap(name => Object.entries(this.mirror.items(name)).filter(([, { value }]) => value).map(([way]) => way)) : [], hand = ways.length > 0;
    this.#seen = now.connected ? limits.date : null;
    if (!now.connected) { this.#stars = null; this.#given.clear(); }
    if (this.#let && (this.#let.stops !== stops || !goes && this.#let.began)) this.#let = null;
    if (this.#stars !== stops) this.#stars = null;
    const syncs = goes && this.mirror.value('AGENT_START_PROCESS', 'SYNC'), works = now.moving || now.tracking && !now.parked;
    if (syncs || !now.at) this.#watch.forget();
    const target = goes && this.#let?.target, judged = now.at && !syncs && limits.site && !this.#broken && !(limits.marks.length && !axes) && (place || !now.moving);
    const no = judged ? this.#watch.look({ at: now.at, axes, moving: now.moving, tracking: works && now.tracking, goal: target ? { at: target, axes: goal(target, sidereal(limits.site.lon, limits.date)) } : null }, limits) || hand && this.#turns(now, ways, this.#chosen()) : null;
    if (no) {
      this.#let = this.#stars = null;
      const what = goes ? this.mirror.value('AGENT_START_PROCESS', 'PARK') ? 'park' : 'go' : now.moving ? 'hand' : 'follow';
      this.#stopped ||= JSON.stringify({ ...no, what });  // the first reason is the true one
      return { up: [order(BRAKE, 'STOP', { ID: '', WHY: no.why })], book: this.#settles(this.#does()) };
    }
    if (!works) return { up: now.connected ? this.#gives(this.#forgot().filter(([name]) => !this.#given.has(name))) : [], book: this.#settles('') };
    // How long it may go on. What nobody could judge, or nobody of us has let go, the brake stops: we say nothing to it.
    // A finger watches the mount that is lost (see #by_hand), and the one that turns on the pole, where no other position comes.
    const blindly = hand && !this.#broken && (!now.known ? this.mirror.state('MOUNT_EQUATORIAL_COORDINATES') !== 'Alert' : axes?.ra === null);
    if (judged && goes && this.#let) this.#let.began = true;
    const seconds = blindly || judged && (hand || goes && this.#let) ? MOVES : judged && !now.moving && this.#stars !== null ? this.#lease() : 0;
    return seconds ? { up: [order(BRAKE, 'WATCH', { SECONDS: seconds, STOPS })], book: this.#settles('') } : {};
  }

  // ---- what he has chosen

  // What is loaded, whoever has chosen it. A device that is gone stays in here, unless he has taken it out himself.
  #remember(agent, list, names) {
    const key = `${agent}.${list}`, { devices } = this.#kept;
    if (String(devices[key] || []) === String(names)) return;
    devices[key] = names;
    this.#save();
  }

  // Once each time that INDIGO starts, as soon as the device is there. The one that has loaded may be taken out again by him.
  #load(agent, list) {
    const key = `${agent}.${list}`, there = this.mirror.items(list, agent), loaded = Object.keys(there).filter(name => name !== 'NONE' && there[name].value);
    if (loaded.length && this.mirror.state(list, agent) === 'Ok') this.#remember(agent, list, loaded);
    const want = (this.#kept.devices[key] || []).filter(name => there[name] && !this.#asked.has(`${key}.${name}`));
    want.forEach(name => this.#asked.add(`${key}.${name}`));
    const missing = want.filter(name => !loaded.includes(name));
    return missing.length ? [order(agent, list, Object.fromEntries(missing.map(name => [name, true])))] : [];
  }
}
