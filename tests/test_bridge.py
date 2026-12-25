"""The bridge between the phone and Android (``ffd/bridge``) on made-up records: nothing here comes from the games.

What needs the games is measured by ``tools/bridge.py check``."""
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PIL import Image  # noqa: E402

from ffd.bridge import art, chapter, effects, ends, files, language, maps, packs, rebuild, scripts, switch, tables, twins  # noqa: E402
from ffd.bridge.records import AndroidMap, Event, Layer, PhoneMap  # noqa: E402
from ffd.bridge.scripts import Report  # noqa: E402
from ffd.effects.archive import AnmRecord, EfcRecord  # noqa: E402
from ffd.mobile import anim, images  # noqa: E402


def phone_map(width=20, height=8, **k):
    m = PhoneMap(tilesets=(3, -1), palettes=(1, 0), width=width, height=height, map_flags=1, colour=0xFF102030, song=16, name="城".encode("cp932"), **k)
    m.cells = [[(x * 7 + y * 3) % 200 + 1 for y in range(height) for x in range(width)], None]
    m.flags = 1 | 1 << 4 | 1 << 8
    head = bytearray(60)
    head[1:6] = bytes([1, 5, 6, 1, 1])
    m.events = [Event(bytes(head), [b"\x32\x05", b"\x20\x06\x00\x07\x00\x04\x03\x00\x00", b"\x57"])]
    return m


class RecordTests(unittest.TestCase):
    def test_maps_survive_the_way_to_android_and_back(self):
        p = phone_map()
        self.assertEqual(PhoneMap.read(p.write()).write(), p.write())
        a = maps.to_android(p, 5)
        self.assertEqual(AndroidMap.read(a.write()).write(), a.write())
        self.assertEqual(a.events[0].commands[0], b"\x32\x00\x0a")                          # five frames of the phone are ten of Android
        self.assertEqual(maps.to_phone(a, p.name).write(), p.write())

    def test_a_wider_android_picture_moves_events_and_arrivals(self):
        p = phone_map()
        wide = maps.to_android(p, 5)
        for layer in wide.layers:
            if layer.cells:
                layer.cells = [c for y in range(8) for c in [250] * 3 + layer.cells[y * 20:y * 20 + 20] + [250] * 3]
        wide.width = 26
        here = twins.place(p, wide)
        self.assertEqual((here.dx, here.dy, here.width), (3, 0, 20))
        door = b"\x41\x00" + struct.pack(">5h", 9, 0, 13, 4, 1)
        corner = b"\x41\x00" + struct.pack(">5h", 9, 0, 1, 1, 1)
        moved = maps.move([door, corner], here, {9: here}, False, (20, 8), scripts.Report())
        self.assertEqual(struct.unpack(">h", moved[0][6:8])[0], 10)
        self.assertEqual(moved[1], corner)                                                   # an arrival in the corner that the phone does not have
        self.assertEqual(maps.to_phone(wide, p.name, here).cells[0], p.cells[0])

    def test_tiles_that_only_android_has(self):
        a = maps.to_android(phone_map(), 5)
        report = scripts.Report()
        q = maps.to_phone(a, stand_ins={(3, 1): 77, (3, 8): None}, report=report)
        self.assertNotIn(1, q.cells[0])
        self.assertIn(77, q.cells[0])
        self.assertIn(0, q.cells[0])

    def test_android_only_commands_leave_their_line(self):
        report = scripts.Report()
        self.assertEqual(scripts.convert_all([b"\x96\x01\x02", b"\x57"], False, report), [scripts.NOTHING, b"\x57"])
        self.assertEqual(sum(report.values()), 1)

    def test_conditions_on_the_language_are_decided(self):
        condition = lambda language: b"\x3d\0\x01\x03\0\0\0\x05\0\0\0\x04\0\x09\0\0\0\x07" + struct.pack(">ihh", language, 0, 9)   # noqa: E731
        out = chapter.fold([condition(0), condition(1)], scripts.Report())
        self.assertEqual(out, [scripts.NOTHING, b"\x3f\0\x09"])


class ContainerTests(unittest.TestCase):
    def test_packs_directories_and_scratchpads(self):
        rows = [b"abc", b"", b"defg"]
        self.assertEqual(packs.read_pack(packs.write_pack(rows)), rows)
        directory = [[(1, 5), (300, 70000)], [(2, 9)]]
        self.assertEqual(packs.read_directory(packs.write_directory(directory))[1], directory)
        files = {"snd.dat": bytes(5000), "boot_data.dat": b"x" * 40, "a.dat": b"short"}
        raw, over = packs.write_scratchpad(bytes(packs.DUMP + packs.DIRECTORY), files)
        self.assertEqual((len(raw), over), (packs.DUMP + packs.SIZE, 0))
        found = packs.read_scratchpad(raw)[1]
        self.assertEqual(dict(found), files)
        self.assertEqual(list(found), sorted(files))                                         # the phone's program searches by halves

    def test_a_chapter_that_is_too_large_says_by_how_much(self):
        import random
        raw, over = packs.write_scratchpad(bytes(packs.DUMP + packs.DIRECTORY), {"a.dat": random.Random(1).randbytes(900_000)})
        self.assertGreater(over, 100_000)
        self.assertEqual(len(raw), packs.DUMP + packs.SIZE + over)

    def test_ledger(self):
        import tempfile
        ledger = switch.Originals()
        ledger.keep("map", b"converted", b"original")
        with tempfile.TemporaryDirectory() as d:
            ledger.save(os.path.join(d, "x"))
            again = switch.Originals.load(os.path.join(d, "x"))
        self.assertEqual(again.of("map", b"converted"), b"original")
        self.assertIsNone(again.of("map", b"edited"))


class TableTests(unittest.TestCase):
    def test_merge_takes_the_values_asked_for_and_the_phones_pictures(self):
        name = b"\x01a\x01b"
        ours, theirs = bytes(24), bytes([9]) + bytes(23)
        phone, android = [(name, ours)], [(name, theirs), (name, theirs)]
        self.assertEqual(tables.merge(2, [phone], android, "phone")[0][1], ours)
        self.assertEqual(tables.merge(2, [phone], android, "android")[0][1], theirs)
        body = bytearray(54)
        body[44] = 3
        android = [(name, bytes(54))]
        self.assertEqual(tables.merge(4, [[(name, bytes(body))]], android, "android")[0][1][44], 3)

    def test_monsters_that_no_dump_has(self):
        body = bytearray(64)
        body[tables.DROP_RATE], body[61] = 10, 142
        row = tables.merge(8, [[]], [(b"\x01x", bytes(body)), (b"\x01y", bytes(body))], "phone", {1})
        self.assertIsNone(row[0])
        self.assertEqual((row[1][1][tables.DROP_RATE], row[1][1][61]), (5, 0))
        self.assertEqual(tables.read_records(tables.write_records(row), 8), (row, b""))

    def test_formations(self):
        f = tables.Formation(1003, [(7, 100, 80, 0), (8, 200, 160, 1)], [b"\x01\x02\x00\x03"], 1)
        rows = {3: f, 9: f}
        for android in (False, True):
            b = tables.write_formations(rows, android)
            self.assertEqual(len(b), 2048 + len(f.write(android)))                            # alike records once
            self.assertEqual(tables.read_formations(b if not android else struct.pack("<2I", 1, 8) + b, android)[9].enemies, f.enemies)
        there = tables.move_formation(tables.move_formation(f, False), True)
        self.assertTrue(all(abs(a[1] - b[1]) <= 2 and abs(a[2] - b[2]) <= 2 for a, b in zip(there.enemies, f.enemies)))

    def test_battle_scripts_keep_their_jumps(self):
        # init hook -> an effect; main: jump over an effect and a byte that nothing reaches to the end
        effect = bytes([0x1B, 0, 0, 1, 0, 5, 2])
        body = b"\x01" + struct.pack(">h", 2 + len(effect) + 1) + effect + b"\xAA" + b"\xFF"
        hooks = struct.pack(">4h", 8 + 3, -1, -1, -1)
        phone = hooks + body
        android = tables.convert_battle_script(phone, True)
        self.assertEqual(len(android), len(phone) + 1)
        self.assertEqual(struct.unpack(">h", android[9:11])[0], 2 + len(effect) + 2)
        self.assertEqual(tables.convert_battle_script(android, False), phone)
        banks = [[phone, None, phone], [None, phone]]
        for form in (False, True):
            b = tables.write_battle_scripts(banks, form)
            self.assertEqual(struct.unpack("<I" if form else ">I", b[:4])[0], 2 if form else 12)

    def test_names_in_battle_texts(self):
        self.assertEqual(tables.name_tags("<ソール>「<cha1>」<水晶の目><ite<bsv0>>", {"ソール": 0}), "<cha0>「<cha1>」＜水晶の目＞<ite<bsv0>>")

    def test_names_break_where_the_phone_breaks_them(self):
        for text, rows in (("天空樹　上層部", "天空樹　\n上層部"), ("海底神殿　２Ｆ", "海底神殿　２Ｆ"), ("クリスタルの神殿　１Ｆ", "クリスタルの\n神殿　１Ｆ"),
                           ("氷結の浸食洞　Ｂ１Ｆ", "氷結の浸食洞　\nＢ１Ｆ"), ("城", "城"), (chapter.NO_NAME, "")):
            self.assertEqual(chapter.wrap_name(text).decode("cp932"), rows)


class ArtTests(unittest.TestCase):
    def test_pictures(self):
        for size, colours in (((16, 24), 5), ((80, 144), 40), ((256, 256), 200)):
            first, second = Image.new("RGBA", size), Image.new("RGBA", size)
            for x in range(size[0]):
                for y in range(size[1]):
                    n = (x // 3 * 5 + y // 3) % colours
                    if n:
                        first.putpixel((x, y), (n, 255 - n, 7, 255))
                        second.putpixel((x, y), (n, 9, n, 255))
            pack = packs.write_pack([b"", art.write_entry([first, second])])
            for k, im in enumerate((first, second)):
                self.assertEqual(images.entry_image(pack, 1, k).convert("RGBA").tobytes(), im.tobytes())

    def test_half(self):
        im = Image.new("RGBA", (4, 4), (0, 0, 0, 0))
        im.paste((10, 20, 30, 255), (0, 0, 2, 2))
        small, uneven = art.half(im)
        self.assertEqual((small.getpixel((0, 0)), small.getpixel((1, 1))[3], uneven), ((10, 20, 30, 255), 0, 0))

    def test_animation_from_android(self):
        r = AnmRecord(n_anims=1, bindings=[(0, 0)], sprites=[[0, 0, 0, 32, 48], [0, 32, 0, 32, 48]], anims=[[2, 0, 1, 0]], loops=[[0, 8, 0]],
                      keys=[[4, 1, 0], [4, 1, 1]], parts=[[0, -16, -48, 1, 1, 0, b"\xff" * 4, 0.0], [1, -16, -48, 1, 1, 1, b"\x80\xff\xff\xff", 0.0]])
        a, cuts, size = art.android_record(r)
        self.assertEqual((a.sprites, size), ([(0, 0, 16, 24, 0), (16, 0, 16, 24, 0)], (32, 24)))
        self.assertEqual(anim.parse_anim(art.write_anim(a)), a)
        seq = a.anims[0]
        self.assertEqual((seq.loop_from, seq.loop_to, [f.duration for f in seq.frames]), (0, 1, [2, 2]))
        self.assertEqual((seq.frames[1].parts[0].x, seq.frames[1].parts[0].alpha, seq.frames[1].parts[0].attr), (-8, 128, 1))

    def test_placeholders_are_seen(self):
        im = art.placeholder_figure(16, 24, 121)
        self.assertIn((*art.STRIPE, 255), {im.getpixel((x, y)) for x in range(16) for y in range(24)})


class SaveTests(unittest.TestCase):
    """An invented phone save goes to Android and back."""

    class World:
        scenario, page, guest, guest_job = 4, 1, 19, 32
        limits = {"v946": 40, "v949": 11, "v948": 3, "v950": 999999}
        phone_exp, android_exp = [0, 100, 300, 700], [0, 100, 260, 500]
        phone_maps = {}
        android_maps = {7: AndroidMap(name=1)}

        class names:
            map_name = staticmethod(lambda number: "城".encode("cp932"))

        def place(self, number):
            return maps.Place(3, 1, 20, 15)
        way_out = lambda self, row, sign: list(row)                                               # noqa: E731

    def test_there_and_back(self):
        from ffd.bridge import saves
        from ffd.formats import android_save, save_edit
        from ffd.mobile import saves as phone
        d = phone.decode_slot(saves.empty_slot())
        d.update(chapter=4, chapter2=4, play_time_s=3600, gil=[500, 7], map_id=7, map_name="城", player=[0, 5, 6, 1], level_cap=40, f985=11)
        d["bag"][0][12] = 3
        d["party"] = [[0, 9, 19, -1, -1], [4, -1, -1, -1, -1]]
        d["event_flags"][1][2], d["event_flags"][2][0], d["event_vars"][4][3] = -5, 9, 77
        d["members"][19].update(name="エド", job=19, exp=500, equip=[300, 0, 0, 0, 5], equip_hi_raw=1)
        b = phone.encode_slot(d)
        record, lost = saves.to_android(b, self.World())
        self.assertEqual(lost, [])
        self.assertEqual(record[android_save.CHECKSUM], android_save.checksum(record))
        a = save_edit.decode_record(record)
        self.assertEqual((a["field_bytes"], a["event_vm"]["flags"]["1"][1][2], a["event_vm"]["flags"]["1"][0][2]), ([0, 8, 7, 1], 0xFFFFFFFB, 0))
        self.assertEqual((a["members"][19]["job"], a["members"][19]["exp"], a["bags"][0]["order"]), (32, 380, [12]))
        back, lost = saves.to_phone(record, self.World())
        self.assertEqual((back, lost), (b, []))


class FigureTests(unittest.TestCase):
    def test_figures_without_a_script_make_room(self):
        from types import SimpleNamespace
        from ffd.bridge import maps
        from ffd.bridge.records import Event

        def event(n, sheet=0, commands=()):
            head = bytearray(60)
            head[1], head[0x2C] = n, sheet
            return Event(bytes(head), list(commands))
        m = SimpleNamespace(events=[event(n, sheet=n % 2) for n in range(33)] + [event(40, 0, [b"\x05"]), event(41, 1, [b"\x22\x02\x01"])])
        left = maps.order_figures(m)
        self.assertEqual(len(left), 4)
        self.assertTrue(all(n % 2 == 0 for n in left))                                              # without a picture first
        self.assertEqual([e.number for e in m.events][:4], [1, 2, 40, 41])                        # named or with a script
        self.assertEqual(len([e for e in m.events if not e.head[7]]), 31)                           # an event without its figure stops a phone
        few = SimpleNamespace(events=[event(3), event(1, 1)])
        self.assertEqual((maps.order_figures(few), [e.number for e in few.events]), ([], [3, 1]))


    def test_what_would_stop_a_phone(self):
        from types import SimpleNamespace

        def event(n, kind, *commands):
            head = bytearray(60)
            head[1], head[7] = n, kind
            return Event(bytes(head), list(commands))
        report = scripts.Report()
        way = b"\x6b\x02\x02" + bytes.fromhex("0000000000050006 00000001".replace(" ", ""))
        gate = bytes.fromhex("66010001040000")
        m = SimpleNamespace(events=[event(1, 0, way, gate), event(2, 1, way, gate), event(3, 1, bytes.fromhex("71020002"), bytes.fromhex("71010200"))])
        maps.two_sides(m, 8, report)
        self.assertEqual([c.hex() for c in m.events[2].commands], ["71020001", "71010100"])            # two parties and two bags
        m.events[2].commands = [bytes.fromhex("71020002")]
        maps.two_sides(m, 9, report)
        self.assertEqual(m.events[2].commands[0].hex(), "71020000")
        maps.without_ghosts(m, report)
        self.assertEqual((m.events[0].commands[0], m.events[1].commands[0][-1]), (way, 0))              # only a figure can open as a door


class EffectTests(unittest.TestCase):
    """An Android effect written down as a phone record and played by the model of the phone's program."""

    @staticmethod
    def archive(record):
        bank = struct.pack("<iii", 1, 12, 12 + len(record)) + record
        empty = struct.pack("<ii", 0, 8)
        out, at = [], 4 * 10
        for b in [empty, empty, empty, empty, bank, empty, empty, empty]:
            out.append(at)
            at += len(b)
        return struct.pack("<10i", 8, *out, at) + empty * 4 + bank + empty * 3

    def test_a_box_that_moves_and_fades(self):
        r = EfcRecord(40, [[0, 5, 0, 0, 5, 0, 0, 0]],
                      [[0, 1, 0, 0, 0], [1, 1, 1, 0, 0], [2, 2, 2, 0, 0], [3, 0, 4, 0, 0], [4, 2, 4, 0, 0]],
                      [[0, 0, 0], [0, 0, 0], [0, 1, 0], [40, 0, 1], [0, 1, 0], [40, 0, 1]], [],
                      {10: struct.pack("<ii3f", 1, 1, 60, 40, 0), 13: bytes([0, 1, 0, 1]), 14: struct.pack("<6f", 0, 0, 0, 80, -40, 0),
                       18: struct.pack("<8f", 1, 0, 0, 1, 1, 0, 0, 0)})
        shop = effects.Workshop({"btlefc_sp.dat": self.archive(r.build()), "btlanm_sp.dat": struct.pack("<ii", 0, 8)}, [[]] * 8, [[], [], []])
        made = shop.effect(4, 0)
        self.assertIsNone(shop.effect(4, 1))
        from ffd.mobile import effects as phone
        file = packs.write_pack([packs.write_pack(b) for b in ([], [], [], [], [made], [], [], [])])
        engine = phone.Engine(file, packs.write_pack([packs.write_pack([])] * 8))
        effect = engine.start(4, 0)
        seen = []
        for _ in range(20):
            engine.step()
            p = effect.objs[0].pic
            seen.append((p.x, p.y, p.rw, p.rh, p.alpha))
        self.assertEqual(effect.rec.duration, 20)
        self.assertEqual((seen[0], seen[10][:2], seen[10][2:4]), ((120, 92, 30, 20, 255), (140, 82), (30, 20)))     # half size, middle of the phone's battle
        self.assertTrue(all(a[4] >= b[4] for a, b in zip(seen, seen[1:])) and seen[-1][4] < 30)


class EndTests(unittest.TestCase):
    """The last script of a chapter leads to the phone's save, other ways into another chapter are left out."""

    @staticmethod
    def jump(to):
        return b"\x6b\x02\x01\0\0" + to.to_bytes(4, "big")

    @staticmethod
    def scenario(n):
        return b"\x03\x09\0\0\x05\0\x03\0\0\0\0\0\x07" + n.to_bytes(4, "big")

    def map(self, *events, size=2, phone=False):
        from types import SimpleNamespace
        from ffd.bridge.records import Event
        out = []
        for number, kind, commands in events:
            head = bytearray(60 if phone else 63)
            head[:2], head[7] = number.to_bytes(2, "big"), kind
            out.append(Event(bytes(head), list(commands)))
        return SimpleNamespace(width=size, height=size, events=out)

    def world(self):
        cleared = b"\x55" + bytes(11)
        return {1: self.map((3, 0, [self.jump(20)]), size=40),
                20: self.map((1, 0, [self.scenario(4), self.jump(300)]), (2, 0, [self.scenario(4), self.jump(300), b"\x57", self.jump(1)]),
                             (3, 0, [bytes(8), b"\x57", self.scenario(4), self.jump(7)]), size=9),
                90: self.map((0, 1, [self.scenario(3), self.jump(0)])), 91: self.map((0, 1, [cleared, b"\x54"]))}

    def test_ways_out_and_the_end(self):
        from ffd.bridge import ends, scripts
        world, report = self.world(), scripts.Report()
        found = ends.ways(world, 2)
        last = ends.leave_out(world, 2, report)
        self.assertEqual((last.map, last.scenario, len(found)), (90, 3, 4))
        self.assertEqual([(e.number, len(e.commands), e.commands[0][:1]) for e in world[20].events], [(2, 4, b"\x57"), (3, 2, b"\0")])
        donor = {ends.CARD_MAP: self.map((0, 1, [b"\x13\xff", self.jump(ends.SAVE_MAP), b"\x57"]), phone=True),
                 ends.SAVE_MAP: self.map((0, 1, [bytes.fromhex("0400000500030001"), b"\x55" + bytes(11), b"\x54"]), phone=True)}
        ours = {n: self.map(*[(e.number, e.head[7], e.commands) for e in m.events], phone=True) for n, m in world.items()}
        self.assertEqual(ends.close(ours, world, donor, 2, last, found, report), 91)
        self.assertEqual([c for c in ours[90].events[0].commands if c[0] == 0x6B], [self.jump(91)])

    def test_doors_of_the_open_world_stay(self):
        from ffd.bridge import chapter, ends, scripts
        other = lambda n: bytes.fromhex("03090000050003000000000007") + n.to_bytes(4, "big")                         # noqa: E731
        page = bytes.fromhex("0309000005000200000000000700000004")
        asks = bytes.fromhex("3d000001000000010000000a08020000000000000001") + b"\0\0\0\6"
        call, end = bytes.fromhex("66010001040000"), b"\x57"
        script = [other(11), self.jump(1), page, asks, b"\0\0", call, end, other(4), self.jump(3), call]
        self.assertEqual(ends.doors(script, 2), {0, 1, 2, 3, 4, 5})                                                    # the way to 4 is no way of the open world
        self.assertEqual(ends.doors(script, 11), {7, 8, 9})
        report = scripts.Report()
        kept = chapter.fold(list(script), report, 1, False, ends.doors(script, 2))
        self.assertEqual(kept[:6], script[:6])
        self.assertNotEqual(kept[7], script[7])

    def test_lines_put_in_front_move_the_jumps_behind(self):
        from ffd.bridge import ends
        got = ends.insert([b"\x3f\0\3", b"\x3f\0\1", b"\x32\1", b"\x57"], 1, [b"\x32\7", b"\x32\7"])
        self.assertEqual(got, [b"\x3f\0\5", b"\x32\7", b"\x32\7", b"\x3f\0\1", b"\x32\1", b"\x57"])

    def test_teleport_leads_home(self):
        from ffd.bridge import ends
        common = self.map((ends.TELEPORT, 1, [b"\x3f\0\2", b"\x57", ends.RETURN + bytes(20), b"\x57"]), phone=True)
        got = ends.teleport_home(common).events[0].commands
        self.assertEqual([c[0] for c in got], [0x3F, 0x57, 0x3D, 0x03, 0x6B, 0x57])
        self.assertEqual((got[2][24:26], len(got[2]), len(got[3])), (b"\0\4", 26, 17))
        self.assertEqual(got[0], b"\x3f\0\2")

    def test_a_chapter_without_a_save_map_gets_one(self):
        from ffd.bridge import ends, scripts
        world, report = self.world(), scripts.Report()
        del world[91]
        found, last = ends.ways(world, 2), ends.leave_out(world, 2, report)
        donor = {ends.CARD_MAP: self.map((0, 1, [self.jump(ends.SAVE_MAP)]), phone=True),
                 ends.SAVE_MAP: self.map((0, 1, [bytes.fromhex("0400000500030001"), b"\x55" + bytes(11), b"\x54"]), phone=True)}
        ours = {90: self.map((0, 1, []), phone=True)}
        self.assertEqual(ends.close(ours, world, donor, 2, last, found, report), 91)
        self.assertEqual(ours[91].events[0].commands[0], bytes.fromhex("0400000500020001"))
        self.assertEqual(donor[ends.SAVE_MAP].events[0].commands[0], bytes.fromhex("0400000500030001"))


class SongTests(unittest.TestCase):
    def test_a_written_song_is_read_back(self):
        from ffd.bridge import songs
        from ffd.titles.ffsentinel import tool
        parts = {"melody": [songs.Note(72, 0, 24, 1), songs.Note(76, 600, 900, .5)], "bass": [songs.Note(36, 0, 48, 1)], "drums": [songs.Note(38, 24, 30, 1)]}
        b = songs.write_song("試作", parts, (56, 61, 27, 33), 120, (48, 960), 960)
        song = tool("mfi").Song(b)
        notes = [(t, v) for k in range(3) for t, c, v in song.events(k) if c is None]
        self.assertEqual([t for t, _v in notes], [0, 0, 600, 855, 24])                         # 300 ticks are two notes
        self.assertEqual((song.title, song.events(0)[-1][0]), ("試作", 960))


class RebuildTests(unittest.TestCase):
    def dump(self, scenario, folder, name, size=files.DUMP_SIZE):
        before = bytearray(packs.DUMP + packs.DIRECTORY)
        before[packs.DUMP + 8:packs.DUMP + 10] = bytes([scenario] * 2)
        raw, _over = packs.write_scratchpad(bytes(before), {"ver.txt": b"1"})
        (Path(folder) / name).write_bytes(raw.ljust(size, b"\0"))

    def test_dumps_are_known_by_their_header(self):
        with tempfile.TemporaryDirectory() as folder:
            self.dump(3, folder, "whatever.sp")
            self.dump(4, folder, "copy of 4.sp")
            self.dump(4, folder, "Chapter4.sp")
            self.dump(0, folder, "rebuilt.sp", files.DUMP_SIZE + 5)                              # larger than a phone's: not a dump
            self.dump(9, folder, "lost.sp")
            (Path(folder) / "broken.sp").write_bytes(bytes(100))
            found = files.find_dumps(folder)
            self.assertEqual({k: p.name for k, p in found.items()}, {3: "whatever.sp", 4: "Chapter4.sp"})
            self.assertEqual(files.find_dumps(list(found.values())), found)
            with self.assertRaises(FileNotFoundError):
                rebuild.rebuild("main.obb", Path(folder) / "none", folder)

    def test_effects_are_made_anew_for_a_dump_that_comes_first(self):
        class Enough(Exception):
            pass
        s = SimpleNamespace(phone=dict.fromkeys(chapter.NEWEST, {}), order=list(chapter.NEWEST), boot=dict.fromkeys(chapter.NEWEST, []), _workshop="of the lost chapters")
        with mock.patch.object(chapter, "build_maps", side_effect=Enough):
            for scenario, kept in ((9, True), (3, False)):
                with self.assertRaises(Enough):
                    chapter.build(s, scenario)
                self.assertEqual((s.order[0], s._workshop is not None), (15, True) if kept else (3, False))

    def test_all_chapters_and_a_stop(self):
        with tempfile.TemporaryDirectory() as folder:
            self.dump(4, folder, "Chapter4.sp")
            out, steps = Path(folder) / "out", []
            sources = SimpleNamespace(phone={4: {}}, android={}, songs={}, pictures={}, before={4: b""})
            row = lambda s, g, out, log=None: {"file": rebuild.file_name(s, g)}                  # noqa: E731
            with mock.patch.object(files, "load", return_value=sources), mock.patch.object(rebuild, "write", row), mock.patch.object(rebuild, "texts"):
                made = rebuild.rebuild("main.obb", folder, out, log=lambda line: None, progress=lambda i, n, name: steps.append((i, n)))
                self.assertEqual([p.name for p in made][-2:], ["14_Ending.sp", "04_Chapter4_with_doors.sp"])
                self.assertEqual((len(made), steps[-1]), (10, (10, 10)))
                self.assertTrue((out / "README.txt").is_file() and (out / "report.json").is_file())
                with self.assertRaises(rebuild.Stopped):
                    rebuild.rebuild("main.obb", folder, out, log=lambda line: None, stop=lambda: True)


class LanguageTests(unittest.TestCase):
    def test_a_pack_is_read_back(self):
        found = {(language.STORY, 3, language.key("あい")): "third", (language.STORY, 255, language.key("あい")): "any", (language.NAME + 4, 255, language.key("か")): "Axe"}
        self.assertEqual(language.read(language.write(found, "en")), ("en", found))
        self.assertEqual(language.key("あ\n\u3000い "), language.key("あい"))
        self.assertNotEqual(language.key("あい", 0), language.key("あい"))

    def test_equal_lines_with_two_translations_keep_their_numbers(self):
        out = {}
        language._table(out, language.STORY, 1, [("はい", "Yes"), ("はい", "Yes"), ("はい", "Here!")], True)
        self.assertEqual(out[language.STORY, 1, language.key("はい")], "Yes")
        self.assertEqual(out[language.STORY, 1, language.key("はい", 2)], "Here!")

    def test_descriptions_are_put_together(self):
        parts = language.Parts([("攻撃７ 炎属性", "ATK 7 Element: Fire."), ("攻撃８\r\n竜に有効", "ATK 8\nStrong vs. dragons."), ("速さ２", "SPD 2")])
        self.assertEqual(parts.say("攻撃９ 速さ３ 炎属性\n竜に有効"), "ATK 9 SPD 3\nElement: Fire. Strong vs. dragons.")
        self.assertIsNone(parts.say("攻撃９ 氷属性"))
        self.assertEqual(language.fill(language.by_pattern([("ＨＰを１００回復", "Restores 100 HP")]), "ＨＰを２５０回復"), "Restores 250 HP")

    def test_words_that_fit(self):
        self.assertEqual(language.flow("A line that ends in the middle of\na sentence.\nNext"), "A line that ends in the middle of a sentence.\nNext")
        self.assertEqual(language.fit("Sometimes causes Sleep.", [["Sometimes causes", "May cause"]], 12, 2), "May cause Sleep.")
        self.assertEqual(language.clean("Zoë\u2026 \u201cHi\u201d"), 'Zoe... "Hi"')
        self.assertEqual(language.spoken("Ann:\nOne\ntwo"), "Ann:\nOne two")


class PlaceTests(unittest.TestCase):
    """Rooms that Android widened."""

    @staticmethod
    def event(number, x, y, kind):
        return Event(number.to_bytes(2, "big") + bytes([x, y, 1, 1, 0, 1, kind]) + bytes(40), [])

    def test_events_tell_where_android_drew_a_room_anew(self):
        phone = PhoneMap(width=22, height=30, cells=[[1] * 660, None], events=[self.event(1, 14, 20, 6), self.event(2, 9, 14, 6), self.event(3, 5, 25, 1)])
        android = AndroidMap(width=28, height=30, layers=[Layer(cells=[2] * 840)], events=[self.event(1, 20, 20, 6), self.event(2, 15, 14, 6), self.event(3, 5, 25, 1)])
        there = twins.place(phone, android)
        self.assertEqual((there.dx, there.dy, there.sure), (6, 0, True))
        self.assertEqual(there.at(20, 18), (6, 0))

    def test_a_room_widened_in_its_middle(self):
        there = maps.Place(0, 0, 34, 36, "dump", True, ((9, 21, 0, 0), (32, 17, 4, 0)))
        self.assertEqual((there.at(32, 14), there.at(9, 18), there.at(28, 14, True)), ((4, 0), (0, 0), (4, 0)))


class BranchTests(unittest.TestCase):
    def test_a_script_that_names_a_chapter_once_for_two_doors(self):
        """A passage with two ends: the script asks where the player looks, and goes to one of two cells of the other chapter's map."""
        def go(x, y):
            return b"\x6b\x02\x03" + b"".join(k.to_bytes(2, "big") + v.to_bytes(4, "big") for k, v in ((0, 450), (2, x), (3, y)))
        call = bytes.fromhex("66010001040000")
        lines = [bytes.fromhex("0300000005000300000000000700000000"), bytes.fromhex("3d00000500000001000000040600000000000000000000000004"),
                 go(16, 30), call, go(16, 11), call]
        self.assertEqual(ends.doors(lines, 11), {0, 1, 2, 3, 4, 5})
        inside = maps.Place(6, 0, 21, 42)
        moved = maps.move(lines, maps.Place(0, 0, 9, 9), maps.Places({}, lambda chapter, number: inside if (chapter, number) == (0, 450) else None), False, (9, 9), Report())
        self.assertEqual(moved[2:], [go(10, 30), call, go(10, 11), call])


class BattleScriptTests(unittest.TestCase):
    """What Android passes over and the phone does not."""

    @staticmethod
    def phone(code: bytes) -> bytes:
        return tables.convert_battle_script(struct.pack(">4h", 8, -1, -1, -1) + code, False)[8:]

    def test_a_message_that_stays_is_not_waited_for(self):
        self.assertEqual(self.phone(bytes.fromhex("0c002b01 0e ff")), bytes.fromhex("0c002b00 0e ff"))
        self.assertEqual(self.phone(bytes.fromhex("0c002b01 020a 0d ff")), bytes.fromhex("0c002b01 020a 0d ff"))

    def test_pictures_that_a_fight_asks_for(self):
        body = bytearray(64)
        body[56:60] = struct.pack(">hBB", 144, 2, 0)
        figure = bytearray(64)
        figure[56:60] = struct.pack(">hBB", 512 + 22, 0, 4)
        script = struct.pack(">4h", 8, -1, -1, -1) + bytes.fromhex("35 0092 01 00 ff")                    # changes into 146, palette 1
        self.assertEqual(chapter._fighters({0: bytes(body), 1: bytes(figure)}, [script]), {144: (2, 0), 146: (1, 0), 534: (0, 3)})


if __name__ == "__main__":
    unittest.main()
