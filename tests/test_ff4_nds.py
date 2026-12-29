"""Final Fantasy IV for Nintendo DS. The first tests need no game file. The retail tests read your own cartridge: set
``FF4_NDS_CARTRIDGE`` to its file (``.nds``, USA); to compare it with the older game also ``FF4_SNES_ROM`` (Japan) or ``FF4_GBA_ROM`` (USA)."""
import gc
import os
import struct
import tempfile
import unittest
import zlib
from collections import Counter
from dataclasses import replace
from pathlib import Path
from unittest import mock

from ffd import titles
from ffd.comparison.editions import FF4, Comparison, sides
from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.gui_core import editions, registry
from ffd.titles.ff3nds.data import JAPANESE
from ffd.titles.ff4nds.battle import Setup
from ffd.titles.ff4nds.data import KEY, SAVED, game_of
from ffd.titles.ff4nds.scripts import OF_SCENES, SCENES, SHARED, Ff4NdsAiService, Ff4NdsEventService
from ffd.titles.ff4nds.tables import CONDITIONS, ELEMENTS, FIRST, KINDS, SHOWN, SIZES, Ff4NdsTables, schema
from ffd.titles.ffsentinel import tool

CARTRIDGE = os.environ.get("FF4_NDS_CARTRIDGE")
OLDER = {"SNES": os.environ.get("FF4_SNES_ROM"), "Advance": os.environ.get("FF4_GBA_ROM")}


def _app():
    import tkinter as tk
    from ffd.gui_core import app as module
    with mock.patch.object(module, "load_config", dict), mock.patch.object(module, "save_config", lambda _c: None), \
            mock.patch.object(module, "get_last_project", lambda: None):
        try:
            return module.FFDApp()
        except tk.TclError as exc:
            raise unittest.SkipTest(str(exc))


def built(reader) -> bytes:
    """The chip of a cartridge with one saved game in its second place."""
    game = bytearray(reader.SLOT)

    def put(name, data, at=0):
        at += reader.PLACE[name][0]
        game[at:at + len(data)] = data
    put("shown", struct.pack("<3Bx4hQ", 0, 12, 1, 200, 211, 20, 27, 0))                                 # Cecil in the first place
    put("members", struct.pack("<BxxxiB", 12, 3000, 12))
    put("members", struct.pack("<2iiiQ", 200, 211, 20, 27, 1 << 8), 0x0C)                               # poisoned
    put("members", struct.pack("<5h", 6010, -99, -99, -99, -99), 0x24)
    put("members", struct.pack("<7i", 1, 0, 0, 0, 0, 0, 0), 0x164)
    put("items", struct.pack("<hBx", 5001, 7))
    put("items", struct.pack("<I", 1), 0x600)
    put("gil", struct.pack("<I", 1234))
    put("seconds", struct.pack("<I", 3725))
    put("map", b"t01_00")
    put("flags", bytes([1 << 605 % 8]), 0x83 + 605 // 8 + 605 % 8)
    put("monsters", struct.pack("<H", 5 << 4 | 1))
    squares = bytearray(reader.OPEN)
    squares[0] = 7
    put("walked_sum", struct.pack("<I", zlib.crc32(squares)))
    put("maps", struct.pack("<150h", 41, *[-1] * 149))
    put("walked", reader.lengths(bytes(squares)))
    chip = bytearray(b"\xFF" * reader.CHIP)
    chip[reader.SLOT:2 * reader.SLOT] = reader.seal(bytes(game[reader.HEAD:]))
    return bytes(chip)


class WithoutACartridgeTests(unittest.TestCase):
    def test_the_schema_names_no_field_twice_and_no_byte_twice(self):
        for key, table in schema()["tables"].items():
            names = [f[2] for f in table["fields"]]
            self.assertEqual(len(names), len(set(names)), key)
            used = [o for place, kind, *_ in table["fields"] for o in range(place, place + SIZES[kind])]
            self.assertEqual(len(used), len(set(used)), key)
            self.assertLessEqual(max(used, default=0), table["size"] - 1, key)

    def test_what_the_pages_name_is_in_the_schema(self):
        tables = schema()["tables"]
        self.assertEqual([t for t in FIRST if t not in tables], [])
        for table, columns in SHOWN.items():
            self.assertEqual([c for c in columns if c not in [f[2] for f in tables[table]["fields"]]], [], table)
        named = {f[2] for t in tables.values() for f in t["fields"]}
        self.assertEqual({*ELEMENTS, *KINDS, *CONDITIONS} - named, set())

    def test_the_pairs_with_the_older_game(self):
        """FFSentinel's data/ff4_editions.json holds numbers only, no partner twice, and nothing the schema does not know."""
        pairs = tool("ff4_editions")
        for table, size, paired in ((pairs.MONSTER, 224, 211), (pairs.THING, 256, 247), (pairs.SPELL, 174, 139)):
            found = [n for n in table if n is not None]
            self.assertEqual((len(table), len(found), len(set(found))), (size, paired, paired))
            self.assertTrue(all(isinstance(n, int) for n in found))
        self.assertEqual((pairs.partner(pairs.MONSTER, 83), pairs.partner(pairs.THING, 0)), (-83, -1000))
        self.assertLess(max(pairs.JOBS.values()), len(schema()["characters"]))

    def test_tables_without_a_cartridge(self):
        context = Ff4NdsTables()
        self.assertFalse(context.available())
        self.assertEqual(len(context.specs), 100)
        self.assertIn("ff4_nds.json", context.meaning("monster_parameter", "hp"))
        self.assertEqual(context.byte_map("monster_parameter")["hp"], [12, 13, 14, 15])
        self.assertEqual([context.specs[k].label for k in ("weapons", "growth_00")], ["Weapons (weapons)", "Growth: Cecil, dark knight"])
        self.assertNotIn(5, context.unread_bytes("shop"))                                                # its title

    def test_the_edition_and_its_card(self):
        edition = editions.BY_KEY[KEY]
        self.assertEqual((edition.game, edition.family), ("Final Fantasy IV", "ff4nds"))
        self.assertEqual([f.kind for card in sources.CARDS if card.edition == KEY for f in card.fields], ["title", "patch", "title"])
        shown = {v.key: [p.label for p in v.pages_for(edition.family)] for v in registry.visible(edition, False)}
        self.assertEqual(shown, {"sources": ["Files"], "export": ["Extract"], "maps": ["Maps"], "scripts": ["Scripts"], "compare": ["Compare"], "saved-games": ["Saves"],
                                 "gallery": ["Characters", "Tilesets", "Backgrounds", "Battle effects", "Interface"], "data": ["Browser"], "battle": ["Battle Calculator"], "text": ["Text"], "music": ["Music"]})

    def test_the_two_packings_of_the_squares(self):
        reader = tool("ff4_nds_save")
        for data in (bytes(200), bytes(range(200)), b"\1\1\2\2\2\2" * 40 + b"\3"):
            self.assertEqual(reader.opened(reader.lengths(data)), data)
        self.assertEqual(reader.opened(b"\x10\x06\0\0\x40" + b"\5" + b"\x20\x00"), b"\5" * 6)               # LZ77: a byte, then five of it from one back

    def test_pages_without_files(self):
        app = _app()
        self.addCleanup(gc.collect)
        errors = []
        app.report_callback_exception = lambda *e: errors.append(e[1])
        try:
            app.withdraw()
            edition = editions.BY_KEY[KEY]
            app.choose_edition(edition)
            for view in registry.visible(edition, False):
                for page in view.pages_for(edition.family):
                    self.assertIsInstance(app.open_view(page.cls), page.cls, page.target)
                    app.update()
            self.assertEqual(errors, [])
        finally:
            app.destroy()
            del app
            gc.collect()


@unittest.skipUnless(CARTRIDGE, "set FF4_NDS_CARTRIDGE to your cartridge of Final Fantasy IV for Nintendo DS (.nds, USA)")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = FFData()
        sources.add(cls.data, CARTRIDGE)
        cls.game = game_of(cls.data, KEY)
        cls.number = {name: n for n, name in cls.game.plans.names.items()}

    def test_the_cartridge_is_known(self):
        title = titles.open_title(CARTRIDGE)
        self.assertEqual((title.key, title.version, self.game.version, self.game.fingerprint), (KEY, "USA", "Nintendo DS, USA", "ff4nds-1:YF4E"))

    def test_tables(self):
        tables = self.game.tables
        for key in tables.specs:
            rows = tables.rows(key)
            self.assertEqual(len(rows), len({row.id for row in rows}), key)
            for row in rows:
                for label, table, number in row.links:
                    self.assertIsNotNone(tables.row(table, number), (key, row.id, label))
            self.assertTrue(tables.export(key, "csv"))
        goblin = tables.row("monster_parameter", 0)
        self.assertEqual((goblin.name, goblin.fields["hp"], str(goblin.fields["drop_1"])), ("Goblin", 30, "5001 (Potion)"))
        self.assertEqual(str(tables.row("monster_parameter", 155).fields["weak"]), "1024 (dark)")
        self.assertEqual((tables.row("magic_parameter", 4502).name, str(tables.row("magic_parameter", 4502).fields["element"])), ("Fira", "32 (fire)"))
        self.assertEqual((tables.row("shop", 3).name, str(tables.row("shop", 3).fields["thing_2"])), ("Baron Item1", "5008 (Phoenix Down)"))
        self.assertEqual((tables.row("condition_parameter", 7).name, tables.row("theater_data", 4).name), ("Blind", "The Village of Mist - Part One"))
        self.assertEqual(tables.row("monster_party_table", 1).name, "Goblin x3")
        potion, down, twincast = tables.row("items", 5001), tables.row("items", 5008), next(r for r in tables.rows("battle_twincast") if r.name == "Cecil, paladin and Rosa")
        self.assertEqual((str(potion.fields["gives"]), str(down.fields["cures"]), str(tables.row("rare_items", 9107).fields["teaches"])), ("10 (100 HP)", "512 (KO)", "53 (Twincast)"))
        self.assertIn("in battle, from the menu, on one member", str(potion.fields["uses"]))
        self.assertEqual((str(twincast.fields["spell_2"]), twincast.fields["cost_2"]), ("4529 (Ultima)", 99))
        self.assertEqual([r.name for r in tables.rows("battle_calls")][:1], ["Marionetteer"])

    def test_texts(self):
        texts = self.game.texts()
        self.assertEqual(sum(len(make()) for label, make in texts.items() if label != JAPANESE), 47022)
        self.assertEqual(len(texts[JAPANESE]()), 28)
        self.assertIn("babil_spc_plr_02: thoughts of Kain in the menu", texts)
        self.assertIn("Spanish, e09_01: The Lord of All Waters - Part Two", texts)

    def test_maps(self):
        game, number = self.game, self.number
        self.assertEqual((len(game.map_numbers), game.world_numbers), (388, (2, 3, 4)))
        self.assertEqual([game.place(number[n]) for n in ("f01", "t00_00", "e25_00")], ["f01  The underworld", "t00_00  Baron Castle", "e25_00  Epilogue"])
        waterway = game.objects(number["d01_00"])
        self.assertEqual({k: len(v) for k, v in waterway.items()}, {"exits": 3, "triggers": 0, "people": 4, "chests": 4})
        self.assertTrue(any(game.line("exits", e).startswith("way j001 to f00  The world") for e in waterway["exits"]))
        self.assertIn("When all of its squares were walked: 5 x Eye Drops, once.", game.notes(number["d01_00"]))
        self.assertTrue(any("5 in 100, and always after a Siren" in line for line in game.notes(number["d01_00"])))
        drawn = 0
        for name in ("t01_00", "d01_00", "d06_09", "f02", "e09_01", "t14_03"):
            image, tile = game.map_image(number[name], ("zones", "ground", "squares"))
            drawn += game.plans._drawing(number[name]) is not None
            for item in game.objects(number[name])["chests"]:
                self.assertTrue(0 <= item["x"] * tile <= image.width and 0 <= item["y"] * tile <= image.height, (name, item))
            self.assertTrue(game.notes(number[name]))
        self.assertEqual(drawn, 4)
        plain, marked = (game.map_image(number["d01_00"], layers)[0] for layers in ((), ("ground",)))
        self.assertEqual((plain.size, plain.size), (marked.size, (1024, 768)))
        self.assertNotEqual(plain.tobytes(), marked.tobytes())

    def test_scripts(self):
        game, events = self.game, Ff4NdsEventService(self.game)
        self.assertEqual((len(events.maps()), len(events.events(SHARED, 0)["events"])), (465, 19))
        usage = events.usage_index()
        for (kind, n), places in usage.items():
            if kind in game.tables.specs:
                self.assertIsNotNone(game.tables.row(kind, n), (kind, n))
        group, where, index, line = usage["flag", 701][0]
        self.assertEqual((where, events.events(group, where)["events"][index]["scripts"][line][1].split()[0]), (self.number["e01_00"], "set_flag"))
        self.assertIn(("scene", self.number["e09_01"]), usage)
        ai = Ff4NdsAiService(game)
        self.assertEqual((len(ai.scripts(0)), ai.listing(0, 0)[1][1].text.strip()), (245, "Attack at a member"))

    def test_the_rules_of_battle(self):
        """The rules were run beside the program in FFSentinel; here what the page shows of them. The numbers are drawn from a fixed seed."""
        rules = self.game.rules
        self.assertEqual((len(rules.choices("who")), len(rules.choices("monster")), rules.choices("monster")[0]), (15, 244, "0 Goblin"))
        s = Setup(who=1, level=45, right=6006, left=8007, head=8107, body=8210, arms=8306, monster=100)
        sheet = dict(rules.sheet(s))
        self.assertEqual((sheet["Attack, hit"], sheet["Defence, evasion"]), ("120, 99", "16, 40"))
        plain, strong = rules.blow(s), rules.blow(replace(s, ability=167, critical_hp=True))
        mean = lambda text: int(text.split("mean ")[1].rstrip(")").replace(",", ""))
        self.assertAlmostEqual(mean(strong[0]) / mean(plain[0]), 2, delta=0.1)                             # Adrenaline at a quarter of the HP
        self.assertLess(mean(rules.blow(replace(s, monster_condition=21))[0]), mean(plain[0]))             # Protect
        self.assertIn("HP given", rules.spell(replace(s, spell=4003))[0])
        self.assertIn("raises", rules.spell(replace(s, spell=4006))[0])
        self.assertIsNone(rules.spell(s))
        self.assertEqual(rules.spell(replace(s, spell=5001))[0], "100 HP given")
        self.assertEqual(rules.spell(replace(s, spell=5001, ability=30))[0], "200 HP given")                # Item Lore
        core, fang = (int(rules.spell(replace(s, spell=n))[0].split()[0].replace(",", "")) for n in (5045, 5035))
        self.assertEqual((core, fang), (rules.member(s).hp, core // 2))                                     # a Bomb Core deals the HP he has, a fang half of them
        self.assertEqual(dict(rules.spell(replace(s, spell=5054))[1])["Stop lies for"], "900 beats of the clock")
        self.assertEqual(dict(rules.commands(s))["    with Rosa"], "Ultima for 99 MP each")
        self.assertEqual([line for _what, line in rules.time(replace(s, member_condition=8, monster_condition=16))][1], "450 beats of the clock")
        self.assertIn("20 %", dict(rules.rewards(s))["Leaves"])
        bow = [c for c in rules.choices("right", 3) if rules.things.get(rules.number(c), {}).get("kind") == 9]
        self.assertTrue(bow)                                                                                # Rosa may use bows, Cid none
        self.assertFalse([c for c in rules.choices("right", 11) if rules.things.get(rules.number(c), {}).get("kind") == 9])

    def test_what_monsters_do(self):
        minds, tables = self.game.rules.minds, self.game.tables
        self.assertEqual((len(minds.minds), len(minds.plans), len(minds.when), len(minds.answers)), (243, 186, 188, 83))
        said = [text for _title, text in self.game.rules.mind(211)]
        self.assertEqual(len(said), 6)
        lines = Ff4NdsAiService(self.game).listing(0, 211)[1]
        self.assertEqual([line.label for line in lines if line.label], ["plan", "instead", "instead", "answer", "answer", "answer", "scene"])
        row = tables.row("monster_minds", 211)
        self.assertEqual([link[1] for link in row.links][:3], ["monster_parameter", "monster_plans", "monster_when"])
        for table in ("monster_minds", "monster_plans", "monster_when", "monster_answers"):
            self.assertTrue(all(tables.row(there, n) is not None for r in tables.rows(table) for _label, there, n in r.links), table)

    def test_the_scenes_inside_battles(self):
        """FFSentinel plays every scene beside the program (ff4_nds_scenes.py --check); here that all of them show, and where they are led to."""
        game, events = self.game, Ff4NdsEventService(self.game)
        self.assertEqual((len(game.scenes.scenes), len(game.scenes.of)), (76, 55))
        self.assertEqual((events.group_label(SCENES), events.map_label(SCENES, 0, 47), events.map_label(SCENES, 0, 0)), ("Scenes inside battles", "scene 47: Odin", "scene 0: run by no battle"))
        for group, _pack, number in events.maps():
            if group == SCENES:
                (event,) = events.events(group, number)["events"]
                self.assertTrue(all(p.text for p in events.packets(event["scripts"])), number)
        usage = events.usage_index()
        self.assertEqual({where[1] for where in usage["monster_parameter", 195] if where[0] == SCENES}, {47})
        self.assertIn(("op", OF_SCENES + 74), usage)
        self.assertTrue(all(game.tables.row("monster_parameter", n) is not None for kind, n in usage if kind == "monster_parameter" and n < 1000))
        said = [line for line in Ff4NdsAiService(game).listing(0, 195)[1] if line.label == "scene"]
        self.assertEqual([line.text for line in said], ["battle 937 runs scene 47 before a deed (Field events, Scenes inside battles)"])

    def test_export(self):
        from ffd.titles.ff4nds import export
        with tempfile.TemporaryDirectory() as folder:
            count = export.export(self.game, Path(folder), ["tables", "text", "scripts"], lambda _line: None)
            self.assertEqual(count, len([p for p in Path(folder).rglob("*") if p.is_file()]))
            self.assertTrue((Path(folder) / "text" / "french" / "maps" / "t00_00.csv").is_file())
            self.assertTrue((Path(folder) / "events" / "battles" / "scene_47.txt").is_file())

    def test_the_pictures(self):
        shown = {kind: list(self.game.pictures(kind)) for kind in ("characters", "monsters", "backgrounds", "effects", "interface")}
        self.assertEqual({kind: len(all_) for kind, all_ in shown.items()}, {"characters": 12, "monsters": 0, "backgrounds": 308, "effects": 1326, "interface": 479})
        for kind, all_ in shown.items():
            self.assertEqual(len({p.key for p in all_}), len(all_), kind)
        self.assertEqual(shown["backgrounds"][0].make().size, (256, 192))
        self.assertEqual(next(p for p in shown["interface"] if p.group == "Menus").make().size, (256, 192))
        skins = {p.key: p for p in self.game.pictures("tilesets")}
        self.assertEqual(len(skins), 10185)
        page, key = self.game.picture_of("monster_parameter", self.game.tables.row("monster_parameter", 0))
        self.assertEqual((page, skins[key].name), ("tilesets", "Goblin"))
        self.assertTrue(skins[key].make().width)
        page, key = self.game.picture_of("magic_parameter", self.game.tables.row("magic_parameter", 4501))
        self.assertIn(key, {p.key for p in shown[page]})

    def _beside(self, older):
        data = FFData()
        sources.add_all(data, [OLDER[older], CARTRIDGE])
        a, b = (side for side in sides(data) if side.game == FF4)
        found = Comparison(a, b)
        self.assertEqual((b.key, found.parts()), (KEY, ["tables"]))
        states = {table: Counter(found.check_row(table, p).state for p in found.table(table)) for table in found.tables()}
        self.assertEqual((states["weapons"]["only A"], states["armour"]["only A"]), (5, 0))
        level = {p.b: (p.name_b, *next((f.a, f.b) for f in found.fields("learned_by_level", p) if f.name == "level")) for p in found.table("learned_by_level") if p.a and p.b}
        self.assertEqual([level[k] for k in ("3 4001", "3 4013")], [("Rosa: Cure", 1, 1), ("Rosa: Shell", 29, 20)])
        return found, states

    @unittest.skipUnless(CARTRIDGE and OLDER["SNES"], "set FF4_SNES_ROM to your Final Fantasy IV for the Super Famicom (Japan) to compare the two")
    def test_beside_the_cartridge(self):
        found, states = self._beside("SNES")
        self.assertEqual([states[f"{t}_by_place"]["same"] for t in ("shops", "battles")], [183, 199])
        self.assertEqual((states["monster_parameter"]["only A"], states["armour"]["same"], states["learned_by_level"]["same"]), (13, 19, 123))
        three = next(p for p in found.table("members_by_level") if p.b == 3)
        self.assertEqual([(f.a, f.b) for f in found.fields("members_by_level", three) if f.name.startswith("spirit")], [(18, 18), (27, 27), (37, 36), (48, 45), (60, 54), (66, 64), (71, 73)])

    @unittest.skipUnless(CARTRIDGE and OLDER["Advance"], "set FF4_GBA_ROM to your Final Fantasy IV Advance (USA) to compare the two")
    def test_beside_the_advance_version(self):
        """It numbers things as the cartridge does; what it added has no partner."""
        found, states = self._beside("Advance")
        self.assertNotIn("boxes_by_place", states)
        self.assertEqual((states["monster_parameter"]["only A"], states["items"]["only A"]), (73, 73))
        self.assertIn("Hand of the Gods", {p.name_a for p in found.table("items") if p.b is None})

    def test_the_songs(self):
        game = self.game
        self.assertEqual((len(game.songs), len(game.samples)), (56, 3191))
        castle = next(s for s in game.songs if s["title"] == "The Kingdom of Baron")
        self.assertIn("Baron Castle", castle["where"])
        self.assertIn("battles", next(s for s in game.songs if s["title"] == "Battle Theme A")["where"])
        self.assertEqual((castle["make"]()[:4], game.samples[0]["make"]()[:4], game.samples[-1]["make"]()[:4]), (b"MThd", b"RIFF", b"MThd"))

    def test_a_saved_game(self):
        """No real save is at hand: this one is built, with the sums that the game's own program accepts (FFSentinel, ff4_nds_save.py --check)."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "game.sav"
            path.write_bytes(built(tool("ff4_nds_save")))
            self.assertEqual((titles.open_title(path).key, titles.open_title(path).version), (SAVED, "saved game"))
            data = FFData()
            sources.add(data, CARTRIDGE)
            self.assertEqual(game_of(data, KEY).saves, [])
            sources.add(data, str(path))
            (saved,) = game_of(data, KEY).saves
            parts = {p.label: p for p in saved.parts}
            self.assertEqual((saved.name, saved.summary), ("slot 2", "Baron, 1,234 gil, 1:02:05"))
            members = {row[0]: row[1] for row in parts["Members"].rows}
            self.assertEqual((parts["Members"].columns[1], members["in the party"], members["HP"], members["conditions"], members["commands"]), ("Cecil, dark knight", "place 1", "200 of 211", "Poison", "Attack"))
            self.assertEqual(([tuple(r) for r in parts["Things"].rows], [tuple(r) for r in parts["Monsters"].rows]), ([("Potion", 5001, 7)], [("Goblin", 0, 5, "")]))
            self.assertEqual([tuple(r) for r in parts["Maps walked"].rows], [(41, 3)])
            self.assertIn((1, 605), [tuple(r) for r in parts["Flags"].rows])
            sources.remove(data, sources.BY_KEY["title", SAVED])
            self.assertEqual(game_of(data, KEY).saves, [])


if __name__ == "__main__":
    unittest.main()
