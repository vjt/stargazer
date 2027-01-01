// INDIGO as the page needs it: a mirror of its properties, and one connection that comes back by itself.
// The messages are in docs/protocol.md.

export const MOUNT = 'Mount Agent', GUIDER = 'Guider Agent', IMAGER = 'Imager Agent', BRAKE = 'Brake', KEEPER = 'Keeper';
const AGENTS = [MOUNT, GUIDER, IMAGER];
const [ABORT, ...OTHERS] = AGENTS.map(agent => order(agent, 'AGENT_ABORT_PROCESS', { ABORT: true }));
const STILL = order(MOUNT, 'MOUNT_TRACKING', { OFF: true });  // without it a mount that is stopped goes on after the stars
const state = device => JSON.stringify({ getProperties: { version: 512, client: 'app', device } });
const STATE = [...AGENTS, BRAKE, KEEPER].map(state);
const HELLO = JSON.stringify({ getProperties: { version: 512, client: 'app', device: 'Server', name: 'INFO' } });

export function order(device, name, items) {
  const first = Object.values(items)[0];
  const kind = typeof first === 'boolean' ? 'Switch' : typeof first === 'string' ? 'Text' : 'Number';
  return JSON.stringify({ [`new${kind}Vector`]: { device, name, items: Object.entries(items).map(([name, value]) => ({ name, value })) } });
}

// What INDIGO says that things are: def* adds a property, set* changes it (only the items that
// changed are there, sometimes none), deleteProperty removes one, or a whole device.
export class Mirror {
  props = new Map();

  apply(message) {
    const [kind, body] = Object.entries(message)[0];
    if (!body?.device) return;
    const key = `${body.device}.${body.name}`;
    if (kind.startsWith('def')) {
      this.props.set(key, { at: Date.now(), state: body.state, items: Object.fromEntries((body.items || []).map(i => [i.name, { ...i }])) });
    } else if (kind.startsWith('set') && this.props.has(key)) {
      const prop = this.props.get(key);
      prop.at = Date.now();
      if (body.items?.some(i => 'value' in i)) prop.given = prop.at;
      if (body.state && body.state !== prop.state) prop.turned = prop.at;
      if (body.state === 'Busy' && prop.state !== 'Busy') prop.began = prop.at;
      if (body.state) prop.state = body.state;
      for (const item of body.items || []) prop.items[item.name] = { ...prop.items[item.name], ...item };
    } else if (kind === 'deleteProperty') {
      for (const k of this.props.keys()) if (body.name ? k === key : k.startsWith(body.device + '.')) this.props.delete(k);
    }
  }

  items(name, agent = MOUNT) { return this.props.get(`${agent}.${name}`)?.items || {}; }
  state(name, agent = MOUNT) { return this.props.get(`${agent}.${name}`)?.state; }
  value(name, item, agent = MOUNT) { return this.items(name, agent)[item]?.value; }
  // Whenever the mount starts, its agent has the other two forget their star: Busy for some milliseconds, and no work.
  works(agent) { return this.state('AGENT_START_PROCESS', agent) === 'Busy' && !this.value('AGENT_START_PROCESS', 'CLEAR_SELECTION', agent); }
  at(name, agent = MOUNT) { return this.props.get(`${agent}.${name}`)?.at; }  // when INDIGO last spoke of it
  // When it last gave a value: some milliseconds after each raw picture it says of the same property that the next one is being taken.
  given(name, agent = MOUNT) { return this.props.get(`${agent}.${name}`)?.given; }
  // When it was last Busy for the first moment, and when its state last changed; nothing when that was not since we listen. A page that draws may miss a short one.
  began(name, agent = MOUNT) { return this.props.get(`${agent}.${name}`)?.began; }
  turned(name, agent = MOUNT) { return this.props.get(`${agent}.${name}`)?.turned; }
}

const SILENCE = 1000;  // ms after which we ask whether somebody is there
const ANSWER = 2000;   // ms that INDIGO has to answer: it takes 11 for its whole state

export class Indigo {
  mirror = new Mirror();
  live = false;        // the mirror is whole and what it says is of now
  stopping = null;     // when a STOP was given that INDIGO has not confirmed yet, or null
  alone = false;       // INDIGO may be there, but the keeper is not: nothing can be ordered but STOP
  refusal = null;      // why the keeper did not let the last order pass, or null
  complaints = [];     // what INDIGO said to people since the last order about something that does not go well: [device, words, when]
  #sockets = new Set();
  #more = new Set();   // devices that a page speaks to itself, without an agent
  #ws = null;
  #heard = 0;          // when INDIGO last said something
  #asked = 0;          // when we asked it something that it always answers, or 0: only then its silence means something
  #waiting = new Set();

  name = Math.random().toString(36).slice(2);  // of this phone: the keeper knows it by that

  constructor(url, changed) {
    this.url = url;
    this.changed = changed;
    setInterval(() => this.#watch(), 500);
    this.open();
  }

  // A new connection. The old one stays until the new one has the whole state: a STOP goes out on both.
  open() {
    const ws = this.#ws = new WebSocket(this.url), mirror = new Mirror();
    this.live = false;
    this.#asked = performance.now();
    for (const old of this.#sockets) if (old.readyState !== WebSocket.OPEN) old.close();
    this.#sockets.add(ws);
    ws.onopen = () => {
      if (this.stopping !== null) this.#halt.orders.forEach(o => ws.send(o));
      ws.send(order(KEEPER, 'PHONE', { ID: this.name }));
      [...STATE, ...[...this.#more].map(state)].forEach(o => ws.send(o));
      ws.send(HELLO);  // answered after the state: when it comes, the state is whole
    };
    ws.onmessage = ({ data }) => {
      const message = JSON.parse(data), [kind, body] = Object.entries(message)[0];
      if (this.#confirms(kind, body)) this.stopping = null;
      if (ws !== this.#ws) return;
      this.#heard = performance.now();
      this.#asked = 0;
      if (message.message) { if (['ALERT', 'BUSY'].includes(message.name)) this.#complain(message.device, message.message); return; }
      if (body.message && body.state === 'Alert') this.#complain(body.device, body.message);
      mirror.apply(message);
      if (body.name === 'REFUSED' && kind.startsWith('set')) this.refusal = JSON.parse(mirror.value('REFUSED', 'NO', KEEPER));
      if (body.device === 'Server' && !this.live) {
        this.mirror = mirror;
        this.live = true;
        this.alone = false;
        for (const old of this.#sockets) if (old !== ws) old.close();
      }
      this.#tell();
    };
    ws.onclose = () => {
      this.#sockets.delete(ws);
      if (ws !== this.#ws) return;
      this.live = false;
      this.#tell();
      fetch('/keeper', { cache: 'no-store' }).then(({ status }) => { this.alone = status >= 500; this.#tell(); }, () => { this.alone = false; });
      setTimeout(() => ws === this.#ws && this.open(), 500);
    };
    this.#tell();
  }

  // The page goes out of sight: from now on nobody knows how old the mirror is.
  sleep() {
    this.live = false;
    this.#tell();
  }

  // Everything stands still, the mount before all the rest. Nothing may come before the first line of this: it is called
  // from the finger's own event. It goes out twice: here, and past the keeper straight to the brake inside INDIGO, which knows by the
  // name that both are one (drivers/aux_brake).
  stop() {
    const ID = `${this.name}-${Date.now()}`;
    this.#send(this.mirror.state('STOP', BRAKE) ? [order(BRAKE, 'STOP', { ID })] : [ABORT, STILL, ...OTHERS], ID);
  }

  // Only the movement ends, for another order that comes after it.
  abort() { this.#send([ABORT]); }

  #halt = { orders: [] };  // the last of the two, for a new connection, and its name
  #complain(...said) { this.complaints = [...this.complaints, [...said, Date.now()]].slice(-9); }  // some are said again and again
  #send(orders, name) {
    this.tell(...orders);
    this.#halt = { orders, name };
    this.stopping = performance.now();
    this.#post();
    this.#tell();
  }
  // The brake says the name of the STOP that it has done; the mount alone says only that something has ended.
  #confirms(kind, { device, name, items = [] }) {
    const halt = this.#halt;
    return halt.orders[0] === ABORT ? kind === 'setSwitchVector' && name === 'AGENT_ABORT_PROCESS' && device === MOUNT
      : device === BRAKE && name === 'STOP' && items.some(i => i.name === 'ID' && i.value === halt.name);
  }
  #post() {
    const halt = this.#halt;
    if (halt.name) fetch('/stop', { method: 'POST', headers: { 'X-Stop': halt.name }, keepalive: true }).then(answer => {
      if (!answer.ok || halt !== this.#halt) return;
      this.stopping = null;
      this.#tell();
    }, () => {});
  }

  // From now on the mirror has this device too.
  know(device) {
    if (this.#more.has(device)) return;
    this.#more.add(device);
    this.tell(state(device));
  }

  said(agent) { return this.complaints.filter(([device]) => device === agent).map(([, words]) => words); }

  // Before an order goes how many STOPs we know of: one from before a STOP does nothing when it arrives after it.
  // What he has ordered once and goes in several steps says with each how many there were when he pressed: `knew`.
  change(name, items, agent = MOUNT, knew = this.stops()) {
    this.complaints = [];
    this.refusal = null;
    if (!this.live) return;
    if (knew !== undefined) this.#ws.send(order(BRAKE, 'KNOWS', { STOPS: knew }));
    this.#ws.send(order(agent, name, items));
  }
  stops() { return this.mirror.value('STOPS', 'COUNT', BRAKE); }

  // An order that must arrive also when nobody knows how things are: on every connection that is open.
  tell(...orders) {
    for (const ws of this.#sockets) if (ws.readyState === WebSocket.OPEN) orders.forEach(o => ws.send(o));
  }

  // INDIGO does not answer an order that it refuses: whoever gives one waits here, with a limit.
  // True as soon as the condition holds, false when the time is over.
  until(condition, seconds) {
    return new Promise(done => {
      const look = late => {
        const good = this.live && condition(this.mirror);
        if (!good && !late) return;
        this.#waiting.delete(look);
        clearTimeout(end);
        done(Boolean(good));
      };
      const end = setTimeout(look, seconds * 1000, true);
      this.#waiting.add(look);
      look();
    });
  }

  #tell() {
    for (const look of [...this.#waiting]) look();
    this.changed();
  }

  #watch() {
    const now = performance.now();
    // A STOP that is not confirmed within a second goes out again, on a new connection.
    if (this.stopping !== null && now - this.stopping > 1000 && this.#ws.readyState !== WebSocket.CONNECTING) {
      this.stopping = now;
      this.#post();
      this.open();
    } else if (this.#asked) {
      if (now - this.#asked > ANSWER) this.open();
    } else if (now - this.#heard > SILENCE && this.#ws.readyState === WebSocket.OPEN) {
      this.#asked = now;
      this.#ws.send(HELLO);
    }
  }
}
