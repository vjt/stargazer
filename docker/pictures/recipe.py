#!/usr/bin/env python3
"""What the app knows of an object besides its place, and its pictures. Needs the internet, once; the results are kept.

usage: recipe.py facts               > app/objects.json     (in the repository)
       recipe.py pictures DIRECTORY  what is there already is not asked for again
       recipe.py together PICTURES PHOTOS DIRECTORY   both kinds, a small one of each for the lists, and the list of what there is

Facts: OpenNGC (CC BY-SA 4.0) for the constellation, the two axes, the brightness of the surface and Caldwell's list; Wikidata (CC0)
for the distance, the middle one of all that it has. A distance that nobody gives is left out.
The Washington Double Star Catalog, from its mirror at Harvard, for the double stars. Wikipedia's page views (CC0) for how much people care.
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
WDS = "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv"
WIKIDATA = "https://query.wikidata.org/sparql"
CUTS = "https://alasky.cds.unistra.fr/hips-image-services/hips2fits"
LIGHT_YEARS = {"Q531": 1, "Q12129": 3.2616, "Q11929860": 3261.6, "Q3773454": 3261564}  # light year, parsec, kilo-, megaparsec
# Where OpenNGC gives Caldwell's number to another part of the same thing, or to one that the catalogue of the sky does not have.
CALDWELL = {14: "NGC 884", 37: "NGC 6885", 49: "NGC 2246"}
LEFT_OUT = {50, 99}  # the stars in the middle of the Rosette, which is 49; and the Coalsack, a hole in the Milky Way for the naked eye
SIZES = {"NGC 2246": (80, 50)}  # the catalogue of the sky gives the Rosette the size of one of its parts
TYPES = {"G": "G", "OCl": "OpC", "GCl": "GlC", "PN": "PN", "SNR": "SNR", "Cl+N": "Cl*"}  # OpenNGC's to the engine's (SIMBAD's); the rest is nebulae
# Two stars for one: the number in the Washington Double Star Catalog, and which of its pairs is the one that a telescope shows.
PAIRS = {"Albireo": ("19307+2758", "AB"), "Mizar": ("13239+5456", "AB"), "Castor": ("07346+3153", "AB"), "Almach": ("02039+4220", "A,BC"), "Algieba": ("10200+1950", "AB"),
         "Cor Caroli": ("12560+3819", "AB"), "Achird": ("00491+5749", "AB"), "Rasalgethi": ("17146+1423", "AB"), "Epsilon Lyrae": ("18443+3940", "AB,CD"), "Izar": ("14450+2704", "AB"),
         "Polaris": ("02318+8916", "AB"), "Rigel": ("05145-0812", "A,BC"), "Iota Cancri": ("08467+2846", ""), "61 Cygni": ("21069+3845", "AB"), "Beta Monocerotis": ("06288-0702", "AB"),
         "Gamma Delphini": ("20467+1607", "AB"), "Sigma Orionis": ("05387-0236", "AB,E"), "Mesarthim": ("01535+1918", "AB"), "Porrima": ("12417-0127", "AB"), "Acrab": ("16054-1948", "AC")}
# Articles with another name than ours.
ARTICLES = {"Castor": "Castor (star)", "Almach": "Gamma Andromedae", "Algieba": "Gamma Leonis", "Achird": "Eta Cassiopeiae", "Rasalgethi": "Alpha Herculis", "Izar": "Epsilon Boötis",
            "Mesarthim": "Gamma Arietis", "Porrima": "Gamma Virginis", "Acrab": "Beta Scorpii", "NGC 2246": "Rosette Nebula", "Cave Nebula": "Sh 2-155", "Hyades": "Hyades (star cluster)", "NGC 884": "Double Cluster"}
YEAR = "/monthly/2025120100/2026113000"
AROUND = 1.6  # the picture in the sky is so many times as wide as the object: it fades away around it
FADES = 0.65  # from here to the edge of it: the object itself ends at 1 / AROUND
COARSE = 4    # seconds of arc for a point: a picture that would be coarser gets more points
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


def pairs(stars):
    """The pairs, each as a fact of a star that the catalogue of the sky has, or whole, as a row of it."""
    out = {}
    for name, (number, which) in PAIRS.items():
        text = get(WDS + "?" + urllib.parse.urlencode({"-source": "B/wds/wds", "WDS": number, "-out": "Comp,sep2,mag1,mag2,RAJ2000,DEJ2000"})).decode()
        lines = [line.split("\t") for line in text.splitlines() if line and line[0] != "#"]
        row = next(dict(zip(lines[0], line)) for line in lines[3:] if line[lines[0].index("Comp")].strip() == which)
        out[name] = {"pair": [float(row[k]) for k in ("sep2", "mag1", "mag2")]}
        if name not in stars:
            (h, m, s), (d, n, t) = (row[k].split() for k in ("RAJ2000", "DEJ2000"))
            dec = int(d.lstrip("+-")) + int(n) / 60 + float(t) / 3600
            out[name]["row"] = [[name], "**", round(int(h) + int(m) / 60 + float(s) / 3600, 5), round(-dec if d[0] == "-" else dec, 4), float(row["mag1"]), None]
    return out


def fame(articles):
    """How often each article of the English Wikipedia was read in the middle month of a year. {ours: title} in, {ours: times} out."""
    ours, true = sorted(set(articles.values())), {}
    for part in (ours[i:i + 50] for i in range(0, len(ours), 50)):
        answer = json.loads(get("https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "query", "format": "json", "formatversion": 2, "redirects": 1, "prop": "pageprops", "ppprop": "disambiguation", "titles": "|".join(part)})))["query"]
        if wrong := [p["title"] for p in answer["pages"] if p.get("missing") or p.get("pageprops")]:
            raise SystemExit(f"no article, or a list of several: {wrong}")
        step = {r["from"]: r["to"] for r in answer.get("normalized", []) + answer.get("redirects", [])}
        for title in part:
            true[title] = title
            while true[title] in step:
                true[title] = step[true[title]]
    read = {}
    for title in sorted(set(true.values())):
        months = json.loads(get("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
                                + urllib.parse.quote(title.replace(" ", "_"), safe="") + YEAR))["items"]
        read[title] = sorted(m["views"] for m in months)[len(months) // 2]
        time.sleep(0.3)
    return {our: read[true[title]] for our, title in articles.items()}


def famous(out, objects):
    """Tonight's best is chosen among Messier's, Caldwell's and the double stars: only these get their fame, which is what chooses them."""
    messier = {key(names): "Messier " + n[2:] for names, *_ in objects for n in names if re.fullmatch(r"M \d+", n)}
    articles = {k: ARTICLES.get(k, k) for k, f in out.items() if f.get("caldwell")} | messier
    read = fame(articles | {k: ARTICLES.get(k, k) for k, f in out.items() if "pair" in f})
    for k, times in read.items():
        out[k]["fame"] = min(times, read["Albireo"]) if "pair" in out[k] else times  # nobody looks Rigel up for its companion


def facts():
    known, numbered = {}, {}
    for name in ("NGC.csv", "addendum.csv"):
        for row in csv.DictReader(io.StringIO(get(OPENNGC + name).decode()), delimiter=";"):
            code = re.fullmatch(r"(NGC|IC)0*(\d+)", row["Name"])
            caldwell = re.search(r"(?:^|,)\s*C 0*(\d+)\s*(?:,|$)", row["Identifiers"] or "") or re.fullmatch(r"C0*(\d+)", row["Name"])
            row["caldwell"] = int(caldwell[1]) if caldwell and int(caldwell[1]) not in CALDWELL.keys() | LEFT_OUT else None
            row["code"] = f"{code[1]} {code[2]}" if code else row["Name"]
            if row["caldwell"]:
                numbered[row["caldwell"]] = row
            for c in ([f"{code[1]} {code[2]}"] if code else []) + ([f"M {int(row['M'])}"] if row["M"] else []):
                known.setdefault(c, row)
    objects = deep()
    far = distances(sorted({n for names, *_ in objects for n in names if re.fullmatch(r"(M|NGC|IC) \d+", n)}))
    out = {}
    for names, _, _, size in objects:
        big = SIZES.get(key(names))
        row = next((known[n] for n in names if n in known), {})
        number = lambda column, digits: round(float(row[column]), digits) if row.get(column) else None
        ours = big[0] if big else number("MajAx", 1) if size is None else None  # said only where the catalogue of the sky is wrong, or silent
        size = ours or size
        away = [d for n in names for d in far.get(n, [])]
        fact = {"in": (row.get("Const") or "")[:3] or None, "size": ours, "small": big[1] if big else number("MinAx", 1), "glow": number("SurfBr", 1),
                "far": float(f"{statistics.median(away):.2g}") if away else None, "wide": width(size),
                "caldwell": next((c for c, code in CALDWELL.items() if code in names), row.get("caldwell"))}
        out[key(names)] = {k: int(v) if isinstance(v, float) and v == int(v) else v for k, v in fact.items() if v is not None}
    # Of Caldwell's list the catalogue of the sky does not have all: these come whole, as a row of it.
    for c in sorted(set(numbered) - {f.get("caldwell") for f in out.values()} - LEFT_OUT):
        row = numbered[c]
        hours, degrees = ([float(x) for x in row[k].lstrip("+-").split(":")] for k in ("RA", "Dec"))
        ra, dec = (x[0] + x[1] / 60 + x[2] / 3600 for x in (hours, degrees))
        magnitude, size = (float(row[k]) if row[k] else None for k in ("V-Mag", "MajAx"))
        names = [n for n in row["Common names"].split(",") if n] + ([row["code"]] if " " in row["code"] else [])
        away = far.get(row["code"], [])
        out[key(names)] = {k: v for k, v in {"in": row["Const"], "small": float(row["MinAx"]) if row["MinAx"] else None, "glow": float(row["SurfBr"]) if row["SurfBr"] else None,
            "far": float(f"{statistics.median(away):.2g}") if away else None, "caldwell": c, "wide": width(size),
            "row": [names, TYPES.get(row["Type"], "HII"), round(ra, 5), round(-dec if row["Dec"][0] == "-" else dec, 4), magnitude, size]}.items() if v is not None}
    out |= pairs({names[0] for names, *_ in json.loads((HERE / "app/sky/catalog.json").read_text())})
    famous(out, objects)
    print("{" + ",\n".join(f"{json.dumps(k)}:{json.dumps(v, separators=(',', ':'))}" for k, v in sorted(out.items())) + "}")


def width(size):
    """Of the picture of an object, in arc minutes."""
    return round(min(WIDE, max(8, 1.6 * (size or 5))), 1)


def drawn():
    """What the sky draws when he looks near: everything with an extent, also Caldwell's that the catalogue of the sky does not have. (key, RA hours, DEC, width of the picture in arc minutes)"""
    known = json.loads((HERE / "app/objects.json").read_text())
    objects = {key(names): (ra, dec, size) for names, ra, dec, size in deep()}
    objects |= {k: (f["row"][2], f["row"][3], f["row"][5]) for k, f in known.items() if "row" in f}
    for k, (ra, dec, size) in sorted(objects.items()):
        if size := known.get(k, {}).get("size") or size:
            yield k, ra, dec, round(AROUND * size, 2)


def dots(wide):
    """The plates show a second of arc; a graphics chip wants a power of two."""
    return next((n for n in (128, 256, 512, 1024) if n >= wide * 60), 2048 if wide > 1024 * COARSE / 60 else 1024)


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
        size = SIZES.get(key(names), [size])[0]
        name = key(names).lower().replace(" ", "")
        jobs.append((name, ra, dec, width(size), 640))
        if width(size) < WIDE:
            jobs.append((name + "-wide", ra, dec, WIDE, 640))
    jobs += [(k.lower().replace(" ", "") + "-sky", ra, dec, wide, dots(wide)) for k, ra, dec, wide in drawn()]
    # Three at a time: it is a free service of an observatory.
    with concurrent.futures.ThreadPoolExecutor(3) as some:
        sizes = [s for n, s in enumerate(some.map(one, jobs)) if n % 200 or not print(n, "of", len(jobs), flush=True)]
    print(len(jobs), "pictures,", sum(sizes) // 1000, "kB new")


def fade(files):
    """Round, and nothing at the edge: in the sky no corner of it must be seen."""
    import numpy as np
    from PIL import Image
    picture = Image.open(files[0])
    wide, _ = picture.size
    across = (np.arange(wide) + 0.5) / wide * 2 - 1
    out = np.clip((np.hypot(across, across[:, None]) - FADES) / (1 - FADES), 0, 1)
    light = Image.fromarray(np.uint8(np.round(255 * (1 - out * out * (3 - 2 * out)))))
    Image.merge("RGBA", (*picture.convert("RGB").split(), light)).save(files[1], "webp", quality=82)


def together(survey, photos, out):
    from PIL import Image, ImageOps
    survey, photos, out = map(pathlib.Path, (survey, photos, out))
    out.mkdir(parents=True, exist_ok=True)
    chosen, index = json.loads((HERE / "docker/pictures/photos.json").read_text()), {}
    wide = {key(names): width(SIZES.get(key(names), [size])[0]) for names, _, _, size in deep()}
    sky, new = {k: across for k, _, _, across in drawn()}, []
    for name in sorted(chosen.keys() | wide.keys() | sky.keys()):
        file = name.lower().replace(" ", "")
        own = [photos / f"{file}-{n + 1}.webp" for n in range(len(chosen.get(name, [])))]
        plates = [survey / f"{file}{w}.webp" for w in ("", "-wide")]
        for path in own + [p for p in plates if p.exists()]:
            (out / path.name).unlink(missing_ok=True)
            (out / path.name).hardlink_to(path)
        index[name] = {"photos": [{k: p[k] for k in ("author", "licence", "page")} for p in chosen.get(name, [])],
                       "survey": plates[0].exists(), "wide": WIDE if plates[1].exists() else None, "sky": name in sky and [sky[name], dots(sky[name])]}
        index[name] = {k: v for k, v in index[name].items() if v}
        if not index[name]:
            del index[name]
            continue
        small, near = out / f"{file}-small.webp", out / f"{file}-sky.webp"
        if own + [p for p in plates if p.exists()] and not small.exists():
            ImageOps.fit(Image.open((own + plates)[0]).convert("RGB"), (192, 192)).save(small, "webp", quality=80)
        if name in sky and not near.exists():
            modern = survey / f"{file}-near.webp"  # near.py
            new.append((modern if modern.exists() else survey / near.name, near))
    with concurrent.futures.ProcessPoolExecutor() as some:
        list(some.map(fade, new, chunksize=8))
    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")))
    print(len(index), "objects,", sum(f.stat().st_size for f in out.iterdir()) // 1000000, "MB")


if len(sys.argv) == 2 and sys.argv[1] == "facts":
    facts()
elif len(sys.argv) == 3 and sys.argv[1] == "pictures":
    pictures(sys.argv[2])
elif len(sys.argv) == 5 and sys.argv[1] == "together":
    together(*sys.argv[2:])
else:
    sys.exit(__doc__)
