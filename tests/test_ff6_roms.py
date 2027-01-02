"""Final Fantasy VI for Android, SNES, PlayStation and Game Boy Advance. The synthetic tests need no game file. The retail tests read your own:
set ``FF6_SNES_ROM`` (Japan), ``FF6_SNES_USA_ROM`` (sold as Final Fantasy III), ``FF6_PSX_CHD`` (Anthology) ,
``FF6_GBA_ROM`` (Advance, USA), or ``FF6_ANDROID_OBB`` with ``FF6_ANDROID_LIB`` (``libFF6.so`` or the app)."""
import gc
import os
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from ffd import titles
from ffd.data.ffdata import FFData
from ffd.gui_core.editions import BY_KEY
from ffd.titles import rom_common
from ffd.titles.ff6rom.data import EVENTS, RomGame, game_of
from ffd.titles.ff6rom.scripts import BY_ADDRESS, RomAiService, RomEventService
from ffd.titles.ff6rom.tables import SOURCE, RomTables
from ffd.titles.ffsentinel import load_json, tool

ROMS = {"japan": os.environ.get("FF6_SNES_ROM"), "usa": os.environ.get("FF6_SNES_USA_ROM"), "disc": os.environ.get("FF6_PSX_CHD"),
        "advance": os.environ.get("FF6_GBA_ROM"), "android": os.environ.get("FF6_ANDROID_OBB")}
ANDROID_LIB = os.environ.get("FF6_ANDROID_LIB")


def cartridge(name=b"FINAL FANTASY 6", size=0x300000):
    raw = bytearray(size)
    raw[0xFFC0:0xFFD5] = name.ljust(21)
    return bytes(raw)


class DetectionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "game.bin"

    def key(self, raw):
        self.path.write_bytes(raw)
        found = titles.open_title(self.path)
        return found.key if found is not None else None

    def test_both_versions_are_known_by_their_contents(self):
        self.assertEqual(self.key(cartridge()), "ff6-snes")
        self.assertEqual(self.key(cartridge(b"FINAL FANTASY 3")), "ff6-snes")
        self.assertEqual(self.key(bytes(0x200) + cartridge(b"FINAL FANTASY 3")), "ff6-snes")       # a copier's header

    def test_other_files_are_refused(self):
        self.assertIsNone(self.key(cartridge(size=0x200000)))
        self.assertIsNone(self.key(cartridge(b"CHRONO TRIGGER")))

    def test_advance_is_known_by_its_game_code(self):
        raw = bytearray(0x800000)
        for code, key in ((b"BZ6E", "ff6-gba"), (b"BZ5E", "ff5-gba"), (b"BZ4E", "ff4-gba"), (b"AAAE", None)):
            raw[0xAC:0xB0] = code
            self.assertEqual(self.key(bytes(raw)), key)

    def test_the_program_of_the_android_game_is_known(self):
        self.assertEqual(self.key(b"\x7fELF\x01" + bytes(99) + b"_binary_sp_all_mes_msg_bin\0"), titles.LIBRARY)
        self.assertIsNone(self.key(b"\x7fELF\x02" + bytes(99) + b"_binary_sp_all_mes_msg_bin\0"))      # 64 bit
        self.path = self.path.with_suffix(".apk")
        for member, wanted in (("lib/armeabi-v7a/libFF6.so", titles.LIBRARY), ("lib/arm64-v8a/libFF6.so", None), ("lib/armeabi/other.so", None)):
            with zipfile.ZipFile(self.path, "w") as app:
                app.writestr(member, b"")
            found = titles.open_title(self.path)
            self.assertEqual(found.key if found else None, wanted, member)

    def test_the_android_game_needs_both_files(self):
        data = FFData()
        data.titles["ff6-android"] = titles.TitleImage("ff6-android", "a.obb", {})
        self.assertIsNone(game_of(data, "ff6-android"))
        self.assertFalse(BY_KEY["ff6-android"].loaded(data))
        data.titles[titles.LIBRARY] = titles.TitleImage(titles.LIBRARY, "b.so", {})
        self.assertTrue(BY_KEY["ff6-android"].loaded(data))

    def test_the_discs_of_anthology_are_told_apart(self):
        for key in ("ff5-psx", "ff6-psx"):
            self.assertEqual(titles.identify(["SYSTEM.CNF", *titles.MARKERS[key]]), key)
        self.assertIsNone(titles.identify(["SYSTEM.CNF", *titles.MARKERS["ff6-psx"][1:]]))


class SchemaTests(unittest.TestCase):
    def test_fields_have_keys_and_links_have_tables(self):
        schema, specs = load_json("schemas/ff6_snes.json"), RomTables().specs
        for name, table in schema["tables"].items():
            keys = [f["key"] for f in table.get("fields", ())]
            self.assertEqual(len(keys), len(set(keys)), name)
            for field in table.get("fields", ()):
                self.assertLessEqual(field["at"] + field["width"], table["record"], (name, field["key"]))
                self.assertEqual(field["width"] % field.get("count", 1), 0, (name, field["key"]))
                if "ref" in field:
                    self.assertIn(field["ref"], specs, (name, field["key"]))
                if "bits" in field:
                    self.assertIn(field["bits"], schema["bitsets"])
        for table in SOURCE.values():
            self.assertIn(table, schema["tables"])

    def test_the_advance_has_an_address_for_every_table_of_records(self):
        schema, advance = load_json("schemas/ff6_snes.json")["tables"], load_json("data/ff6_gba.json")
        for name in {SOURCE.get(k, k) for k in RomTables().specs} & set(schema):
            _at, size, count = advance["tables"][name]
            self.assertEqual(size, schema[name]["record"], name)
            wanted = {"character_ai": 24, "commands": 32}.get(name) or schema[name].get("count") or 0      # the rows behind them are free on the SNES
            self.assertGreaterEqual(count, wanted, name)
        self.assertEqual([int(o["op"], 16) for o in advance["animation"]["sub"]], list(range(0x8D, 0xAD)))

    def test_every_command_list_is_complete(self):
        d = load_json("data/ff6_snes_animation_commands.json")
        self.assertEqual([int(o["op"], 16) for o in d["ops"]], list(range(0x80, 0x100)))
        self.assertEqual([int(o["op"], 16) for o in load_json("data/ff6_snes_sound_commands.json")["ops"]], list(range(0xC4, 0x100)))


class ScriptTests(unittest.TestCase):
    """The event service over a few bytes, through the real reader of commands."""

    def setUp(self):
        module = tool("ff6_script")
        script = module.Script.__new__(module.Script)
        raw = bytearray(0xA2000)
        raw[0xA0000:0xA0004] = b"\xb2\x10\x00\x00"                       # calls CA/0010
        raw[0xA0004] = 0xFE
        raw[0xA0010:0xA0013] = b"\x80\x05\xfe"                             # gives item 5
        script.rom, script.d = SimpleNamespace(b=bytes(raw)), load_json("data/ff6_snes_event_commands.json")
        script.n = {"characters": [""] * 64, "items": [f"thing {i}" for i in range(256)], "espers": [""] * 27}
        script.entries = lambda: [(0xA0000, "field")]
        found = {"people": [{"x": 3, "y": 4, "event": 0xA0010, "picture": 7, "flag": 1}], "triggers": [], "exits": [], "chests": []}
        script.start_event = lambda n: 0xA0000
        self.service = RomEventService(SimpleNamespace(
            script=script, worlds=3, map_numbers=range(4), place=lambda n: "Town", objects=lambda n: found,
            tables=SimpleNamespace(name=lambda *a: "name", specs=RomTables().specs)))

    def test_scripts_are_found_from_their_callers(self):
        self.assertEqual(list(self.service.starts), [0xA0000, 0xA0010])
        self.assertEqual(self.service.place_of(0x10), (BY_ADDRESS, 0, 1))
        self.assertEqual(self.service.usage_index()["items", 5], [(BY_ADDRESS, 0, 1, 0)])

    def test_a_map_lists_its_start_and_its_people(self):
        events = self.service.events(0, 3)["events"]
        self.assertEqual([e["event_id"] for e in events], [0, 0x10])
        self.assertEqual(events[1]["summary"], "person at 3,4, picture 7, shown by flag 301")
        self.assertTrue(RomGame.starts({"x": 3, "y": 4}, events[1]["summary"]))
        packets = self.service.packets(events[0]["scripts"])
        self.assertEqual([p.op for p in packets], [0xB2, 0xFE])
        self.assertEqual(packets[0].links, [("script CA+00010", "event", 0x10)])


def film():
    """An FLB film of two frames: a red dot of 2 x 2 at the origin, then the same with half its red and light added."""
    chunk = lambda name, items: name + struct.pack("<2I", 12 + 4 * len(items), len(items)) + struct.pack(
        f"<{len(items)}I", *(sum(map(len, items[:i])) for i in range(len(items)))) + b"".join(items)
    image = bytes(20) + struct.pack("<I2H", 1, 2, 2) + bytes((200, 0, 0, 255)) * 4
    shape = struct.pack("<2I", 2, 1) + struct.pack("<2H2I4f2i8i", 1, 1, 0xFFFFFFFF, 1, 40, 40, 0, 0, 0, 0, 80, 0, 80, 80, 0, 80, 0, 0)
    parts = [struct.pack("<2H", 2, 1), struct.pack("<II4f2i", 1, 0, 1, 1, 0, 0, 0, 0), struct.pack("<I16h", 2, *(256,) * 4, *(0,) * 4, 128, 256, 256, 256, *(0,) * 4),
             struct.pack("<I", 0), struct.pack("<I14hBB", 2, 0x0E, 2, 1, 0, 0, 0, -1, 0, 0x209, 0, 1, 0, 0, 1, 0, 0)[:36], struct.pack("<I", 0), struct.pack("<I", 0),
             struct.pack("<I8h", 4, 26, 0, 1, -1, 70, 1, 1, -1), struct.pack("<I2h", 2, 1, 2)]
    parts[4] = struct.pack("<I", 2) + struct.pack("<7hBB", 0x0E, 2, 1, 0, 0, 0, -1, 0, 0) + struct.pack("<7hBB", 0x209, 0, 1, 0, 0, 1, -1, 8, 0)
    chunks = [chunk(b"IMCH", [image]), chunk(b"SHCH", [shape]), chunk(b"SPCH", []), chunk(b"BTCH", []), chunk(b"ANCH", parts)]
    return b"FLBD0101" + struct.pack("<3I", 40, 5, 0) + struct.pack("<5I", *(sum(map(len, chunks[:i])) for i in range(5))) + b"".join(chunks)


class FilmTests(unittest.TestCase):
    def test_a_film_is_drawn_frame_by_frame(self):
        from ffd.titles.ff6rom.films import Film
        sheet = Film(film()).sheet()
        self.assertEqual(sheet.size, (4, 2))
        self.assertEqual((sheet.getpixel((0, 0)), sheet.getpixel((2, 0))), ((200, 0, 0, 255), (100, 0, 0, 100)))

    def test_the_reader_of_the_sentinel_draws_the_same(self):
        flb = tool("flb")
        f = flb.Film(film())
        played = list(f.play())
        w, h, rows = flb.paint(f, played[0], flb.bounds(played))
        self.assertEqual((w, h, bytes(rows[0][:4])), (2, 2, bytes((200, 0, 0, 255))))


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
                for key, asks in (("ff6-snes", "Load a Final Fantasy VI"), ("ff6-psx", "Load the Final Fantasy VI disc"),
                                  ("ff6-gba", "Load a Final Fantasy VI Advance file"), ("ff6-android", "Load the .obb of Final Fantasy VI")):
                    edition = editions.BY_KEY[key]
                    app.choose_edition(edition)
                    for view in registry.VIEWS:
                        for page in view.other.get(edition.family, ()):
                            view_ = app.open_view(page.cls)
                            self.assertIsInstance(view_, page.cls, page.target)
                            self.assertIn("Final Fantasy VI", type(view_).__doc__)
                            app.update()
                    self.assertIn(asks, app.open_view(registry.BY_KEY["data"].other[edition.family][0].cls).note.cget("text"))
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


class Retail:
    """Shared by every edition; every number was counted once and is fixed here."""
    VERSION, KEY, SONGS, SAMPLES = "", "ff6-snes", 86, 63
    NAMES = ()
    COUNTS = {"monsters": 384, "formations": 576, "items": 256, "magic": 256, "espers": 27, "shops": 128, "chests": 286, "levels": 98,
              "map_headers": 415, "world_encounters": 512}

    @classmethod
    def setUpClass(cls):
        data = FFData()
        data.set_archive("obb", ROMS[cls.VERSION])
        if cls.VERSION == "android":
            data.set_title(titles.LIBRARY, ANDROID_LIB)
        cls.game = game_of(data, cls.KEY)

    def test_story_on_maps(self):
        game = self.game
        self.assertEqual(game.story.check(), [])
        states = dict(game.map_states(55))
        self.assertIn("start", states)
        self.assertIn("point717", states)
        self.assertGreater(len(states), 2)
        before = game.objects(55, "start")
        after = game.objects(55, "point717")
        self.assertNotEqual(before["people"], after["people"])
        self.assertEqual(len(before["triggers"]), len(after["triggers"]))
        for kind in ("people", "triggers"):
            for item in after[kind]:
                self.assertIn("now", item)
                self.assertTrue(game.line(kind, item))
        if "figures" in game.map_layers:
            image, tile = game.map_image(55, ("figures",), "point717")
            self.assertEqual(image.width % tile, 0)

    def test_tables(self):
        tables = self.game.tables
        self.assertEqual({k: len(tables.rows(k)) for k in self.COUNTS}, self.COUNTS)
        for key in tables.specs:
            for row in tables.rows(key):
                for label, table, i in row.links:
                    self.assertIsNotNone(tables.row(table, i), (key, row.id, label, table, i))
            tables.export(key)
        self.assertEqual((tables.name("items", 0), tables.name("espers", 0)), self.NAMES)

    def test_maps_draw(self):
        self.assertEqual(self.game.map_image(0)[0].size, (2048, 2048))
        for number in (2, *range(3, len(self.game.map_numbers), 11)):
            image, tile = self.game.map_image(number)
            self.assertEqual(image.width % tile, 0)
            rom_common.draw_objects(image, self.game.objects(number), tile, rom_common.KINDS)
        for number in self.game.map_numbers:
            self.game.notes(number)
            for kind, items in self.game.objects(number).items():
                for item in items:
                    self.game.line(kind, item)

    def test_every_script_reads(self):
        service = RomEventService(self.game)
        for group, _pack, number in service.maps():
            for event in service.events(group, number)["events"]:
                service.packets(event["scripts"])
        index = service.usage_index()
        self.assertTrue(index["op", 0xFE] and index["dialogue", 1] is not None)
        self.assertTrue(all(service.place_of(at - EVENTS)[0] == BY_ADDRESS for at in list(service.starts)[::200]))
        ai = RomAiService(self.game)
        self.assertEqual(sum(len(ai.listing(0, slot)[1]) > 1 for slot, _name, _empty in ai.scripts(0)), self.COUNTS["monsters"])

    def test_pictures_and_sound(self):
        for kind in ("characters", "monsters", "tilesets", "backgrounds", "effects"):
            found = list(self.game.pictures(kind))
            self.assertEqual(len({p.key for p in found}), len(found), kind)
            self.assertTrue(all(p.make().mode == "RGBA" for p in found[::13]), kind)
        self.assertEqual((len(self.game.songs), len(self.game.samples)), (self.SONGS, self.SAMPLES))
        self.assertEqual(self.game.songs[-1]["make"]()[:4], b"MThd")
        self.assertEqual(self.game.samples[0]["make"]()[:4], b"RIFF")


@unittest.skipUnless(ROMS["japan"], "set FF6_SNES_ROM to your Final Fantasy VI .sfc")
class JapanTests(Retail, unittest.TestCase):
    VERSION, NAMES = "japan", ("ダガー", "ラムウ")


@unittest.skipUnless(ROMS["usa"], "set FF6_SNES_USA_ROM to your Final Fantasy III .smc")
class UsaTests(Retail, unittest.TestCase):
    VERSION, NAMES = "usa", ("Dirk", "Ramuh")


@unittest.skipUnless(ROMS["disc"], "set FF6_PSX_CHD to your Final Fantasy VI disc of Anthology (.chd)")
class PlayStationTests(Retail, unittest.TestCase):
    VERSION, KEY, NAMES, SONGS, SAMPLES = "disc", "ff6-psx", ("Dirk", "Ramuh"), 83, 159

    def test_texts_and_recordings(self):
        for label, make in self.game.texts().items():
            self.assertTrue(any(make()), label)
        self.assertTrue(self.game.dialogue(2).startswith("BIGGS:"))
        self.assertEqual([s["number"] for s in self.game.songs if s.get("ext") == ".wav"], [44, 56, 60])
        self.assertEqual({s["number"] for s in self.game.songs} ^ set(range(88)), {0, 37, 81, 85, 87})
        self.assertEqual(next(s for s in self.game.songs if s["number"] == 44)["make"]()[:4], b"RIFF")
        self.assertEqual(self.game.samples[-1]["make"]()[:4], b"RIFF")

    def test_bonus_gallery(self):
        found = [p for p in self.game.pictures("backgrounds") if p.key.startswith("gallery")]
        self.assertEqual((len(found), found[-1].make().size), (118, (640, 480)))


@unittest.skipUnless(ROMS["advance"], "set FF6_GBA_ROM to your Final Fantasy VI Advance .gba")
class AdvanceTests(Retail, unittest.TestCase):
    VERSION, KEY, NAMES, SONGS, SAMPLES = "advance", "ff6-gba", ("Dagger", "Ramuh"), 364, 250
    COUNTS = {**Retail.COUNTS, "monsters": 423, "formations": 645, "items": 271, "espers": 31, "chests": 312, "map_headers": 431,
              "summons": 35}

    def test_what_was_added(self):
        tables, service = self.game.tables, RomEventService(self.game)
        self.assertEqual((tables.name("espers", 30), tables.name("items", 270), tables.name("monsters", 415)), ("Gilgamesh", "Excalipoor", "Kaiser Dragon"))
        self.assertIn(("attack", "summons", 30), tables.row("espers", 30).links)
        self.assertEqual((self.game.place(416), len(self.game.objects(422)["chests"])), ("Dragons' Den", 9))
        index = service.usage_index()                       # new commands: a battle by formation, an item above 255, a new Esper
        self.assertTrue(index["formations", 636] and index["items", 270] and index["espers", 27])
        self.assertTrue(self.game.dialogue(2).startswith("Biggs"))

    def test_pictures_of_the_new_monsters_and_espers(self):
        found = {p.key: p.name for p in self.game.pictures("monsters")}
        self.assertEqual((len(found), found["monster416"], found["monster419"], found["monster420"], found["monster458"]),
                         (459, "Diabolos", "Green winged figure", "Armodullahan", "Glutturn"))


@unittest.skipUnless(ROMS["android"] and ANDROID_LIB, "set FF6_ANDROID_OBB and FF6_ANDROID_LIB to the files of Final Fantasy VI for Android")
class AndroidTests(Retail, unittest.TestCase):
    VERSION, KEY, NAMES = "android", "ff6-android", ("Dagger", "Ramuh")
    COUNTS = AdvanceTests.COUNTS

    def test_pictures_and_sound(self):
        counts = {"characters": 247, "monsters": 422, "tilesets": 421, "backgrounds": 141, "effects": 688, "interface": 1430}
        for kind, wanted in counts.items():
            found = list(self.game.pictures(kind))
            self.assertEqual((len(found), len({p.key for p in found})), (wanted, wanted), kind)
            self.assertTrue(all(p.make().mode == "RGBA" for p in found[::37]), kind)
        songs = {s["name"]: s for s in self.game.songs}
        self.assertEqual((len(songs), songs["song05"]["title"]), (366, "Terra's Theme"))
        self.assertEqual((songs["song05"]["make"]()[:4], songs["effect100"]["make"]()[:4]), (b"OggS", b"RIFF"))

    def test_texts_have_twelve_languages(self):
        from ffd.titles.ff6rom.android import LANGUAGES
        texts = self.game.texts()
        self.assertEqual(texts["Names: items"]()[0][:2], ["Dagger", "ダガー"])
        for label, make in texts.items():
            self.assertTrue(all(len(record) == len(LANGUAGES) for record in make()), label)

    def test_every_map_that_the_game_names_has_its_name(self):
        self.assertEqual((self.game.place(20), self.game.place(417), sum(bool(self.game.place(n)) for n in self.game.map_numbers)), ("Narshe", "Burning Labyrinth", 394))


if __name__ == "__main__":
    unittest.main()
