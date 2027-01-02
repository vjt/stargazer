"""White, from the stars of each set: what the camera makes of a star like the sun, through its filter, if it has one, and through the air of that night. No file says whether there was a filter
in front of it; the stars know. How red a star is from here Gaia has measured, BP-RP, with the dust before it: near the Milky Way the stars are redder than they are hot, and a white taken from
their temperature was wrong by up to 36%.

The light of a star is added up from the bare points of the calibrated frames of the set, red, green and blue for themselves. Not after the colours are made: there a very narrow star has up to 18% too much
red. Measured on 91 sets of one camera: r/g 0.513 and b/g 0.652 for the sun without a filter, the nights 3 and 4% apart, near the Milky Way and far from it; 0.39 and 0.86 through a filter."""
import os
import re
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import fits
import pattern

COLOURS = os.environ.get("CATALOGS", "/catalogs") + "/colours.dat"  # made by catalogue.py
STAR = np.dtype([("ra", "<f4"), ("dec", "<f4"), ("g", "<i2"), ("colour", "<i2")])  # degrees, thousandths
SUN = 0.818  # its BP-RP: Creevey and others 2023, A&A 674, A39, equation 6 (+-0.029)
WIDE = 40
down, right = np.mgrid[-WIDE:WIDE + 1, -WIDE:WIDE + 1]
STARS, SKY = np.hypot(down, right) < 12, np.abs(np.hypot(down, right) - 32) < 8  # wider than the widest star so far; 8 or 16 points give the same white to 1%


def near(ra, dec, far):
    """The stars of the catalogue that are not farther than that from a place, all in degrees. Of the file only the belts of declination that it touches are read."""
    begin = np.fromfile(COLOURS, "<i8", 181)
    first, last = (int(begin[int(np.clip(np.floor(d) + 90, 0, 180))]) for d in (dec - far, dec + far + 1))
    s = np.fromfile(COLOURS, STAR, last - first, offset=begin.nbytes + first * STAR.itemsize)
    d, d0 = np.radians(s["dec"].astype("f8")), np.radians(dec)
    return s[np.sin(d) * np.sin(d0) + np.cos(d) * np.cos(d0) * np.cos(np.radians(s["ra"] - ra)) > np.cos(np.radians(far))]


def places(head, stars):
    """Where they are in a picture that Siril has solved: columns and rows from 0, the lowest row first, as in the file."""
    H = {m[1].decode(): float(m[2]) for m in re.finditer(rb"(CRPIX\d|CRVAL\d|CDELT\d|PC\d_\d|[AB]P_\d_\d) *= *(-?[\d.E+-]+)", head)}
    a, d, d0 = np.radians(stars["ra"] - H["CRVAL1"]), np.radians(stars["dec"].astype("f8")), np.radians(H["CRVAL2"])
    k = np.sin(d0) * np.sin(d) + np.cos(d0) * np.cos(d) * np.cos(a)
    flat = np.degrees([np.cos(d) * np.sin(a) / k, (np.cos(d0) * np.sin(d) - np.sin(d0) * np.cos(d) * np.cos(a)) / k])
    u, v = np.linalg.solve([[H[f"PC{i}_{j}"] * H[f"CDELT{i}"] for j in (1, 2)] for i in (1, 2)], flat)
    bent = {c: sum(x * u ** int(n[3]) * v ** int(n[5]) for n, x in H.items() if n.startswith(c + "P_")) for c in "AB"}
    return u + bent["A"] + H["CRPIX1"] - 1, v + bent["B"] + H["CRPIX2"] - 1


def lights(path, x, y):
    """Of each star light and error in the red, the green and the blue, as means over the bare points of that colour. Not a number where it is not whole in this frame, or anywhere near full.
    Full is the highest point of the frame; half of that is a guess on the safe side."""
    head, a = fits.read(path)
    a, (rows, cols) = a[0], a.shape[1:]
    x, y = np.round(x).astype(int), np.round(y).astype(int)
    there = (x >= WIDE) & (y >= WIDE) & (x < cols - WIDE) & (y < rows - WIDE)
    full, out = a.max() / 2, np.full((len(x), 6), np.nan)
    order = re.search(rb"BAYERPAT= *'(\w{4})", head)[1].decode()  # from the top row
    for j, i in (0, 0), (0, 1), (1, 0), (1, 1):
        mine = np.flatnonzero(there & (y % 2 == j) & (x % 2 == i))
        which = np.array(["RGB".index(c) for c in order])[(rows - 1 - j - down) % 2 * 2 + (i + right) % 2]
        for some in np.array_split(mine, len(mine) // 500 + 1):
            s = a[y[some, None, None] + down, x[some, None, None] + right]
            light, error = [], []
            for c in range(3):
                p, sky = s[:, STARS & (which == c)], s[:, SKY & (which == c)]
                dark = np.median(sky, 1)
                light.append(p.mean(1) - dark)
                error.append(1.4826 * np.median(np.abs(sky - dark[:, None]), 1) / np.sqrt(p.shape[1]))
            out[some] = np.where(s[:, STARS].max(1) < full, [*light, *error], np.nan).T
    return out


def fit(x, y, error):
    """The b of y = b exp(m x), and its error as a part of it. Each star counts by its own error and by how far the stars lie apart among themselves; who lies over three times that off is out.
    Not a line through the logarithms: a colour that lies in the noise would choose its own stars."""
    b, m, apart, those = np.median(y), 0, 0.1, np.ones(len(y), bool)
    for _ in range(50):
        f = b * np.exp(m * x)
        J = np.stack([f / b, f * x], 1)[those] / np.hypot(error, apart * f)[those, None]
        C = np.linalg.pinv(J.T @ J)
        b, m = np.array([b, m]) + C @ J.T @ ((y - f) / np.hypot(error, apart * f))[those]
        f = b * np.exp(m * x)
        apart = np.sqrt(max((1.4826 * np.median(np.abs(y / f - 1)[those])) ** 2 - np.median((error / f)[those] ** 2), 1e-4))
        those = np.abs(y - f) < 3 * np.hypot(error, apart * f)
    return b, np.sqrt(C[0, 0]) / b


def find(w, seq, sets, solve, log):
    """After `register`: for each set how much stronger its red, green and blue must become, or None where the stars do not say. solve(k) makes w/solved.fit, the frame k of the sequence with
    its place in the sky, and says whether it could."""
    at = pattern.places(f"{w}/process/{seq.rstrip('_')}_.seq")
    first = next((k for k, (h, _) in enumerate(at) if h is not None and np.allclose(h, np.eye(3))), None)  # the others are laid on this one
    if first is None or not os.path.exists(COLOURS) or not solve(first):
        return [None] * len(sets)
    p = [p for s in sets for p in s["light"]][first]
    stars = near(p.at[0] * 15, p.at[1], p.at[2])
    with open(w + "/solved.fit", "rb") as f:
        head = fits.header(f)
    x, y = places(head, stars)
    rows = fits.card(head, b"NAXIS2")

    def frame(job):
        name, (h, _) = job
        u, v, k = np.linalg.solve(h, [x, rows - 1 - y, np.ones(len(x))])  # Siril counts the rows from the top
        return lights(f"{w}/process/{name}.fit", u / k, rows - 1 - v / k)
    out, names = [], [f"pp_light{n}_{k + 1:05d}" for n, s in enumerate(sets) for k in range(len(s["light"]))]
    for n, s in enumerate(sets):
        here = [(name, h) for name, h in zip(names, at) if name.startswith(f"pp_light{n}_") and h[0] is not None]
        with ThreadPoolExecutor(4) as pool:
            a = np.array(list(pool.map(frame, here)) or [np.full((len(stars), 6), np.nan)])
        those = np.median(np.nan_to_num(a[:, :, 1] / a[:, :, 4]), 0) > 20  # the green decides who counts, in more than half of the frames: under that the red is what lies beside the star too
        if those.sum() < 3:  # a line goes through any two
            out.append(None)
            continue
        a = a[:, those]
        light, error = np.nanmean(a[:, :, :3], 0).T, np.sqrt(np.nanmean(a[:, :, 3:] ** 2, 0) / np.isfinite(a[:, :, 3:]).sum(0)).T  # as in the sum of the set: its frames may have had two filters in turns
        redder = stars["colour"][those] / 1000 - SUN
        r, b = (fit(redder, light[c] / light[1], np.hypot(error[c], light[c] / light[1] * error[1]) / light[1]) for c in (0, 2))
        out.append([1 / r[0], 1, 1 / b[0]])
        with open(log or os.devnull, "a") as f:
            f.write(f"white of set {n}: r/g {r[0]:.3f} +- {100 * r[1]:.1f}%, b/g {b[0]:.3f} +- {100 * b[1]:.1f}%, {those.sum()} stars in {len(here)} frames\n")
    return out
