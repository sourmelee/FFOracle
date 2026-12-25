"""Final Fantasy I & II: Dawn of Souls for Game Boy Advance: both games of the cartridge. The synthetic tests need no game file. The retail
tests read your own files: set ``DAWN_ROM`` (.gba, USA); ``ORIGINS_DISC`` (.chd, USA) for the comparison with the PlayStation."""
import os
import unittest

from ffd import titles
from ffd.comparison import editions as E
from ffd.files_io import sources
from ffd.titles import dawn
from ffd.titles.ff1gba import data as data_1, export as export_1, scripts as scripts_1, tables as tables_1
from ffd.titles.ff2gba import data as data_2, export as export_2, scripts as scripts_2, tables as tables_2
from ffd.titles.ffsentinel import load_json, tool
from test_ff1_ff2_wsc import Retail, load

ROM, DISC = os.environ.get("DAWN_ROM"), os.environ.get("ORIGINS_DISC")


class SchemaTests(unittest.TestCase):
    def test_one_cartridge_fills_the_cards_of_both_games(self):
        for key in ("ff1-gba", "ff2-gba"):
            fields = [(f.kind, f.key, f.optional) for card in sources.CARDS if card.edition == key for f in card.fields]
            self.assertEqual(fields, [("title", dawn.CARTRIDGE, False), ("patch", dawn.CARTRIDGE, True)])
            self.assertEqual(titles.SAME_FILE.get(key, key), dawn.CARTRIDGE)

    def test_the_browser_joins_tables_that_exist(self):
        for name, cls in (("ff1_gba", tables_1.Ff1GbaTables), ("ff2_gba", tables_2.Ff2GbaTables)):
            schema = load_json(f"data/{name}.json")["tables"]
            for key, joined in cls.SOURCE.items():
                for table in joined:
                    self.assertIn(table if isinstance(table, str) else table[0], schema, (name, key))
            self.assertEqual({key for key, _field in cls.MEANING} - set(cls.TABLES), set(), name)
            self.assertFalse(cls().available())
            self.assertTrue(cls().meaning("monsters", "hp"))

    def test_what_a_thing_is_stands_there_once(self):
        self.assertEqual(dawn.once("Curses foes.\nCurses foes.\nLearn Curse."), "Curses foes. Learn Curse.")
        self.assertEqual(dawn.once("A very,\nvery small shield. A very, very small shield. A very, very small shield."), "A very, very small shield.")
        self.assertEqual(dawn.once("Cures poison."), "Cures poison.")

    def test_formations_by_number(self):
        first, second = tables_1.Ff1GbaTables(), tables_2.Ff2GbaTables
        self.assertEqual([first.formation_of(n) for n in (5, 133, 255, 256, 368)], [(5, False), (5, True), (127, True), (256, False), (368, False)])
        self.assertEqual([tables_1.Ff1GbaTables.map_of(n) for n in (3, 1003, 2000, 2121)], [None, 3, 135, 147])

        class Game:
            book = {"tables": {"groups": {"rebirth_from": 116}}}
            rom = None
        self.assertEqual([second(Game).formation_of(n, row) for n, row in ((133, 4), (133, 116), (133, None), (5, None))], [(5, True), (133, False), (133, False), (5, False)])

    def test_the_same_to_the_story(self):
        reader = tool("ff1_gba")
        self.assertEqual(reader.deeds_there(0x03, [1, 60, 12, 9, 0]), ("goes", 60, 12, 9))
        self.assertIsNone(reader.deeds_there(0x09, []))
        self.assertEqual(reader.Rom.deed(None, 0x2D, bytes((40, 2, 0, 0))), reader.deeds_there(0x2D, [40, 2, 1302983]))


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
                for key in ("ff1-gba", "ff2-gba"):
                    edition = editions.BY_KEY[key]
                    app.choose_edition(edition)
                    for view in registry.VIEWS:
                        for page in view.other.get(edition.family, ()):
                            self.assertIsInstance(app.open_view(page.cls), page.cls, page.target)
                            app.update()
                    self.assertIn("Dawn of Souls", app.open_view(registry.BY_KEY["data"].other[edition.family][0].cls).note.cget("text"))
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


class Cartridge(Retail):
    ROM = ROM

    def test_the_cartridge_is_known(self):
        title = titles.open_title(ROM)
        self.assertEqual((title.key, title.version, self.game.version), (dawn.CARTRIDGE, "USA", "Game Boy Advance, USA"))

    def test_every_song_that_a_map_names_is_there(self):
        numbers = {song["number"] for song in self.game.songs}
        self.assertEqual({self.game.song(number) for number in self.game.map_numbers} - numbers - {None}, set())

    def beside(self):
        """The states of every part beside the PlayStation, pictures and maps left out."""
        sides = E.sides(load(DISC, ROM))
        there, here = (s for s in sides if s.game == next(s.game for s in sides if s.key == self.KEY))
        self.assertEqual((there.label, here.label), ("PlayStation, USA", "Game Boy Advance, USA"))
        compared, out = E.Comparison(there, here), {}
        for part, key, _label, make, check in compared.sections():
            if part in ("tables", "scripts"):
                out[key or part] = {k: v for k, v in E.tally([check(p) for p in make()]).items() if v and k not in (E.SAME, E.WORDING, E.RENAMED)}
        return {k: v for k, v in out.items() if v}


@unittest.skipUnless(ROM, "set DAWN_ROM to your Final Fantasy I & II: Dawn of Souls .gba (USA)")
class FirstTests(Cartridge, unittest.TestCase):
    KEY, data, export, events, ai = "ff1-gba", data_1, export_1, scripts_1.Ff1GbaEventService, scripts_1.Ff1GbaAiService
    ROWS = {"monsters": 195, "formations": 241, "encounters": 283, "items": 213, "weapons": 64, "armour": 70, "spells": 115, "acts": 69, "classes": 12, "levels": 588, "shops": 51, "inns": 16,
            "chests": 256, "grounds": 12, "map_headers": 212, "dungeons": 4, "hoards": 65}
    MAPS, LOOK_AT, EVENTS, MEMBERS, TEXTS, SONGS, WAVES = (212, 67), (0, 1, 31, 58, 124, 147, 149, 173, 211), 1821, "classes", 3187, 634, 354
    PICTURES = {"characters": 212, "monsters": 195, "tilesets": 84, "backgrounds": 39, "effects": 65}

    def test_values(self):
        tables, game = self.game.tables, self.game
        self.assertEqual([tables.row("monsters", 0).fields[k] for k in ("hp", "damage", "experience", "gil")], [8, 4, 6, 6])
        self.assertEqual((game.place(1), game.place(140), game.place(142)), ("Cavern of Earth B1", "Hellfire Chasm, always floor 5", "Hellfire Chasm, a floor drawn by lot"))
        self.assertEqual([game.chest(n) for n in (7, 107, 255)], ["Tent", "Elixir", "Ultima Weapon"])
        self.assertEqual((tables.row("dungeons", 3).fields["floors"], tables.row("levels", 97).fields["level"]), (40, 99))
        self.assertEqual({row.id // 100 for row in tables.rows("hoards")}, {0, 1, 2, 3})
        self.assertNotIn("reads", tables.row("encounters", 2000 + 10 * (174 - 135) + 3).fields["where"])
        self.assertEqual(tables.row("encounters", 2000 + 10 * (174 - 135) + 3).fields["where"], "174  Whisperwind Cove, a floor drawn by lot, floors 31 to 40")

    @unittest.skipUnless(DISC, "set ORIGINS_DISC to your Final Fantasy Origins .chd (USA)")
    def test_beside_the_playstation(self):
        self.assertEqual(self.beside(), {"monsters": {"different": 13, "only B": 67}, "formations": {"different": 10, "only B": 113}, "encounters": {"only B": 165}, "items": {"different": 59, "only B": 110},
                                         "weapons": {"different": 22, "only B": 24}, "armour": {"different": 26, "only B": 30}, "spells": {"different": 90, "only A": 3, "only B": 25},
                                         "acts": {"different": 44, "only B": 25}, "classes": {"different": 12}, "levels": {"different": 294, "only B": 294}, "shops": {"different": 8, "only B": 11},
                                         "inns": {"only B": 3}, "chests": {"different": 18, "only B": 4}, "map_headers": {"different": 32, "only B": 88},
                                         "scripts": {"different": 76, "only A": 2, "only B": 397}})


@unittest.skipUnless(ROM, "set DAWN_ROM to your Final Fantasy I & II: Dawn of Souls .gba (USA)")
class SecondTests(Cartridge, unittest.TestCase):
    KEY, data, export, events, ai = "ff2-gba", data_2, export_2, scripts_2.Ff2GbaEventService, scripts_2.Ff2GbaAiService
    ROWS = {"monsters": 169, "formations": 188, "encounters": 133, "items": 195, "weapons": 67, "armour": 42, "spells": 80, "uses": 144, "acts": 61, "rewards": 62, "party": 11, "shops": 46,
            "chests": 277, "map_headers": 393}
    MAPS, LOOK_AT, EVENTS, MEMBERS, TEXTS, SONGS, WAVES = (393, 322), (0, 1, 30, 120, 344, 350, 384), 1309, "party", 2240, 634, 354
    PICTURES = {"characters": 109, "monsters": 169, "tilesets": 340, "backgrounds": 58, "effects": 67}

    def test_values(self):
        tables, game = self.game.tables, self.game
        self.assertEqual((tables.row("monsters", 2).name, tables.row("monsters", 2).fields["ready_first"]), ("Hornet", 20))
        self.assertEqual([game.place(n) for n in (0, 1, 256, 380)], ["World", "Altair", "Altair Magic Shop", "Unknown Palace 10F"])
        self.assertEqual([tables.row(table, n).name for table, n in (("items", 195), ("armour", 41), ("weapons", 64), ("spells", 39), ("party", 10))], ["Bracers", "Bracers", "Wild Rose", "Ultima", "Scott"])
        self.assertEqual((tables.row("shops", 0x100 + 28).fields["places"], tables.met(133, 116), tables.met(133, 4)), (["384  Machanon Weapon Shop"], tables._line_up(133), tables._line_up(5, True)))
        self.assertNotIn("\u2019", " ".join(game.texts()["All text"]()))

    @unittest.skipUnless(DISC, "set ORIGINS_DISC to your Final Fantasy Origins .chd (USA)")
    def test_beside_the_playstation(self):
        self.assertEqual(self.beside(), {"monsters": {"different": 11, "only B": 41}, "formations": {"only B": 60}, "encounters": {"different": 2, "only B": 17},
                                         "items": {"different": 144, "only A": 64, "only B": 4}, "weapons": {"different": 2, "only B": 3}, "armour": {"only B": 1}, "spells": {"different": 1, "only B": 1},
                                         "uses": {"different": 100, "only B": 6}, "acts": {"different": 22, "only B": 4}, "rewards": {"different": 29, "only B": 2}, "party": {"different": 8, "only B": 1},
                                         "shops": {"only B": 14, "": 4}, "chests": {"different": 23, "only B": 24}, "map_headers": {"different": 2, "only B": 61},
                                         "scripts": {"different": 93, "only A": 7, "only B": 67}})


if __name__ == "__main__":
    unittest.main()
