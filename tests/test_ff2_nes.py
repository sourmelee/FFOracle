"""Final Fantasy II for the Famicom. The synthetic tests need no game file. The retail tests read your own files: set ``FF2_NES_ROM``
(Japan), and ``FF2_NES_USA_ROM`` (the unreleased American version) for the English beside the Japanese."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ffd import titles
from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.titles.ff2nes import export
from ffd.titles.ff2nes.data import KEY, NAMES, WORLD, Ff2Game, clean, game_of
from ffd.titles.ff2nes.scripts import BY_MAP, PEOPLE, SCENES, Ff2AiService, Ff2EventService
from ffd.titles.ff2nes.tables import HIDDEN, MEANING, OWN_BYTES, SOURCE, TABLES, Ff2Tables
from ffd.titles.ffsentinel import load_json

ROM, USA = os.environ.get("FF2_NES_ROM"), os.environ.get("FF2_NES_USA_ROM")


class DetectionTests(unittest.TestCase):
    def test_another_game_of_the_same_size_is_not_taken(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "game.nes"
            path.write_bytes(b"NES\x1a" + bytes(12) + bytes(0x40000))
            self.assertIsNone(titles.open_title(path))

    def test_the_edition_has_a_card_with_a_patch_and_the_american_version(self):
        fields = [(f.kind, f.key, f.optional) for card in sources.CARDS if card.edition == KEY for f in card.fields]
        self.assertEqual(fields, [("title", KEY, False), ("patch", KEY, True), ("title", NAMES, True)])


class SchemaTests(unittest.TestCase):
    schema = load_json("data/ff2_nes.json")

    def test_the_browser_joins_tables_that_exist(self):
        self.assertEqual(set(SOURCE), set(TABLES))
        for key, joined in SOURCE.items():
            for table in joined:
                self.assertIn(table, self.schema["tables"], key)
        for key, (_label, columns) in TABLES.items():
            self.assertEqual(len(columns), len(set(columns)), key)

    def test_what_is_explained_is_a_table_of_the_browser(self):
        self.assertEqual({key for key, _field in MEANING} - set(TABLES), set())
        self.assertEqual((set(OWN_BYTES) | HIDDEN) - set(TABLES), set())

    def test_tables_without_a_game(self):
        self.assertFalse(Ff2Tables().available())
        self.assertIn("0C:B41F", Ff2Tables().meaning("spells", "power"))

    def test_what_a_blow_leaves_behind(self):
        touch = Ff2Tables().touch
        self.assertEqual([str(touch(v)) for v in (0x00, 0x05, 0x06, 0x04)], ["0", "5 (poison)", "6 (venom)", "4 (HP drawn)"])

    def test_names_lose_their_marks(self):
        self.assertEqual(clean("<73>ブロードソード (<D1>Short)"), "ブロードソード (Short)")

    def test_edge_squares_join_to_strips(self):
        ring = [(x, y, "world") for y in range(4) for x in range(4) if x in (0, 3) or y in (0, 3)]
        strips = Ff2Game._edges(ring)
        self.assertEqual([(s["x"], s["y"], s["wide"], s["high"]) for s in strips], [(0, 0, 4, 1), (0, 1, 1, 2), (3, 1, 1, 2), (0, 3, 4, 1)])
        self.assertEqual(sum(s["wide"] * s["high"] for s in strips), len(ring))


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
                self.assertIn("Load a Final Fantasy II cartridge", app.open_view(registry.BY_KEY["data"].other[edition.family][0].cls).note.cget("text"))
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


@unittest.skipUnless(ROM, "set FF2_NES_ROM to your Final Fantasy II .nes (Japan)")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = game_of(load(ROM), KEY)

    def test_the_cartridge_is_known(self):
        title = titles.open_title(ROM)
        self.assertEqual((title.key, title.version, self.game.version), (KEY, "Japan", "Famicom, Japan"))

    def test_tables(self):
        tables = self.game.tables
        for key, spec in tables.specs.items():
            rows = tables.rows(key)
            self.assertEqual(len(rows), len({row.id for row in rows}), key)
            self.assertEqual([c for c in spec.columns if c not in rows[0].fields], [], key)
            self.assertEqual([f for f in rows[0].fields if not tables.meaning(key, f)], [], key)
            for row in rows:
                for label, table, number in row.links:
                    self.assertIsNotNone(tables.row(table, number), (key, row.id, label))
            self.assertTrue(tables.export(key, "csv"))
            self.assertEqual(tables.unread_bytes(key), [], key)
        self.assertEqual({k: len(tables.rows(k)) for k in tables.specs}, {"monsters": 128, "formations": 128, "encounters": 116, "items": 255, "weapons": 64, "armour": 41, "spells": 70, "uses": 135,
                                                                          "acts": 58, "rewards": 60, "party": 9, "shops": 32, "chests": 256, "map_headers": 256})
        hornet = tables.row("monsters", 2)
        self.assertEqual((hornet.name, hornet.fields["hp"], hornet.fields["attack"], hornet.fields["rank"]), ("ホーネット", 6, 4, 1))
        self.assertEqual([price for _thing, price in tables.wares(1)], [50, 80, 20, 50])
        self.assertEqual(sum(chance for _act, chance in tables.acts(1)), 100)
        gil = [tables.row("chests", n).fields["holds"] for n in range(208, 221)]                 # not the potions that stand in the list of things
        self.assertEqual((gil[0], gil[2], gil[9], self.game.chest(208)), ("1000 gil", "2000 gil", "1 gil", "1000 gil"))
        self.assertNotIn(208, tables.row("items", 16).fields["in_chests"])

    def test_maps(self):
        game = self.game
        self.assertEqual((len(game.map_numbers), len(game.on_world)), (257, 22))
        self.assertEqual((game.place(5), game.place(17), game.place(WORLD), game.map_label(5)), ("Altair", "in Altair", "World", "5  Altair"))
        for number in (WORLD, 5, 14, 65, 215, 255):
            image, tile = game.map_image(number)
            for kind, items in game.objects(number).items():
                for item in items:
                    self.assertTrue((item["x"] + item.get("wide", 1)) * tile <= image.width and (item["y"] + item.get("high", 1)) * tile <= image.height, (number, kind, item))
                    self.assertTrue(game.line(kind, item))
            self.assertTrue(game.notes(number))
        self.assertTrue(all(0 < e["map"] < 256 for n in game.map_numbers for e in game.objects(n)["exits"] if "map" in e))
        self.assertTrue(all(0 <= game.fights(n)[2] < 16 for n in range(256)))
        self.assertEqual(sum(map(game.sealed, range(256))), 95)

    def test_people_and_scenes(self):
        events = Ff2EventService(self.game)
        person = next(p for p in self.game.objects(5)["people"])
        self.assertTrue(any(self.game.starts(person, e["summary"]) for e in events.events(BY_MAP, 5)["events"]))
        for group, _pack, number in events.maps():
            for event in events.events(group, number)["events"]:
                self.assertTrue(event["summary"], (group, number))
                events.packets(event["scripts"])
        for scene in range(26):
            group, number, index = events.place_of(scene)
            self.assertEqual((group, events.events(group, number)["events"][index]["event_id"]), (SCENES, scene))
        usage = events.usage_index()
        self.assertIn((PEOPLE, 0, 0x1B, 0), usage["event", 8])                           # speaking to person 1B starts scene 08
        self.assertTrue(usage["op", 0xF3])
        text = "\n".join(line for _op, line, _links in self.game.people.record(0x39))
        self.assertIn("scene 09", text)                                                   # what follows the showing of a thing
        ai = Ff2AiService(self.game)
        self.assertTrue(all(ai.listing(0, slot)[1] for slot, _name, _empty in ai.scripts(0)))

    def test_pictures_text_and_sound(self):
        for kind, count in (("characters", 118), ("monsters", 128), ("tilesets", 32), ("backgrounds", 16), ("effects", 57)):
            found = list(self.game.pictures(kind))
            self.assertEqual((len(found), len({p.key for p in found})), (count, count), kind)
            for p in found[::5]:
                self.assertTrue(p.make().getbbox(), p.key)
        for table in ("monsters", "party", "weapons", "spells"):
            keys = {kind: {p.key for p in self.game.pictures(kind)} for kind in ("monsters", "characters", "effects")}
            named = [self.game.picture_of(table, row) for row in self.game.tables.rows(table)]
            missing = [at for at in named if at and at[1] not in keys[at[0]]]
            self.assertEqual([at for at in missing if table != "spells"], [])             # a spell may be a show without tiles of its own
        self.assertEqual(len(self.game.texts()["All text"]()), 1241)
        songs = self.game.songs
        self.assertEqual((len(songs), songs[1]["make"]()[:4]), (31, b"MThd"))
        self.assertEqual((len(self.game.samples), self.game.samples[4]["make"]()[:4]), (29, b"RIFF"))

    def test_export(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertGreater(export.export(self.game, Path(folder), ["tables", "text", "scripts"]), 40)
            self.assertIn("scene 19", (Path(folder) / "events" / "scenes.txt").read_text(encoding="utf-8"))

    @unittest.skipUnless(USA, "set FF2_NES_USA_ROM to the unreleased American version of Final Fantasy II")
    def test_the_american_version_gives_english_beside_the_japanese(self):
        for order in ((ROM, USA), (USA, ROM)):
            data = load(*order)
            game = game_of(data, KEY)
            self.assertEqual(game.version, "Famicom, Japan, English beside the Japanese")
            self.assertEqual((game.item(0x31), game.tables.row("monsters", 2).name, game.tables.row("monsters", 2).jp), ("バックラー (Leather [shield])", "Hornet", "ホーネット"))
            self.assertIs(game, game_of(data, KEY))
            sources.remove(data, sources.BY_KEY["title", NAMES])
            self.assertEqual(game_of(data, KEY).item(0x31), "バックラー")


if __name__ == "__main__":
    unittest.main()
