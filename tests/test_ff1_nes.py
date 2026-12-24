"""Final Fantasy for the Famicom and the NES. The synthetic tests need no game file. The retail tests read your own files: set
``FF1_NES_ROM`` (Japan), ``FF1_NES_USA_ROM`` (USA) for the English beside the Japanese, and ``FF12_NES_ROM`` (Final Fantasy I, II)."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ffd import titles
from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.titles.ff1nes import export
from ffd.titles.ff1nes.data import KEY, MAPS, NAMES, PLACES, WITHIN, WORLD, Ff1Game, game_of, words
from ffd.titles.ff1nes.scripts import BY_MAP, COUNT, PEOPLE, Ff1AiService, Ff1EventService
from ffd.titles.ff1nes.tables import HIDDEN, MEANING, OWN_BYTES, SOURCE, TABLES, Ff1Tables
from ffd.titles.ffsentinel import load_json

ROM, USA, BOTH = (os.environ.get(name) for name in ("FF1_NES_ROM", "FF1_NES_USA_ROM", "FF12_NES_ROM"))


class DetectionTests(unittest.TestCase):
    def test_another_game_of_the_same_size_is_not_taken(self):
        with tempfile.TemporaryDirectory() as folder:
            for size in (0x40000, 0x80000):
                path = Path(folder) / f"game{size}.nes"
                path.write_bytes(b"NES\x1a" + bytes(12) + bytes(size))
                self.assertIsNone(titles.open_title(path))

    def test_the_edition_has_a_card_with_a_patch_and_the_american_version(self):
        fields = [(f.kind, f.key, f.optional) for card in sources.CARDS if card.edition == KEY for f in card.fields]
        self.assertEqual(fields, [("title", KEY, False), ("patch", KEY, True), ("title", NAMES, True)])

    def test_which_files_fit_beside_a_cartridge(self):
        title = lambda version, also=(): mock.Mock(key="ff1-nes", version=version, also=also)
        self.assertTrue(titles.fits(NAMES, title("USA")))
        self.assertFalse(titles.fits(NAMES, title("Japan, Rev B")))
        self.assertFalse(titles.fits("ff2-nes", title("Japan, Rev B")))
        self.assertTrue(titles.fits("ff2-nes", title("Japan, Final Fantasy I, II", ("ff2-nes",))))


class SchemaTests(unittest.TestCase):
    schema = load_json("data/ff1_nes.json")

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
        self.assertFalse(Ff1Tables().available())
        self.assertIn("0C:B35C", Ff1Tables().meaning("spells", "power"))
        self.assertEqual(Ff1Tables().byte_map("monsters")["hp"], [4, 5])

    def test_codes_of_a_text_in_words(self):
        american, japanese = mock.Mock(latin=True), mock.Mock(latin=False)
        self.assertEqual(words(american, "Iron  <DA>", str), "Iron   [armour]")
        self.assertEqual(words(japanese, "<10 00> <02 05> <02>", lambda n: f"thing {n}"), "[member 1: name] thing 5 [thing]")

    def test_places_do_not_overlap(self):
        inside = [n for first, last in WITHIN for n in range(first, last + 1)]
        self.assertEqual(len(inside), len(set(inside)))
        self.assertTrue(max(inside) < MAPS and max(PLACES) < 32)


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
                self.assertIn("Load a Final Fantasy cartridge", app.open_view(registry.BY_KEY["data"].other[edition.family][0].cls).note.cget("text"))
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


@unittest.skipUnless(ROM, "set FF1_NES_ROM to your Final Fantasy .nes (Japan)")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = game_of(load(ROM), KEY)

    def test_the_cartridge_is_known(self):
        title = titles.open_title(ROM)
        self.assertEqual(title.key, KEY)
        self.assertTrue(title.version.startswith("Japan, Rev"))

    def check_tables(self, game):
        tables = game.tables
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
        self.assertEqual({k: len(tables.rows(k)) for k in tables.specs}, {"monsters": 128, "formations": 128, "encounters": 128, "items": 251, "weapons": 40, "armour": 40, "spells": 92, "acts": 44, "classes": 12,
                                                                          "levels": 294, "shops": 59, "chests": 256, "map_headers": MAPS})
        imp = tables.row("monsters", 0)
        self.assertEqual([imp.fields[k] for k in ("hp", "damage", "experience", "gil")], [8, 4, 6, 6])
        self.assertEqual(tables.row("weapons", 39).fields["worn_by"], "every class")
        self.assertEqual(tables.row("levels", 0).fields["experience"], 40)

    def test_tables(self):
        self.check_tables(self.game)

    def test_maps(self):
        game = self.game
        self.assertEqual((len(game.map_numbers), len(game.on_world), len(game.regions)), (62, 30, MAPS))
        self.assertEqual((game.place(0), game.place(24), game.place(52), game.map_label(WORLD)), ("Coneria", "Coneria Castle, part 2", "Temple of Fiends, 2000 years ago, part 1", "World"))
        self.assertTrue(all(game.place(n) for n in game.map_numbers))
        self.assertEqual(len(game.wild), 41)
        for number in (WORLD, 1, 12, 32, 49, 60):
            image, tile = game.map_image(number)
            for kind, items in game.objects(number).items():
                for item in items:
                    self.assertTrue((item["x"] + item.get("wide", 1)) * tile <= image.width and (item["y"] + item.get("high", 1)) * tile <= image.height, (number, kind, item))
                    self.assertTrue(game.line(kind, item))
            self.assertTrue(game.notes(number))
        self.assertTrue(all(e["map"] < MAPS for n in game.map_numbers for e in game.objects(n)["exits"] if "map" in e))

    def test_people(self):
        events = Ff1EventService(self.game)
        person = self.game.objects(1)["people"][0]
        self.assertTrue(any(self.game.starts(person, e["summary"]) for e in events.events(BY_MAP, 1)["events"]))
        self.assertEqual(sum(len(events.events(group, number)["events"]) for group, _pack, number in events.maps() if group == PEOPLE), COUNT)
        for group, _pack, number in events.maps():
            for event in events.events(group, number)["events"]:
                self.assertTrue(event["summary"], (group, number))
                events.packets(event["scripts"])
        usage = events.usage_index()
        self.assertIn((PEOPLE, 0, 4, 2), usage["formations", 126])                       # person 04 begins a battle
        self.assertTrue(usage["items", 5] and usage["shops", 1])
        ai = Ff1AiService(self.game)
        self.assertTrue(all(ai.listing(0, slot)[1] for slot, _name, _empty in ai.scripts(0)))

    def test_pictures_text_and_sound(self):
        for kind, count in (("characters", 93), ("monsters", 128), ("tilesets", 10), ("backgrounds", 16), ("effects", 59)):
            found = list(self.game.pictures(kind))
            self.assertEqual((len(found), len({p.key for p in found})), (count, count), kind)
            for p in found[::5]:
                self.assertTrue(p.make().getbbox(), p.key)
        for table in ("monsters", "classes", "weapons", "spells"):
            keys = {kind: {p.key for p in self.game.pictures(kind)} for kind in ("monsters", "characters", "effects")}
            named = [self.game.picture_of(table, row) for row in self.game.tables.rows(table)]
            self.assertEqual([at for at in named if at and at[1] not in keys[at[0]]], [])
        self.assertEqual(len(self.game.texts()["All text"]()), 871)
        songs = self.game.songs
        self.assertEqual((len(songs), songs[0]["make"]()[:4]), (24, b"MThd"))
        self.assertEqual((len(self.game.samples), self.game.samples[1]["make"]()[:4]), (3, b"RIFF"))

    def test_export(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertGreater(export.export(self.game, Path(folder), ["tables", "text", "scripts"]), 40)

    @unittest.skipUnless(USA, "set FF1_NES_USA_ROM to your American Final Fantasy")
    def test_the_american_version_gives_english_beside_the_japanese(self):
        for order in ((ROM, USA), (USA, ROM)):
            data = load(*order)
            game = game_of(data, KEY)
            self.assertTrue(game.version.endswith("English beside the Japanese"))
            self.assertEqual((game.item(0x1D), game.tables.row("monsters", 0).name, game.tables.row("monsters", 0).jp), ("ナイフ (Small [knife])", "IMP", "ゴブリン"))
            self.assertIs(game, game_of(data, KEY))
            sources.remove(data, sources.BY_KEY["title", NAMES])
            self.assertEqual(game_of(data, KEY).item(0x1D), "ナイフ")

    @unittest.skipUnless(USA, "set FF1_NES_USA_ROM to your American Final Fantasy")
    def test_the_american_version_by_itself(self):
        data = load(USA)
        game = game_of(data, KEY)
        self.assertEqual((game.version, game.item(0x1D), sorted(data.titles)), ("Famicom / NES, USA", "Small [knife]", [KEY]))
        self.check_tables(game)
        self.assertEqual(len(game.tables.row("formations", 14).fields["monsters"]), 3)    # the Japanese one has a fourth
        self.assertEqual(len(self.game.tables.row("formations", 14).fields["monsters"]), 4)

    @unittest.skipUnless(BOTH, "set FF12_NES_ROM to your Final Fantasy I, II")
    def test_one_cartridge_for_two_games(self):
        from ffd.titles.ff2nes.data import game_of as second
        data = load(BOTH)
        self.assertEqual(sorted(data.titles), ["ff1-nes", "ff2-nes"])
        self.assertEqual((game_of(data, KEY).item(0x1D), second(data, "ff2-nes").tables.row("monsters", 2).name), ("ナイフ", "ホーネット"))
        data = FFData()
        self.assertEqual(sources.add(data, BOTH, sources.BY_KEY["title", "ff2-nes"]).key, "ff2-nes")
        self.assertEqual(sorted(data.titles), ["ff2-nes"])


if __name__ == "__main__":
    unittest.main()
