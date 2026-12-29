"""The six Pixel Remasters. The synthetic tests need no game file: they make a tiny game in memory and hand it to FFSentinel's reader.
The retail tests read your own games: set ``FFPR_STEAM`` to the folder that holds their Steam folders (``steamapps/common``) and, to compare,
``FFPR_ANDROID`` to a folder that holds unpacked packages of the Android versions."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.gui_core import editions, registry
from ffd.titles import open_title, pixel
from ffd.titles.ffsentinel import load_json, tool
from ffd.titles.pixel.data import PixelGame, game_of
from ffd.titles.pixel.scripts import BATTLES, LOOSE, MAPS, PixelAiService, PixelEventService
from ffd.titles.pixel.tables import PixelTables, Said

STEAM, ANDROID = os.environ.get("FFPR_STEAM"), os.environ.get("FFPR_ANDROID")
RES, DATA = "Assets/GameAssets/Serial/Res/", "Assets/GameAssets/Serial/Data/"
ENUMS = {"MapConstants/ObjectType": {2: "Event", 3: "GotoMap", 6: "NPC", 7: "TreasureBox", 13: "MoveArea"}, "MapConstants/AreaType": {0: "WorldMap", 1: "SubMap"},
         "Last.Defaine.Content.ContentType": {1: "Item"}}


def table(head, *rows):
    return "\n".join(",".join(map(str, row)) for row in (head, *rows)) + "\n"


def script(*commands, label="Main"):
    made = [{"mnemonic": name, "operands": {"iValues": list(whole), "rValues": [], "sValues": list(words)}} for name, whole, words in commands]
    return json.dumps({"Mnemonics": made, "Segments": [{"Label": label, "EntryPoint": 0, "Count": len(made)}]})


def thing(name, x, y, **values):
    return {"name": name, "x": x, "y": y, "width": 16, "height": 16, "properties": [{"name": k, "value": v} for k, v in values.items()]}


def floor(wide, high):
    return json.dumps({"width": wide, "height": high, "tilewidth": 16, "tileheight": 16, "tilesets": [],
                       "layers": [{"name": "TileGroup", "layers": [{"name": "BottomLayer", "type": "tilelayer", "width": wide, "height": high, "data": [0] * (wide * high)}]}]})


def made_files() -> dict:
    """A game of two floors, two monsters, one thing to have and four scripts. Every name and number is invented."""
    castle = RES + "Map/Map_20011/"
    return {
        DATA + "Master/monster.csv": table(("id", "mes_id_name", "hp", "script_id", "monster_asset_id"), (1, "MSG_MON_1", 8, 1, 0), (2, "MSG_MON_2", 20, 0, 0), (3, "MSG_MON_3", 30, 2, 0)),
        DATA + "Master/monster_ai_script.csv": table(("id", "script_name"), (1, "sc_ai_001_Imp"), (2, "sc_ai_002_Gone")),
        DATA + "Master/map.csv": table(("id", "map_name", "map_title", "area_id", "script_id", "bgm_id", "monster_set_id"), (1, "Map_10010", "", 1, 0, 0, 0), (7, "Map_20011_1", "MSG_T_1", 2, 0, 0, 0)),
        DATA + "Master/area.csv": table(("id", "map_type", "area_name"), (1, 0, "MSG_A_1"), (2, 1, "MSG_A_2")),
        DATA + "Master/script.csv": table(("id", "script_name"), (5, "sc_e_0001")),
        DATA + "Master/content.csv": table(("id", "mes_id_name", "mes_id_battle", "mes_id_description", "icon_id", "type_id", "type_value"), (3, "MSG_ITEM_1", "", "MSG_ITEM_INF_1", 0, 1, 1)),
        DATA + "Master/item.csv": table(("id", "sort_id"), (1, 1)),
        DATA + "Message/system_en.txt": "MSG_MON_1\tImp\nMSG_MON_2\tOgre\nMSG_MON_3\tBat\nMSG_T_1\t1F\nMSG_A_1\tThe World\nMSG_A_2\tOld Keep\nMSG_ITEM_1\tTonic\nMSG_ITEM_INF_1\tHeals a little.\n",
        DATA + "Message/system_ja.txt": "MSG_MON_1\tインプ\nMSG_MON_2\tオーガ\nMSG_ITEM_1\tくすり\n",
        DATA + "Message/story_mes_en.txt": "MSG_S_1\tWelcome.\nMSG_S_2\t\n",
        DATA + "Message/story_cha_en.txt": "MSG_S_1\tGuard\n",
        DATA + "Message/story_mes_ja.txt": "MSG_S_1\tようこそ。\nMSG_S_2\tさらば。\n",
        RES + "Map/Map_10010/package.json": json.dumps({"name": "Map_10010", "map": [{"name": "Map_10010", "tilemap": "Map_10010/tilemap"}]}),
        RES + "Map/Map_10010/Map_10010/tilemap.json": floor(4, 3),
        castle + "package.json": json.dumps({"name": "Map_20011", "map": [
            {"name": "Map_20011_1", "tilemap": "Map_20011_1/tilemap", "entity_default": "Map_20011_1/entity_default",
             "script": [{"name": "sc_e_0001", "asset": "Map_20011_1/sc_e_0001"}, {"name": "sc_gone", "asset": "Map_20011_1/sc_gone"}]},
            {"name": "Map_20011_2", "tilemap": ""}, {"name": "Map_20011_3", "tilemap": "Map_20011_3/tilemap"}]}),
        castle + "Map_20011_1/tilemap.json": floor(2, 2),
        castle + "Map_20011_3/tilemap.json": floor(1, 1),
        castle + "Map_20011_1/entity_default.json": json.dumps({"layers": [{"name": "things", "objects": [
            thing("GotoMap", 16, 0, object_type=3, map_id=1, point_id=2), thing("Guard", 0, 16, object_type=6, script_id=5),
            thing("Chest", 16, 16, object_type=7, content_id=3, content_num=2), thing("Area", 0, 0, object_type=13)]}]}),
        castle + "Map_20011_1/sc_e_0001.json": script(("Nop", (), ()), ("Msg", (), ("MSG_S_1",)), ("GetItem", (3, 1), ()), ("ChangeMap", (1, 2), ("sc_free",)), ("Exit", (), ())),
        castle + "Map_20011_1/sc_free.json": script(("Unheard", (4,), ("x",)), ("SysCall", (2,), ("no such routine",)), ("Exit", (), ())),
        RES + "Map/Map_Script/Resident/sc_dummy.json": script(("Exit", (), ())),
        RES + "Battle/BattleScript/sc_b_0001.json": script(("Exit", (), ())),
        RES + "Battle/MonsterAI/sc_ai_001_Imp.json": script(("Nop", (), ()), ("Exit", (), ()), label="Turn"),
    }


def made_game(number=4, platform="Steam", change=None) -> PixelGame:
    reader = tool("pr_game")

    class Names:
        @staticmethod
        def enum(name):
            return ENUMS[name]

    class Made(reader.Game):
        def __init__(self, files):
            self.folder, self.number, self.platform, self.name = "", number, platform, "made"
            self.held, self.paths, self.names, self._open = files, {p.lower(): p for p in files}, Names(), {}

        def words(self, path):
            return self.held[self.paths[path.lower()]]

        def raw(self, path):
            return self.words(path).encode()

    files = made_files()
    files.update(change or {})
    game = PixelGame("", (pixel.STEAM if platform == "Steam" else pixel.ANDROID)[number], Made(files))
    game.__dict__["catalogue"] = "0" * 64
    return game


class FolderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def steam(self, title="FINAL FANTASY IV", bundles=2):
        folder = self.folder / (title + " PR")
        packs = folder / f"{title}_Data" / "StreamingAssets" / "aa" / "StandaloneWindows64"
        packs.mkdir(parents=True)
        (packs.parent / "catalog.json").write_text("{}")
        for i in range(bundles):
            (packs / f"a{i}.bundle").write_bytes(b"UnityFS")
        (folder / "GameAssembly.dll").write_bytes(b"MZ")
        (folder / f"{title}.exe").write_bytes(b"MZ")
        return folder

    def android(self, package=b"FFPR5"):
        folder = self.folder / "package"
        (folder / "assets" / "aa").mkdir(parents=True)
        (folder / "assets" / "assetpack").mkdir()
        (folder / "assets" / "aa" / "catalog.json").write_text("{}")
        for i in range(2):
            (folder / "assets" / "assetpack" / f"a{i}.bundle").write_bytes(b"UnityFS")
        (folder / "AndroidManifest.xml").write_bytes(b"\0".join(bytes([c]) for c in b"com.square_enix.android_googleplay." + package) + b"\0")
        return folder

    def test_a_steam_folder_is_known_by_its_names(self):
        folder = self.steam()
        for path in (folder, folder / "GameAssembly.dll", folder / "FINAL FANTASY IV.exe"):
            found = open_title(path)
            self.assertEqual((found.key, found.version, len(found), found.path), ("ff4-pr", "Steam", 2, str(folder)))
        self.assertEqual(pixel.open_folder(self.steam("FINAL FANTASY")).key, "ff1-pr")

    def test_an_android_package_is_known_by_its_manifest(self):
        folder = self.android()
        self.assertEqual([pixel.open_folder(p).key for p in (folder, folder / "AndroidManifest.xml")], ["ff5-pr-android"] * 2)
        self.assertEqual(pixel.open_folder(self.android_of(b"FFPR")).key, "ff1-pr-android")

    def android_of(self, package):
        self.folder = self.folder / "other"
        return self.android(package)

    def test_other_folders_are_not_taken(self):
        self.assertIsNone(pixel.open_folder(self.folder))
        self.assertIsNone(pixel.open_folder(self.steam("SOME OTHER GAME")))
        self.assertIsNone(pixel.open_folder(self.steam("FINAL FANTASY VI", bundles=0)))
        self.assertIsNone(pixel.open_folder(self.android_of(b"ffl_gp")))
        note = self.folder / "notes.txt"
        note.write_text("x")
        self.assertIsNone(pixel.open_folder(note))

    def test_a_folder_finds_its_field(self):
        steam, android = self.steam(), self.android()
        found = lambda path: (lambda f: (f.kind, f.key))(sources.recognise(path))
        self.assertEqual([found(p) for p in (steam, steam / "FINAL FANTASY IV.exe", android, android / "AndroidManifest.xml")],
                         [("title", "ff4-pr"), ("title", "ff4-pr"), ("title", "ff5-pr-android"), ("title", "ff5-pr-android")])
        data = FFData()
        done, failed = sources.add_all(data, [steam, android])
        self.assertEqual(([f.key for f in done], failed, sorted(data.titles)), (["ff4-pr", "ff5-pr-android"], [], ["ff4-pr", "ff5-pr-android"]))
        self.assertTrue(editions.BY_KEY["ff4-pr"].loaded(data))
        self.assertFalse(editions.BY_KEY["ff5-pr"].loaded(data))                # the Android package alone is only something to compare with
        with self.assertRaises(ValueError):
            data.set_title("ff6-pr", steam)


class EntryTests(unittest.TestCase):
    def test_each_stands_under_its_own_title(self):
        for n in pixel.NUMBERS:
            edition = editions.BY_KEY[pixel.STEAM[n]]
            self.assertEqual((edition.game, edition.family), (pixel.TITLES[n], f"ff{n}pr"))
            self.assertIn(edition, editions.editions_of(pixel.TITLES[n]))
            self.assertGreater(len(editions.editions_of(pixel.TITLES[n])), 1)
            self.assertLessEqual({"audio", "saved-games", "battle"}, edition.capabilities)
        self.assertEqual(editions.games()[1:7], [pixel.TITLES[n] for n in pixel.NUMBERS])

    def test_each_has_a_card_with_both_folders(self):
        for n in pixel.NUMBERS:
            card = next(c for c in sources.CARDS if c.edition == pixel.STEAM[n])
            self.assertEqual([(f.key, f.folder, f.optional) for f in card.fields], [(pixel.STEAM[n], True, False), (pixel.ANDROID[n], True, True), (pixel.SAVED[n], True, True)])

    def test_each_has_its_pages(self):
        for n in pixel.NUMBERS:
            family, offered = f"ff{n}pr", editions.BY_KEY[pixel.STEAM[n]].capabilities
            labels = [page.label for view in registry.VIEWS if view.needs <= offered for page in view.other.get(family, ())]
            self.assertEqual(labels, ["Extract", "Saves", "Maps", "Scripts", "Characters", "Monsters", "Tilesets", "Backgrounds", "Battle effects", "Interface", "Effect Player", "Browser",
                                      "Battle Calculator", "Rules of Battle", "Text", "Music"])
            for view in registry.VIEWS:
                for page in view.other.get(family, ()):
                    self.assertEqual((page.cls.EDITION, page.cls.GAME.title), (pixel.STEAM[n], pixel.TITLES[n]))

    def test_the_readers_are_copied_whole(self):
        recorded = load_json("SOURCE.json")["files"]
        for name in ("tools/pr_bundle.py", "tools/pr_meta.py", "tools/pr_game.py", "tools/pr_media.py", "data/pr_builds.json", "data/pr_commands.json", "data/pr_columns.json", "data/pr_syscalls.json",
                     "tools/pr_sound.py", "tools/pr_save.py", "tools/pr_textures.py", "tools/pr_concord.py", "data/pr_save.json", "data/pr_concord.json", "docs/games/pr-rules.md", "tools/pr_calc.py", "data/pr_special.json",
                     "tools/pr_rules_spoils.py", "tools/pr_rules_learning.py"):
            self.assertIn(name, recorded)

    def test_tables_without_a_game(self):
        tables = PixelTables()
        self.assertFalse(tables.available())
        self.assertEqual(list(tables.specs)[:2], ["monster", "monster_party"])
        self.assertEqual(len(tables.specs), len(load_json("data/pr_columns.json")["tables"]))
        with self.assertRaises(FileNotFoundError):
            tables.rows("monster")

    def test_a_key_prints_its_text(self):
        said = Said("MSG_1", "Tonic")
        self.assertEqual((str(said), said == "MSG_1", json.dumps([said]), str(Said("MSG_2", ""))), ("MSG_1 (Tonic)", True, '["MSG_1"]', "MSG_2"))


class MadeGameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = made_game()
        cls.events = PixelEventService(cls.game)

    def test_floors_take_the_numbers_of_the_table(self):
        game = self.game
        self.assertEqual(game.floors, {1: ("Map_10010", "Map_10010"), 7: ("Map_20011", "Map_20011_1"), 8: ("Map_20011", "Map_20011_3")})      # the last has no row
        self.assertEqual((game.world_numbers, game.worlds), ((1,), 1))
        self.assertEqual([game.place(n) for n in game.map_numbers], ["The World (Map_10010)", "Old Keep: 1F (Map_20011_1)", "(Map_20011_3)"])
        self.assertEqual(game.map_label(7), "7  Old Keep: 1F (Map_20011_1)")
        self.assertEqual((game.title, game.version, game.fingerprint), ("Final Fantasy IV", "Pixel Remaster, Steam, another build than the one FFSentinel read", "pixel-1:" + "0" * 16))

    def test_things_on_a_floor(self):
        found = self.game.objects(7)
        self.assertEqual({k: len(v) for k, v in found.items()}, {"exits": 1, "triggers": 0, "people": 1, "chests": 1})
        way, guard, chest = found["exits"][0], found["people"][0], found["chests"][0]
        self.assertEqual((way["x"], way["y"], way["to"], way["point"], way["map"]), (1, 0, 1, 2, 1))
        self.assertEqual((guard["x"], guard["y"], guard["script"]), (0, 1, "sc_e_0001"))
        self.assertEqual((chest["number"], chest["what"]), (3, "Tonic x2"))
        self.assertIn("to Map_10010", self.game.line("exits", way))
        self.assertTrue(self.game.starts(guard, "sc_e_0001: 5 commands"))
        self.assertFalse(self.game.starts(way, "sc_e_0001: 5 commands"))
        notes = self.game.notes(7)
        self.assertIn("1 scripts, 1 more named with no file behind them", notes)
        self.assertIn("not marked: 1 MoveArea", notes)
        self.assertEqual(self.game.notes(8)[-1], "The table map has no row for this floor.")

    def test_a_floor_is_drawn_dot_for_dot(self):
        image, square = self.game.map_image(1)
        self.assertEqual((image.size, square, image.getextrema()[3]), ((64, 48), 16, (0, 0)))

    def test_tables_put_numbers_in_words(self):
        tables = self.game.tables
        self.assertEqual(sorted(tables.specs), ["area", "content", "item", "map", "monster", "monster_ai_script", "script"])
        imp, ogre, _bat = tables.rows("monster")
        self.assertEqual((imp.id, imp.name, imp.jp, imp.fields["hp"], str(imp.fields["mes_id_name"])), (1, "Imp", "インプ", 8, "MSG_MON_1 (Imp)"))
        self.assertEqual((imp.links, ogre.links), ([("script id", "monster_ai_script", 1)], []))
        tonic = tables.row("content", 3)
        self.assertEqual((tonic.name, tonic.desc, tonic.links), ("Tonic", "Heals a little.", [("type value", "item", 1)]))
        self.assertEqual(tables.name("monster", 2), "Ogre")
        self.assertIn("HIGH", tables.meaning("monster", "hp"))
        self.assertEqual((tables.meaning("monster", "id"), tables.byte_map("monster"), tables.unread_bytes("monster")), ("the number of the row", {}, []))
        self.assertIn("Ogre", tables.export("monster", "csv"))

    def test_scripts_are_listed_once(self):
        events = self.events
        self.assertEqual(events.maps(), [(MAPS, 0, 7), (LOOSE, 0, 0), (LOOSE, 0, 1), (BATTLES, 0, 0)])
        self.assertEqual([events.map_label(*m) for m in events.maps()],
                         ["7  Old Keep: 1F (Map_20011_1)", "Shared: Resident", "In a map's folder, named by no floor", "BattleScript"])
        listed = sum(len(events.events(group, number)["events"]) for group, _pack, number in events.maps())
        self.assertEqual(listed, len(self.game.files.scripts()) - len(self.game.files.scripts("monster")))

    def test_a_script_in_words_with_its_links(self):
        events = self.events
        event = events.events(MAPS, 7)["events"][0]
        self.assertEqual(event["summary"], "sc_e_0001: 5 commands, old event 16")
        packets = events.packets(event["scripts"])
        self.assertEqual([p.text for p in packets][:3], ["Main:", "0000  Nop: nothing", '0001  Msg: says a line | "Guard: Welcome."'])
        self.assertEqual(packets[3].links, [("content 3 Tonic", "content", 3)])
        self.assertEqual(packets[4].links, [("floor 1  The World (Map_10010)", "map", 1), ("script sc_free", "event", "sc_free")])
        self.assertEqual(events.place_of("sc_free"), (LOOSE, 1, 0))
        self.assertEqual(events.usage_index(), {("content", 3): [(MAPS, 7, 0, 3)], ("map", 1): [(MAPS, 7, 0, 4)]})
        unknown = events.events(LOOSE, 1)["events"][0]["scripts"][1][2]
        self.assertEqual(unknown, "0000  Unheard 4 'x'")                          # a command without an entry stays as it is
        self.assertEqual(events.events(LOOSE, 1)["events"][0]["scripts"][2][2], "0001  SysCall: no routine of this name in the program of this game | 'no such routine', i0=2")

    def test_a_routine_is_found_by_the_sum_of_its_name(self):
        import zlib
        reader, files = self.game.reader, self.game.files
        self.assertEqual(sorted(reader.SYSCALLS["names"]), ["1", "2", "3", "4", "5", "6"])
        sum_of_a_name, method = next(iter(reader.SYSCALLS["names"]["4"].items()))
        self.assertIn(method, reader.SYSCALLS["routines"])
        call = reader.Command(0, "SysCall", [], [], ["no such routine"], "", "")
        self.assertEqual(files.routine(call), (None, None))
        self.assertEqual(len(sum_of_a_name), 8)
        self.assertEqual("%08x" % zlib.crc32("no such routine".encode()) in reader.SYSCALLS["names"]["4"], False)
        self.assertTrue(all(entry["sure"] in ("HIGH", "MEDIUM", "NAME", "OPEN") and entry["does"] for entry in reader.SYSCALLS["routines"].values()))

    def test_what_monsters_do(self):
        ai = PixelAiService(self.game)
        self.assertEqual(ai.scripts(0), [(1, "Imp  (sc_ai_001_Imp)", False), (3, "Bat  (sc_ai_002_Gone, not in the game)", True)])
        lines = ai.listing(0, 1)[1]
        self.assertEqual([(line.label, line.text) for line in lines], [("Turn", "0000  Nop: nothing"), ("", "0001  Exit: ends the script or the routine of a figure")])
        self.assertIn("no such file", ai.listing(0, 3)[1][0].text)

    def test_texts_stand_behind_their_keys(self):
        texts = self.game.texts()
        self.assertEqual(list(texts), ["Story: what is said", "System: names, menus, battle"])
        story = texts["Story: what is said"]()
        self.assertEqual([record[:2] for record in story], [["[MSG_S_1] ようこそ。", "[MSG_S_1] Guard: Welcome."], ["[MSG_S_2] さらば。", ""]])
        self.assertEqual(len(story[0]), 12)

    def test_the_game_of_a_field(self):
        class Data:
            titles = {}
        self.assertIsNone(game_of(Data, "ff4-pr"))
        self.assertIsNone(game_of(Data, "ff4-snes"))


class OlderTests(unittest.TestCase):
    """The numbers of the first versions, as FFSentinel's pairs give them. Only numbers stand there, so no cartridge is needed."""

    def test_rows_carry_their_old_number(self):
        game = made_game()
        self.assertEqual((game.older.machine, [game.older.row("monster", n) for n in (1, 2)]), ("Super Famicom", [0, 1]))
        self.assertEqual([r.fields["first_version"] for r in game.tables.rows("monster")][:2], [0, 1])
        self.assertIn("pr_concord", game.tables.meaning("monster", "first_version"))
        self.assertNotIn("first_version", game.tables.rows("script")[0].fields)
        self.assertEqual(game.older.row("map", 1), None)

    def test_a_floor_names_its_old_map(self):
        older = made_game().older
        floor, (old, right, down, grade) = next((f, p) for f, p in older._maps.items() if p[1] > 0 and p[2] < 0)
        self.assertEqual(older.map_notes(floor), [f"Super Famicom: map {old}, moved {right} right and {-down} up ({ {'H': 'HIGH', 'M': 'MEDIUM', 'L': 'LOW'}[grade]})"])
        self.assertEqual(older.map_notes("Map_0"), [])
        self.assertTrue(older.map_notes("Map_10010")[0].startswith("Super Famicom: world 0"))

    def test_scenes_and_texts(self):
        game = made_game()
        self.assertEqual(game.older.lines, {})                                  # a build with other lines keeps its texts without old numbers
        self.assertEqual((game.older.scene("sc_dummy"), game.older.scene("sc_e_9999")), ([], []))
        number, old = next(iter(game.older.book["scenes"]["of"].items()))
        self.assertEqual(game.older.scene(f"sc_e_{int(number):04d}_2"), old)

    def test_each_game_has_pairs(self):
        for n in pixel.NUMBERS:
            older = made_game(number=n).older
            self.assertGreater(len(older._maps), 60, n)
            self.assertTrue(all(older.knows(t) for t in ("monster", "ability", "content", "weapon", "bgm_asset", "product_group")), n)


class SavedTests(unittest.TestCase):
    """A saved game of our own making, shut with two words of our own."""
    WORDS = {"Password": "one word of ours", "Salt": "and another of ours", "IterationCount": 10}

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.S = tool("pr_save")
        self.game = made_game()
        before = self.S.constants
        self.S.constants = lambda _names, *_kind: dict(self.WORDS)
        self.addCleanup(setattr, self.S, "constants", before)

    def shut(self, value, form):
        """A value in the form the game writes it: texts of JSON inside texts of JSON."""
        S = self.S
        if form.startswith("[["):
            return [self.shut(x, form[2:-2]) for x in value]
        if value in ("", None) or form in ("int", "bool"):
            return value
        if form.startswith("["):
            return json.dumps({"target": [self.shut(x, form[1:-1]) for x in value]})
        if form.startswith("{"):
            return json.dumps({"keys": list(value), "values": [self.shut(x, form[1:-1].partition(":")[2]) for x in value.values()]})
        return json.dumps(self.inside(value, form))

    def inside(self, value, name):
        fields = self.S.CLASSES[name]["fields"]
        return {k: self.shut(v, fields[k]["holds"]) if "holds" in fields.get(k, {}) else v for k, v in value.items()}

    def blank(self, name):
        out = {}
        for key, field in self.S.CLASSES[name]["fields"].items():
            form = field.get("holds", "")
            if 4 in field.get("games", (4,)):
                out[key] = [] if form.startswith("[") else {} if form.startswith("{") else self.blank(form) if form else "" if key in ("name", "currentArea", "currentLocation", "timeStamp", "pictureData") else 0
        return out

    def write(self, folder, name, value, kind):
        path = folder / self.S.file_name(name)
        path.write_bytes(self.S.pack(json.dumps(self.inside(value, kind)), self.S.lock(None)))
        return path

    def slot(self):
        slot, member = self.blank("slot"), self.blank("character")
        member.update(id=4, name="Nobody", currentExp=55, equipmentList={"1": {"contentId": 3, "count": 1}})
        member["parameter"].update(currentHP=30, addtionalPower=2)
        slot.update(id=3, playTime=3725.0)
        slot["userData"].update(ownedCharacterList=[member], corpsList=[{"id": 2, "characterId": 4}], owendGil=1234, currentArea="MSG_A_2", normalOwnedItemList=[{"contentId": 3, "count": 7}], steps=99)
        slot["mapData"]["mapId"] = 7
        slot["dataStorage"].update(scenario=[5, 0, 1], **{"global": [0, 9]})
        return slot

    def test_a_folder_of_them_is_read(self):
        home = self.folder / "FINAL FANTASY IV PR" / "Steam" / "1"
        home.mkdir(parents=True)
        self.write(home, "slot3.sav", self.slot(), "slot")
        self.write(home, "PictureBook.sav", {"scenarioFlags": [1], "monsterDefeats": {"2": 3}, "totalSubjugationCount": 3}, "book")
        (home / "other.txt").write_text("not a save")
        title = open_title(home)
        self.assertEqual((title.key, title.sure, len(title)), ("ff4-pr-save", True, 2))
        self.game.saved = str(home)
        slot, book = self.game.saves
        self.assertEqual((slot.name, slot.summary, book.name), ("slot 3", "Old Keep, 1,234 gil, 1:02:05", "the library"))
        parts = {p.label: p for p in slot.parts}
        members = {row[0]: row[1] for row in parts["Members"].rows}
        self.assertEqual((parts["Members"].columns[1], members["in the party"], members["HP"], members["worn, slot 1"], members["added power"]), ("Nobody", "place 2", 30, "Tonic", 2))
        self.assertEqual(parts["Items"].rows, (("", "Tonic", 3, 7),))
        self.assertEqual(parts["Flags"].rows, (("scenario", 0), ("scenario", 2), ("scenario", 64)))
        self.assertEqual(parts["Variables"].rows, (("global", 1, 9),))
        self.assertIn(("map", "7 Old Keep: 1F (Map_20011_1)"), parts["The game"].rows)
        self.assertEqual({p.label: p for p in book.parts}["Monsters"].rows, (("Ogre", 2, 3),))

    def test_it_finds_its_field(self):
        named, bare = self.folder / "FINAL FANTASY VI PR", self.folder / "copies"
        for folder in (named, bare):
            folder.mkdir()
            self.write(folder, "slot3.sav", self.slot(), "slot").rename(folder / "mine.sav")
        self.assertEqual(sources.recognise(named / "mine.sav").key, "ff6-pr-save")
        data = FFData()
        with self.assertRaisesRegex(ValueError, "Saved games field"):
            sources.add(data, bare / "mine.sav")
        self.assertEqual(sources.add(data, bare / "mine.sav", sources.BY_KEY["title", "ff2-pr-save"]).key, "ff2-pr-save")
        self.assertEqual(str(data.titles["ff2-pr-save"].path), str(bare / "mine.sav"))
        self.assertFalse(editions.BY_KEY["ff2-pr"].loaded(data))

    def test_what_is_no_save_is_left_alone(self):
        for name, content in (("a.sav", b"\0" * 8192), ("b.sav", b"too short"), ("c.txt", b"A" * 64)):
            (self.folder / name).write_bytes(content)
            self.assertIsNone(pixel.open_saved(self.folder / name), name)
        self.assertIsNone(pixel.open_saved(self.folder))
        self.game.saved = str(self.write(self.folder, "slot3.sav", self.slot(), "slot"))
        self.WORDS = {**self.WORDS, "Salt": "of another program"}
        self.assertIn("cannot be opened", self.game.saves[0].summary)


class SoundTests(unittest.TestCase):
    def test_songs_say_where_they_are_heard(self):
        change = {DATA + "Master/map.csv": table(("id", "map_name", "map_title", "area_id", "script_id", "bgm_id", "monster_set_id"), (1, "Map_10010", "", 1, 0, 9, 0), (7, "Map_20011_1", "MSG_T_1", 2, 0, 9, 0)),
                  DATA + "Master/monster_party.csv": table(("id", "battle_bgm_asset_id"), (1, 9), (2, 9))}
        self.assertEqual(dict(made_game(change=change).sounds.places), {9: ["The World", "Old Keep: 1F", "2 fights"]})
        self.assertEqual((made_game().songs, made_game().samples), ([], []))


class PictureTests(unittest.TestCase):
    def test_pillow_gives_what_the_reader_gives(self):
        import random
        PixelGame("", "ff1-pr", made_game(number=1).files)                      # a game brings the fast way with it
        textures = tool("pr_textures")
        self.assertTrue(callable(textures.rgba.slow))
        draw = random.Random(5)
        for form in (10, 12, 25):
            data = bytes(draw.randrange(256) for _ in range(textures.SIZES[form] * 4 * 3 + 7))        # 14 by 10 dots, and something behind them
            self.assertEqual(textures.rgba(form, 14, 10, data), textures.rgba.slow(form, 14, 10, data), form)
        with self.assertRaises(ValueError):
            textures.rgba(10, 64, 64, b"short")

    def test_every_picture_has_one_page(self):
        base = "Assets/GameAssets/"
        paths = ("Common/Res/Effects/Textures/Sprites/spark.png", "Common/Res/Battle/HitSprite/hit.png", "Common/UI/Icons/content/sword.png", "Serial/Res/Gallery/gl_1/gallery_000.png",
                 "Serial/Res/Chara/Face/face.png", "Serial/Res/Battle/Background/field.png", "Serial/Res/Map/Map_20011/sheet.png")
        game = made_game(change={base + p: "" for p in paths})
        found = {kind: [(p.key, p.group) for p in game.pictures(kind)] for kind in ("effects", "interface")}
        self.assertEqual(found["effects"], [("battle_hitsprite_hit", "Battle/HitSprite"), ("effects_spark", "Effects")])
        self.assertEqual(found["interface"], [("ui_icons_content_sword", "UI/Icons"), ("gallery_gl_1_gallery_000", "Gallery")])


class CompareTests(unittest.TestCase):
    def test_two_versions_side_by_side(self):
        from ffd.comparison.editions import Comparison, PixelSide, tally
        later = made_files()
        later[DATA + "Master/monster.csv"] = later[DATA + "Master/monster.csv"].replace("MSG_MON_2,20", "MSG_MON_2,25")
        later[DATA + "Message/story_mes_en.txt"] = "MSG_S_0\tA new line.\n" + later[DATA + "Message/story_mes_en.txt"]
        castle = RES + "Map/Map_20011/Map_20011_1/sc_e_0001.json"
        later[castle] = script(("Nop", (), ()), ("Nop", (), ()), ("Msg", (), ("MSG_S_1",)), ("GetItem", (3, 1), ()), ("ChangeMap", (1, 2), ("sc_free",)), ("Exit", (), ()))
        sides = [PixelSide(game.key, game.version, game, game.title, PixelEventService, PixelAiService) for game in (made_game(change=later), made_game(platform="Android"))]
        compared = Comparison(*sides)
        self.assertTrue(compared.same_numbers)
        states = {}
        for part, _key, label, make, check in compared.sections():
            if part != "pictures":
                states[label] = {k: v for k, v in tally([check(p) for p in make()]).items() if v}
        self.assertEqual(states["monster: monsters"], {"same": 2, "different": 1})
        self.assertEqual(states["Story: what is said"], {"same": 1, "only A": 1})        # paired by their keys, though a line was added before them
        self.assertEqual(states["Events of the maps"], {"same": 3, "different": 1})
        self.assertEqual(states["Battle scripts: monsters"], {"same": 1})
        self.assertEqual(states["Maps as pictures"], {"same": 3})
        pair = next(p for p in compared.scripts() if p.a == 7)
        rows = compared.lines(pair)[2]
        self.assertEqual([state for _i, _j, state in rows if state != "same"], ["only A"])  # one command more, and no line after it counts as changed


@unittest.skipUnless(STEAM, "set FFPR_STEAM to the folder with the Steam folders of the Pixel Remasters")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.games = {}
        for entry in sorted(os.scandir(STEAM), key=lambda e: e.name):
            found = pixel.open_folder(entry.path) if entry.is_dir() else None
            if found is not None:
                cls.games[pixel.NUMBER_OF[found.key]] = PixelGame(found.path, found.key)

    def test_the_builds_are_those_of_the_page(self):
        self.assertTrue(self.games)
        book = tool("pr_game").BOOK["builds"]
        for n, game in self.games.items():
            known = book[f"{n} Steam"]
            self.assertTrue(game.known, n)
            self.assertEqual(len(game.map_numbers), known["maps"][1], n)
            own = [t for t in game.tables.specs if t != "special_cases"]
            self.assertEqual((len(own), sum(len(game.tables.rows(t)) for t in own)), tuple(known["tables"]), n)

    def test_the_special_cases_are_a_table(self):
        lists = load_json("data/pr_special.json")["lists"]
        for n, game in self.games.items():
            rows = game.tables.rows("special_cases")
            self.assertEqual({r.fields["list"] for r in rows}, {name for name, about in lists.items() if n in about["games"] and game.files.special()[name]}, n)
            self.assertTrue(all(r.fields["what_for"] for r in rows), n)
            self.assertTrue(any(r.links for r in rows), n)
            for row in rows:
                for _words, table, number in row.links:
                    self.assertIsNotNone(game.tables.row(table, number), (n, row.name))

    def test_every_script_is_listed_once_and_put_in_words(self):
        for n, game in self.games.items():
            events, ai = PixelEventService(game), PixelAiService(game)
            listed = [path for group, _pack, number in events.maps() for path in events._paths(group, number)]
            self.assertEqual(len(listed), len(set(listed)), n)
            self.assertEqual(len(listed), len(game.files.scripts()) - len(game.files.scripts("monster")), n)
            commands = sum(sum(not head for head, _text, _links in events.steps(path)) for path in listed + [p for _n, _s, p in ai.owners.values() if p])
            self.assertGreater(commands, 15000, n)
            self.assertTrue(all(events.usage_index().values()), n)
            for slot, _label, empty in ai.scripts(0):
                self.assertTrue(empty or ai.listing(0, slot)[1], (n, slot))

    def test_floors_things_and_pictures(self):
        for n, game in self.games.items():
            for number in game.map_numbers[::25]:
                image, square = game.map_image(number)
                floor = game.floor(number)
                self.assertEqual(image.size, (floor.width * square, floor.height * square), (n, number))
                self.assertEqual(set(game.objects(number)), {"exits", "triggers", "people", "chests"})
                self.assertTrue(game.notes(number))
            for kind in ("characters", "monsters", "tilesets", "backgrounds", "effects", "interface"):
                found = list(game.pictures(kind))
                self.assertEqual(len({p.key for p in found}), len(found), (n, kind))
                for picture in found[::max(1, len(found) // 12)]:
                    try:
                        self.assertGreater(min(picture.make().size), 0, (n, picture.key))
                    except FileNotFoundError:                                   # the folder may hold a part of the game
                        self.assertIn(kind, ("effects", "interface"))
            self.assertTrue(all(len(record) == 12 for make in game.texts().values() for record in make()), n)

    def test_a_module_is_built_and_passes(self):
        for n in (2, 4):                                                          # two of the quicker ones
            if n in self.games:
                for what, ok, said in tool("pr_module").check(self.games[n].path):
                    self.assertTrue(ok, (n, what, said))

    def test_the_first_versions_stand_beside(self):
        for n, game in self.games.items():
            for table, least in (("monster", 128), ("ability", 59), ("content", 103), ("bgm_asset", 25), ("product_group", 28)):
                self.assertGreaterEqual(sum(r.fields["first_version"] != "" for r in game.tables.rows(table)), least, (n, table))
            noted = sum(any(line.startswith(game.older.machine) for line in game.older.map_notes(floor)) for _package, floor in game.floors.values())
            self.assertGreater(noted, len(game.floors) // 3, n)
            self.assertGreater(len(game.older.lines), 200, n)

    def test_songs_and_sounds(self):
        import io
        import wave
        for n, game in self.games.items():
            songs = game.songs
            self.assertGreater(len(songs), 50, n)
            self.assertGreater(sum(bool(s["title"]) for s in songs), 20, n)
            self.assertGreater(sum(s["note"] != "" for s in songs), 24, n)
            self.assertEqual(len({s["name"] for s in songs}), len(songs), n)
            for sample in game.samples:                                         # the first one whose file is there: a folder may hold a part of the game
                try:
                    data = sample["make"]()
                except FileNotFoundError:
                    continue
                self.assertGreater(wave.open(io.BytesIO(data)).getnframes(), 0, (n, sample["name"]))
                break

    def test_the_calculator(self):
        from ffd.titles.pixel.battle import Setup
        for n, game in self.games.items():
            rules = game.battle
            pick = lambda what, word, job=0: next((rules.number(c) for c in rules.choices(what, job) if word in c), 0)
            job = {1: 1, 3: 2, 5: 4}.get(n, 0)
            who = rules.person(job) if n in (1, 3) else rules.number(rules.choices("who")[0])
            arms = rules.choices("right", rules.job_of(who, job))
            self.assertGreater(len(arms), 3, n)                                  # a dark knight has three swords
            self.assertLess(len(arms), len(rules.choices("right")) + (n == 2), n)
            s = Setup(who=who, job=job, level=30, monster=pick("monster", "Goblin") or 1, right=rules.number(arms[3]), spell=rules.number(rules.choices("spell")[4]))
            head, below, lines = rules.blow(s, 60)
            self.assertIn("HP", below)
            self.assertEqual(lines[0][0], "Strikes")
            self.assertTrue(all(isinstance(v, str) for _k, v in rules.sheet(s) + rules.beast(s) + rules.struck(s, 20) + rules.spell(s, 20)[1]), n)
            strong = Setup(**{**vars(s), "strength": 99})
            self.assertEqual(dict(rules.sheet(strong))["Strength"][:2], "99")
            self.assertEqual(rules.clash(s.right, 0), "")
        five = self.games[5].battle
        find = lambda what, word: next(five.number(c) for c in five.choices(what) if c.split(" ", 1)[-1] == word)
        knight = Setup(who=find("who", "Bartz"), job=find("job", "Knight"), level=20, monster=find("monster", "Goblin"), right=find("right", "Broadsword"))
        self.assertTrue(five.blow(knight)[0].startswith("135 to 144"))          # by hand: (15 to 16) x (20 x 51 / 128 + 2)
        self.assertIn("both hands", five.clash(find("right", "Silver Harp"), find("right", "Broadsword")))

    @unittest.skipUnless(ANDROID, "set FFPR_ANDROID to a folder with unpacked Android packages of the Pixel Remasters")
    def test_steam_beside_android(self):
        from ffd.comparison.editions import Comparison, sides, tally
        compared = 0
        for entry in sorted(os.scandir(ANDROID), key=lambda e: e.name):
            found = pixel.open_folder(entry.path) if entry.is_dir() else None
            if found is None or pixel.NUMBER_OF[found.key] not in self.games:
                continue
            data = FFData()
            sources.add_all(data, [self.games[pixel.NUMBER_OF[found.key]].path, found.path])
            both = [s for s in sides(data) if s.key in (found.key, pixel.STEAM[pixel.NUMBER_OF[found.key]])]
            self.assertEqual(len(both), 2)
            comparison = Comparison(*both)
            for part, _key, label, make, check in comparison.sections():
                if part in ("tables", "texts", "battle"):
                    self.assertTrue(sum(tally([check(p) for p in make()]).values()) or part == "tables", label)
            compared += 1
        self.assertTrue(compared)


if __name__ == "__main__":
    unittest.main()
