"""usage: siril.py > stretch.json   a small made-up picture, stretched by the recipe with the real Siril: what stretch.test.js holds the page's own arithmetic against.
In the image:  docker run --rm --network none -v "$PWD:/src:ro" --entrypoint python3 darkroom -B /src/tests/siril.py > tests/stretch.json"""
import base64
import json
import os
import sys
import tempfile
from unittest import mock

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../service"))
import fits
import recipe


def picture(path, w=64, h=48):
    """A sky with its noise, and points of all colours from there to the brightest."""
    r = np.random.RandomState(1)
    a = 0.01 + r.standard_normal((3, h, w)) * 0.0008
    some = r.random_sample((h, w)) < 0.4
    a[:, some] += 10 ** r.uniform(-3.5, 0, (3, some.sum()))
    cards = ["SIMPLE  =                    T"] + [f"{k:8}= {v:20d}" for k, v in (("BITPIX", -32), ("NAXIS", 3), ("NAXIS1", w), ("NAXIS2", h), ("NAXIS3", 3))]
    fits.write(path, np.clip(a, 0, 1), "".join(c.ljust(80) for c in cards).encode().ljust(2800) + fits.END)


def developed(source, low, mid, out):
    """What the recipe makes, as it wrote it (out.jpg), and the same before it became a JPEG (out.bmp)."""
    real = recipe.siril
    with mock.patch.object(recipe, "siril", lambda w, script, log=None: real(w, script + f"savebmp {out}\n", log)):
        recipe.develop(os.path.dirname(out), source, low, mid, out, os.devnull)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        picture(tmp + "/clean.fit")
        made = {"codes": base64.b64encode(fits.codes(tmp + "/clean.fit").tobytes()).decode(), "looks": []}
        for low, mid in ((0.0084, 0.0206), (0.0098, 0.0032), (0, 0.3)):
            developed(tmp + "/clean", low, mid, tmp + "/out")
            made["looks"].append({"black": low, "middle": mid, "siril": base64.b64encode(np.asarray(Image.open(tmp + "/out.bmp").convert("RGB")).tobytes()).decode()})
        print(json.dumps(made))
