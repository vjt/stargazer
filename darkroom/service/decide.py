"""What goes with what: which pictures make one sum, with which darks and flats, and whether a finished picture is still made of the right files.
Nothing here opens a file or starts a program."""
import collections
import datetime as dt
import hashlib
import json
import math
import os
import re

from books import told

RECIPE = 3  # one more whenever recipe.py or denoise.py makes other pixels from the same files: then every picture is made again
# Size of a pixel in microns, and what the camera adds to every point, at every ISO: with it a flat needs no bias pictures. Read on darks and bias of
# the 6D from ISO 100 to 3200; not known for the 7D, whose flats are therefore not used. lens: is the focal length in its files to be believed?
CAMERAS = {"Canon EOS 6D": {"pixel": 6.54, "offset": 2048, "lens": True}, "Canon EOS 7D": {"pixel": 4.29, "offset": None, "lens": False}}


class Pic:
    def __init__(self, **facts):
        self.__dict__ = {"at": None, "object": None, "damaged": None, "dated": None, "lens": 0, "warm": None, "paths": ()} | facts
        self.when = dt.datetime.fromisoformat(self.taken) if self.taken else None
        self.clock = (self.when - dt.timedelta(hours=12)).date().isoformat() if self.when else None
        self.night = self.dated or self.clock


def pics(db):
    """Every content that lies in the archive, once, whatever its names are. In the order of the night."""
    where, kinds, places, objects, nights = {}, told(db, "kind"), told(db, "place"), told(db, "object"), told(db, "night")
    for path, sha in db.execute("SELECT path, sha FROM paths ORDER BY path"):
        where.setdefault(sha, []).append(path)
    out = [Pic(**dict(r), paths=where[r["sha"]], kind=kinds.get(r["sha"], (0, "unsure"))[1], at=places.get(r["sha"], (0, None))[1], object=objects.get(r["sha"]),
               dated=nights.get(r["sha"], (0, None))[1])
           for r in db.execute("SELECT * FROM files") if r["sha"] in where]
    return sorted(out, key=lambda p: (p.taken or "", os.path.basename(p.paths[0]), p.sha))


def aside(p):
    """Why this one cannot be in a sum, or None. For what is not a light the reason is the same or none."""
    if p.damaged:
        return "damaged"
    if not p.when:
        return "undated"
    if p.kind == "unsure":
        return "unsure"
    if p.camera not in CAMERAS:
        return "camera"
    if p.kind == "light" and p.exposure < 5:
        return "short"
    if p.kind == "light" and p.lens and p.lens < 70 and CAMERAS[p.camera]["lens"]:
        return "wide"
    return None


def days(p, q):
    """How many nights are between two pictures. The date of a folder is right: a person wrote it, or the telescope. The clock of a camera may be wrong by months, and then says only
    how much later one picture is than another: so clock against clock, unless both have a folder."""
    a, b = (p.dated, q.dated) if p.dated and q.dated else (p.clock, q.clock)
    return abs((dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days)


def far(a, b):
    return math.hypot((((a[0] - b[0]) * 15 + 180) % 360 - 180) * math.cos(math.radians(a[1])), a[1] - b[1])


def groups(lights):
    """Lights of one night that look at the same place with the same telescope; the one with most light first."""
    out = []
    for p in lights:
        g = next((g for g in out if g[0].camera == p.camera and abs(math.log(g[0].at[3] / p.at[3])) < 0.05 and far(g[0].at, p.at) < 0.35 * p.at[2]), None)
        g.append(p) if g else out.append([p])
    return sorted(out, key=lambda g: -sum(p.exposure for p in g))


def darks_for(lights, store):
    """The darks of one night, whichever it is, that were as warm as these pictures: a dark does not know the telescope, only temperature, exposure and ISO."""
    p, nights, middle = lights[0], collections.defaultdict(list), lambda v: sorted(v)[len(v) // 2]
    heat = [q.warm for q in lights if q.warm is not None]
    for q in store:
        if q.kind == "dark" and (q.camera, q.iso) == (p.camera, p.iso) and abs(q.exposure - p.exposure) <= 0.1 * p.exposure and q.warm is not None:
            nights[q.night].append(q)
    nights = [v for v in nights.values() if len(v) >= 3]
    return min(nights, key=lambda v: (abs(middle([q.warm for q in v]) - middle(heat)), days(v[0], p))) if nights and heat else []


def flats_for(p, store):
    """Only of the same night: measured, the good flats of one night leave bright corners on the pictures of another, the camera had been off in between.
    The ISO does not matter."""
    isos = collections.defaultdict(list)
    for q in store:
        if q.kind == "flat" and (q.camera, q.lens) == (p.camera, p.lens) and days(q, p) == 0 and CAMERAS[q.camera]["offset"]:
            isos[q.iso].append(q)
    best = max(isos.values(), key=len, default=[])
    return best if len(best) >= 8 else []


def sets(group, store):
    """The parts of one sum: the lights by exposure and ISO, each with its darks and flats. Exposures much shorter than the longest stay out."""
    by = collections.defaultdict(list)
    for p in group:
        by[(round(p.exposure, 1 if p.exposure < 10 else 0), p.iso)].append(p)
    longest, most = max(k[0] for k in by), max(map(len, by.values()))
    by = {k: v for k, v in by.items() if len(v) >= 3 and k[0] >= longest / 4} or {k: v for k, v in by.items() if len(v) == most}
    return [{"exposure": k[0], "iso": k[1], "light": v, "dark": darks_for(v, store), "flat": flats_for(v[0], store)} for k, v in by.items()]


def parts(sets):
    return sorted({(role, p.sha) for s in sets for role in ("light", "dark", "flat") for p in s[role]})


def digest(parts, denoise):
    """The name of what comes out: another set of files, or another recipe, is another name."""
    return hashlib.sha256(json.dumps([RECIPE, denoise, parts]).encode()).hexdigest()


def name(at, catalog):
    """What the telescope looked at, from where it looked: famous, large, bright and near the middle wins."""
    best = None
    for names, kind, ra, dec, mag, size in catalog:
        d = far((ra, dec), at)
        if d > at[2] * 0.4:
            continue
        messier = next((n for n in names if re.fullmatch(r"M \d+", n)), None)
        score = (6 if messier else 3 if kind != "*" else 0) - d / at[2] * 8 - (mag if mag is not None else 8) * 0.4 + min(size or 0, 60) / 30
        if best is None or score > best[0]:
            best = score, messier or names[0]
    return best[1] if best else f"{at[0]:.2f}h{at[1]:+.1f}"


def called(group, catalog):
    """(source, name of the object). People and the telescope know better than the catalogue."""
    for source in ("book", "folder"):
        said = [p.object[1] for p in group if p.object and p.object[0] == source]
        if said:
            return source, collections.Counter(said).most_common(1)[0][0]
    return "look", name(group[len(group) // 2].at, catalog)
