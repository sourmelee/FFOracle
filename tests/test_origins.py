"""Final Fantasy Origins for PlayStation: both games of the disc, and the English that it lends to the WonderSwan Color. The synthetic
tests need no game file. The retail tests read your own files: set ``ORIGINS_DISC`` (.chd, USA); ``FF1_WSC_ROM`` and ``FF2_WSC_ROM``
(Japan) for the comparison and the lent words; ``FF1_NES_USA_ROM`` for what lends when the disc is not there."""
import os
import tempfile
import unittest
from pathlib import Path

from ffd import titles
from ffd.comparison import editions as E
from ffd.comparison.matching import Line, align
from ffd.files_io import sources
from ffd.titles import origins
from ffd.titles.ff1psx import data as data_1, export as export_1, scripts as scripts_1, tables as tables_1
from ffd.titles.ff1wsc import data as lent_1
from ffd.titles.ff2psx import data as data_2, export as export_2, scripts as scripts_2, tables as tables_2
from ffd.titles.ff2wsc import data as lent_2
from ffd.titles.ffsentinel import load_json, tool
from test_ff1_ff2_wsc import Retail, load

DISC, WSC_1, WSC_2, USA_1 = (os.environ.get(name) for name in ("ORIGINS_DISC", "FF1_WSC_ROM", "FF2_WSC_ROM", "FF1_NES_USA_ROM"))
MARK = "[Origins: "


class SchemaTests(unittest.TestCase):
    def test_one_disc_fills_the_cards_of_both_games(self):
        for key in ("ff1-psx", "ff2-psx"):
            fields = [(f.kind, f.key, f.optional) for card in sources.CARDS if card.edition == key for f in card.fields]
            self.assertEqual(fields, [("title", origins.DISC, False)])
        self.assertFalse(sources.BY_KEY["title", origins.DISC].optional)                         # a dropped disc goes to its own card

    def test_the_browser_joins_tables_that_exist(self):
        for name, cls in (("ff1_psx", tables_1.Ff1PsxTables), ("ff2_psx", tables_2.Ff2PsxTables)):
            schema = load_json(f"data/{name}.json")["tables"]
            for key, joined in cls.SOURCE.items():
                for table in joined:
                    self.assertIn(table if isinstance(table, str) else table[0], schema, (name, key))
            self.assertEqual({key for key, _field in cls.MEANING} - set(cls.TABLES), set(), name)
            self.assertFalse(cls().available())
            self.assertTrue(cls().meaning("monsters", "hp"))

    def test_places_of_the_first_game(self):
        self.assertEqual([origins.first_area(n) for n in (1, 5, 6)], ["Terra Cavern", "Terra Cavern", "Elven Castle"])
        self.assertEqual([origins.second_area(name) for name in ("Paloom's Armor Shop", "Semitt Falls B3", "Hidden Altar")], ["Paloom", "Semitt Falls", "Hidden Altar"])

    def test_a_command_without_its_places(self):
        same = tool("ff1_psx").alike
        self.assertEqual(same(0x07, [1, 4057, 30]), same(0x07, [1, 2148024204, 30]))
        self.assertNotEqual(same(0x07, [1, 4057, 30]), same(0x07, [1, 4057, 31]))
        rows = align([Line("0A35  wait 30", 4, raw="[4, 24]")], [Line("0013  wait 24", 4, raw="[4, 24]")])
        self.assertEqual([state for *_ids, state in rows], [E.WORDING])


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
                for key in ("ff1-psx", "ff2-psx"):
                    edition = editions.BY_KEY[key]
                    app.choose_edition(edition)
                    for view in registry.VIEWS:
                        for page in view.other.get(edition.family, ()):
                            self.assertIsInstance(app.open_view(page.cls), page.cls, page.target)
                            app.update()
                    self.assertIn("Origins", app.open_view(registry.BY_KEY["data"].other[edition.family][0].cls).note.cget("text"))
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


class Disc(Retail):
    ROM = DISC

    def test_the_cartridge_is_known(self):
        title = titles.open_title(DISC)
        self.assertEqual((title.key, title.version, self.game.version), (origins.DISC, "USA", "PlayStation, USA"))

    def beside(self, cartridge):
        """The states of every part beside the WonderSwan Color, pictures and maps left out."""
        sides = E.sides(load(cartridge, DISC))
        there, here = (s for s in sides if s.game == next(s.game for s in sides if s.label.startswith("WonderSwan")))
        self.assertEqual((there.label, here.label), ("WonderSwan Color, Japan", "PlayStation, USA"))
        compared, out = E.Comparison(there, here), {}
        for part, key, _label, make, check in compared.sections():
            if part in ("tables", "scripts"):
                out[key or part] = {k: v for k, v in E.tally([check(p) for p in make()]).items() if v and k not in (E.SAME, E.WORDING)}
        return compared, {k: v for k, v in out.items() if v}


@unittest.skipUnless(DISC, "set ORIGINS_DISC to your Final Fantasy Origins .chd (USA)")
class FirstTests(Disc, unittest.TestCase):
    KEY, data, export, events, ai = "ff1-psx", data_1, export_1, scripts_1.Ff1PsxEventService, scripts_1.Ff1PsxAiService
    ROWS = {"monsters": 128, "formations": 128, "encounters": 118, "items": 103, "weapons": 40, "armour": 40, "spells": 93, "acts": 44, "classes": 12, "levels": 294, "levels_easy": 588, "shops": 40,
            "inns": 13, "chests": 252, "grounds": 12, "map_headers": 124}
    MAPS, LOOK_AT, EVENTS, MEMBERS, TEXTS, SONGS, WAVES = (118, 67), (0, 3, 31, 58, 114), 990, "classes", 1900, 155, 579
    PICTURES = {"characters": 100, "monsters": 128, "tilesets": 472, "backgrounds": 103, "effects": 0}

    def test_values(self):
        tables = self.game.tables
        self.assertEqual([tables.row("monsters", 0).fields[k] for k in ("hp", "damage", "experience", "gil")], [8, 4, 6, 6])
        self.assertEqual((tables.row("classes", 5).fields["evade"], self.game.place(1)), (53, "Terra Cavern B1"))

    def test_rooms_are_drawn_open(self):
        chests = self.game.objects(1)["chests"]
        colours = lambda image: [len(set(image.crop((16 * c["x"], 16 * c["y"], 16 * c["x"] + 16, 16 * c["y"] + 16)).getdata())) for c in chests]
        self.assertGreater(min(colours(self.game.drawn(1))), 4)
        self.assertEqual(max(colours(origins.pil(self.game.media.map_image(1, True)))), 1)

    @unittest.skipUnless(WSC_1, "set FF1_WSC_ROM to your Final Fantasy .wsc (Japan)")
    def test_beside_the_wonderswan(self):
        _compared, found = self.beside(WSC_1)
        self.assertEqual(found, {"monsters": {"different": 1}, "formations": {"different": 1}, "spells": {"different": 3}, "classes": {"different": 1}, "levels": {"different": 1},
                                 "chests": {"different": 10}, "map_headers": {"different": 37}, "scripts": {"different": 128, "only B": 1}})

    @unittest.skipUnless(WSC_1, "set FF1_WSC_ROM to your Final Fantasy .wsc (Japan)")
    def test_the_disc_lends_its_english(self):
        for order in ((WSC_1, DISC), (DISC, WSC_1)):
            data = load(*order)
            game = lent_1.game_of(data, "ff1-wsc")
            self.assertTrue(game.version.endswith("marked [Origins: ...]"))
            name = game.tables.row("monsters", 107).name
            self.assertTrue(name.endswith(MARK + "Blue Dragon]"), name)
            self.assertNotIn("[", game.texts(borrowed=False)["Names: monsters"]()[107])
            self.assertEqual(sum(MARK in text for text in game.texts()["Lines of people and squares"]()), 272)
            self.assertNotIn(MARK, game.place(73))                                               # the disc left this name in Japanese
        if USA_1:
            sources.add(data, USA_1)
            self.assertIs(lent_1.game_of(data, "ff1-wsc"), game)                                 # the disc comes first
            sources.remove(data, sources.BY_KEY["title", origins.DISC])
            self.assertIn("[NES: ", lent_1.game_of(data, "ff1-wsc").tables.row("monsters", 107).name)


@unittest.skipUnless(DISC, "set ORIGINS_DISC to your Final Fantasy Origins .chd (USA)")
class SecondTests(Disc, unittest.TestCase):
    KEY, data, export, events, ai = "ff2-psx", data_2, export_2, scripts_2.Ff2PsxEventService, scripts_2.Ff2PsxAiService
    ROWS = {"monsters": 128, "formations": 128, "encounters": 116, "items": 255, "weapons": 64, "armour": 41, "spells": 79, "uses": 138, "acts": 57, "rewards": 60, "party": 10, "shops": 32,
            "chests": 253, "map_headers": 332}
    MAPS, LOOK_AT, EVENTS, MEMBERS, TEXTS, SONGS, WAVES = (332, 322), (0, 1, 30, 120, 331), 1207, "party", 2714, 682, 2735
    PICTURES = {"characters": 124, "monsters": 128, "tilesets": 58, "backgrounds": 109, "effects": 362}

    def test_values(self):
        hornet = self.game.tables.row("monsters", 2)
        self.assertEqual((hornet.name, hornet.fields["hp"], hornet.fields["attack"], hornet.fields["rank"]), ("Hornet", 6, 4, 1))

    def test_a_way_comes_out_beside_the_way_back(self):
        ways, beside = {m: self.game.objects(m)["exits"] for m in self.game.map_numbers}, 0
        for m, found in ways.items():
            for e in found if m else ():
                beside += e["map"] != 0 and any(abs(back["x"] - e["to"][0]) + abs(back["y"] - e["to"][1]) <= 1 for back in ways[e["map"]])
        self.assertEqual(beside, 425)

    def test_the_song_of_every_map_is_there(self):
        numbers = {song["number"] for song in self.game.songs[:27]}
        self.assertEqual({self.game.song(number) for number in self.game.map_numbers} - numbers, {0})             # 0: none
        self.assertIn("Altair", "".join(next(song["where"] for song in self.game.songs if song["number"] == self.game.song(1))))

    @unittest.skipUnless(WSC_2, "set FF2_WSC_ROM to your Final Fantasy II .wsc (Japan)")
    def test_beside_the_wonderswan(self):
        compared, found = self.beside(WSC_2)
        self.assertEqual(found, {"acts": {"only A": 1}, "chests": {"different": 9}, "encounters": {"different": 1}, "map_headers": {"different": 8, "only A": 12},
                                 "scripts": {"different": 249, "only A": 47, "only B": 63}})
        with tempfile.TemporaryDirectory() as folder:
            self.assertGreater(E.write_differences(compared, folder, log=lambda _text: None), 12)
            self.assertNotIn("different script languages", (Path(folder) / "scripts" / "Events_of_the_maps.txt").read_text(encoding="utf-8"))

    @unittest.skipUnless(WSC_2, "set FF2_WSC_ROM to your Final Fantasy II .wsc (Japan)")
    def test_the_disc_lends_its_english(self):
        game = lent_2.game_of(load(WSC_2, DISC), "ff2-wsc")
        self.assertTrue(game.tables.row("monsters", 2).name.endswith(MARK + "Hornet]"))
        self.assertEqual(sum(MARK in text for text in game.texts()["What a thing, word or spell is"]()), 262)
        self.assertTrue(game.place(300).endswith("]"))


if __name__ == "__main__":
    unittest.main()
