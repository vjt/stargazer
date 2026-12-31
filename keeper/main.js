// The keeper: a small program between the phones and INDIGO, on the telescope. It judges every order (keeper.js), looks at the mount
// while it moves and while it follows the stars, and remembers. See docs/keeper.md.
//
// Each phone has its own connection to INDIGO behind it, so INDIGO still ends what a finger holds when the phone goes away. What INDIGO
// says goes to the phone as it is. The keeper has one more connection for itself.
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { execFile } from 'node:child_process';
import { readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { BRAKE, GUIDER, IMAGER, MOUNT } from '../app/indigo.js';
import { Book } from './book.js';
import { Keeper } from './keeper.js';
import { MOVES } from './watch.js';
import { Kept } from './kept.js';

const { WebSocket, WebSocketServer } = createRequire(import.meta.url)('ws');  // Debian's: an import would look for it beside this file
const { INDIGO_URL = 'ws://127.0.0.1:7624/', HOST = '127.0.0.1', PORT = 7625, STATE_DIRECTORY = '.', RUNTIME_DIRECTORY, GEAR, PICTURES, WATCHDOG_USEC, RESTART_SEC } = process.env;
const log = (...words) => console.log(...words);

// ---- somebody was not there. Two notes on the memory disk, which a start of the machine clears: `keeper`, ours, written twice a second, with the
// number of STOPs in it, and "ended" when we were told to end; `stood`, what /usr/lib/stargazer/stand has done when INDIGO had ended.

const note = name => `${RUNTIME_DIRECTORY}/${name}`;
function noted(name) {
  try { return RUNTIME_DIRECTORY ? { text: readFileSync(note(name), 'utf8').trim(), from: statSync(note(name)).mtimeMs } : null; } catch { return null; }
}
const us = noted('keeper'), fell = us && { from: us.from, stops: parseInt(us.text), clean: us.text.endsWith('ended') };
const write = text => { if (RUNTIME_DIRECTORY) try { writeFileSync(note('keeper'), text); } catch (error) { log('no note:', error.message); } };
const lives = () => write(`${keeper.stops ?? ''}`);
process.on('SIGTERM', () => { write(`${keeper.stops ?? ''} ended`); process.exit(0); });
function left() {
  const it = noted('stood');
  if (it) rmSync(note('stood'));
  return it && { from: it.from, clean: it.text.startsWith('success'), stands: it.text.endsWith('stands') };
}

// What follows the stars goes on without us for as long as systemd needs to see that we hang, to begin again, and we to be there: from one word of
// the mount to the next a second, WatchdogSec, RestartSec, and what our own start has taken this time.
let ready = null;  // seconds from our start until we saw INDIGO
const lease = () => WATCHDOG_USEC ? 1 + WATCHDOG_USEC / 1e6 + Number(RESTART_SEC) + (ready ?? process.uptime()) : MOVES;

const kept = new Kept(STATE_DIRECTORY, GEAR, readFileSync('/proc/sys/kernel/random/boot_id', 'utf8').trim(), log);
const keeper = new Keeper(kept.read(), what => kept.save(what), { fell, left, lease }), book = PICTURES && new Book(PICTURES, log);
const phones = new Map();  // WebSocket: its client

// ---- INDIGO, for ourselves

let eyes;
const ask = (device, name) => JSON.stringify({ getProperties: { version: 512, client: 'keeper', device, name } });
function open() {
  eyes = new WebSocket(INDIGO_URL, { perMessageDeflate: false });
  eyes.on('open', () => { keeper.opened(); [MOUNT, GUIDER, IMAGER, BRAKE].forEach(device => eyes.send(ask(device))); eyes.send(ask('Server', 'INFO')); });
  eyes.on('message', data => {
    if (!awake()) return;
    const message = JSON.parse(data);
    if (message.message !== undefined) return;
    carry(keeper.heard(message), eyes);
    if (keeper.live) ready ??= process.uptime();
    book?.heard(message, keeper.mirror);
  });
  eyes.on('error', () => {});  // close comes too
  eyes.on('close', () => { carry(keeper.closed(), eyes); setTimeout(open, 500); });
}
open();

const tell = (phone, message) => phone.send(JSON.stringify(message));
function carry({ up = [], back = [], all = [], commands, book: alerts = [] }, line, phone) {
  for (const o of up) if (line.readyState === WebSocket.OPEN) line.send(o);
  for (const m of back) tell(phone, m);
  for (const p of phones.keys()) for (const m of all) tell(p, m);
  if (commands) for (const [p, client] of phones) tell(p, keeper.news(client));
  for (const alert of alerts) {
    log(`the ${alert.who} was gone for ${((alert.to - alert.from) / 1000).toFixed(1)} s. Stopped: ${alert.stopped || 'nothing'}`);
    book?.alert(alert);
  }
}

// ---- the phones

// nginx gives a connection up when we have said nothing for 2 s (proxy_read_timeout). If we were asleep for so long, whatever still waits
// on it is from before: a goto from then must not begin now, with nobody looking.
const GIVEN_UP = 2000;
let beat = performance.now();
function awake() {
  const now = performance.now(), late = now - beat;
  beat = now;
  if (late < GIVEN_UP) return true;
  log(`nothing was done for ${Math.round(late)} ms: every connection begins anew`);
  keeper.slept(Date.now() - late);
  for (const line of [eyes, ...phones.keys()]) line.terminate();
  return false;
}
setInterval(() => {
  if (awake()) for (const phone of phones.keys()) phone.ping();
  lives();
}, GIVEN_UP / 4);

// /keeper: are we there? /mount: what the mount does, for /usr/lib/stargazer/off and clock. nginx lets nobody else ask that.
const server = createServer(({ url }, answer) => { answer.writeHead(url === '/keeper' ? 204 : url === '/mount' ? 200 : 404); answer.end(url === '/mount' ? keeper.stands : ''); });
new WebSocketServer({ server }).on('connection', phone => {
  if (!awake()) return phone.terminate();
  const client = keeper.joined(), line = new WebSocket(INDIGO_URL, { perMessageDeflate: false });
  let waiting = [];  // orders that came before INDIGO was there
  const hear = data => {
    if (!awake() || phone.readyState !== WebSocket.OPEN) return;
    let message;
    try { message = JSON.parse(data); } catch { return phone.terminate(); }
    carry(keeper.order(client, message), line, phone);
  };
  phones.set(phone, client);
  phone.on('message', data => waiting ? waiting.push(data) : hear(data));
  line.on('open', () => { const first = waiting; waiting = null; first.forEach(hear); });
  line.on('message', data => phone.readyState === WebSocket.OPEN && phone.send(data.toString()));
  phone.on('error', () => {});
  line.on('error', () => {});
  line.on('close', () => phone.close());
  phone.on('close', () => {
    line.close();
    phones.delete(phone);
    const before = keeper.command(client);
    keeper.left(client);
    if (before.MINE && !keeper.command(client).MINE) for (const [p, c] of phones) tell(p, keeper.news(c));
  });
});
server.listen(PORT, HOST, () => log(`on ${HOST}:${PORT}, INDIGO at ${INDIGO_URL}`));

// ---- systemd starts us again when we hang

const notify = word => execFile('systemd-notify', [word], error => error && log('systemd-notify:', error.message));
if (WATCHDOG_USEC) {
  notify('WATCHDOG=1');
  setInterval(notify, WATCHDOG_USEC / 1000 / 3, 'WATCHDOG=1');
}
