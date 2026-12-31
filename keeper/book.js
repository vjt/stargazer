// The book of the night: one line for each picture that lies on the disk, with what only the telescope knows, and one for each time that the
// keeper or INDIGO was not there (docs/book.md).
// The pictures themselves are never touched.
import { appendFile, mkdir, open, stat } from 'node:fs/promises';
import { IMAGER } from '../app/indigo.js';
import { mount } from '../app/mount.js';
import { read } from '../app/raw.js';

const FIELDS = ['path', 'start', 'seconds', 'kind', 'object', 'ra', 'dec', 'celsius', 'focal'];
const whole = date => date.toISOString().replace(/\.\d+/, '');

export class Book {
  #folder; #log; #date;
  #begun = {};       // of the picture that is being taken: when, and where the telescope looked
  #exposes = false;
  #waits = false;    // INDIGO writes a picture

  constructor(folder, log, date = () => new Date()) {
    this.#folder = folder.replace(/\/*$/, '/');
    this.#log = log;
    this.#date = date;
  }

  // After the mirror has heard it. Resolves when the line is written.
  async heard(message, mirror) {
    const [kind, { device, name, state } = {}] = Object.entries(message)[0];
    if (device !== IMAGER || !kind.startsWith('set')) return;
    if (name === 'CCD_EXPOSURE') {
      const exposes = state === 'Busy';
      if (exposes && !this.#exposes) this.#begun = { start: this.#date(), at: mount(mirror).at };
      this.#exposes = exposes;
    } else if (name === 'CCD_IMAGE_FILE') {
      const ready = this.#waits && state === 'Ok';
      this.#waits = state === 'Busy';
      if (ready) await this.#write(mirror).catch(error => this.#log('the book:', error.message));
    }
  }

  async #write(mirror) {
    const value = (name, item) => mirror.value(name, item, IMAGER), file = value('CCD_IMAGE_FILE', 'FILE'), { start = this.#date(), at } = this.#begun;
    if (!file?.startsWith(this.#folder)) return;
    const path = file.slice(this.#folder.length), kind = Object.entries(mirror.items('CCD_FRAME_TYPE', IMAGER)).find(([, i]) => i.value)?.[0].toLowerCase();
    const seconds = value('AGENT_IMAGER_BATCH', 'EXPOSURE'), mm = value('CCD_LENS', 'FOCAL_LENGTH') * 10;
    // Before the first word is waited for: the next picture may begin meanwhile.
    const line = { path, start: whole(start), seconds, kind, object: path.match(/^([^/]+)\/\d{4}-\d\d-\d\d\/light\//)?.[1], ra: at && (at.ra * 15).toFixed(5), dec: at?.dec.toFixed(5), focal: mm ? Math.round(mm) : '' };
    line.celsius = Math.round(await celsius(file) ?? value('CCD_TEMPERATURE', 'TEMPERATURE'));
    await this.#line(path.match(/\d{4}-\d\d-\d\d/)?.[0] || evening(start), line);
  }

  // Who was gone, `from` and `to` when, and what was stopped: see Keeper.
  alert({ who, from, to, stopped }) {
    return this.#line(evening(new Date(from)), { path: '', start: whole(new Date(from)), seconds: Math.ceil((to - from) / 1000), kind: 'alert', object: [who, ...stopped.split(' ')].filter(Boolean).join(' ') })
      .catch(error => this.#log('the book:', error.message));
  }

  async #line(night, line) {
    const book = `${this.#folder}book/${night}.txt`;
    await mkdir(this.#folder + 'book', { recursive: true });
    const first = await stat(book).then(() => '', () => FIELDS.join('\t') + '\n');
    await appendFile(book, first + FIELDS.map(f => Number.isNaN(line[f]) ? '' : line[f] ?? '').join('\t') + '\n');
  }
}

// The date of the evening, also after midnight: a night goes from noon to noon.
function evening(date) {
  const d = new Date(+date - 12 * 3600000), two = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
}

async function celsius(path) {
  const file = await open(path);
  try {
    return (await read(async (at, n) => { const { buffer } = await file.read(Buffer.alloc(n), 0, n, at); return new DataView(buffer.buffer, buffer.byteOffset, n); }))?.celsius ?? null;
  } catch { return null; } finally { await file.close(); }
}
