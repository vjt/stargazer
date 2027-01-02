// The page: what he sees and what he can press. It holds no state of the telescope: it draws, again and
// again, what the mirror of INDIGO says now. Orders to INDIGO are at the end of the first part. What may not be is not decided here: the keeper
// on the telescope judges every order, stops what goes too far, and says why (keeper/keeper.js).
import { Indigo, KEEPER, MOUNT, order } from './indigo.js';
import { refusal, distance, horizon, sidereal, sun, today } from './guard.js';
import { mount as mountIn, site as siteIn, east } from './mount.js';
import { crosses, goal as goalOf } from './reach.js';
import { text, kind, key, names, called, famous } from './text.js';
import { best } from './best.js';
import { calibration } from './calibration.js';
import { awake, button, caret, h, keys, put } from './parts.js';
import { devices } from './devices.js';
import { guiding } from './guide.js';
import { moving } from './move.js';
import { pictures } from './pictures.js';
import { polar } from './pole.js';
import { setups } from './setups.js';

const $ = id => document.getElementById(id);

// ---- STOP comes first: nothing that breaks further down can take it away

let took = null;  // ms from the finger to the order gone out, and to the answer of INDIGO: the menu shows them
const indigo = new Indigo(location.origin.replace(/^http/, 'ws') + '/', () => draw());
$('stop').disabled = false;
$('stop').addEventListener('touchstart', stop, { passive: true });  // not pointerdown: while another finger scrolls a page there is none (measured)
$('stop').addEventListener('pointerdown', e => e.pointerType === 'mouse' && stop(e));
$('stop').addEventListener('click', e => e.detail || stop(e));  // a keyboard, or a voice that presses for him

function stop(event) {
  indigo.stop();
  took = [performance.now() - event.timeStamp];
  indigo.until(() => indigo.stopping === null, 10).then(good => { if (good) took[1] = performance.now() - event.timeStamp; });
  note = '';
  question = null;
  $('stop').classList.add('sent');
  setTimeout(() => $('stop').classList.remove('sent'), 400);
  indigo.until(() => !mount().moving && !mount().tracking && !guide.now().busy, 5).then(good => { stopFailed = !good; draw(); });
  hand.drop();
  axle.end();
  app.evening.end();
}

// ---- what is remembered on this phone

const saved = JSON.parse(localStorage.stargazer || '{}');  // site, day, awake, goal
indigo.name = localStorage.phone ||= indigo.name;  // also when it wakes up
const save = changes => { Object.assign(saved, changes); localStorage.stargazer = JSON.stringify(saved); draw(); };

let chosen = null;       // the object under his eyes: { id, names, type, ra, dec, mag, size }
let note = '';           // what did not happen, until he does something else
let asking = '';         // an order on its way that INDIGO has not taken yet
let stopFailed = false;
let question = null;     // what must be asked once: { yes, act } before an order that ends the pictures, { sure } before the park and after it, { off } before switching off
let canOff = false;      // the machine on the telescope has a door for it: the simulators have none
let safe = null;         // where this same app is on https: { names, ca }, the names of the certificate. Only looked for when this page is not: then a phone gives no GPS
let offAt = null;        // when it said that it switches itself off, or null
let lost = '';            // what he answered about a mount that does not know where it looks: 'star', 'skip', or nothing yet
let clock = null;        // seconds by which INDIGO's machine is ahead of this phone
let sky = null, skyState = text.loadingSky, following = true, planets = [];

// ---- what the mirror says, in the words of this page

const m = () => indigo.mirror;
// INDIGO calls a device after its driver, and one driver is for many mounts. The mount says its own name once it is connected: from then on that one.
function nameOf(name) {
  const model = m().value('MOUNT_INFO', 'MODEL'), list = m().items('FILTER_MOUNT_LIST');
  if (list[name]?.value && model && model !== 'Unknown' && saved.models?.[name] !== model) save({ models: { ...saved.models, [name]: model } });
  const driver = Object.keys(saved.models || {}).find(d => name.startsWith(d));  // the guider of a mount has its name and a word more
  return driver ? saved.models[driver] : name;
}

// What the keeper says, as it is, or null: some of it is JSON.
const keeper = (name, item) => { const said = m().value(name, item, KEEPER); return said ? JSON.parse(said) : null; };
// How many degrees each axis is away from home (reach.js), or null.
const axes = () => keeper('AXES', 'AT');
const limits = () => ({ marks: keeper('MARKS', 'LIST') || [], before: m().value('LIMITS', 'BEFORE', KEEPER), broken: m().value('SETTINGS', 'NO', KEEPER) === 'broken' });
// When what it follows will be stopped, and why: { when, why }, or null.
const until = () => { const when = m().value('UNTIL', 'WHEN', KEEPER); return when ? { when: new Date(when), why: m().value('UNTIL', 'WHY', KEEPER) } : null; };
// Why the keeper has stopped it, in words, or nothing.
const stopped = () => { const no = keeper('STOPPED', 'NO'); return no ? text.keeper.stopped(no) : ''; };

function mount() { return mountIn(m(), indigo.live); }
// The site is the one that INDIGO has: the mount works with that. This phone only fills it when it is empty.
function site(name) { return indigo.live ? siteIn(m(), name) : null; }

// The lowest height is one for all phones, on the telescope.
const lowest = () => m().value('LIMITS', 'LOWEST', KEEPER) ?? 0;

const height = (at, when = new Date()) => horizon(today(at, when), site(), when);
const same = (a, b, within = 0.1) => Boolean(a && b) && distance(a, b) < within;
const title = o => o.names[0];
const goalName = goal => same(saved.goal, goal) ? title(saved.goal) : goal ? text.coords(goal, true) : text.somewhere;

// ---- orders. INDIGO is silent when it refuses, so each one has its own limit, and says what did not happen

async function ask(words, act, done, seconds, failure) {
  note = '';
  asking = words;
  draw();
  act();
  await indigo.until(() => indigo.refusal || done(m()), seconds);
  const good = !indigo.refusal && indigo.live && done(m());
  asking = '';
  if (indigo.refusal) { note = refused(indigo.refusal); indigo.refusal = null; }
  else if (!good) note = [failure, indigo.complaints[0] && text.failed.says(indigo.complaints[0][1])].filter(Boolean).join(' ');
  draw();
  return good;
}

const connect = name => ask(text.connecting, () => indigo.change('FILTER_MOUNT_LIST', { [name]: true }), () => mount().connected, 15, text.failed.connect);

function setSite({ lat, lon, elevation = 0 }) {
  save({ site: { lat, lon, elevation } });
  const there = where => same2(site(where), lat, lon);
  return ask(text.asking, () => indigo.change('GEOGRAPHIC_COORDINATES', { LATITUDE: lat, LONGITUDE: lon, ELEVATION: elevation }),
    () => there('GEOGRAPHIC_COORDINATES') && (!mount().connected || there('MOUNT_GEOGRAPHIC_COORDINATES')), 3, text.failed.site);
}
const same2 = (s, lat, lon) => Boolean(s) && Math.abs(s.lat - lat) < 0.001 && Math.abs(east(s.lon - lon)) < 0.001;

function askGps() {
  if (safe) return open('safe');
  note = '';
  asking = text.gpsWait;
  draw();
  navigator.geolocation.getCurrentPosition(
    ({ coords: c }) => setSite({ lat: c.latitude, lon: c.longitude, elevation: Math.round(c.altitude || 0) }),
    error => { asking = ''; note = error.code === 1 ? text.failed.gpsDenied : text.failed.gps; draw(); },
    { enableHighAccuracy: true, timeout: 20000, maximumAge: 60000 });
}

// INDIGO drops an order that comes while another one runs, and pictures and guiding make no sense once the telescope moves:
// all of it ends before. The mount's agent aborts a guider that has ended some milliseconds ago, and INDIGO keeps that abort for the next guiding, which
// fails at once (docs/findings.md): so we wait until the guider has told it that it has ended.
async function free() {
  if (mount().moving) indigo.abort();
  guide.end();
  app.evening.end();
  photos.end();
  if (await indigo.until(() => !mount().moving && !guide.now().busy && !m().value('ABORT_RELATED_PROCESS', 'GUIDER') && !photos.now().busy, 5)) return true;
  note = text.failed.busy;
  draw();
}

// True when nothing is lost by moving, or when he has already said that it does not matter.
function may(sure, yes, act) {
  question = !sure && photos.now().running ? { yes, act } : null;
  draw();
  return !question;
}

const refused = no => text.refused[no.why](no);

// Why the telescope cannot be there, or null: what it would look at, and what the tube would hit. Only for the lists, that nobody chooses in vain:
// whether it goes there says the keeper.
const bars = target => refusal(target, site(), new Date(), lowest()) || axes() && crosses(axes(), goalOf(target, sidereal(site().lon, new Date())), limits().marks, limits().before);

// What the keeper says of a goto, or of the park, from where it is now: { no, first }, or null while it has not answered. When only the way is wrong,
// `first` is a famous place from which it is allowed. It is asked again when something of it has changed. A planet is a little farther each second, and
// the mount that stands still too: as long as the same is written here with fewer digits, it is the same question.
let judged = {};
const roughly = at => at?.ra === undefined ? at : [at.ra.toFixed(2), at.dec.toFixed(1)];
function judge(target, now = mount()) {
  const who = target.id ?? String(roughly(target));
  const what = [who, roughly(target), roughly(now.at), now.side, now.moving, now.parked, lowest(), JSON.stringify(limits()), indigo.live, Math.floor(Date.now() / 60000)].join();
  if (judged.what !== what) {
    const places = [...planets, ...catalogue].filter(o => o.famous), TARGET = target === PARK ? PARK : JSON.stringify([target.ra, target.dec]);
    judged = { what, who, places, TARGET, asked: Date.now(), answer: null, before: judged.who === who ? judged.answer || judged.before : null };
    indigo.tell(order(KEEPER, 'ASK', { TARGET, PLACES: JSON.stringify(places.map(o => [o.ra, o.dec])) }));
  }
  const { TARGET, places, asked } = judged;
  if (!judged.answer && m().value('MAY', 'TARGET', KEEPER) === TARGET && m().at('MAY', KEEPER) >= asked) judged.answer = { no: keeper('MAY', 'NO'), first: places[m().value('MAY', 'FIRST', KEEPER)] };
  return judged.answer;
}
const PARK = 'PARK';
// The same for the card, which does not change while the same is asked again: until the answer comes it says the one before. Without one, and while the
// mount moves, or nobody knows where it is and the keeper has no way to judge, only the place itself counts.
function against(target, now) {
  const said = now.known && !now.moving && (judge(target, now) || judged.before);
  if (said) return said;
  const no = bars(target);
  return no && { no };
}
const barWords = ({ no, first }) => [refused(no), no.way && (first ? text.refused.via(title(first)) : text.refused.noVia)].filter(Boolean).join(' ');
// Before anything ends for it, the pictures too: true when the keeper would let it go. Otherwise it says why not.
async function lets(target) {
  await indigo.until(() => judge(target), 2);
  const answer = judge(target);
  if (answer && !answer.no) return true;
  note = answer ? barWords(answer) : text.failed.go;
  draw();
}

async function go(target, sure, knew = indigo.stops()) {
  if (mount().parked) return unpark();
  if (!mount().moving && !await lets(target)) return;
  if (!may(sure, text.pictures.loseGo, () => go(target, true))) return;
  if (!sure && app.evening.asks()) {
    question = { darks: () => go(target, true) };
    return draw();
  }
  stopFailed = false;
  if (!await free()) return;
  save({ goal: target });
  sky?.({ follow: true });
  return ask(text.asking, () => {
    // The keeper sends the order to follow the stars with it: a phone may sleep before it arrives.
    indigo.change('AGENT_MOUNT_EQUATORIAL_COORDINATES', { RA: target.ra, DEC: target.dec }, MOUNT, knew);
    indigo.change('AGENT_START_PROCESS', { SLEW: true }, MOUNT, knew);
  }, () => mount().moving || same(mount().at, target), 3, text.failed.go);
}

// The mount does not know where it looks when it is switched on: he brings it on a star by hand, and tells it which one.
function align(star) {
  question = null;
  save({ goal: star });
  return learn(star);
}
function learn(star, knew = indigo.stops()) {
  stopFailed = false;
  let began = false;  // when it was nearly right before, only this tells that it has learned
  return ask(text.asking, () => {
    indigo.change('AGENT_MOUNT_EQUATORIAL_COORDINATES', { RA: star.ra, DEC: star.dec }, MOUNT, knew);
    indigo.change('AGENT_START_PROCESS', { SYNC: true }, MOUNT, knew);
  }, () => {
    const state = m().state('AGENT_START_PROCESS');
    began ||= state === 'Busy';
    return began && state === 'Ok' && same(mount().at, star);
  }, 5, text.align.failed).then(good => {
    if (good) indigo.change('MOUNT_TRACKING', { ON: true }, MOUNT, knew);
    return good;
  });
}

// The same with a button of the controller, his eye at the eyepiece: nobody asks him again, so the page says before which star it is.
const centred = now => chosen || (same(saved.goal, now.goal) ? saved.goal : null);
function here() {
  if (asking) return;
  const now = mount(), star = centred(now);
  const no = !now.connected ? text.noMount : now.parked || now.parking ? text.move.parked : now.moving ? text.align.moves : busyWords() ? text.move.busy : !star ? text.align.which : '';
  if (no) return app.say(no);
  align(star).then(good => good && app.say(text.align.learned(title(star))));
}
function padWords(now = mount()) {
  const star = hand.pad() && now.connected && !now.parked && !busyWords() && centred(now);
  return star ? text.align.pad(title(star)) : '';
}

// The other way: he has turned it to the pole with the weights down, where every evening begins.
const home = () => {
  const before = m().at('MOUNT_HOME_SET');  // it is Ok already now: only a new word of the mount is an answer
  return ask(text.asking, () => indigo.change('MOUNT_HOME_SET', { CURRENT: true }),
    () => m().at('MOUNT_HOME_SET') !== before && m().state('MOUNT_HOME_SET') === 'Ok' && mount().known, 5, text.lost.failed);
};
const out = () => ask(text.asking, () => indigo.change('MOUNT_PARK', { UNPARKED: true }), () => m().value('MOUNT_PARK', 'UNPARKED') && m().state('MOUNT_PARK') === 'Ok', 10, text.failed.unpark);
// A StarGO that has just been switched on says that it is parked, and does not know where it looks. Its home takes it out of the park; before a star,
// and before he moves it by hand, the app does. That it then follows the stars nobody has asked for: the brake ends it.
const answer = async what => {
  if (mount().parked && !await out()) return;
  lost = what;
  draw();
};

// Both ask, always. When pictures would be lost the question of the pictures is enough.
async function park(sure) {
  open(null);
  if (!sure) {
    question = { yes: text.pictures.losePark, act: () => park(true), sure: text.parkSure, still: () => mount().connected && !mount().parked && !mount().parking };
    return draw();
  }
  question = null;
  chosen = null;
  sky?.({ find: null, follow: true });
  stopFailed = false;
  if (!mount().moving && !await lets(PARK)) return;
  if (await free()) ask(text.asking, () => indigo.change('AGENT_START_PROCESS', { PARK: true }), () => mount().parking || mount().parked, 3, text.failed.park);
}

// It stands where it was parked, at the pole with the weights down, and from there the mount counts again. This is the only way out: a goto
// would leave the park by itself, without a question.
async function unpark(sure) {
  open(null);
  if (!sure) {
    question = { act: () => unpark(true), sure: text.unparkSure, still: () => mount().parked };
    return draw();
  }
  question = null;
  if (!await out()) return;
  if (m().state('MOUNT_HOME_SET')) await home();
}

// He has led it by hand to where the evening begins, and there it is parked: from here the mount counts again. That is the only place for a park,
// because out of the park the mount is told that it stands at the pole with the weights down.
async function parkHere(sure) {
  open(null);
  const may = () => mount().connected && !mount().parked && !mount().moving;
  if (!sure) {
    question = { act: () => parkHere(true), sure: text.hereSure, still: may };
    return draw();
  }
  question = null;
  if (may() && await free() && await home()) ask(text.asking, () => indigo.change('AGENT_START_PROCESS', { PARK: true }), () => mount().parked, 10, text.failed.park);
}

// Everything stands still, then the machine on the telescope switches itself off. Pictures and guiding that do not end in time do not keep
// it on; a mount that still moves does, because afterwards nobody could stop it.
const OFF = 20;  // seconds from its answer until the disks are closed: docs/app.md
async function switchOff() {
  question = null;
  stopFailed = false;
  note = '';
  asking = text.asking;  // the telescope gives STOP first, and answers when the mount stands still and the last picture is written
  draw();
  const answer = await fetch('/off', { method: 'POST' }).catch(() => null);
  asking = '';
  if (answer?.status === 204) offAt = Date.now(); else note = answer?.status === 409 ? text.off.moves : text.off.failed;
  draw();
}

function offCard(now) {
  const left = offAt && OFF - (Date.now() - offAt) / 1000;
  if (offAt && left <= 0 && indigo.live) {  // it is on again, or it never went
    offAt = null;
  } else if (offAt) {
    return left > 0 ? { title: text.off.going, left: `${Math.ceil(left)} s`, lines: [text.off.wait] } : { title: text.off.done, lines: [text.off.doneText] };
  }
  if (!question?.off) return null;
  const { running, frame, frames } = photos.now();
  return { title: text.off.ask, lines: [text.off.askText, running && text.off.lose(frame, frames), now.connected && !now.parked && text.off.place],
           acts: [[text.off.yes, switchOff], [text.off.stay, () => { question = null; draw(); }, true]] };
}

// ---- guiding and pictures, each with a page of its own. This is all that they know of the rest

const app = {
  indigo, mount, site, saved, save, ask, draw, here, padWords, nameOf, axes, limits, refused, stopped,
  parkHere: () => m().state('MOUNT_HOME_SET') && (() => parkHere()),
  asking: () => asking, note: () => note, say: words => { note = words; draw(); },
  where: () => { const { at } = mount(); return at && site() ? text.aim(height(at)) : ''; },
  learn, go, goal: () => same(saved.goal, mount().goal) ? saved.goal : null,
  goalName: () => goalName(mount().goal),
  goalCode: () => same(saved.goal, mount().goal) ? (code(saved.goal) || title(saved.goal)).normalize('NFD').replace(/[^A-Za-z0-9]/g, '') : '',
  type: (label, unit, value, done) => { const back = page; open('number'); typing = { label, unit, done, back }; typed = String(value).replace('.', ','); },
  write: (label, value, done) => { const back = page; open('words'); typing = { label, done, back }; typed = value || ''; at = typed.length; capitals = typed ? 0 : 1; draw(); },
  open, choose, title, about, height, worthy: () => [...planets, ...catalogue].filter(o => o.fame),
  may: target => { const no = !mount().connected ? { why: 'mount' } : bars(target); return no ? refused(no) : ''; },
  goTo: target => { choose(target); go(target); },
  tabs: here => h('div', { className: 'tabs' }, ...WORK.map(id => button(text[id].open, () => page === id || open(id), id === here ? 'chosen' : ''))),
};
const WORK = ['move', 'guide', 'pictures'];
const gear = devices(app), guide = guiding(app, gear), photos = pictures(app, gear, guide), hand = moving(app);
app.evening = calibration(app, photos);
const axle = polar(app, hand);
const kit = setups(app, gear), night = best(app, { ...kit, now: () => turned(kit.now()) });

// ---- drawing the page

function draw() {
  if (!draw.waits) requestAnimationFrame(drawNow);
  draw.waits = true;
}

function drawNow() {
  draw.waits = false;
  const now = mount();
  document.documentElement.classList.toggle('day', Boolean(saved.day));
  awake('open', Boolean(saved.awake));
  awake('focus', page === 'guide' && guide.now().looks);  // both hands are at the telescope

  const state = !indigo.live ? text.silent : !now.connected ? text.noMount : now.parking ? text.parking : now.moving ? text.moving
    : now.parked ? text.parked : busyWords() || (now.tracking ? text.tracking : text.still);
  put($('state'), state, s => s);
  put($('aim'), now.at && site() ? text.aim(height(now.at)) : '', s => s);
  put($('coords'), now.at ? text.coords(now.at) : '', s => s);

  const alarm = alarmWords(now);
  $('alarm').hidden = !alarm;
  put($('alarm'), alarm, s => s);

  // Who commands, on every page: only one phone does.
  const other = m().value('COMMAND', 'OTHER', KEEPER);
  $('other').hidden = !(indigo.live && other);
  put($('other').firstChild, text.keeper.other, s => s);
  put($('other').lastChild, text.keeper.take, s => s);

  // The keeper, or INDIGO, was not there: on every phone, until somebody has read it on one of them.
  const fell = keeper('ALERTS', 'LIST')?.[0];
  $('fell').hidden = !fell;
  put($('fell'), fell, () => fell && [h('p', {}, text.keeper.fell(fell)), h('button', { onclick: () => indigo.change('READ', { ID: fell.id }, KEEPER) }, text.keeper.read)]);

  const { over, title, left, lines = [], acts = [], shut } = card(now);
  $('shut').hidden = !shut;
  put($('words'), [over, title, left, lines, note], () => [over && h('p', {}, over), h('h1', {}, title), left && h('div', {}, h('b', { className: 'big' }, left), ' ' + text.left),
    ...lines.filter(Boolean).map(l => h('p', {}, l)), note && h('p', { className: 'loud' }, note)]);
  put($('acts'), [asking, now.mounts, ...acts.map(([label, , main]) => [label, main])], () =>
    acts.map(([label, act, main]) => h('button', { className: main ? 'main' : '', disabled: Boolean(asking), onclick: act }, label)));

  $('stop').classList.toggle('calm', now.connected && !now.moving);
  $('sky').classList.toggle('nowhere', !told.site);  // the sky of a place that nobody gave would be a lie

  $('center').hidden = skyState || following || !now.at;
  put($('view'), !skyState && told.site && view ? text.view(view, indigo.live && kit.now().away) : '', s => s);
  if (sky) tellSky(now);
  photos.watch();
  app.evening.watch();
  kit.watch();
  hand.watch();
  drawPage();
}

// "Guida, foto 3 di 20"
function busyWords() {
  const p = photos.now();
  const words = [guide.now().running && !guide.now().gone && text.guide.open, p.running && text.pictures.count(p.frame, p.frames)].filter(Boolean).join(', ').toLowerCase();
  return words && words[0].toUpperCase() + words.slice(1);
}

const WARNING = 15;  // minutes: time to come out and stop it
function alarmWords(now) {
  if (indigo.stopping !== null && !indigo.live) return text.alarm.stopWaiting;
  if (indigo.stopping !== null && performance.now() - indigo.stopping > 500) return text.alarm.stopSent;
  if (stopFailed && (now.moving || now.tracking)) return text.alarm.stopFailed;
  const settings = m().value('SETTINGS', 'NO', KEEPER), end = until();
  if (settings) return text.keeper[settings];
  if (end && end.when - Date.now() < WARNING * 60000) return text.alarm[end.why](end.when, lowest());
  if (stopped() && !now.moving) return stopped();
  if (indigo.refusal && indigo.refusal.why !== 'other') return refused(indigo.refusal);  // of an order that nobody waits for. Who commands is said below
  if (photos.now().failed) return text.pictures.alarm;
  if (guide.now().gone) return text.guide.gone;
  if (guide.now().broke && photos.now().running) return text.guide.stopped;
  if (guide.now().lost && page !== 'guide') return text.guide.alarm;
  if (indigo.live && clock !== null && Math.abs(clock) > 5) return text.alarm.clock(clock);
  if (indigo.live && hand.deaf()) return text.move.deaf;
  return '';
}

let movedLast = false;  // it was moving when we last heard of it
function card(now) {
  const off = offCard(now);
  if (off) return off;
  if (!indigo.live) return { title: text.looking, lines: [indigo.alone ? text.keeper.none : movedLast ? text.lookingMoving : text.lookingText] };
  movedLast = now.moving;
  if (question?.still && !question.still()) question = null;  // somebody else has done it
  // Before the mount: when it is connected INDIGO gives it the sidereal time of this place.
  if (!site()) return { title: text.where, lines: [asking || text.whereText], acts: [[text.gps, askGps, true], [text.type, () => open('site')]] };
  if (!now.connected) {
    const { mounts } = now, one = mounts.length === 1;
    return { title: text.noMount, lines: [!mounts.length ? text.noneText : one ? text.connectText : text.chooseText, mounts.length && text.hereNow(site())],
             acts: [...mounts.map(({ name }) => [one ? asking || text.connect : nameOf(name), () => connect(name), one]), ...(mounts.length ? [[text.gps, askGps]] : [])] };
  }
  if (question?.yes && photos.now().running) {
    const { yes, act } = question, { frame, frames } = photos.now();
    return { title: text.pictures.lose, lines: [text.pictures.loseText(frame, frames)], acts: [[yes, act], [text.pictures.stay, () => { question = null; draw(); }, true]] };
  }
  if (question?.darks) {
    const asks = app.evening.asks(), then = answer => async () => { const act = question.darks; question = null; await answer(); act(); };
    if (asks) return { title: asks.title, lines: asks.lines, acts: [[text.darks.now, () => { question = null; open('darks'); }, true], [text.darks.later, then(asks.later)], ...(asks.enough ? [[text.darks.enough, then(asks.enough)]] : [])] };
  }
  if (question?.sure) {
    const { sure, act } = question;
    return { title: sure.title, lines: [sure.text], acts: [[sure.yes, act], [sure.no, () => { question = null; draw(); }, true]] };
  }
  if (!now.connected || now.known) lost = '';  // it may have to be asked again the same evening
  if (!now.known && (!lost || now.parked) && !now.moving) {
    return { title: text.lost.ask, lines: [text.lost.askText], acts: [
      ...(m().state('MOUNT_HOME_SET') ? [[asking || text.lost.home, home, true]] : []),
      [text.lost.star, () => answer('star')], [text.lost.skip, () => answer('skip')]] };
  }
  if (question?.align && !now.moving && !now.parked) {
    const star = question.align;
    return { title: text.align.ask(title(star)), lines: [text.align.askText], acts: [[text.align.yes, () => align(star)], [text.align.no, () => { question = null; draw(); }, true]] };
  }
  if (now.byHand && !chosen) return { title: text.move.byHand, lines: [note ? '' : now.known ? heightWords(now.at) : ''], acts: work };
  if (now.moving && !now.byHand && (!chosen || same(chosen, now.goal))) {
    if (now.parking) return { over: text.towards, title: text.towardsPark };  // a StarGO does not say where that is: its target is still the last star
    return { over: text.towards, title: goalName(now.goal), left: now.at && text.degrees(distance(now.at, now.goal)) };
  }
  const short = now.known && !now.moving && !now.parked && same(saved.goal, now.goal) && !same(now.at, now.goal, 0.3)
    && text.stoppedShort(distance(now.at, now.goal));
  if (chosen) {
    const there = !now.moving && !now.parked && same(chosen, now.at, 0.3), bar = !there && against(chosen, now), no = bar?.no && bar.no.why !== 'parked';
    return {
      shut: true, over: there ? text.on : same(chosen, now.goal) && short, title: title(chosen),
      lines: [about(chosen), heightWords(chosen), there ? now.tracking ? follows() : text.offText : no ? barWords(bar) : daylight() && text.sunUp, there && photos.ended(), there && photos.ended() && app.evening.says(), padWords(now)],
      acts: [...(there && now.tracking ? [...work, ...alignment(chosen, now)] : no ? bar.first ? [[title(bar.first), () => choose(bar.first), true]] : [] : now.parked ? leave() : [...(now.known ? [[asking || text.go, () => go(chosen), true]] : []), ...alignment(chosen, now)]),
        [text.object.open, () => night.openObject(chosen)]],
    };
  }
  if (!now.parked && same(saved.goal, now.at, 0.3)) return { over: text.on, title: title(saved.goal), lines: [heightWords(now.at), now.tracking ? follows() : text.offText, photos.ended(), photos.ended() && app.evening.says()], acts: now.tracking ? [...work, ...alignment(saved.goal, now)] : [] };
  if (!now.known) {
    return lost === 'star' ? { title: text.lost.findStar, lines: [text.lost.findStarText], acts: work }
      : { title: text.lost.skipped, lines: [text.lost.skippedText], acts: [...work, [text.lost.tell, () => { lost = ''; draw(); }]] };
  }
  if (short) return { over: short, title: title(saved.goal), lines: [text.startText, padWords(now)] };
  return { title: text.start, lines: [skyState || text.startText],
           acts: [[text.best.open, () => open('best'), !now.parked], ...(now.parked ? leave() : now.tracking ? work : [])] };
}

const leave = () => [[asking || text.unpark, () => unpark(), true]];
const work = WORK.map(id => [text[id].open, () => open(id)]);
// Also when it is there: the last little that he has corrected by hand is worth telling.
const alignment = (star, now) => now.moving || now.parked || busyWords() ? [] : [[text.align.open, () => { question = { align: star }; draw(); }, !now.known]];
const daylight = () => horizon(sun(new Date()), site(), new Date()).altitude > 0;

// "Lo segue. Sotto i 15° alle 23:40."
function follows() {
  const end = until();
  return [text.onText, end && text.until[end.why](end.when, lowest())].filter(Boolean).join(' ');
}

function heightWords(at) {
  const h = height(at);
  return text.height(h, height(at, new Date(Date.now() + 60000)).altitude > h.altitude);
}

const code = o => o.names.find(n => /^(M|NGC|IC) \d+$/.test(n));

// "M 31 · galassia · largo 3°"
function about(o, wide = true) {
  return [code(o) !== title(o) && code(o), kind(o.type), wide && o.size >= 1 && text.size(o.size)].filter(Boolean).join(' · ');
}

// What our own files say of an object, besides what the sky says. The pictures and those files go by its key.
let facts = {};
const know = o => { const k = key(o.names); return { ...o, ...facts[k], key: k }; };

// ---- the sky

const WONDER = 60000;  // for each minute of arc that a planet is wide: with this Jupiter is worth as much as the most famous nebulae (night.js)
let told = {}, view = null;  // what the sky was told, and what it says of where he looks
// How the camera is turned, when a picture has said it: it stays so until he turns it by hand.
const turned = sees => sees.camera && saved.lens?.camera === sees.title ? { ...sees, turn: saved.lens.turn } : sees;
function tellSky(now) {
  const news = { site: site(), telescope: now.at && { ...now.at, moving: now.moving }, night: !saved.day, frame: turned(kit.now()) };
  for (const [name, value] of Object.entries(news)) {
    const key = JSON.stringify(value);
    if (told[name] === key || name === 'site' && !value) continue;
    told[name] = key;
    sky({ [name]: value });
  }
  if (!told.pictures && (told.pictures = night.around(catalogue))) sky({ pictures: told.pictures });
}

function hearSky(message) {
  if (message.ready) skyState = '';
  if (message.again) {  // a new sky, which knows nothing yet: tellSky says the rest
    skyState = text.loadingSky;
    told = {};
    if (chosen) sky({ find: chosen, ...(following && { follow: true }) });
    else following = true;  // where he had turned it is lost with the old one
  }
  if (message.planets) planets = message.planets.map(o => ({ ...know(o), names: called(o.names, o.type), famous: true, fame: o.id !== 'Sun' && o.size && WONDER * o.size })).sort((a, b) => a.mag - b.mag);
  if ('follow' in message) following = message.follow;
  if (message.view) ({ view } = message);
  if ('picked' in message) {
    const { picked } = message;
    if (!picked || !chosen || !same(picked, chosen, 1)) note = '';
    chosen = picked && { ...know(picked), names: called(picked.names, picked.type) };
  }
  if (message.failed) {
    console.error('sky:', message.failed);
    if (skyState) skyState = text.noSky;  // it never came to be ready
  }
  draw();
}

// An object, or null: nothing is chosen any more.
function choose(object) {
  chosen = object;
  note = '';
  question = null;
  sky?.({ find: object });
  open(null);
}

// ---- the pages over the sky

let page = null, trail = [], downs = {}, typed = '', field = 'lat', places = {}, typing = {};
let at = 0, capitals = 0;  // in a name: how many letters stand before the caret, and whether capitals come: 1 for one letter, 2 until he says otherwise
const FIRST = ['search', 'menu'], BESIDE = [...WORK, 'flats', 'darks'];  // FIRST: nothing is under them. BESIDE: one takes the place of the other

// `trail`: the pages through which he came here, this one the last. A page that is in it already is the way back, to where he had scrolled it. null: the sky.
function open(name) {
  if (page === 'pole') axle.end();  // it would go on turning, and nobody would see it
  const back = trail.indexOf(name);
  if (page) downs[page] = scrolls()?.scrollTop;
  if (back < 0) delete downs[name];
  trail = !name ? [] : FIRST.includes(name) ? [name] : back >= 0 ? trail.slice(0, back + 1) : [...(BESIDE.includes(name) && BESIDE.includes(page) ? trail.slice(0, -1) : trail), name];
  page = trail.at(-1) || null;
  typed = '';
  if (page === 'site') { const s = saved.site || site(); places = s ? { lat: String(+s.lat.toFixed(4)), lon: String(+s.lon.toFixed(4)) } : { lat: '', lon: '' }; field = 'lat'; }
  $('sheet').says = null;
  draw();
}

const scrolls = () => $('sheet').querySelector('.rows, .list');

// A page that changes while a finger is on it (guiding, pictures) builds its boxes once, and then fills them.
function drawPage() {
  $('page').hidden = !page;
  const home = page ? $('page') : $('low');  // an alarm is seen on every page
  if ($('alarm').parentNode !== home) page ? home.append($('alarm'), $('fell'), $('other')) : home.prepend($('alarm'), $('fell'), $('other'));
  put($('search'), page === 'search' ? text.close : text.search, s => s);
  put($('menu'), trail.length > 1 ? text.back : page && page !== 'search' ? text.close : text.menu, s => s);
  if (!page) return;
  const sheet = $('sheet'), old = sheet.says && scrolls(), down = old ? old.scrollTop : downs[page];
  delete downs[page];
  put(sheet, pages[page].what(), pages[page].build);
  const now = scrolls();
  if (down && now && now !== old) now.scrollTop = down;  // the same page, built again: it stays where he had moved it
  pages[page].fill?.($('sheet'));
}

// The keys where every phone has them: ten in a row, two columns each, and the shorter rows begin further in.
const qwerty = (high = true, shift = []) => ['1234567890', 'QWERTYUIOP', 'ASDFGHJKL', 'ZXCVBNM'].flatMap((row, r) =>
  [...(r === 3 ? shift : []), ...[...(high ? row : row.toLowerCase())].map((k, n) => [k, 2, k, n ? 'auto' : [1, 1, 2, 4][r]])]);

// The name that he writes, and a finger on it: the caret goes after all the letters whose middle lies before the finger, as one reads.
const letters = words => [...words].map(k => h('span', {}, k));
function point({ clientX: x, clientY: y, currentTarget }) {
  at = [...currentTarget.querySelectorAll('span')].map(e => e.getBoundingClientRect()).filter(r => r.bottom < y || r.top <= y && r.left + r.width / 2 < x).length;
  draw();
}

const plain = s => s.normalize('NFD').replace(/[^\p{L}\p{N}]/gu, '').toUpperCase();
let catalogue = [];

function find(words) {
  const all = [...planets, ...catalogue];
  if (!words) return all.filter(o => o.famous && !bars(o)).slice(0, 40);  // brightest first already
  const score = o => Math.min(...o.names.map(n => plain(n) === words ? 0 : plain(n).startsWith(words) ? 1 : n.split(/[\s'’]/).some(w => plain(w).startsWith(words)) ? 2 : 3));
  return all.map(o => [score(o), o]).filter(([s]) => s < 3).sort((a, b) => a[0] - b[0]).slice(0, 40).map(([, o]) => o);
}

const NUMBERS = [['7'], ['8'], ['9'], ['⌫', 1, text.erase], ['4'], ['5'], ['6'], [','], ['1'], ['2'], ['3'], ['0']];

const pages = {
  move: hand.page,
  guide: guide.page,
  pictures: photos.page,
  ...app.evening.pages,
  pole: axle.page,
  ...night.pages, ...kit.pages,
  // A name, for whoever asks for it.
  words: {
    what: () => [typed, at, capitals],
    build: () => [
      h('div', { className: 'fields' }, h('p', {}, typing.label), h('b', { className: 'big name', onclick: point }, ...letters(typed.slice(0, at)), caret(), ...letters(typed.slice(at))), button(text.save, () => { const { done, back } = typing; done(typed.trim()); open(back); }, 'main')),
      keys([...qwerty(capitals > 0, [['⇧⇧⇪'[capitals], 3, text.capitals[capitals], 1]]), ['⌫', 3, text.erase], ['.', 4], [text.space, 12], [',', 4]], 20, k => {
        if ('⇧⇪'.includes(k)) capitals = (capitals + 1) % 3;
        else {
          const before = k === '⌫' ? typed.slice(0, Math.max(0, at - 1)) : typed.slice(0, at) + (k === text.space ? ' ' : k);
          typed = before + typed.slice(at);
          at = before.length;
          if (capitals < 2) capitals = typed ? 0 : 1;
        }
        draw();
      }),
    ],
  },
  // One number, for whoever asks for it: a focal length, how many pictures, how long.
  number: {
    what: () => typed,
    build: () => {
      const back = () => open(typing.back), value = Number(typed.replace(',', '.'));
      const press = k => { typed = k === '⌫' ? typed.slice(0, -1) : typed + k; draw(); };
      return [
        h('div', { className: 'fields' }, h('p', {}, typing.label), h('b', { className: 'big' }, typed, caret(), ` ${typing.unit}`),
          button(text.save, () => { typing.done(value); back(); }, 'main', !(value > 0))),
        keys(NUMBERS, 4, press),
      ];
    },
  },
  // Our own keys: the ones of the phone are white, and they cover STOP.
  search: {
    what: () => [typed, planets.length, catalogue.length, Boolean(site()), lowest(), Math.floor(Date.now() / 60000)],
    build: () => {
      const found = site() ? find(typed) : [];
      return [
        h('div', { className: typed ? 'typed' : 'typed empty' }, typed, caret(), !typed && text.hint),
        !typed && h('div', { className: 'fields first' }, button(text.best.open, () => open('best'), 'main')), !typed && h('h2', {}, text.now),
        h('div', { className: 'list' }, ...found.map(o => {
          const no = bars(o);
          return h('button', { className: no ? 'no' : '', onclick: () => choose(o) }, h('span', {}, title(o), h('small', {}, about(o))), h('span', { className: 'up' }, text.short(height(o).altitude)));
        }), !found.length && h('h2', {}, site() ? text.nothing : text.refused.site())),
        keys([...qwerty(), ['⌫', 3, text.erase]], 20, k => { typed = k === '⌫' ? typed.slice(0, -1) : typed + k; $('sheet').says = null; draw(); }),  // another list, from its top
      ];
    },
  },
  site: {
    what: () => [places, field, note],
    build: () => {
      const show = (id, label, plus, minus) => {
        const v = places[id];
        return h('button', { className: field === id ? 'chosen' : '', onclick: () => { field = id; draw(); } }, h('small', {}, label), `${v.replace('-', '').replace('.', ',') || '…'}° ${v.startsWith('-') ? minus : plus}`);
      };
      const press = k => {
        const v = places[field];
        if (k === '⌫') places[field] = v.slice(0, -1);
        else if (k === ',') places[field] = v.includes('.') ? v : v + '.';
        else if (k === text.save) return typedSite();
        else if (k.includes('/')) { field = k.startsWith(text.north) ? 'lat' : 'lon'; const w = places[field]; places[field] = w.startsWith('-') ? w.slice(1) : '-' + w; }
        else places[field] = v + k;
        note = '';
        draw();
      };
      return [
        h('div', { className: 'fields' }, show('lat', text.latitude, text.north, text.south), show('lon', text.longitude, text.east, text.west), note && h('p', { className: 'loud' }, note)),
        keys([['7'], ['8'], ['9'], ['⌫', 1, text.erase], ['4'], ['5'], ['6'], [`${text.north}/${text.south}`], ['1'], ['2'], ['3'], [`${text.east}/${text.west}`], ['0', 2], [','], [text.save]], 4, press),
      ];
    },
  },
  // On http: the way to the same app on https, and to the trust that it needs when the telescope made its own certificate.
  safe: {
    what: () => safe,
    build: () => {
      const to = (label, address, main) => button(label, () => { location.href = address; }, main ? 'main' : '');
      const step = (words, ...acts) => h('section', {}, words, acts.length && h('div', {}, ...acts));
      return h('div', { className: 'rows' }, step(text.safe.why),
        safe.ca && step(text.safe.get, to(text.safe.getIt, '/ca.crt')), safe.ca && step(text.safe.install), safe.ca && step(text.safe.trust),
        step(safe.ca ? text.safe.then : text.safe.go, to(text.safe.open, `https://${safe.names.includes(location.hostname) ? location.hostname : safe.names[0]}/app/`, true)));
    },
  },
  menu: {
    what: () => [canOff, mount().connected, mount().parked, mount().mounts, site(), lowest(), saved, clock === null ? null : Math.round(clock), asking, took, hand.last()],
    build: () => {
      const { connected, known, parked, mounts } = mount(), here = site();
      const row = (label, value, ...acts) => h('section', {}, h('h2', {}, label), value, acts.length && h('div', {}, ...acts));
      const choice = (label, onclick, on) => button(label, onclick, on ? 'chosen' : '');
      const lower = by => () => indigo.change('LIMITS', { LOWEST: Math.min(60, Math.max(0, lowest() + by)) }, KEEPER);
      return h('div', { className: 'rows' },
        connected && known && h('section', {}, parked ? button(text.unpark, () => unpark(), 'main') : button(text.park, () => park(), 'main')),
        connected && h('section', {}, h('div', {}, ...work.map(([label, act]) => button(label, act)))),
        connected && h('section', {}, h('div', {}, button(text.pole.title, () => open('pole')))),
        h('section', {}, h('div', {}, button(text.best.open, () => open('best')), button(text.gear.open, () => open('gear')))),
        row(text.mount, connected ? nameOf(mounts.find(x => x.chosen).name) : text.noMount,
          ...(connected && mounts.length > 1 ? mounts.filter(x => !x.chosen).map(x => button(nameOf(x.name), () => { open(null); connect(x.name); })) : [])),
        row(text.site, here ? text.siteIs(here) : text.siteNone, button(text.gps, () => { open(null); askGps(); }), button(text.type, () => open('site'))),
        row(text.lowest, `${text.number(lowest())}°`, button('−', lower(-5)), button('+', lower(5))),
        row(text.clock, text.clockIs(clock)),
        took && row(text.lastStop, text.took(took)),
        hand.last() && row(text.move.last, text.move.ended(hand.last())),
        row(text.light, '', choice(text.night, () => save({ day: false }), !saved.day), choice(text.day, () => save({ day: true }), saved.day)),
        row(text.screen, '', choice(text.screenOff, () => save({ awake: false }), !saved.awake), choice(text.screenOn, () => save({ awake: true }), saved.awake)),
        canOff && row(text.off.name, text.off.before, button(text.off.open, () => { open(null); question = { off: true }; draw(); })),
        row(text.about, h('small', {}, text.credits)));
    },
  },
};

function typedSite() {
  const lat = parseFloat(places.lat), lon = parseFloat(places.lon);
  if (!(Math.abs(lat) <= 90 && Math.abs(lon) <= 180)) { note = text.siteWrong; return draw(); }
  open(null);
  setSite({ lat, lon });
}

// ---- the clock of the telescope. INDIGO has no message for it; the gate is the same machine, and every answer of a
// web server has its time, in whole seconds

async function readClock(again) {
  try {
    const before = Date.now();
    const answer = await fetch('manifest.json', { method: 'HEAD', cache: 'no-store' });
    const after = Date.now(), theirs = Date.parse(answer.headers.get('Date'));
    if (after - before < 2000 && theirs) clock = (theirs + 500 - (before + after) / 2) / 1000;
  } catch { clock = null; }
  draw();
  // A machine without a battery and without a network begins with an old time. It takes ours when no time server has set it and no mount is connected:
  // it decides that itself, and is not asked in vain.
  if (!again && Math.abs(clock) > 2 && await indigo.until(() => true, 10) && !mount().connected) {
    const answer = await fetch('/clock', { method: 'POST', headers: { 'X-Time': (Date.now() / 1000).toFixed(3) } }).catch(() => null);
    if (answer?.status === 204) readClock(true);
  }
}

// ---- start

$('search').onclick = () => open(page === 'search' ? null : 'search');
$('menu').onclick = () => open(trail.length > 1 ? trail.at(-2) : page && page !== 'search' ? null : 'menu');
$('other').lastChild.onclick = () => indigo.change('COMMAND', { TAKE: true }, KEEPER);
$('shut').ariaLabel = text.close;
$('shut').onclick = () => choose(null);
$('center').append(text.center);
$('center').onclick = () => sky({ follow: true });

// A phone that slept shows the picture that it had: say at once that it is old, and ask again on waking up.
document.addEventListener('visibilitychange', () => { awake(); if (document.hidden) { indigo.sleep(); drawNow(); } else { indigo.open(); readClock(); kit.load(); } });
addEventListener('click', () => awake(), true);
addEventListener('pageshow', e => { if (e.persisted) indigo.open(); });

readClock();
fetch('/off', { method: 'HEAD', cache: 'no-store' }).then(answer => { canOff = answer.status === 204; draw(); }, () => {});
if (!isSecureContext) fetch('/https.json', { cache: 'no-store' }).then(answer => answer.json()).then(found => { safe = found; }, () => {});  // the simulators have none
setInterval(() => readClock(), 60000);
setInterval(draw, 1000);
draw();

// INDIGO lost the site (a new installation): give it the one that this phone remembers.
indigo.until(() => true, 60).then(live => { if (live && !site() && saved.site && !m().value('COMMAND', 'OTHER', KEEPER)) setSite(saved.site); });

const json = path => fetch(path).then(answer => answer.json());
Promise.all([json('sky/catalog.json'), json('objects.json')]).then(([list, known]) => {
  facts = known;
  catalogue = [...list, ...Object.values(known).map(f => f.row).filter(Boolean)].map(([names, type, ra, dec, mag, size]) =>
    ({ ...know({ id: names[0], names, type, ra, dec, mag, size }), names: called(names, type), famous: famous(names, type) }));
  draw();
});
kit.load();

import('./sky.js').then(({ openSky }) => {
  sky = openSky($('sky'), names, hearSky);
  if (!sky) skyState = text.noSky;
  draw();
});
