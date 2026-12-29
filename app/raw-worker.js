// Gets the beginning of a raw picture from INDIGO, as much as is needed, and reads it, in a thread of its own: the finger on STOP does not wait.
import { light, lit, read, slope } from './raw.js';

// INDIGO always sends a file from its first byte and knows no parts, so the rest is given up when enough of it is there.
async function open(path) {
  const stop = new AbortController(), answer = await fetch(path, { cache: 'no-store', signal: stop.signal });
  if (!answer.ok) throw answer.status;
  const file = new Uint8Array(answer.headers.get('Content-Length')), body = answer.body.getReader();
  let there = 0;
  return { stop, bytes: async (at, n) => {
    while (there < at + n) {
      const { done, value } = await body.read();
      if (done) throw 'too short';
      file.set(value, there);
      there += value.length;
    }
    return new DataView(file.buffer, at, n);
  } };
}

const ways = { read, light: async bytes => { const it = await light(bytes); return { level: it.level, lit: lit(it), slope: slope(it) }; } };

let last = Promise.resolve();  // one at a time
onmessage = ({ data: { id, what, path } }) => { last = last.then(async () => {
  try {
    const { stop, bytes } = await open(path);
    const says = await ways[what](bytes).finally(() => stop.abort());
    postMessage(says ? { id, says } : { id, why: 'no raw picture' });
  } catch (why) {
    postMessage({ id, why: String(why) });
  }
}); };
