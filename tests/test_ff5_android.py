"""Final Fantasy V, Android: detection, tables, scripts, map drawing and pages, on synthetic files.

With ``FF5_ANDROID_OBB`` set to the owner's archive, ``RetailTests`` reads the real files too.
"""
import csv
import gc
import io
import os
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
from PIL import Image

from ffd import titles
from ffd.data.ffdata import FFData
from ffd.titles import schema_tables
from ffd.titles.ff5 import export, maps
from ffd.titles.ff5.data import ChipSet, Ff5EventService, Ff5DataContext, game_of, opcodes

OBB = os.environ.get("FF5_ANDROID_OBB")


class SnapshotTests(unittest.TestCase):
    def test_ffsentinel_copy_is_unmodified(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
        try:
            import ffsentinel_sync
        finally:
            sys.path.pop(0)
        self.assertEqual(ffsentinel_sync.changed_here(), [])


def fake_obb(path, names):
    """Just enough of an OnePack for its file table to be listed."""
    blob = b"".join(bytes([len(n)]) + n.encode() + b"\0" for n in names)
    table = struct.pack("<4s4I", b"FFDL", 1, 20, 20 + len(blob), 0) + blob
    head = struct.pack("<2I", 1, 16)
    path.write_bytes(b"\0" * 8 + bytes(x ^ 0x14 for x in head + table))


class DetectionTests(unittest.TestCase):
    MARKS = ("boot_data_ad.dat", "capk2.dat", "mpkh2.dat", "x.dat")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def test_names_come_from_a_folder_or_an_obb(self):
        fake_obb(self.dir / "a.obb", self.MARKS)
        self.assertEqual(titles.archive_names(self.dir / "a.obb"), list(self.MARKS))
        self.assertEqual(titles.identify(self.MARKS), "ff5-android")
        fake_obb(self.dir / "b.obb", ("boot_data.dat", "mpkh2.dat"))
        self.assertIsNone(titles.identify(titles.archive_names(self.dir / "b.obb")))

    def test_other_files_are_not_a_title(self):
        for data in (b"", b"PK\3\4" + bytes(100), os.urandom(64)):
            (self.dir / "x").write_bytes(data)
            self.assertEqual(titles.archive_names(self.dir / "x"), [])
        self.assertIsNone(titles.open_title(self.dir / "x"))

    def test_a_title_never_reaches_the_ffd_slots(self):
        folder = self.dir / "ff5"
        folder.mkdir()
        for name in self.MARKS:
            (folder / name).write_bytes(b"1")
        data = FFData()
        data.set_archive("obb", str(folder))
        self.assertIsNone(data.obb_files)
        self.assertEqual(data.archives_loaded(), ["ff5-android"])
        self.assertTrue(data.has_anything())
        with self.assertRaises(ValueError):
            data.set_title("ff5-android", str(self.dir))

        from ffd.project import serialize
        project = self.dir / "p.ffdproj"
        with mock.patch.object(serialize, "remember_project"):
            serialize.save_project(data, project)
        again = FFData()
        again.titles["old"] = titles.TitleFiles("old", "x", {})
        with mock.patch.object(serialize, "remember_project"):
            result = serialize.apply_project(again, serialize.load_project(project), project)
        self.assertEqual((result.warnings, list(again.titles)), ([], ["ff5-android"]))
        again.clear_title("ff5-android")
        self.assertFalse(again.has_anything())


SCHEMA = {
    "file": "boot", "toc": {"section_count": 1, "count_at": 0, "offsets_at": 4}, "bitsets": {"element": {"bits": ["Fire", "Ice"]}},
    "names": {"languages": ["ja", "en"], "tables": {"things": {"section": 0, "per_language": 2}}},
    "sections": [{"id": 0, "name": "things", "kind": "records", "named": True, "body": 6, "fields": [
        {"at": 0, "name": "power", "type": "u16be", "rt": "0x08", "meaning": "how strong", "confidence": "HIGH", "cite": "f 1"},
        {"at": 2, "name": ["next", "weak"], "type": "u8", "count": 2, "rt": "0x10", "ref": {"0": "things"},
         "bits": {"1": "element"}, "elements": {"0": "the next thing"}},
        {"at": 4, "name": "unread_18", "type": "u8", "count": 2, "rt": "0x18", "note": "no reader"}]}]}


def synthetic_context():
    record = lambda name, body: bytes([len(name)]) + name + b"\0" + body
    section = struct.pack(">H", 2) + record(b"a", bytes([1, 0, 1, 2, 7, 8])) + record(b"b", bytes(6))
    boot = struct.pack("<3I", 1, 12, 12 + len(section)) + section
    text = lambda s: struct.pack(">H", len(s)) + s.encode() + b"\0"
    names = struct.pack(">H", 2) + b"".join(map(text, ("ja-a", "ja-da", "Alpha", "First", "ja-b", "", "Beta", "")))
    message = struct.pack("<3I", 1, 12, 12 + len(names)) + names
    return schema_tables.SchemaDataContext({"boot": boot}, SCHEMA, message)


class SchemaTableTests(unittest.TestCase):
    def setUp(self):
        self.ctx = synthetic_context()

    def test_rows_names_links_and_bits(self):
        a, b = self.ctx.rows("things")
        self.assertEqual((a.name, a.jp, a.desc, a.body), ("Alpha", "ja-a", "First", bytes([1, 0, 1, 2, 7, 8])))
        self.assertEqual(a.fields, {"power": 256, "next": 1, "weak": 2, "unread_18": [7, 8]})
        self.assertEqual(str(a.fields["weak"]), "2 (Ice)")
        self.assertEqual((a.links, b.links), ([("next", "things", 1)], []))
        self.assertIs(self.ctx.row("things", 1), b)

    def test_documentation_follows_the_schema(self):
        self.assertEqual(self.ctx.byte_map("things"), {"power": [0, 1], "next": [2], "weak": [3], "unread_18": [4, 5]})
        self.assertEqual(self.ctx.unread_bytes("things"), [4, 5])
        self.assertEqual(self.ctx.meaning("things", "power"), "how strong | HIGH | f 1")
        self.assertEqual(self.ctx.meaning("things", "next"), "the next thing")
        view = self.ctx.engine_view("things", self.ctx.rows("things")[0])
        self.assertEqual([(o, n) for o, n, _v, _b in view],
                         [(8, "power"), (0x10, "next"), (0x14, "weak"), (0x18, "unread_18")])

    def test_export(self):
        rows = list(csv.DictReader(io.StringIO(self.ctx.export("things", "csv"))))
        self.assertEqual(rows[0]["power"], "256")
        self.assertIn('"weak": 2', self.ctx.export("things", "json"))

    def test_real_schema_describes_every_field(self):
        ctx = Ff5DataContext(SimpleNamespace(files={}))
        self.assertFalse(ctx.available())
        for sec in ctx.schema["sections"]:
            if sec["kind"] != "records":
                continue
            covered = sorted(o for offs in ctx.byte_map(sec["name"]).values() for o in offs)
            self.assertEqual(covered, list(range(sec["body"])), sec["name"])
            for column in ctx.specs[sec["name"]].columns:
                self.assertIn(column, ctx.byte_map(sec["name"]), sec["name"])


def solid(rgba, size=(512, 512)):
    return Image.new("RGBA", size, rgba)


class MapTests(unittest.TestCase):
    """A 2 x 1 map: layer 0 has chips, water and a floor; layer 1 is empty chips and a shadow plane."""

    def setUp(self):
        sheet = solid((0, 0, 0, 0))
        sheet.paste((200, 0, 0, 255), (32, 0, 64, 32))                              # chip 1
        sheet.paste((9, 9, 9, 255), (0, 0, 32, 32))                                 # chip 0: never drawn
        water = solid((0, 0, 0, 0), (512, 64))
        water.paste((0, 0, 200, 255), (64, 32, 96, 64))                             # chip 2 + 16
        shadow = solid((0, 200, 0, 255), (256, 256))
        pictures = {"mc3_0": sheet, "mcw1_0": water, "mcs5_0": shadow}
        records = bytearray(23 * 2)
        records[23 + 11:23 + 13] = bytes((2, 1))                                    # chip 1 carries that water chip
        chips = [ChipSet(None, b"")] * 3 + [ChipSet(1, bytes(records))]
        self.game = SimpleNamespace(files=SimpleNamespace(image=pictures.get), chips=chips)
        chunk = bytes((1, 0, 0, 0)) + bytes((0, 1)) + bytes(4) + bytes((0, 1))
        layer = lambda **k: {f"{p}_{x}": k.get(p, (None, 0))[i] for p in ("tile", "floor", "shadow")
                             for i, x in enumerate(("at", "bytes"))}
        info = {"width": 2, "height": 1, "shadow_planes": True, "shadow_sheet": 5,
                "chip_slots": [{"mc": 3, "variant": 0}, {"mc": -1, "variant": 0}],
                "layers": [layer(tile=(0, 4), floor=(4, 2)), layer(tile=(6, 4), shadow=(10, 2))]}
        self.map = SimpleNamespace(info=info, chunk=chunk, encounters={"areas": []}, events=[])

    def pixels(self, *args, **kw):
        image, step = maps.render(self.game, self.map, *args, **kw)
        self.assertEqual((image.size, step), ((64, 32), 1))
        return image.getpixel((5, 5)), image.getpixel((40, 5))

    def test_chips_then_water_then_shadow_at_half_opacity(self):
        plain = self.pixels(water=False, shadows=False)
        self.assertEqual(plain, ((200, 0, 0, 255), (0, 0, 0, 0)))                   # chip 0 leaves a hole
        self.assertEqual(self.pixels(shadows=False)[0], (100, 0, 100, 255))
        self.assertEqual(self.pixels()[1], (0, 100, 0, 127))
        self.assertEqual(self.pixels([1])[0], (0, 0, 0, 0))

    def test_large_maps_use_whole_steps(self):
        self.assertEqual([maps.scale_for({"width": w, "height": 10}) for w in (128, 129, 255, 257)], [1, 2, 2, 4])

    def test_wrong_sheet_size_is_an_error(self):
        self.game.files = SimpleNamespace(image={"mc3_0": solid((0, 0, 0, 0), (500, 512))}.get)
        with self.assertRaises(ValueError):
            maps.render(self.game, self.map)

    def test_floor_overlay_marks_walls_only(self):
        image, step = maps.render(self.game, self.map, water=False, shadows=False)
        marked = np.asarray(maps.draw_overlays(image, self.map, step, floor=0))
        before = np.asarray(image)
        self.assertTrue((marked[:, :32] == before[:, :32]).all())
        self.assertTrue((marked[:, 32:] != before[:, 32:]).any())


class ScriptTests(unittest.TestCase):
    def setUp(self):
        rows = {("items", 5): "Tent", ("magic", 5): "Cure", ("formations", 7): "Goblin"}
        tables = SimpleNamespace(row=lambda t, i: SimpleNamespace(name=rows[t, i]) if (t, i) in rows else None)
        self.service = Ff5EventService(SimpleNamespace(tables=tables, story_text=lambda i: "Hi\nyou",
                                                       text=lambda *a: "Tule"))

    @staticmethod
    def command(op, **values):
        """A command with the given operands and zeros elsewhere, built from the opcode table."""
        out = bytes([op])
        for operand in opcodes()[op]["operands"]:
            name, kind = operand.split(":")
            given = values.get(name, [] if kind.endswith("*") else 0)
            for value in given if kind.endswith("*") else [given]:
                out += struct.pack(">" + kind[0], value)
        return out

    def test_links_name_records(self):
        self.assertEqual(self.service.links(self.command(0x50, formation=7)), [("formation 7 Goblin", "formations", 7)])
        self.assertEqual(self.service.links(self.command(0x4F, items=[5])), [("sells 5 Tent", "items", 5)])
        self.assertEqual(self.service.links(self.command(0x4F, type=1, items=[5])), [("sells 5 Cure", "magic", 5)])

    def test_an_operand_from_a_variable_is_no_link(self):
        self.assertEqual(self.service.links(self.command(0x50, formation=7, i1=1)), [])

    def test_messages_show_their_text(self):
        self.assertIn('"Hi / you"', self.service.packets([self.command(0x00, text=1)])[0].text)


class PageTests(unittest.TestCase):
    """The window with no FF5 files: every page opens and says what to load."""

    def test_pages_without_files(self):
        import tkinter as tk
        from ffd.gui_core import app as module
        from ffd.gui_core import editions, registry
        from ffd.gui_core.app import FFDApp
        with mock.patch.object(module, "load_config", dict), mock.patch.object(module, "save_config", lambda _c: None), \
                mock.patch.object(module, "get_last_project", lambda: None):
            self.addCleanup(gc.collect)  # runs last: Tk freed later, on another test's worker thread, aborts Python
            try:
                app = FFDApp()
            except tk.TclError as exc:
                self.skipTest(str(exc))
            errors = []
            app.report_callback_exception = lambda *e: errors.append(e[1])
            try:
                app.withdraw()
                app.show("data")
                ffd_page = app._shown
                app.choose_edition(editions.BY_KEY["ff5-android"])
                self.assertIsNot(app._shown, ffd_page)              # same entry, FF5's own page
                self.assertEqual(app._current, "data")
                nav = [app.nav.item(i, "text") for g in app.nav.get_children() for i in app.nav.get_children(g)]
                self.assertEqual(nav, ["Sources", "Export", "Maps", "Script Tools", "Gallery", "Effect Player", "Data Browser", "Compare", "Text", "Music"])
                for view in registry.VIEWS:
                    for page in view.other.get("ff5", ()):
                        self.assertIsInstance(app.open_view(page.cls), page.cls, page.target)
                        app.update()
                from ffd.browser.tab import DataBrowserTab
                from ffd.titles.ff5.views import Ff5DataBrowserTab
                own = app.open_view(Ff5DataBrowserTab)
                self.assertIn("Final Fantasy V", own.note.cget("text"))
                self.assertNotIsInstance(app.open_view(DataBrowserTab), Ff5DataBrowserTab)
                self.assertEqual(app.edition.family, "ffd")         # a jump switches the game
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


@unittest.skipUnless(OBB, "set FF5_ANDROID_OBB to your Final Fantasy V .obb")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = FFData()
        data.set_archive("obb", OBB)
        cls.game = game_of(data)

    def test_tables(self):
        tables = self.game.tables
        counts = {k: len(tables.rows(k)) for k in ("magic", "items", "monsters", "jobs", "formations", "shops")}
        self.assertEqual(counts, {"magic": 571, "items": 300, "monsters": 503, "jobs": 27, "formations": 639, "shops": 58})
        for key in tables.specs:
            for row in tables.rows(key):
                for label, table, i in row.links:
                    self.assertIsNotNone(tables.row(table, i), (key, row.id, label, table, i))

    def test_every_map_draws(self):
        for key in self.game.map_refs:
            game_map = self.game.map(*key)
            image, step = maps.render(self.game, game_map)
            self.assertEqual(image.width * step // maps.CHIP, game_map.info["width"])

    def test_effects_have_names_and_draw(self):
        from ffd.services.effects import EffectSession
        from ffd.titles.ff5.effects import EffectNames, Ff5Assets
        names, session = EffectNames(self.game), EffectSession(Ff5Assets(self.game))
        self.assertEqual([n for _b, n in session.index()], [10, 28, 34, 14, 411, 34, 51, 3, 35])
        fire = next(r for r in self.game.tables.rows("magic") if r.id == 1)
        self.assertIn(fire.name, names.effect_name(4, fire.fields["cast_effect"] - 1))
        self.assertEqual(names.copies[5, 4], (4, 363))                    # Shiva's stands in both banks
        session.load(4, fire.fields["cast_effect"] - 1)
        frames = [session.render(f) for f in range(0, session.duration, 8)]
        self.assertGreater(max(r.stats["pixels"] for r in frames), 1000)
        self.assertEqual([m for r in frames for m in r.stats["missing"]], [])

    def test_every_script_lists(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(export.export(self.game, Path(folder), ["scripts", "text", "tables"], lambda _s: None),
                             584 + 19 + 2 * len(self.game.tables.specs))


if __name__ == "__main__":
    unittest.main()
