"""What decides which files make a picture. No Siril, no GPU, no catalogue of stars: python3 -m unittest discover -s tests"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../service"))
import books
import decide

M13, M57 = [16.6949, 36.46, 2.05, 987.0], [18.893, 33.03, 2.05, 987.0]


def pic(sha, kind="light", taken="2020-08-08T23:20:00", exposure=120, iso=1600, warm=20, camera="Canon EOS 6D", **more):
    return decide.Pic(**{"sha": sha, "kind": kind, "taken": taken, "exposure": exposure, "iso": iso, "warm": warm, "camera": camera, "points": 100, "at": M13} | more)


def many(n, name, **more):
    return [pic(f"{name}{i}", **more) for i in range(n)]


class Night(unittest.TestCase):
    def test_after_midnight_is_still_the_same_night(self):
        self.assertEqual({pic("a", taken="2020-08-08T21:00:00").night, pic("b", taken="2020-08-09T04:00:00").night}, {"2020-08-08"})

    def test_the_folder_knows_it_better_than_the_camera(self):
        self.assertEqual(pic("a", dated="2024-09-02", taken="2024-04-18T23:00:00").night, "2024-09-02")

    def test_a_wrong_clock_still_tells_how_far_two_pictures_are_apart(self):
        light, april = pic("a", dated="2024-09-02", taken="2024-04-18T23:00:00"), {"taken": "2024-04-19T05:00:00"}
        self.assertEqual(decide.days(light, pic("b", dated="2024-09-03", taken="2024-04-19T23:00:00")), 1)
        self.assertEqual(decide.days(light, pic("b", **april)), 0)  # it lies in no folder, but the same camera took it
        self.assertEqual(decide.days(light, pic("b", dated="2024-04-18", **april)), 137)  # the clock was right on that night
        self.assertEqual(decide.days(light, pic("b", dated="2024-09-02", taken="2024-09-03T05:00:00")), 0)  # somebody set the clock in the meantime


class Groups(unittest.TestCase):
    def test_by_place(self):
        g = decide.groups(many(3, "a") + many(4, "b", at=M57) + many(1, "c", at=[16.70, 36.5, 2.05, 990.0]))
        self.assertEqual([len(x) for x in g], [4, 4])

    def test_by_telescope(self):
        self.assertEqual(len(decide.groups(many(3, "a") + many(3, "b", at=[*M13[:2], 1.17, 1734.0]))), 2)

    def test_around_zero_hours(self):
        self.assertAlmostEqual(decide.far([23.999, 0], [0.001, 0]), 0.03)

    def test_much_shorter_exposures_stay_out(self):
        s = decide.sets(many(5, "a", exposure=120) + many(5, "b", exposure=15) + many(2, "c", exposure=60), [])
        self.assertEqual([(x["exposure"], len(x["light"])) for x in s], [(120, 5)])

    def test_name(self):
        catalog = [[["Hercules Cluster", "M 13"], "GlC", 16.6949, 36.4613, 5.8, 16.5], [["Eta Her"], "*", 16.71, 38.9, 3.5, None]]
        self.assertEqual(decide.called(many(3, "a"), catalog), ("look", "M 13"))
        self.assertEqual(decide.called(many(3, "a", object=("folder", "M13 Ercole")), catalog), ("folder", "M13 Ercole"))
        self.assertEqual(decide.called(many(3, "a", object=("folder", "M13 Ercole")) + many(1, "b", object=("book", "M 13")), catalog), ("book", "M 13"))


class Darks(unittest.TestCase):
    def of(self, *store):
        return [p.sha[0] for p in decide.darks_for(many(3, "l", warm=20), sum(store, []))]

    def test_the_nearest_temperature_wins_not_the_nearest_night(self):
        self.assertEqual(self.of(many(3, "a", kind="dark", warm=30), many(3, "b", kind="dark", warm=21, taken="2019-01-01T22:00:00")), list("bbb"))

    def test_same_temperature_then_the_nearest_night(self):
        self.assertEqual(self.of(many(3, "a", kind="dark", taken="2019-01-01T22:00:00"), many(3, "b", kind="dark", taken="2020-08-01T22:00:00")), list("bbb"))

    def test_the_nearest_night_by_the_folders(self):
        light = many(3, "l", dated="2024-09-02", taken="2024-04-18T23:00:00")
        store = many(3, "a", kind="dark", dated="2024-04-18", taken="2024-04-18T23:00:00") + many(3, "b", kind="dark", dated="2024-09-03", taken="2024-09-03T23:00:00")
        self.assertEqual([p.sha[0] for p in decide.darks_for(light, store)], list("bbb"))

    def test_only_the_same_exposure_iso_and_camera(self):
        for other in ({"exposure": 60}, {"iso": 800}, {"camera": "Canon EOS 7D"}, {"warm": None}):
            self.assertEqual(self.of(many(5, "a", kind="dark", **other)), [], other)
        self.assertEqual(self.of(many(3, "a", kind="dark", exposure=120.2)), list("aaa"))

    def test_two_are_not_enough(self):
        self.assertEqual(self.of(many(2, "a", kind="dark")), [])


class Flats(unittest.TestCase):
    def test_only_of_the_same_night(self):
        self.assertEqual(decide.flats_for(pic("l"), many(9, "a", kind="flat", taken="2020-08-10T06:00:00")), [])
        self.assertEqual(len(decide.flats_for(pic("l"), many(9, "a", kind="flat", taken="2020-08-09T06:00:00", iso=100))), 9)

    def test_the_same_night_by_the_folders(self):
        light = pic("l", dated="2024-09-02", taken="2024-04-18T23:00:00")
        for dated, n in (("2024-09-02", 9), ("2024-04-18", 0), (None, 9)):
            self.assertEqual(len(decide.flats_for(light, many(9, "a", kind="flat", dated=dated, taken="2024-04-19T06:00:00"))), n)

    def test_one_iso_and_at_least_eight(self):
        self.assertEqual({p.iso for p in decide.flats_for(pic("l"), many(8, "a", kind="flat", iso=100) + many(9, "b", kind="flat", iso=800))}, {800})
        self.assertEqual(decide.flats_for(pic("l"), many(7, "a", kind="flat")), [])


class Digest(unittest.TestCase):
    def test_goes_by_content_and_recipe(self):
        store = many(3, "d", kind="dark")
        d = lambda lights, store, denoise=True: decide.digest(decide.parts(decide.sets(lights, store)), denoise)
        self.assertEqual(d(many(3, "l"), store), d(many(3, "l")[::-1], store[::-1]))
        self.assertEqual(len({d(many(3, "l"), store), d(many(4, "l"), store), d(many(3, "l"), []), d(many(3, "l"), store, False)}), 4)
        before = d(many(3, "l"), store)
        decide.RECIPE += 1
        try:
            self.assertNotEqual(d(many(3, "l"), store), before)
        finally:
            decide.RECIPE -= 1


class Archive(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root, state = tmp.name + "/archive", tmp.name + "/state"
        os.makedirs(self.root)
        os.makedirs(state)
        self.db = books.books(state)
        self.addCleanup(self.db.close)

    def put(self, path, data=b"x"):
        os.makedirs(os.path.dirname(f"{self.root}/{path}"), exist_ok=True)
        with open(f"{self.root}/{path}", "wb") as f:
            f.write(data)

    def pics(self):
        """As if every new content had been looked at."""
        found = books.scan(self.db, self.root)
        self.db.execute("INSERT OR IGNORE INTO files (sha, taken, exposure) SELECT DISTINCT sha, '2020-08-08T23:00:00', 120 FROM paths")
        return decide.pics(self.db), found

    def test_the_same_file_under_two_names_is_one_picture(self):
        self.put("M 13/2020-08-08/light/a.CR2")
        self.put("copy of a.cr2")
        self.assertEqual([(len(p.paths), p.kind, p.object) for p in self.pics()[0]], [(2, "light", ("folder", "M 13"))])

    def test_a_file_that_moves_is_the_same_and_gets_what_the_new_folder_says(self):
        self.put("M 13/2020-08-08/light/a.CR2")
        before = self.pics()[0][0].sha
        os.makedirs(self.root + "/Vega/2020-08-08 garden/dark")
        os.rename(self.root + "/M 13/2020-08-08/light/a.CR2", self.root + "/Vega/2020-08-08 garden/dark/b.CR2")
        after, = self.pics()[0]
        self.assertEqual((after.sha, after.kind, after.object), (before, "dark", ("folder", "Vega")))

    def test_folders_that_contradict_say_nothing_and_the_look_decides(self):
        self.put("light/a.CR2")
        self.put("dark/a.CR2")
        p, = self.pics()[0]
        self.assertEqual(p.kind, "unsure")
        books.tell(self.db, p.sha, "kind", "look", "dark")
        self.assertEqual(self.pics()[0][0].kind, "dark")
        books.tell(self.db, p.sha, "kind", "book", "flat")
        self.assertEqual(self.pics()[0][0].kind, "flat")

    def test_the_night_of_the_folder(self):
        self.put("M 31/2024-09-02 garden/light/a.CR2", b"a")
        self.put("M 31/2024-02-31/light/b.CR2", b"b")  # no such day
        self.put("c.CR2", b"c")
        self.put("M 31/2024-09-02/light/d.CR2", b"d")
        self.put("M 31/2024-09-03/light/d.CR2", b"d")  # one of them is wrong
        self.assertEqual({os.path.basename(p.paths[0])[0]: p.night for p in self.pics()[0]}, {"a": "2024-09-02", "b": "2020-08-08", "c": "2020-08-08", "d": "2020-08-08"})

    def test_a_file_that_was_still_being_copied_is_another_one_when_it_is_finished(self):
        self.put("a.CR2", b"half")
        half = self.pics()[0][0].sha
        self.put("a.CR2", b"half and the rest")
        whole, = self.pics()[0]
        self.assertNotEqual(whole.sha, half)

    def test_written_while_it_is_read(self):
        self.put("a.CR2", b"half")
        real = books.hashlib.file_digest

        def meanwhile(f, name):
            digest = real(f, name)
            self.put("a.CR2", b"half and more")
            return digest
        books.hashlib.file_digest = meanwhile
        try:
            self.assertEqual(self.pics(), ([], (1, 0)))
        finally:
            books.hashlib.file_digest = real
        self.assertEqual(len(self.pics()[0]), 1)

    def test_what_is_known_is_not_read_again(self):
        self.put("a.CR2")
        self.pics()
        real, books.content = books.content, None  # a call would fail
        try:
            self.assertEqual(len(self.pics()[0]), 1)
        finally:
            books.content = real

    def test_what_is_not_a_raw_file_is_counted_and_ours_is_not_seen(self):
        for path in ("a.CR2", "b.nef", ".hidden.CR2", "@eaDir/a.CR2/x.CR2", "M 13/2020-08-08/processed/old.CR2"):
            self.put(path)
        pics, found = self.pics()
        self.assertEqual((len(pics), found), (1, (0, 1)))

    def test_an_archive_that_cannot_be_read_is_not_an_empty_one(self):
        with self.assertRaises(FileNotFoundError):
            books.scan(self.db, self.root + "/not there")


if __name__ == "__main__":
    unittest.main()
