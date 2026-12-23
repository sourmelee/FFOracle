"""Final Fantasy IV Advance. The synthetic tests need no game file. The retail tests read your own file: set ``FF4_GBA_ROM`` (USA),
and ``FF4_SNES_ROM`` (Japan) for the comparison."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ffd import titles
from ffd.comparison.editions import Comparison, sides
from ffd.data.ffdata import FFData
from ffd.titles.ff4gba.data import WORLDS, game_of
from ffd.titles.ff4gba.scripts import BY_MAP, BY_NUMBER, STOPS, AdvanceAiService, AdvanceEventService
from ffd.titles.ff4gba.tables import HIDDEN, MADE_OF, RENAMED, SOURCE, TABLES, AdvanceTables
from ffd.titles.ffsentinel import load_json, picture_names, tool

ROM, SNES = os.environ.get("FF4_GBA_ROM"), os.environ.get("FF4_SNES_ROM")


class DetectionTests(unittest.TestCase):
    def test_the_code_of_the_cartridge_tells(self):
        with tempfile.TemporaryDirectory() as folder:
            path, raw = Path(folder) / "game.gba", bytearray(0x800000)
            raw[0xAC:0xB0] = b"BZ4E"
            path.write_bytes(raw)
            self.assertEqual((titles.open_title(path).key, titles.open_title(path).version), ("ff4-gba", "USA"))
            path.write_bytes(raw[:0x400000])
            self.assertIsNone(titles.open_title(path))


class SchemaTests(unittest.TestCase):
    schema = load_json("data/ff4_gba.json")

    def test_fields_stay_in_their_records_and_name_what_exists(self):
        sizes, known = tool("ff4_gba").SIZE, {*self.schema["bits"], *self.schema["kinds"], *TABLES, "scripts"}
        for name, table in self.schema["tables"].items():
            names = [f[1] for f in table["fields"]]
            self.assertEqual(len(names), len(set(names)), name)
            for field in table["fields"]:
                self.assertLessEqual(field[0] + sizes[field[2]], table["size"], (name, field[1]))
                self.assertTrue(len(field) < 4 or field[3] in known, (name, field))

    def test_the_browser_names_fields_that_exist(self):
        for key, sources in SOURCE.items():
            fields = {f[1] for source in sources for f in self.schema["tables"][source]["fields"]}
            used = {*RENAMED.get(key, {}), *HIDDEN.get(key, ()), *(p for parts in MADE_OF.get(key, {}).values() for p in parts)}
            self.assertEqual(used - fields, set(), key)

    def test_commands_that_end_a_script_exist(self):
        self.assertEqual({op for op in STOPS if op != 0xFF and f"{op:02x}" not in self.schema["commands"]}, set())

    def test_every_figure_has_a_name(self):
        names = picture_names("ff4 advance")
        self.assertEqual(sorted(map(int, names["field_pictures"])), list(range(243)))
        self.assertEqual([len(names[k]) for k in ("party", "poses", "portraits", "portrait_states", "backgrounds")], [20, 15, 15, 12, 22])

    def test_partners_are_one_to_one(self):
        pairs = tool("ff4_gba_snes").pairs()
        self.assertEqual(len({there for there, _x, _y in pairs.values()}), len(pairs))

    def test_tables_without_a_game(self):
        self.assertFalse(AdvanceTables().available())
        self.assertEqual(AdvanceTables().meaning("monsters", "hp"), "")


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
                edition = editions.BY_KEY["ff4-gba"]
                app.choose_edition(edition)
                for view in registry.VIEWS:
                    for page in view.other.get(edition.family, ()):
                        self.assertIsInstance(app.open_view(page.cls), page.cls, page.target)
                        app.update()
                self.assertIn("Load a Final Fantasy IV Advance", app.open_view(registry.BY_KEY["data"].other[edition.family][0].cls).note.cget("text"))
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


def load(path):
    data = FFData()
    data.set_archive("obb", path)
    return data


@unittest.skipUnless(ROM, "set FF4_GBA_ROM to your Final Fantasy IV Advance .gba")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = game_of(load(ROM), "ff4-gba")

    def test_tables(self):
        tables = self.game.tables
        for key in tables.specs:
            rows = tables.rows(key)
            self.assertEqual(len(rows), len({row.id for row in rows}), key)
            for row in rows:
                for label, table, number in row.links:
                    self.assertIsNotNone(tables.row(table, number), (key, row.id, label))
            self.assertTrue(tables.export(key, "csv"))
            if key in ("monsters", "items", "spells", "characters", "formations", "map_headers"):
                self.assertEqual(tables.unread_bytes(key), [], key)
        self.assertEqual((tables.name("monsters", 200), tables.row("monsters", 260).name), ("Zeromus", "Zeromus EG"))
        self.assertTrue(all(row.fields["defence_chance"] == 0 for row in tables.rows("monsters")))
        self.assertEqual([len(tables.rows(k)) for k in ("formations", "items", "ruins", "shops")], [751, 325, 53, 46])

    def test_maps(self):
        game = self.game
        self.assertEqual(len(game.map_numbers), 499)
        self.assertEqual((game.place(33), game.place(384), game.place(0)), ("Inn (Baron)", "Lunar Ruins, floor 25", "Overworld"))
        for number in (0, 350, 5, 30, 433):
            image, tile = game.map_image(number)
            for kind, items in game.objects(number).items():
                for item in items:
                    self.assertTrue(item["x"] * tile < image.width and item["y"] * tile < image.height, (number, kind, item))
                    self.assertTrue(game.line(kind, item))
            self.assertTrue(game.notes(number))
        doors = [d["map"] for n in game.map_numbers for d in game.objects(n)["exits"]]
        self.assertEqual({m for m in doors if m not in game.headers and m not in WORLDS}, set())

    def test_scripts(self):
        events = AdvanceEventService(self.game)
        person = events.events(BY_MAP, 30)["events"][1]
        self.assertEqual((person["event_id"], len(person["scripts"])), (578, 5))
        for group, _pack, number in events.maps():
            for event in events.events(group, number)["events"]:
                self.assertTrue(event["summary"], (group, number))
                events.packets(event["scripts"])
        group, number, index = events.place_of(578)
        self.assertEqual((group, events.events(group, number)["events"][index]["event_id"]), (BY_NUMBER, 578))
        self.assertTrue(events.usage_index()["event", 578])
        ai = AdvanceAiService(self.game)
        self.assertTrue(all(ai.listing(0, slot)[1] for slot, _name, _empty in ai.scripts(0)))

    def test_pictures_text_and_sound(self):
        for kind, count in (("characters", 278), ("monsters", 362), ("tilesets", 34), ("backgrounds", 22), ("effects", 105)):
            found = list(self.game.pictures(kind))
            self.assertEqual((len(found), len({p.key for p in found})), (count, count), kind)
            for p in found[::7]:
                self.assertTrue(p.make().getbbox() or p.name == "Nothing", p.key)
        self.assertEqual(len(self.game.texts()["All text"]()), 6287)
        songs = {s["number"]: s for s in self.game.songs}
        self.assertEqual((songs[154]["title"], songs[186]["title"]), ("Welcome to Our Town!", "BGM_CHOCOBO2"))
        self.assertEqual(songs[154]["make"]()[:4], b"MThd")
        self.assertEqual(self.game.samples[0]["make"]()[:4], b"RIFF")

    @unittest.skipUnless(SNES, "set FF4_SNES_ROM to your Final Fantasy IV .sfc")
    def test_beside_the_cartridge(self):
        both = Comparison(sides(load(SNES))[0], sides(load(ROM))[0])
        found = {}
        for table in ("levels", "learned", "world_encounters", "formations", "chests", "map_headers", "characters"):
            pairs = [both.check_row(table, p) for p in both.table(table) if p.a is not None and p.b is not None]
            found[table] = len(pairs), sum(p.state == "different" for p in pairs)
        self.assertEqual(found, {"levels": (832, 0), "learned": (107, 0), "world_encounters": (81, 0), "formations": (512, 4), "chests": (390, 13), "map_headers": (306, 0), "characters": (14, 3)})
        self.assertEqual(sum(p.a is not None and p.b is not None for p in both.pictures("maps")), 309)


if __name__ == "__main__":
    unittest.main()
