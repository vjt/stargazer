"""The worker: what is new in the archive, where it looks, what is out of date, and the sums. One thread adds up, another one takes what comes back from the denoise.
Both begin from the books, so a machine that goes off in the middle costs only the time."""
import collections
import fcntl
import json
import math
import os
import re
import shutil
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

import books
import decide
import recipe
from look import look

ARCHIVE = os.environ.get("ARCHIVE", "/archive")   # read only: nothing here ever writes into a raw file
DELIVER = os.environ.get("DELIVER", "/deliver")   # the same folder once more, only for <object>/<night>/processed
STATE, WORK = os.environ.get("STATE", "/state"), os.environ.get("WORK", "/work")
DENOISE = os.environ.get("DENOISE", "yes") != "no"
CPUS = len(os.sched_getaffinity(0))
LADDER = [1000, 2715, 1950, 1350]  # focal lengths to try: reducer and refractor, the big mirror, what may be between; the solver forgives a fifth
GRID = [(24 * k / n, dec) for dec, n in ((85, 1), (55, 5), (18, 9), (-18, 8)) for k in range(n)]
with open(os.path.dirname(os.path.abspath(__file__)) + "/objects.json") as f:
    CATALOG = json.load(f)
NAMES = collections.defaultdict(list)
for o in CATALOG:
    for n in o[0]:
        NAMES[n.lower()].append((o[2], o[3]))
WORDS = re.compile(r"\b(" + "|".join(re.escape(n) for n in sorted(NAMES, key=len, reverse=True)) + r")\b")
now = {}  # what the worker is doing, for the page
own = threading.local()


def say(step=None, n=0, of=0):
    now.clear()
    now.update(step=step, n=n, of=of) if step else None


def db():
    """The connection of this thread: the worker's or the finisher's. The pools of threads below only open pictures."""
    if not hasattr(own, "db"):
        own.db = books.books(STATE)
    return own.db


def reading(*a):
    say(*a)
    recipe.wait()


def on_disk(p):
    return f"{ARCHIVE}/{p.paths[0]}"


def untouched(pics):
    """Are these files still what the books say? Somebody may be copying over them."""
    for p in pics:
        r = db().execute("SELECT size, written, changed FROM paths WHERE path = ?", (p.paths[0],)).fetchone()
        try:
            if books.stamp(on_disk(p)) != tuple(r):
                return False
        except FileNotFoundError:
            return False
    return True


def look_at_new():
    """Returns how many changed while they were looked at: those are for the next time."""
    new = db().execute("SELECT sha, MIN(path) AS path, size, written, changed FROM paths WHERE sha NOT IN (SELECT sha FROM files) GROUP BY sha").fetchall()

    def one(r):
        recipe.wait()
        try:
            seen = look(f"{ARCHIVE}/{r['path']}")
            return seen if books.stamp(f"{ARCHIVE}/{r['path']}") == tuple(r)[2:] else None
        except FileNotFoundError:
            return None

    changed = 0
    with ThreadPoolExecutor(CPUS) as pool:
        for n, (r, seen) in enumerate(zip(new, pool.map(one, new))):
            say("look", n, len(new))
            if not seen:
                changed += 1
                db().execute("DELETE FROM paths WHERE path = ?", (r["path"],))
                continue
            says, kind = seen
            if kind:
                books.tell(db(), r["sha"], "kind", "look", kind)
            db().execute("INSERT INTO files VALUES (:sha, :camera, :exposure, :iso, :lens, :warm, :taken, :points, :damaged)", says | {"sha": r["sha"]})
    return changed


# ---- where the telescope looked

def solve(p, ra, dec, focal, radius):
    w = f"{WORK}/solve/{os.getpid()}-{threading.get_ident()}"
    return recipe.solve(w, on_disk(p), p.camera, ra, dec, focal, radius)


def hints(p):
    """Places of the objects that the folders name, as people write them: "M13 Ercole", "ngc 6992", "Vega"."""
    said = re.sub(r"(?<![a-z])(m|ngc|ic) ?(\d+)", r"\1 \2", " ".join(p.paths).lower())
    return [at for n in dict.fromkeys(WORDS.findall(said)) for at in NAMES[n]]


def anywhere(p, pool, focals):
    near = [(p, ra, dec, f, 5) for f in focals for ra, dec in hints(p)]
    wide = []
    for f in focals:
        # Most people photograph the famous objects: there the solver is quick. A wide search is quick enough only with a wide field.
        wide += [(p, o[2], o[3], f, 1.5 if f < 1200 else 1) for o in CATALOG if any(re.fullmatch(r"M \d+", n) for n in o[0])]
        wide += [(p, ra, dec, f, 25) for ra, dec in GRID] if f < 1200 else []
    for spots in (near, wide):
        for k in range(0, len(spots), CPUS):  # a handful at a time: the first answer ends the search
            at = next((at for at in pool.map(lambda a: solve(*a), spots[k:k + CPUS]) if at), None)
            if at:
                return at
    return None


def place(lights):
    """Finds the place of every light that has none. The first of each series is looked for in the whole sky, the others near their neighbours."""
    tried = decide.digest([[p.sha, hints(p)] for p in lights], None)  # who had no place is asked again only when something is different: what comes out must not depend on when the button was pressed
    hopeless = {r[0] for r in db().execute("SELECT sha FROM unplaced WHERE tried = ?", (tried,))}
    todo = [p for p in lights if not p.at and p.sha not in hopeless]
    if not todo:
        return
    good = collections.Counter(min(LADDER, key=lambda k: abs(math.log(k / at[3]))) for _, at in books.told(db(), "place").values())
    done, last, tonight = 0, None, None

    def keep(p, at):
        nonlocal done
        done += 1
        say("place", done, len(todo))
        p.at = at
        if at:
            books.tell(db(), p.sha, "place", "look", at)
            db().execute("DELETE FROM unplaced WHERE sha = ?", (p.sha,))
        else:
            db().execute("INSERT OR REPLACE INTO unplaced VALUES (?, ?)", (p.sha, tried))

    say("place", 0, len(todo))
    with ThreadPoolExecutor(CPUS) as pool:
        starts = [p for i, p in enumerate(lights) if i % 12 == 0 or (p.exposure, p.iso) != (lights[i - 1].exposure, lights[i - 1].iso) or (p.when - lights[i - 1].when).total_seconds() > 600 + p.exposure]
        for p in starts:  # one at a time, the whole machine looks for it
            lens = p.lens if decide.CAMERAS[p.camera]["lens"] else 0
            if p in todo:
                at = last and solve(p, last[0], last[1], last[3], 3 if last[3] < 1200 else 1.5)
                keep(p, at or anywhere(p, pool, [lens] if lens else list(dict.fromkeys(([tonight] if tonight else [k for k, _ in good.most_common()]) + LADDER))))
            if p.at:
                last, tonight = p.at, tonight if lens else p.at[3]
        seen = [p for p in lights if p.at]

        def rest(p):
            for q in sorted((q for q in seen if q.lens == p.lens), key=lambda q: abs((q.when - p.when).total_seconds()))[:3]:
                at = solve(p, *q.at[:2], q.at[3], 2)
                if at:
                    return at
            return None

        others = [p for p in todo if p not in starts]
        for p, at in zip(others, pool.map(rest, others)):
            keep(p, at)
    shutil.rmtree(WORK + "/solve", ignore_errors=True)


# ---- what is to be made

def plan(night, lights, store, rows):
    """Writes down the pictures of a night; `rows` are those that it has. One that is made of other files than now, or by another recipe, goes back to `waiting`.
    Returns why some lights are in none, and what is to be made: (id, digest, group, sets)."""
    aside, todo, taken = collections.Counter("unplaced" for p in lights if not p.at), [], collections.Counter()
    had = {i: lights_of(i) for i in rows}
    for g in decide.groups([p for p in lights if p.at]):
        if len(g) < 3:
            aside["few"] += len(g)
            continue
        source, name = decide.called(g, CATALOG)
        taken[name] += 1
        name += f" ({taken[name]})" if taken[name] > 1 else ""
        sets, shas = decide.sets(g, store), {p.sha for p in g}
        parts = decide.parts(sets)
        digest = decide.digest(parts, DENOISE)
        i = max(had, key=lambda i: len(had[i] & shas), default=None)  # the same picture as before is the one that has most lights in common
        i = i if i and had[i] & shas else None
        had.pop(i, None)
        if i and (rows[i]["state"] == "thrown" or rows[i]["digest"] == digest and there(rows[i])):
            # Without `stretch` it is finished and delivered again: its name is another one.
            db().execute("""UPDATE pictures SET told = CASE WHEN object = :name AND night = :night THEN told ELSE json_remove(told, '$.stretch') END,
                         object = :name, night = :night, source = :source, state = CASE state WHEN 'gone' THEN 'done' ELSE state END WHERE id = :i""", {"name": name, "night": night, "source": source, "i": i})
            continue
        if i:
            unwanted(rows[i])
        db().execute("BEGIN")
        i = i or db().execute("INSERT INTO pictures DEFAULT VALUES").lastrowid
        db().execute("UPDATE pictures SET night = ?, object = ?, source = ?, digest = ?, recipe = ? WHERE id = ?", (night, name, source, digest, decide.RECIPE, i))
        db().execute("DELETE FROM parts WHERE picture = ?", (i,))
        db().executemany("INSERT INTO parts VALUES (?, ?, ?)", [(i, *p) for p in parts])
        if not books.state(db(), i, digest, "waiting"):  # thrown away at this moment
            db().execute("ROLLBACK")
            continue
        db().execute("COMMIT")
        todo.append((i, digest, g, sets))
    for i in had:  # its raw pictures are not here any more, or they are in another picture now
        gone(rows[i])
    return aside, todo


def lights_of(picture):
    return {r[0] for r in db().execute("SELECT sha FROM parts WHERE picture = ? AND role = 'light'", (picture,))}


def unwanted(row):
    """What waits for the denoise, of a set of files that is not the right one any more: nobody should spend a GPU on it."""
    shutil.rmtree(f"{WORK}/{row['digest']}", ignore_errors=True)


def gone(row):
    if row["state"] != "gone" and books.state(db(), row["id"], row["digest"], "gone"):
        unwanted(row)


def there(row):
    """Is what the books say of a picture still so?"""
    if row["state"] in ("done", "gone"):
        return bool(row["made"]) and all(os.path.exists(f"{STATE}/pictures/{row['id']}/{f}") for f in ("picture.jpg", "clean.fit"))
    return row["state"] == "denoise" and any(os.path.exists(f"{WORK}/{row['digest']}/{f}") for f in ("linear.fit", "clean.fit"))


def begun(row):
    """Is somebody taking the noise away at this moment? Who does it keeps a lock on the file, and loses it when he dies."""
    try:
        with open(f"{WORK}/{row['digest']}/linear.fit", "rb") as f:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except FileNotFoundError:
        pass
    return False


def put(source, target):
    """A copy that has its name only when it is whole."""
    shutil.copyfile(source, target + ".new")
    os.replace(target + ".new", target)


def make(i, digest, group, sets):
    """From `waiting` to `denoise`: the sum, the picture that the denoise wants, and one raw frame to compare."""
    w, keep = f"{WORK}/{digest}", f"{STATE}/pictures/{i}"
    used = [p for s in sets for role in ("light", "dark", "flat") for p in s[role]]
    if not books.state(db(), i, digest, "adding", "waiting"):  # thrown away since it was planned
        return
    say("add")
    shutil.rmtree(w, ignore_errors=True)
    os.makedirs(w + "/siril")
    os.makedirs(keep, exist_ok=True)
    log = keep + "/log.txt"
    open(log, "w").close()
    try:
        if not untouched(used):
            raise recipe.Failed("changed")
        went, found, white = recipe.add(w + "/siril", w + "/sum", sets, on_disk, log)
        at = group[len(group) // 2].at
        lights, notes = max((s["light"] for s in sets), key=len), []
        recipe.linear(w + "/siril", w + "/sum.fit", 0.03 if any(s["flat"] for s in sets) else 0.07, log)
        if not untouched(used):  # what Siril read is not what the books say
            raise recipe.Failed("changed")
        low, mid = recipe.stretch(w + "/siril/linear.fit")
        try:
            recipe.before(w + "/siril", on_disk(lights[len(lights) // 2]), w + "/siril/linear.fit", w + "/before.fit", log)
        except recipe.Failed:  # the picture is good without it
            notes.append("no before")
        put(w + "/sum.fit", keep + "/sum.fit")
        os.remove(w + "/sum.fit")
        old = json.loads(db().execute("SELECT told FROM pictures WHERE id = ?", (i,)).fetchone()[0] or "{}")
        told = {"sets": [{"exposure": s["exposure"], "iso": s["iso"]} | {r: len(s[r]) for r in ("light", "dark", "flat")} | {"used": len(some), "pattern": n in found, "white": n in white} for n, (s, some) in enumerate(zip(sets, went))],
                "used": sum(map(len, went)), "seconds": sum(p.exposure for some in went for p in some), "focal": round(at[3]), "camera": group[0].camera, "at": at[:3], "notes": notes,
                "folder": old.get("folder", "none")}  # there the one from before still lies
        os.replace(w + "/siril/linear.fit", w + ("/linear.fit" if DENOISE else "/clean.fit"))  # from here on the denoise sees it
        if not books.state(db(), i, digest, "denoise", "adding", low=low, mid=mid, told=json.dumps(told)):
            shutil.rmtree(w)
        shutil.rmtree(w + "/siril", ignore_errors=True)
    except Exception as e:
        failed(i, digest, "adding", e)


def failed(i, digest, was, e):
    if not isinstance(e, recipe.Failed):
        traceback.print_exc()
    if books.state(db(), i, digest, "failed", was, str(e) or type(e).__name__):  # otherwise the folder may be of who makes it again already
        shutil.rmtree(f"{WORK}/{digest}", ignore_errors=True)


def run():
    """All that the archive needs, from what lies in it now."""
    try:
        open(recipe.STARS, "rb").close()
    except FileNotFoundError:
        raise recipe.Failed("catalogue") from None
    say("read")
    keep = {r[0] for r in db().execute("SELECT digest FROM pictures WHERE state = 'denoise'")}
    for d in os.listdir(WORK):  # of a machine that went off in the middle
        if re.fullmatch(r"[0-9a-f]{64}", d) and d not in keep:
            shutil.rmtree(f"{WORK}/{d}", ignore_errors=True)
    writing, others = books.scan(db(), ARCHIVE, reading)
    writing += look_at_new()
    books.folders(db())
    pics = decide.pics(db())
    why = {p.sha: decide.aside(p) for p in pics}
    store, nights = [p for p in pics if not why[p.sha]], collections.defaultdict(list)
    for p in store:
        if p.kind == "light":
            nights[p.night].append(p)
    wrong = collections.defaultdict(collections.Counter)
    for p in pics:
        if why[p.sha]:
            wrong[p.night or ""][why[p.sha]] += 1
    books.desk(db(), "seen", {"pictures": len(pics), "writing": writing, "others": others})
    db().execute("DELETE FROM nights")
    for night in set(wrong) - set(nights):
        db().execute("INSERT INTO nights VALUES (?, ?)", (night, json.dumps(wrong[night])))
    where, had = {p.sha: night for night in nights for p in nights[night]}, collections.defaultdict(dict)
    for r in db().execute("SELECT * FROM pictures").fetchall():  # its night is the one of its raw pictures, and that is another one when their folder has another date
        now_in = collections.Counter(where[sha] for sha in lights_of(r["id"]) if sha in where).most_common(1)
        if now_in:
            had[now_in[0][0]][r["id"]] = dict(r)
        else:
            gone(r)
    for night in sorted(nights, reverse=True):
        lights = nights[night]
        place(lights)
        aside, todo = plan(night, lights, store, had[night])
        db().execute("INSERT OR REPLACE INTO nights VALUES (?, ?)", (night, json.dumps(aside + wrong[night])))
        for picture in todo:
            make(*picture)


def worker():
    """Waits for the button."""
    if db().execute("SELECT 1 FROM pictures WHERE state IN ('waiting', 'adding')").fetchone():
        books.press(db())  # the machine went off in the middle
    while True:
        pressed = books.desk(db(), "pressed") or 0
        if pressed == (books.desk(db(), "served") or 0):
            time.sleep(1)
            continue
        trouble = ""
        try:
            run()
        except Exception as e:
            traceback.print_exc()
            trouble = str(e) or type(e).__name__
        say()
        books.desk(db(), "trouble", trouble)
        books.desk(db(), "served", pressed)


# ---- what comes back from the denoise, and what the owner wants of a finished picture

def due():
    """What there is to do, from the books alone. A finished picture is stretched again when the stretch that it has is not the one that it should have."""
    out = []
    for row in db().execute("SELECT p.*, s.value AS his FROM pictures p LEFT JOIN said s ON s.picture = p.id AND s.what = 'stretch' WHERE state IN ('denoise', 'done', 'thrown') ORDER BY p.since"):
        told = json.loads(row["told"] or "{}")
        stretch = json.loads(row["his"]) if row["his"] else [row["low"], row["mid"]]
        if row["state"] == "thrown":
            out += [] if "out" in told else [(take_out, row, told)]
        elif row["state"] == "denoise" or told.get("stretch") != stretch and os.path.exists(f"{STATE}/pictures/{row['id']}/clean.fit"):
            out.append((finish, row, told, stretch))
    return out


def finish(row, told, stretch):
    """To `done`: the clean picture comes from the denoise and is kept, or is there already. Stretched, made small, and delivered."""
    i, digest, was = row["id"], row["digest"], row["state"]
    w, keep, last = f"{WORK}/{digest}", f"{STATE}/pictures/{i}", WORK + "/last"
    try:
        if was == "denoise":
            if os.path.exists(w + "/failed"):
                with open(w + "/failed") as f:
                    raise recipe.Failed("denoise: " + f.read())
            if not os.path.exists(w + "/clean.fit"):
                return
            for f in ("clean.fit", "before.fit"):
                if os.path.exists(f"{w}/{f}"):
                    put(f"{w}/{f}", f"{keep}/{f}")
        shutil.rmtree(last, ignore_errors=True)
        os.makedirs(last)
        for name, tiny, source in (("before", "before-small", "before"), ("picture", "small", "clean")):
            if name == "before" and "no before" in told["notes"]:
                continue
            small = recipe.develop(f"{keep}/{source}.fit", *stretch, f"{last}/{name}.jpg")
            told["size"] = small.size
            small.thumbnail((1200, 1200))
            small.save(f"{last}/{tiny}.jpg", quality=88)
        for f in os.listdir(last):
            if f.endswith(".jpg"):
                put(f"{last}/{f}", f"{keep}/{f}")
        shutil.rmtree(last)
        told |= {"stretch": stretch, "folder": deliver(row, told)}
        told.pop("out", None)  # it was thrown away once
        if books.state(db(), i, digest, "done", was, made=time.time(), told=json.dumps(told)):
            shutil.rmtree(w, ignore_errors=True)
    except Exception as e:
        failed(i, digest, was, e)


def home(row):
    """Where the finished picture belongs: <object>/<night>/processed, wherever its raw pictures lie now."""
    lights = db().execute("SELECT path FROM parts JOIN paths USING (sha) WHERE picture = ? AND role = 'light'", (row["id"],)).fetchall()
    at = collections.Counter(m[1] for m in (books.LAYOUT.fullmatch(r[0]) for r in lights) if m).most_common(1)
    name = row["object"].replace("/", "-").lstrip(".")
    return (at[0][0] if at else f"{name}/{row['night']}") + "/processed", f"{name} {row['night']}.jpg"


def ours(row, told):
    """The files in the archive that are this picture as we left it there. People move folders; and what they changed is not ours any more."""
    folder, name = home(row)
    known = {r[0] for r in db().execute("SELECT sha FROM delivered")} | {books.content(f)[0] for f in [f"{STATE}/pictures/{row['id']}/picture.jpg"] if os.path.exists(f)}
    places = dict.fromkeys((told.get("folder", "none"), f"{folder}/{os.path.basename(told.get('folder', 'none'))}", f"{folder}/{name}"))
    return [p for p in places if os.path.isfile(f"{DELIVER}/{p}") and books.content(f"{DELIVER}/{p}")[0] in known]


def remove(path):
    """First out of the books: a file that is missing there has been thrown away by its owner, not by us."""
    db().execute("DELETE FROM delivered WHERE path = ?", (path,))
    os.remove(f"{DELIVER}/{path}")


def deliver(row, told):
    """The finished picture to <object>/<night>/processed, where people work too. Ours is replaced; one that somebody changed or threw away stays as it is."""
    if not os.path.isdir(DELIVER):
        return "none"
    folder, name = home(row)
    path, new, mine = f"{folder}/{name}", f"{STATE}/pictures/{row['id']}/picture.jpg", ours(row, told)
    try:
        if os.path.exists(f"{DELIVER}/{path}"):
            if path not in mine:
                return "changed"
        elif db().execute("SELECT 1 FROM delivered WHERE path = ?", (path,)).fetchone():
            return "thrown"
        os.makedirs(f"{DELIVER}/{folder}", exist_ok=True)
        shutil.copyfile(new, f"{DELIVER}/{folder}/.darkroom-{row['id']}.new")  # a name of its own first, so that nobody sees half a picture
        os.replace(f"{DELIVER}/{folder}/.darkroom-{row['id']}.new", f"{DELIVER}/{path}")
        db().execute("INSERT OR IGNORE INTO delivered VALUES (?, ?)", (path, books.content(new)[0]))
        for old in mine:
            if old != path:  # the object has another name now
                remove(old)
        return path
    except OSError as e:
        print(f"{path}: {e}", file=sys.stderr, flush=True)
        return "refused"


def take_out(row, told):
    """Thrown away on the page: nobody denoises it any more, and what is ours leaves the archive. Without `stretch` it is stretched and delivered again when it comes back."""
    unwanted(row)
    folder = "none"
    try:
        for path in ours(row, told):
            remove(path)
    except OSError as e:
        print(f"{path}: {e}", file=sys.stderr, flush=True)
        folder = "refused"
    told = {k: v for k, v in told.items() if k != "stretch"} | {"folder": folder, "out": True}
    db().execute("UPDATE pictures SET told = ? WHERE id = ?", (json.dumps(told), row["id"]))


def finish_all():
    for do, *what in due():
        if do is take_out or not recipe.held():
            do(*what)


def finisher():
    while True:
        finish_all()
        time.sleep(2)
