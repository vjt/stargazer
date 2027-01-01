#!/usr/bin/env python3
"""A photograph of today in the sky, in the place of the survey's plate: for an object whose middle is burnt on the plate, as M 42.

usage: near.py PICTURES  for every photograph that photos.json marks with "near": PICTURES/<object>-near.webp, out of the original on
                         Commons and of the plate that `recipe.py pictures PICTURES` left there; `recipe.py together` then takes it

A photograph does not say where it looks. Its stars are looked for on the plate, whose place is known; then it is turned, moved and
scaled until they lie on each other, and cut as the plate is. Needs numpy.
"""
import io
import json
import pathlib
import sys

import numpy as np
from PIL import Image, ImageFilter

from photos import get, pages

WORK = 1400  # both are this wide while the stars are compared
CLOSE = 2    # of those points: farther from each other two stars are not the same one


def stars(picture, most=900):
    """The brightest, the brightest first, as complex numbers: x + iy."""
    gray = picture.convert("L")
    light = np.clip(np.asarray(gray, float) - np.asarray(gray.filter(ImageFilter.MedianFilter(13)), float), 0, 255)  # without the nebula
    soft = Image.fromarray(np.uint8(light)).filter(ImageFilter.GaussianBlur(1))
    light = np.asarray(soft, float)
    y, x = np.nonzero((light == np.asarray(soft.filter(ImageFilter.MaxFilter(9)))) & (light > 18))
    inside = (x > 5) & (y > 5) & (x < picture.width - 5) & (y < picture.height - 5)
    step, found = np.arange(-4, 5), []
    for x, y in zip(x[inside], y[inside]):
        spot = light[y - 4:y + 5, x - 4:x + 5]
        found.append((spot.sum(), x + (spot * step).sum() / spot.sum() + 1j * (y + (spot * step[:, None]).sum() / spot.sum())))
    kept = []
    for _, at in sorted(found, key=lambda one: -one[0]):
        if all(abs(at - other) > 5 for other in kept):
            kept.append(at)
        if len(kept) == most:
            break
    return np.array(kept)


def pairs(points, far=0):
    a, b = (i.ravel() for i in np.indices((len(points),) * 2))
    some = np.abs(points[b] - points[a]) > far
    return points[a[some]], points[b[some]] - points[a[some]]


def laid(photo, plate):
    """The matrix (2 x 3) that takes a place on the plate to the same place in the sky on the photograph, and how well: stars, median distance."""
    # Every pair of bright stars of the one could be every pair of the other. Only the true answer is given again and again.
    (at, way), (to, goes) = pairs(photo[:45], 1), pairs(plate[:75], WORK / 6)
    scale = (goes[:, None] / way).ravel()
    shift = (to[:, None] - at * scale.reshape(len(to), -1)).ravel()
    middle = WORK / 2 * (1 + 1j) * scale + shift
    guess = np.round(np.stack([np.log(np.abs(scale)) * 100, np.angle(scale) * 100, middle.real / 8, middle.imag / 8], 1))
    _, which, votes = np.unique(guess @ [1, 1e4, 1e8, 1e13], return_inverse=True, return_counts=True)
    best = (0, None)
    for n in np.argsort(-votes)[:25]:
        there = photo * scale[which == n].mean() + shift[which == n].mean()
        best = max(best, (int((np.abs(there[:, None] - plate).min(1) < 2 * CLOSE).sum()), n), key=lambda one: one[0])
    there = photo * scale[which == best[1]].mean() + shift[which == best[1]].mean()
    on, xy = lambda p: np.stack([p.real, p.imag, np.ones(len(p))], 1), lambda p: np.stack([p.real, p.imag], 1)
    for _ in range(4):
        apart = np.abs(there[:, None] - plate)
        same, nearest = apart.min(1) < CLOSE, apart.argmin(1)
        there = on(photo) @ np.linalg.lstsq(on(photo[same]), xy(plate[nearest[same]]), rcond=None)[0] @ [1, 1j]
    back = np.linalg.lstsq(on(plate[nearest[same]]), xy(photo[same]), rcond=None)[0]
    return back.T, int(same.sum()), float(np.median(np.abs(there[same] - plate[nearest[same]])))


def main(where):
    Image.MAX_IMAGE_PIXELS = 200_000_000
    known = json.loads(pathlib.Path(__file__).with_name("photos.json").read_text())
    wanted = {entry["file"]: key for key, entries in known.items() for entry in entries if entry.get("near")}
    for title, about in pages(sorted(wanted), iiprop="url"):
        name = wanted[title].lower().replace(" ", "")
        plate = Image.open(pathlib.Path(where) / f"{name}-sky.webp").convert("RGB")
        photo = Image.open(io.BytesIO(get(about["url"]))).convert("RGB")
        small = photo.resize((WORK, round(photo.height * WORK / photo.width)), Image.LANCZOS)
        matrix, many, apart = laid(stars(small), stars(plate.resize((WORK, WORK), Image.LANCZOS)))
        if many < 100 or apart > 0.5:
            sys.exit(f"{title}: does not lie on the plate: {many} stars, {apart:.2f} of {WORK} points apart")
        # A point of the cut is as large as several of the photograph: make it smaller first, or the faint stars flicker.
        finer = np.sqrt(abs(np.linalg.det(matrix[:, :2]))) * WORK / plate.width  # points of `small` for one of the cut
        wide = min(photo.width, round(WORK / finer))
        photo = photo.resize((wide, round(photo.height * wide / photo.width)), Image.LANCZOS)
        # Places are counted from the middle of the first point, and PIL counts from its corner.
        to, half = wide / WORK, 0.5
        turn = matrix[:, :2] * to * WORK / plate.width
        move = ((matrix[:, 2] + half) - matrix[:, :2] @ [half, half]) * to
        cut = photo.transform(plate.size, Image.AFFINE, (*turn[0], move[0], *turn[1], move[1]), Image.BICUBIC)
        cut.save(pathlib.Path(where) / f"{name}-near.webp", "webp", quality=90, method=6)
        print(f"{name}: {title}, {many} stars, {apart * plate.width / WORK:.2f} points apart of {plate.width}")


if len(sys.argv) == 2:
    main(sys.argv[1])
else:
    sys.exit(__doc__)
