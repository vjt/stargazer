// The keeper: a small program between the phones and INDIGO, on the telescope. It judges every order (keeper.js), looks at the mount
// while it moves and while it follows the stars, and remembers. See docs/keeper.md.
//
// Each phone has its own connection to INDIGO behind it, so INDIGO still ends what a finger holds when the phone goes away. What INDIGO
// says goes to the phone as it is. The keeper has one more connection for itself.
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { execFile } from 'node:child_process';
import { mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { BRAKE, GUIDER, IMAGER, MOUNT } from '../app/indigo.js';
import { Book } from './book.js';
import { Keeper } from './keeper.js';

const { WebSocket, WebSocketServer } = createRequire(import.meta.url)('ws');  // Debian's: an import would look for it beside this file
const { INDIGO_URL = 'ws://127.0.0.1:7624/', HOST = '127.0.0.1', PORT = 7625, STATE_DIRECTORY = '.', PICTURES, WATCHDOG_USEC } = process.env;
const log = (...words) => console.log(...words);

// ---- what stays. The devices are loaded again only when INDIGO alone has started again: when the machine has, its clock and the place
// come first, and they come from a phone.

const FILE = `${STATE_DIRECTORY}/keeper.json`, boot = readFileSync('/proc/sys/kernel/random/boot_id', 'utf8').trim();
function read() {
  try {
    const { lowest, devices, boot: then } = JSON.parse(readFileSync(FILE, 'utf8'));
    return { lowest, devices: then === boot ? devices : {} };
  } catch (error) {
    if (error.code !== 'ENOENT') log('what was kept cannot be read:', error.message);
    return {};
  }
}
function save(what) {
  try {
    mkdirSync(STATE_DIRECTORY, { recursive: true });
    writeFileSync(FILE + '.new', JSON.stringify({ ...what, boot }));
    renameSync(FILE + '.new', FILE);
  } catch (error) { log('it cannot be kept:', error.message); }  // a full disk stops nobody
}

const keeper = new Keeper(read(), save), book = PICTURES && new Book(PICTURES, log);
const phones = new Map();  // WebSocket: its client

// ---- INDIGO, for ourselves

let eyes;
const ask = (device, name) => JSON.stringify({ getProperties: { version: 512, client: 'keeper', device, name } });
function open() {
  eyes = new WebSocket(INDIGO_URL, { perMessageDeflate: false });
  eyes.on('open', () => { keeper.opened(); [MOUNT, GUIDER, IMAGER, BRAKE].forEach(device => eyes.send(ask(device))); eyes.send(ask('Server', 'INFO')); });
  eyes.on('message', data => {
    const message = JSON.parse(data);
    if (message.message !== undefined) return;
    carry(keeper.heard(message), eyes);
    book?.heard(message, keeper.mirror);
  });
  eyes.on('error', () => {});  // close comes too
  eyes.on('close', () => { keeper.closed(); setTimeout(open, 500); });
}
open();

const tell = (phone, message) => phone.send(JSON.stringify(message));
function carry({ up = [], back = [], all = [], commands }, line, phone) {
  for (const o of up) if (line.readyState === WebSocket.OPEN) line.send(o);
  for (const m of back) tell(phone, m);
  for (const p of phones.keys()) for (const m of all) tell(p, m);
  if (commands) for (const [p, client] of phones) tell(p, keeper.news(client));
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
  for (const phone of phones.keys()) phone.terminate();
  return false;
}
setInterval(() => { if (awake()) for (const phone of phones.keys()) phone.ping(); }, GIVEN_UP / 4);

const server = createServer((request, answer) => { answer.writeHead(request.url === '/keeper' ? 204 : 404); answer.end(); });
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
