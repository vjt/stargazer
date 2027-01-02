import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../service"))
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np

import finished
import fits
import pattern

ROWS, COLS, NOISE, DARK = 240, 360, 1e-3, 0.02
HEAD = finished.head(COLS, ROWS).replace(b"%20d" % 3, b"%20d" % 2, 1).replace(b" " * 80, b"BAYERPAT= 'RGGB    '".ljust(80), 1)


class Pattern(unittest.TestCase):
    """A night that is made up: stars that drift over the sensor by whole points, noise, and a pattern that stays where it is."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        os.mkdir(self.tmp + "/process")

    def night(self, frames, step, strength):
        """Writes the frames and what Siril notes about them, and finds their pattern. Each has moved by `step` points, an even number, so that red stays on red."""
        r, far = np.random.RandomState(7), step * (frames - 1)
        y, x = np.mgrid[:ROWS, :COLS + far].astype("f4")
        self.stars = [(cy, cx, light) for cy, cx, light in zip(r.randint(30, ROWS - 30, 24), r.randint(far + 30, COLS - 30, 24), np.geomspace(0.003, 1, 24))]
        self.sky = DARK + sum(light * np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / 8) for cy, cx, light in self.stars)
        self.fixed = r.standard_normal((ROWS, COLS)) * strength * NOISE
        self.hot = r.randint(0, ROWS, 30), r.randint(0, COLS, 30)
        self.fixed[self.hot] += 30 * strength * NOISE
        self.frames = [self.sky[:, k * step:k * step + COLS] + self.fixed + r.standard_normal((ROWS, COLS)) * NOISE for k in range(frames)]
        self.step, self.common = step, np.s_[:, far:COLS]
        for k, a in enumerate(self.frames, 1):
            fits.write(f"{self.tmp}/process/pp_light0_{k:05d}.fit", a[None], HEAD)
        with open(self.tmp + "/process/one_.seq", "w") as f:
            f.write("".join(f"R1 4.7 4.7 0.9 0 0 1 H 1 0 {k * step} 0 1 0 0 0 1\n" for k in range(frames)))
        found = pattern.find(self.tmp, "one_", [frames], self.siril, None)
        return fits.read(self.tmp + "/pat0.fit")[1][0] if found == [0] else found

    def total(self, which=slice(None), less=0):
        """The mean of the frames laid upon each other, where all of them reach."""
        out = np.zeros((ROWS, COLS), "f4")
        out[self.common] = np.mean([(a - less)[:, self.common[1].start - k * self.step:COLS - k * self.step] for k, a in list(enumerate(self.frames))[which]], 0)
        return out

    def siril(self, w, script, limit, log):
        """Of Siril only this: the sums of the two halves, in colours."""
        for first, last, out in re.findall(r"\nselect m_one_ (\d+) (\d+)\nstack .* -out=(\S+)", script):
            a = self.total(slice(int(first) - 1, int(last)))
            layers = []
            for points in ((1, 0),), ((1, 1), (0, 0)), ((0, 1),):  # RGGB from the top: the file begins with the row at the bottom
                there = np.zeros_like(a)
                for j, i in points:
                    there[j::2, i::2] = a[j::2, i::2] != 0
                layers.append(np.where(a, pattern.mean(a, there, 3), 0))
            fits.write(out + ".fit", np.stack(layers), finished.head(COLS, ROWS))
        return True, ""

    def light(self, a):
        """Of every star, against what is true."""
        around = [np.s_[cy - 6:cy + 7, cx - 6:cx + 7] for cy, cx, _ in self.stars]
        return np.array([(a[q] - DARK).sum() / (self.sky[q] - DARK).sum() for q in around])

    def test_the_pattern_is_found_and_the_stars_keep_their_light(self):
        p = self.night(frames=6, step=6, strength=0.6)
        before, after = self.total(), self.total(less=p)
        empty = self.sky[self.common] < DARK + NOISE / 100
        noise, streaks, left = NOISE / 6 ** 0.5, *(np.std((a - self.sky[:, :COLS])[self.common][empty]) for a in (before, after))
        self.assertGreater(streaks / noise, 1.2)
        self.assertLess(left / noise, 1.03)
        self.assertGreater(np.median(p[self.hot] / self.fixed[self.hot]), 0.9)  # the median: the outermost of them are in no frame under a known sky
        star = self.light(after) - self.light(before)
        self.assertLess(np.abs(star[12:]).max(), 0.01)  # the faint ones are in the noise, each for itself
        self.assertLess(abs(star[:12].mean()), 0.02)
        for cy, cx, _ in self.stars[-4:]:  # no square and no hole around the bright ones
            ring = np.s_[max(cy - 30, 0):cy + 31, cx - 30:cx + 31]
            self.assertLess(abs(float(np.median((after - before)[ring]))), noise / 5)

    def test_the_same_files_give_the_same_pattern(self):
        self.assertTrue(np.array_equal(self.night(frames=5, step=10, strength=0.6), self.night(frames=5, step=10, strength=0.6)))

    def test_where_nothing_is_fixed_next_to_nothing_is_taken_away(self):
        p = self.night(frames=8, step=8, strength=0)
        self.assertLess(np.std(p) / NOISE, 0.15)  # the mean itself has 0.35: one over the root of 8

    def test_without_drift_or_with_too_few_frames_nothing_is_taken_away(self):
        for frames, step in ((12, 0), (3, 20)):
            with self.subTest(frames=frames, step=step):
                self.assertEqual(self.night(frames=frames, step=step, strength=0.6), [])


if __name__ == "__main__":
    unittest.main()
