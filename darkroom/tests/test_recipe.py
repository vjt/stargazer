import os
import re
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../service"))
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np

import finished
import fits
import recipe

ONE = types.SimpleNamespace(camera="Canon EOS 6D", exposure=120, iso=1600)


class Recipe(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    def test_a_siril_that_is_killed_has_given_no_answer(self):
        """It must not be taken for `no stars there` or `these frames do not fit`."""
        with open(self.tmp + "/AppRun", "w") as f:
            f.write("#!/bin/sh\necho 'log: Reading FITS'\nkill -9 $$\n")
        os.chmod(self.tmp + "/AppRun", 0o755)
        with mock.patch.object(recipe, "SIRIL", self.tmp), self.assertRaises(recipe.Killed):
            recipe.siril(self.tmp + "/w", "load x\n", self.tmp + "/log")
        with open(self.tmp + "/log") as f:
            self.assertIn("exit code -9", f.read())

    def test_another_way_to_add_up_only_when_the_frames_have_nothing_in_common(self):
        for words, tries in (("log: No space left on device", 1), ("log: The intersection of all images is null or negative", 2)):
            with self.subTest(words), self.assertRaises(recipe.Failed), \
                    mock.patch.object(recipe.white, "find", return_value=[None] * 3), \
                    mock.patch.object(recipe, "siril", side_effect=lambda w, script, log=None: ("seqapplyreg" not in script, words)) as siril:
                recipe.add(f"{self.tmp}/{tries}", "sum", [{"light": [ONE], "dark": [], "flat": []}] * 3, lambda p: "x", None)
            self.assertEqual(siril.call_count, 1 + tries)  # the one before looks where the stars are

    def test_the_pattern_is_taken_away_before_the_colours_are_made(self):
        """And only from the set that has one. The frames lie where they lay before: what Siril found out about their stars stays. Without any pattern nothing is made twice."""
        for found in [], [1]:
            scripts, w = [], f"{self.tmp}/{len(found)}"

            def siril(w, script, log=None):
                scripts.append(script)
                if "merge" in script:
                    with open(w + "/process/all_.seq", "w") as f:
                        f.write("the stars" if "\nregister all_ -2pass" in script else "no stars")
                return True, ""

            def together(*rest):
                with open(w + "/process/all_.seq") as f:
                    return f.read()
            with self.subTest(found), mock.patch.object(recipe, "siril", siril), mock.patch.object(recipe, "together", together), \
                    mock.patch.object(recipe.white, "find", return_value=[[2, 1, 1.5]] * 2), mock.patch.object(recipe.pattern, "find", return_value=found) as find:
                self.assertEqual(recipe.add(w, "sum", [{"light": [ONE] * 3, "dark": [], "flat": []}] * 2, lambda p: "x", None), ("the stars", found, [0, 1]))
                self.assertEqual(find.call_args[0][:3], (w, "all_", [3, 3]))
                self.assertEqual(re.findall("-dark=(.*?) ", "".join(scripts)), [f"{w}/pat1"] * len(found))
                self.assertEqual(["-debayer" in s for s in scripts], [True, True, False] if found else [True, False])
                self.assertIn("seqapplyreg all_ -framing=min", scripts[-1])

    def test_white_of_daylight_where_the_stars_do_not_say(self):
        """Out of the raw file, for that set alone. To ask the stars, Siril looks for the frame in the sky, on which the others are laid, where the telescope looked."""
        scripts, light = [], types.SimpleNamespace(camera="Canon EOS 6D", exposure=120, iso=1600, at=[16.5, 36.25, 2, 987])
        said = types.SimpleNamespace(stdout="2048\n2048\n2048\n2048\n2048\n1024\n1024\n1638.4\n")

        def stars(w, seq, sets, solve, log):
            self.assertTrue(solve(1))
            return [[2.5, 1, 1.2], None]
        with mock.patch.object(recipe, "siril", lambda w, script, log=None: (scripts.append(script) or True, "")), mock.patch.object(recipe.white, "find", stars), \
                mock.patch.object(recipe.subprocess, "run", return_value=said) as run, mock.patch.object(recipe, "together") as together:
            self.assertEqual(recipe.add(self.tmp + "/w", "sum", [{"light": [light], "dark": [], "flat": []}] * 2, lambda p: "x.CR2", None)[2], [0])
        self.assertRegex(scripts[1], r"load \S+/one_00002\nplatesolve 16:30:00,\+36:15:00 -focal=987 .*\nsave \S+/solved\n")
        self.assertIn("-WB_RGGBLevelsDaylight", run.call_args[0][0])
        np.testing.assert_allclose(together.call_args[0][3], [[2.5, 1, 1.2], [2, 1, 1.6]])

    def test_frames_are_made_equally_bright_before_they_are_added_up(self):
        """Clouds, another exposure whose stars are full, a sky that is brighter where there is less light, a third exposure of which one frame is left, a camera that is weak in the red, and
        a filter before it in the second exposure, which takes still more red: Siril gets the same nebula in all, and the sum is the nebula at every point, in its own colours."""
        r, y, x = np.random.RandomState(1), *np.mgrid[:320, :480]
        truth = 0.02 * np.exp(-((x - 200) ** 2 + (y - 160) ** 2) / 4e3) + sum(0.3 * np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / 6) for cx, cy in r.randint(20, 300, (30, 2)))
        lights, seen, sets = [1, 0.7, 0.9, 2, 1.3, 1.6], [(0.5, 1, 0.8), (0.3, 1, 1.1), (0.5, 1, 0.8)], [{"light": [types.SimpleNamespace(exposure=e, iso=1600)] * n} for e, n in ((120, 3), (240, 2), (60, 1))]
        for n, light in enumerate(lights, 1):
            a = (np.minimum(truth * light + 0.03 / light, 0.25) + r.standard_normal((3, 320, 480)) * 3e-4 / light) * np.array(seen[(n > 3) + (n > 5)])[:, None, None]
            a[:, :, :16 * n] = 0  # what the frame does not reach
            fits.write(f"{self.tmp}/r_all_{n:05d}.fit", a, finished.head(480, 320))
        with open(self.tmp + "/r_all_.seq", "w") as f:
            f.write("".join(f"I {n} 1\n" for n in range(1, 7)) + "R1 3.5 3.6 0.8\n" * 6)
        given = []

        def siril(w, script, log=None):
            """Of Siril only this: a frame times the scale that the notes say, less the sky that they say."""
            with open(self.tmp + "/r_all_.seq") as f:
                notes = {(int(c), int(k)): list(map(float, x.split())) for c, k, x in re.findall(r"^M(\d)-(\d) (.*)", f.read(), re.M)}
            for first, last, out in re.findall(r"\nselect r_all_ (\d+) (\d+)\n.*\nstack .* -out=(\S+)", script):
                frames = []
                for k in range(int(first) - 1, int(last)):
                    a = fits.read(f"{self.tmp}/r_all_{k + 1:05d}.fit")[1]
                    by = [notes[1, int(first) - 1][9] / notes[c, k][9] for c in range(3)]
                    frames.append(np.where(a, np.stack([(a[c] - notes[c, k][8]) * by[c] for c in range(3)]) + 0.05, 0))
                given.extend(frames)
                fits.write(out + ".fit", np.where(np.min(frames, 0) > 0, np.mean(frames, 0), 0), finished.head(480, 320))
            return True, ""
        with mock.patch.object(recipe, "siril", siril):
            self.assertEqual(recipe.together(self.tmp, self.tmp + "/r_all_", sets, 1 / np.array(seen), self.tmp + "/sum.fit", self.tmp + "/log"), [s["light"] for s in sets])
        middle, clear = np.s_[1, 150:170, 190:210], np.s_[1, :40, 420:]
        heights = [a[middle].mean() - np.median(a[clear]) for a in given]
        for some in heights[:3], heights[3:]:  # each exposure for itself
            self.assertLess(max(some) / min(some), 1.02)
        a = fits.read(self.tmp + "/sum.fit")[1]
        faint = (truth > 0.004) & (truth < 0.03) & (x > 112)
        ratio = [(c[faint] - np.median(c[clear[1:]])) / truth[faint] for c in a]
        self.assertLess(ratio[1].std() / ratio[1].mean(), 0.05)
        for c in 0, 2:
            self.assertAlmostEqual(ratio[c].mean() / ratio[1].mean(), 1, delta=0.02)

    def test_the_sky_is_grey(self):
        """And the star over it stays as white as it was in the sum, and nothing is cut off."""
        a = np.array([0.02, 0.05, 0.03])[:, None, None] + np.random.RandomState(1).standard_normal((3, 90, 120)) * 1e-4
        a[:, 40:44, 60:64] += 0.45
        fits.write(self.tmp + "/sum.fit", a, finished.head(120, 90))

        def siril(w, script, log=None):
            os.link(self.tmp + "/sum.fit", w + "/linear.fit")
            return True, ""
        os.mkdir(self.tmp + "/w")
        with mock.patch.object(recipe, "siril", siril):
            recipe.linear(self.tmp + "/w", self.tmp + "/sum.fit", 0.07, None)
        b = fits.read(self.tmp + "/w/linear.fit")[1]
        for star, sky in zip(b[:, 42, 62], np.median(b, (1, 2))):
            self.assertAlmostEqual(star - sky, 0.45, delta=0.001)
            self.assertAlmostEqual(sky, 0.01, delta=1e-4)

    def test_two_frames_with_nothing_in_common(self):
        a, b = np.full((9, 9), np.nan), np.ones((9, 9))
        self.assertEqual(recipe.lights([a, b], [a > 0, b > 1], [1, 2]), [1, 2])

    def test_the_colours_grow_without_a_border(self):
        """From the sky up to the bright, every step is smaller than a level: nowhere may the colour make a leap."""
        x = np.linspace(0, 0.02, 3000, dtype="f4")
        a = 0.01 + np.array([1, 0.7, 0.4], "f4")[:, None, None] * np.concatenate([np.zeros(6000, "f4"), x]) * np.ones((4, 1), "f4")
        fits.write(self.tmp + "/ramp.fit", a, finished.head(9000, 4))
        image = np.asarray(recipe.develop(self.tmp + "/ramp.fit", 0.0084, 0.02, self.tmp + "/ramp.jpg")).astype(int)[0]
        colour = image[:, 0] - image[:, 2]
        self.assertEqual((colour[0], colour.max() > 30, np.abs(np.diff(colour)).max() <= 2), (0, True, True))
