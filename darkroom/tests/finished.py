"""usage: finished.py > stretch.json   a small made-up picture, finished by the recipe: what stretch.test.js holds the page's own arithmetic against."""
import base64
import json
import os
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../service"))
import fits
import recipe


def head(w, h):
    cards = ["SIMPLE  =                    T"] + [f"{k:8}= {v:20d}" for k, v in (("BITPIX", -32), ("NAXIS", 3), ("NAXIS1", w), ("NAXIS2", h), ("NAXIS3", 3))]
    return "".join(c.ljust(80) for c in cards).encode().ljust(2800) + fits.END


def picture(path, w=64, h=48):
    """A sky with its noise, and points of all colours from there to the brightest."""
    r = np.random.RandomState(1)
    a = 0.01 + r.standard_normal((3, h, w)) * 0.0008
    some = r.random_sample((h, w)) < 0.4
    a[:, some] += 10 ** r.uniform(-3.5, 0, (3, some.sum()))
    fits.write(path, np.clip(a, 0, 1), head(w, h))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        picture(tmp + "/clean.fit")
        made = {"codes": base64.b64encode(fits.codes(tmp + "/clean.fit").tobytes()).decode(), "looks": []}
        for low, mid in ((0.0084, 0.0206), (0.0098, 0.0032), (0, 0.3)):
            image = recipe.develop(tmp + "/clean.fit", low, mid, tmp + "/out.jpg")
            made["looks"].append({"black": low, "middle": mid, "recipe": base64.b64encode(image.tobytes()).decode()})
        print(json.dumps(made))
