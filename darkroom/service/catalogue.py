#!/usr/bin/env python3
"""Makes the catalogue by which Darkroom finds white: catalogue.py FOLDER writes FOLDER/colours.dat, beside Siril's own. It takes about an hour, and needs the network and numpy; what has come is kept, so it can be
stopped and started again.

The stars are those of Gaia DR3 (ESA) down to magnitude 15 and as far south as a telescope in Italy sees, with the colour that they have from here, BP-RP, with the dust before them. (Siril's
catalogue has only their temperature, which knows nothing of the dust.) Down to 15 because the sets measured so far have hardly a fainter star that counts, and only colours from 0.4 to 1.6,
where the line that the white is read from is straight.

The file: 181 numbers of 64 bits, where each degree of declination begins (from -90) and where the last one ends, counted in stars; then 12 bytes for each star: right ascension and
declination in degrees, magnitude and colour in thousandths."""
import gzip
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from white import STAR

ARCHIVE, MOST = "https://gea.esac.esa.int/tap-server/tap/async", 50000  # so many rows are the most that it gives to somebody without a name


def web(url, data=None):
    for n in range(8):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, {"User-Agent": "python-tap"}), timeout=120) as r:
                return r.geturl(), r.read()
        except OSError as e:
            if isinstance(e, urllib.error.HTTPError) and e.code < 500:
                raise
            time.sleep(2 ** n)
    raise SystemExit("no answer from the archive")


def ask(adql):
    """The rows, or None when the archive gave up: after a minute it does."""
    job, _ = web(ARCHIVE, urllib.parse.urlencode({"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "PHASE": "RUN", "QUERY": adql}).encode())
    while (phase := web(job + "/phase")[1].decode().strip()) in ("PENDING", "QUEUED", "EXECUTING"):
        time.sleep(1)
    if phase != "COMPLETED":
        return None
    said = web(job + "/results/result")[1]
    return [line.split(",") for line in (gzip.decompress(said) if said[:2] == b"\x1f\x8b" else said).decode().splitlines()[1:]]


def tile(level, n):
    """The stars of one tile of the sky (HEALPix, whose number is the beginning of Gaia's own); of its four quarters, when it has too many."""
    size = 4 ** (12 - level) * 2 ** 35
    rows = ask(f"SELECT ra, dec, phot_g_mean_mag, bp_rp FROM gaiadr3.gaia_source_lite WHERE source_id BETWEEN {n * size} AND {(n + 1) * size - 1} "
               "AND phot_g_mean_mag < 15 AND bp_rp BETWEEN 0.4 AND 1.6 AND dec > -35")
    if rows is None or len(rows) >= MOST:
        return np.concatenate([tile(level + 1, 4 * n + k) for k in range(4)])
    return np.array([(float(r), float(d), round(float(g) * 1000), round(float(c) * 1000)) for r, d, g, c in rows], STAR)


def main(folder):
    def fetch(n):
        path = f"{tiles}/{n:04d}.npy"
        if not os.path.exists(path):
            np.save(path + ".new.npy", tile(4, n))
            os.rename(path + ".new.npy", path)
            print(n, flush=True)
        return np.load(path)
    tiles = folder + "/colours"
    os.makedirs(tiles, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        stars = np.concatenate(list(pool.map(fetch, range(12 * 4 ** 4))))
    stars = stars[np.lexsort((stars["ra"], np.floor(stars["dec"])))]
    with open(folder + "/colours.new", "wb") as f:
        f.write(np.searchsorted(np.floor(stars["dec"]), np.arange(-90, 91)).astype("<i8").tobytes())
        f.write(stars.tobytes())
    os.replace(folder + "/colours.new", folder + "/colours.dat")
    shutil.rmtree(tiles)
    print(len(stars), "stars")


if __name__ == "__main__":
    main(sys.argv[1])
