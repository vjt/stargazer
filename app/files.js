// The pictures that lie on the telescope, as INDIGO lists them, and what is in them. How they are called: docs/app.md, "Folders and names".
import { lots } from './darks.js';

// What a name says. `kind` is the folder in which the picture lies; a dark says its seconds and ISO too. Null for what is no raw picture of ours:
// a Canon puts a JPEG next to each.
export function sort(name) {
  const folders = name.split('/'), file = folders.pop(), kind = folders.pop(), night = folders.pop();
  if (!['light', 'dark', 'flat'].includes(kind) || !/^\d{4}-\d\d-\d\d$/.test(night) || /\.jpe?g$/i.test(file)) return null;
  const [, seconds, iso] = file.match(/^dark_([\d.]+)s_ISO(\d+)_/) || [];
  return { name, kind, night, ...(kind === 'dark' && { seconds: Number(seconds), iso: Number(iso) }) };
}

const ask = async path => {
  const answer = await fetch(encodeURI(path), { cache: 'no-store' });
  if (!answer.ok) throw answer.status;
  return (await answer.text()).split('\n').filter(Boolean);
};

// Every file of INDIGO: { path, name, md5 }, the path to ask for it and the name with its folders.
export async function all() {
  const roots = await ask('/files');
  return (await Promise.all(roots.map(async root => (await ask('/files' + root)).map(line => {
    const [name, , md5] = line.split('\t');
    return { path: '/files' + root + name, name, md5 };
  })))).flat();
}

export const remove = file => fetch(encodeURI(file.path), { method: 'DELETE' });

// ---- the inside of a file, read in a thread of its own

let worker = null, count = 0;
const waiting = new Map();
function inside(what, path) {
  worker ||= Object.assign(new Worker('raw-worker.js', { type: 'module' }), { onmessage: ({ data: { id, why, says } }) => {
    const { good, bad } = waiting.get(id);
    waiting.delete(id);
    why ? bad(why) : good(says);
  } });
  return new Promise((good, bad) => { waiting.set(++count, { good, bad }); worker.postMessage({ id: count, what, path: encodeURI(path) }); });
}

const kept = new Map();  // by content: a picture that has been read once is not asked for again
export async function read(files) {
  for (const { md5, path } of files) {  // one after the other: the line belongs to the telescope
    if (!kept.has(md5)) await inside('read', path).then(says => kept.set(md5, says), why => console.warn(path, why));  // a broken file says nothing
  }
  return lots(files.filter(f => kept.has(f.md5)).map(f => ({ ...kept.get(f.md5), night: f.night })));
}

export const light = file => inside('light', file.path);
