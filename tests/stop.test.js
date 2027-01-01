// The page's STOP, which leaves on two ways under one name: neither way may be missed, and only its own answer ends it.
import { test } from 'node:test';
import assert from 'node:assert/strict';

const sockets = [], posts = [], beats = [];
let clock = 1000;
globalThis.WebSocket = class {
  static CONNECTING = 0; static OPEN = 1; static CLOSED = 3;
  constructor() { Object.assign(this, { readyState: 0, sent: [] }); sockets.push(this); }
  send(text) { this.sent.push(JSON.parse(text)); }
  close() { this.readyState = 3; this.onclose(); }
  opens() { this.readyState = 1; this.onopen(); return this; }
  says(...messages) { for (const m of messages) this.onmessage({ data: JSON.stringify(m) }); return this; }
};
globalThis.fetch = (path, { headers = {} } = {}) => new Promise((good, bad) => posts.push({ path, name: headers['X-Stop'], good, bad }));
globalThis.setInterval = f => beats.push(f);
Object.defineProperty(performance, 'now', { value: () => clock });
const { Indigo, BRAKE, MOUNT } = await import('../app/indigo.js');

const vector = (kind, device, name, items) => ({ [kind]: { device, name, state: 'Ok', items: Object.entries(items).map(([name, value]) => ({ name, value })) } });
const did = (ID, kind = 'setTextVector') => vector(kind, BRAKE, 'STOP', { ID, WHY: 'order' }), info = vector('defTextVector', 'Server', 'INFO', {});
const later = () => new Promise(setImmediate);
const stops = socket => socket.sent.map(m => Object.values(m)[0]).filter(b => b.name === 'STOP').map(b => b.items[0].value);

function page(brake = true) {
  sockets.length = posts.length = beats.length = 0;
  const indigo = new Indigo('ws://x/', () => {}), [socket] = sockets;
  socket.opens().says(...(brake ? [did('', 'defTextVector'), vector('defNumberVector', BRAKE, 'STOPS', { COUNT: 3 }), vector('defNumberVector', 'Keeper', 'LIMITS', { LOWEST: 15 })] : []), info);
  return { indigo, socket, seconds: s => { clock += s * 1000; beats.forEach(f => f()); } };
}

test('a STOP goes out on both ways under one name, and its own name ends it', () => {
  const { indigo, socket } = page();
  indigo.stop();
  const [name] = stops(socket);
  assert.deepEqual(posts.map(p => [p.path, p.name]), [['/stop', name]]);
  socket.says(did('of another phone'), vector('setSwitchVector', MOUNT, 'AGENT_ABORT_PROCESS', { ABORT: false }));
  assert.notEqual(indigo.stopping, null, 'that was somebody else');
  socket.says(did(name));
  assert.equal(indigo.stopping, null);
});

test('the POST alone is enough, but only the one of the last STOP, and only when it is done', async () => {
  const { indigo } = page();
  indigo.stop();
  clock += 5;
  indigo.stop();
  posts[0].good({ ok: true });
  await later();
  assert.notEqual(indigo.stopping, null, 'the answer to the first says nothing of the second');
  posts[1].good({ ok: false });
  await later();
  assert.notEqual(indigo.stopping, null, 'a gate that has nobody behind it');
  clock += 5;
  indigo.stop();
  posts[2].good({ ok: true });
  await later();
  assert.equal(indigo.stopping, null);
});

test('without an answer it goes out again, on both ways, under the same name, until there is one', async () => {
  const { indigo, socket, seconds } = page();
  indigo.stop();
  posts[0].bad(new Error('no line'));
  await later();
  const [name] = stops(socket);
  seconds(1.1);
  assert.deepEqual(posts.map(p => p.name), [name, name]);
  sockets[1].opens();
  assert.deepEqual(stops(sockets[1]), [name], 'before anything else');
  assert.equal(Object.values(sockets[1].sent[0])[0].name, 'STOP');
  sockets[1].says(did(name, 'defTextVector'), info);  // it had arrived: the state says so
  assert.equal(indigo.stopping, null);
});

test('without a line it waits, and is the first thing that is said', () => {
  const { indigo, socket } = page();
  socket.close();
  indigo.stop();
  indigo.open();
  const next = sockets.at(-1).opens();
  assert.equal(stops(next).length, 1);
  assert.equal(Object.values(next.sent[0])[0].name, 'STOP');
});

test('an INDIGO without the brake gets the four orders, and the end of the movement ends it', () => {
  const { indigo, socket } = page(false);
  socket.sent.length = 0;
  indigo.stop();
  assert.deepEqual(socket.sent.map(m => Object.values(m)[0]).map(b => `${b.device}.${b.name}`),
    ['Mount Agent.AGENT_ABORT_PROCESS', 'Mount Agent.MOUNT_TRACKING', 'Guider Agent.AGENT_ABORT_PROCESS', 'Imager Agent.AGENT_ABORT_PROCESS']);
  socket.says(vector('setSwitchVector', MOUNT, 'AGENT_ABORT_PROCESS', { ABORT: false }));
  assert.equal(indigo.stopping, null);
});

test('before an order goes how many STOPs the page knows of', () => {
  const { indigo, socket } = page();
  socket.sent.length = 0;
  indigo.change('AGENT_START_PROCESS', { SLEW: true });
  assert.deepEqual(socket.sent.map(m => Object.values(m)[0]).map(b => [b.name, b.items[0].value]), [['KNOWS', 3], ['AGENT_START_PROCESS', true]]);
  socket.sent.length = 0;
  indigo.change('AGENT_IMAGER_BREAKPOINT', { PRE_DELAY: false }, 'Imager Agent');
  assert.equal(socket.sent.length, 2, 'the keeper wants to know it of every order');
});

test('without the keeper no order goes, STOP does, and the page knows which of the two is missing', async () => {
  const { indigo, socket } = page();
  socket.close();
  assert.equal(posts[0].path, '/keeper');
  posts[0].good({ status: 502 });
  await later();
  assert.equal(indigo.alone, true);
  indigo.change('AGENT_START_PROCESS', { SLEW: true });
  indigo.stop();
  assert.deepEqual(posts.slice(1).map(p => p.path), ['/stop']);
  posts[1].good({ ok: true });
  await later();
  assert.equal(indigo.stopping, null);
  indigo.open();
  sockets.at(-1).opens().says(info);
  assert.equal(indigo.alone, false);
});

test('an order in several steps says how many STOPs there were when he pressed', () => {
  const { indigo, socket } = page(), knows = () => socket.sent.map(m => Object.values(m)[0]).filter(b => b.name === 'KNOWS').map(b => b.items[0].value);
  const knew = indigo.stops();
  socket.says(vector('setNumberVector', BRAKE, 'STOPS', { COUNT: 4 }));
  indigo.change('AGENT_START_PROCESS', { SLEW: true }, MOUNT, knew);
  indigo.change('AGENT_START_PROCESS', { SLEW: true });
  assert.deepEqual(knows(), [3, 4]);
});
