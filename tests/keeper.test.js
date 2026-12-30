// The keeper without a network: which orders pass, in which order, for whom, and what it says.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { Keeper, passes } from '../keeper/keeper.js';
import { BRAKE, GUIDER, IMAGER, MOUNT, order } from '../app/indigo.js';

const night = new Date('2026-12-28T00:00:00Z'), LOW = { ra: 5.588, dec: -40 }, GOOD = { ra: 5.588, dec: 20 }, ALSO = { ra: 6.5, dec: 30 };

// What INDIGO tells, as short as possible.
const say = (kind, device, name, items, state = 'Ok') => ({ [`${kind}Vector`]: { device, name, state, items: Object.entries(items).map(([name, value]) => ({ name, value })) } });
const place = ({ ra, dec }, state = 'Ok') => say('setNumber', MOUNT, 'MOUNT_EQUATORIAL_COORDINATES', { RA: ra, DEC: dec }, state);

function telescope({ at = GOOD, side = 'EAST', remembered = {} } = {}) {
  const saved = [], clock = { date: night }, keeper = new Keeper(remembered, now => saved.push(JSON.parse(JSON.stringify(now))), () => clock.date);
  keeper.opened();
  const told = [
    say('defSwitch', MOUNT, 'FILTER_MOUNT_LIST', { NONE: false, 'Mount X': true }), say('defNumber', MOUNT, 'GEOGRAPHIC_COORDINATES', { LATITUDE: 45, LONGITUDE: 10, ELEVATION: 0 }),
    say('defNumber', MOUNT, 'MOUNT_EQUATORIAL_COORDINATES', { RA: at.ra, DEC: at.dec }), say('defSwitch', MOUNT, 'MOUNT_TRACKING', { ON: false, OFF: true }),
    say('defSwitch', MOUNT, 'MOUNT_SIDE_OF_PIER', { EAST: side === 'EAST', WEST: side === 'WEST' }), say('defSwitch', MOUNT, 'MOUNT_PARK', { PARKED: false, UNPARKED: true }),
    say('defSwitch', MOUNT, 'AGENT_START_PROCESS', { SLEW: false, SYNC: false, PARK: false }), say('defSwitch', GUIDER, 'FILTER_CCD_LIST', { NONE: true, 'QHY PoleMaster': false }),
    say('defNumber', BRAKE, 'STOPS', { COUNT: 7 }), say('defNumber', 'Server', 'INFO', {})];
  told.forEach(m => keeper.heard(m));
  return { keeper, saved, clock, busy: () => keeper.heard(say('setSwitch', MOUNT, 'AGENT_START_PROCESS', { SLEW: true }, 'Busy')) };
}
const phone = (keeper, id) => { const c = keeper.joined(); if (id) keeper.order(c, JSON.parse(order('Keeper', 'PHONE', { ID: id }))); return c; };
const give = (keeper, client, ...orders) => {
  const all = { up: [], back: [], all: [] };
  for (const o of orders) { const r = keeper.order(client, JSON.parse(o)); for (const k in all) all[k].push(...r[k] || []); }
  return all;
};
// What went to INDIGO, short: "Mount Agent.AGENT_START_PROCESS.SLEW"
const names = up => up.map(o => { const [body] = Object.values(JSON.parse(o)); return `${body.device}.${body.name}.${body.items?.map(i => i.name)}`; });
const refused = ({ back }) => { const r = back.map(m => Object.values(m)[0]).find(b => b.name === 'REFUSED'); return r && JSON.parse(r.items.find(i => i.name === 'NO').value); };
const go = ({ ra, dec }) => [order(MOUNT, 'AGENT_MOUNT_EQUATORIAL_COORDINATES', { RA: ra, DEC: dec }), order(MOUNT, 'AGENT_START_PROCESS', { SLEW: true })];
const STOP = order(BRAKE, 'STOP', { ID: 'x1' }), knows = n => order(BRAKE, 'KNOWS', { STOPS: n });

test('a goto goes on with its target, after the lease of the brake', () => {
  const { keeper } = telescope(), a = phone(keeper, 'a'), [target, slew] = go(ALSO);
  assert.deepEqual(give(keeper, a, knows(7), target).up, [], 'a target alone waits, and for the brake the last STOP goes on');
  const { up } = give(keeper, a, slew);
  assert.deepEqual(names(up), ['Brake.KNOWS.STOPS', 'Brake.WATCH.MOVES,FOLLOWS,STOPS', 'Mount Agent.MOUNT_TRACKING.ON', 'Mount Agent.AGENT_MOUNT_EQUATORIAL_COORDINATES.RA,DEC', 'Mount Agent.AGENT_START_PROCESS.SLEW']);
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
  assert.deepEqual(names(keeper.heard(place({ ra: 5.7, dec: 21 }, 'Busy')).up), ['Brake.WATCH.MOVES,STOPS']);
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
  const answer = give(keeper, a, order(MOUNT, 'MOUNT_MOTION_DEC', { NORTH: true }));
  assert.deepEqual([names(answer.up), stopped(answer)], [['Brake.KNOWS.STOPS', 'Mount Agent.MOUNT_MOTION_DEC.NORTH'], '']);
});

test('what the brake has stopped while nobody was here is said too, but not of a mount that is parked', () => {
  for (const [parked, why, said] of [[false, 'unwatched', { why: 'unwatched' }], [false, 'sinks', { why: 'low', what: 'follow', lowest: 15 }], [false, 'order', undefined], [true, 'unwatched', undefined]]) {
    const keeper = new Keeper({}, () => {}, () => night);
    keeper.opened();
    [say('defSwitch', MOUNT, 'FILTER_MOUNT_LIST', { 'Mount X': true }), say('defSwitch', MOUNT, 'MOUNT_TRACKING', { ON: false, OFF: true }), say('defSwitch', MOUNT, 'MOUNT_PARK', { PARKED: parked, UNPARKED: !parked }),
      say('defNumber', MOUNT, 'MOUNT_EQUATORIAL_COORDINATES', { RA: GOOD.ra, DEC: GOOD.dec }), say('defText', BRAKE, 'STOP', { ID: '', WHY: why })].forEach(m => keeper.heard(m));
    assert.deepEqual(stopped(keeper.heard(say('defNumber', 'Server', 'INFO', {}))), said);
  }
});

test('what the brake stops a moment before us is said too, once', () => {
  const { keeper, busy } = telescope(), a = phone(keeper, 'a'), sinks = say('setText', BRAKE, 'STOP', { ID: '', WHY: 'sinks' }), count = COUNT => keeper.heard(say('setNumber', BRAKE, 'STOPS', { COUNT }));
  keeper.heard(say('defText', BRAKE, 'STOP', { ID: '', WHY: '' }));
  count(8);
  assert.equal(stopped(keeper.heard(sinks)).why, 'low');
  assert.equal(stopped(give(keeper, a, knows(8), ...go(ALSO))), '');
  busy();
  assert.equal(stopped(keeper.heard(sinks)), undefined, 'the late twin of another STOP says the last one again');
});

test('a mount that is told where it looks has not gone there', () => {
  const { keeper } = telescope({ at: { ra: 5.588, dec: 40 } });
  keeper.heard(say('setSwitch', MOUNT, 'AGENT_START_PROCESS', { SYNC: true }, 'Busy'));
  assert.equal(keeper.heard(place({ ra: 5.588, dec: 0 }, 'Busy')).up, undefined, 'one more step like this would be under the horizon');
  keeper.heard(say('setSwitch', MOUNT, 'AGENT_START_PROCESS', { SYNC: false }));
  assert.equal(keeper.heard(place({ ra: 5.588, dec: 0 })).up, undefined);
});

test('what follows is told to the brake until it sinks, and again when the clock jumps', () => {
  const { keeper, clock } = telescope(), time = say('setNumber', MOUNT, 'MOUNT_LST_TIME', { TIME: 1 }), follow = () => JSON.parse(keeper.heard(time).up[0]).newNumberVector.items.find(i => i.name === 'FOLLOWS').value;
  keeper.heard(say('setSwitch', MOUNT, 'MOUNT_TRACKING', { ON: true, OFF: false }));
  const first = follow();
  assert.ok(first > 3600 && first < 10 * 3600, `${first}`);
  clock.date = new Date(+night + 3600000);
  assert.ok(Math.abs(first - follow() - 3600) < 30);
  clock.date = new Date(+night - 3 * 3600000);
  assert.ok(Math.abs(follow() - first - 3 * 3600) < 30);
  clock.date = new Date(+night + 9 * 3600000);
  assert.deepEqual(names(keeper.heard(time).up), ['Brake.STOP.ID,WHY'], 'by the new clock it is down');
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
  assert.deepEqual(names(give(keeper, a, ...hand).up), ['Brake.BRAKE.SECONDS', 'Brake.KNOWS.STOPS', 'Mount Agent.MOUNT_MOTION_RA.WEST'], 'a finger that is still down is no order');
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
    order(MOUNT, 'AGENT_START_PROCESS', { SYNC: true, SLEW: true }), order(MOUNT, 'AGENT_LIMITS', { HA_TRACKING: 1 }), order('Server', 'SHUTDOWN', { SHUTDOWN: true }), order(BRAKE, 'WATCH', { MOVES: 5 }), order('Mount X', 'CONNECTION', { DISCONNECTED: true }), order('__proto__', 'x', { a: 1 })]) {
    const answer = give(keeper, a, o);
    assert.deepEqual([answer.up, refused(answer).why], [[], 'unknown'], o);
  }
  assert.equal(give(keeper, a, order('QHY PoleMaster', 'CONNECTION', { CONNECTED: true })).up.length, 1, 'a camera, for the page of the pole');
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
  assert.equal(telescope({ remembered: { lowest: 30 } }).keeper.lowest, 30);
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
