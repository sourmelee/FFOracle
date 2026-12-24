"""Final Fantasy IV and The After Years for phones: dumps apart and joined. Two small made-up dumps always run; the retail
tier needs ``$FF4_PHONE`` and ``$FF4AY_PHONE`` (folders with the dumps), and ``$FF4_SNES_ROM`` / ``$FF4_SNES_USA_ROM`` for the cartridges."""
import io
import os
import re
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

from ffd.data.ffdata import FFData
from ffd.titles import open_title
from ffd.titles.ff4phone.data import JAPAN, JOINED, UNNAMED, VARIANT, choose_view, game_of
from ffd.titles.ff4phone.export import PARTS, export
from ffd.titles.ff4phone.scripts import PhoneAiService, PhoneEventService
from ffd.titles.ffsentinel import tool

FOLDERS = {"ff4-phone": os.environ.get("FF4_PHONE", ""), "ff4ay-phone": os.environ.get("FF4AY_PHONE", "")}
CODES = {"u8": "B", "i8": "b", "u16": "H", "i16": "h", "u32": "I", "i32": "i"}


def record(fields, **values):
    """A record of the layout that ``ff4_phone.py`` describes; what is not named is 0."""
    out = b""
    for word in fields.split():
        kind, name = word.split(":")
        if "/" in name:
            value = shift = 0
            for part in name.split(","):
                key, width = part.split("/")
                value |= values.get(key, 0) << shift
                shift += int(width)
            out += struct.pack("<" + CODES[kind], value)
        elif kind == "text":
            text = values.get(name, "").encode("cp932")
            out += bytes((len(text),)) + text
        else:
            name, _, count = name.partition("*")
            given = values.get(name, [0] * int(count or 1))
            out += struct.pack("<%d%s" % (int(count or 1), CODES[kind]), *(given if count else [given] if name in values else given))
    return out


def pack(parts, big=False):
    """One group of files as the games store them."""
    e, at, places = ">" if big else "<", 4 + 4 * (len(parts) + 1), []
    for part in parts:
        places.append(at)
        at += len(part)
    return struct.pack(f"{e}2H{len(parts) + 1}I", 1, len(parts), *places, at) + b"".join(parts)


def archive(files):
    """The archive of a chapter: every file in a zip of its own."""
    def zipped(raw):
        body = io.BytesIO()
        with zipfile.ZipFile(body, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("0", raw)
        return body.getvalue()
    blocks, rows, names, at = b"", [], b"", 20
    for name, raw in sorted(files.items()):
        block = zipped(raw)
        rows.append((name.encode("cp932"), at, len(block), len(raw)))
        blocks += block
        at += len(block)
    table, first = struct.pack("<I", len(rows)), 4 + 24 * len(rows)
    for name, place, size, whole in rows:
        table += struct.pack("<6I", first + len(names), len(name), place, size, 0, whole)
        names += name
    directory = zipped(table + names)
    return struct.pack(">5I", 0, 0, 20 + len(blocks) + len(directory), 20 + len(blocks), len(directory)) + blocks + directory


def gif(colour):
    from PIL import Image
    image = Image.new("P", (80, 72), 1)
    image.putpalette([0, 0, 0, *colour])
    body = io.BytesIO()
    image.save(body, "GIF")
    return body.getvalue()


def field_map(name, points, song=3):
    """A map of 4 x 4 tiles without a tileset. ``points``: (id, kind, x, y, tail from byte 18, commands)."""
    raw = name.encode("cp932").ljust(32, b"\0") + bytes((1, 255, 255, 0, 0, 4, 4, 0, 0, song, 7, 1, 1, 10, 0, 0, 1, 1, 0, 0, 1, len(points))) + bytes(16) + bytes(16)
    raw += bytes((1,)) + struct.pack(">2BH", 100, 0, 5)
    for number, kind, x, y, tail, script in points:
        raw += (bytes((number, x, y, 1, 1, kind)) + bytes(12) + tail).ljust(34, b"\0") + struct.pack(">H", len(script))
        raw += b"".join(bytes((op, len(d))) + d for op, d in script)
    return raw


def dump(chapter, monsters, colour, later=False, said="", name="Town"):
    P = tool("ff4_phone")
    members, levels = 40 if later else 15, record(P.LEVEL, exp=5, hp_low=1, hp_high=2) * 99
    figure = struct.pack(">2H", 4, 4 + len(gif(colour))) + gif(colour)
    say = struct.pack(">h4B", 0, 1, 0, 0, 0)
    chest = bytes(4) + (bytes((9, 0)) + struct.pack(">h", 1) + bytes(3) + struct.pack(">h", 5) if later else struct.pack(">hBh", 9, 0, 1) + bytes(3) + struct.pack(">h", 5))
    maps = [field_map(name, [(1, 0, 2, 2, struct.pack(">h", 1), [(0, say), (0x57, b"")]), (2, 3, 1, 1, chest, [])])]
    text = said.encode("cp932")
    messages = struct.pack("<h", len(text)) + text if later else bytes(2 * 150) + struct.pack("<hB", len(text), 0) + text      # 150 speakers before the texts
    return {"start.dat": bytes((chapter,)) + record("text:title", title=f"part {chapter}") + b"".join(
                record(P.MEMBER.replace("magic*3", "magic*2") if later else P.MEMBER, name=f"M{i}", figure=0) for i in range(members)),
            "fld/level.dat": pack([levels] * members),
            "ene/monster.dat": struct.pack("<h", len(monsters)) + b"".join(record(P.MONSTER, name=n, hp=hp, weak=1) for n, hp in monsters),
            "item.dat": struct.pack("<h", 2) + b"".join(record(P.ITEM + (" u8:equip_high" if later else ""), name=n, kind=1) for n in ("-", "Claw")),
            "magic.dat": struct.pack("<h", 1) + record(P.SPELL, name="Fire"), "abirity.dat": struct.pack("<h", 1) + record(P.ABILITY, name="Fight"),
            "btl/form.bin": struct.pack("<1024H", *([0] * 5), 2048, *([0] * 1018)) + bytes((2,)) + struct.pack("<HhhB", 1, 3, 4, 0) * 2 + bytes((0,)),
            "btl/eth.bin": struct.pack("<2H", 0, 4) + struct.pack("<H", 0) + b"\x10\x00\x00\x41", "fld/message.dat": messages, "fchp/chpk.dat": pack([figure], True),
            "fmp/mpidx.dat": struct.pack("<2H", 1, 100), "fmp/mpk.dat": pack(maps, True)}


def scratchpad(folder, name, files, scenario=None):
    raw = bytearray(64 + 779_264)
    raw[:16] = struct.pack("<I", 779_264) + b"\xff" * 12
    for place, held in ((25_600, files), (722_048, scenario)):
        if held:
            body = archive(held)
            raw[64 + place:64 + place + len(body)] = body
    path = Path(folder, name)
    path.write_bytes(raw)
    return path


class MadeUp(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.first = scratchpad(self.folder, "a.sp", dump(0, [("Imp", 6), ("Bat", 9), ("Old", 1)], (200, 0, 0), said="Hello"))
        self.last = scratchpad(self.folder, "b.sp", dump(3, [("Imp", 6), ("Bat", 11), ("", 0), ("New", 5)], (0, 0, 200), said="Good night"))
        self.data = FFData()

    def load(self, *paths):
        from ffd.files_io import sources
        done, failed = sources.add_all(self.data, paths)
        self.assertEqual(failed, [])
        return [f.key for f in done]

    def test_a_dump_says_which_chapter_it_is(self):
        self.assertEqual(open_title(self.last).key, "ff4-phone:3")
        later = scratchpad(self.folder, "c.sp", dump(2, [("Imp", 6)], (0, 9, 0), later=True))
        self.assertEqual((open_title(later).key, open_title(later).version), ("ff4ay-phone:2", "part 2"))
        blank = self.folder / "blank.sp"
        blank.write_bytes(bytes(4) + b"\xff" * 12 + b"\xff" * 48 + bytes(778_240))
        with self.assertRaisesRegex(ValueError, "blank"):
            open_title(blank)

    def test_a_second_dump_of_a_chapter_gets_a_field_of_its_own(self):
        other = scratchpad(self.folder, "a2.sp", dump(0, [("Imp", 7)], (200, 0, 0)))
        self.assertEqual(self.load(self.first, other, self.last), ["ff4-phone:0", "ff4-phone:more1", "ff4-phone:3"])
        self.assertEqual(self.load(other), ["ff4-phone:more1"])                        # again: the same field
        self.assertEqual(len(game_of(self.data, "ff4-phone").views), 4)

    def test_a_project_puts_every_dump_back_into_its_field(self):
        from unittest import mock
        from ffd.project import serialize
        other = scratchpad(self.folder, "a2.sp", dump(0, [("Imp", 7)], (200, 0, 0)))
        self.load(self.first, other, self.last)
        with mock.patch.object(serialize, "remember_project"):
            path = serialize.save_project(self.data, self.folder / "p.ffdproj")
            again = FFData()
            result = serialize.apply_project(again, serialize.load_project(path), path)
        self.assertEqual(result.warnings, [])
        self.assertEqual({k: Path(t.path).name for k, t in again.titles.items()}, {k: Path(t.path).name for k, t in self.data.titles.items()})

    def test_joined_takes_each_record_from_the_latest_chapter_that_has_it(self):
        self.load(self.first, self.last)
        game = game_of(self.data, "ff4-phone")
        self.assertEqual((game.view, game.views), (JOINED, [JOINED, "i-mode, chapter 0", "i-mode, chapter 3"]))
        found = {r.id: (r.jp, r.fields["hp"], r.fields["dumps"]) for r in game.tables.rows("monsters")}
        self.assertEqual(found, {0: ("Imp", 6, ["i-mode, chapter 3", "i-mode, chapter 0"]), 1: ("Bat", 11, ["i-mode, chapter 3"]),
                                 2: ("Old", 1, ["i-mode, chapter 0"]), 3: ("New", 5, ["i-mode, chapter 3"])})
        self.assertEqual(str(game.tables.row("monsters", 1).fields["weak"]), "1 (fire)")

    def test_the_choice_of_a_dump_holds_for_every_page(self):
        self.load(self.first, self.last)
        joined = game_of(self.data, "ff4-phone")
        choose_view(self.data, "ff4-phone", "i-mode, chapter 0")
        alone = game_of(self.data, "ff4-phone")
        self.assertEqual([r.fields["hp"] for r in alone.tables.rows("monsters")], [6, 9, 1])
        self.assertIsNot(alone, joined)
        choose_view(self.data, "ff4-phone", JOINED)
        self.assertIs(game_of(self.data, "ff4-phone"), joined)

    def test_maps_and_pictures_with_one_number_but_other_content_stay_apart(self):
        other = scratchpad(self.folder, "e.sp", dump(2, [("Imp", 6)], (0, 0, 200), name="Castle"))
        self.load(self.first, self.last, other)
        game = game_of(self.data, "ff4-phone")
        self.assertEqual([(n, game.place(n), len(game.sources(n))) for n in game._maps], [(100, "Town", 2), (100 + VARIANT, "Castle", 1)])
        self.assertEqual(game.map_label(100 + VARIANT), "100  Castle   [chapter 2]")
        figures = [p for p in game.pictures("characters") if p.key.startswith("figure")]
        self.assertEqual([p.make().getpixel((5, 5))[:3] for p in figures], [(200, 0, 0), (0, 0, 200)])
        same = scratchpad(self.folder, "d.sp", dump(1, [("Imp", 6)], (200, 0, 0)))
        self.load(same)
        self.assertEqual(sum(p.key.startswith("figure") for p in game_of(self.data, "ff4-phone").pictures("characters")), 2)

    def test_events_chests_and_monster_scripts(self):
        self.load(self.first)
        game = game_of(self.data, "ff4-phone")
        number = next(iter(game._maps))
        event, = PhoneEventService(game).events(0, number)["events"]
        self.assertIn('"Hello"', event["scripts"][0][1])
        self.assertTrue(game.starts(game.objects(number)["people"][0], event["summary"]))
        chest, = game.tables.rows("chests")
        self.assertEqual((chest.fields["flag"], int(chest.fields["what"]), int(chest.fields["battle"])), (9, 1, 5))
        self.assertEqual({x[1:] for x in chest.links}, {("items", 1), ("formations", 5)})
        self.assertEqual([line.text.strip() for line in PhoneAiService(game).listing(0, 1)[1]], ["from i-mode, chapter 0", "does spell 0 Fire", "end"])

    def test_the_after_years_has_one_byte_for_the_flag_of_a_chest(self):
        self.load(scratchpad(self.folder, "c.sp", dump(2, [("Imp", 6), ("Bat", 9)], (0, 9, 0), later=True, said="Yang")))
        chest, = game_of(self.data, "ff4ay-phone").tables.rows("chests")
        self.assertEqual((chest.fields["flag"], int(chest.fields["what"]), int(chest.fields["battle"])), (9, 1, 5))

    def test_export_writes_what_is_shown(self):
        self.load(self.first, self.last)
        out, lines = self.folder / "out", []
        count = export(game_of(self.data, "ff4-phone"), out, [k for k in PARTS if k != "music"], lines.append)
        files = [p for p in out.rglob("*") if p.is_file()]
        self.assertEqual(count, len(files))
        self.assertTrue((out / "pictures/characters/figure000_0b.png").is_file())


@unittest.skipUnless(os.environ.get("FF4_PSP_DISC"), "set FF4_PSP_DISC to your disc of Final Fantasy IV: The Complete Collection (.chd)")
class PspTests(unittest.TestCase):
    """The After Years on the PSP disc, and what the phone edition borrows from it."""

    @classmethod
    def setUpClass(cls):
        cls.data = FFData()
        cls.data.set_archive("obb", os.environ["FF4_PSP_DISC"])
        cls.game = game_of(cls.data, "ff4ay-psp")

    def test_thirteen_tales_with_tables_maps_and_words(self):
        game = self.game
        self.assertEqual((len(game.parts), len(game.views), len(game.map_numbers)), (13, 14, 1166))
        for table in game.tables.specs:
            rows = game.tables.rows(table)
            self.assertTrue(rows, table)
            self.assertEqual([x for r in rows for x in r.links if game.tables.row(x[1], x[2]) is None], [], table)
        self.assertEqual([game.tables.name(k, n) for k, n in (("monsters", 0), ("items", 1), ("spells", 1), ("characters", 0))], ["Goblin", "Flame Claws", "Hold", "Cecil"])
        self.assertEqual(len(game.tables.rows("items")), 494)
        said = game.texts()["Dialogue: Rydia's Tale"]()
        self.assertIn("Rydia", said[370])

    def test_maps_are_drawn_in_the_art_of_the_disc(self):
        game = self.game
        number = next(m for m in game.map_numbers if game.own_number(m) == 602 and game.source(m).tale == "ryd")
        image, square = game.map_image(number)
        self.assertEqual((image.size, square, game.scene(number)[0]), ((960, 1024), 32, "CN_feymarch"))
        self.assertIn("99% of the squares", "\n".join(game.notes(number)))
        self.assertIn("Feymarch", game.place(number))
        drawn = sum(game.scene(m) is not None for m in game.map_numbers)
        self.assertGreater(drawn, 950)
        plain = next(m for m in game.map_numbers if game.scene(m) is None and game.header(m)["width"] > 4)
        self.assertEqual(game.map_image(plain)[1], 16)

    def test_events_and_monster_scripts_read(self):
        service = PhoneEventService(self.game)
        lines = [p for group, _p, n in service.maps()[:150] for e in service.events(group, n)["events"] for p in service.packets(e["scripts"])]
        self.assertGreater(len(lines), 3000)
        self.assertGreater(len(PhoneAiService(self.game).scripts(0)), 300)

    def test_pictures_and_songs(self):
        for kind, least in (("characters", 900), ("monsters", 450), ("backgrounds", 62)):
            found = list(self.game.pictures(kind))
            self.assertGreaterEqual(len(found), least, kind)
            self.assertEqual(len({p.key for p in found}), len(found), kind)
            self.assertEqual(found[len(found) // 2].make().mode, "RGBA")
        songs = self.game.songs
        self.assertEqual((len(songs), songs[0]["ext"], songs[0]["make"]()[:4]), (153, ".at3", b"RIFF"))

    @unittest.skipUnless(FOLDERS["ff4ay-phone"], "set FF4AY_PHONE")
    def test_the_phone_edition_borrows_the_chapters_nobody_dumped(self):
        from ffd.files_io import sources
        data = FFData()
        sources.add_all(data, [*sorted(Path(FOLDERS["ff4ay-phone"]).rglob("*.sp")), os.environ["FF4_PSP_DISC"]])
        game = game_of(data, "ff4ay-phone")
        borrowed = [p for p in game.parts if p.borrowed]
        self.assertEqual([p.tale for p in borrowed], ["ryd", "pal", "edg", "pol", "gil", "cai", "endA", "endB", "endD"])
        self.assertTrue(all("borrowed from the PSP version" in p.label for p in borrowed))
        self.assertFalse(any(p.borrowed for p in game.bases[:len(game.bases) - len(borrowed)]))          # dumps fill a record before the disc does
        number = next(m for m in game.map_numbers if m not in game.world_numbers and game.source(m).tale == "ryd" and game.own_number(m) == 602)
        self.assertIn("never dumped", "\n".join(game.notes(number)))
        event = next(e for e in PhoneEventService(game).events(0, number)["events"] if "Rydia" in str(e["scripts"]))
        self.assertRegex(str(event["scripts"]), r"リディア.*\[.*Rydia")                                   # Japanese, the English line beside it
        self.assertEqual(game.tables.row("monsters", 0).fields["dumps"][-1][:1], "0")                    # Goblin comes from a phone dump
        self.assertIn("borrowed", game.tables.row("monsters", 450).fields["dumps"][0])
        self.assertEqual(game_of(FFData(), "ff4ay-phone"), None)


class Retail(unittest.TestCase):
    """The owner's dumps."""

    @classmethod
    def setUpClass(cls):
        from ffd.files_io import sources
        cls.data = FFData()
        paths = [p for folder in FOLDERS.values() if folder for p in sorted(Path(folder).rglob("*")) if p.suffix in (".sp", ".jar") and (p.suffix == ".sp" or p.name == "FF4O.jar")]
        if not paths:
            raise unittest.SkipTest("no dumps")
        _done, cls.failed = sources.add_all(cls.data, paths)
        for key, name in ((JAPAN, "FF4_SNES_ROM"), ("ff4-names", "FF4_SNES_USA_ROM")):
            if os.path.isfile(os.environ.get(name, "")):
                cls.data.set_title(key, os.environ[name])

    def game(self, key):
        game = game_of(self.data, key)
        if game is None:
            self.skipTest("no dumps of this edition")
        return game

    def test_every_table_fills_and_every_link_resolves(self):
        for key in FOLDERS:
            game = game_of(self.data, key)
            for table in game.tables.specs if game else ():
                rows = game.tables.rows(table)
                self.assertTrue(rows, (key, table))
                self.assertEqual([x for r in rows for x in r.links if game.tables.row(x[1], x[2]) is None], [], (key, table))

    def test_events_read_and_shops_are_named(self):
        for key in FOLDERS:
            game = game_of(self.data, key)
            if game is None:
                continue
            service = PhoneEventService(game)
            lines = [p for group, _p, n in service.maps() for e in service.events(group, n)["events"] for p in service.packets(e["scripts"])]
            self.assertGreater(len(lines), 20_000)
            self.assertFalse([p.text for p in lines if p.op == 79 and not p.text.startswith("shop: ")])

    def test_lost_dialogue_shows_the_lines_of_the_cartridge(self):
        game = self.game("ff4-phone")
        if game.japan is None:
            self.skipTest("no Japanese cartridge")
        silent = [n for n in game._maps if game.source(n).messages is None]
        self.assertGreater(len(silent), 200)
        service, borrowed, marked = PhoneEventService(game), 0, 0
        for n in silent:
            for event in service.events(0, n)["events"]:
                texts = [text for _op, text, _links in event["scripts"]]
                marked += any("text not dumped" in t for t in texts)
                borrowed += any(t.startswith("Super Famicom, ") for t in texts)
        self.assertGreater(borrowed, marked * .6)

    def test_english_names_only_where_the_number_means_the_same(self):
        game = self.game("ff4-phone")
        if game.usa is None:
            self.skipTest("no American cartridge")
        rows = {r.id: r for r in game.tables.rows("monsters")}
        self.assertEqual((rows[0].name, rows[0].jp), ("Imp", "ゴブリン"))
        self.assertEqual(rows[224].name, rows[224].jp)                                 # not on the cartridge
        self.assertNotIn("Dummy", {r.name for t in ("items", "spells", "commands") for r in game.tables.rows(t)})

    def test_pictures_songs_and_maps_draw(self):
        for key in FOLDERS:
            game = game_of(self.data, key)
            for kind in ("characters", "monsters", "tilesets", "backgrounds", "interface") if game else ():
                pictures = list(game.pictures(kind))
                self.assertEqual(len({p.key for p in pictures}), len(pictures))
                for p in pictures[::9]:
                    self.assertGreater(p.make().width, 0)
            for song in game.songs[::20] if game else ():
                self.assertEqual(song["make"]()[:4], b"MThd")
            for n in list(game.map_numbers)[::60] if game else ():
                image, tile = game.map_image(n)
                self.assertEqual(image.width % tile, 0)
            if game:
                self.assertFalse([n for n in game._maps if UNNAMED in game.place(n)])


if __name__ == "__main__":
    unittest.main()
