// What is worth looking at tonight, and all that is known of one object, with its pictures. The sums are in night.js.
import { distance, horizon, today } from './guard.js';
import { button, h } from './parts.js';
import { chance, night, tonight } from './night.js';
import { text } from './text.js';

const MINUTE = 60000;

export function best(app, setups) {
  let shown = null, album = {}, at = 0;   // the object that has the page, what pictures there are, and which one he looks at
  let last = {}, plan = null;             // the night and its best, computed again when something that counts has changed

  fetch('pictures/index.json').then(answer => answer.ok ? answer.json() : {}).then(found => { album = found; app.draw(); }, () => {});  // they are a package of their own

  // The night that goes on, or the next one: { night, list }; null without a site, or when it never gets dark.
  function tonightNow() {
    const site = app.site(), sees = setups.now(), objects = app.worthy();
    const sky = { dark: setups.dark(), camera: sees.camera, field: sees.width ? Math.min(sees.width, sees.height) : null };
    const key = JSON.stringify([site, sky, objects.length, Math.floor(Date.now() / 10 / MINUTE)]);
    if (last.key !== key) {
      const now = new Date(), n = site && night(site, now);
      last = { key };
      plan = n && { night: n, sky, list: tonight(objects, site, n, now, sky) };
    }
    return plan;
  }

  // For the sky, which shows them when he looks near: null as long as it is not known what there is.
  const around = objects => Object.keys(album).length && objects.length ? objects.filter(o => album[o.key]?.sky).map(({ ra, dec, size, key }) =>
    ({ url: picture({ key }, '-sky'), ra, dec, size, wide: album[key].sky[0], dots: album[key].sky[1] })) : null;
  const picture = (o, which) => `pictures/${o.key.toLowerCase().replaceAll(' ', '')}${which}.webp`;
  // Red at night, whatever the picture is: the light of it goes through a red glass (style.css).
  const glass = (src, className, ...marks) => h('div', { className: `glass ${className}` }, h('img', { src, alt: '', decoding: 'async', loading: 'lazy' }), ...marks);

  // The frame of what is mounted now, on a picture of the survey, whose width in the sky is known.
  function frame(sees, wide) {
    if (!sees.width) return null;
    const part = x => `${100 * x / wide}%`;
    return h('i', { className: sees.round ? 'round' : '', style: `width: ${part(sees.width)}; height: ${part(sees.height)}; --turn: ${-(sees.turn || 0)}rad` });  // north is up
  }
  function pictures(o) {
    const has = album[o.key], sees = setups.now(), list = [];
    if (!has) return list;
    has.photos?.forEach((p, i) => list.push([glass(picture(o, `-${i + 1}`), 'photo'), text.object.by(p)]));
    if (has.survey) {  // the close one, or the wide one when the frame would not be inside
      const wide = has.wide && Math.max(sees.width || 0, sees.height || 0) > o.wide * 0.95;
      list.push([glass(picture(o, wide ? '-wide' : ''), 'survey', frame(sees, wide ? has.wide : o.wide)), sees.width ? text.object.frame(sees) : text.object.survey]);
    }
    return list;
  }

  // How high it gets during the night, and the Moon, as thin as the light that it gives.
  function curve(o, n) {
    const paper = h('canvas', { className: 'curve' });
    new ResizeObserver(() => {
      const { clientWidth: w, clientHeight: t } = paper, ink = paper.getContext('2d'), sharp = Math.min(devicePixelRatio, 2), site = app.site();
      const style = getComputedStyle(document.documentElement), from = +n.from, long = n.to - n.from;
      paper.width = w * sharp;
      paper.height = t * sharp;
      ink.scale(sharp, sharp);
      ink.font = '14px system-ui';
      const line = (height, color, dash) => {
        ink.strokeStyle = ink.fillStyle = style.getPropertyValue(color);
        ink.lineWidth = 2;
        ink.setLineDash(dash);
        ink.beginPath();
        for (const s of n.steps) ink.lineTo((s.date - from) / long * w, (t - 20) * (1 - Math.max(-5, height(s)) / 90));
        ink.stroke();
        ink.setLineDash([]);
      };
      const place = today(o, new Date());
      ink.save();
      ink.beginPath();
      ink.rect(0, 0, w, t - 20);
      ink.clip();
      line(s => s.moon.altitude, '--dim', [3, 5]);
      const rises = n.steps.find(s => s.moon.altitude > 8);
      if (rises && o.id !== 'Moon') ink.fillText(text.object.moon, Math.min(w - 40, (rises.date - from) / long * w + 6), (t - 20) * (1 - rises.moon.altitude / 90) - 6);
      if (o.id !== 'Moon') line(s => horizon(place, site, s.date).altitude, '--fore', []);
      ink.restore();
      ink.fillStyle = ink.strokeStyle = style.getPropertyValue('--dim');
      ink.fillRect(0, t - 20, w, 1);
      const now = (Date.now() - from) / long * w;
      if (now > 0 && now < w) ink.fillRect(now, 0, 2, t - 20);
      ink.fillText(text.hour(n.from), 0, t - 4);
      ink.textAlign = 'right';
      ink.fillText(text.hour(n.to), w, t - 4);
    }).observe(paper);
    return paper;
  }

  function facts(o, it) {
    const { night: n, sky } = it || {}, good = it && chance(o, app.site(), n, new Date(), sky), words = text.object;
    const moon = good && n.steps.find(s => +s.date === +good.best.date).moon;
    return [
      good ? [words.best, words.bestAt(good.best)] : it && [words.best, words.never],
      good && [words.good, words.between(good)],
      o.size && [words.size, words.sizeIs(o.size, o.small)], o.pair && [words.pair, words.pairIs(o.pair)],
      o.far && [words.far, words.farIs(o.far)], o.away && [words.far, words.awayIs(o.away)],
      o.mag !== null && o.mag !== undefined && [words.light, words.lightIs(o.mag)],
      good && o.id !== 'Moon' && [words.moon, words.moonIs(distance(today(o, good.best.date), moon), moon)], o.id === 'Moon' && moon && [words.lit, words.litIs(moon.lit)],
    ].filter(Boolean);
  }

  const openObject = o => { shown = o; at = 0; app.open('object'); };

  return {
    openObject, around, plan: tonightNow,
    pages: {
      best: {
        what: () => [last.key, Boolean(tonightNow()), last.key, Object.keys(album).length, app.saved.day, setups.now().title],
        build: () => {
          const it = tonightNow(), sees = setups.now();
          if (!it) return h('div', { className: 'rows' }, h('section', {}, h('h1', {}, text.best.title), app.site() ? text.best.light : text.refused.site()));
          const { night: n, list } = it, row = ({ object: o, best, to }, first) => h('button', { onclick: () => openObject(o) },
            album[o.key] ? glass(picture(o, '-small'), 'thumb') : h('div', { className: 'thumb' }),
            h('span', {}, app.title(o), h('small', {}, app.about(o))),
            h('span', { className: 'up' }, `${text.number(first ? app.height(o, new Date(Math.max(Date.now(), n.from))).altitude : best.altitude)}°`, h('small', {}, first ? text.best.until(to) : text.best.at(best.date))));
          const begun = Date.now() > n.from, already = list.filter(t => t.already).sort((a, b) => a.to - b.to), later = list.filter(t => !t.already).sort((a, b) => a.best.date - b.best.date);
          return h('div', { className: 'list best' }, h('section', {}, h('h1', {}, text.best.title), h('p', {}, text.best.night(n)),
            h('button', { className: 'with', onclick: () => app.open('gear') }, sees.title ? text.best.with(sees) : text.best.noGear)),
            already.length > 0 && h('h2', {}, begun ? text.best.now : text.best.first), ...already.map(t => row(t, true)),
            later.length > 0 && h('h2', {}, text.best.later), ...later.map(t => row(t)));
        },
      },
      object: {
        what: () => [shown.id, tonightNow() && last.key, setups.now(), Object.keys(album).length, app.asking(), app.may(shown), app.saved.day],
        build: () => {
          const it = tonightNow(), list = pictures(shown), no = app.may(shown);
          const strip = h('div', { className: 'strip' }, ...list.map(([box, words]) => h('figure', {}, box, h('figcaption', {}, words))));
          strip.onscroll = () => { at = Math.round(strip.scrollLeft / strip.clientWidth); };
          if (at) requestAnimationFrame(() => strip.scrollTo({ left: at * strip.clientWidth, behavior: 'instant' }));
          return [h('div', { className: 'rows object' }, list.length > 0 && strip,
            h('h1', {}, app.title(shown)), h('p', { className: 'key' }, [app.about(shown, false), shown.in && text.constellations[shown.in]].filter(Boolean).join(' · ')),
            no && h('p', { className: 'loud' }, no),
            h('dl', {}, ...facts(shown, it).map(([label, value]) => h('div', {}, h('dt', {}, label), h('dd', {}, value)))),
            it && curve(shown, it.night)),
          h('div', { className: 'foot' }, button(app.asking() || text.go, () => app.goTo(shown), 'main', Boolean(no || app.asking())), button(text.object.sky, () => app.choose(shown)))];
        },
      },
    },
  };
}
