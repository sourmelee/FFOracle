"""Final Fantasy, 20th Anniversary Edition (PSP), the 3DS version and the old Android version. The synthetic tests need no game file. The retail tests
read your own files: set ``FF1_PSP_DISC`` (.chd, Europe), ``FF1_3DS_IMAGE`` (a decrypted .cci, Japan), ``FF1_ANDROID_APP`` (.apk, version 5);
``DAWN_ROM`` (.gba, USA) for the comparison with *Dawn of Souls*."""
import os
import random
import struct
import unittest

from ffd import titles
from ffd.comparison import editions as E
from ffd.files_io import sources
from ffd.titles.ff1psp import data, export, scripts, tables
from ffd.titles.ff1psp.textures import texture
from ffd.titles.ffsentinel import load_json, tool
from test_ff1_ff2_wsc import Retail, load

PSP, N3DS, APP, DAWN = (os.environ.get(name) for name in ("FF1_PSP_DISC", "FF1_3DS_IMAGE", "FF1_ANDROID_APP", "DAWN_ROM"))


class SchemaTests(unittest.TestCase):
    def test_what_each_card_asks_for(self):
        fields = {card.edition: [(f.key, f.optional) for f in card.fields] for card in sources.CARDS}
        self.assertEqual(fields["ff1-psp"], [("ff1-psp", False), ("ff1-3ds", True), ("ff1-android", True)])
        self.assertEqual(fields["ff1-3ds"], [("ff1-3ds", False)])
        self.assertEqual(fields["ff1-android"], [("ff1-android", False), ("ff1-psp", True), ("ff1-3ds", True)])

    def test_the_browser_joins_tables_that_exist(self):
        schema = load_json("data/ff1_psp.json")["tables"]
        for key, joined in tables.Ff1PspTables.SOURCE.items():
            for table in joined:
                self.assertIn(table if isinstance(table, str) else table[0], schema, key)
        self.assertEqual({key for key, _field in tables.Ff1PspTables.MEANING} - set(tables.Ff1PspTables.TABLES), set())
        self.assertFalse(tables.Ff1PspTables().available())
        self.assertTrue(tables.Ff1PspTables().meaning("monsters", "quick"))

    def test_numbers_beside_dawn_of_souls(self):
        reader = tool("ff1_psp")
        for kind, last in (("armour", 70), ("weapons", 64), ("spells", 115), ("monsters", 194)):
            for n in range(1, last + 1):
                self.assertEqual(reader.there(kind, reader.here(kind, n)), n)
        self.assertEqual([reader.there("armour", n) for n in (27, 28, 31, 45, 75)], [27, None, 28, None, 70])

    def test_what_is_packed(self):
        reader = tool("ff1_psp")
        self.assertEqual(reader.wp16(b"Wp16" + struct.pack("<II", 8, 0b0111) + b"abcdef" + struct.pack("<H", 3 << 5)), b"abcdefab"[:8])
        self.assertEqual(reader.unpacked(b"plain"), b"plain")

    def test_layers_by_their_names(self):
        order = tool("ff1_psp").order
        names = ["ex_map001", "map_ex01_r14", "map_ex00_f00", "map_ex03_s02", "map_ex02_ent", "map_0a_01", "map_02_00_00", "map_00"]
        self.assertEqual(sorted(names, key=order), names[::-1])
        self.assertEqual(order("map_ex01_entr"), order("map_ex01_ent"))
        self.assertIsNone(order("something_else"))

    def test_textures_as_the_reader_without_numpy(self):
        reader, lot = tool("ff1_psp_media"), random.Random(1)
        for kind, size in ((12, 8), (13, 16)):
            raw = b"xx" + lot.randbytes(32 * 16 // 16 * size)
            self.assertEqual(texture(raw, 32, 16, kind, 2).rgba(), reader.texture(raw, 32, 16, kind, 2).rgba())

    def test_an_encrypted_image_is_not_taken(self):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".cci") as file:
            file.write(bytes(0x100) + b"NCSD" + bytes(0x20000))
            file.flush()
            self.assertIsNone(titles.open_title(file.name))


class PageTests(unittest.TestCase):
    def test_pages_without_files(self):
        import gc
        import tkinter as tk
        from unittest import mock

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
                for key in data.KEYS:
                    edition = editions.BY_KEY[key]
                    app.choose_edition(edition)
                    for view in registry.VIEWS:
                        for page in view.other.get(edition.family, ()):
                            self.assertIsInstance(app.open_view(page.cls), page.cls, page.target)
                            app.update()
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


class Line(Retail):
    """What holds for each of the three. ``FILES``: the edition's own first, then what lends to it."""
    data, export, events, ai = data, export, scripts.Ff1PspEventService, scripts.Ff1PspAiService
    MEMBERS = "classes"
    ROWS = {"monsters": 203, "formations": 488, "encounters": 523, "items": 221, "weapons": 67, "armour": 75, "spells": 116, "acts": 77, "classes": 12, "levels": 588, "shops": 51, "inns": 16,
            "chests": 269, "grounds": 12, "map_headers": 260, "dungeons": 4, "hoards": 65}

    @classmethod
    def setUpClass(cls):
        cls.game = data.game_of(load(*cls.FILES), cls.KEY)

    def test_the_cartridge_is_known(self):
        title = titles.open_title(self.FILES[0])
        self.assertEqual((title.key, title.version, self.game.version), (self.KEY, self.REGION, self.VERSION))

    def test_pictures_text_and_sound(self):
        for kind, count in self.PICTURES.items():
            found = list(self.game.pictures(kind))
            self.assertEqual((len(found), len({p.key for p in found})), (count, count), kind)
            for p in found[::17]:
                self.assertTrue(p.make().getbbox(), p.key)
        keys = {kind: {p.key for p in self.game.pictures(kind)} for kind in ("monsters", "characters", "effects")}
        for table in ("monsters", "classes", "weapons"):
            named = [self.game.picture_of(table, row) for row in self.game.tables.rows(table)]
            self.assertEqual([at for at in named if at and at[1] not in keys[at[0]]], [], table)
        self.assertEqual(len(self.game.texts()["All text"]()), self.TEXTS)
        songs = self.game.songs
        self.assertEqual((len(songs), len(self.game.samples)), self.SONGS)
        if songs:
            self.assertEqual((songs[31]["make"]()[:4], self.game.samples[1]["make"]()[:4], songs[31]["ext"]), (b"RIFF", b"RIFF", ".wav"))

    def test_every_line_that_is_said(self):
        """Nothing that somebody says is left without words, whichever map the script went to. Lines 0 and 70 are empty, as in *Dawn of Souls*."""
        service, empty = scripts.Ff1PspEventService(self.game), []
        for number in self.game.every_map[:135]:
            for event in service.events(service.BY_MAP, number)["events"]:
                empty += [(number, text) for _op, text, links in event["scripts"] if any(kind == "dialogue" and n not in (0, 70) for kind, n in links) and text.rstrip().rpartition(" text ")[2].isdigit()]
        self.assertEqual(empty, [])


@unittest.skipUnless(PSP and N3DS, "set FF1_PSP_DISC and FF1_3DS_IMAGE to your files")
class PspTests(Line, unittest.TestCase):
    KEY, FILES, REGION = "ff1-psp", (PSP, N3DS), "Europe"
    VERSION = "PSP (20th Anniversary), Europe; tables, shops, chests and scripts borrowed from the 3DS version"
    MAPS, LOOK_AT, EVENTS, TEXTS, SONGS = (260, 67), (0, 1, 31, 58, 149, 212, 259), 2959, 3469, (39, 275)
    PICTURES = {"characters": 239, "monsters": 203, "tilesets": 84, "backgrounds": 238, "effects": 67}

    def test_values(self):
        game = self.game
        self.assertEqual([game.tables.row("monsters", 202).fields[k] for k in ("hp", "source")], [42000, "borrowed from the 3DS version"])
        self.assertEqual((game.place(58), game.place(212), game.item(0x300 + 28)), ("Cornelia", "Labyrinth of Time, map 212", "Maximillian"))
        self.assertEqual(game.tables.row("encounters", 2000 + 10 * (212 - 135) + 7).fields["where"], "212  Labyrinth of Time, map 212, later")
        self.assertTrue(all("(borrowed)" in spec.label for spec in game.tables.specs.values()))
        self.assertIn("up to 5 minutes", game.tables.row("encounters", 2770).fields["where"])

    def test_without_a_lender(self):
        """The disc alone shows what it has in the open, and says what is missing."""
        game = data.game_of(load(PSP), "ff1-psp")
        self.assertFalse(game.open)
        self.assertIn("encrypted", game.version)
        self.assertEqual({key: len(game.tables.rows(key)) for key in game.tables.specs}, {"monsters": 203, "items": 221, "weapons": 67, "armour": 75, "spells": 102, "classes": 12})
        self.assertIn("encrypted", game.tables.row("monsters", 0).fields["numbers"])
        self.assertEqual((scripts.Ff1PspEventService(game).maps(), scripts.Ff1PspAiService(game).scripts(0), len(game.map_numbers)), ([], [], 260))
        self.assertEqual((game.place(58), game.place(12), game.place(212)), ("Cornelia", "Elfheim: white magic", "Labyrinth of Time, map 212"))
        self.assertIn("load the 3DS version", scripts.Ff1PspAiService(game).note)
        image, tile = game.map_image(58)
        self.assertEqual((image.size, tile), ((49 * 32, 38 * 32), 32))
        self.assertTrue(game.notes(58) and next(iter(game.pictures("monsters"))).make().getbbox())
        self.assertGreater(len(game.texts()["All text"]()), 1900)


@unittest.skipUnless(N3DS, "set FF1_3DS_IMAGE to your decrypted image of Final Fantasy for 3DS")
class N3dsTests(Line, unittest.TestCase):
    KEY, FILES, REGION, VERSION = "ff1-3ds", (N3DS,), "Japan", "Nintendo 3DS, Japan"
    MAPS, LOOK_AT, EVENTS, TEXTS, SONGS = (260, 67), (0, 1, 58, 198, 259), 2959, 3469, (39, 275)
    PICTURES = {"characters": 239, "monsters": 203, "tilesets": 84, "backgrounds": 117, "effects": 67}

    @unittest.skipUnless(DAWN, "set DAWN_ROM to your Final Fantasy I & II: Dawn of Souls .gba (USA)")
    def test_beside_dawn_of_souls(self):
        sides = {s.key: s for s in E.sides(load(DAWN, N3DS))}
        compared, out = E.Comparison(sides["ff1-gba"], sides["ff1-3ds"]), {}
        for part, key, _label, make, check in compared.sections():
            if part in ("tables", "scripts"):
                out[key or part] = {k: v for k, v in E.tally([check(p) for p in make()]).items() if v and k not in (E.SAME, E.WORDING, E.RENAMED)}
        self.assertEqual({k: v for k, v in out.items() if v}, {
            "monsters": {"different": 1, "only B": 8}, "formations": {"only B": 247}, "encounters": {"different": 23, "only B": 240}, "items": {"different": 9, "only B": 8}, "weapons": {"only B": 3}, "armour": {"only B": 5},
            "spells": {"only B": 1}, "acts": {"only B": 8}, "classes": {"different": 12}, "levels": {"different": 534}, "chests": {"only B": 13}, "map_headers": {"different": 23, "only B": 48}, "scripts": {"different": 8, "only B": 476}})


@unittest.skipUnless(APP and PSP, "set FF1_ANDROID_APP and FF1_PSP_DISC to your files")
class AndroidTests(Line, unittest.TestCase):
    KEY, FILES, REGION = "ff1-android", (APP, PSP), "version 5"
    VERSION = "Android (old version), version 5; texts, maps and pictures borrowed from the PSP version"
    ROWS = {**{k: v for k, v in Line.ROWS.items() if k not in ("dungeons", "hoards")}, "encounters": 118, "shops": 54, "map_headers": 120}
    MAPS, LOOK_AT, EVENTS, TEXTS, SONGS = (120, 67), (0, 1, 31, 58), 1746, 3329, (0, 0)
    PICTURES = {"characters": 239, "monsters": 203, "tilesets": 66, "backgrounds": 238, "effects": 67}

    @unittest.skipUnless(N3DS, "set FF1_3DS_IMAGE to your file")
    def test_recordings_of_the_3ds(self):
        """The PSP lends the pictures, the 3DS version its songs."""
        game = data.game_of(load(APP, PSP, N3DS), "ff1-android")
        self.assertEqual((game.files_from, len(game.songs), len(game.samples)), ("ff1-psp", 39, 275))

    def test_the_app_alone(self):
        """Its numbers without a name for anything; no map to draw."""
        game = data.game_of(load(APP), "ff1-android")
        self.assertEqual((game.map_numbers, game.tables.row("monsters", 5).name, game.item(0x201), list(game.pictures("monsters"))), ((), "monster 5", "weapon 1", []))
        self.assertEqual({key: len(game.tables.rows(key)) for key in game.tables.specs}, {**self.ROWS, "items": game.tables.rows("items").__len__()})
        self.assertGreater(sum(len(scripts.Ff1PspEventService(game).events(g, n)["events"]) for g, _p, n in scripts.Ff1PspEventService(game).maps()), 1000)


if __name__ == "__main__":
    unittest.main()
