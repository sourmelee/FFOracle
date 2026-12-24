"""Names, tables and scripts in words of Final Fantasy Dimensions / Legends (``ffd.services.names``,
``ffd.titles.dimensions``). Synthetic tests always run; the retail tier needs ``Android/raw_obb`` (or
``$FFD_RAW_OBB``) and ``Mobile/Scratchpads`` (or ``$FFL_MOBILE_SP``)."""
import os
import struct
import unittest
from collections import Counter
from types import SimpleNamespace

from ffd.events.layouts import layout_for
from ffd.services.names import places, unique
from ffd.titles.dimensions import scripts as S
from ffd.titles.dimensions.texts import system_section
from ffd.titles.ffsentinel import load_json, tool
from ffd.titles.schema_tables import Choice, SchemaDataContext

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
RAW = os.environ.get("FFD_RAW_OBB") or os.path.join(PROJECT, "Android", "raw_obb")
SP = os.environ.get("FFL_MOBILE_SP") or os.path.join(PROJECT, "Mobile", "Scratchpads")


def words(*values):
    return struct.pack(f">{len(values)}h", *values)


def variables(**pairs):
    """BulkSetVars of bank 2."""
    rows = [(int(k[1:]), v) for k, v in pairs.items()]
    return bytes([0x6B, 2, len(rows)]) + b"".join(struct.pack(">hi", *r) for r in rows)


def call(event, block=0, mask=0):
    return bytes([0x66, 0, mask]) + words(event, block)


class _Tables:
    """Named records without files."""
    ROWS = {"items": {5: "Potion"}, "magic": {7: "Cure"}, "jobs": {}, "abilities": {}}
    _map_ids = {(0, 900): 3}

    def row(self, table, number):
        name = self.ROWS[table].get(number)
        return SimpleNamespace(name=name, id=number) if name else None

    def formation_row(self, scenario, number):
        return SimpleNamespace(id=40, name="Goblin x2") if number == 9 else None


def service():
    ev = S.DimensionsEvents.__new__(S.DimensionsEvents)
    ev.ctx, ev.group = _Tables(), 0
    ev.common = load_json("data/ffd_names.json")["common_events"]
    ev.states = load_json("schemas/ffd_android_boot_data.json")["bitsets"]["status"]["bits"]
    ev.names = SimpleNamespace(
        message=lambda scenario, n: ("<cha0>", "Hello\nthere"), text=lambda table, n, fallback="": {0: "Sol"}.get(n, "") if table == "Character" else f"system {n}",
        map_name=lambda scenario, n: {900: "Northern Cave"}.get(n, ""), sound=lambda bank, n: "Town" if (bank, n) == (0, 18) else "",
        effect_name=lambda bank, entry: "")
    return ev


class Helpers(unittest.TestCase):
    def test_places_are_counted_and_named_first(self):
        self.assertEqual(places(Counter({"map 3, Dusk": 9, "Lux": 1, "Harmonia": 4, "": 7})), "Harmonia, Lux, map 3, Dusk")
        self.assertEqual(places(Counter("aabbbc"), 1), "b +2")
        self.assertEqual(unique(["Knife", "", "削除", "Knife", "Dagger"]), "Knife, Dagger")

    def test_choice_is_a_number_with_a_name(self):
        self.assertEqual((Choice(2, {"2": "sword"}) + 1, str(Choice(2, {"2": "sword"})), str(Choice(3, {}))), (3, "2 (sword)", "3"))

    def test_system_section(self):
        texts = [f"{lang}{k}".encode() for lang in "abcdef" for k in range(2)]
        body = struct.pack(">H", 1) + b"".join(struct.pack(">H", len(t)) + t + b"\0" for t in texts)
        raw = struct.pack("<2I", 0, 8) + body
        self.assertEqual(system_section(raw, 1, 2)[0][1], ["b0", "b1"])

    def test_message_table_returns_what_lies_behind_it(self):
        table = tool("dimensions").message_table
        raw = struct.pack(">H", 1) + b"\2ab\0" + b"old"
        self.assertEqual(table(raw), ([("ab", "")], b"old"))
        with self.assertRaises((ValueError, IndexError)):
            table(struct.pack(">H", 1) + b"\5ab")

    def test_empty_slots_and_strings_of_a_schema(self):
        schema = {"file": "b", "toc": {"endian": "big", "offsets_at": 0, "section_count": 1}, "bitsets": {}, "values": {"kind": {"1": "beast"}},
                  "sections": [{"id": 0, "name": "monsters", "kind": "records", "body": 1, "named": False, "strings": ["name"], "empty": 255,
                                "fields": [{"at": 0, "type": "u8", "rt": "+0", "name": "kind", "values": "kind"}]}]}
        raw = struct.pack(">2I", 8, 15) + struct.pack(">H", 2) + b"\xff" + b"\2ab\1"
        rows = SchemaDataContext({"b": raw}, schema).rows("monsters")
        self.assertEqual([(r.id, r.name, str(r.fields["kind"])) for r in rows], [(1, "ab", "1 (beast)")])


class ScriptsInWords(unittest.TestCase):
    def setUp(self):
        self.ev = service()

    def say(self, *script):
        return [p.text for p in self.ev.packets(S.follow(script))]

    def test_simple_commands(self):
        self.assertEqual(self.say(bytes([0x35, 0]) + words(18), bytes([0x35, 1]) + words(2), b"\x32" + words(20), b"\x57"),
                         ["Song 18 Town", "Song var 2", "Wait 20 frames", "End"])
        self.assertEqual(self.say(bytes([0x08, 0]) + words(5, 2), bytes([0x08, 2]) + words(5, 3)), ["Item Potion (5) +2", "Item Potion (5) var 3"])
        self.assertEqual(self.say(bytes([4, 0]) + words(1, 12, 1)), ["flag 1:12: on"])

    def test_message_names_the_speaker(self):
        self.assertEqual(self.say(bytes([0, 0, 170, 0, 0, 0, 0x72, 0])), ['Message 170  Sol: "Hello / there"'])
        self.assertEqual(self.say(bytes([0, 1, 100, 0, 0, 0, 0x22, 0])), ['Message 356  "system 356"'])      # a text of the program

    def test_condition(self):
        raw = bytes([0x3D, 0, 0, 1]) + words(0, 1) + struct.pack(">i", 109) + bytes([8, 2]) + words(0, 0) + struct.pack(">i", 1) + words(0, 2)
        self.assertEqual(self.say(raw), ["If flag 1:109 is on; else go to 2"])

    def test_calls_tell_what_their_constants_mean(self):
        warp = variables(v0=900, v1=0, v2=9, v3=18, v4=0), call(260)
        self.assertEqual(self.say(*warp)[1], "Change of map: Northern Cave (map 900) at 9,18")
        self.assertEqual(self.ev.packets(S.follow(warp))[1].links, [("map Northern Cave (map 900)", "maps", 3)])
        chest = variables(v0=9, v8=5, v9=1, v10=0, v12=24, v13=1, v14=1), call(259)
        self.assertEqual(self.say(*chest)[1], "Treasure: Potion (5), guarded by formation 9: Goblin x2 (flag 3:24)")
        self.assertEqual({x[1:] for x in self.ev.packets(S.follow(chest))[1].links}, {("items", 5), ("formations", 40)})
        self.assertEqual(self.say(variables(v0=30), call(264))[1], "Inn: 30 gil a night")

    def test_constants_end_with_a_call_or_a_calculation(self):
        self.assertEqual(self.say(variables(v0=900), call(279), call(260))[2], "Call event 260 (change of map)")
        computed = bytes([3, 5, 0]) + words(2, 0, 0, 0, 1) + struct.pack(">i", 1)
        self.assertEqual(self.say(variables(v0=900), computed, call(260))[2], "Call event 260 (change of map)")

    def test_moves(self):
        self.assertEqual(self.say(bytes([0x68, 125, 4, 0, 4, 1, 1, 0x12, 0x0C])), ["Move the player: walk down x2, face left, rise one tile"])

    def test_appear_conditions(self):
        head = bytearray(63)
        head[9:14], head[28:31] = bytes([1, 1, 0, 12, 0]), bytes([1, 0, 5])
        self.assertEqual(self.ev.appears(head), ["flag 1:12 is off", "Potion (5) is held"])

    def test_commands_of_the_phone_are_read_in_the_android_form(self):
        phone = {0x00: 7, 0x01: 21, 0x22: 3, 0x25: 15, 0x27: 11, 0x2A: 9, 0x2C: 11, 0x32: 2, 0x34: 4, 0x43: 4, 0x4F: 42, 0x72: 4, 0x74: 3}
        for op, size in phone.items():
            raw = bytes([op]) + bytes(size - 1)
            self.assertIsNone(layout_for(raw), hex(op))
            self.assertIsNotNone(layout_for(S.WIDEN[op](raw)), hex(op))
        self.assertEqual(S.imode_operands(bytes([0x22, 3, 0xF0]))["offset"][0], -16)
        self.assertEqual(S.imode_operands(bytes([0x32, 200]))["frames"][0], 200)


class MobileTables(unittest.TestCase):
    def boot(self, levels=b"", fusions=b""):
        parts = [b""] * 21
        parts[6], parts[7] = fusions, levels
        at, head = 88, []
        for p in parts:
            head.append(at)
            at += len(p)
        return struct.pack(">22I", *head, at) + b"".join(parts)

    def test_levels_end_at_their_count(self):
        from ffd.mobile.tables import parse_levels
        row = struct.pack(">HHBi", 30, 5, 4, 100)
        self.assertEqual(len(parse_levels(self.boot(levels=struct.pack(">H", 2) + row * 5))), 2)


@unittest.skipUnless(os.path.isfile(os.path.join(RAW, "boot_data.dat")), "no Android files")
class RetailAndroid(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ffd.services.assets import AssetSource
        from ffd.titles.dimensions.tables import DimensionsTables
        cls.tables = DimensionsTables(AssetSource(raw_dir=RAW))
        cls.events = S.DimensionsEvents(cls.tables.assets, cls.tables)

    def test_every_table_reads_and_every_link_exists(self):
        for key in self.tables.specs:
            self.assertTrue(self.tables.rows(key), key)
        broken = [(key, r.id, link) for key in self.tables.specs for r in self.tables.rows(key) for link in r.links if self.tables.row(link[1], link[2]) is None]
        self.assertEqual(broken, [])

    def test_names(self):
        names = self.tables.names
        self.assertGreater(sum(bool(m.name) for m in names.maps.values()), 1500)
        self.assertGreater(sum(bool(names.effect_name(*k)) for k in names.effects), 500)
        self.assertTrue(all(names.sound(0, i) for i in names.song_places if 0 < i < 100))

    def test_every_command_has_a_layout(self):
        calls = Counter()
        for group, _pack, number in self.events.maps():
            for event in self.events.events(group, number)["events"]:
                for raw in event["scripts"]:
                    if raw:
                        self.assertIsNotNone(self.events.operands(raw), raw[:8].hex())
                        self.assertTrue(self.events.words(raw, raw.variables))
                        calls[raw[0]] += 1
        self.assertGreater(calls[0x66], 9000)


@unittest.skipUnless(os.path.isdir(SP), "no scratchpads")
class RetailImode(unittest.TestCase):
    def test_every_command_has_a_layout_and_messages_exist(self):
        from ffd.services.mobile import MobileAssets
        from ffd.titles.dimensions.tables import LegendsTables
        for name in ("Chapter1", "Chapter3"):
            path = os.path.join(SP, name + ".sp")
            if not os.path.isfile(path):
                continue
            tables = LegendsTables(MobileAssets(path))
            events = S.LegendsEvents(tables.assets, tables)
            self.assertEqual(len(tables.rows("levels")), 99)
            self.assertTrue(tables.rows("fusions"))
            for _group, _pack, number in events.maps():
                for event in events.events(0, number)["events"]:
                    for raw in event["scripts"]:
                        args = events.operands(raw) if raw else {}
                        self.assertIsNotNone(args, raw[:8].hex())
                        if raw and raw[0] == 0 and args["story message (inverted)"][0]:
                            self.assertLess(args["message"][0], len(tables.names.messages))

    @unittest.skipUnless(os.path.isfile(os.path.join(RAW, "mpkh11.dat")), "no Android files")
    def test_chapters_are_recognised_by_their_maps(self):
        from ffd.services.assets import AssetSource
        from ffd.services.mobile import MobileAssets
        from ffd.services.names import imode_names, scenario_of
        from ffd.titles.dimensions.tables import DimensionsTables
        android = DimensionsTables(AssetSource(raw_dir=RAW)).names
        for name, scenario in tool("dimensions").SCENARIO.items():
            path = os.path.join(SP, name + ".sp")
            if os.path.isfile(path):
                self.assertEqual(scenario_of(imode_names(MobileAssets(path).files), android), scenario, name)

    def test_lost_chapter(self):
        from ffd.mobile.recovered import recover
        path = os.path.join(SP, "ChapterGladiatorHall.sp")
        if not os.path.isfile(path):
            self.skipTest("the dump of Gladiators' Hall is not there")
        files = recover(path)
        from ffd.mobile.tables import parse_pack_directory
        self.assertEqual(len(parse_pack_directory(files["boot_data.dat"])), 15)        # the whole map pack, without the .obb
        self.assertEqual(len(tool("dimensions").songs(files["snd.dat"])), 106)


class LostFigures(unittest.TestCase):
    """Two figures of Legends that only the archive of Final Fantasy V for Android holds."""

    def test_the_repair_adds_two_rows_and_touches_no_other(self):
        from PIL import Image
        from ffd.mobile.recovered import FIGURES
        from ffd.services.graphics import GraphicsCatalog
        reader = tool("legends_figures")
        cell = Image.new("RGBA", (256, 64))
        for y in range(22):
            for x in range(16):
                colour = (*reader.OUTLINE[:3], 255) if x in (0, 15) else (10 * y, 8 * x, 200, 255)
                cell.paste(colour, (13 + 2 * x, 5 + 2 * y, min(15 + 2 * x, 256), min(7 + 2 * y, 48)))

        class Archive(dict):
            image = staticmethod(lambda stem: cell)
        catalog = GraphicsCatalog(SimpleNamespace(titles={"ff5-android": Archive({stem + ".dat": b"x" for stem in reader.LOST})}, sp_slots={}, obb_files=None))
        assets = catalog.build("characters")
        self.assertEqual({a.source for a in assets.values()}, {FIGURES})
        self.assertEqual(len(assets), 4)
        found, repaired = (catalog.image(f"{FIGURES}|fldchr68_0_1|{state}") for state in ("as found", "proposed repair"))
        self.assertEqual((found.size, repaired.size), ((16, 24), (16, 24)))
        self.assertEqual(found.crop((0, 0, 16, 22)).tobytes(), repaired.crop((0, 0, 16, 22)).tobytes())
        self.assertEqual(found.crop((0, 22, 16, 24)).getbbox(), None)
        self.assertEqual("".join(".#"[repaired.getpixel((x, 23))[3] > 0] for x in range(16)), reader.HEM[1])
        self.assertEqual(repaired.getpixel((7, 22)), found.getpixel((7, 21)))

    @unittest.skipUnless(os.path.isfile(os.environ.get("FF5_ANDROID_OBB", "")) and os.path.isdir(SP), "no FF5 Android archive or no chapters")
    def test_the_known_figures_are_those_of_the_chapters(self):
        from ffd.mobile.images import entry_image
        from ffd.services.mobile import MobileAssets
        from ffd.titles import open_title
        archive, reader, compared = open_title(os.environ["FF5_ANDROID_OBB"]), tool("legends_figures"), set()
        chapters = [MobileAssets(os.path.join(SP, n)).files for n in sorted(os.listdir(SP)) if n.endswith(".sp")]
        for stem, number in reader.KNOWN.items():
            picture = archive.image(stem)
            rows = reader.native(picture.tobytes(), *picture.size)
            for files in filter(lambda f: "chpk.dat" in f, chapters):
                try:
                    sheet = entry_image(files["chpk.dat"], number, 0)
                except (IndexError, KeyError, ValueError):
                    sheet = None
                if sheet is None:
                    continue
                sheet, wide, high = sheet.convert("RGBA"), len(rows[0]), len(rows)
                same = lambda left, top: all(sheet.getpixel((left + x, top + y)) == c or c[3] == 0 == sheet.getpixel((left + x, top + y))[3]
                                             for y, row in enumerate(rows) for x, c in enumerate(row))
                if any(same(left, top) for top in range(min(4, sheet.height - high)) for left in range(min(24, sheet.width - wide))):
                    compared.add(stem)
                    break
        self.assertEqual(compared, set(reader.KNOWN))


if __name__ == "__main__":
    unittest.main()
