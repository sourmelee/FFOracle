"""Final Fantasy I and II for the WonderSwan Color. The synthetic tests need no game file. The retail tests read your own files: set
``FF1_WSC_ROM`` and ``FF2_WSC_ROM`` (Japan); ``FF1_NES_USA_ROM`` and ``FF2_NES_USA_ROM`` for the borrowed English; ``FF1_NES_ROM`` and
``FF2_NES_ROM`` (Japan) for the comparison with the Famicom."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ffd import titles
from ffd.comparison import editions as E
from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.titles.ff1wsc import data as data_1, export as export_1, scripts as scripts_1, tables as tables_1
from ffd.titles.ff2wsc import data as data_2, export as export_2, scripts as scripts_2, tables as tables_2
from ffd.titles.ffsentinel import load_json

ROM_1, ROM_2, USA_1, USA_2, NES_1, NES_2 = (os.environ.get(name) for name in ("FF1_WSC_ROM", "FF2_WSC_ROM", "FF1_NES_USA_ROM", "FF2_NES_USA_ROM", "FF1_NES_ROM", "FF2_NES_ROM"))
TABLES_1, TABLES_2 = tables_1.Ff1WscTables, tables_2.Ff2WscTables


def load(*paths):
    data = FFData()
    for path in paths:
        sources.add(data, path)
    return data


class SchemaTests(unittest.TestCase):
    def test_another_game_of_the_same_size_is_not_taken(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "game.wsc"
            path.write_bytes(bytes(0x400000))
            self.assertIsNone(titles.open_title(path))

    def test_the_editions_have_cards_that_share_what_lends_them_english(self):
        for key, names in (("ff1-wsc", "ff1-names"), ("ff2-wsc", "ff2-names")):
            fields = [(f.kind, f.key, f.optional) for card in sources.CARDS if card.edition == key for f in card.fields]
            self.assertEqual(fields, [("title", key, False), ("patch", key, True), ("title", "ff1-psx", True), ("title", names, True)])

    def test_the_browser_joins_tables_that_exist(self):
        for name, cls in (("ff1_wsc", TABLES_1), ("ff2_wsc", TABLES_2)):
            schema = load_json(f"data/{name}.json")["tables"]
            self.assertLessEqual(set(cls.SOURCE), set(cls.TABLES))
            for key, joined in cls.SOURCE.items():
                for table in joined:
                    self.assertIn(table if isinstance(table, str) else table[0], schema, (name, key))
            for key, (_label, columns) in cls.TABLES.items():
                self.assertEqual(len(columns), len(set(columns)), (name, key))
            self.assertEqual({key for key, _field in cls.MEANING} - set(cls.TABLES), set(), name)
            self.assertEqual((set(cls.OWN_BYTES) | set(cls.HIDDEN)) - set(cls.TABLES), set(), name)

    def test_tables_without_a_game(self):
        for cls in (TABLES_1, TABLES_2):
            self.assertFalse(cls().available())
            self.assertEqual(cls().byte_map("monsters")["hp"], [4, 5])
            self.assertTrue(cls().meaning("monsters", "hp"))

    def test_places_do_not_overlap(self):
        inside = [n for first, last in data_1.PLACES for n in range(first, last + 1)]
        self.assertEqual(inside, list(range(1, data_1.MAPS)))


class PageTests(unittest.TestCase):
    def test_pages_without_files(self):
        import tkinter as tk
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
                for key in ("ff1-wsc", "ff2-wsc"):
                    edition = editions.BY_KEY[key]
                    app.choose_edition(edition)
                    for view in registry.VIEWS:
                        for page in view.other.get(edition.family, ()):
                            self.assertIsInstance(app.open_view(page.cls), page.cls, page.target)
                            app.update()
                    self.assertIn("WonderSwan Color", app.open_view(registry.BY_KEY["data"].other[edition.family][0].cls).note.cget("text"))
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


class Retail:
    """What holds for both cartridges; the numbers are the classes' own."""
    @classmethod
    def setUpClass(cls):
        cls.game = cls.data.game_of(load(cls.ROM), cls.KEY)

    def test_the_cartridge_is_known(self):
        title = titles.open_title(self.ROM)
        self.assertEqual((title.key, title.version, self.game.version), (self.KEY, "Japan", "WonderSwan Color, Japan"))

    def test_tables(self):
        tables = self.game.tables
        for key, spec in tables.specs.items():
            rows = tables.rows(key)
            self.assertEqual(len(rows), len({row.id for row in rows}), key)
            self.assertEqual([c for c in spec.columns if not any(c in row.fields for row in rows)], [], key)
            self.assertEqual([f for f in rows[0].fields if not tables.meaning(key, f)], [], key)
            for row in rows:
                for label, table, number in row.links:
                    self.assertIsNotNone(tables.row(table, number), (key, row.id, label))
            self.assertTrue(tables.export(key, "csv"))
            self.assertEqual(tables.unread_bytes(key), [], key)
        self.assertEqual({k: len(tables.rows(k)) for k in tables.specs}, self.ROWS)

    def test_maps(self):
        game = self.game
        self.assertEqual((len(game.map_numbers), len(game.famicom)), self.MAPS)
        self.assertTrue(all(game.map_label(n) for n in game.map_numbers))
        for number in self.LOOK_AT:
            image, tile = game.map_image(number)
            for kind, items in game.objects(number).items():
                for item in items:
                    self.assertTrue((item["x"] + item.get("wide", 1)) * tile <= image.width and (item["y"] + item.get("high", 1)) * tile <= image.height, (number, kind, item))
                    self.assertTrue(game.line(kind, item))
            self.assertTrue(game.notes(number))

    def test_events(self):
        events = self.events(self.game)
        found = [e for group, _pack, number in events.maps() for e in events.events(group, number)["events"]]
        self.assertEqual(len(found), self.EVENTS)
        for event in found:
            self.assertTrue(event["summary"])
            self.assertNotIn("unread", event["summary"])
            events.packets(event["scripts"])
        self.assertTrue(events.usage_index())
        ai = self.ai(self.game)
        self.assertTrue(all(ai.listing(0, slot)[1] for slot, _name, _empty in ai.scripts(0)))

    def test_pictures_text_and_sound(self):
        for kind, count in self.PICTURES.items():
            found = list(self.game.pictures(kind))
            self.assertEqual((len(found), len({p.key for p in found})), (count, count), kind)
            for p in found[::9]:
                self.assertTrue(p.make().getbbox(), p.key)
        keys = {kind: {p.key for p in self.game.pictures(kind)} for kind in ("monsters", "characters")}
        for table in ("monsters", self.MEMBERS):
            named = [self.game.picture_of(table, row) for row in self.game.tables.rows(table)]
            self.assertTrue(any(named), table)
            self.assertEqual([at for at in named if at and at[1] not in keys[at[0]]], [])
        self.assertEqual(len(self.game.texts()["All text"]()), self.TEXTS)
        songs = self.game.songs
        self.assertEqual((len(songs), songs[1]["make"]()[:4]), (self.SONGS, b"MThd"))
        self.assertEqual((len(self.game.samples), self.game.samples[1]["make"]()[:4]), (self.WAVES, b"RIFF"))

    def test_export(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertGreater(self.export.export(self.game, Path(folder), ["tables", "text", "scripts"]), 100)

    def borrowed(self, usa, mark):
        for order in ((self.ROM, usa), (usa, self.ROM)):
            data = load(*order)
            game = self.data.game_of(data, self.KEY)
            self.assertTrue(game.version.endswith(f"marked [{mark}: ...]"))
            plain = self.game.tables.row("monsters", 0).name
            self.assertEqual(game.tables.row("monsters", 0).name, f"{plain} [{mark}: {self.FIRST}]")
            self.assertEqual(game.texts(borrowed=False)["Names: monsters"]()[0], plain)          # the cartridge's own words stay alone where asked
            if ("title", self.NAMES) in sources.BY_KEY and self.NAMES in data.titles:
                sources.remove(data, sources.BY_KEY["title", self.NAMES])
                self.assertEqual(self.data.game_of(data, self.KEY).tables.row("monsters", 0).name, plain)

    def against(self, nes):
        """The states of every table beside the Famicom."""
        famicom, here = E.sides(load(nes, self.ROM))
        compared = E.Comparison(famicom, here)
        out = {}
        for part, key, _label, make, check in compared.sections():
            if part == "tables":
                out[key] = E.tally([check(p) for p in make()])
        return compared, out


@unittest.skipUnless(ROM_1, "set FF1_WSC_ROM to your Final Fantasy .wsc (Japan)")
class FirstTests(Retail, unittest.TestCase):
    ROM, KEY, NAMES, FIRST, data, export, events, ai = ROM_1, "ff1-wsc", "ff1-names", "IMP", data_1, export_1, scripts_1.Ff1WscEventService, scripts_1.Ff1WscAiService
    ROWS = {"monsters": 128, "formations": 128, "encounters": 118, "items": 103, "weapons": 40, "armour": 40, "spells": 93, "acts": 44, "classes": 12, "levels": 294, "shops": 40, "inns": 13, "chests": 252,
            "grounds": 12, "map_headers": 124}
    MAPS, LOOK_AT, EVENTS, MEMBERS, TEXTS, SONGS, WAVES = (120, 67), (0, 3, 31, 58, 114), 993, "classes", 1387, 574, 24
    PICTURES = {"characters": 92, "monsters": 128, "tilesets": 48, "backgrounds": 31, "effects": 0}

    def test_values(self):
        tables = self.game.tables
        self.assertEqual([tables.row("monsters", 0).fields[k] for k in ("hp", "damage", "experience", "gil")], [8, 4, 6, 6])
        self.assertEqual((tables.row("monsters", 127).fields["hp"], tables.row("weapons", 39).fields["worn_by"]), (4000, "every class"))
        self.assertEqual((self.game.place(1), self.game.famicom[3]), ("アースのどうくつ B1F (Earth Cave)", 30))

    @unittest.skipUnless(USA_1, "set FF1_NES_USA_ROM to your American Final Fantasy")
    def test_borrowed_english_is_marked(self):
        self.borrowed(USA_1, "NES")
        game = data_1.game_of(load(ROM_1, USA_1), self.KEY)
        self.assertTrue(all(game.english("lines", n) == "" for n in data_1.REWRITTEN))           # these lines say something else than the American ones

    @unittest.skipUnless(NES_1, "set FF1_NES_ROM to your Final Fantasy .nes (Japan)")
    def test_beside_the_famicom(self):
        compared, found = self.against(NES_1)
        self.assertFalse(compared.a.event_operands == compared.b.event_operands)
        self.assertEqual({k: v[E.DIFFERENT] for k, v in found.items() if v.get(E.DIFFERENT)}, {"monsters": 10, "formations": 96, "items": 5, "weapons": 2, "armour": 1, "spells": 5, "acts": 5, "classes": 1, "levels": 1,
                                                                                               "chests": 3, "map_headers": 5})
        with tempfile.TemporaryDirectory() as folder:
            self.assertGreater(E.write_differences(compared, folder, log=lambda _text: None), 12)
            self.assertIn("different script languages", (Path(folder) / "scripts" / "Events_of_the_maps.txt").read_text(encoding="utf-8"))


@unittest.skipUnless(ROM_2, "set FF2_WSC_ROM to your Final Fantasy II .wsc (Japan)")
class SecondTests(Retail, unittest.TestCase):
    ROM, KEY, NAMES, FIRST, data, export, events, ai = ROM_2, "ff2-wsc", "ff2-names", "LegEater", data_2, export_2, scripts_2.Ff2WscEventService, scripts_2.Ff2WscAiService
    ROWS = {"monsters": 128, "formations": 128, "encounters": 116, "items": 255, "weapons": 64, "armour": 41, "spells": 79, "uses": 138, "acts": 58, "rewards": 60, "party": 10, "shops": 32, "chests": 253,
            "map_headers": 344}
    MAPS, LOOK_AT, EVENTS, MEMBERS, TEXTS, SONGS, WAVES = (344, 322), (0, 1, 30, 120, 343), 1205, "party", 1835, 27, 15
    PICTURES = {"characters": 86, "monsters": 128, "tilesets": 354, "backgrounds": 48, "effects": 0}

    def test_values(self):
        hornet = self.game.tables.row("monsters", 2)
        self.assertEqual((hornet.name, hornet.fields["hp"], hornet.fields["attack"], hornet.fields["rank"]), ("ホーネット", 6, 4, 1))
        self.assertEqual((self.game.place(30), self.game.famicom[30]), ("フィンじょうB5F (Fynn Castle)", 84))

    @unittest.skipUnless(USA_2, "set FF2_NES_USA_ROM to the unreleased American version of Final Fantasy II")
    def test_a_way_comes_out_beside_the_way_back(self):
        ways, beside = {m: self.game.objects(m)["exits"] for m in self.game.map_numbers}, 0
        for m, found in ways.items():
            for e in found if m else ():
                beside += e["map"] != 0 and any(abs(back["x"] - e["to"][0]) + abs(back["y"] - e["to"][1]) <= 1 for back in ways[e["map"]])
        self.assertEqual(beside, 425)

    def test_borrowed_english_is_marked(self):
        self.borrowed(USA_2, "prototype")
        game = data_2.game_of(load(ROM_2, USA_2), self.KEY)
        told = game.texts()["What a thing, word or spell is"]()
        self.assertFalse(any("[prototype" in text for text in told))                             # new here, so there is nothing to borrow

    @unittest.skipUnless(NES_2, "set FF2_NES_ROM to your Final Fantasy II .nes (Japan)")
    def test_beside_the_famicom(self):
        _compared, found = self.against(NES_2)
        self.assertEqual({k: v[E.DIFFERENT] for k, v in found.items() if v.get(E.DIFFERENT)}, {"formations": 45, "items": 1, "uses": 21, "acts": 4, "party": 4, "chests": 13, "map_headers": 3})


if __name__ == "__main__":
    unittest.main()
