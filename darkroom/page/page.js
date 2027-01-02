// Asks the service what there is, every 2 seconds, and shows it. All words come from text.js, and nothing is put in as HTML: names come from folders.
// The address says what is open: #12 a picture, #thrown those that were thrown away. So the phone's own way back works.
import { text, number, language, locale } from './text.js';
import { $, make, show, hide } from './view.js';

const line = (words, className = '') => words && make('p', { className }, words);
document.documentElement.lang = language;
$('process').textContent = text.process;

let all = { nights: [], held: [] }, bin = false;

function failed(why) {
  if (text.why[why]) return `${text.states.failed}: ${text.why[why]}`;
  const [, step, words] = /^(add|sky|develop|denoise): ([^]*)/.exec(why) || [, , why];
  const what = text.failed[/no space left|enough free disk space/i.test(why) ? 'full' : step];
  return `${text.states.failed}${what ? `: ${what}` : ''}. ${text.says(words)}`;
}

// What there is to say of a picture; of one that waits, for whom.
function status(p) {
  const adding = all.nights.flatMap(n => n.pictures).find(q => q.state === 'adding');
  if (p.state === 'done') return p.told.size && `${p.said.stretch || p.measured}` !== `${p.told.stretch}` ? text.states.stretch : text.made(p.made);
  if (p.state === 'failed') return failed(p.why);
  if (p.state === 'waiting') return all.held.length ? text.held(all.held) : adding ? text.turn(adding.object) : text.states.waiting;
  if (p.state === 'gone') return text.states.gone;
  return `${text.states[p.begun ? 'begun' : p.state]} ${text.since(p.since)}`;
}

function card(p, state) {
  const t = p.told || {}, base = `pictures/${p.id}/`;
  return make('article', {},
    make('a', { href: `#${p.id}` }, p.made && make('img', { src: `${base}small.jpg?${p.made}`, alt: '', loading: 'lazy' }), make('h3', {}, p.object)),
    make('div', {},
      line(state, p.state === 'failed' ? 'state loud' : 'state'),
      p.made && !['done', 'gone', 'thrown'].includes(p.state) && line(text.old),
      p.said.published && p.state !== 'thrown' && line(text.published),
      p.said.stretch && line(text.his),
      ...(t.sets ? [
        ...t.sets.map(s => line(`${s.light} × ${number(s.exposure, 1)} s, ISO ${s.iso}, ${text.darks(s.dark)}, ${text.flats(s.flat)}${s.pattern === false ? `, ${text.pattern}` : ''}${s.white === false ? `, ${text.white}` : ''}`)),
        line(text.light(t.seconds, t.focal) + text.used(t.used, t.sets.reduce((n, s) => n + s.light, 0))),
        ...t.notes.map(n => line(text.notes[n] || n)),
        p.state !== 'thrown' && line(t.folder in text.folder ? text.folder[t.folder] : t.folder)] : []),
      p.state === 'failed' && line(make('a', { href: `${base}log.txt`, target: '_blank' }, text.log))));
}

function night(n, cards) {
  const day = n.night ? new Date(`${n.night}T12:00`).toLocaleDateString(locale, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }) : text.undated;
  const aside = Object.entries(n.aside).map(([why, many]) => `${number(many)} ${text.aside[why]}`).join(', ');
  return make('section', {}, make('h2', {}, day), !bin && aside && line(text.left + aside + '.'), cards.length > 0 && make('div', { className: 'pictures' }, ...cards));
}

// What has not changed keeps its place on the page: with hundreds of pictures all of it anew takes long, and a finger may be on it.
const kept = new Map();
function same(key, value, build) {
  const now = JSON.stringify(value);
  if (kept.get(key)?.now !== now) kept.set(key, { now, element: build() });
  return kept.get(key);
}

function render() {
  const open = location.hash.slice(1), pictures = all.nights.flatMap(n => n.pictures), picture = pictures.find(p => String(p.id) === open);
  if (!picture) bin = open === 'thrown';
  const thrown = pictures.filter(p => p.state === 'thrown').length, sections = [];
  $('bin').hidden = !thrown && !bin;
  $('bin').textContent = bin ? text.list : text.bin(thrown);
  $('bin').href = bin ? '#' : '#thrown';
  for (const n of all.nights) {
    const cards = n.pictures.filter(p => (p.state === 'thrown') === bin).map(p => { const state = status(p); return same(p.id, [p, state], () => card(p, state)); });
    if (cards.length || !bin && Object.keys(n.aside).length) sections.push(same(`${n.night} ${bin}`, [n.aside, cards.map(c => c.now)], () => night(n, cards.map(c => c.element))).element);
  }
  if (!sections.length) sections.push(same(bin ? 'nothing thrown' : 'nothing', 0, () => line(bin ? text.nothingthrown : text.empty)).element);
  const nights = $('nights');
  // Only a night that is another one now: to put all in again costs a layout of the whole list, 30 times as long with 300 pictures.
  sections.forEach((s, i) => { const old = nights.children[i]; if (s !== old) sections.includes(old) || !old ? nights.insertBefore(s, old || null) : old.replaceWith(s); });
  while (nights.children.length > sections.length) nights.lastChild.remove();
  if (picture) show(picture, status(picture), ask); else hide();
}

async function ask() {
  try {
    const r = await fetch('state');
    if (!r.ok) throw new Error(r.status);
    all = await r.json();
  } catch {
    $('now').textContent = text.silent;
    return;
  }
  const { step, n, of } = all.now, seen = all.seen;
  $('now').textContent = all.held.length && all.busy ? text.held(all.held) : step ? `${text.steps[step]}${of ? ` ${number(Math.min(n + 1, of))}/${number(of)}` : ''}…`
    : all.busy ? '…' : [text.idle(seen), seen?.writing && text.writing(seen.writing), seen?.others && text.others(seen.others)].filter(Boolean).join(' ');
  $('trouble').textContent = text.why[all.trouble] || all.trouble || '';
  $('trouble').hidden = !all.trouble || all.busy;
  render();
}

$('process').onclick = async () => { await fetch('process', { method: 'POST' }).catch(() => {}); ask(); };
window.onhashchange = render;
(async function forever() { await ask(); setTimeout(forever, 2000); })();
