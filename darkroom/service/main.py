"""usage: main.py serve       the page (on port 8080, or PORT), and the worker
       main.py catalogue   downloads the star catalogue that Siril reads (1.5 GB on disk), once"""
import bz2
import contextlib
import fcntl
import hashlib
import json
import os
import re
import signal
import sys
import threading
import traceback
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

import books
import fits
import recipe
import work

PAGE = os.environ.get("PAGE", os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/page")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".jpg": "image/jpeg", ".txt": "text/plain; charset=utf-8"}
# Gaia DR3, positions and temperatures of the stars, by the authors of Siril: https://zenodo.org/records/14692304. The sum is of the unpacked file.
CATALOGUE = "https://zenodo.org/api/records/14692304/files/siril_cat_healpix8_astro.dat.bz2/content"
SHA256 = "2fa40c93fe115235d35c5050757f2ef60a326a6f3030f87be1598c016fcb2388"


def said(db):
    """picture -> what its owner said of it."""
    out = {}
    for picture, what, value in db.execute("SELECT picture, what, value FROM said"):
        out.setdefault(picture, {})[what] = json.loads(value)
    return out


def all_there_is(db):
    """What the page shows."""
    nights, his = {}, said(db)
    for r in db.execute("SELECT * FROM nights"):
        nights[r["night"]] = {"night": r["night"], "aside": json.loads(r["aside"]), "pictures": []}
    for r in db.execute("SELECT * FROM pictures ORDER BY id"):
        night = nights.setdefault(r["night"], {"night": r["night"], "aside": {}, "pictures": []})
        night["pictures"].append({k: r[k] for k in ("id", "object", "state", "since", "made")} | {"why": json.loads(r["why"]) if r["why"] else None, "told": json.loads(r["told"]) if r["told"] else None,
                                  "measured": [r["low"], r["mid"]], "said": his.get(r["id"], {}), "begun": r["state"] == "denoise" and work.begun(r)})
    desk = {k: books.desk(db, k) for k in ("pressed", "served", "trouble", "seen")}
    return {"busy": desk["pressed"] != desk["served"], "now": dict(work.now), "held": recipe.held(), "trouble": desk["trouble"], "seen": desk["seen"],
            "nights": sorted(nights.values(), key=lambda n: n["night"], reverse=True)}


def published(db):
    """For another program: what the owner wants to be seen. Who publishes, and where, is not our business."""
    his = said(db)
    return [{"id": r["id"], "object": r["object"], "night": r["night"], "made": r["made"], "picture": f"/pictures/{r['id']}/picture.jpg", "data": json.loads(r["told"])}
            for r in db.execute("SELECT * FROM pictures WHERE made AND state != 'thrown' ORDER BY night, id") if "published" in his.get(r["id"], {})]


class Door(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60  # somebody who went away

    def answer(self, code, body=b"", kind="text/plain", keep=False, **more):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        if code != 304:  # there it would be the length of what is not sent
            self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=31536000, immutable" if keep else "no-cache")
        for header in more.items():
            self.send_header(*header)
        self.send_header("Content-Security-Policy", "default-src 'self'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def file(self, path, keep=False):
        try:
            with open(path, "rb") as f:
                self.answer(200, f.read(), TYPES[os.path.splitext(path)[1]], keep)
        except FileNotFoundError:
            self.answer(404)

    def list(self, what):
        """The page asks every two seconds: what it has already is not sent again."""
        with contextlib.closing(books.books(work.STATE)) as db:
            body = json.dumps(what(db)).encode()
        tag = f'"{hashlib.sha256(body).hexdigest()}"'
        same = self.headers.get("If-None-Match") == tag
        self.answer(304 if same else 200, b"" if same else body, "application/json", ETag=tag)

    def points(self, path, ask):
        """The numbers of the picture before the stretch, for who wants to see another one while he moves a finger (page/stretch.js): how many points of the green layer have
        each value, or every n-th point of a part of it."""
        try:
            if "step" not in ask:
                body = np.bincount(fits.codes(path, slice(1, 2)).ravel(), minlength=65536).astype("<u4")
            else:
                x, y, w, h, step = (int(ask[k][0]) for k in ("x", "y", "w", "h", "step"))
                body = fits.codes(path, rows=slice(y, y + h, step), columns=slice(x, x + w, step))
        except FileNotFoundError:
            return self.answer(404)
        except (KeyError, ValueError):
            return self.answer(400)
        self.answer(200, body.tobytes(), "application/octet-stream", True)

    def do_GET(self):
        path, _, ask = self.path.partition("?")  # of a picture the page asks with the time it was made
        picture = re.fullmatch(r"/pictures/(\d+)/((?:picture|small|before|before-small)\.jpg|log\.txt)", path)
        points = re.fullmatch(r"/pictures/(\d+)/(clean|before)\.points", path)
        if path == "/state":
            self.list(all_there_is)
        elif path == "/published":
            self.list(published)
        elif picture:
            self.file(f"{work.STATE}/pictures/{picture[1]}/{picture[2]}", bool(ask))
        elif points:
            self.points(f"{work.STATE}/pictures/{points[1]}/{points[2]}.fit", urllib.parse.parse_qs(ask))
        elif path in ("/", "/page.js", "/view.js", "/stretch.js", "/text.js", "/style.css"):
            self.file(PAGE + (path if path != "/" else "/index.html"))
        else:
            self.answer(404)

    do_HEAD = do_GET

    def do_POST(self):
        self.close_connection = True  # what it may have sent is not read
        path, _, ask = self.path.partition("?")
        order = re.fullmatch(r"/pictures/(\d+)/(%s)" % "|".join(books.ORDERS), path)
        if not order and path != "/process":
            return self.answer(404)
        origin = self.headers.get("Origin")  # a page of somebody else must not press the button
        if origin and origin.partition("://")[2] != self.headers.get("Host"):
            return self.answer(403)
        value = None
        if order and order[2] == "stretch":
            try:
                value = low, mid = [float(urllib.parse.parse_qs(ask)[k][0]) for k in ("low", "mid")]
            except (KeyError, ValueError):
                return self.answer(400)
            if not (0 <= low < 1 and 0 < mid < 1):  # what Siril's mtf takes
                return self.answer(400)
        with contextlib.closing(books.books(work.STATE)) as db:
            done = books.order(db, int(order[1]), order[2], value) if order else books.press(db) or True
        self.answer(202 if done else 409)

    def log_message(self, *a):
        pass


def catalogue():
    """Unpacks while it downloads; the file gets its name only when it is the right one."""
    if os.path.exists(recipe.STARS):
        return print("it is there already")
    sha, unpack, done = hashlib.sha256(), bz2.BZ2Decompressor(), 0
    os.makedirs(os.path.dirname(recipe.STARS), exist_ok=True)
    with urllib.request.urlopen(CATALOGUE, timeout=60) as r, open(recipe.STARS + ".new", "wb") as f:
        while block := r.read(1 << 20):
            data = unpack.decompress(block)
            sha.update(data)
            f.write(data)
            done += len(block)
            if done >> 20 & 63 == 0:
                print(done >> 20, "MB", flush=True)
    if sha.hexdigest() != SHA256:
        os.remove(recipe.STARS + ".new")
        sys.exit("not the file that was expected, or not all of it: start again")
    os.rename(recipe.STARS + ".new", recipe.STARS)
    print("done")


def vital(work):
    """A thread that dies takes the service with it: better started again by Docker than a page behind which nobody works."""
    try:
        work()
    except BaseException:
        traceback.print_exc()
        os._exit(1)


def serve():
    signal.signal(signal.SIGTERM, lambda *a: os._exit(0))  # nothing to save: the books are always up to date
    lock = open(work.STATE + "/lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("another Darkroom works in this state folder")
    books.books(work.STATE).close()  # says at once if the state folder is not ours to write
    recipe.held()  # or if HOLD is in a folder that we may not read
    for f in (work.worker, work.finisher):
        threading.Thread(target=vital, args=(f,), daemon=True).start()
    port = int(os.environ.get("PORT", 8080))
    print("Darkroom on port", port, flush=True)
    ThreadingHTTPServer(("", port), Door).serve_forever()


if __name__ == "__main__":
    {"serve": serve, "catalogue": catalogue}.get(" ".join(sys.argv[1:]), lambda: sys.exit(__doc__))()
