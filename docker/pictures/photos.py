#!/usr/bin/env python3
"""The photographs of the objects, as photos.json beside this file names them. Needs the internet, once; the results are kept.

usage: photos.py DIRECTORY  what is there already is not fetched again

All are from Wikimedia Commons, each under its author's licence: the author and the licence in photos.json must be shown with it.
"""
import concurrent.futures
import io
import json
import math
import pathlib
import sys
import threading
import time
import urllib.parse
import urllib.request

COMMONS = "https://commons.wikimedia.org/w/api.php"
LONGEST = 1600
HEAVIEST = 1_000_000  # bytes: the app keeps them all, for the field
WIDTHS = (500, 960, 1280, 1920)  # of the copies that Commons keeps ready
SMALLEST = 960  # of those, the narrowest that is still a good picture


def get(url, seconds=120):
    for again in range(7):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "stargazer-recipe/1.0"}), timeout=seconds) as answer:
                return answer.read()
        except OSError as error:
            if getattr(error, "code", 0) in (400, 404) or again == 6:
                raise
            print("again:", error, url.split("?")[0], file=sys.stderr)
            headers = getattr(error, "headers", None)
            asked = headers.get("Retry-After", "") if headers else ""
            # Too many questions: wait as long as the server says, and longer each time.
            time.sleep(max(int(asked) if asked.isdigit() else 0, 30 * (again + 1)) if getattr(error, "code", 0) == 429 else 5 * 2 ** again)


LAST, ONE_BY_ONE, NOTING = [0.0], threading.Lock(), threading.Lock()


def fetch(url):
    """An original that was small enough to need no copy: the server gives only about one of these a minute."""
    if "/thumb/" not in url:
        with ONE_BY_ONE:
            time.sleep(max(0, LAST[0] + 60 - time.time()))
            LAST[0] = time.time()
    return get(url)


def ask(**what):
    time.sleep(6)  # a client with no contact address is allowed about ten questions a minute
    return json.loads(get(COMMONS + "?" + urllib.parse.urlencode({"action": "query", "format": "json", "formatversion": 2, **what})))


def pages(titles, **what):
    """What Commons knows of many files, fifty in one question: (title as we asked it, imageinfo)."""
    for part in (titles[i:i + 50] for i in range(0, len(titles), 50)):
        answer = ask(titles="|".join(part), prop="imageinfo", **what)["query"]
        asked = {n["to"]: n["from"] for n in answer.get("normalized", [])}
        for page in answer["pages"]:
            if "imageinfo" not in page:
                sys.exit(f"missing on Commons: {page['title']}")
            yield asked.get(page["title"], page["title"]), page["imageinfo"][0]


def addresses(titles):
    """Of copies that are large enough, the originals can have hundreds of megabytes: {title: address}."""
    wanted = {}
    for title, size in pages(titles, iiprop="size"):
        wide = size["width"] * min(1, LONGEST / max(size["width"], size["height"]))
        # Only these widths: others are made anew for each caller, and the server refuses soon.
        width = next(w for w in WIDTHS if w >= wide - 1)
        if width >= size["width"]:
            # No ready copy of that width: that would be the original itself, of which the server gives very few. The next smaller
            # copy will do, unless it would be a small picture.
            width = max((w for w in WIDTHS if SMALLEST <= w < size["width"]), default=width)
        wanted.setdefault(width, []).append(title)
    return {title: copy.get("thumburl") or copy["url"]
            for width, some in wanted.items() for title, copy in pages(some, iiprop="url", iiurlwidth=width)}


def webp(picture):
    for quality in range(82, 20, -6):
        out = io.BytesIO()
        picture.save(out, "webp", quality=quality, method=6)
        if out.tell() <= HEAVIEST:
            return out.getvalue()
    sys.exit("too heavy at any quality")


def one(job):
    from PIL import Image, ImageOps
    path, title, address = job
    time.sleep(1.5)  # not faster: it is a free service
    Image.MAX_IMAGE_PIXELS = 200_000_000  # large mosaics are expected, and they come from a known place
    picture = ImageOps.exif_transpose(Image.open(io.BytesIO(fetch(address))))
    if picture.mode in ("RGBA", "LA", "P"):
        # What is transparent around a mosaic is sky: black.
        picture = picture.convert("RGBA")
        picture = Image.alpha_composite(Image.new("RGBA", picture.size, "black"), picture)
    elif picture.mode.startswith("I"):
        picture = picture.point(lambda v: v / 256).convert("L")
    picture = picture.convert("RGB")
    picture.thumbnail((LONGEST, LONGEST), Image.LANCZOS)  # never enlarges
    part = path.with_suffix(".part")
    part.write_bytes(webp(picture))
    part.rename(path)
    with NOTING:
        with path.with_name("from.txt").open("a") as record:
            record.write(f"{path.name}\t{title}\n")
    print(path.name, title, flush=True)


def main(where):
    where = pathlib.Path(where)
    where.mkdir(parents=True, exist_ok=True)
    photos = json.loads(pathlib.Path(__file__).with_name("photos.json").read_text())
    jobs = [(where / f"{key.lower().replace(' ', '')}-{n}.webp", entry["file"]) for key, entries in photos.items() for n, entry in enumerate(entries, 1)]
    # from.txt says which picture each file was made from: if the list changed its order, the old one must go, and so must a file
    # that the list no longer names.
    record = where / "from.txt"
    made = dict(line.split("\t", 1) for line in record.read_text().splitlines()) if record.exists() else {}
    named = {path.name: title for path, title in jobs}
    for path in where.glob("*-[0-9].webp"):
        if named.get(path.name) != made.get(path.name, named.get(path.name)) or path.name not in named:
            path.unlink()
    wanted = [(path, title) for path, title in jobs if not path.exists()]
    found = addresses(sorted({title for _, title in wanted}))
    with concurrent.futures.ThreadPoolExecutor(2) as some:
        # The originals last: they are slow to get.
        list(some.map(one, sorted([(path, title, found[title]) for path, title in wanted], key=lambda job: "/thumb/" not in job[2])))
    record.write_text("".join(f"{name}\t{title}\n" for name, title in sorted(named.items())))
    print(len(jobs), "files,", round(sum(path.stat().st_size for path, _ in jobs) / 1e6, 1), "MB")


if __name__ == "__main__":
    main(sys.argv[1]) if len(sys.argv) == 2 else sys.exit(__doc__)
