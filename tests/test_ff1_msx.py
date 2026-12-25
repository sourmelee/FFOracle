"""Final Fantasy for MSX2. The synthetic tests need no game file. The retail tests read your own files: set ``FF1_MSX_DISK`` to the Japanese
game disk (.dsk), ``FF1_MSX_ENGLISH`` to the one with the English translation, ``FF1_NES_ROM`` and ``FF1_NES_USA_ROM`` for the comparison."""
import gc
import os
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from ffd import titles
from ffd.comparison import editions as compare
from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.titles.ff1msx import export
from ffd.titles.ff1msx.data import ENGLISH, KEY, SONGS, game_of
from ffd.titles.ff1msx.pictures import SCREENS
from ffd.titles.ff1msx.scripts import Ff1MsxAiService, Ff1MsxEventService
from ffd.titles.ff1msx.tables import MEANING, Ff1MsxTables
from ffd.titles.ff1nes.data import MAPS, NAMES, WORLD
from ffd.titles.ff1nes.tables import TABLES
from ffd.titles.ffsentinel import load_json, tool

DISK, TRANSLATED, CARTRIDGE, USA = (os.environ.get(name) for name in ("FF1_MSX_DISK", "FF1_MSX_ENGLISH", "FF1_NES_ROM", "FF1_NES_USA_ROM"))


def load(*paths):
    data = FFData()
    for path in paths:
        sources.add(data, path)
    return data


class DetectionTests(unittest.TestCase):
    def test_another_disk_is_not_taken(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "user.dsk"
            path.write_bytes(bytes(titles.MSX_DISK))
            self.assertIsNone(titles.open_title(path))
            self.assertRaises(ValueError, sources.recognise, path)

    def test_the_edition_has_a_card_with_everything_that_lends_english(self):
        fields = [(f.kind, f.key, f.optional) for card in sources.CARDS if card.edition == KEY for f in card.fields]
        self.assertEqual(fields, [("title", KEY, False), ("title", "ff1-msx-user", True), ("patch", KEY, True), ("title", ENGLISH, True), ("title", NAMES, True)])

    def test_which_disks_fit_where(self):
        disk = lambda version: mock.Mock(key=KEY, version=version, also=())
        self.assertTrue(titles.fits(ENGLISH, disk("English translation of 25 March 2023")))
        self.assertFalse(titles.fits(ENGLISH, disk("Japan")))
        self.assertTrue(titles.fits(KEY, disk("English translation of 25 March 2023")))


class SchemaTests(unittest.TestCase):
    schema = load_json("data/ff1_msx.json")

    def test_meanings_belong_to_tables_of_the_browser(self):
        self.assertEqual({key for key, _field in MEANING} - set(TABLES), set())
        self.assertNotIn("critical_in_fact", Ff1MsxTables().specs["weapons"].columns)

    def test_places_of_the_cartridge_are_named_as_such(self):
        tables = Ff1MsxTables()
        self.assertEqual(tables.meaning("monsters", "hits"), "how many times it strikes | HIGH | as on the Famicom, there at 0C:A5BC")
        self.assertTrue(tables.meaning("spells", "chance").startswith("on the Famicom: "))
        self.assertIn("BATTLE.COM 91FA", tables.meaning("weapons", "critical"))

    def test_songs_have_numbers_of_the_cartridge(self):
        numbers = self.schema["songs"]["famicom"]
        self.assertEqual((len(numbers), len(set(numbers.values()))), (21, 21))
        self.assertLessEqual(set(SONGS), set(numbers))

    def test_a_song_is_read_by_its_commands(self):
        sound = tool("ff1_msx_sound")
        track = bytes([0x33 - 8, 0x93 + 11, 1, 0x25, 4, 0])        # an octave, a length, three commands, the end
        song = sound.Song((1).to_bytes(2, "little") + (4 + len(track)).to_bytes(2, "little") + track + bytes(2))
        self.assertEqual(len(song.tracks), 1)
        self.assertEqual([name for _place, name, _n, _more in song.listing(0)[0]], ["octave", "length", "note", "rest", "note", "end"])

    def test_a_picture_counts_what_comes_twice(self):
        media = tool("ff1_msx_media")
        head = bytes([5, 0]) + b"".join(v.to_bytes(2, "little") for v in (0, 0, 3, 2)) + bytes(6)
        got, end = media.unpack(head + bytes([0x70, 0]) * 16 + bytes([0x12, 0x12, 3]) + bytes([0x10, 0x20, 0x30]))
        self.assertEqual((got.wide, got.high, got.dots.hex()), (6, 2, "010201020102" + "010002000300"))
        self.assertEqual(end, 0x30 + 6)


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
                self.assertIn("Load the game disk of Final Fantasy for MSX2", app.open_view(registry.BY_KEY["data"].other[edition.family][0].cls).note.cget("text"))
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


@unittest.skipUnless(DISK, "set FF1_MSX_DISK to your Final Fantasy for MSX2")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load(DISK)
        cls.game = game_of(cls.data, KEY)

    def test_what_the_file_is(self):
        self.assertEqual((sorted(self.data.titles), self.game.version), ([KEY], "MSX2, Japan"))

    def test_every_table_has_its_rows_and_every_byte_a_field(self):
        tables = self.game.tables
        self.assertEqual({key: len(tables.rows(key)) for key in ("monsters", "formations", "weapons", "armour", "spells", "classes", "levels", "chests", "map_headers")},
                         {"monsters": 128, "formations": 128, "weapons": 40, "armour": 40, "spells": 92, "classes": 12, "levels": 294, "chests": 256, "map_headers": 61})
        for key in ("monsters", "formations", "weapons", "armour", "spells", "acts", "levels"):
            row = tables.rows(key)[0]
            self.assertEqual(sorted({b for bytes_ in tables.byte_map(key).values() for b in bytes_}), list(range(len(row.body))), key)
        self.assertEqual(tables.meaning("spells", "chance").rpartition("| ")[2], "BDATA.TBL 01E0")

    def test_what_is_not_as_on_the_famicom(self):
        tables = self.game.tables
        self.assertEqual([tables.row("items", n).fields["price"] for n in (80, 81)], [10_000, 15_000])
        self.assertEqual(tables.row("classes", 8).fields["magic_defence_a_level"], 4)
        self.assertEqual({tables.row("encounters", n).fields["rate"] for n in (0, 0x40, 0x42)}, {10})
        self.assertEqual([self.game.song(n) for n in (0, 8, 12, 22, 23, 52)], [7, 8, 14, 10, 9, 12])
        self.assertNotIn("critical_in_fact", tables.row("weapons", 0).fields)

    def test_people_and_who_is_hidden(self):
        hidden = {p["who"] for number in range(MAPS) for p in self.game.objects(number)["people"] if not p["there"]}
        self.assertEqual(hidden, {0x12, 0x13, 0x19, 0x1A, 0x3F, 0x40, 0x41})
        people = self.game.people
        self.assertEqual([line for _conditions, line, _effects in people.rules(0x7F)], [157, 148])
        self.assertEqual([line for _conditions, line, _effects in people.rules(0x09)], [21, 22, 241, 24])
        self.assertIn("into map 24", " ".join(text for _op, text, _links in people.record(0x03)))

    def test_events_and_their_index(self):
        service = Ff1MsxEventService(self.game)
        self.assertTrue(all(service.events(group, number)["events"] for group, _pack, number in service.maps()))
        self.assertTrue(service.usage_index()["dialogue", 157])

    def test_the_rule_of_monsters_tells_how_they_wake(self):
        _head, lines = Ff1MsxAiService(self.game).listing(0, 40)
        self.assertIn("0 to 80", lines[1].text)

    def test_pictures(self):
        for kind, count in (("characters", 125), ("monsters", 128), ("tilesets", 19), ("backgrounds", 16), ("effects", 59), ("interface", len(SCREENS))):
            found = list(self.game.pictures(kind))
            self.assertEqual((len(found), len({p.key for p in found})), (count, count), kind)
            self.assertTrue(all(p.make().width for p in found[::7]), kind)

    def test_maps(self):
        image, scale = self.game.map_image(8)
        self.assertEqual((image.size, scale), ((1024, 1024), 16))
        self.assertEqual(self.game.map_image(WORLD)[0].size, (2048, 2048))
        found = self.game.objects(8)["people"]
        empty = Counter(self.game.media.picture(8, people=False).rgb()[2])
        self.assertTrue(found and Counter(image.tobytes()) != empty)

    def test_songs_and_sounds(self):
        songs = self.game.songs
        self.assertEqual((len(songs), songs[0]["name"], songs[-1]["name"]), (39, "song01_prero", "sound18"))
        self.assertEqual(next(s for s in songs if s["number"] == 11)["where"], ["nothing plays it"])
        for song in songs[::5]:
            self.assertEqual(song["make"]()[:4], b"MThd", song["name"])

    def test_export(self):
        with tempfile.TemporaryDirectory() as folder:
            count = export.export(self.game, Path(folder), ("tables", "text", "scripts"))
            self.assertEqual(count, sum(1 for p in Path(folder).rglob("*") if p.is_file()))
            self.assertTrue((Path(folder) / "text" / "lines_of_people_and_squares.csv").is_file())

    @unittest.skipUnless(TRANSLATED, "set FF1_MSX_ENGLISH to the disk with the translation")
    def test_the_translated_disk_beside_the_japanese_one_whichever_comes_first(self):
        for paths in ((DISK, TRANSLATED), (TRANSLATED, DISK)):
            data = load(*paths)
            self.assertEqual(sorted(data.titles), [KEY, ENGLISH])
            game = game_of(data, KEY)
            self.assertEqual((game.version, game.item(0x1D)), ("MSX2, Japan, with English borrowed from a fan translation", "ナイフ (Small [knife])"))
        sources.remove(data, sources.BY_KEY["title", ENGLISH])
        self.assertEqual(game_of(data, KEY).item(0x1D), "ナイフ")

    @unittest.skipUnless(TRANSLATED, "set FF1_MSX_ENGLISH to the disk with the translation")
    def test_the_translated_disk_by_itself(self):
        game = game_of(load(TRANSLATED), KEY)
        self.assertEqual((game.version, game.item(0x1D), game.short("menus", 7)), ("MSX2, English translation of 25 March 2023", "Small [knife]", "The stolen CROWN."))
        self.assertEqual([r.body for r in game.tables.rows("monsters")], [r.body for r in self.game.tables.rows("monsters")])

    @unittest.skipUnless(TRANSLATED, "set FF1_MSX_ENGLISH to the disk with the translation")
    def test_the_translation_as_a_patch(self):
        old, new = (Path(p).read_bytes() for p in (DISK, TRANSLATED))
        patch = b"PATCH" + b"".join(at.to_bytes(3, "big") + (512).to_bytes(2, "big") + new[at:at + 512] for at in range(0, len(new), 512) if new[at:at + 512] != old[at:at + 512]) + b"EOF"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "english.ips"
            path.write_bytes(patch)
            game = game_of(load(DISK, path), KEY)
            self.assertEqual((game.version, game.item(0x1D)), ("MSX2, Japan, with English borrowed from a fan translation", "ナイフ (Small [knife])"))

    @unittest.skipUnless(USA, "set FF1_NES_USA_ROM to your American Final Fantasy")
    def test_english_of_the_american_cartridge(self):
        self.assertEqual(game_of(load(DISK, USA), KEY).item(0x1D), "ナイフ (Small [knife])")

    @unittest.skipUnless(CARTRIDGE, "set FF1_NES_ROM to your Japanese Final Fantasy")
    def test_beside_the_famicom(self):
        sides = {side.key: side for side in compare.sides(load(DISK, CARTRIDGE))}
        both = compare.Comparison(sides["ff1-nes"], sides[KEY])
        states = lambda pairs, check: Counter(check(pair).state for pair in pairs())
        found = {(part, key if isinstance(key, str) else label): states(pairs, check) for part, key, label, pairs, check in both.sections() if part in ("tables", "texts", "scripts", "battle")}
        same = compare.SAME
        for table in ("monsters", "formations", "weapons", "armour", "spells", "acts", "levels", "shops", "chests"):
            self.assertEqual(set(found["tables", table]), {same}, table)
        self.assertEqual({table: found["tables", table][compare.DIFFERENT] for table in ("encounters", "items", "classes", "map_headers")}, {"encounters": 7, "items": 2, "classes": 1, "map_headers": 29})
        self.assertEqual(sum(sum(v.values()) - v[same] for (part, _key), v in found.items() if part == "texts"), 1)
        self.assertEqual([v[same] for (part, _key), v in found.items() if part == "scripts"], [45])


if __name__ == "__main__":
    unittest.main()
