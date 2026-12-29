"""The books: one SQLite file in the state folder. What a picture says of itself is written once, under the SHA-256 of its content;
where it lies is another table, because people move files, and the same one may lie in two places."""
import hashlib
import json
import os
import re
import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (      -- what the raw file says; never changes, because it goes by content
  sha TEXT PRIMARY KEY, camera TEXT, exposure REAL, iso INTEGER, lens REAL, warm REAL, taken TEXT, points INTEGER, damaged TEXT);
CREATE TABLE IF NOT EXISTS paths (      -- where it is now
  path TEXT PRIMARY KEY, size INTEGER, written INTEGER, changed INTEGER, sha TEXT);
CREATE TABLE IF NOT EXISTS facts (      -- kind, place, object: what is said of it, and by whom (SOURCES)
  sha TEXT, what TEXT, source TEXT, value TEXT, PRIMARY KEY (sha, what, source));
CREATE TABLE IF NOT EXISTS unplaced (   -- the stars did not tell the place; tried = with which neighbours and hints
  sha TEXT PRIMARY KEY, tried TEXT);
CREATE TABLE IF NOT EXISTS nights (night TEXT PRIMARY KEY, aside TEXT);
CREATE TABLE IF NOT EXISTS pictures (
  id INTEGER PRIMARY KEY, night TEXT, object TEXT, source TEXT, digest TEXT, recipe INTEGER, state TEXT, why TEXT, since REAL,
  made REAL, low REAL, mid REAL, told TEXT);
CREATE TABLE IF NOT EXISTS parts (picture INTEGER, role TEXT, sha TEXT, PRIMARY KEY (picture, role, sha));
CREATE TABLE IF NOT EXISTS delivered (path TEXT, sha TEXT, PRIMARY KEY (path, sha));
CREATE TABLE IF NOT EXISTS desk (key TEXT PRIMARY KEY, value TEXT);
"""
SOURCES = ("book", "folder", "look")  # who is believed first. "book": what the telescope wrote on the night; nobody writes it yet
KINDS = ("light", "dark", "flat", "bias")
RAW = (".cr2",)
LAYOUT = re.compile(r"((?:.*/)?([^/]+)/\d{4}-\d\d-\d\d[^/]*)/.+")  # <object>/<night>/..., the night may have a word after the date


def books(folder):
    """A connection for one thread."""
    db = sqlite3.connect(folder + "/books.sqlite", timeout=60, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    return db


def tell(db, sha, what, source, value):
    db.execute("INSERT OR REPLACE INTO facts VALUES (?, ?, ?, ?)", (sha, what, source, json.dumps(value)))


def told(db, what):
    """sha -> (source, value), from who is believed first."""
    out = {}
    for sha, source, value in db.execute("SELECT sha, source, value FROM facts WHERE what = ?", (what,)):
        if sha not in out or SOURCES.index(source) < SOURCES.index(out[sha][0]):
            out[sha] = source, json.loads(value)
    return out


def stamp(path):
    s = os.stat(path)
    return s.st_size, s.st_mtime_ns, s.st_ctime_ns


def content(path):
    """The SHA-256, or None when somebody wrote into the file while it was read."""
    before = stamp(path)
    with open(path, "rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    return (sha, before) if stamp(path) == before else (None, None)


def stop(error):
    raise error


def scan(db, archive, say=lambda *a: None):
    """What lies in the archive now. Only what is new or changed is read. Returns how many files were being written, and how many are no raw file that we know."""
    found, others = [], 0
    for folder, dirs, files in os.walk(archive, onerror=stop):
        dirs[:] = sorted(d for d in dirs if d[0] not in ".@" and d != "processed")
        good = [f for f in sorted(files) if f[0] != "." and f.lower().endswith(RAW)]
        others += sum(f[0] != "." for f in files) - len(good)
        found += [os.path.relpath(os.path.join(folder, f), archive) for f in good]
    known = {r["path"]: r for r in db.execute("SELECT * FROM paths")}
    writing = 0
    for n, path in enumerate(found):
        old = known.pop(path, None)
        try:
            if old and stamp(f"{archive}/{path}") == tuple(old)[1:4]:
                continue
            say("read", n, len(found))
            sha, when = content(f"{archive}/{path}")
        except FileNotFoundError:  # moved away in the meantime
            sha = None
        if sha:
            db.execute("INSERT OR REPLACE INTO paths VALUES (?, ?, ?, ?, ?)", (path, *when, sha))
        else:
            writing += 1
            db.execute("DELETE FROM paths WHERE path = ?", (path,))
    db.executemany("DELETE FROM paths WHERE path = ?", [(p,) for p in known])
    folders(db)
    return writing, others


def folders(db):
    """What the folders say, all again: they are where people change their mind. A content that lies under two kinds of folder gets no kind from them."""
    says = {}
    for path, sha in db.execute("SELECT path, sha FROM paths ORDER BY path"):
        inside, layout = os.path.basename(os.path.dirname(path)).lower(), LAYOUT.fullmatch(path)
        if inside in KINDS:
            says.setdefault((sha, "kind"), set()).add(inside)
        if layout:
            says.setdefault((sha, "object"), set()).add(layout[2])
    db.execute("BEGIN")
    db.execute("DELETE FROM facts WHERE source = 'folder'")
    for (sha, what), values in says.items():
        if len(values) == 1:
            tell(db, sha, what, "folder", *values)
    db.execute("COMMIT")


def state(db, picture, digest, new, why=None, **more):
    """Only if the picture is still the one that was meant: its set may have changed under who worked on it, or its raw pictures may have gone. Only `waiting` brings it back from there."""
    more |= {"state": new, "why": json.dumps(why) if why else None, "since": time.time()}
    return db.execute(f"UPDATE pictures SET {', '.join(k + ' = ?' for k in more)} WHERE id = ? AND digest = ? AND (state IS NOT 'gone' OR ? = 'waiting')", (*more.values(), picture, digest, new)).rowcount == 1


def press(db):
    """Presses are counted, not kept as a flag: one that comes while the worker works is not lost, and ten of them are one more round."""
    db.execute("INSERT INTO desk VALUES ('pressed', '1') ON CONFLICT (key) DO UPDATE SET value = CAST(value AS INTEGER) + 1")


def desk(db, key, value=None):
    if value is not None:
        db.execute("INSERT OR REPLACE INTO desk VALUES (?, ?)", (key, json.dumps(value)))
    row = db.execute("SELECT value FROM desk WHERE key = ?", (key,)).fetchone()
    return json.loads(row[0]) if row else None
