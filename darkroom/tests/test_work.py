"""The worker with a Siril that only pretends: what is made, what is made again, and what is left alone."""
import contextlib
import glob
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../service"))
import main
import recipe
import work
from PIL import Image

LIGHT = {"camera": "Canon EOS 6D", "exposure": 120, "iso": 1600, "lens": 0, "warm": 20, "points": 100, "taken": "2020-08-08T23:00:00", "damaged": None}


class Work(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        for name in ("ARCHIVE", "STATE", "WORK"):
            os.makedirs(f"{self.tmp}/{name}")
        self.added, self.search, self.places, self.made, self.stretched, self.bad = [], [], True, 0, [], 0  # bad: how many frames of each exposure the sum leaves out
        self.addCleanup(lambda: vars(work.own).pop("db").close())
        stars = self.tmp + "/stars"
        open(stars, "w").close()
        for target, name, new in (
                (work, "ARCHIVE", self.tmp + "/ARCHIVE"), (work, "DELIVER", self.tmp + "/ARCHIVE"), (work, "STATE", self.tmp + "/STATE"), (work, "WORK", self.tmp + "/WORK"),
                (work, "look", self.look), (recipe, "STARS", stars), (recipe, "solve", self.solve), (recipe, "add", self.add), (recipe, "linear", self.linear),
                (recipe, "stretch", lambda path: (0.01, 0.02)), (recipe, "before", self.before), (recipe, "develop", self.develop)):
            p = mock.patch.object(target, name, new)
            p.start()
            self.addCleanup(p.stop)

    # The content of a file says what it is: "dark 1", "light 2".
    def look(self, path):
        with open(path) as f:
            kind = f.read().split()[0]
        return (LIGHT | {"damaged": "half"}, None) if kind == "half" else (LIGHT, kind)

    def solve(self, where, path, *a):
        self.search.append(path)
        return [16.6949, 36.46, 2.05, 987.0] if self.places else None

    def add(self, w, out, sets, file, log):
        self.added.append({role: sum(len(s[role]) for s in sets) for role in ("light", "dark", "flat")})
        open(out + ".fit", "w").close()
        return [s["light"][self.bad:] for s in sets], [0]

    def linear(self, w, total, *a):
        open(w + "/linear.fit", "w").close()
        return []

    def before(self, w, raw, like, out, log):
        shutil.copy(like, out)

    def develop(self, source, low, mid, out):
        os.stat(source)
        self.made += 1
        self.stretched.append((low, mid))
        image = Image.new("RGB", (30, 20), (100 * self.made % 256, 0, 0))
        image.save(out)
        return image

    def put(self, folder, kind, *numbers):
        os.makedirs(f"{self.tmp}/ARCHIVE/{folder}", exist_ok=True)
        for n in numbers:
            with open(f"{self.tmp}/ARCHIVE/{folder}/{kind}{n}.CR2", "w") as f:
                f.write(f"{kind} {n}")

    def press(self):
        """One round: the worker, somebody who denoises, the finisher. What was added up in it."""
        self.added.clear()
        self.stretched.clear()
        work.run()
        self.denoise()
        work.finish_all()
        return list(self.added)

    def denoise(self):
        for f in glob.glob(self.tmp + "/WORK/*/linear.fit"):
            shutil.copy(f, os.path.dirname(f) + "/clean.fit")

    def order(self, what, value=None, picture=1):
        pressed = work.books.desk(work.db(), "pressed")
        done = work.books.order(work.db(), picture, what, value)
        return done, work.books.desk(work.db(), "pressed") != pressed

    def rows(self):
        return [(r["object"], r["state"]) for r in work.db().execute("SELECT * FROM pictures ORDER BY id")]

    def test_once_and_only_once(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        self.assertEqual(self.press(), [{"light": 3, "dark": 0, "flat": 0}])
        self.assertEqual(self.press(), [])
        self.assertEqual(self.rows(), [("M 13", "done")])
        self.assertTrue(os.path.exists(self.tmp + "/ARCHIVE/M 13/2020-08-08/processed/M 13 2020-08-08.jpg"))

    def test_pressed_too_early(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        self.put("M 13/2020-08-08/light", "half", 4)
        self.press()
        self.assertEqual(json.loads(work.db().execute("SELECT aside FROM nights").fetchone()[0]), {"damaged": 1})
        os.remove(self.tmp + "/ARCHIVE/M 13/2020-08-08/light/half4.CR2")
        self.put("M 13/2020-08-08/light", "light", 4)
        self.assertEqual(self.press(), [{"light": 4, "dark": 0, "flat": 0}])
        self.assertEqual(self.rows(), [("M 13", "done")])  # the same picture again, not a second one

    def test_new_darks_make_it_out_of_date_and_a_move_does_not(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        self.press()
        self.put("store", "dark", 1, 2, 3)
        self.assertEqual(self.press(), [{"light": 3, "dark": 3, "flat": 0}])
        os.rename(self.tmp + "/ARCHIVE/store", self.tmp + "/ARCHIVE/dark")
        os.rename(self.tmp + "/ARCHIVE/M 13", self.tmp + "/ARCHIVE/Hercules")
        self.assertEqual(self.press(), [])
        self.assertEqual(self.rows(), [("Hercules", "done")])

    def test_nobody_denoises_what_is_out_of_date(self):
        self.put("light", "light", 1, 2, 3)
        work.run()
        old = os.listdir(self.tmp + "/WORK")
        self.put("light", "light", 4)
        work.run()
        new = os.listdir(self.tmp + "/WORK")
        self.assertEqual((len(old), len(new), old == new), (1, 1, False))
        shutil.rmtree(self.tmp + "/ARCHIVE/light")
        work.run()
        self.assertEqual((os.listdir(self.tmp + "/WORK"), self.rows()[0][1]), ([], "gone"))

    def test_gone_while_it_is_finished(self):
        self.put("light", "light", 1, 2, 3)

        def develop(*a):
            shutil.rmtree(self.tmp + "/ARCHIVE/light", ignore_errors=True)
            work.run()
            return self.develop(*a)
        with mock.patch.object(recipe, "develop", develop), contextlib.redirect_stderr(None):
            self.press()
        self.assertEqual(work.db().execute("SELECT state FROM pictures").fetchone()[0], "gone")

    def test_another_recipe(self):
        self.put("light", "light", 1, 2, 3)
        self.press()
        with mock.patch.object(work.decide, "RECIPE", work.decide.RECIPE + 1):
            self.assertEqual(len(self.press()), 1)

    def test_files_that_go_and_come_back(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        self.press()
        os.rename(self.tmp + "/ARCHIVE/M 13", self.tmp + "/away")
        self.assertEqual((self.press(), self.rows()), ([], [("M 13", "gone")]))
        os.rename(self.tmp + "/away", self.tmp + "/ARCHIVE/M 13")
        self.assertEqual((self.press(), self.rows()), ([], [("M 13", "done")]))

    def test_waits_while_somebody_needs_the_machine(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        busy, slept = self.tmp + "/busy.game", []
        open(busy, "w").close()

        def sleep(seconds):
            slept.append((list(self.added), list(self.search)))
            if len(slept) == 3:
                os.remove(busy)
        with mock.patch.dict(os.environ, HOLD=self.tmp + "/busy.*"), mock.patch.object(recipe.time, "sleep", sleep):
            self.assertEqual(self.press(), [{"light": 3, "dark": 0, "flat": 0}])
        self.assertEqual(slept, [([], [])] * 3)
        with mock.patch.dict(os.environ, HOLD=self.tmp + "/not here/busy.*"), self.assertRaises(OSError):
            recipe.held()

    def test_off_in_the_middle(self):
        self.put("light", "light", 1, 2, 3)
        with mock.patch.object(recipe, "add", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            work.run()
        self.assertEqual(self.rows()[0][1], "adding")
        self.assertEqual((len(self.press()), self.rows()[0][1]), (1, "done"))

    def test_a_failure_says_why_and_is_tried_again(self):
        self.put("light", "light", 1, 2, 3)
        with mock.patch.object(recipe, "add", side_effect=recipe.Failed("no stars")):
            self.press()
        self.assertEqual(tuple(work.db().execute("SELECT state, why FROM pictures").fetchone()), ("failed", '"no stars"'))
        self.assertEqual((len(self.press()), self.rows()[0][1]), (1, "done"))

    def test_the_light_of_a_frame_that_is_left_out_does_not_count(self):
        self.put("light", "light", 1, 2, 3)
        self.bad = 1
        self.press()
        told = json.loads(work.db().execute("SELECT told FROM pictures").fetchone()[0])
        self.assertEqual((told["used"], told["seconds"], told["sets"][0]["light"], told["sets"][0]["used"]), (2, 2 * LIGHT["exposure"], 3, 2))

    def test_a_file_that_changes_during_the_sum(self):
        self.put("light", "light", 1, 2, 3)
        good = self.add

        def add(*a):
            self.put("light", "light", 3)
            return good(*a)
        with mock.patch.object(recipe, "add", add):
            self.press()
        self.assertEqual(tuple(work.db().execute("SELECT state, why FROM pictures").fetchone()), ("failed", '"changed"'))

    def test_a_place_that_was_not_found_is_asked_again_only_with_other_files(self):
        self.put("light", "light", 1, 2, 3)
        self.places = False
        self.press()
        asked = len(self.search)
        self.press()
        self.assertEqual(len(self.search), asked)
        self.places = True
        self.put("light", "light", 4)
        self.assertEqual(self.press(), [{"light": 4, "dark": 0, "flat": 0}])

    def test_the_owner_s_own_picture_is_left_alone(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        self.press()
        ours = self.tmp + "/ARCHIVE/M 13/2020-08-08/processed/M 13 2020-08-08.jpg"
        self.put("M 13/2020-08-08/light", "light", 4)
        with open(ours, "rb") as f:
            old = f.read()
        self.press()
        with open(ours, "rb") as f:
            self.assertNotEqual(f.read(), old)  # ours is replaced
        with open(ours, "wb") as f:
            f.write(b"his")
        self.put("M 13/2020-08-08/light", "light", 5)
        self.press()
        with open(ours, "rb") as f:
            self.assertEqual(f.read(), b"his")
        os.remove(ours)
        self.put("M 13/2020-08-08/light", "light", 6)
        self.press()
        self.assertFalse(os.path.exists(ours))  # he threw it away

    M13 = "ARCHIVE/M 13/2020-08-08/processed/M 13 2020-08-08.jpg"

    def lies(self, path=M13):
        """What lies there, compared with what Darkroom has."""
        if not os.path.exists(f"{self.tmp}/{path}"):
            return None
        with open(f"{self.tmp}/{path}", "rb") as f, open(self.tmp + "/STATE/pictures/1/picture.jpg", "rb") as g:
            return f.read() == g.read()

    def test_again(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        self.press()
        self.assertEqual(self.order("again"), (True, True))
        self.assertEqual(self.order("again"), (False, False))  # it waits already
        self.assertEqual((len(self.press()), self.rows(), self.lies()), (1, [("M 13", "done")], True))
        self.assertEqual(self.press(), [])

    def test_his_stretch(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        self.press()
        self.assertEqual(self.stretched, [(0.01, 0.02)] * 2)  # the picture, and the raw frame to compare
        self.order("stretch", [0.005, 0.03])
        self.assertEqual((self.press(), self.stretched, self.lies()), ([], [(0.005, 0.03)] * 2, True))
        self.assertEqual((self.press(), self.stretched), ([], []))
        self.put("M 13/2020-08-08/light", "light", 4)
        self.assertEqual((len(self.press()), self.stretched), (1, [(0.005, 0.03)] * 2))
        self.order("measured")
        self.assertEqual((self.press(), self.stretched), ([], [(0.01, 0.02)] * 2))

    def test_his_stretch_while_it_is_stretched(self):
        self.put("light", "light", 1, 2, 3)

        def develop(*a):
            self.order("stretch", [0.005, 0.03])
            return self.develop(*a)
        with mock.patch.object(recipe, "develop", develop):
            self.press()
        work.finish_all()
        self.assertEqual(self.stretched, [(0.01, 0.02)] * 2 + [(0.005, 0.03)] * 2)

    def test_thrown_away_and_back(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        self.press()
        self.assertEqual(self.order("throw"), (True, False))
        work.finish_all()
        self.assertIsNone(self.lies())
        self.put("store", "dark", 1, 2, 3)
        self.assertEqual((self.press(), self.rows()), ([], [("M 13", "thrown")]))
        self.assertEqual((self.order("again"), self.order("throw")), ((False, False),) * 2)
        self.assertEqual(self.order("back"), (True, True))
        work.finish_all()
        self.assertEqual((self.lies(), self.rows()), (True, [("M 13", "done")]))  # at once, from what was kept
        self.assertNotIn("out", json.loads(work.db().execute("SELECT told FROM pictures").fetchone()[0]))
        self.assertEqual((self.press(), self.lies()), ([{"light": 3, "dark": 3, "flat": 0}], True))

    def test_thrown_away_after_the_folder_moved(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        self.press()
        os.rename(self.tmp + "/ARCHIVE/M 13", self.tmp + "/ARCHIVE/Hercules")
        work.run()
        self.assertTrue(self.lies(self.M13.replace("M 13/", "Hercules/")))
        self.order("throw")
        work.finish_all()
        self.assertEqual(os.listdir(self.tmp + "/ARCHIVE/Hercules/2020-08-08/processed"), [])

    def test_another_name_leaves_no_second_picture(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        self.press()
        os.rename(self.tmp + "/ARCHIVE/M 13", self.tmp + "/ARCHIVE/Hercules")
        self.assertEqual(self.press(), [])
        self.assertEqual(os.listdir(self.tmp + "/ARCHIVE/Hercules/2020-08-08/processed"), ["Hercules 2020-08-08.jpg"])

    def test_the_folder_has_another_date_than_the_camera(self):
        """The clock of the camera says 2020-08-08."""
        self.put("M 31/2024-09-02/light", "light", 1, 2, 3)
        self.put("M 31/2024-09-02/flat", "flat", *range(8))
        self.assertEqual(self.press(), [{"light": 3, "dark": 0, "flat": 8}])
        self.assertTrue(self.lies("ARCHIVE/M 31/2024-09-02/processed/M 31 2024-09-02.jpg"))
        self.assertEqual([tuple(r) for r in work.db().execute("SELECT night, (SELECT group_concat(night) FROM nights) FROM pictures")], [("2024-09-02", "2024-09-02")])

    def test_a_picture_that_gets_another_night_is_still_the_same(self):
        """So it was in books in which the night came from the camera, and so it is when somebody corrects the date of a folder."""
        self.put("light", "light", 1, 2, 3)
        self.press()
        self.order("stretch", [0.005, 0.03])
        self.order("publish")
        self.put("M 13/2020-08-08/light", "light", 4, 5, 6)  # another picture of the night that it leaves
        os.makedirs(self.tmp + "/ARCHIVE/M 31/2024-09-02")
        os.rename(self.tmp + "/ARCHIVE/light", self.tmp + "/ARCHIVE/M 31/2024-09-02/light")
        self.assertEqual(len(self.press()), 1)
        self.assertEqual([(r["id"], r["object"], r["night"], r["state"]) for r in work.db().execute("SELECT * FROM pictures ORDER BY id")], [(1, "M 31", "2024-09-02", "done"), (2, "M 13", "2020-08-08", "done")])
        self.assertEqual([(p["id"], p["night"]) for p in main.published(work.db())], [(1, "2024-09-02")])
        self.assertIn((0.005, 0.03), self.stretched)
        self.assertTrue(self.lies("ARCHIVE/M 31/2024-09-02/processed/M 31 2024-09-02.jpg"))

    def test_thrown_away_but_the_owner_had_changed_it(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        self.press()
        with open(f"{self.tmp}/{self.M13}", "wb") as f:
            f.write(b"his")
        self.order("throw")
        work.finish_all()
        with open(f"{self.tmp}/{self.M13}", "rb") as f:
            self.assertEqual(f.read(), b"his")

    def test_thrown_away_in_the_middle(self):
        def thrown(what):
            def meanwhile(*a):
                self.order("throw")
                return getattr(self, what)(*a)
            return meanwhile
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        for step in ("solve", "add", "develop"):
            with self.subTest(step), mock.patch.object(recipe, step, thrown(step)):
                self.press()
                work.finish_all()
                self.assertEqual((self.rows(), self.lies(), os.listdir(self.tmp + "/WORK")), ([("M 13", "thrown")] if step != "solve" else [("M 13", "done")], None if step != "solve" else True, []))
                self.order("again")
                self.order("back")
        self.assertEqual((len(self.press()), self.rows(), self.lies()), (1, [("M 13", "done")], True))

    def test_off_while_it_is_finished(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        for target, name in ((work, "deliver"), (work, "put"), (work.books, "state")):
            with self.subTest(name):
                work.run()
                self.denoise()
                with mock.patch.object(target, name, side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                    work.finish_all()
                work.finish_all()
                self.assertEqual((self.rows(), self.lies()), ([("M 13", "done")], True))
                self.order("again")

    def test_off_while_it_is_thrown_away(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        self.press()
        self.order("throw")
        with mock.patch.object(work.os, "remove", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            work.finish_all()
        work.finish_all()
        self.assertIsNone(self.lies())
        self.order("back")
        work.finish_all()
        self.assertTrue(self.lies())

    def test_the_books_of_step_one(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        self.press()
        for f in ("clean.fit", "before.fit"):
            os.remove(f"{self.tmp}/STATE/pictures/1/{f}")
        work.db().execute("UPDATE pictures SET told = json_remove(told, '$.stretch')")
        self.stretched.clear()
        work.finish_all()
        self.assertEqual((self.stretched, self.rows()), ([], [("M 13", "done")]))
        self.assertEqual((len(self.press()), self.rows()), (1, [("M 13", "done")]))

    def test_without_a_raw_frame_to_compare(self):
        self.put("light", "light", 1, 2, 3)
        with mock.patch.object(recipe, "before", side_effect=recipe.Failed("no stars")):
            self.press()
        self.assertEqual((self.rows()[0][1], self.stretched), ("done", [(0.01, 0.02)]))

    def test_published(self):
        self.put("M 13/2020-08-08/light", "light", 1, 2, 3)
        work.run()
        self.assertEqual(self.order("publish"), (False, False))  # there is nothing to see yet
        self.press()
        self.assertEqual((self.order("publish"), [(p["object"], p["night"], p["picture"], p["data"]["used"]) for p in main.published(work.db())]),
                         ((True, False), [("M 13", "2020-08-08", "/pictures/1/picture.jpg", 3)]))
        self.order("throw")
        self.assertEqual(main.published(work.db()), [])
        self.order("back")
        self.assertEqual(len(main.published(work.db())), 1)
        self.order("unpublish")
        self.assertEqual(main.published(work.db()), [])


if __name__ == "__main__":
    unittest.main()
