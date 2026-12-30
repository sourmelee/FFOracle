"""Final Fantasy IV for SNES and PlayStation. The synthetic tests need no game file. The retail tests read your own cartridges: set ``FF4_SNES_ROM``
(Japan), ``FF4_SNES_EASY_ROM`` (Easy Type) and ``FF4_SNES_USA_ROM`` (sold as Final Fantasy II, either revision), and your disc:
``FF4_PSX_DISC`` (Final Fantasy IV of Final Fantasy Chronicles, .chd)."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ffd import titles
from ffd.comparison.editions import Comparison, sides
from ffd.data.ffdata import FFData
from ffd.titles import rom_common
from ffd.titles.ff4rom.data import MAPS, WORLD, RomGame, flags_text, game_of
from ffd.titles.ff4rom.scripts import BY_MAP, BY_NUMBER, RomAiService, RomEventService
from ffd.titles.ff4rom.tables import REFERENCES, SOURCE, RomTables
from ffd.titles.ffsentinel import load_json, picture_names

ROMS = {"japan": os.environ.get("FF4_SNES_ROM"), "easy": os.environ.get("FF4_SNES_EASY_ROM"), "usa": os.environ.get("FF4_SNES_USA_ROM"), "disc": os.environ.get("FF4_PSX_DISC")}


def cartridge(name=b"FINAL FANTASY 4", size=0x100000) -> bytearray:
    raw = bytearray(size)
    raw[0x7FC0:0x7FD5] = name.ljust(21)
    return raw


class Files(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "game.bin"

    def write(self, raw):
        self.path.write_bytes(raw)
        return self.path


class DetectionTests(Files):
    def test_every_version_is_known_by_its_name(self):
        for name, version in ((b"FINAL FANTASY 4", "Japan"), (b"FINAL FANTASY 4 EASY", "Japan, Easy Type"), (b"FINAL FANTASY II", "USA 1.0"), (b"FINAL FANTASY 2", "USA, revision 1")):
            for copier in (b"", bytes(0x200)):
                found = titles.open_title(self.write(copier + cartridge(name)))
                self.assertEqual((found.key, found.version), ("ff4-snes", version))
                self.assertTrue(RomGame("ff4-snes", self.path).version.endswith(version.replace("USA", "USA (Final Fantasy II)")), version)

    def test_the_disc_is_known_by_its_files(self):
        self.assertEqual(titles.identify(["SYSTEM.CNF", *titles.MARKERS["ff4-psx"]]), "ff4-psx")
        self.assertIsNone(titles.identify(titles.MARKERS["ff4-psx"][1:]))

    def test_other_files_are_refused(self):
        self.assertIsNone(titles.open_title(self.write(cartridge(size=0x200000))))
        self.assertIsNone(titles.open_title(self.write(cartridge(b"FINAL FANTASY 5"))))


class SchemaTests(unittest.TestCase):
    def test_fields_stay_in_their_records_and_name_what_exists(self):
        schema, specs = load_json("schemas/ff4_snes.json"), RomTables().specs
        for name, table in schema["tables"].items():
            names = [f["name"] for f in table.get("fields", ())]
            self.assertEqual(len(names), len(set(names)), name)
            for field in table.get("fields", ()):
                self.assertLessEqual(field["at"] + int(field["type"][1:]) // 8, table["record"], (name, field["name"]))
                self.assertTrue(field.get("bits", "element") in schema["bitsets"], (name, field["name"]))
                self.assertTrue(not isinstance(field.get("words"), str) or field["words"] in schema["words"], (name, field["name"]))
        self.assertTrue(set(REFERENCES.values()) <= set(specs))
        self.assertEqual({source for key in specs for source in SOURCE.get(key, (key,))} - set(schema["tables"]), set())

    def test_every_picture_of_the_maps_has_a_name(self):
        names = picture_names("ff4")
        self.assertEqual(sorted(map(int, names["field_pictures"])), list(range(14, 0x6B)))
        self.assertEqual(len(names["backgrounds"]), 17)

    def test_conditions_in_words(self):
        self.assertEqual((flags_text([], []), flags_text([3], []), flags_text([3, 4], [5])), ("always", "flags 3 on", "flags 3, 4 on and flags 5 off"))


class ScriptTests(Files):
    """A cartridge with one map, one person, one chest, one door and three scripts, read by the real reader."""

    def setUp(self):
        super().setUp()
        raw = cartridge()

        def put(at, *values):
            raw[at:at + len(values)] = bytes(values)
        for k in range(1, 384):
            put(0xA8200 + 2 * k, 15, 0)                    # only map 0 has points
        put(0xA8500, 2, 3, 0xFE, 0x80, 5, 4, 5, 0, 6, 7, 8, 9, 0xFF, 1, 0)
        put(0xA8004, 0x9A, 1)                              # no world leads anywhere
        put(0x98300, 1, 3, 4, 0)                           # person 1; its list: script 17 when flag 9 is on, else 16
        put(0x99C00, 9, 0xFF, 17, 0xFF, 16)
        put(0x97460, 0xFE, 9, 0xFF, 18, 0xFF, 16)
        for number, start in ((16, 0), (17, 4), (18, 8)):
            put(0x90000 + 2 * number, start, 0)
        put(0x90200, 0xE0, 5, 0xFF, 0, 0xEC, 7, 0xFF, 0, 0xEB, 2, 2, 0xF2, 9, 0xFF)
        self.game = RomGame("ff4-snes", self.write(raw))
        self.service = RomEventService(self.game)

    def test_points_of_a_map_are_told_apart(self):
        found = self.game.objects(0)
        self.assertEqual([(p["x"], p["y"]) for kind in ("chests", "exits", "triggers", "people") for p in found[kind]], [(2, 3), (4, 5), (8, 9), (3, 4)])
        self.assertEqual((found["chests"][0]["item"], found["exits"][0]["map"], found["triggers"][0]["event"]), (5, 0, 1))
        self.assertEqual([len(v) for v in self.game.objects(1).values()], [0, 0, 1, 0])          # every list of people is the same here
        self.assertEqual(self.game.callers[18], [0])

    def test_a_map_lists_what_its_people_and_points_do(self):
        events = self.service.events(BY_MAP, 0)["events"]
        self.assertEqual([(e["event_id"], e["summary"]) for e in events], [
            (17, "person at 3,4: picture 0, flags 9 off"), (16, "person at 3,4: picture 0, always"),
            (18, "point at 8,9: event 1, flags 9 on"), (16, "point at 8,9: event 1, always")])
        self.assertTrue(RomGame.starts({"x": 3, "y": 4}, events[0]["summary"]))
        self.assertEqual(self.service.packets(events[0]["scripts"])[0].links[0][1:], ("formations", 7))
        self.assertEqual([p.op for p in self.service.packets(events[2]["scripts"])], [0xEB, 0xF2, 0xFF])

    def test_scripts_are_found_by_what_they_use(self):
        index = self.service.usage_index()
        self.assertIn((BY_NUMBER, 0, 16, 0), index["items", 5])
        self.assertNotIn((BY_NUMBER, 0, 17, 0), index["items", 5])
        self.assertIn((BY_NUMBER, 0, 18, 1), index["flag", 9])
        self.assertIn((BY_MAP, 0, 0, 0), index["flag", 9])
        self.assertEqual(self.service.place_of(40), (BY_NUMBER, 1, 8))

    def test_worlds_have_no_number_of_their_own(self):
        self.assertTrue(rom_common.is_world(self.game, WORLD) and not rom_common.is_world(self.game, 0))
        self.assertEqual(rom_common.map_title(self.game, WORLD + 2), "Moon")
        self.assertEqual(len(self.game.map_numbers), MAPS + 3)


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
                for key, asks in (("ff4-snes", "Load a Final Fantasy IV"), ("ff4-psx", "Load the Final Fantasy IV disc")):
                    edition = editions.BY_KEY[key]
                    app.choose_edition(edition)
                    for view in registry.VIEWS:
                        for page in view.other.get(edition.family, ()):
                            shown = app.open_view(page.cls)
                            self.assertIsInstance(shown, page.cls, page.target)
                            self.assertIn("Final Fantasy IV", type(shown).__doc__)
                            app.update()
                    self.assertIn(asks, app.open_view(registry.BY_KEY["data"].other[edition.family][0].cls).note.cget("text"))
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


def load(path):
    data = FFData()
    data.set_archive("obb", path)
    return data


class Retail:
    """Shared by every version; every number was counted once and is fixed here."""
    VERSION, NAMES, PLACES = "", (), ()
    COUNTS = {"monsters": 224, "formations": 512, "encounter_groups": 93, "world_encounters": 84, "items": 256, "spells": 192, "characters": 14, "levels": 832, "chests": 403, "map_headers": 384}
    LEARNED = 221                               # 101 by level, 120 from the start
    KEY, SOUNDS = "ff4-snes", (63, 22, b"MThd")

    @classmethod
    def setUpClass(cls):
        cls.game = game_of(load(ROMS[cls.VERSION]), cls.KEY)

    def test_tables(self):
        tables = self.game.tables
        self.assertEqual({k: len(tables.rows(k)) for k in self.COUNTS}, self.COUNTS)
        self.assertEqual(len(tables.rows("learned")), self.LEARNED)
        for key in tables.specs:
            for row in tables.rows(key):
                for label, table, i in row.links:
                    self.assertIsNotNone(tables.row(table, i), (key, row.id, label, table, i))
            tables.export(key)
        self.assertEqual((tables.name("items", 97), tables.name("monsters", 187), tables.name("spells", 29)), self.NAMES)
        for key in ("monsters", "items", "spells", "characters"):
            missing = {name for row in tables.rows(key) for name in row.fields if not tables.meaning(key, name)}
            self.assertEqual(missing, set(), key)
        row = tables.row("monsters", 187)
        self.assertEqual((str(row.fields["resists"]), row.fields["scripts"], row.fields["answers"], len(row.body)), ("65 (fire, absorbs)", 180, 181, 20))

    def test_maps_draw(self):
        self.assertEqual([self.game.map_image(n)[0].size for n in (0, WORLD, WORLD + 2)], [(512, 512), (2048, 2048), (512, 512)])
        for number in self.game.map_numbers[::9]:
            image, tile = self.game.map_image(number)
            self.assertEqual(image.width % tile, 0)
            rom_common.draw_objects(image, self.game.objects(number), tile, rom_common.KINDS)
        for number in self.game.map_numbers:
            self.game.notes(number)
            for kind, items in self.game.objects(number).items():
                for item in items:
                    self.game.line(kind, item)

    def test_the_story_of_a_map(self):
        game, castle = self.game, 36
        states = game.map_states(castle)
        self.assertEqual((len(states), states[0], states[1][0]), (46, (None, "at any time"), "start"))
        self.assertEqual([len(game.objects(castle, key)["people"]) for key in (None, "start", "leave", "cid", "last")], [12, 10, 6, 7, 4])
        self.assertTrue(any(label.endswith(", looks as before") for _key, label in states))
        drawn = [game.map_image(castle, ("figures",), key)[0].tobytes() for key in (None, "start", "leave")]
        self.assertEqual(len({*drawn, game.map_image(castle)[0].tobytes()}), 4)
        point = next(p for p in game.objects(52, "start")["triggers"] if p["event"] == 5)                    # the night before the errand; later nothing happens there
        self.assertNotEqual(point["now"], next(p for p in game.objects(52, "leave")["triggers"] if p["event"] == 5)["now"])

    def test_a_saved_game_brings_its_own_marks(self):
        game = type(self.game)(self.game.key, self.game.path)
        marks, raw = game.story.state("hobs"), bytearray(0x800)
        for name, at in (("flags", 0x280), ("people", 0x2E0)):
            for i in marks[name]:
                raw[at + i // 8] |= 1 << i % 8
        total = carry = 0
        for i in range(0x7FA):
            total += (raw[i] | raw[i + 1] << 8) + carry
            carry, total = total >> 16, total & 0xFFFF
        raw[0x7FC:] = bytes((total & 255, total >> 8, 0xE4, 0x1B))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "mine.srm"
            path.write_bytes(bytes(0x800) + bytes(raw) + bytes(0x1000))
            point, = game.add_saved(path)
            path.write_bytes(bytes(0x2000))
            self.assertRaises(ValueError, game.add_saved, path)
        self.assertEqual(game.map_states(36)[-1], (point, 'saved: mine, game 2, 0:00, near "Mount Hobs, Yang comes along"'))
        self.assertEqual(len(game.objects(127, point)["people"]), len(game.objects(127, "hobs")["people"]))

    def test_rooms_say_where_they_are(self):
        self.assertEqual((self.game.place(16), self.game.place(36), self.game.place(WORLD + 1)), self.PLACES)
        self.assertGreater(sum(bool(self.game.place(n)) for n in range(MAPS)), 320)

    def test_every_script_reads(self):
        service = RomEventService(self.game)
        for group, _pack, number in service.maps():
            for event in service.events(group, number)["events"]:
                service.packets(event["scripts"])
        index = service.usage_index()
        self.assertTrue(index["op", 0xFF] and index["shops", 0] and index["formations", 253] and index["flag", 0] and index["map", WORLD])
        ai = RomAiService(self.game)
        self.assertEqual(sum(len(ai.listing(0, slot)[1]) > 1 for slot, _name, _empty in ai.scripts(0)), 224)
        self.assertEqual((self.game.tables.banks(0), self.game.tables.banks(200), self.game.tables.banks(160)), ([False], [True], [True]))

    def test_pictures_and_sound(self):
        for kind, wanted in (("characters", 151), ("monsters", 248), ("tilesets", 33), ("backgrounds", 23), ("effects", 255)):
            found = list(self.game.pictures(kind))
            self.assertEqual((len(found), len({p.key for p in found})), (wanted, wanted), kind)
            self.assertTrue(all(p.make().mode == "RGBA" for p in found[::13]), kind)
        self.assertEqual((len(self.game.songs), len(self.game.samples)), self.SOUNDS[:2])
        self.assertEqual((self.game.songs[-1]["make"]()[:4], self.game.samples[0]["make"]()[:4]), (self.SOUNDS[2], b"RIFF"))
        for label, make in self.game.texts().items():
            self.assertTrue(any(make()), label)


@unittest.skipUnless(ROMS["japan"], "set FF4_SNES_ROM to your Final Fantasy IV .sfc")
class JapanTests(Retail, unittest.TestCase):
    VERSION, LEARNED = "japan", 233
    NAMES, PLACES = ("アイアンシールド", "ルビカンテ", "ファイア"), ("やどや (オアシスのむらカイポ)", "バロンじょう", "Underworld")


@unittest.skipUnless(ROMS["easy"], "set FF4_SNES_EASY_ROM to your Final Fantasy IV Easy Type .sfc")
class EasyTypeTests(Retail, unittest.TestCase):
    VERSION = "easy"
    NAMES, PLACES = ("てつのたて", "ルビカンテ", "ファイア1"), ("やどや (オアシスのむらカイポ)", "バロンじょう", "Underworld")


@unittest.skipUnless(ROMS["usa"], "set FF4_SNES_USA_ROM to your Final Fantasy II .sfc")
class UsaTests(Retail, unittest.TestCase):
    VERSION = "usa"
    NAMES, PLACES = ("Iron (shield)", "Rubicant", "Fire1"), ("Inn (Kaipo)", "Baron", "Underworld")


@unittest.skipUnless(ROMS["disc"], "set FF4_PSX_DISC to your Final Fantasy IV disc of Final Fantasy Chronicles (.chd)")
class DiscTests(Retail, unittest.TestCase):
    VERSION, KEY, LEARNED, SOUNDS = "disc", "ff4-psx", 233, (67, 136, b"RIFF")
    NAMES, PLACES = ("Iron (shield)", "Rubicant", "Fire1"), ("Inn (Kaipo)", "Castle Baron", "Underworld")

    def test_songs_keep_their_numbers(self):
        songs = {s["number"]: s for s in self.game.songs}
        self.assertEqual((songs[0x45]["where"], songs[1]["ext"]), (["sound effect 18"], ".wav"))
        self.assertTrue({self.game.header(n)["song"] for n in range(MAPS)} - set(songs) <= {0, 7, 11, 26, 39})

    @unittest.skipUnless(ROMS["japan"], "set FF4_SNES_ROM")
    def test_the_data_is_that_of_the_japanese_cartridge(self):
        data = load(ROMS["japan"])
        data.set_archive("obb", ROMS["disc"])
        both = Comparison(*sides(data))
        self.assertTrue(both.same_numbers)
        for table in ("monsters", "formations", "items", "spells", "characters", "levels", "learned", "chests", "encounter_groups", "world_encounters"):
            self.assertEqual({both.check_row(table, p).state for p in both.table(table)} - {"same", "wording"}, set(), table)


@unittest.skipUnless(ROMS["japan"] and ROMS["usa"], "set FF4_SNES_ROM and FF4_SNES_USA_ROM")
class ComparisonTests(unittest.TestCase):
    def test_versions_of_the_cartridge_side_by_side(self):
        both = Comparison(*(sides(load(ROMS[v]))[0] for v in ("japan", "usa")))
        self.assertTrue(both.same_numbers and not both.same_language)
        chests = [both.check_row("chests", p) for p in both.table("chests")]
        self.assertEqual((len(chests), sum(p.state == "different" for p in chests)), (403, 125))


if __name__ == "__main__":
    unittest.main()
