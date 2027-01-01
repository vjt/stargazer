"""The list of names for the search, taken from the engine's own star and deep sky tiles.
Before that it mends the tiles, or the telescope would go to the wrong place: two wrong names, every Theta, and the places of the stars, which are rounded there.

usage: catalog.py SKYDATA > catalog.json

One line per object, brightest first: [names, type, RA hours, DEC degrees, magnitude, size in arc minutes].
In it: stars and deep sky objects with a name of their own, all of Messier, and what the NGC and
IC have that is brighter than magnitude 12. J2000. The tile format is
described in the engine's src/eph-file.c.
"""
import glob
import json
import math
import pathlib
import re
import struct
import sys
import zlib

FAINTEST = 12.0
# M 48 is not the Beehive (that is M 44), M 93 is not the Butterfly (that is M 6).
# Every Theta is called Eta there. These are their Hipparcos numbers; the other 1442 names with a Greek letter agree with the lists of Stellarium (2026) and HYG.
THETA = {int(n) for n in """
122 950 1366 2629 5542 6537 10732 12777 13847 14131 20020 20885 20894 24372 25303 26220 26221 26224 26235 28380 28910 29034 33018 33160 33384 40888
41822 42425 45336 45902 46853 47758 52419 54879 56633 58758 58867 64094 64238 68815 68933 70497 73129 76008 76127 77853 78527 78918 79653 81252 84970
86228 87808 88714 90982 92294 92946 92951 94713 96441 98412 98421 99352 99473 101093 101882 104139 105319 105382 105696 107608 109427 110003 114131
115830 116737
""".split()}
WRONG = {b"M 48|NAME Beehive Cluster|": b"M 48|", b"M 93|NAME Butterfly Cluster|": b"M 93|"}


def shuffle(raw, a, b):
    return bytes(raw[i * b + j] for j in range(b) for i in range(a))


def mend(path, better):
    """better(raw, count, width, columns): the rows of a tile as they should be; columns: {name: where in the row}."""
    data = open(path, "rb").read()
    out, at = data[:8], 8
    while at < len(data):
        size = struct.unpack_from("<i", data, at + 4)[0]
        chunk = data[at:at + 8 + size]
        if data[at:at + 4] != b"JSON":
            shuffled, width, columns, count = struct.unpack_from("<4i", chunk, 20)
            p = 36 + columns * 20
            raw = zlib.decompress(chunk[p + 8:])
            raw = shuffle(raw, width, count) if shuffled & 1 else raw
            good = better(raw, count, width, {chunk[q:q + 4].strip(b"\0 ").decode(): struct.unpack_from("<i", chunk, q + 12)[0] for q in range(36, p, 20)})
            if good != raw:
                packed = zlib.compress(shuffle(good, count, width) if shuffled & 1 else good, 9)
                chunk = chunk[:4] + struct.pack("<i", p + len(packed)) + chunk[8:p] + struct.pack("<2i", len(raw), len(packed)) + packed
        out += chunk + data[at + 8 + size:at + 12 + size]
        at += size + 12
    if out != data:
        open(path, "wb").write(out)
        print("mended", path, file=sys.stderr)


def named(raw, *_):
    for wrong, right in WRONG.items():
        raw = re.sub(re.escape(wrong) + rb"([^\0]*)", lambda m: (right + m[1]).ljust(len(m[0]), b"\0"), raw)
    return raw


def moved(places):
    def better(raw, count, width, columns):
        raw = bytearray(raw)
        for at in range(0, count * width, width):
            hip = struct.unpack_from("<i", raw, at + columns["hip"])[0]
            ra, dec = places[hip]
            if hip in THETA:
                name = raw.index(b"* eta", at, at + width)
                raw[name:name + 5] = b"* tet"
            for column, x in (("ra", ra), ("de", dec)):
                struct.pack_into("<f", raw, at + columns[column], round(math.radians(x) * 2 ** 22) / 2 ** 22)  # 0.05 seconds of arc: more is noise, and noise cannot be packed
        return bytes(raw)
    return better


def rows(path):
    data = open(path, "rb").read()
    assert data[:8] == b"EPHE\2\0\0\0", path
    at = 8
    while at < len(data):
        kind, size = data[at:at + 4], struct.unpack_from("<i", data, at + 4)[0]
        body = data[at + 8:at + 8 + size]
        at += size + 12
        if kind == b"JSON":
            continue
        shuffled, width, columns, count = struct.unpack_from("<4i", body, 12)
        columns = [struct.unpack_from("<4sc3x3i", body, 28 + i * 20) for i in range(columns)]
        p = 28 + len(columns) * 20
        raw = zlib.decompress(body[p + 8:p + 8 + struct.unpack_from("<i", body, p + 4)[0]])
        if shuffled & 1:
            raw = shuffle(raw, width, count)
        for r in range(count):
            row = {}
            for name, kind, unit, start, length in columns:
                field = raw[r * width + start:r * width + start + length]
                name = name.strip(b"\0 ").decode()
                if kind == b"s":
                    row[name] = field.split(b"\0")[0].decode().strip()
                else:
                    row[name] = struct.unpack("<" + kind.decode(), field)[0]
                    if kind == b"f" and unit >> 16 == 1 and unit & 1:  # degrees, minutes or seconds
                        row[name] = math.radians(row[name] / (60 if unit & 2 else 1) / (60 if unit & 4 else 1))
            yield row


def number(x, digits):
    return None if x is None or math.isnan(x) else round(x, digits)


def main():
    for path in glob.glob(sys.argv[1] + "/dso/Norder*/Dir*/*.eph"):
        mend(path, named)
    places = {int(hip): (float(ra), float(dec)) for hip, ra, dec in (line.split(",") for line in open(pathlib.Path(__file__).with_name("places.csv")))}
    for path in glob.glob(sys.argv[1] + "/stars/Norder*/Dir*/*.eph"):
        mend(path, moved(places))
    found = {}
    for path in sorted(glob.glob(sys.argv[1] + "/dso/Norder*/Dir*/*.eph") + glob.glob(sys.argv[1] + "/stars/Norder*/Dir*/*.eph")):
        star = "/stars/" in path
        for row in rows(path):
            ids = row["ids"].split("|")
            if star:  # "Vega|* alf Lyr|* 3 Lyr": names first, then Bayer's letters and Flamsteed's numbers
                own = [i for i in ids if i and not re.match(r"(V?\* |[A-Z]+ ?\d)", i)]
            else:
                own = [i[5:] for i in ids if i.startswith("NAME ")]
            short = [i for i in ids if re.fullmatch(r"(M|NGC|IC) \d+", i)]
            bright = min((m for m in (row.get("vmag"), row.get("bmag")) if m is not None and not math.isnan(m)), default=99)
            if star and not own or not star and not (own or any(s.startswith("M ") for s in short) or short and bright <= FAINTEST):
                continue
            names = own + short
            kind = "*" if star else row["type"]
            size = row.get("smax")
            found.setdefault(tuple(names), [names, kind, number(row["ra"] * 12 / math.pi % 24, 5), number(math.degrees(row["de"]), 4),
                                            number(row["vmag"], 1), number(math.degrees(size) * 60, 1) if size else None])
    out = sorted(found.values(), key=lambda o: 99 if o[4] is None else o[4])
    print("[" + ",\n".join(json.dumps(o, ensure_ascii=False, separators=(",", ":")) for o in out) + "]")


if __name__ == "__main__":  # docker/stars/recipe.py reads the tiles with rows()
    main()
