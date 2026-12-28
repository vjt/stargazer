#!/usr/bin/env python3
"""What the app knows of an object besides its place, and its pictures. Needs the internet, once; the results are kept.

usage: recipe.py facts               > app/objects.json     (in the repository)
       recipe.py pictures DIRECTORY  what is there already is not asked for again

Facts: OpenNGC (CC BY-SA 4.0) for the constellation, the two axes, the brightness of the surface and Caldwell's list; Wikidata (CC0)
for the distance, the middle one of all that it has. A distance that nobody gives is left out.
Pictures: the Digitized Sky Survey in colours, cut by the hips2fits service of the CDS, Strasbourg. Not free for everything: see
LICENSE-pictures.txt. Each one has the object in the middle and north up, and its width is known, so that a frame can be drawn on it.
"""
import concurrent.futures
import csv
import io
import json
import pathlib
import re
import statistics
import sys
import time
import urllib.parse
import urllib.request

OPENNGC = "https://raw.githubusercontent.com/mattiaverga/OpenNGC/d839b002484f4de9b3c3ead060df2bf12bc1e072/database_files/"
WIKIDATA = "https://query.wikidata.org/sparql"
CUTS = "https://alasky.cds.unistra.fr/hips-image-services/hips2fits"
LIGHT_YEARS = {"Q531": 1, "Q12129": 3.2616, "Q11929860": 3261.6, "Q3773454": 3261564}  # light year, parsec, kilo-, megaparsec
# Where OpenNGC gives Caldwell's number to another part of the same thing, or to one that the catalogue of the sky does not have.
CALDWELL = {14: "NGC 884", 37: "NGC 6885", 49: "NGC 2237", 50: "NGC 2244"}
NOT_SEEN = {99}  # the Coalsack: a hole in the Milky Way for the naked eye
TYPES = {"G": "G", "OCl": "OpC", "GCl": "GlC", "PN": "PN", "SNR": "SNR", "Cl+N": "Cl*"}  # OpenNGC's to the engine's (SIMBAD's); the rest is nebulae
WIDE = 180   # arc minutes: more than most telescopes see at once
HERE = pathlib.Path(__file__).resolve().parents[2]


def get(url, seconds=60, **headers):
    for again in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "stargazer-recipe/1.0", **headers}), timeout=seconds) as answer:
                return answer.read()
        except OSError as error:
            if again == 4:
                raise
            print("again:", error, file=sys.stderr)
            time.sleep(65 if getattr(error, "code", 0) == 429 else 5 * 2 ** again)  # Wikidata sometimes allows one question a minute


def deep():
    """The objects of the search that are not stars: (names, RA hours, DEC, size in arc minutes)."""
    rows = json.loads((HERE / "app/sky/catalog.json").read_text())
    return [(names, ra, dec, size) for names, kind, ra, dec, _, size in rows if kind != "*"]


def key(names):
    """What an object is called in our files: its NGC or IC number, else the one of Messier, else its name."""
    return next((n for p in (r"(NGC|IC) \d+", r"M \d+", ".+") for n in names if re.fullmatch(p, n)))


def distances(codes):
    found = {}
    for part in (codes[i:i + 250] for i in range(0, len(codes), 250)):
        values = " ".join(f'"{c}"' for c in part)
        query = f"SELECT ?code ?far ?unit WHERE {{ VALUES ?code {{ {values} }} ?o wdt:P528 ?code ; p:P2583/psv:P2583 [wikibase:quantityAmount ?far; wikibase:quantityUnit ?unit] }}"
        text = get(WIKIDATA + "?" + urllib.parse.urlencode({"query": query}), Accept="text/csv").decode()
        for row in csv.DictReader(io.StringIO(text)):
            unit = LIGHT_YEARS.get(row["unit"].rsplit("/", 1)[-1])
            if unit and float(row["far"]) > 0:
                found.setdefault(row["code"], []).append(float(row["far"]) * unit)
    return found


def facts():
    known, numbered = {}, {}
    for name in ("NGC.csv", "addendum.csv"):
        for row in csv.DictReader(io.StringIO(get(OPENNGC + name).decode()), delimiter=";"):
            code = re.fullmatch(r"(NGC|IC)0*(\d+)", row["Name"])
            caldwell = re.search(r"(?:^|,)\s*C 0*(\d+)\s*(?:,|$)", row["Identifiers"] or "") or re.fullmatch(r"C0*(\d+)", row["Name"])
            row["caldwell"] = int(caldwell[1]) if caldwell and int(caldwell[1]) not in CALDWELL else None
            row["code"] = f"{code[1]} {code[2]}" if code else row["Name"]
            if row["caldwell"]:
                numbered[row["caldwell"]] = row
            for c in ([f"{code[1]} {code[2]}"] if code else []) + ([f"M {int(row['M'])}"] if row["M"] else []):
                known.setdefault(c, row)
    objects = deep()
    far = distances(sorted({n for names, *_ in objects for n in names if re.fullmatch(r"(M|NGC|IC) \d+", n)}))
    out = {}
    for names, _, _, size in objects:
        row = next((known[n] for n in names if n in known), {})
        number = lambda column, digits: round(float(row[column]), digits) if row.get(column) else None
        away = [d for n in names for d in far.get(n, [])]
        fact = {"in": (row.get("Const") or "")[:3] or None, "small": number("MinAx", 1), "glow": number("SurfBr", 1),
                "far": float(f"{statistics.median(away):.2g}") if away else None, "wide": width(size),
                "caldwell": next((c for c, code in CALDWELL.items() if code in names), row.get("caldwell"))}
        out[key(names)] = {k: int(v) if isinstance(v, float) and v == int(v) else v for k, v in fact.items() if v is not None}
    # Of Caldwell's list the catalogue of the sky does not have all: these come whole, as a row of it.
    for c in sorted(set(numbered) - {f.get("caldwell") for f in out.values()} - NOT_SEEN):
        row = numbered[c]
        hours, degrees = ([float(x) for x in row[k].lstrip("+-").split(":")] for k in ("RA", "Dec"))
        ra, dec = (x[0] + x[1] / 60 + x[2] / 3600 for x in (hours, degrees))
        magnitude, size = (float(row[k]) if row[k] else None for k in ("V-Mag", "MajAx"))
        names = [n for n in row["Common names"].split(",") if n] + ([row["code"]] if " " in row["code"] else [])
        away = far.get(row["code"], [])
        out[key(names)] = {k: v for k, v in {"in": row["Const"], "small": float(row["MinAx"]) if row["MinAx"] else None, "glow": float(row["SurfBr"]) if row["SurfBr"] else None,
            "far": float(f"{statistics.median(away):.2g}") if away else None, "caldwell": c, "wide": width(size),
            "row": [names, TYPES.get(row["Type"], "HII"), round(ra, 5), round(-dec if row["Dec"][0] == "-" else dec, 4), magnitude, size]}.items() if v is not None}
    print("{" + ",\n".join(f"{json.dumps(k)}:{json.dumps(v, separators=(',', ':'))}" for k, v in sorted(out.items())) + "}")


def width(size):
    """Of the picture of an object, in arc minutes."""
    return round(min(WIDE, max(8, 1.6 * (size or 5))), 1)


def pictures(where):
    from PIL import Image
    where = pathlib.Path(where)
    where.mkdir(parents=True, exist_ok=True)

    def one(job):
        name, ra, dec, wide, dots = job
        path = where / f"{name}.webp"
        if path.exists():
            return 0
        jpeg = get(CUTS + "?" + urllib.parse.urlencode({"hips": "CDS/P/DSS2/color", "width": dots, "height": dots, "fov": wide / 60, "projection": "TAN",
                                                       "coordsys": "icrs", "ra": ra * 15, "dec": dec, "format": "jpg"}))
        picture = Image.open(io.BytesIO(jpeg))
        assert picture.size == (dots, dots), (name, picture.size)
        part = path.with_suffix(".part")
        picture.save(part, "webp", quality=82, method=6)
        part.rename(path)
        return path.stat().st_size

    jobs = []
    for names, ra, dec, size in deep():
        name = key(names).lower().replace(" ", "")
        jobs.append((name, ra, dec, width(size), 640))
        if width(size) < WIDE:
            jobs.append((name + "-wide", ra, dec, WIDE, 640))
    # Three at a time: it is a free service of an observatory.
    with concurrent.futures.ThreadPoolExecutor(3) as some:
        sizes = [s for n, s in enumerate(some.map(one, jobs)) if n % 200 or not print(n, "of", len(jobs), flush=True)]
    print(len(jobs), "pictures,", sum(sizes) // 1000, "kB new")


if len(sys.argv) == 2 and sys.argv[1] == "facts":
    facts()
elif len(sys.argv) == 3 and sys.argv[1] == "pictures":
    pictures(sys.argv[2])
else:
    sys.exit(__doc__)
