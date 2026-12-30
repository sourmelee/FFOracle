"""Final Fantasy V for SNES, Advance and PlayStation. The synthetic tests need no game file. The retail
tests read your own: set ``FF5_SNES_ROM``, ``FF5_GBA_ROM`` or ``FF5_PSX_CHD``."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

from ffd import titles
from ffd.data.ffdata import FFData
from ffd.services import tables as service_tables
from ffd.titles import rom_common as maps
from ffd.titles.ff5rom.data import RomGame, game_of
from ffd.titles.ff5rom.scripts import BLOCK, RomEventService
from ffd.titles.ff5rom.tables import RomTables
from ffd.titles.ffsentinel import load_json, tool
from ffd.titles.rom_common import Named, picture

ROMS = {"ff5-snes": os.environ.get("FF5_SNES_ROM"), "ff5-gba": os.environ.get("FF5_GBA_ROM"),
        "ff5-psx": os.environ.get("FF5_PSX_CHD")}


def cartridge(kind):
    """An empty image with just the bytes that identify it."""
    if kind == "gba":
        raw = bytearray(0x800000)
        raw[0xAC:0xB0], raw[0xB2] = b"BZ5E", 0x96
        return bytes(raw)
    raw = bytearray(0x200000)
    raw[0xFFC0:0xFFD5] = b"FINAL FANTASY 5".ljust(21)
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

    def test_cartridges_are_known_by_their_contents(self):
        self.assertEqual(self.key(cartridge("snes")), "ff5-snes")
        self.assertEqual(self.key(bytes(0x200) + cartridge("snes")), "ff5-snes")           # a copier's header
        self.assertEqual(self.key(cartridge("snes") + bytes(0x80000)), "ff5-snes")         # the translation is larger
        self.assertEqual(self.key(cartridge("gba")), "ff5-gba")

    def test_other_files_are_refused(self):
        self.assertIsNone(self.key(cartridge("snes")[:0x100000]))
        self.assertIsNone(self.key(cartridge("gba").replace(b"BZ5E", b"BZ5J")))            # other tables, not read here
        self.assertIsNone(self.key(b"MComprHD" + bytes(200)))
        self.path.write_bytes(cartridge("gba"))
        with self.assertRaises(ValueError):
            FFData().set_title("ff5-snes", str(self.path))

    def test_a_cartridge_is_its_own_title(self):
        self.path.write_bytes(cartridge("snes"))
        data = FFData()
        data.set_archive("obb", str(self.path))
        self.assertEqual((data.obb_files, data.archives_loaded()), (None, ["ff5-snes"]))
        self.assertIsInstance(game_of(data, "ff5-snes"), RomGame)
        self.assertIsNone(game_of(data, "ff5-gba"))


class SchemaTests(unittest.TestCase):
    def test_fields_have_keys_and_links_have_tables(self):
        schema = load_json("schemas/ff5_snes_gba.json")
        for name, table in schema["tables"].items():
            keys = [f["key"] for f in table.get("fields", ())]
            self.assertEqual(len(keys), len(set(keys)), name)
            for field in table.get("fields", ()):
                self.assertLessEqual(field["at"] + field["width"], table["record"], (name, field["key"]))
                self.assertEqual(field["width"] % field.get("count", 1), 0, (name, field["key"]))
                if "ref" in field:
                    self.assertIn(field["ref"], RomTables().specs, (name, field["key"]))
                if "bits" in field:
                    self.assertIn(field["bits"], schema["bitsets"])


class TableTests(unittest.TestCase):
    """Decoding with a made-up edition: one table of two records."""

    def tables(self, gba):
        schema = {"bitsets": {"element": ["Fire", "Ice"]}, "attack_types": {"06": "magic damage"}, "tables": {"things": {
            "snes": "0x10", "record": 4, "count": 2, "confidence": "HIGH", "evidence": "C0/0000",
            "gba": {"at": "0x20", "record": 4, "count": 2, "order": [2, 3, 0, None]},
            "fields": [{"at": 0, "width": 1, "name": "how strong", "key": "power"},
                       {"at": 1, "width": 1, "name": "dropped", "key": "extra"},
                       {"at": 2, "width": 1, "name": "weak to", "key": "weak", "bits": "element"},
                       {"at": 3, "width": 1, "name": "attack type", "key": "attack_type"}]}}}
        raw = bytes(0x10) + bytes((7, 8, 2, 0x86, 1, 1, 1, 1)) + bytes(8) + bytes((2, 6, 7, 99, 1, 1, 1, 1))
        rom = SimpleNamespace(schema=schema, b=raw, gba=gba, tables=schema["tables"])
        rom.table = lambda name: (0x20 if gba else 0x10, 4, 2)
        rom.row = lambda name, i: [7, None, 2, 6] if gba else [7, 8, 2, 0x86]
        return RomTables(SimpleNamespace(rom=rom, gba=gba, script=None))

    def test_fields_bytes_and_meaning(self):
        tables = self.tables(gba=False)
        row = tables._row("things", 0)
        self.assertEqual(row.fields, {"power": 7, "extra": 8, "weak": 2, "attack_type": 0x86})
        self.assertEqual((str(row.fields["weak"]), str(row.fields["attack_type"])), ("2 (Ice)", "134 (magic damage)"))
        self.assertEqual(row.body, bytes((7, 8, 2, 0x86)))
        self.assertEqual(tables.byte_map("things")["weak"], [2])
        self.assertEqual(tables.meaning("things", "power"), "how strong | HIGH | C0/0000 | table at 0x10")

    def test_advance_moves_and_drops_bytes(self):
        tables = self.tables(gba=True)
        row = tables._row("things", 0)
        self.assertEqual(row.fields, {"power": 7, "weak": 2, "attack_type": 6})
        self.assertEqual(tables.byte_map("things"), {"power": [2], "extra": [], "weak": [0], "attack_type": [1]})

    def test_a_named_number_is_still_a_number(self):
        value = Named(248, "Elixir")
        self.assertEqual((value + 1, str(value), str(Named(3, ""))), (249, "248 (Elixir)", "3"))
        self.assertTrue(service_tables.match(service_tables.Row(0, "", fields={"drop": value}), "drop>247"))


class ScriptTests(unittest.TestCase):
    """Event lists of a made-up map, through the real decoder of conditions."""

    def setUp(self):
        script = tool("ff5_script").Script.__new__(tool("ff5_script").Script)
        script.events, script.maps = 120, 2
        script.lists, script.r = 10, SimpleNamespace(gba=False)
        script.event_list = lambda i, square=False: ([([], 72)], [], 0) if square else ([([bytes((0xFE, 5))], 70), ([], 71)], [9], 0)
        script.event = lambda i: [(0, b"\xcd\x47\x00", f"call event {i}", [("event", 71)]), (3, b"\xff", "end", [])]
        script.said = lambda i, limit=150: "Hello"
        found = {"people": [{"x": 3, "y": 4, "list": 6, "sprite": 0x44}] * 2, "triggers": [{"x": 5, "y": 6, "list": 6, "square": 1}], "exits": [], "chests": []}
        self.service = RomEventService(SimpleNamespace(
            script=script, map_numbers=range(2), place=lambda n: "Town", objects=lambda n: found,
            tables=SimpleNamespace(name=lambda *a: "")))

    def test_a_map_lists_conditions_dialogue_and_commands(self):
        events = self.service.events(0, 1)["events"]
        self.assertEqual([e["event_id"] for e in events], [70, 71, 72])                    # the same list once; a square's list 6 is another one
        self.assertEqual(events[0]["summary"], "person at 3,4, picture 44, list 6: flag 05 on")
        self.assertTrue(events[1]["summary"].endswith("always"))
        lines = self.service.packets(events[0]["scripts"])
        self.assertEqual([p.op for p in lines], [-1, 0xCD, 0xFF])
        self.assertIn('"Hello"', lines[0].text)
        self.assertEqual(lines[1].links, [("event 71", "event", 71)])

    def test_scripts_by_number_and_usage(self):
        self.assertEqual(self.service.maps()[-1], (1, 0, 2))
        self.assertEqual(self.service.map_label(1, 0, 2), "events 100 to 119")
        self.assertEqual(len(self.service.events(1, 2)["events"]), 120 - 2 * BLOCK)
        self.assertEqual(self.service.place_of(71), (1, 1, 21))
        self.assertEqual(self.service.usage_index()["event", 71][71], (1, 1, 21, 0))


class PictureTests(unittest.TestCase):
    def test_colour_numbers_become_rgba(self):
        canvas = SimpleNamespace(w=2, h=1, rows=[bytearray((16, 17))])
        image = picture(canvas, [(1, 2, 3)] * 17 + [(9, 8, 7)])
        self.assertEqual([image.getpixel((x, 0)) for x in (0, 1)], [(1, 2, 3, 0), (9, 8, 7, 255)])
        self.assertEqual(picture(canvas, [(1, 2, 3)] * 18, clear=None).getpixel((0, 0))[3], 255)

    def test_objects_are_marked_on_a_copy(self):
        image = Image.new("RGB", (64, 64))
        out = maps.draw_objects(image, {"exits": [{"x": 2, "y": 1}]}, 16, ["exits"])
        self.assertEqual(out.getpixel((32, 16)), maps.KINDS["exits"][1])
        self.assertEqual(image.getextrema(), ((0, 0),) * 3)


class PageTests(unittest.TestCase):
    """The window with no FF5 files: every page of each edition opens and says what to load."""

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
                for key in ROMS:
                    edition = editions.BY_KEY[key]
                    app.choose_edition(edition)
                    nav = [app.nav.item(i, "text") for g in app.nav.get_children() for i in app.nav.get_children(g)]
                    self.assertEqual(nav, ["Sources", "Export", "Maps", "Script Tools", "Gallery", "Effect Player", "Data Browser", "Compare", "Text", "Music"])
                    for view in registry.VIEWS:
                        for page in view.other.get(edition.family, ()):
                            view_ = app.open_view(page.cls)
                            self.assertIsInstance(view_, page.cls, page.target)
                            self.assertEqual(view_.EDITION, key)
                            app.update()
                    self.assertIn("Load", app.open_view(registry.BY_KEY["data"].other[edition.family][0].cls).note.cget("text"))
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


class Retail:
    """Shared by the three editions; every number was counted once and is fixed here."""
    KEY = ""
    COUNTS = {}
    MAPS = 0

    @classmethod
    def setUpClass(cls):
        data = FFData()
        data.set_archive("obb", ROMS[cls.KEY])
        cls.game = game_of(data, cls.KEY)

    def test_tables(self):
        tables = self.game.tables
        self.assertEqual({k: len(tables.rows(k)) for k in self.COUNTS}, self.COUNTS)
        for key in tables.specs:
            for row in tables.rows(key):
                for label, table, i in row.links:
                    self.assertIsNotNone(tables.row(table, i), (key, row.id, label, table, i))
            tables.export(key)

    def test_every_map_draws(self):
        self.assertEqual(len(self.game.map_numbers), self.MAPS)
        for number in (0, 4, *range(5, self.MAPS, 9)):
            image, tile = self.game.map_image(number)
            self.assertEqual(image.width, 2048 if number < 5 else 1024)
            maps.draw_objects(image, self.game.objects(number), tile, maps.KINDS)

    def test_the_story_of_a_map(self):
        game = self.game
        states = game.map_states(72)                                                    # Castle Tycoon
        self.assertEqual((len(states), states[0], states[1][0], states[-1][0]), (44, (None, "at any time"), "start", "tablet4"))
        self.assertEqual([len(game.objects(72, key)["people"]) for key in (None, "start", "world3")], [22, 12, 9])
        drawn = [game.map_image(72, ("figures",), key)[0].tobytes() for key in (None, "start", "world3")]
        self.assertEqual(len({*drawn, game.map_image(72)[0].tobytes()}), 4)
        self.assertIn("now ", game.line("triggers", game.objects(72, "world3")["triggers"][0]))
        self.assertGreater(sum("looks as before" not in label for _key, label in game.map_states(32)), 3)       # Tule

    def test_every_script_reads(self):
        service = RomEventService(self.game)
        for group, _pack, number in service.maps():
            for event in service.events(group, number)["events"]:
                service.packets(event["scripts"])
        self.assertTrue(service.usage_index()["op", 0x77 if self.game.gba else 0xFF])

    def test_pictures_and_sound(self):
        from ffd.titles.ff5rom.pictures import KINDS, pictures
        for kind in KINDS:
            found = list(pictures(self.game, kind))
            self.assertEqual(len({p.key for p in found}), len(found), kind)
            self.assertTrue(all(p.make().mode == "RGBA" for p in found[::9]), kind)
        self.assertEqual(self.game.songs[4]["make"]()[:4], b"MThd")
        self.assertEqual(self.game.samples[0]["make"]()[:4], b"RIFF")


@unittest.skipUnless(ROMS["ff5-snes"], "set FF5_SNES_ROM to your Final Fantasy V .sfc")
class SnesTests(Retail, unittest.TestCase):
    KEY, MAPS = "ff5-snes", 512
    COUNTS = {"monsters": 384, "formations": 512, "items": 256, "jobs": 22, "shops": 64, "chests": 252, "abilities": 129}


@unittest.skipUnless(ROMS["ff5-gba"], "set FF5_GBA_ROM to your Final Fantasy V Advance .gba")
class AdvanceTests(Retail, unittest.TestCase):
    KEY, MAPS = "ff5-gba", 547
    COUNTS = {"monsters": 502, "formations": 639, "items": 259, "jobs": 26, "shops": 64, "chests": 337, "abilities": 138}


@unittest.skipUnless(ROMS["ff5-psx"], "set FF5_PSX_CHD to your Final Fantasy Anthology disc (.chd)")
class PlayStationTests(Retail, unittest.TestCase):
    KEY, MAPS = "ff5-psx", 512
    COUNTS = SnesTests.COUNTS


if __name__ == "__main__":
    unittest.main()
