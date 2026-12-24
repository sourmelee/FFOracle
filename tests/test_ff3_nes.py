"""Final Fantasy III for the Famicom. The synthetic tests need no game file. The retail tests read your own files: set ``FF3_NES_ROM``
(Japan), and ``FF3_NES_PATCH`` (a translation as .ips or in a .zip) for the English beside the Japanese."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ffd import titles
from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.titles.ff3nes.data import KEY, WORLDS, clean, game_of
from ffd.titles.ff3nes.scripts import BY_MAP, BY_NUMBER, Ff3AiService, Ff3EventService
from ffd.titles.ff3nes.tables import MEANING, OWN_BYTES, SOURCE, TABLES, Ff3Tables
from ffd.titles.ffsentinel import load_json

ROM, PATCH = os.environ.get("FF3_NES_ROM"), os.environ.get("FF3_NES_PATCH")


class DetectionTests(unittest.TestCase):
    def test_another_game_of_the_same_size_is_not_taken(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "game.nes"
            path.write_bytes(b"NES\x1a" + bytes(12) + bytes(0x80000))
            self.assertIsNone(titles.open_title(path))
            path.write_bytes(b"NES\x1a" + bytes(12) + bytes(0x40000))
            self.assertIsNone(titles.open_title(path))


class SchemaTests(unittest.TestCase):
    schema = load_json("data/ff3_nes.json")

    def test_the_browser_joins_tables_that_exist(self):
        for key, joined in SOURCE.items():
            self.assertIn(key, TABLES)
            for table in joined:
                self.assertIn(table, self.schema["tables"], key)
        for key, columns in TABLES.items():
            self.assertTrue(key in SOURCE or key in ("shops", "chests"), key)
            self.assertEqual(len(columns[1]), len(set(columns[1])), key)

    def test_what_is_explained_is_a_table_of_the_browser(self):
        self.assertEqual({key for key, _field in MEANING} - set(TABLES), set())
        self.assertEqual(set(OWN_BYTES) - set(TABLES), set())

    def test_tables_without_a_game(self):
        self.assertFalse(Ff3Tables().available())
        self.assertIn("31:A52F", Ff3Tables().meaning("monsters", "level"))

    def test_names_lose_their_marks(self):
        self.assertEqual(clean("<14 0B>カズス (<14 0A>Kazus)"), "カズス (Kazus)")
        self.assertEqual(clean("<64>ひりゅうのつめ"), "ひりゅうのつめ")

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
                self.assertIn("Load a Final Fantasy III cartridge", app.open_view(registry.BY_KEY["data"].other[edition.family][0].cls).note.cget("text"))
                self.assertNotIn(edition.family, registry.BY_KEY["compare"].other)
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


def load(*paths):
    data = FFData()
    for path in paths:
        sources.add(data, path)
    return data


@unittest.skipUnless(ROM, "set FF3_NES_ROM to your Final Fantasy III .nes (Japan)")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = game_of(load(ROM), KEY)

    def test_the_cartridge_is_known(self):
        title = titles.open_title(ROM)
        self.assertEqual((title.key, title.version, self.game.version), (KEY, "Japan", "Famicom, Japan"))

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
        self.assertEqual([len(tables.rows(k)) for k in ("monsters", "formations", "encounters", "items", "spells", "jobs", "levels", "growth")], [231, 512, 256, 256, 115, 22, 98, 2156])
        goblin = tables.row("monsters", 0)
        self.assertEqual((goblin.name, goblin.fields["level"], goblin.fields["hp"], goblin.fields["exp"], goblin.fields["gil"]), ("ゴブリン", 1, 5, 16, 3))
        self.assertEqual(tables.row("jobs", 0).fields["commands"][0], "fight")
        self.assertEqual({row.fields["kind"] for row in tables.rows("shops")}, {"inn", "weapons", "armour", "things", "magic"})

    def test_maps(self):
        game = self.game
        self.assertEqual((len(game.map_numbers), len(WORLDS), len(game.regions)), (456, 4, 285))
        self.assertEqual((game.place(10), game.place(11), game.place(512)), ("カズス", "in カズス", "Floating continent"))
        for number in (512, 514, 10, 111, 300):
            image, tile = game.map_image(number)
            for kind, items in game.objects(number).items():
                for item in items:
                    self.assertTrue(item["x"] * tile < image.width and item["y"] * tile < image.height, (number, kind, item))
                    self.assertTrue(game.line(kind, item))
            self.assertTrue(game.notes(number))
        doors = [d["map"] for n in game.map_numbers for d in game.objects(n)["exits"] if "map" in d]
        self.assertEqual([d["map"] for d in game.objects(10)["exits"] if d["what"] == "door"], [14, 12, 11, 15, 16, 17])
        self.assertTrue(all(0 <= m < 512 for m in doors))
        self.assertEqual(game.notes(10)[2:4], ["music: song 12 while flag 18 clear", "  else song 5"])

    def test_scripts(self):
        events = Ff3EventService(self.game)
        person = events.events(BY_MAP, 10)["events"][0]
        self.assertEqual((person["event_id"], person["scripts"][0][1]), (0x1F, "always: scene 1"))
        self.assertTrue(self.game.starts(self.game.objects(10)["people"][0], person["summary"]))
        for group, _pack, number in events.maps():
            for event in events.events(group, number)["events"]:
                self.assertTrue(event["summary"], (group, number))
                events.packets(event["scripts"])
        group, number, index = events.place_of(118)
        self.assertEqual((group, events.events(group, number)["events"][index]["event_id"]), (BY_NUMBER, 118))
        self.assertTrue(events.usage_index()["event", 118])
        ai = Ff3AiService(self.game)
        self.assertTrue(all(ai.listing(0, slot)[1] for slot, _name, _empty in ai.scripts(0)))

    def test_pictures_text_and_sound(self):
        for kind, count in (("characters", 230), ("monsters", 231), ("tilesets", 46), ("backgrounds", 24), ("effects", 0)):
            found = list(self.game.pictures(kind))
            self.assertEqual((len(found), len({p.key for p in found})), (count, count), kind)
            for p in found[::9]:
                self.assertTrue(p.make().getbbox() or p.key.startswith("figure"), p.key)      # some things on maps have an empty picture
        self.assertEqual(len(self.game.texts()["All text"]()), 1712)
        songs = self.game.songs
        self.assertEqual((len(songs), songs[32]["where"][0], songs[1]["make"]()[:4]), (65, "battles", b"MThd"))
        self.assertEqual((len(self.game.samples), self.game.samples[5]["make"]()[:4]), (97, b"RIFF"))

    @unittest.skipUnless(PATCH, "set FF3_NES_PATCH to a translation patch of Final Fantasy III")
    def test_a_translation_gives_english_beside_the_japanese(self):
        data = load(ROM, PATCH)
        game = titles.noted(data, KEY, game_of(data, KEY))
        self.assertEqual(game.version, "Famicom, Japan, English beside the Japanese")
        self.assertEqual((game.place(10), game.tables.row("monsters", 0).name, game.tables.row("monsters", 0).jp), ("カズス (Kazus)", "Goblin", "ゴブリン"))
        self.assertEqual(game.tables.row("monsters", 0).fields["hp"], 5)
        title, patch = (sources.state(data, sources.BY_KEY[kind, KEY]) for kind in ("title", "patch"))
        self.assertEqual((title.path, patch.path), (ROM, PATCH))
        self.assertNotEqual(data.titles[KEY].path, ROM)
        self.assertEqual(Path(ROM).read_bytes(), Path(data.titles[KEY].base.path).read_bytes())
        sources.remove(data, sources.BY_KEY["patch", KEY])
        self.assertEqual((data.titles[KEY].path, game_of(data, KEY).place(10)), (ROM, "カズス"))


if __name__ == "__main__":
    unittest.main()
