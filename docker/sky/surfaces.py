"""The surfaces of the planets and of the Moon, as tiles that the engine reads. Most are as the engine's own project publishes them.

usage: surfaces.py DIRECTORY

Order 0 is as sharp as a phone when the globe is as wide as its screen, order 1 when it is twice as wide (the engine's own sum, in
hips_get_render_order_planet). The Moon has the relief too, without which there are no shadows in the craters. Mercury and the moons of
Jupiter are small in any telescope: theirs are made smaller. Jupiter is the one that Hubble saw in December 2025: on the other one the Great Red Spot is that of the year 2000,
pale and half as wide again as today's. What comes must be what was looked at once: everything has its checksum.
Author, licence and what was changed: LICENSE-surfaces.txt.
"""
import concurrent.futures
import hashlib
import io
import pathlib
import re
import sys
import urllib.request

import numpy as np
from PIL import Image

SITE = "https://data.stellarium.org/surveys/"
SURVEYS = {  # the last order, the width of a tile, the checksum of all that comes
    "mercury": (0, 256, "aaa85592da3ffe53a2d697d5f6db68eb877d2bc3743e95021cb74a0817e271d9"),
    "venus": (0, 512, "3dff6f7f0f8d2340b5e04d06b32c22e5cee7de6202b1891d73fd9f0848018e90"),
    "moon": (1, 512, "411e4d86a7e681052e49d312371de245c4dd95fc19e8dfdc1cac42a51551e7cf"),
    "moon-normal": (1, 512, "3ac45dbe2c394fcfdff68b36a093477aa1dd6686309625b5353cd0757637038b"),
    "mars": (1, 512, "f7380557e3bf271f665374e59c39865ace62cc4be68e34fbb0d644ad11ca4207"),
    "io": (0, 128, "a2fd03aaea4b1a697084e0743d42bbd432a31c8ba0a5399f1b41a6ceedfc941c"),
    "europa": (0, 128, "90551ee754656fefab14d391fab3e68acd72347a9ff8e05a022c08f3427fef1f"),
    "ganymede": (0, 128, "eebc799a382644a1f8d157ad9073b9d28e89c8ad3c67c7d44e8acc63d461f4f3"),
    "callisto": (0, 128, "ffabb85455347f4e12385325047b89b648606dcf0fbef21916600572a1a5644a"),
    "saturn": (1, 512, "8c9016be888aa685e9a0a4cea4dca708b8ee7a5f7315ec72e529ee29f4de98b4"),
    "uranus": (0, 512, "4a7ba4b0d200f755db18f9d29a8e8239e8ac04c5fee5592f7b7ee4f94aef193f"),
    "neptune": (0, 512, "0d5b7d9b91fe827c5b6e39f2f0d0febfba5f91a607ec3c63b5718bb91d51eb5a"),
}

JUPITER = ("https://archive.stsci.edu/hlsps/opal/cycle32/jupiter/hlsp_opal_hst_wfc3-uvis_jupiter-2025b_f395n-f502n-f631n_v1_globalmap.tif", "ca9f089c64cf79c65cebfa592db1c2d8b8614b5e2470d397c94029ceab7b7815")
SPOT = 38.25  # degrees from the left edge of Hubble's map: the middle of what is orange. Here it comes to longitude 0, and data/planets.ini of the engine turns it
FLATTENED = 0.06487
GOOD = 80  # degrees: nearer to the poles the map has holes (from 80.6 in the south). Nobody sees more from here either: the equator of Jupiter is never tilted by more than 3.5 degrees


def get(url):
    with urllib.request.urlopen(url, timeout=120) as answer:
        return answer.read()


def smaller(data, width):
    out = io.BytesIO()
    Image.open(io.BytesIO(data)).resize((width, width), Image.LANCZOS).save(out, "WEBP", quality=90)
    return out.getvalue()


def tile(dots, out):
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(dots.round().astype(np.uint8)).save(out, quality=90)


def jupiter(data, out):
    """From a map in steps of 0.1 degrees, planetographic, north up, to the twelve faces of HEALPix in the engine's order (src/algos/healpix.c), 1024 dots wide, and from them to the tiles."""
    chart = np.asarray(Image.open(io.BytesIO(data)).convert("RGB")).astype(float)
    step = (np.arange(1024) + 0.5) / 1024
    x, y = np.meshgrid(step, step, indexing="ij")  # down and to the right in a tile
    sky = Image.new("RGB", (192, 256))
    for face in range(12):
        across = (2 * (face % 4) + (face // 4 != 1) + x - y) * np.pi / 4
        up = (-(face // 4) + x + y) * np.pi / 4
        cap = np.maximum(2 - np.abs(up) * 4 / np.pi, 1e-9)
        polar = np.abs(up) > np.pi / 4
        middle = (np.floor(across * 2 / np.pi) * 2 + 1) * np.pi / 4
        east = np.degrees(np.where(polar, middle + (across - middle) / cap, across)) - 180
        z = np.where(polar, np.sign(up) * (1 - cap ** 2 / 3), up * 8 / 3 / np.pi)
        north = np.degrees(np.arctan(z / np.sqrt(1 - z * z) / (1 - FLATTENED)))  # the engine's globe is a ball that is pressed together
        column, row = (SPOT + east) * 10 + 3599.5, (90 - np.clip(north, -GOOD, GOOD)) * 10 - 0.5
        c, r = column.astype(int), row.astype(int)
        right, down = (column - c)[..., None], (row - r)[..., None]
        whole = ((chart[r, c % 3600] * (1 - right) + chart[r, (c + 1) % 3600] * right) * (1 - down) + (chart[r + 1, c % 3600] * (1 - right) + chart[r + 1, (c + 1) % 3600] * right) * down)
        for n in range(4):
            tile(whole[(n & 1) * 512:][:512, (n >> 1) * 512:][:, :512], out / f"Norder1/Dir0/Npix{face * 4 + n}.webp")
        tile(whole.reshape(512, 2, 512, 2, 3).mean((1, 3)), out / f"Norder0/Dir0/Npix{face}.webp")
        sky.paste(Image.fromarray(whole.reshape(64, 16, 64, 16, 3).mean((1, 3)).round().astype(np.uint8)), (face % 3 * 64, face // 3 * 64))
    sky.save(out / "Norder0/Allsky.webp", quality=90)
    (out / "properties").write_text("hips_order = 1\nhips_order_min = 0\nhips_tile_width = 512\nhips_tile_format = webp\ntype = planet\nhips_frame = jupiter\nobs_title = jupiter\nobs_copyright = Amy Simon, OPAL (CC BY 4.0)\n")


def check(name, data, checksum):
    """Nothing is opened before."""
    came = hashlib.sha256(data).hexdigest()
    if came != checksum:
        sys.exit(f"{name}: {came} came, not {checksum}")


def main():
    out = pathlib.Path(sys.argv[1])
    data = get(JUPITER[0])
    check("jupiter", data, JUPITER[1])
    jupiter(data, out / "jupiter")
    for name, (last, width, checksum) in SURVEYS.items():
        paths = ["properties", "Norder0/Allsky.webp"] + [f"Norder{order}/Dir0/Npix{n}.webp" for order in range(last + 1) for n in range(12 * 4 ** order)]
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            files = list(pool.map(get, [f"{SITE}{name}/{path}" for path in paths]))
        check(name, b"".join(files), checksum)
        files[0] = re.sub(rb"(hips_order +=) \d+", rb"\1 %d" % last, re.sub(rb"(hips_tile_width +=) \d+", rb"\1 %d" % width, files[0]))
        for path, data in zip(paths, files):
            (out / name / path).parent.mkdir(parents=True, exist_ok=True)
            (out / name / path).write_bytes(smaller(data, width) if "/Npix" in path and width != 512 else data)


if __name__ == "__main__":
    main()
