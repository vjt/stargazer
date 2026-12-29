import os
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../service"))
import recipe

ONE = types.SimpleNamespace(camera="Canon EOS 6D")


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
            with self.subTest(words), mock.patch.object(recipe, "siril", return_value=(False, words)) as siril, self.assertRaises(recipe.Failed):
                recipe.add(f"{self.tmp}/{tries}", "sum", [{"light": [ONE] * 3, "dark": [], "flat": []}], lambda p: "x", None)
            self.assertEqual(siril.call_count, tries)
