"""Final Fantasy IV for the WonderSwan Color. The synthetic tests need no game file. The retail tests read your own file: set
``FF4_WSC_ROM`` (Japan)."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ffd import titles
from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.titles.ff4wsc.data import KEY, WORLDS, game_of
from ffd.titles.ff4wsc.scripts import BY_MAP, WscAiService, WscEventService
from ffd.titles.ff4wsc.tables import SOURCE, TABLES, WscTables
from ffd.titles.ffsentinel import load_json

ROM = os.environ.get("FF4_WSC_ROM")


class DetectionTests(unittest.TestCase):
    def test_another_file_of_the_same_size_is_not_taken(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "game.wsc"
            path.write_bytes(bytes(0x400000))
            self.assertIsNone(titles.open_title(path))


class SchemaTests(unittest.TestCase):
    schema = load_json("data/ff4_wsc.json")

    def test_the_browser_joins_tables_that_exist(self):
        for key, joined in SOURCE.items():
            self.assertIn(key, TABLES)
            for table in joined:
                self.assertIn(table, self.schema["tables"], key)
        for key, (_label, columns) in TABLES.items():
            self.assertEqual(len(columns), len(set(columns)), key)

    def test_tables_without_a_game(self):
        self.assertFalse(WscTables().available())
        self.assertIn("monster_speed", WscTables().meaning("monsters", "fastest"))
        self.assertEqual(WscTables().byte_map("monsters")["fastest"], [20])

    def test_the_edition_has_a_card_with_a_patch(self):
        kinds = [f.kind for card in sources.CARDS if card.edition == KEY for f in card.fields]
        self.assertEqual(kinds, ["title", "patch"])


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
                edition = editions.BY_KEY[KEY]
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


@unittest.skipUnless(ROM, "set FF4_WSC_ROM to your Final Fantasy IV .wsc (Japan)")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = FFData()
        sources.add(cls.data, ROM)
        cls.game = game_of(cls.data, KEY)

    def test_the_cartridge_is_known(self):
        title = titles.open_title(ROM)
        self.assertEqual((title.key, title.version, self.game.version), (KEY, "Japan", "WonderSwan Color, Japan"))

    def test_tables(self):
        tables = self.game.tables
        for key in tables.specs:
            rows = tables.rows(key)
            self.assertEqual(len(rows), len({row.id for row in rows}), key)
            for row in rows:
                for label, table, number in row.links:
                    self.assertIsNotNone(tables.row(table, number), (key, row.id, label))
            self.assertTrue(tables.export(key, "csv"))
            if rows[0].body:
                self.assertEqual(tables.unread_bytes(key), [], key)
        self.assertEqual([len(tables.rows(k)) for k in ("monsters", "formations", "items", "spells", "members", "shops", "chests", "map_headers")], [224, 512, 252, 176, 15, 40, 413, 347])
        self.assertEqual((tables.row("monsters", 0).name, tables.row("monsters", 0).fields["hp"]), ("ゴブリン", 6))

    def test_maps(self):
        game = self.game
        self.assertEqual((len(game.map_numbers), len(WORLDS)), (350, 3))
        self.assertEqual((game.place(5), game.place(6), game.place(1000)), ("バロンじょう", "バロンじょう, 1かい", "Overworld (ちじょう)"))
        for number in (1000, 1002, 5, 6, 30, 299):
            image, tile = game.map_image(number)
            for kind, items in game.objects(number).items():
                for item in items:
                    self.assertTrue(item["x"] * tile < image.width and item["y"] * tile < image.height, (number, kind, item))
                    self.assertTrue(game.line(kind, item))
            self.assertTrue(game.notes(number))
        doors = {d["map"] for n in game.map_numbers for d in game.objects(n)["exits"]}
        self.assertEqual({m for m in doors if m not in game.headers and m not in WORLDS}, set())

    def test_scripts(self):
        events = WscEventService(self.game)
        first = events.events(BY_MAP, 6)["events"]
        self.assertEqual(len(first), 2)
        self.assertTrue(self.game.starts(self.game.objects(6)["triggers"][0], first[0]["summary"]))
        for group, _pack, number in events.maps():
            for event in events.events(group, number)["events"]:
                self.assertTrue(event["summary"] and event["scripts"], (group, number))
                events.packets(event["scripts"])
        self.assertTrue(events.usage_index()["op", 0x6E])
        ai = WscAiService(self.game)
        self.assertTrue(all(ai.listing(0, slot)[1] for slot, _name, _empty in ai.scripts(0)))

    def test_pictures_text_and_sound(self):
        for kind, count in (("characters", 218), ("monsters", 224), ("tilesets", 30), ("backgrounds", 21), ("effects", 64)):
            found = list(self.game.pictures(kind))
            self.assertEqual((len(found), len({p.key for p in found})), (count, count), kind)
            for p in found[::9]:
                self.assertTrue(p.make().size[0] > 0, p.key)
        self.assertEqual(len(self.game.texts()["All text"]()), 1541)
        self.assertEqual(self.game.texts()["Names: places"]()[36], "バロンじょう")
        songs = self.game.songs
        self.assertEqual((len(songs), songs[-1]["make"]()[:4], self.game.samples[0]["make"]()[:4]), (207, b"MThd", b"RIFF"))

    def test_a_patched_copy_is_read(self):
        with tempfile.TemporaryDirectory() as folder:
            patch = Path(folder) / "hack.ips"
            patch.write_bytes(b"PATCH" + (0xF08AB).to_bytes(3, "big") + b"\x00\x02\x0f\x27" + b"EOF")          # the first monster's HP: 9,999
            data = FFData()
            sources.add_all(data, [patch, ROM])
            game = titles.noted(data, KEY, game_of(data, KEY))
            self.assertEqual((game.tables.row("monsters", 0).fields["hp"], game.version), (9999, "WonderSwan Color, Japan, patched with hack.ips"))
            self.assertEqual(sources.state(data, sources.BY_KEY["title", KEY]).path, ROM)
            sources.remove(data, sources.BY_KEY["patch", KEY])
            self.assertEqual(game_of(data, KEY).tables.row("monsters", 0).fields["hp"], 6)


if __name__ == "__main__":
    unittest.main()
