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
            self.assertNotIn("audio", edition.capabilities)                    # sound is not read yet
        self.assertEqual(editions.games()[1:7], [pixel.TITLES[n] for n in pixel.NUMBERS])

    def test_each_has_a_card_with_both_folders(self):
        for n in pixel.NUMBERS:
            card = next(c for c in sources.CARDS if c.edition == pixel.STEAM[n])
            self.assertEqual([(f.key, f.folder, f.optional) for f in card.fields], [(pixel.STEAM[n], True, False), (pixel.ANDROID[n], True, True)])

    def test_each_has_its_pages(self):
        for n in pixel.NUMBERS:
            family, offered = f"ff{n}pr", editions.BY_KEY[pixel.STEAM[n]].capabilities
            labels = [page.label for view in registry.VIEWS if view.needs <= offered for page in view.other.get(family, ())]
            self.assertEqual(labels, ["Extract", "Maps", "Scripts", "Characters", "Monsters", "Tilesets", "Backgrounds", "Browser", "Text"])
            for view in registry.VIEWS:
                for page in view.other.get(family, ()):
                    self.assertEqual((page.cls.EDITION, page.cls.GAME.title), (pixel.STEAM[n], pixel.TITLES[n]))

    def test_the_readers_are_copied_whole(self):
        recorded = load_json("SOURCE.json")["files"]
        for name in ("tools/pr_bundle.py", "tools/pr_meta.py", "tools/pr_game.py", "tools/pr_media.py", "data/pr_builds.json", "data/pr_commands.json", "data/pr_columns.json", "data/pr_syscalls.json"):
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
        self.assertEqual(event["summary"], "sc_e_0001: 5 commands")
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
            self.assertEqual((len(game.tables.specs), sum(len(game.tables.rows(t)) for t in game.tables.specs)), tuple(known["tables"]), n)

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
            for kind in ("characters", "monsters", "tilesets", "backgrounds"):
                found = list(game.pictures(kind))
                self.assertEqual(len({p.key for p in found}), len(found), (n, kind))
                for picture in found[::max(1, len(found) // 12)]:
                    self.assertGreater(min(picture.make().size), 0, (n, picture.key))
            self.assertTrue(all(len(record) == 12 for make in game.texts().values() for record in make()), n)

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
