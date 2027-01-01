#!/usr/bin/env python3
"""The stars that the sky's own list does not have, from Gaia DR3 (ESA), as tiles that the engine reads. Needs the internet, once; the results are kept.

usage: recipe.py fetch DIRECTORY        some 900 questions to the archive, 1.8 GB; what is there already is not asked for again
       recipe.py tiles DIRECTORY OUT    OUT is app/stars
       recipe.py places DIRECTORY > docker/sky/places.csv      the exact places of the engine's own stars; docker/sky/catalog.py puts them in
       recipe.py compare DIRECTORY      the sums for magnitude and colour, against the stars that both lists have

The engine's list (app/sky/data/stars) ends at magnitude 7 and has the names. Here are Gaia's stars to G 15 that it has not.
Gaia counts its stars along the same HEALPix curve that the tiles lie on, so the number of a star says its tile.
A tile has the brightest stars of its place; what is too much for one goes to its four children. So whoever looks at the whole sky loads little, and who looks near loads little too.
"""
import concurrent.futures
import json
import math
import pathlib
import struct
import sys
import time
import urllib.parse
import urllib.request
import zlib

import numpy as np

ARCHIVE = "https://gea.esac.esa.int/tap-server/tap/async"
LONGEST = 50000  # rows of one answer. The archive cuts what is longer, and does not say so
FAINTEST = 15
PIECE, FINE = 2, 6   # HEALPix orders: of a file of ours, and of the smallest part of it that is asked for
MANY = 4000      # stars in a tile
YEAR = 2027.0    # Gaia saw them in 2016.0. The engine moves a star only when it knows how far it is; here they are moved once, to now
# B-V for a BP-RP: the medians of `compare`.
COLOURS = np.array([(-0.125, -0.052), (0.125, 0.062), (0.375, 0.276), (0.625, 0.452), (0.875, 0.637), (1.125, 0.995), (1.375, 1.204), (1.625, 1.446), (1.875, 1.570), (2.125, 1.652)])
FIELDS = np.dtype([("id", ">i8"), ("ra", ">f8"), ("dec", ">f8"), ("pmra", ">f8"), ("pmdec", ">f8"), ("g", ">f4"), ("colour", ">f4")])
HERE = pathlib.Path(__file__).resolve().parents[2]


def again(act):
    """The archive has its moments."""
    for times in range(6):
        try:
            return act()
        except OSError as error:
            if times == 5:
                raise
            print("again:", str(error)[:200], file=sys.stderr, flush=True)
            time.sleep(5 * 2 ** times)


def get(url, data=None):
    def act():
        with urllib.request.urlopen(urllib.request.Request(url, data, headers={"User-Agent": "stargazer-recipe/1.0"}), timeout=300) as answer:
            return answer.geturl(), answer.read()
    return again(act)


def ask(query, form):
    def act():
        job, _ = get(ARCHIVE, urllib.parse.urlencode({"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": form, "PHASE": "RUN", "QUERY": query}).encode())
        while (phase := get(job + "/phase")[1].decode().strip()) in ("PENDING", "QUEUED", "EXECUTING"):
            time.sleep(1)
        if phase != "COMPLETED":
            raise OSError(f"{phase}: {' '.join(get(job + '/error')[1].decode().split())}")
        return get(job + "/results/result")[1]
    return again(act)


def table(raw):
    """The rows of the first table of a FITS file, whose columns must be ours."""
    at, heads = 0, []
    while len(heads) < 2:
        cards = {}
        while True:
            block = raw[at:at + 2880].decode("ascii")
            at += 2880
            lines = [block[i:i + 80] for i in range(0, 2880, 80)]
            cards |= {line[:8].strip(): line[10:].split("/")[0].strip().strip("'").strip() for line in lines}
            if "END" in cards:
                break
        heads.append(cards)
    cards = heads[1]
    assert int(cards["NAXIS1"]) == FIELDS.itemsize, cards
    assert [cards[f"TFORM{i + 1}"].lstrip("1") for i in range(len(FIELDS))] == ["K", "D", "D", "D", "D", "E", "E"], cards
    return np.frombuffer(raw, FIELDS, int(cards["NAXIS2"]), at)


def count(query):
    return [[int(float(x)) for x in line.split(",")] for line in ask(query, "csv").decode().split()[1:]]


def fetch(where):
    where.mkdir(parents=True, exist_ok=True)

    def keep(name, asks):
        """asks: [(query, how many rows it must give)]"""
        path = where / name
        if path.exists():
            return
        rows = []
        for query, many in asks:
            rows.append(table(ask(query, "fits")))
            assert len(rows[-1]) == many <= LONGEST, (name, query, len(rows[-1]), many)
        part = path.with_suffix(".part")
        np.concatenate(rows).astype(FIELDS).tofile(part)  # without it numpy turns the bytes round
        part.rename(path)

    one = 1 << (35 + 2 * (12 - FINE))
    there = dict(count(f"SELECT FLOOR(source_id / {one}) AS n, COUNT(*) AS many FROM gaiadr3.gaia_source WHERE phot_g_mean_mag < {FAINTEST} GROUP BY n"))
    print(sum(there.values()), "stars", flush=True)

    def asks(piece):
        size, first, many = 4 ** (FINE - PIECE), None, 0
        for n in range(piece * size, (piece + 1) * size + 1):
            if first is not None and (n == (piece + 1) * size or many + there.get(n, 0) > LONGEST):
                yield (f"SELECT source_id, ra, dec, pmra, pmdec, phot_g_mean_mag, bp_rp FROM gaiadr3.gaia_source WHERE phot_g_mean_mag < {FAINTEST} "
                       f"AND source_id BETWEEN {first * one} AND {n * one - 1}", many)
                first, many = None, 0
            first = n if first is None else first
            many += there.get(n, 0)

    with concurrent.futures.ThreadPoolExecutor(4) as some:
        for _ in some.map(lambda n: keep(f"{n}.rows", asks(n)), range(12 * 4 ** PIECE)):
            pass
    if not (where / "hipparcos.csv").exists():
        parts = [ask(f"SELECT source_id, original_ext_source_id AS hip FROM gaiadr3.hipparcos2_best_neighbour WHERE original_ext_source_id BETWEEN {a} AND {a + 29999}", "csv").decode().split()[1:] for a in range(0, 120000, 30000)]
        assert sum(map(len, parts)) == count("SELECT COUNT(*) AS many FROM gaiadr3.hipparcos2_best_neighbour")[0][0]
        (where / "hipparcos.csv").write_text("\n".join(["source_id,hip", *sum(parts, [])]))
    if not (where / "places.csv").exists():
        (where / "places.csv").write_bytes(ask("SELECT hip, ra, dec, pm_ra, pm_de, hp_mag FROM public.hipparcos_newreduction WHERE hp_mag < 7.8", "csv"))  # 31169 rows


def ours():
    """The stars of the engine's own list."""
    sys.path.insert(0, str(HERE / "docker/sky"))
    from catalog import rows
    return [row for path in sorted((HERE / "app/sky/data/stars").glob("Norder*/Dir0/*.eph")) for row in rows(str(path))]


def placed(where, year):
    """Where the engine's own stars were or are, in degrees: {hip: (ra, dec)}, from the Hipparcos catalogue (ESA; van Leeuwen's reduction of 2007), which is of 1991.25."""
    there = {int(hip): [float(x) for x in rest] for hip, *rest in (line.split(",") for line in (where / "places.csv").read_text().split()[1:])}
    for hip in sorted(s["hip"] for s in ours()):
        ra, dec, east, north, _ = there[hip]
        east, north = (speed * (year - 1991.25) / 3.6e6 for speed in (east, north))  # thousandths of a second of arc in a year
        yield hip, (ra + east / math.cos(math.radians(dec))) % 360, dec + north


def places(where):
    """In the engine's sample data they are rounded: MEASURED, up to 23 seconds of arc beside it, the quick ones a minute."""
    for hip, ra, dec in placed(where, 2000):
        print(f"{hip},{ra:.5f},{dec:.5f}")


def numbers(where):
    """Gaia's number of each star of the Hipparcos catalogue: {hip: source_id}."""
    lines = (where / "hipparcos.csv").read_text().split()[1:]
    return {int(hip): int(source) for source, hip in (line.replace('"', "").split(",") for line in lines)}


def vectors(ra, dec):
    ra, dec = np.radians(ra), np.radians(dec)
    return np.stack([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)], 1)


def shared(where):
    """Gaia's numbers of the stars that the engine has: those of the archive's own table, and the brightest star within 3 seconds of arc in Gaia's year, because the table lacks a fifth of them and
    sometimes names the companion. MEASURED on 2041 that it lacks: 2034 have their own self there, the last at 2.5; what is nearest at 4.2 and more are companions, of Rigel, Sirius, the North Star and the like, which are to be seen."""
    source = numbers(where)
    hips, *places = np.array(list(placed(where, 2016))).T
    there, brightest, number = vectors(*places), np.full(len(hips), 99.0), np.zeros(len(hips), np.int64)
    for _, stars in pieces(where):
        stars = stars[stars["g"] < 9]
        seen = vectors(stars["ra"], stars["dec"])
        for some in np.array_split(np.arange(len(hips)), 50):
            one, other = np.nonzero(np.linalg.norm(there[some, None] - seen[None], axis=2) < math.radians(3 / 3600))
            for n, star in zip(some[one], stars[other]):
                if star["g"] < brightest[n]:
                    brightest[n], number[n] = star["g"], star["id"]
    return np.array(sorted({source[hip] for hip in hips.astype(int) if hip in source} | set(number[number > 0].tolist())))


def visual(g, colour):
    """Johnson's V from Gaia's G and BP-RP: Gaia DR3 documentation, table 5.9, which is good from -0.5 to 5. A star without a colour keeps its G."""
    c = np.clip(np.nan_to_num(colour), -0.5, 5)
    return np.where(np.isnan(colour), g, g + 0.02704 - 0.01424 * c + 0.2156 * c ** 2 - 0.01426 * c ** 3)


def pieces(where):
    for n in range(12 * 4 ** PIECE):
        stars = np.fromfile(where / f"{n}.rows", FIELDS)
        assert (stars["id"] >> 35 + 2 * (12 - PIECE) == n).all(), n
        yield n, stars


def both(where):
    """The stars that are in both lists: Gaia's G and BP-RP, our V and B-V."""
    source = numbers(where)
    known = {source[s["hip"]]: (s["vmag"], s["bv"]) for s in ours() if s["hip"] in source}
    ids = np.array(sorted(known))
    out = []
    for _, stars in pieces(where):
        found = stars[np.isin(stars["id"], ids)]
        out += [(s["g"], s["colour"], *known[int(s["id"])]) for s in found]
    return np.array(out, float)


def compare(where):
    g, colour, v, bv = both(where).T
    print(len(g), "stars in both lists; our V minus the one from Gaia, by BP-RP: median, and half of them within")
    for a in np.arange(-0.5, 4, 0.25):
        some = (colour >= a) & (colour < a + 0.25)
        if some.sum() > 10:
            off = v[some] - visual(g[some], colour[some])
            print(f"{a:5.2f} {some.sum():5d} {np.median(off):6.3f} {np.median(abs(off - np.median(off))):6.3f}   B-V {np.nanmedian(bv[some]):6.3f}")


ROW = np.dtype([("gaia", "<u8"), ("vmag", "<f4"), ("ra", "<f4"), ("de", "<f4"), ("bv", "<f4")])
UNITS = {"vmag": 3 << 16, "ra": 1 << 16, "de": 1 << 16}  # src/eph-file.h


def rows(stars):
    """As the engine wants them. Less than anybody can see is rounded away, because noise cannot be packed: 1/64 of a magnitude, 0.05 seconds of arc."""
    out = np.empty(len(stars), ROW)
    years = YEAR - 2016
    moved = lambda speed: np.nan_to_num(speed) * years / 3.6e6
    fine = lambda x, n: np.round(x * n) / n
    dec = stars["dec"] + moved(stars["pmdec"])
    ra = (stars["ra"] + moved(stars["pmra"]) / np.cos(np.radians(stars["dec"]))) % 360
    out["gaia"], out["ra"], out["de"] = stars["id"], fine(np.radians(ra), 1 << 22), fine(np.radians(dec), 1 << 22)
    out["vmag"] = fine(visual(stars["g"], stars["colour"]), 64)
    out["bv"] = fine(np.interp(np.nan_to_num(stars["colour"], nan=COLOURS[4][0]), *COLOURS.T), 64)
    return out


def chunk(kind, data):
    return kind + struct.pack("<i", len(data)) + data + struct.pack("<I", zlib.crc32(data))


def write(out, order, pix, stars, children):
    at, head = 0, struct.pack("<iQ4i", 3, pix + 4 * 4 ** order, 1, ROW.itemsize, len(ROW), len(stars))
    for name in ROW.names:
        kind, start = ROW.fields[name]
        head += struct.pack("<4s4s3i", name.encode(), {"u": b"Q", "f": b"f"}[kind.kind], UNITS.get(name, 0), start, kind.itemsize)
    raw = np.frombuffer(stars.tobytes(), np.uint8).reshape(len(stars), ROW.itemsize).T.tobytes()
    packed = zlib.compress(raw, 9)
    path = out / f"Norder{order}/Dir{pix // 10000 * 10000}/Npix{pix}.eph"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"EPHE" + struct.pack("<i", 2) + chunk(b"JSON", json.dumps({"children_mask": children}).encode()) + chunk(b"STAR", head + struct.pack("<2i", len(raw), len(packed)) + packed))


def split(out, order, pix, stars):
    """The brightest stay, the others go to the children. Returns how many tiles that made."""
    if len(stars) <= MANY:
        write(out, order, pix, stars, 0)
        return 1
    first = np.argpartition(stars["vmag"], MANY)
    rest = stars[np.sort(first[MANY:])]
    child = (rest["gaia"] >> np.uint64(35 + 2 * (12 - order - 1))).astype(np.int64) - 4 * pix
    parts = [rest[child == n] for n in range(4)]
    write(out, order, pix, stars[np.sort(first[:MANY])], sum(1 << n for n in range(4) if len(parts[n])))
    return 1 + sum(split(out, order + 1, 4 * pix + n, part) for n, part in enumerate(parts) if len(part))


def tiles(where, out):
    assert not out.exists(), f"{out} is there already"
    known = shared(where)
    faint, bright, many, files, parts = -99, 99, 0, 0, []
    for n, stars in pieces(where):
        parts.append(rows(stars[~np.isin(stars["id"], known)]))
        if n % 4 ** PIECE == 4 ** PIECE - 1:
            stars = np.sort(np.concatenate(parts), order="gaia")
            files += split(out, 0, n >> 2 * PIECE, stars)
            faint, bright, many, parts = max(faint, stars["vmag"].max()), min(bright, stars["vmag"].min()), many + len(stars), []
    # The engine reads min_vmag and max_vmag: what is fainter than it draws now it does not ask for.
    (out / "properties").write_text(f"hips_order_min           = 0\nmin_vmag                 = {bright:.2f}\nmax_vmag                 = {faint:.2f}\ntype                     = stars\nhips_tile_format         = eph\n")
    print(many, "stars,", files, "tiles,", sum(f.stat().st_size for f in out.rglob("*.eph")) // 1000000, "MB")


if sys.argv[1:2] == ["fetch"] and len(sys.argv) == 3:
    fetch(pathlib.Path(sys.argv[2]))
elif sys.argv[1:2] == ["places"] and len(sys.argv) == 3:
    places(pathlib.Path(sys.argv[2]))
elif sys.argv[1:2] == ["tiles"] and len(sys.argv) == 4:
    tiles(*map(pathlib.Path, sys.argv[2:]))
elif sys.argv[1:2] == ["compare"] and len(sys.argv) == 3:
    compare(pathlib.Path(sys.argv[2]))
else:
    sys.exit(__doc__)
