// The keeper without a network: which orders pass, in which order, for whom, and what it says.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { Keeper, passes } from '../keeper/keeper.js';
import { BRAKE, GUIDER, IMAGER, MOUNT, order } from '../app/indigo.js';
import { sidereal } from '../app/guard.js';

const night = new Date('2026-12-28T00:00:00Z'), LOW = { ra: 5.588, dec: -40 }, GOOD = { ra: 5.588, dec: 20 }, ALSO = { ra: 6.5, dec: 30 };

// What INDIGO tells, as short as possible.
const say = (kind, device, name, items, state = 'Ok') => ({ [`${kind}Vector`]: { device, name, state, items: Object.entries(items).map(([name, value]) => ({ name, value })) } });
const place = ({ ra, dec }, state = 'Ok') => say('setNumber', MOUNT, 'MOUNT_EQUATORIAL_COORDINATES', { RA: ra, DEC: dec }, state);

function telescope({ at = GOOD, side = 'EAST', remembered = {}, more = [], ...how } = {}) {
  const saved = [], clock = { date: night }, keeper = new Keeper(remembered, now => saved.push(JSON.parse(JSON.stringify(now))), { date: () => clock.date, lease: () => 12, ...how });
  const told = [
    say('defSwitch', MOUNT, 'FILTER_MOUNT_LIST', { NONE: false, 'Mount X': true }), say('defNumber', MOUNT, 'GEOGRAPHIC_COORDINATES', { LATITUDE: 45, LONGITUDE: 10, ELEVATION: 0 }),
    say('defSwitch', MOUNT, 'MOUNT_SIDE_OF_PIER', { EAST: side === 'EAST', WEST: side === 'WEST' }), say('defNumber', MOUNT, 'MOUNT_EQUATORIAL_COORDINATES', { RA: at.ra, DEC: at.dec }), say('defSwitch', MOUNT, 'MOUNT_TRACKING', { ON: false, OFF: true }), say('defSwitch', MOUNT, 'MOUNT_PARK', { PARKED: false, UNPARKED: true }),
    say('defSwitch', MOUNT, 'AGENT_START_PROCESS', { SLEW: false, SYNC: false, PARK: false }), say('defSwitch', GUIDER, 'FILTER_CCD_LIST', { NONE: true, 'QHY PoleMaster': false }),
    say('defNumber', BRAKE, 'STOPS', { COUNT: 7 }), say('defNumber', BRAKE, 'WATCH', { SECONDS: 0, STOPS: -1 }), say('defText', BRAKE, 'STOP', { ID: '', WHY: '', WHAT: '' })];
  // INDIGO is there: what the keeper answers to it
  const begin = (...more) => { keeper.opened(); [...told, ...more].forEach(m => keeper.heard(m)); return keeper.heard(say('defNumber', 'Server', 'INFO', {})); };
  begin(...more);
  return { keeper, saved, clock, begin, busy: () => keeper.heard(say('setSwitch', MOUNT, 'AGENT_START_PROCESS', { SLEW: true }, 'Busy')) };
}
const phone = (keeper, id) => { const c = keeper.joined(); if (id) keeper.order(c, JSON.parse(order('Keeper', 'PHONE', { ID: id }))); return c; };
const give = (keeper, client, ...orders) => {
  const all = { up: [], back: [], all: [] };
  for (const o of orders) { const r = keeper.order(client, JSON.parse(o)); for (const k in all) all[k].push(...r[k] || []); }
  return all;
};
// What went to INDIGO, short: "Mount Agent.AGENT_START_PROCESS.SLEW"
const names = (up = []) => up.map(o => { const [body] = Object.values(JSON.parse(o)); return `${body.device}.${body.name}.${body.items?.map(i => i.name)}`; });
const refused = ({ back }) => { const r = back.map(m => Object.values(m)[0]).find(b => b.name === 'REFUSED'); return r && JSON.parse(r.items.find(i => i.name === 'NO').value); };
// What the keeper says of itself: the last word of each of its properties, as items.
const facts = (keeper, name) => { const v = keeper.state(keeper.joined()).map(m => Object.values(m)[0]).find(b => b.name === name); return Object.fromEntries(v.items.map(i => [i.name, i.value])); };
const seconds = up => up?.map(o => Object.values(JSON.parse(o))[0]).find(b => b.name === 'WATCH')?.items[0].value;
const go = ({ ra, dec }) => [order(MOUNT, 'AGENT_MOUNT_EQUATORIAL_COORDINATES', { RA: ra, DEC: dec }), order(MOUNT, 'AGENT_START_PROCESS', { SLEW: true })];
const STOP = order(BRAKE, 'STOP', { ID: 'x1' }), knows = n => order(BRAKE, 'KNOWS', { STOPS: n });

test('a goto goes on with its target, after the lease of the brake', () => {
  const { keeper } = telescope(), a = phone(keeper, 'a'), [target, slew] = go(ALSO);
  assert.deepEqual(give(keeper, a, knows(7), target).up, [], 'a target alone waits, and for the brake the last STOP goes on');
  const { up } = give(keeper, a, slew);
  assert.deepEqual(names(up), ['Brake.KNOWS.STOPS', 'Brake.WATCH.SECONDS,STOPS', 'Mount Agent.MOUNT_TRACKING.ON', 'Mount Agent.AGENT_MOUNT_EQUATORIAL_COORDINATES.RA,DEC', 'Mount Agent.AGENT_START_PROCESS.SLEW']);
  const { items } = JSON.parse(up[3]).newNumberVector;
  assert.deepEqual(items.map(i => i.value), [ALSO.ra, ALSO.dec]);
});

test('a goto that is too low, or to the Sun, does not go', () => {
  const { keeper, clock } = telescope(), a = phone(keeper, 'a');
  let answer = give(keeper, a, ...go(LOW));
  assert.deepEqual([answer.up, refused(answer).why, refused(answer).lowest], [[], 'low', 15]);
  clock.date = new Date('2026-06-01T10:00:00Z');
  answer = give(keeper, a, ...go({ ra: 4.6, dec: 22 }));
  assert.deepEqual([answer.up, refused(answer).why], [[], 'sun']);
});

test('the target that was judged is the one that is given, and one goto at a time', () => {
  const { keeper, busy } = telescope(), a = phone(keeper, 'a');
  assert.equal(refused(give(keeper, a, go(ALSO)[1])).why, 'target', 'without a target');
  give(keeper, a, ...go(ALSO));
  busy();
  // INDIGO would take the target and drop the order: the mount would end there without anybody having said so.
  const answer = give(keeper, a, ...go(LOW));
  assert.deepEqual([answer.up, refused(answer).why], [[], 'moves']);
});

test('a mount that does not know where it looks goes nowhere by itself, but may be told', () => {
  const { keeper } = telescope({ side: null }), a = phone(keeper, 'a'), sync = [go(ALSO)[0], order(MOUNT, 'AGENT_START_PROCESS', { SYNC: true })];
  assert.equal(refused(give(keeper, a, ...go(ALSO))).why, 'lost');
  assert.equal(refused(give(keeper, a, order(MOUNT, 'AGENT_START_PROCESS', { PARK: true }))).why, 'lost');
  assert.deepEqual(names(give(keeper, a, ...sync).up), ['Brake.KNOWS.STOPS', 'Mount Agent.AGENT_MOUNT_EQUATORIAL_COORDINATES.RA,DEC', 'Mount Agent.AGENT_START_PROCESS.SYNC']);
});

test('without its own news from INDIGO it lets nothing go', () => {
  const { keeper } = telescope(), a = phone(keeper, 'a');
  keeper.closed();
  assert.equal(refused(give(keeper, a, ...go(ALSO))).why, 'blind');
  assert.deepEqual(give(keeper, a, STOP).up, [STOP]);
});

test('while it goes the brake is told after each position, and only for what was let go', () => {
  const { keeper, busy } = telescope(), a = phone(keeper, 'a');
  give(keeper, a, ...go(ALSO));
  busy();
  assert.equal(keeper.heard(say('setNumber', MOUNT, 'MOUNT_LST_TIME', { TIME: 1 })).up, undefined, 'the time is no place');
  assert.deepEqual(names(keeper.heard(place({ ra: 5.7, dec: 21 }, 'Busy')).up), ['Brake.WATCH.SECONDS,STOPS']);
  keeper.heard(say('setNumber', BRAKE, 'STOPS', { COUNT: 8 }));
  assert.equal(keeper.heard(place({ ra: 5.8, dec: 22 }, 'Busy')).up, undefined, 'after a STOP nobody holds it any more');
  // somebody has given an order past the keeper
  const other = telescope();
  other.busy();
  assert.equal(other.keeper.heard(place({ ra: 5.7, dec: 21 }, 'Busy')).up, undefined);
});

test('what comes too low is stopped, whoever moves it, and all are told why', () => {
  const { keeper } = telescope({ at: { ra: 5.588, dec: -16 } });
  // From 26 degrees up, 3 at a time: at 23 it may still stand above 15, at 20 no longer.
  assert.equal(keeper.heard(place({ ra: 5.588, dec: -19 }, 'Busy')).up, undefined);
  const { up, all } = keeper.heard(place({ ra: 5.588, dec: -22 }, 'Busy'));
  assert.deepEqual(names(up || []), ['Brake.STOP.ID,WHY']);
  const [stopped] = Object.values(all[0]);
  assert.equal(stopped.name, 'STOPPED');
  assert.equal(JSON.parse(stopped.items[0].value).why, 'low');
});

const stopped = ({ all }) => { const s = all?.map(m => Object.values(m)[0]).find(b => b.name === 'STOPPED'); return s && s.items[0].value && JSON.parse(s.items[0].value); };

test('it says what it stopped, until the hand leads away from there', () => {
  const { keeper } = telescope(), a = phone(keeper, 'a');
  keeper.heard(say('setSwitch', MOUNT, 'AGENT_START_PROCESS', { PARK: true }, 'Busy'));
  const { why, what, lowest } = stopped(keeper.heard(place(LOW, 'Busy')));
  assert.deepEqual([why, what, lowest], ['low', 'park', 15]);
  assert.equal(stopped(give(keeper, a, order(BRAKE, 'BRAKE', { SECONDS: 0.8, STOPS: 7 }))), undefined, 'a finger alone moves nothing');
  assert.equal(refused(give(keeper, a, order(MOUNT, 'MOUNT_MOTION_DEC', { NORTH: true }))).why, 'moves', 'it still works at it');
  keeper.heard(say('setSwitch', MOUNT, 'AGENT_START_PROCESS', { PARK: false }));
  const answer = give(keeper, a, order(MOUNT, 'MOUNT_MOTION_DEC', { NORTH: true }));
  assert.deepEqual([names(answer.up), stopped(answer)], [['Brake.KNOWS.STOPS', 'Brake.WATCH.SECONDS,STOPS', 'Mount Agent.MOUNT_MOTION_DEC.NORTH'], '']);
});

const brakes = (WHY, WHAT) => say('setText', BRAKE, 'STOP', { ID: '', WHY, WHAT }), counts = COUNT => say('setNumber', BRAKE, 'STOPS', { COUNT });

test('what the brake has stopped while nobody was here is said too, but not of a mount that is parked', () => {
  for (const [parked, why, said] of [[false, 'unwatched', { why: 'unwatched', what: 'go' }], [false, 'order', undefined], [true, 'unwatched', undefined]]) {
    const { keeper, begin } = telescope();
    assert.deepEqual(stopped(begin(say('defSwitch', MOUNT, 'MOUNT_PARK', { PARKED: parked, UNPARKED: !parked }), brakes(why, 'go')) || {}), said);
    keeper.closed();
  }
});

test('what the brake stops a moment before us is said too, once', () => {
  const { keeper, busy } = telescope(), a = phone(keeper, 'a'), unwatched = brakes('unwatched', 'follow pictures');
  keeper.heard(counts(8));
  assert.deepEqual(stopped(keeper.heard(unwatched)), { why: 'unwatched', what: 'follow' });
  assert.equal(stopped(give(keeper, a, knows(8), ...go(ALSO))), '');
  busy();
  assert.equal(stopped(keeper.heard(unwatched)), undefined, 'the late twin of another STOP says the last one again');
});

test('a mount that is told where it looks has not gone there', () => {
  const { keeper } = telescope({ at: { ra: 5.588, dec: 40 } });
  keeper.heard(say('setSwitch', MOUNT, 'AGENT_START_PROCESS', { SYNC: true }, 'Busy'));
  assert.equal(keeper.heard(place({ ra: 5.588, dec: 0 }, 'Busy')).up, undefined, 'one more step like this would be under the horizon');
  keeper.heard(say('setSwitch', MOUNT, 'AGENT_START_PROCESS', { SYNC: false }));
  assert.equal(keeper.heard(place({ ra: 5.588, dec: 0 })).up, undefined);
});

const tracks = ON => say('setSwitch', MOUNT, 'MOUNT_TRACKING', { ON, OFF: !ON }), TIME = say('setNumber', MOUNT, 'MOUNT_LST_TIME', { TIME: 1 });

test('what follows the stars is held a short time at each look, as long as somebody wants it', () => {
  const { keeper, clock } = telescope(), a = phone(keeper, 'a');
  keeper.heard(tracks(true));
  assert.equal(keeper.heard(TIME).up, undefined, 'a mount that begins by itself is left to the brake');
  const { up } = give(keeper, a, order(MOUNT, 'MOUNT_TRACKING', { ON: true }));
  assert.deepEqual([names(up), seconds(up)], [['Brake.KNOWS.STOPS', 'Brake.WATCH.SECONDS,STOPS', 'Mount Agent.MOUNT_TRACKING.ON'], 12]);
  assert.equal(seconds(keeper.heard(TIME).up), 12);
  // The clock jumps: the hour of the end is worked out again.
  const end = () => +new Date(facts(keeper, 'UNTIL').WHEN), first = end();
  assert.ok(first > +night + 3600000 && first < +night + 10 * 3600000);
  clock.date = new Date(+night - 3 * 3600000);
  assert.equal(seconds(keeper.heard(TIME).up), 12);
  assert.ok(Math.abs(end() - first) <= 60000);
  clock.date = new Date(+night + 9 * 3600000);
  assert.deepEqual(names(keeper.heard(TIME).up), ['Brake.STOP.ID,WHY'], 'by the new clock it is down');
  assert.equal(JSON.parse(facts(keeper, 'STOPPED').NO).what, 'follow');
  keeper.heard(counts(8));
  assert.equal(seconds(keeper.heard(TIME).up), undefined, 'after a STOP nobody holds it');
});

test('a keeper that is back holds what follows', () => {
  const { keeper, begin } = telescope();
  keeper.closed();
  assert.equal(seconds(begin(tracks(true)).up), 12);
});

test('an order from before a STOP does nothing', () => {
  const { keeper } = telescope(), a = phone(keeper, 'a');
  keeper.heard(say('setNumber', BRAKE, 'STOPS', { COUNT: 8 }));
  for (const orders of [go(ALSO), [order(MOUNT, 'MOUNT_TRACKING', { ON: true })], [order(IMAGER, 'AGENT_START_PROCESS', { EXPOSURE: true })]]) {
    const answer = give(keeper, a, knows(7), ...orders);
    assert.deepEqual([answer.up, refused(answer).why], [[], 'stopped']);
  }
  const tidies = order(IMAGER, 'AGENT_IMAGER_BREAKPOINT', { PRE_DELAY: false });
  assert.deepEqual(give(keeper, a, knows(8), tidies).up, [tidies], 'the page puts things in order after a STOP: a goto that begins late is still stopped');
  assert.equal(give(keeper, a, knows(8), ...go(ALSO)).up[0], knows(8));
  assert.equal(give(keeper, phone(keeper), order('Keeper', 'COMMAND', { TAKE: true }), ...go(ALSO)).up[1], knows(8), 'a program that says nothing of STOPs');
});

test('one commands, all may stop, another may take over', () => {
  const { keeper } = telescope(), a = phone(keeper, 'a'), b = phone(keeper, 'b'), hand = [order(BRAKE, 'BRAKE', { SECONDS: 0.8 }), order(MOUNT, 'MOUNT_MOTION_RA', { WEST: true })];
  assert.deepEqual(names(give(keeper, a, ...hand).up), ['Brake.BRAKE.SECONDS', 'Brake.KNOWS.STOPS', 'Brake.WATCH.SECONDS,STOPS', 'Mount Agent.MOUNT_MOTION_RA.WEST'], 'a finger that is still down is no order');
  for (const orders of [go(ALSO), hand, [order(MOUNT, 'MOUNT_TRACKING', { ON: true })], [order('Keeper', 'LIMITS', { LOWEST: 0 })]]) {
    const answer = give(keeper, b, ...orders);
    assert.deepEqual([answer.up, refused(answer).why], [[], 'other']);
  }
  const stops = [STOP, order(MOUNT, 'AGENT_ABORT_PROCESS', { ABORT: true }), order(MOUNT, 'MOUNT_TRACKING', { OFF: true }), order(IMAGER, 'AGENT_ABORT_PROCESS', { ABORT: true }), order(MOUNT, 'MOUNT_MOTION_RA', { WEST: false }), order(BRAKE, 'BRAKE', { SECONDS: 0 })];
  assert.deepEqual(give(keeper, b, ...stops).up, stops);
  const seen = c => keeper.command(c);
  assert.deepEqual([seen(a), seen(b)], [{ MINE: true, OTHER: false }, { MINE: false, OTHER: true }]);
  const { up } = give(keeper, b, order('Keeper', 'COMMAND', { TAKE: true }));
  assert.deepEqual(names(up), ['Brake.BRAKE.SECONDS'], 'what the finger of the first one moved stands still');
  assert.deepEqual([seen(a), seen(b)], [{ MINE: false, OTHER: true }, { MINE: true, OTHER: false }]);
  assert.equal(refused(give(keeper, a, ...hand)).why, 'other');
  assert.equal(give(keeper, b, ...go(ALSO)).up.length, 5);
});

test('a phone that sleeps keeps the command, a program without a name does not', () => {
  const { keeper } = telescope(), a = phone(keeper, 'a'), b = phone(keeper, 'b');
  give(keeper, a, order(MOUNT, 'MOUNT_TRACKING', { ON: true }));
  keeper.left(a);
  assert.deepEqual(keeper.command(b), { MINE: false, OTHER: true });
  assert.deepEqual(keeper.command(phone(keeper, 'a')), { MINE: true, OTHER: false }, 'it wakes up');
  give(keeper, b, order('Keeper', 'COMMAND', { TAKE: true }));
  const script = phone(keeper);
  give(keeper, script, order('Keeper', 'COMMAND', { TAKE: true }));
  assert.deepEqual(keeper.command(b), { MINE: false, OTHER: true });
  keeper.left(script);
  assert.deepEqual(keeper.command(b), { MINE: false, OTHER: false });
});

test('only what the app orders passes', () => {
  const { keeper } = telescope(), a = phone(keeper, 'a');
  for (const o of [order('Mount X', 'MOUNT_EQUATORIAL_COORDINATES', { RA: 1, DEC: 1 }), order(MOUNT, 'MOUNT_EQUATORIAL_COORDINATES', { RA: 1, DEC: 1 }), order(MOUNT, 'MOUNT_PARK', { PARKED: true }), order(MOUNT, 'AGENT_START_PROCESS', { HOME: true }),
    order(MOUNT, 'AGENT_START_PROCESS', { SYNC: true, SLEW: true }), order(MOUNT, 'AGENT_LIMITS', { HA_TRACKING: 1 }), order('Server', 'SHUTDOWN', { SHUTDOWN: true }), order(BRAKE, 'WATCH', { SECONDS: 5 }), order('Mount X', 'CONNECTION', { DISCONNECTED: true }), order('__proto__', 'x', { a: 1 })]) {
    const answer = give(keeper, a, o);
    assert.deepEqual([answer.up, refused(answer).why], [[], 'unknown'], o);
  }
  assert.equal(give(keeper, a, order('QHY PoleMaster', 'CONNECTION', { CONNECTED: true })).up.length, 1, 'a camera, for the page of the pole');
  assert.equal(give(keeper, a, order(GUIDER, 'CCD_GAIN', { GAIN: 20 })).up.length, 1, 'the gain of the guide camera, for its focus');
  assert.deepEqual(give(keeper, a, '{"enableBLOB":{"device":"x"}}', '{}', '[]', '3', 'null').up, []);
});

// The orders of the app, read out of its own files: `change('NAME', { ITEM: ...`, `tell('NAME', { ...`, `order(DEVICE, 'NAME', { ...`.
test('all that the app orders passes', () => {
  let found = 0;
  for (const file of readdirSync(new URL('../app/', import.meta.url)).filter(f => f.endsWith('.js'))) {
    const source = readFileSync(new URL('../app/' + file, import.meta.url), 'utf8');
    const names = Object.fromEntries([...source.matchAll(/\b([A-Z]+) = '([A-Z][A-Z_]{4,})'/g)].map(([, short, name]) => [short, name]));  // const LIGHT = 'MOUNT_X_...'
    const code = source.replace(/\b[A-Z]+(?=, \{)/g, short => names[short] ? `'${names[short]}'` : short);
    for (const [, name, items] of code.matchAll(/'([A-Z][A-Z_]{4,})', \{ ([^}]*)\}/g)) {
      const item = items.match(/^'?([A-Z][A-Z_]+)'?:/)?.[1];
      found++;
      assert.ok([MOUNT, GUIDER, IMAGER, BRAKE, 'Keeper', 'QHY PoleMaster'].some(device => passes(device, name, item ? [item] : [], ['QHY PoleMaster'])), `${file}: ${name} ${item || ''} is not on the list of keeper/keeper.js`);
    }
  }
  assert.ok(found > 30, `${found}`);
});

test('the lowest height is one for all, and stays', () => {
  const { keeper, saved } = telescope(), a = phone(keeper, 'a');
  const { all } = give(keeper, a, order('Keeper', 'LIMITS', { LOWEST: 30 }));
  assert.equal(Object.values(all.find(m => Object.values(m)[0].name === 'LIMITS'))[0].items[0].value, 30);
  assert.equal(saved.at(-1).lowest, 30);
  assert.equal(refused(give(keeper, a, order('Keeper', 'LIMITS', { LOWEST: -4 }))).why, 'unknown');
  assert.deepEqual(facts(telescope({ remembered: { lowest: 30 } }).keeper, 'LIMITS'), { LOWEST: 30, BEFORE: 2 });
});

test('after INDIGO has started again it loads what was chosen, each once', () => {
  const first = telescope(), a = phone(first.keeper, 'a');  // with Mount X, which is loaded already
  for (const m of [say('defSwitch', GUIDER, 'FILTER_CCD_LIST', { NONE: false, 'Camera Y': true }), say('defSwitch', IMAGER, 'FILTER_CCD_LIST', { NONE: false, 'Camera Z': true }), say('defSwitch', MOUNT, 'FILTER_RELATED_AGENT_LIST', { [GUIDER]: true, [IMAGER]: false }),
    say('setSwitch', IMAGER, 'FILTER_CCD_LIST', { NONE: true, 'Camera Z': false })]) first.keeper.heard(m);
  give(first.keeper, a, order(GUIDER, 'FILTER_CCD_LIST', { NONE: true }));  // he has taken it out; Camera Z has gone away by itself
  const { keeper } = telescope({ remembered: first.saved.at(-1) });
  keeper.closed();
  keeper.opened();
  const all = [say('defSwitch', MOUNT, 'FILTER_MOUNT_LIST', { NONE: true }), say('defSwitch', MOUNT, 'FILTER_MOUNT_LIST', { NONE: true, 'Mount X': false }), say('setSwitch', MOUNT, 'FILTER_MOUNT_LIST', { NONE: true }),
    say('defSwitch', GUIDER, 'FILTER_CCD_LIST', { NONE: true, 'Camera Y': false }), say('defSwitch', IMAGER, 'FILTER_CCD_LIST', { NONE: true, 'Camera Z': false }), say('defSwitch', MOUNT, 'FILTER_RELATED_AGENT_LIST', { [GUIDER]: false })];
  assert.deepEqual(all.map(m => names(keeper.heard(m).up)), [[], ['Mount Agent.FILTER_MOUNT_LIST.Mount X'], [], [], ['Imager Agent.FILTER_CCD_LIST.Camera Z'], ['Mount Agent.FILTER_RELATED_AGENT_LIST.Guider Agent']]);
});

const stargo = (centering, find) => [say('defNumber', MOUNT, 'MOUNT_X_STARGO_TOP_SPEED', { TOP: 9 }), say('defSwitch', MOUNT, 'MOUNT_X_STARGO_ARROWS', { MOTOR: true, SKY: false }),
  { defNumberVector: { device: MOUNT, name: 'MOUNT_X_STARGO_SPEEDS', state: 'Ok', items: [{ name: 'CENTERING', value: centering, max: 132 }, { name: 'FIND', value: find, max: 265 }] } }];
const STARGO = stargo(0, 0);  // nobody has told it how fast since it is there

// ---- the marks

const hour = (h, dec) => ({ ra: (sidereal(10, night) - h + 24) % 24, dec });  // so many hours west of the south
const MARKS = [{ ra: 60, dec: 40 }], marked = marks => ({ remembered: { lowest: 0, marks } }), MARKED = marked(MARKS);

test('a mark is where the mount is, by its own count and not by what a phone says', () => {
  const { keeper, saved } = telescope({ at: hour(8, 50) }), a = phone(keeper, 'a');
  give(keeper, a, order('Keeper', 'MARK', { HERE: true }));
  const [{ ra, dec }] = JSON.parse(facts(keeper, 'MARKS').LIST);
  assert.ok(Math.abs(ra - 30) < 0.01 && Math.abs(dec - 40) < 0.01, `${ra} ${dec}`);
  assert.deepEqual(saved.at(-1).marks, [{ ra, dec }]);
  give(keeper, a, order('Keeper', 'UNMARK', { RA: ra, DEC: dec }));
  assert.equal(facts(keeper, 'MARKS').LIST, '[]');
  const pole = telescope({ at: { ra: 0, dec: 90 } });
  assert.equal(refused(give(pole.keeper, phone(pole.keeper, 'a'), order('Keeper', 'MARK', { HERE: true }))).why, 'pole');
});

test('the side belongs to the position that comes after it', () => {
  const { keeper } = telescope({ at: hour(8, 50) }), at = () => JSON.parse(facts(keeper, 'AXES').AT);
  assert.deepEqual(at(), { ra: 30, dec: 40 });
  keeper.heard(say('setSwitch', MOUNT, 'MOUNT_SIDE_OF_PIER', { EAST: false, WEST: true }));
  assert.deepEqual(at(), { ra: 30, dec: 40 }, 'half a reading');
  keeper.heard(place(hour(-8, 50)));
  assert.deepEqual(at(), { ra: -30, dec: -40 });
});

test('no way goes past a mark: not the end of a goto, not the way to it, not the park', () => {
  const { keeper } = telescope({ at: hour(8, 50), ...MARKED }), a = phone(keeper, 'a');
  assert.equal(refused(give(keeper, a, ...go(hour(10.5, 50)))).why, 'touches', 'the end');
  assert.equal(give(keeper, a, ...go(hour(9, 50))).up.length, 5, '45 degrees, and it stops at 58');
  // Beyond the mark for the low declinations, and home: the way goes along the limit.
  const far = telescope({ at: hour(11, 89), ...marked([{ ra: 80, dec: 1 }, { ra: 20, dec: 15 }, { ra: 80, dec: 30 }]) }), b = phone(far.keeper, 'b');
  assert.equal(refused(give(far.keeper, b, ...go(hour(9, 50)))).why, 'touches', 'the way there');
  const over = telescope({ at: hour(9.5, 50), ...marked([{ ra: 80, dec: 1 }, { ra: 20, dec: 15 }, { ra: 80, dec: 30 }]) }), c = phone(over.keeper, 'c');
  assert.equal(refused(give(over.keeper, c, order(MOUNT, 'AGENT_START_PROCESS', { PARK: true }))).why, 'touches', 'the way home');
});

test('by hand: the arrow that leads into the mark is off, the earlier the faster, and the others lead away', () => {
  const { keeper } = telescope({ at: hour(9.6, 50), ...MARKED, more: stargo(1, 88) }), a = phone(keeper, 'a');  // at 54 degrees; it stops at 58
  assert.deepEqual(facts(keeper, 'HAND'), { NORTH: ',,,', SOUTH: ',,,', EAST: ',,,', WEST: ',,,touches' });
  assert.equal(refused(give(keeper, a, order(MOUNT, 'MOUNT_MOTION_RA', { WEST: true }))).why, 'touches', 'nobody has said how fast: the fastest');
  assert.equal(give(keeper, a, order(MOUNT, 'MOUNT_SLEW_RATE', { GUIDE: true }), order(MOUNT, 'MOUNT_MOTION_RA', { WEST: true })).up.length, 6);
  assert.equal(give(keeper, a, order(MOUNT, 'MOUNT_SLEW_RATE', { MAX: true }), order(MOUNT, 'MOUNT_MOTION_RA', { EAST: true })).up.length, 6);
  assert.equal(facts(telescope({ at: hour(9.6, 50), ...MARKED }).keeper, 'HAND').WEST, 'touches,touches,touches,touches', 'a mount that does not say how fast it is');
});

test('an arrow that is held ends where the same arrow would be off, whatever the first positions say of its speed', () => {
  const { keeper, clock } = telescope({ at: hour(6 + 52.4 / 15, 50), ...MARKED, more: stargo(1, 88) }), a = phone(keeper, 'a');  // it stops at 58; at the highest speed it needs 5.3 degrees
  const turns = ra => { clock.date = new Date(+clock.date + 1000); return keeper.heard(place(hour(6 + ra / 15, 50), 'Busy')); };
  assert.equal(give(keeper, a, order(MOUNT, 'MOUNT_MOTION_RA', { WEST: true })).up.length, 3);
  keeper.heard(say('defSwitch', MOUNT, 'MOUNT_MOTION_RA', { WEST: true, EAST: false }, 'Busy'));
  assert.equal(stopped(turns(52.5)), undefined);
  assert.equal(stopped(turns(52.8)).why, 'touches');
});

test('north of a StarGO goes south while the tube is in the east of the pier', () => {
  const limits = [{ ra: 20, dec: 24 }, { ra: 90, dec: 27 }], motor = way => say('defSwitch', MOUNT, 'MOUNT_X_STARGO_ARROWS', { MOTOR: way === 'MOTOR', SKY: way !== 'MOTOR' });
  // at 60 degrees west and 30 from the pole: nearer to the pole it touches
  const sky = telescope({ at: hour(10, 60), ...marked(limits), more: [...stargo(1, 88), motor('SKY')] }), it = telescope({ at: hour(10, 60), ...marked(limits), more: [...stargo(1, 88), motor('MOTOR')] });
  assert.deepEqual([facts(sky.keeper, 'HAND').NORTH, facts(sky.keeper, 'HAND').SOUTH], [',,,touches', ',,,']);
  assert.deepEqual([facts(it.keeper, 'HAND').NORTH, facts(it.keeper, 'HAND').SOUTH], [',,,', ',,,touches']);
});

test('what follows the stars into a mark is stopped, with what hangs on it', () => {
  const { keeper, clock } = telescope({ at: hour(9.8, 50), ...MARKED }), a = phone(keeper, 'a');  // at 57 degrees
  give(keeper, a, order(MOUNT, 'MOUNT_TRACKING', { ON: true }));
  keeper.heard(tracks(true));
  assert.equal(facts(keeper, 'UNTIL').WHY, 'touches');
  clock.date = new Date(+night + 3.8 * 60000);  // 15 degrees in an hour: one degree in 4 minutes
  assert.equal(seconds(keeper.heard(TIME).up), 12);
  clock.date = new Date(+night + 4.2 * 60000);
  assert.deepEqual(names(keeper.heard(TIME).up), ['Brake.STOP.ID,WHY'], 'no position comes, only the time');
  const no = JSON.parse(facts(keeper, 'STOPPED').NO);
  assert.deepEqual([no.why, no.what], ['touches', 'follow']);
});

test('what cannot be judged is not let go', () => {
  const go_ = (it, a = phone(it.keeper, 'a')) => ['MOUNT_MOTION_RA', 'MOUNT_TRACKING', 'AGENT_START_PROCESS'].map(name => refused(give(it.keeper, a, go(ALSO)[0], order(MOUNT, name, { [{ MOUNT_MOTION_RA: 'EAST', MOUNT_TRACKING: 'ON', AGENT_START_PROCESS: 'SLEW' }[name]]: true })))?.why);
  assert.deepEqual(go_(telescope({ remembered: { broken: true } })), ['settings', 'settings', 'settings']);
  assert.deepEqual(go_(telescope({ side: null })), [undefined, 'lost', 'lost'], 'only the hand leads a lost one home');
  const noSide = telescope(MARKED);
  noSide.keeper.heard(say('delete', MOUNT, 'MOUNT_SIDE_OF_PIER', {}));
  noSide.keeper.mirror.items('MOUNT_SIDE_OF_PIER');
  const parked = telescope({ more: [say('defSwitch', MOUNT, 'MOUNT_PARK', { PARKED: true, UNPARKED: false })] });
  assert.deepEqual(go_(parked), ['parked', 'parked', 'parked']);
  const works = telescope({ more: [say('defSwitch', IMAGER, 'AGENT_START_PROCESS', { EXPOSURE: true }, 'Busy')] });
  assert.deepEqual(go_(works), ['busy', undefined, 'busy']);
});

test('nothing moves while the marks cannot be read, until he says that they are gone', () => {
  const { keeper, saved } = telescope({ remembered: { broken: true } }), a = phone(keeper, 'a');
  assert.equal(facts(keeper, 'SETTINGS').NO, 'broken');
  assert.equal(refused(give(keeper, a, order('Keeper', 'LIMITS', { LOWEST: 20 }))).why, 'settings', 'it would write over what is there');
  assert.equal(facts(keeper, 'HAND').WEST, 'settings,settings,settings,settings');
  assert.equal(saved.length, 0);
  give(keeper, a, order('Keeper', 'SETTINGS', { FORGET: true }));
  assert.equal(facts(keeper, 'SETTINGS').NO, '');
  assert.equal(saved.length, 1);
  assert.equal(give(keeper, a, ...go(ALSO)).up.length, 5);
});

test('a disk that takes nothing is said to all', () => {
  const keeper = new Keeper({}, () => false), a = phone(keeper, 'a');
  give(keeper, a, order('Keeper', 'LIMITS', { LOWEST: 20 }));
  assert.equal(facts(keeper, 'SETTINGS').NO, 'unsaved');
});

// ---- what he has chosen for the mount, which forgets it

test('the mount has its settings back before it moves', () => {
  const first = telescope({ more: STARGO }), a = phone(first.keeper, 'a');
  give(first.keeper, a, order(MOUNT, 'MOUNT_X_STARGO_TOP_SPEED', { TOP: 6 }), order(MOUNT, 'MOUNT_X_STARGO_ARROWS', { SKY: true }), order('Keeper', 'SPEEDS', { GUIDE: 66, CENTERING: 16, FIND: 2 }));
  const { keeper, begin } = telescope({ remembered: first.saved.at(-1), more: STARGO }), b = phone(keeper, 'b');
  const { up } = begin(...STARGO);
  assert.deepEqual(names(up), ['Mount Agent.MOUNT_X_STARGO_TOP_SPEED.TOP', 'Mount Agent.MOUNT_X_STARGO_ARROWS.SKY', 'Mount Agent.MOUNT_X_STARGO_SPEEDS.CENTERING,FIND']);
  assert.deepEqual(JSON.parse(up[2]).newNumberVector.items.map(i => i.value), [132 / 16, 132.5]);
  let answer = give(keeper, b, ...go(ALSO));
  assert.deepEqual([refused(answer).why, names(answer.up)], ['settling', names(up)], 'not before the mount has them, and once more');
  assert.equal(refused(give(keeper, b, order(MOUNT, 'MOUNT_MOTION_DEC', { NORTH: true }))).why, 'settling');
  [say('setNumber', MOUNT, 'MOUNT_X_STARGO_TOP_SPEED', { TOP: 6 }), say('setSwitch', MOUNT, 'MOUNT_X_STARGO_ARROWS', { MOTOR: false, SKY: true }), say('setNumber', MOUNT, 'MOUNT_X_STARGO_SPEEDS', { CENTERING: 8.25, FIND: 132.5 })].forEach(m => keeper.heard(m));
  assert.equal(give(keeper, b, ...go(ALSO)).up.length, 5);
});

// A mount that aligns with one star, with many, or in a way that is neither.
const ALIGN = 'MOUNT_X_MOUNT_ALIGNMENT', aligns = (way, kind = 'def', state) => say(`${kind}Switch`, MOUNT, ALIGN, { ONE: way === 'ONE', MANY: way === 'MANY' }, state), choose = way => order(MOUNT, ALIGN, { [way]: true });

test('a mount that can align in more ways has the one that he chose, and one star when nobody did', () => {
  const first = telescope(), a = phone(first.keeper, 'a');
  for (const way of ['MANY', 'neither']) assert.deepEqual(names(first.begin(aligns(way)).up), [`Mount Agent.${ALIGN}.ONE`], way);
  assert.deepEqual(names(first.begin(aligns('ONE')).up), [], 'it has it');
  assert.deepEqual(names(first.begin().up), [], 'it has no such choice');
  first.begin(aligns('ONE'));
  assert.deepEqual(names(give(first.keeper, a, choose('MANY')).up), ['Brake.KNOWS.STOPS', `Mount Agent.${ALIGN}.MANY`]);
  const { keeper, begin } = telescope({ remembered: first.saved.at(-1) });
  assert.deepEqual(names(begin(aligns('ONE')).up), [`Mount Agent.${ALIGN}.MANY`]);
  assert.equal(keeper.heard(place({ ra: 5.6, dec: 20.1 })).up, undefined, 'once');
});

test('the way to align is changed only while the mount stands, and nobody remembers an order that did not go', () => {
  const { keeper, saved } = telescope({ more: [aligns('ONE')] }), a = phone(keeper, 'a'), change = () => refused(give(keeper, a, choose('MANY')))?.why;
  keeper.heard(place({ ra: 5.6, dec: 20.1 }, 'Busy'));
  assert.equal(change(), 'moves');
  keeper.heard(place({ ra: 5.6, dec: 20.1 }));
  keeper.heard(tracks(true));
  assert.equal(change(), 'follows');
  assert.notEqual(saved.at(-1).alignment, 'MANY');
  keeper.heard(tracks(false));
  assert.equal(change(), undefined);
  assert.equal(saved.at(-1).alignment, 'MANY');
});

test('nothing goes before the mount aligns as he chose; one that does not take it goes all the same', () => {
  const { keeper, begin } = telescope(), a = phone(keeper, 'a');
  begin(aligns('MANY'));
  keeper.heard(aligns('MANY', 'set', 'Busy'));
  assert.equal(refused(give(keeper, a, ...go(ALSO))).why, 'settling');
  keeper.heard(aligns('MANY', 'set', 'Alert'));
  assert.equal(give(keeper, a, ...go(ALSO)).up.length, 5);
});

test('a mount that follows the stars keeps its alignment until it stands', () => {
  const { keeper, begin } = telescope(), a = phone(keeper, 'a');
  assert.deepEqual(names(begin(aligns('MANY'), tracks(true)).up).filter(n => n.includes(ALIGN)), []);
  assert.equal(give(keeper, a, ...go(ALSO)).up.length, 5, 'and goes on with it');
  assert.deepEqual(names(keeper.heard(tracks(false)).up), [], 'it is looked at with the next position');
  assert.deepEqual(names(keeper.heard(place({ ra: 5.6, dec: 20.1 })).up), [`Mount Agent.${ALIGN}.ONE`]);
});

test('the machine asks what the mount does, before it sets its clock or goes off', () => {
  assert.equal(new Keeper({}, () => true).stands, 'unknown');
  const { keeper } = telescope();
  assert.equal(keeper.stands, 'stands');
  keeper.heard(place({ ra: 5.6, dec: 20.1 }, 'Busy'));
  assert.equal(keeper.stands, 'moves');
  keeper.heard(place({ ra: 5.6, dec: 20.1 }, 'Ok'));
  keeper.heard(say('setSwitch', MOUNT, 'MOUNT_TRACKING', { ON: true, OFF: false }));
  assert.equal(keeper.stands, 'moves');
});

test('a speed that is chosen while the mount moves is given to it when it stands still', () => {
  const { keeper } = telescope({ more: stargo(1, 88) }), a = phone(keeper, 'a'), top = [order(MOUNT, 'MOUNT_X_STARGO_TOP_SPEED', { TOP: 6 })];
  keeper.heard(place({ ra: 5.6, dec: 20.1 }, 'Busy'));
  assert.deepEqual(give(keeper, a, ...top).up, [], 'the mount refuses it now');
  assert.deepEqual(names(keeper.heard(place({ ra: 5.6, dec: 20.2 }, 'Ok')).up), ['Mount Agent.MOUNT_X_STARGO_TOP_SPEED.TOP']);
});

test('the first two of the four speeds are one of the mount', () => {
  const { keeper } = telescope({ more: STARGO }), a = phone(keeper, 'a'), of = pace => give(keeper, a, order(MOUNT, 'MOUNT_SLEW_RATE', { [pace]: true })).up.slice(1).map(o => Object.values(JSON.parse(o))[0].items);
  assert.deepEqual(of('GUIDE'), [[{ name: 'CENTERING', value: 1 }, { name: 'FIND', value: 265 / 3 }], [{ name: 'CENTERING', value: true }]]);
  assert.deepEqual(of('CENTERING'), [[{ name: 'CENTERING', value: 4 }, { name: 'FIND', value: 265 / 3 }], [{ name: 'CENTERING', value: true }]]);
  assert.deepEqual(of('MAX')[1], [{ name: 'MAX', value: true }]);
});

// ---- may it go there?

test('whoever asks hears the judgement of the order, and the way round', () => {
  const { keeper } = telescope({ at: hour(8, 50), ...MARKED }), looker = phone(keeper, 'b'), a = phone(keeper, 'a');
  give(keeper, a, order(MOUNT, 'MOUNT_X_STARGO_TOP_SPEED', { TOP: 6 }));  // a commands
  const may = (at, ...places) => { const [m] = give(keeper, looker, order('Keeper', 'ASK', { TARGET: JSON.stringify([at.ra, at.dec]), PLACES: JSON.stringify(places.map(p => [p.ra, p.dec])) })).back; return Object.fromEntries(Object.values(m)[0].items.map(i => [i.name, i.value])); };
  assert.equal(may(hour(9, 50)).NO, '');
  assert.equal(JSON.parse(may(hour(10.5, 50)).NO).why, 'touches');
  assert.equal(JSON.parse(may({ ra: 5.588, dec: -60 }).NO).why, 'low');
  const ask = TARGET => { const [m] = give(keeper, looker, order('Keeper', 'ASK', { TARGET, PLACES: '3' })).back; return Object.values(m)[0].items.find(i => i.name === 'NO').value; };
  assert.equal(JSON.parse(ask('rubbish')).why, 'target');
  assert.equal(ask('PARK'), '');
});

// ---- on the pole, where a StarGO says that its right ascension is the one of home, however far it has turned (docs/findings.md)

const dusk = new Date('2026-12-27T16:50:00Z');  // the sidereal time there is nearly 0
const POLE = date => ({ ra: (sidereal(10, date) + 5.69) % 24, dec: 90 }), NEPTUNE = { ra: 0.05, dec: -1.3 }, WESTERN = { ra: 23.4, dec: -20 };  // in the south, and 10 degrees west of it
const PARKED = on => say('setSwitch', MOUNT, 'MOUNT_PARK', { PARKED: on, UNPARKED: !on }), HOME = state => say('setSwitch', MOUNT, 'MOUNT_HOME_SET', { CURRENT: false }, state);
function atHome({ more = [], ...how } = {}) {
  const it = telescope({ ...how, at: POLE(dusk), side: 'WEST', more: [say('defSwitch', MOUNT, 'MOUNT_HOME_SET', { CURRENT: false }), ...more] }), a = phone(it.keeper, 'a');
  it.clock.date = dusk;
  const wait = seconds => { it.clock.date = new Date(+it.clock.date + seconds * 1000); it.keeper.heard(TIME); };
  const ask = at => { const [m] = give(it.keeper, a, order('Keeper', 'ASK', { TARGET: JSON.stringify([at.ra, at.dec]), PLACES: '[]' })).back, { value } = Object.values(m)[0].items.find(i => i.name === 'NO'); return value && JSON.parse(value).why; };
  return { ...it, a, wait, ask };
}

test('out of the park it goes wherever it is high enough: the way begins at home', () => {
  const { keeper, a, ask, wait } = atHome({ more: [PARKED(true)] });
  wait(1);
  keeper.heard(PARKED(false));
  wait(1);
  assert.deepEqual([ask(NEPTUNE), ask(WESTERN)], ['', '']);
  assert.equal(give(keeper, a, ...go(NEPTUNE)).up.length, 5);
});

test('on the pole nobody knows how far the axis has turned, and nothing goes until somebody does', () => {
  const { keeper, a, ask, wait } = atHome();
  wait(1);
  assert.equal(ask(NEPTUNE), 'pole', 'it was there before us');
  assert.equal(refused(give(keeper, a, ...go(NEPTUNE))).why, 'pole');
  assert.equal(ask({ ra: 0.05, dec: -70 }), 'low', 'what is never allowed is said first');
  keeper.heard(HOME('Busy'));
  assert.equal(ask(NEPTUNE), 'pole');
  keeper.heard(HOME('Ok'));
  assert.equal(ask(NEPTUNE), '', 'it was told that this is home');
  // The arrow to the east for a moment, between two looks. The place that it says is the same.
  keeper.heard(say('defSwitch', MOUNT, 'MOUNT_MOTION_RA', { EAST: true, WEST: false }, 'Busy'));
  keeper.heard(say('setSwitch', MOUNT, 'MOUNT_MOTION_RA', { EAST: false, WEST: false }));
  wait(1);
  assert.equal(ask(NEPTUNE), 'pole');
  // A little to the south it says it: 76 degrees east of home. From there this one is too low on the way.
  keeper.heard(place({ ra: (sidereal(10, dusk) + 166 / 15) % 24, dec: 89.5 }));
  assert.equal(ask(NEPTUNE), 'low');
});

test('what follows the stars on the pole turns too', () => {
  const later = { ra: (WESTERN.ra + 5) % 24, dec: WESTERN.dec };  // what stands there five hours later
  const waist = marked([{ ra: 80, dec: 1 }, { ra: 20, dec: 15 }, { ra: 80, dec: 30 }]);  // whoever comes from the west of home touches on the way down
  for (const [on, how, no] of [[false, {}, ''], [true, {}, 'low'], [false, waist, ''], [true, waist, 'touches']]) {
    const { keeper, ask, wait } = atHome(how);
    keeper.heard(HOME('Ok'));
    keeper.heard(tracks(on));
    for (let n = 0; n < 5 * 60; n++) wait(60);
    assert.equal(ask(later), no, on ? '75 degrees west of home' : 'it stood still');
  }
});

// ---- somebody was not there

const alerts = keeper => JSON.parse(facts(keeper, 'ALERTS').LIST).map(({ id, ...a }) => a), before = s => +night - s * 1000;

test('a keeper that was killed says so, with what the brake has stopped, and until somebody has read it', () => {
  const fell = { from: before(1), stops: 7 }, went = tracks(true);
  const alone = telescope({ fell, more: [went] });
  assert.deepEqual(alerts(alone.keeper), [{ times: 1, who: 'keeper', from: before(1), stopped: '', to: +night }], 'it was back in time: nothing was stopped');
  const stops = telescope({ fell, more: [say('setNumber', BRAKE, 'STOPS', { COUNT: 8 }), brakes('unwatched', 'follow guide pictures')] });
  assert.equal(alerts(stops.keeper)[0].stopped, 'follow guide pictures');
  const ended = { fell: { ...fell, clean: true } };
  assert.deepEqual(alerts(telescope({ ...ended, more: [went] }).keeper), [], 'who ends it in peace hears nothing');
  assert.equal(alerts(telescope({ ...ended, more: [say('setNumber', BRAKE, 'STOPS', { COUNT: 8 }), brakes('unwatched', 'follow')] }).keeper)[0].stopped, 'follow', 'but that something was stopped');
  // The goto still goes on when we are back, and nobody holds it.
  const later = telescope({ fell, more: [say('setSwitch', MOUNT, 'AGENT_START_PROCESS', { SLEW: true }, 'Busy')] });
  assert.deepEqual(alerts(later.keeper), []);
  later.keeper.heard(counts(8));
  assert.equal(later.keeper.heard(brakes('unwatched', 'go')).book.length, 1);
  assert.equal(alerts(later.keeper)[0].stopped, 'go');
  // An old STOP of the brake is not told again.
  const old = telescope({ fell, more: [brakes('unwatched', 'go')] });
  assert.equal(alerts(old.keeper)[0].stopped, '');
  // Somebody has pressed STOP after the brake: that is the last one, and what the brake has ended is told all the same.
  const pressed = telescope({ fell, more: [say('setNumber', BRAKE, 'STOPS', { COUNT: 9 }), brakes('order', 'go')] });
  assert.equal(alerts(pressed.keeper)[0].stopped, 'go');
  // It stays over the next start, also over the end of the night, and any phone may read it.
  const next = telescope({ remembered: stops.saved.at(-1) }), a = phone(next.keeper, 'a'), b = phone(next.keeper, 'b');
  give(next.keeper, a, order(MOUNT, 'MOUNT_TRACKING', { ON: true }));
  const { id } = JSON.parse(facts(next.keeper, 'ALERTS').LIST)[0];
  give(next.keeper, b, order('Keeper', 'READ', { ID: 'another' }));
  assert.equal(alerts(next.keeper).length, 1);
  assert.equal(give(next.keeper, b, order('Keeper', 'READ', { ID: id })).all.length, 1);
  assert.deepEqual([alerts(next.keeper), next.saved.at(-1).alerts], [[], []]);
});

test('a keeper that did nothing for a while begins anew and says so', () => {
  const { keeper, begin, clock } = telescope({ more: [tracks(true)] });
  clock.date = new Date(+night + 5000);
  keeper.slept(night);
  keeper.closed();
  begin(tracks(false), say('setNumber', BRAKE, 'STOPS', { COUNT: 8 }), brakes('unwatched', 'follow'));
  assert.deepEqual(alerts(keeper), [{ times: 1, who: 'keeper', from: +night, stopped: 'follow', to: +night + 5000 }], 'and nothing of INDIGO');
});

test('INDIGO that dies is told, INDIGO that is ended while nothing goes on is not', () => {
  for (const [more, left, told] of [
    [[], { from: before(2), clean: true, stands: true }, null],
    [[], { from: before(2), clean: false, stands: true }, { stopped: '', stands: true }],
    [[tracks(true)], { from: before(2), clean: true, stands: true }, { stopped: 'follow', stands: true }],
    [[tracks(true)], null, { stopped: 'follow' }],
    [[tracks(true)], { from: before(2), clean: false, stands: false }, { stopped: 'follow', stands: false }],
  ]) {
    let ends = null;
    const { keeper, begin, clock } = telescope({ more, left: () => ends });
    keeper.closed();
    ends = left;
    clock.date = new Date(+night + 3000);
    begin();
    assert.deepEqual(alerts(keeper), told ? [{ times: 1, who: 'indigo', from: +night, ...told, ...('stands' in told ? {} : { stands: undefined }), to: +night + 3000 }].map(a => JSON.parse(JSON.stringify(a))) : []);
  }
});

test('who falls again and again is one alert', () => {
  const first = telescope({ fell: { from: before(60), stops: 7 }, more: [say('setNumber', BRAKE, 'STOPS', { COUNT: 8 }), brakes('unwatched', 'go')] });
  const { keeper } = telescope({ remembered: first.saved.at(-1), fell: { from: before(1), stops: 8 }, more: [say('setNumber', BRAKE, 'STOPS', { COUNT: 9 }), brakes('unwatched', 'follow pictures')] });
  assert.deepEqual(alerts(keeper), [{ times: 2, who: 'keeper', from: before(60), stopped: 'go follow pictures', to: +night }]);
});
