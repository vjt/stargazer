// Asks the service what there is, every 2 seconds, and shows it. All words come from text.js, and nothing is put in as HTML: names come from folders.
import { text, number, language, locale } from './text.js';

const $ = id => document.getElementById(id);
const make = (tag, more = {}, ...inside) => { const e = Object.assign(document.createElement(tag), more); e.append(...inside.filter(x => x)); return e; };
const line = (words, className = '') => words && make('p', { className }, words);
document.documentElement.lang = language;
$('process').textContent = text.process;

function card(p) {
  const t = p.told, why = p.why && (text.why[p.why] || p.why), base = `pictures/${p.id}/`;
  const state = p.state === 'done' ? text.made(p.made) : text.states[p.state] + (['gone', 'failed'].includes(p.state) ? '' : ` ${text.since(p.since)}`);
  return make('article', {},
    p.made && make('a', { href: `${base}picture.jpg?${p.made}`, target: '_blank' }, make('img', { src: `${base}small.jpg?${p.made}`, alt: p.object, loading: 'lazy' })),
    make('div', {},
      make('h3', {}, p.object),
      line(state + (why ? `: ${why}` : ''), p.state === 'failed' ? 'state loud' : 'state'),
      p.made && !['done', 'gone'].includes(p.state) && line(text.old),
      ...(t ? [
        ...t.sets.map(s => line(`${s.light} × ${number(s.exposure, 1)} s, ISO ${s.iso}, ${text.darks(s.dark)}, ${text.flats(s.flat)}`)),
        line(text.light(t.seconds, t.focal) + text.used(t.used, t.sets.reduce((n, s) => n + s.light, 0))),
        ...t.notes.map(n => line(text.notes[n] || n)),
        line(t.folder in text.folder ? text.folder[t.folder] : t.folder)] : []),
      p.state === 'failed' && line(make('a', { href: `${base}log.txt`, target: '_blank' }, text.log))));
}

function night(n) {
  const day = n.night ? new Date(`${n.night}T12:00`).toLocaleDateString(locale, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }) : text.undated;
  const aside = Object.entries(n.aside).map(([why, many]) => `${number(many)} ${text.aside[why]}`).join(', ');
  return make('section', {}, make('h2', {}, day), aside && line(text.left + aside + '.'), n.pictures.length > 0 && make('div', { className: 'pictures' }, ...n.pictures.map(card)));
}

let shown = '';
async function ask() {
  let all;
  try {
    const r = await fetch('state');
    if (!r.ok) throw new Error(r.status);
    all = await r.json();
  } catch {
    $('now').textContent = text.silent;
    return;
  }
  const { step, n, of } = all.now, seen = all.seen;
  $('now').textContent = all.held && all.busy ? text.held : step ? `${text.steps[step]}${of ? ` ${number(Math.min(n + 1, of))}/${number(of)}` : ''}…`
    : all.busy ? '…' : [text.idle(seen), seen?.writing && text.writing(seen.writing), seen?.others && text.others(seen.others)].filter(Boolean).join(' ');
  $('trouble').textContent = text.why[all.trouble] || all.trouble || '';
  $('trouble').hidden = !all.trouble || all.busy;
  const now = JSON.stringify(all.nights);
  if (now === shown) return;  // the page stays still under a finger
  shown = now;
  $('nights').replaceChildren(...all.nights.length ? all.nights.map(night) : [line(text.empty)]);
}

$('process').onclick = async () => { await fetch('process', { method: 'POST' }).catch(() => {}); ask(); };
(async function forever() { await ask(); setTimeout(forever, 2000); })();
