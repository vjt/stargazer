import os
import re
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../service"))
import numpy as np

import catalogue
import fits
import white

COLS, ROWS, RA, DEC = 900, 700, 250.4, 36.3


def head(*cards):
    return "".join(f"{k:8}= {v:>20}".ljust(80) for k, v in cards).encode().ljust(5680) + fits.END


class White(unittest.TestCase):
    """A camera that sees a star like the sun half as strong in the red as in the green, and 0.7 times in the blue; the redder a star, the more red and the less blue."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = tmp.name
        os.mkdir(self.w + "/process")
        r = np.random.RandomState(1)
        y, x = (v.ravel().astype(float) for v in np.mgrid[60:660:60, 60:880:60])
        self.x, self.y, self.colour, self.g = x + r.uniform(-9, 9, len(x)), y + r.uniform(-9, 9, len(x)), r.uniform(0.4, 1.6, len(x)), 10 ** r.uniform(-1.2, 1.2, len(x))
        # where they stand in the sky, for a telescope that looks there without turning, a point being 0.0005 degrees
        xi, eta, d0 = np.radians((self.x - 450) * -0.0005), np.radians((self.y - 350) * 0.0005), np.radians(DEC)
        ra = RA + np.degrees(np.arctan2(xi, np.cos(d0) - eta * np.sin(d0)))
        dec = np.degrees(np.arctan((np.sin(d0) + eta * np.cos(d0)) * np.cos(np.radians(ra - RA)) / (np.cos(d0) - eta * np.sin(d0))))
        stars = np.zeros(len(x) + 2, white.STAR)
        stars["ra"], stars["dec"], stars["colour"] = [*ra, 10, 11], [*dec, -20, 80], [*(self.colour * 1000), 800, 800]
        stars = stars[np.argsort(np.floor(stars["dec"]), kind="stable")]
        with open(self.w + "/colours.dat", "wb") as f:
            f.write(np.searchsorted(np.floor(stars["dec"]), np.arange(-90, 91)).astype("<i8").tobytes() + stars.tobytes())
        patch = mock.patch.object(white, "COLOURS", self.w + "/colours.dat")
        patch.start()
        self.addCleanup(patch.stop)

    def frame(self, n, k, by=(0.5, 0.7), slope=(0.3, -0.4), shift=0):
        """Writes one light as it is before its colours are made: red, green and blue points in turns. A star is full over 0.2."""
        r, (yy, xx) = np.random.RandomState(10 * n + k), np.mgrid[:ROWS, :COLS]
        rgb = [np.full((ROWS, COLS), sky) for sky in (0.004, 0.01, 0.006)]
        for x, y, c, g in zip(self.x - shift, self.y, self.colour, self.g):
            i, j = np.s_[max(int(y) - 15, 0):int(y) + 16], np.s_[max(int(x) - 15, 0):int(x) + 16]
            star = 0.1 * g * np.exp(-((xx[i, j] - x) ** 2 + (yy[i, j] - y) ** 2) / 12)
            for plane, strong in zip(rgb, (by[0] * np.exp(slope[0] * (c - 0.818)), 1, by[1] * np.exp(slope[1] * (c - 0.818)))):
                plane[i, j] += star * strong
        a, up = np.zeros((ROWS, COLS)), ROWS - 1 - yy  # RGGB, and the file begins with the lowest row
        for plane, there in zip(rgb, ((up % 2 == 0) & (xx % 2 == 0), (up + xx) % 2 == 1, (up % 2 == 1) & (xx % 2 == 1))):
            a[there] = plane[there]
        a = np.minimum(a + r.standard_normal(a.shape) * 1e-4, 0.2)
        fits.write(f"{self.w}/process/pp_light{n}_{k + 1:05d}.fit", a[None], head(("SIMPLE", "T"), ("BITPIX", -32), ("NAXIS", 2), ("NAXIS1", COLS), ("NAXIS2", ROWS), ("BAYERPAT", "'RGGB    '")))

    def find(self, sets, shifts, solved=True):
        with open(self.w + "/process/all_.seq", "w") as f:
            f.write("".join(f"R1 3 3 0.9 1 0 99 H 1 0 {s} 0 1 0 0 0 1\n" for s in shifts))

        def solve(k):
            self.assertEqual(k, shifts.index(0))  # the one on which the others are laid
            if solved:
                fits.write(self.w + "/solved.fit", np.zeros((1, 2, 2)), head(("SIMPLE", "T"), ("BITPIX", -32), ("NAXIS", 2), ("NAXIS1", COLS), ("NAXIS2", ROWS), ("CRPIX1", 451.0), ("CRPIX2", 351.0),
                           ("CRVAL1", RA), ("CRVAL2", DEC), ("CDELT1", -0.0005), ("CDELT2", 0.0005), ("PC1_1", 1.0), ("PC1_2", 0.0), ("PC2_1", 0.0), ("PC2_2", 1.0), ("AP_0_0", 0.0), ("BP_0_0", 0.0)))
            return solved
        return white.find(self.w, "all_", [{"light": [types.SimpleNamespace(at=[RA / 15, DEC, 0.45, 1000])] * n} for n in sets], solve, None)

    def test_each_set_has_the_white_of_its_stars(self):
        """The second has a filter in front of it, through which blue and green see the same light. The frames have moved by an odd number of points, so red lies where green was."""
        for k, shift in enumerate((-7, 0)):
            self.frame(0, k, shift=shift)
        self.frame(1, 0, by=(0.35, 0.86), slope=(0.6, 0), shift=5)
        for found, true in zip(self.find([2, 1], [-7, 0, 5]), ((0.5, 0.7), (0.35, 0.86))):
            np.testing.assert_allclose(found, [1 / true[0], 1, 1 / true[1]], rtol=0.01)

    def test_a_filter_for_some_frames(self):
        """In two of four frames there is next to no red. In the sum a star like the sun has half of the red of the others, and that is what is made white."""
        for k in range(4):
            self.frame(0, k, by=(0.02 if k % 2 else 0.4, 0.8))
        np.testing.assert_allclose(self.find([4], [0] * 4)[0], [1 / 0.21, 1, 1 / 0.8], rtol=0.01)

    def test_no_white_without_stars(self):
        """Not when nobody knows where the telescope looked, not when clouds hide them all, and not without the catalogue."""
        for k in range(2):
            self.frame(0, k)
        self.assertEqual(self.find([2], [0, 0], solved=False), [None])
        self.g[:] = 0
        for k in range(2):
            self.frame(0, k)
        self.assertEqual(self.find([2], [0, 0]), [None])
        os.remove(self.w + "/colours.dat")
        self.assertEqual(self.find([2], [0, 0]), [None])


class Catalogue(unittest.TestCase):
    def test_a_field_is_found_in_what_the_archive_gave(self):
        """It gives no more than so many stars at once, and gives up after a minute: then the tile is asked for in quarters. Every star is there once."""
        r = np.random.RandomState(1)
        number = np.sort(r.randint(0, 12 * 4 ** 12, 4000)) * 2 ** 35  # Gaia's own, which begins with the tile
        sky = np.stack([r.uniform(0, 360, 4000), np.degrees(np.arcsin(r.uniform(-0.57, 1, 4000))), r.uniform(5, 15, 4000), r.uniform(0.4, 1.6, 4000)], 1)
        sky[:40, :2] = [[0.01, 41.99], [359.99, 42.01]] * 20  # where two belts meet, and the circle closes

        def ask(adql):
            a, b = map(int, re.search(r"BETWEEN (\d+) AND (\d+)", adql).groups())
            rows = sky[(number >= a) & (number <= b)]
            return None if a == 0 and b >= 4 ** 8 * 2 ** 35 - 1 else [[repr(float(v)) for v in row] for row in rows[:3]]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(catalogue, "ask", ask), mock.patch.object(catalogue, "MOST", 3), mock.patch("builtins.print"), \
                mock.patch.object(white, "COLOURS", tmp + "/colours.dat"):
            catalogue.main(tmp)
            self.assertEqual(os.listdir(tmp), ["colours.dat"])
            self.assertEqual(len(white.near(0, 90, 180)), 4000)
            self.assertEqual(len(white.near(0, 42, 0.1)), 40)
            far = np.degrees(np.arccos(np.clip(np.sin(np.radians(sky[:, 1])) * np.sin(0.5) + np.cos(np.radians(sky[:, 1])) * np.cos(0.5) * np.cos(np.radians(sky[:, 0]) - 2), -1, 1)))
            self.assertEqual(sorted(white.near(np.degrees(2), np.degrees(0.5), 20)["g"]), sorted(np.round(sky[far < 20, 2] * 1000)))


if __name__ == "__main__":
    unittest.main()
