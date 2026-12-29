"""Final Fantasy II, 20th Anniversary Edition (PSP), and the old Android version. The synthetic tests need no game file. The retail tests read your own
files: set ``FF2_PSP_DISC`` (.chd, Europe), ``FF2_ANDROID_APP`` (.apk, version 6.2) and ``FF2_ANDROID_CACHE`` (its .obb, or the .zip that holds it);
``DAWN_ROM`` (.gba, USA) for the comparison with *Dawn of Souls*."""
import os
import unittest

from ffd import titles
from ffd.comparison import editions as E
from ffd.files_io import sources
from ffd.titles.dawn import once
from ffd.titles.ff2psp import data, export, scripts, tables
from ffd.titles.ffsentinel import load_json, tool
from test_ff1_ff2_wsc import Retail, load

PSP, APP, CACHE, DAWN = (os.environ.get(name) for name in ("FF2_PSP_DISC", "FF2_ANDROID_APP", "FF2_ANDROID_CACHE", "DAWN_ROM"))


class SchemaTests(unittest.TestCase):
    def test_what_each_card_asks_for(self):
        fields = {card.edition: [(f.key, f.optional) for f in card.fields] for card in sources.CARDS}
        self.assertEqual(fields["ff2-psp"], [("ff2-psp", False), ("ff2-android", True)])
        self.assertEqual(fields["ff2-android"], [("ff2-android", False), ("ff2-android-data", False), ("ff2-psp", True)])

    def test_the_browser_joins_tables_that_exist(self):
        schema = load_json("data/ff2_psp.json")["tables"]
        for key, joined in tables.Ff2PspTables.SOURCE.items():
            for table in joined:
                self.assertIn(table if isinstance(table, str) else table[0], schema, key)
        self.assertEqual({key for key, _field in tables.Ff2PspTables.MEANING} - set(tables.Ff2PspTables.TABLES), set())
        self.assertFalse(tables.Ff2PspTables().available())
        self.assertTrue(tables.Ff2PspTables().meaning("words", "points"))
        self.assertNotIn("80CD874", tables.Ff2PspTables().meaning("encounters", "formations"))

    def test_numbers_beside_dawn_of_souls(self):
        reader = tool("ff2_psp")
        for kind, last in (("things", 195), ("spells", 79), ("uses", 143), ("scripts", 816)):
            for n in range(last + 1):
                there = reader.here(kind, n)
                self.assertTrue(there is None and kind in ("uses", "scripts") or reader.there(kind, there) == n, (kind, n))
        self.assertEqual([reader.there("things", n) for n in (171, 172, 173, 192, 193, 194, 197, 198)], [171, None, 172, 191, None, 192, 195, None])

    def test_a_thing_is_told_once(self):
        self.assertEqual(once("Cures poison.\n\nCures\npoison."), "Cures poison.")
        self.assertEqual(once("Stops time.\n\nA horn with a tune.\n\nA horn with\na tune."), "Stops time. A horn with a tune.")
        self.assertEqual(once("One and one and one makes three."), "One and one and one makes three.")


class PageTests(unittest.TestCase):
    def test_pages_without_files(self):
        import gc
        import tkinter as tk
        from unittest import mock

        from ffd.gui_core import app as module
        from ffd.gui_core import editions, registry
        with mock.patch.object(module, "load_config", dict), mock.patch.object(module, "save_config", lambda _c: None), \
                mock.patch.object(module, "get_last_project", lambda: None):
            self.addCleanup(gc.collect)  # runs last: Tk freed later, on another test's worker thread, aborts Python
            try:
                app = module.FFDApp()
            except tk.TclError as exc:
                self.skipTest(str(exc))
            errors = []
            app.report_callback_exception = lambda *e: errors.append(e[1])
            try:
                app.withdraw()
                for key in data.KEYS:
                    edition = editions.BY_KEY[key]
                    app.choose_edition(edition)
                    for view in registry.VIEWS:
                        for page in view.other.get(edition.family, ()):
                            self.assertIsInstance(app.open_view(page.cls), page.cls, page.target)
                            app.update()
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


class Line(Retail):
    """What holds for both. ``FILES``: the edition's own first, then what else is loaded."""
    data, export, events, ai = data, export, scripts.Ff2PspEventService, scripts.Ff2PspAiService
    MEMBERS = "party"
    MAPS, LOOK_AT = (459, 322), (0, 1, 5, 100, 393, 440, 453, 458)
    ROWS = {"monsters": 177, "formations": 205, "encounters": 174, "items": 207, "weapons": 76, "armour": 42, "spells": 82, "uses": 145, "acts": 68, "rewards": 70, "party": 11, "shops": 46, "chests": 412, "map_headers": 459, "words": 45}
    PICTURES = {"characters": 217, "monsters": 177, "tilesets": 777, "backgrounds": 58, "effects": 76}

    @classmethod
    def setUpClass(cls):
        cls.game = data.game_of(load(*cls.FILES), cls.KEY)

    def test_the_cartridge_is_known(self):
        title = titles.open_title(self.FILES[0])
        self.assertEqual((title.key, title.version, self.game.version), (self.KEY, self.REGION, self.VERSION))

    def test_pictures_text_and_sound(self):
        for kind, count in self.PICTURES.items():
            found = list(self.game.pictures(kind))
            self.assertEqual((len(found), len({p.key for p in found})), (count, count), kind)
            for p in found[::23]:
                self.assertTrue(p.make().getbbox(), p.key)
        keys = {kind: {p.key for p in self.game.pictures(kind)} for kind in ("monsters", "characters", "effects")}
        for table in ("monsters", "party", "weapons"):
            named = [self.game.picture_of(table, row) for row in self.game.tables.rows(table)]
            self.assertEqual([at for at in named if at and at[1] not in keys[at[0]]], [], table)
        self.assertEqual(len(self.game.texts()["All text"]()), self.TEXTS)
        songs = self.game.songs
        self.assertEqual((len(songs), len(self.game.samples)), self.SONGS)
        self.assertIn(self.game.samples[1]["make"]()[:4], (b"RIFF", b"OggS"))

    def test_the_labyrinth(self):
        game = self.game
        rows = game.tables.rows("words")
        self.assertEqual([(row.name, game.item(int(row.fields["best_for"]))) for row in rows if row.name in ("Hope", "Wizard", "Oasis")], [("Oasis", "Dancing Dagger"), ("Wizard", "Staff of Light"), ("Hope", "Ragnarok")])
        self.assertEqual({row.name: str(row.fields["ends_battles_with"]) for row in rows}["Dragoons"], "11 (Wyverns)")
        self.assertEqual([row.fields["group"] for row in rows].count("none"), 4)
        self.assertEqual(game.tables.row("chests", 289).fields["places"], ["403  Wild Rose at 39,31"])
        self.assertIn("after a neighbouring word", game.line("chests", game.objects(403)["chests"][0]))
        # the rows of the labyrinth take bit 7 for the second line-up again, those of Soul of Rebirth and of map 438 the whole number
        self.assertEqual([game.tables.formation_of(200, row) for row in (10, 120, 134, 140)], [(72, True), (200, False), (200, False), (72, True)])

    def test_members_as_they_join(self):
        self.assertEqual([self.game.tables.row("party", n).fields["hp"] for n in (0, 1, 2, 3)], ["30 of 30", "20 of 20", "40 of 40", "175 of 175"])
        self.assertIn("Cure, level 7", self.game.tables.row("party", 3).fields["spells"])

    def test_every_line_that_is_said(self):
        """Nothing that somebody says is left without words."""
        service, empty = scripts.Ff2PspEventService(self.game), []
        for number in self.game.every_map:
            for event in service.events(service.BY_MAP, number)["events"]:
                empty += [(number, text) for _op, text, links in event["scripts"] if any(kind == "dialogue" for kind, _n in links) and text.rstrip().rpartition(" text ")[2].isdigit()]
        self.assertEqual(empty, [])


@unittest.skipUnless(APP and CACHE, "set FF2_ANDROID_APP and FF2_ANDROID_CACHE to your files")
class AndroidTests(Line, unittest.TestCase):
    KEY, FILES, REGION = "ff2-android", (APP, CACHE), "version 6.2"
    VERSION = "Android (old version), version 6.2"
    EVENTS, TEXTS, SONGS = 2240, 2992, (27, 376)

    def test_songs(self):
        song = self.game.songs[1]
        self.assertEqual((song["ext"], song["make"]()[:4]), (".ogg", b"OggS"))
        self.assertTrue(all(s["title"] for s in self.game.songs))
        title = {s["number"]: s["title"] for s in self.game.songs}                               # the player's list begins with song 61
        self.assertEqual([title[n] for n in (35, 36, 40, 44, 50, 56, 60, 61)], ["Opening Theme", "Battle Theme 1", "Town", "Chocobo Theme", "Victory", "Goodnight", "Finale", "Prelude"])

    def test_the_app_alone(self):
        """Its numbers and names; no map to draw, and the labyrinth's chests say where their contents are."""
        game = data.game_of(load(APP), "ff2-android")
        self.assertEqual((game.map_numbers, game.tables.row("monsters", 5).name, list(game.pictures("monsters"))), ((), self.game.tables.row("monsters", 5).name, []))
        self.assertEqual({key: len(game.tables.rows(key)) for key in game.tables.specs}, self.ROWS)
        self.assertEqual(game.tables.row("chests", 289).fields["holds"], "its contents are in the archive")
        self.assertEqual(scripts.Ff2PspEventService(game).maps(), [])

    @unittest.skipUnless(DAWN, "set DAWN_ROM to your Final Fantasy I & II: Dawn of Souls .gba (USA)")
    def test_beside_dawn_of_souls(self):
        sides = {s.key: s for s in E.sides(load(DAWN, APP, CACHE))}
        compared, out = E.Comparison(sides["ff2-gba"], sides["ff2-android"]), {}
        for part, key, _label, make, check in compared.sections():
            if part in ("tables", "battle") or part == "texts" and key[0].startswith("Names"):
                out[key[0] if part == "texts" else key if part == "tables" else part] = {k: v for k, v in E.tally([check(p) for p in make()]).items() if v and k not in (E.SAME, E.WORDING, E.RENAMED)}
        self.assertEqual({k: v for k, v in out.items() if v}, self.BESIDE_DAWN)

    BESIDE_DAWN = {
        "monsters": {"different": 1, "only B": 8}, "formations": {"only B": 17}, "encounters": {"only B": 41}, "items": {"different": 1, "only B": 12}, "weapons": {"different": 1, "only B": 9}, "spells": {"only B": 2},
        "uses": {"different": 2, "only A": 1, "only B": 2}, "acts": {"different": 1, "only B": 7}, "rewards": {"only B": 8}, "chests": {"only B": 135}, "map_headers": {"different": 121, "only B": 66}, "battle": {"only B": 8},
        "Names: things": {"different": 2, "only B": 12}, "Names: spells": {"only B": 2}, "Names: monsters": {"different": 1, "only B": 8}, "Names: places": {"only B": 10}, "Names: words": {"only B": 32}}


@unittest.skipUnless(PSP and APP, "set FF2_PSP_DISC and FF2_ANDROID_APP to your files")
class PspTests(Line, unittest.TestCase):
    KEY, FILES, REGION = "ff2-psp", (PSP, APP), "Europe"
    VERSION = "PSP (20th Anniversary), Europe; tables, names, people and ways borrowed from the Android version"
    EVENTS, TEXTS, SONGS = 2236, 2978, (0, 699)
    PICTURES = {**Line.PICTURES, "backgrounds": 153}

    def test_what_is_lent(self):
        self.assertEqual(self.game.tables.row("monsters", 127).fields["source"], "borrowed from the Android version")
        self.assertTrue(all("(borrowed)" in spec.label for spec in self.game.tables.specs.values()))

    def test_without_a_lender(self):
        """The disc alone shows what it has in the open, and says what is missing."""
        game = data.game_of(load(PSP), "ff2-psp")
        self.assertFalse(game.open)
        self.assertIn("encrypted", game.version)
        self.assertEqual({key: len(game.tables.rows(key)) for key in game.tables.specs}, {"items": 207, "spells": 42})
        self.assertIn("encrypted", game.tables.row("items", 16).fields["numbers"])
        service = scripts.Ff2PspEventService(game)
        self.assertEqual(sum(len(service.events(g, n)["events"]) for g, _p, n in service.maps()), 1270)
        self.assertEqual((scripts.Ff2PspAiService(game).scripts(0), game.map_label(5)), ([], "map 5"))
        self.assertIn("load the app", scripts.Ff2PspAiService(game).note)
        image, tile = game.map_image(1)
        self.assertEqual((image.size, tile), ((1536, 1408), 32))
        self.assertTrue(game.notes(1) and next(iter(game.pictures("monsters"))).make().getbbox())
        with self.subTest("the disc lends to the app"):
            lent = data.game_of(load(APP, PSP), "ff2-android")
            self.assertEqual((lent.files_from, len(lent.map_numbers), len(lent.songs)), ("ff2-psp", 459, 0))


if __name__ == "__main__":
    unittest.main()
