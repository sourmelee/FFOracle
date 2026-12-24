"""Final Fantasy IV with the Interlude on the PSP disc; The After Years of the disc is tested with the phone editions."""
import os
import unittest

from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.gui_core import editions

DISC = os.environ.get("FF4_PSP_DISC", "")


class WithoutFiles(unittest.TestCase):
    def test_one_disc_two_entries(self):
        data = FFData()
        data.titles["ff4-psp"] = object()
        both = [e for e in editions.EDITIONS if e.loaded(data)]
        self.assertEqual([e.key for e in both], ["ff4-psp", "ff4ay-psp"])
        self.assertNotIn("tables", editions.BY_KEY["ff4-psp"].capabilities)        # they lie in the locked program
        self.assertEqual(sources.EDITION_OF[sources.BY_KEY["title", "ff4-psp"]], "ff4-psp")

    def test_a_game_that_is_not_loaded(self):
        from ffd.titles.ff4psp.data import game_of
        self.assertIsNone(game_of(FFData()))


@unittest.skipUnless(DISC, "set FF4_PSP_DISC to your disc of Final Fantasy IV: The Complete Collection (.chd)")
class DiscTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ffd.titles.ff4psp.data import game_of
        cls.data = FFData()
        cls.field = sources.add(cls.data, DISC)
        cls.game = game_of(cls.data)

    def test_recognised(self):
        self.assertEqual((self.field.key, sources.EDITION_OF[self.field]), ("ff4-psp", "ff4-psp"))
        self.assertTrue(all(editions.BY_KEY[k].loaded(self.data) for k in ("ff4-psp", "ff4ay-psp")))

    def test_maps_have_the_names_and_art_of_the_disc(self):
        game = self.game
        self.assertEqual((len(game.map_numbers), game.place(12), game.place(0)), (424, "Baron Castle, 1F", "Overworld"))
        image, square = game.map_image(12)
        self.assertEqual((image.size, square), ((224, 480), 32))
        self.assertGreater(len(image.getcolors(100000)), 50)
        self.assertEqual(game.objects(12)["people"], [])
        self.assertIn("locked", game.notes(12)[-1])

    def test_scripts_read_in_words(self):
        from ffd.titles.ff4psp.scripts import PspEventService
        service = PspEventService(self.game)
        events = [e for group, _p, n in service.maps() for e in service.events(group, n)["events"]]
        self.assertEqual(len(events), 1422)
        lines = [text for e in events for _op, text, _links in e["scripts"]]
        self.assertGreater(sum('"' in t for t in lines), 3000)                      # lines with their words
        self.assertGreater(sum("new on the PSP" in t for t in lines), 100)
        self.assertEqual(service.place_of(40), (0, 1, 8))
        index = service.usage_index()
        self.assertTrue(all(len(self.game.disc.texts.raw("en")) > n for kind, n in index if kind == "dialogue"))

    def test_texts_in_three_languages(self):
        texts = self.game.texts()
        shown = texts["Shown by the scripts of Final Fantasy IV and the Interlude"]()
        self.assertGreater(len(shown), 3000)
        self.assertTrue(all(len(r) == 3 for r in shown))
        self.assertEqual(texts["Names: places"]()[12][0], "Baron Castle  1F")
        self.assertEqual(len(texts["Every text of the disc, both games"]()), 25651)

    def test_pictures_and_recordings(self):
        for kind, least in (("characters", 300), ("monsters", 618), ("backgrounds", 62), ("tilesets", 72)):
            found = list(self.game.pictures(kind))
            self.assertGreaterEqual(len(found), least, kind)
            self.assertEqual(len({p.key for p in found}), len(found), kind)
            self.assertEqual(found[len(found) // 2].make().mode, "RGBA")
        names = {p.key: p.name for p in self.game.pictures("monsters")}
        self.assertEqual((names["monster000_0"], names["monster150_0"]), ("Goblin", "Searcher"))
        songs = self.game.songs
        self.assertEqual((len(songs), songs[0]["title"], songs[0]["make"]()[:4]), (153, "Ai", b"RIFF"))

    def test_export(self):
        import tempfile
        from pathlib import Path
        from ffd.titles.ff4psp.export import PARTS, export
        with tempfile.TemporaryDirectory() as folder:
            count = export(self.game, Path(folder), [k for k in PARTS if k in ("text", "scripts")], lambda *_a: None)
            self.assertEqual(count, len([p for p in Path(folder).rglob("*") if p.is_file()]))
            self.assertGreater(count, 40)


if __name__ == "__main__":
    unittest.main()
