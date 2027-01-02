"""The fixed pattern of the sensor, found in the lights themselves. What the dark leaves (its own noise, another temperature, the response of each point) stays at its place on the sensor, while
the stars drift over it from frame to frame. The sum follows the stars, so it drags every such point along the drift: streaks, "walking noise".
Here the frames are NOT aligned: each one less the sky, as the sky lay in that frame, leaves pattern and noise, and the mean over the frames leaves the pattern. That goes from every frame like
a second dark, before the colours are made.

Two things must not get into that mean. Stars: what is left of one in the frames is taken from it in the sum, the more the slower the drift, and lies as a ghost beside it. So whatever two sums
of half the frames each have in common is light, and goes from the frames first, and no mean around it knows of it (`sky`). And noise: the mean has that of one frame, over the root of their
number. So only as much of it is taken away as is pattern (`together`): with few frames or a weak pattern that is little, and with none next to nothing.

What remains: a star that the two sums do not know is in the mean with its share of one frame, and loses that. At 5 sigma it is no more than what the noise loses, at 2 sigma it is more."""
import glob
import math
import os
import re
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import fits


def box(a, n):
    """The mean over n x n points, n odd; at the edge over those that are there."""
    for axis in (0, 1):
        c = np.cumsum(a, axis=axis, dtype="f8")
        c = np.concatenate([np.zeros_like(c[:1] if axis == 0 else c[:, :1]), c], axis=axis)
        i = np.arange(a.shape[axis])
        hi, lo = np.minimum(i + n // 2 + 1, len(i)), np.maximum(i - n // 2, 0)
        k = (hi - lo).astype("f8")
        a = ((c[hi] - c[lo]) / k[:, None] if axis == 0 else (c[:, hi] - c[:, lo]) / k).astype("f4")
    return a


def mean(a, good, n):
    """The same over the good points only."""
    return box(a * good, n) / np.maximum(box(good.astype("f4"), n), 1e-6)


def blur(a, d):
    """The mean with the weights 1 4 6 4 1 in both directions, over points that lie d apart; outside there is nothing."""
    for axis in (0, 1):
        a = np.moveaxis(a, axis, 0)
        p = np.pad(a, ((2 * d, 2 * d), (0, 0)))
        n = len(a)
        a = np.moveaxis(((p[d:d + n] + p[3 * d:3 * d + n]) * 4 + p[2 * d:2 * d + n] * 6 + p[:n] + p[4 * d:]) / 16, 0, axis)
    return a


def spread(a):
    """Sigma of the noise, whether there are stars or not."""
    a = a[::7, ::5]
    return 1.4826 * float(np.nanmedian(np.abs(a - np.nanmedian(a))))


def fit(f, e, s):
    """How many times e is in f, whose noise is s. A point where e is strong counts once, so that no burnt star decides."""
    k = 1.0
    for _ in range(9):
        w = 1 / (s * s + (k * e) ** 2)
        k = float((w * f * e).sum(dtype="f8") / max((w * e * e).sum(dtype="f8"), 1e-30))
    return k


def places(seq):
    """From Siril's .seq after `register`: of each frame the matrix to the reference, None if it has none, and the width of its stars."""
    with open(seq) as f:
        rows = [re.match(r"R\S* (\S+) .* H (.*)", line) for line in f]
    out = [(np.array(r[2].split(), "f8").reshape(3, 3), float(r[1])) for r in rows if r]
    return [(h if h[2, 2] else None, s) for h, s in out]


def sky(a, b, far, near):
    """The sky, from the sums of the two halves: what is smooth, the light that stands out of it, and where there is any.
    It is taken apart in bands, each point against the mean around it, twice as wide every time. What both halves have there, by more than chance, in the three colours together, is a star or a
    piece of a nebula. From there on it is unknown what lies under it, and it is in no mean any more, until one is wide enough to close the hole from around it: what it had over that is its
    light, and stands out. So no star lifts the sky beside it, as bright and as wide as it may be. (A plain mean is lifted, by less than the noise of one point, and nobody notices: then there
    is a pale square around every bright star, in the pattern and in the picture.) What no mean closes, the heart of a galaxy, is all light."""
    good = ((a != 0) & (b != 0)).all(0)
    rest = np.stack([(c - np.median(c[good])) * good for c in (*a, *b)])
    light, known = np.zeros_like(rest), good

    def around(d):
        """The mean around each point over those that are known, and whether there are any."""
        there = known.astype("f4")
        reach = blur(there, d)
        with ThreadPoolExecutor(6) as pool:
            return np.stack(list(pool.map(lambda c: blur(c * there, d) / np.maximum(reach, 1e-9), rest))), reach > 1e-3  # one point at the corner has 1/256
    for k in range(int(math.log2(far / 2))):
        d, n = 2 ** k, 2 ** (k + 1) + 1
        band = np.where(known, rest - around(d)[0], np.nan)
        u, v = (np.nan_to_num(np.stack([c / spread(c) for c in half])) for half in (band[:3], band[3:]))
        alike = box((u * v).sum(0), n) / np.sqrt(np.maximum(np.maximum(box((u * u).sum(0), n), box((v * v).sum(0), n)), 1e-30))  # a hot point, which one half has, is not alike
        known = known & ~(alike > 3 * spread(np.where(known, alike, np.nan)))
        low, closed = around(d)
        light += np.where(closed & ~known, rest - low, 0)
        rest, known = np.where(closed, low, rest), closed
    light, rest = (light + rest * ~known) * good, rest * known
    by = [fit(box(light[c], near), box(light[3 + c], near), spread(a[c])) for c in range(3)]  # the halves may have another exposure
    return *(np.stack([(q[c] + by[c] * q[3 + c]) / 2 for c in range(3)]) for q in (rest, light)), good.astype("f4")


def sample(a, x, y):
    """The value between four points."""
    i, j = np.floor(x).astype("i4"), np.floor(y).astype("i4")
    u, v = (x - i).astype("f4"), (y - j).astype("f4")
    i, j = np.clip(i, 0, a.shape[1] - 2), np.clip(j, 0, a.shape[0] - 2)
    return (a[j, i] * (1 - u) + a[j, i + 1] * u) * (1 - v) + (a[j + 1, i] * (1 - u) + a[j + 1, i + 1] * u) * v


def less(path, H, model, far, near):
    """A calibrated frame, its colours not made yet, less the sky, and how wrong the sky may be there, both over the noise of the frame; that noise, for each of the four points of a square."""
    head, frame = fits.read(path)
    frame, (smooth, light, good) = frame[0], model
    rows, cols = frame.shape
    colours = re.search(rb"BAYERPAT= *'(\w{4})", head)[1].decode()
    r, doubt, noise = np.full_like(frame, np.nan), np.zeros_like(frame), np.ones((2, 2), "f4")
    n, star = far // 2 | 1, near // 2 | 1  # of each colour there is every second point
    for j, i in (0, 0), (0, 1), (1, 0), (1, 1):
        x, y = np.meshgrid(np.arange(i, cols, 2, "f8"), rows - 1 - np.arange(j, rows, 2, "f8"))  # Siril counts the rows from the top, the file from the bottom
        w = H[2, 0] * x + H[2, 1] * y + H[2, 2]
        u, v = (H[0, 0] * x + H[0, 1] * y + H[0, 2]) / w, rows - 1 - (H[1, 0] * x + H[1, 1] * y + H[1, 2]) / w
        c, f = "RGB".index(colours[(rows - 1 - j) % 2 * 2 + i]), frame[j::2, i::2]
        E = sample(light[c], u, v)
        M = sample(smooth[c], u, v) + E
        ok = (u >= 1) & (v >= 1) & (u < cols - 2) & (v < rows - 2) & (sample(good, u, v) > 0.999)
        if not ok.any():
            continue
        h, m = (box((a - mean(a, ok, n)) * ok, star) for a in (f, M))  # over a whole star: its light is the same in frame and sum, its peak is not
        b = fit(h, m, spread(h))
        E *= b
        q = f - M * b
        q -= np.median(q[ok])
        s = spread(q)
        for _ in range(2):  # the glow of this frame and its clouds: the mean around each point, in which nothing counts for more than its noise
            w = ok / (s * s + E * E)
            most = 3 / np.sqrt(np.maximum(w, 1e-30))
            q = q - box(w * np.clip(q, -most, most), n) / np.maximum(box(w, n), 1e-30)
            s = spread(q)
        g = ok * E * E / (s * s + E * E) ** 2  # what is left at the stars, as a part of them: the seeing of this frame
        d = max(float((g * (q * q - s * s)).sum(dtype="f8") / max((g * E * E).sum(dtype="f8"), 1e-30)), 0) ** 0.5
        r[j::2, i::2], doubt[j::2, i::2], noise[j, i] = np.where(ok, q / s, np.nan), d * np.abs(E) / s, s
    return np.stack([r, doubt]).astype("f2"), noise


def together(rests, far, near, strip=256):
    """The mean over the frames, each with the weight of what is known there; what only one frame has is out at 3 sigma, as in the sum. Of it, as much as is pattern and no more, which leaves
    the least error: v / (v + D). D is how wrong the mean is: what the early frames and the late ones have not in common, and the doubt about the sky. In the two every star lies elsewhere,
    so the light of those that the sky does not know counts as an error too. v is what the mean is spread beyond that. All this twice: for the single points, and for what is as wide as a
    star, where that light is. A point that stands out by more than chance is a hot one, and goes whole."""
    _, rows, cols = rests[0][0].shape
    noise, half = np.stack([s for _, s in rests]), len(rests) // 2
    early, late, U, V, doubt = (np.zeros((rows, cols), "f4") for _ in range(5))

    def some(y):
        r, e = (np.stack([q[k, y:y + strip] for q, _ in rests]).astype("f4") for k in (0, 1))
        s = np.tile(noise, (1, r.shape[1] // 2 + 1, cols // 2 + 1))[:, :r.shape[1], :cols]
        r, e = r * s, e * s
        v, there = s * s + e * e, np.isfinite(r)
        r[~there] = 0
        w = (there & (np.abs(r - np.nanmedian(np.where(there | ~there.any(0), r, np.nan), axis=0)) < 3 * np.sqrt(v))) / v
        for a, W, those in (early, U, np.s_[:half]), (late, V, np.s_[half:]):
            W[y:y + strip] = w[those].sum(0)
            a[y:y + strip] = (w * r)[those].sum(0) / np.maximum(W[y:y + strip], 1e-30)
        doubt[y:y + strip] = (w * e).sum(0) / np.maximum(w.sum(0), 1e-30)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(some, range(0, rows, strip)))
    P = np.zeros((rows, cols), "f4")
    for j, i in (0, 0), (0, 1), (1, 0), (1, 1):
        a, b, u, v, m = (q[j::2, i::2] for q in (early, late, U, V, doubt))
        W, both = np.maximum(u + v, 1e-30), (u > 0) & (v > 0)
        if not both.any():
            continue
        wide = [mean(np.clip(q, -3 * spread(q), 3 * spread(q)), w > 0, near // 2 | 1) for q, w in ((a, u), (b, v))]
        for (x, y), n, points in ((a - wide[0], b - wide[1]), near, True), (wide, far, False):
            p, D = (u * x + v * y) / W, (x - y) ** 2 * u * v / W  # 1 where all of it is the noise of the single frames
            D = mean(D, both, n // 2 | 1) / W + m * m
            k = max(spread(np.where(both, p, np.nan)) ** 2 - float(np.median(D[both])), 0)
            P[j::2, i::2] += both * p * np.where(points & (p * p > 9 * (k + D)), 1, k / np.maximum(k + D, 1e-30))
    return P


def find(w, seq, counts, siril, log):
    """After `register`: makes pat<n>.fit in w for each set of pp_light<n>_ that can have one, and returns their numbers. counts: how many frames each set has."""
    at = places(f"{w}/process/{seq.rstrip('_')}_.seq")
    frames = [f"{w}/process/pp_light{n}_{k + 1:05d}.fit" for n, c in enumerate(counts) for k in range(c)]
    have = [i for i, (h, _) in enumerate(at) if h is not None]
    near = 2 * math.ceil(np.median([at[i][1] for i in have])) + 1
    with open(frames[0], "rb") as f:
        head = f.read(2880)
    middle = np.array([int(re.search(rb"NAXIS%d *= *(\d+)" % k, head)[1]) / 2 for k in (1, 2)] + [1])
    spot = {i: (at[i][0] @ middle)[:2] / (at[i][0] @ middle)[2] for i in have}

    def way(mine):
        p = np.array([spot[i] for i in mine])
        return float(np.hypot(*(p.max(0) - p.min(0))))
    sets = {n: [i for i in have if sum(counts[:n]) <= i < sum(counts[:n + 1])] for n in range(len(counts))}
    # Three frames, or none is in the middle; and a star must leave its own place, or what is under it cannot be seen. Without drift there are no streaks either.
    sets = {n: mine for n, mine in sets.items() if len(mine) >= 3 and way(mine) > near}
    if len(have) < 4 or not sets:  # two halves of two
        return []
    half = len(have) // 2
    s = f"cd {w}/process\nseqapplyreg {seq} -framing=current -prefix=m_\n"
    for k, (a, b) in enumerate(((1, half), (half + 1, len(have)))):  # -output_norm: Siril cuts off what is below zero, and zero is where no frame is
        s += f"unselect m_{seq} 1 {len(have)}\nselect m_{seq} {a} {b}\nstack m_{seq} rej 3 3 -norm=addscale -output_norm -weight=noise -filter-included -32b -out={w}/half{k}\n"
    ok, text = siril(w, s, 3600, log)
    assert ok, "the two halves: " + text[-300:]
    for f in glob.glob(f"{w}/process/m_{seq}*"):
        os.remove(f)
    far = int(min(way(have), 10 * near)) | 1  # what is wider than the drift looks the same in sky and pattern: it stays in the sky. Ten stars are wide enough: five or twenty give the same sum, its noise to 0.1%
    model = sky(*(fits.read(f"{w}/half{k}.fit")[1] for k in (0, 1)), far, near)

    def rest(i):  # on the disk: those of a long night are more than the memory has
        r, noise = less(frames[i], at[i][0], model, far, near)
        np.save(f"{w}/rest{i}.npy", r)
        return np.load(f"{w}/rest{i}.npy", mmap_mode="r"), noise
    for n, mine in sets.items():
        with ThreadPoolExecutor(6) as pool:
            P = together(list(pool.map(rest, mine)), far, near)
        for i in mine:
            os.remove(f"{w}/rest{i}.npy")
        fits.write(f"{w}/pat{n}.fit", P[None], fits.read(frames[mine[0]])[0])
    return list(sets)
