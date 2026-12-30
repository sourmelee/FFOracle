"""Record Keeper: made-up figures, no game file. With the owner's files: ``FFRK_DATA`` (the app's data folder, or an archive of it) and ``FFRK_APP`` (the Japanese .apk)."""
import io
import json
import os
import random
import tempfile
import time
import unittest
import urllib.parse
import zipfile
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.sprites.mobile_to_android import convert_mobile_sheet_to_android, load_mapping_spec
from ffd.titles.ffrk import arrange, data, port, sheets, tiles
from ffd.titles.ffrk.battle import Attack, percents, reckon
from ffd.titles.ffrk.drawing import Canvas, M, Picture
from ffd.titles.ffrk.playback import Playback

DATA, APP = os.environ.get("FFRK_DATA"), os.environ.get("FFRK_APP")
HERO, FIGURE = "lang/ab/character/player/sab/107001/", "lang/ab/character/dot/player/107001/"
MAPPINGS = Path(port.__file__).resolve().parents[2] / "sprites" / "mappings"
#: move -> pictures of the figure, each of its own colour
MOVES = {"idle": 1, "ready": 1, "attack": 2, "attack_2": 2, "chant_wait": 2, "chant_end": 1, "hands_up": 2, "fatal": 1, "damage": 1, "dead": 1, "walk": 2}
ALL_ROUND = {**MOVES, "stop": 1, "front": 1, "front_walk": 4, "back": 1, "back_walk": 4, "front_hands_up": 2, "sad": 1, "squat": 1}


def colour(move, index):
    names = [(m, i) for m, n in sorted(ALL_ROUND.items()) for i in range(n)]
    at = names.index((move, index))
    return 40 + at * 5, 255 - at * 5, 90 + at % 3 * 60, 255


def figure(folder, moves, like=None):
    """{file: bytes} of a figure of 16 x 24 dots; the one that lies is 24 x 12. ``like``: (move, frame) -> the pose it is drawn as."""
    sheet, parts, action, x = Image.new("RGBA", (16 * sum(moves.values()) + 24, 24)), {}, {}, 0
    for move, count in moves.items():
        frames = []
        for i in range(count):
            wide, high = (24, 12) if move == "dead" else (16, 24)
            sheet.paste(colour(*(like or {}).get((move, i), (move, i))), (x, 0, x + wide, high))
            parts[f"{move}_{i}.png"] = {"frame": {"x": x, "y": 0, "w": wide, "h": high}, "rotated": False, "sourceSize": {"w": 48, "h": 48},
                                        "spriteSourceSize": {"x": (48 - wide) // 2, "y": 36 - high, "w": wide, "h": high}}
            frames.append({"duration": 3, "layer": [{"image": f"./{folder}img.png", "uv": f"{move}_{i}.png", "offset": [0, 0]}]})
            x += wide
        action[move] = {"loop": move == "walk", "frame": frames}
    out = io.BytesIO()
    sheet.save(out, "PNG")
    return {folder + "img.png": out.getvalue(), folder + "img.json": json.dumps({"frames": parts}).encode()}, json.dumps({"action": action}).encode()


SHAPES = figure                                             # by a name no test uses for something else


def scene(*nodes, size=(320, 480), tags=None):
    return {"files": {}, "node": list(nodes), "tags": tags or {}, "size": size}


def files():
    pictures, base = figure(HERO, MOVES)
    more, whole = figure(FIGURE, ALL_ROUND)
    return {"js/battle.js": b"", HERO + "base.sajson": base, FIGURE + "107001.sajson": whole, **pictures, **more}


def maps():
    """files() with two dungeon maps, their 40 squares and which square lies where."""
    chance = random.Random(4)
    squares = [np.array([[[chance.randrange(3) * 90, i * 6, chance.randrange(2) * 200, 255] for _x in range(16)] for _y in range(16)], np.uint8) for i in range(40)]
    drawn = {n: [[chance.randrange(40) for _x in range(12)] for _y in range(9)] for n in (104001, 104002)}
    content = files()
    for n, words in drawn.items():
        folder = f"lang/ab/original_scenario/battle_list/map/{n}/"
        ground = np.pad(np.concatenate([np.concatenate([squares[w] for w in row], axis=1) for row in words]), ((3, 0), (5, 0), (0, 0)))
        roof = np.zeros_like(ground)
        roof[3 + 32:3 + 48, 5 + 16:5 + 32] = squares[7][::-1]
        for name, pixels in (("ground.png", ground), ("roof.png", roof)):
            out = io.BytesIO()
            Image.fromarray(pixels, "RGBA").save(out, "PNG")
            content[folder + name] = out.getvalue()
        high, wide = ground.shape[:2]
        attrs = lambda scale=1, frame=(0, 0, 0, 0): {"alpha": 1, "anchor": [.5, .5], "color": [1, 1, 1], "frame": list(frame), "rotation": [0, 0, 0], "scale": [scale, scale], "visible": True}
        picture = lambda name: {"name": name, "type": "image", "attrs": {**attrs(frame=(0, 0, wide, high)), "blend": "alpha", "filtering": False, "image": {"url": f"./{folder}{name}.png", "uvs": [0, 0, 1, 1]}}}
        layer = lambda name, *inside: {"name": name, "type": "null", "attrs": attrs(1.5), "children": list(inside)}
        content[folder + "map.json"] = json.dumps({"fps": 60, "screenSize": {"w": 320, "h": 480}, "tag": {"idle": [10, 20]}, "action": [], "tree": [{"name": "map_nul", "type": "null", "attrs": attrs(), "children": [
            layer("map_base_layer_0_nul", picture("ground")), layer("map_char_layer_0_nul"), layer("map_base_layer_1_nul", picture("roof"))]}]}).encode()
    return content, squares, drawn


class Kept(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def write(self, where, content):
        for name, body in content.items():
            path = self.folder / where / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        return self.folder / where

    def game(self):
        return data.FfrkGame(data.open_files(self.write("short", files())))


class SourceTests(Kept):
    def test_recognition_keeps_no_open_archive(self):
        pack = self.folder / "pack.zip"
        with zipfile.ZipFile(pack, "w") as archive:
            archive.writestr("@replies/names", "{}")
            archive.writestr("js/battle.js", b"script")
        try:
            title = data.open_files(pack)
            self.assertEqual(data.open_files(pack).key, "ffrk-android")
            self.assertIsNone(title.dump)
            other = pack.rename(self.folder / "renamed.zip")
            other.rename(pack)
            game = data.FfrkGame(title)
            try:
                self.assertEqual(game.dump.read("js/battle.js"), b"script")
            finally:
                game.dump.zip.close()
        finally:
            data._opened.clear()

    def test_folder_archive_and_app(self):
        found = lambda path: (lambda f: (f.kind, f.key))(sources.recognise(path))
        self.assertEqual(found(self.write("short", files())), ("title", "ffrk-android"))
        pack, app = self.folder / "pack.zip", self.folder / "app.apk"
        with zipfile.ZipFile(pack, "w") as z:
            z.writestr("@replies/names", "{}")
            for name, body in files().items():
                z.writestr(name, body)
        self.assertEqual(found(pack), ("title", "ffrk-android"))
        with zipfile.ZipFile(app, "w") as z:
            z.writestr(data.SONGS + "bgm_07_002.ogg", b"OggS")
        self.assertEqual(found(app), ("title", "ffrk-app"))
        with zipfile.ZipFile(self.folder / "other.zip", "w") as z:
            z.writestr("a.txt", "a")
        self.assertIsNone(data.open_files(self.folder / "other.zip"))

    def test_the_apps_own_folder_is_read_without_its_sign_in(self):
        cache = data.tool("ffrk_cache")
        self.write("app/cache/ddb_cache/0a", {urllib.parse.quote(cache.SITE + name, safe=""): body for name, body in files().items()})
        secret = {"files/cookies.json", "shared_prefs/a.xml", "databases/b.db", "app_webview/Cookies"}
        self.write("app", dict.fromkeys(secret, b"secret"))
        opened, real = [], open

        def watched(path, *a, **k):
            opened.append(str(path).replace("\\", "/"))
            return real(path, *a, **k)
        with mock.patch("builtins.open", watched):
            game = data.FfrkGame(data.open_files(self.folder / "app"))
            self.assertEqual(list(game.shows("Heroes")), [107001])
            port.sheet(game, 107001, "battle")
        self.assertTrue(any("ddb_cache" in name for name in opened))
        self.assertFalse([name for name in opened if any(name.endswith(s) for s in secret)])

    def test_names_are_only_names(self):
        for group, names in json.loads((Path(data.__file__).parents[1] / "ffsentinel/data/ffrk_names.json").read_text(encoding="utf-8")).items():
            if isinstance(names, dict):
                for number, name in names.items():
                    self.assertTrue(number.isdigit() and 0 < len(name) < 70, (group, number))


def module_builder(name="ff7"):
    """tools/ff7_module.py or its like, loaded under a name of its own (FFSentinel's copy has tools that begin alike)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"fforacle_test_{name}_module", Path(port.__file__).resolve().parents[3] / "tools" / f"{name}_module.py")
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    return builder


class ModuleTests(Kept):
    @unittest.skipUnless(DATA and os.environ.get("FF7_PSX_DISC"), "needs FFRK_DATA and FF7_PSX_DISC")
    def test_the_whole_module_with_the_tables_of_the_disc(self):
        builder, out, said = module_builder(), self.folder / "modules" / "ff7", []
        builder.build(data.FfrkGame(data.open_files(DATA)), builder.recipe(), out, said.append, disc=os.environ["FF7_PSX_DISC"])
        self.assertIn("44 tables, 5055 rows. Nothing wrong found", "\n".join(said))
        manifest = json.loads((out / "module.json").read_text(encoding="utf-8"))
        self.assertEqual((len(manifest["tables"]), len(manifest["sources"])), (44, 2))
        self.assertEqual(sorted(p.stem for p in (out / "maps").glob("*.map")), ["md1stin", "nmkin_1", "nmkin_4", "nmkin_5", "nrthmk"])   # the bombing mission, from the platform to the core
        rows = {name: json.loads((out / "tables" / f"{name}.json").read_text(encoding="utf-8"))["rows"] for name in ("exits", "people", "chests", "fights", "songs", "encounters")}
        self.assertEqual([len(r) for r in rows.values()], [10, 3, 4, 4, 4, 6])
        self.assertTrue(all((out / "music" / row["file"]).is_file() for row in rows["songs"]))
        square = json.loads((out / "maps" / "md1stin.json").read_text(encoding="utf-8"))
        self.assertEqual((square["sheets"][-1], len(square["front"]), square["front"][3][8]), ("things", 42, "3"))    # a sheet of chests behind the map's own; the street lies above the stairs
        self.assertEqual((len(list((out / "monsters").iterdir())), len(list((out / "backdrops").iterdir()))), (29, 8))   # what a battle shows besides the party
        self.assertEqual(sorted(p.name for p in (out / "icons").iterdir()), ["hand.png", "window.png"])                # the game's own look: the frame and the hand
        self.assertEqual(sorted(p.name for p in (out / "sounds").iterdir()), ["back.wav", "cursor.wav", "refused.wav", "used.wav", "worn.wav"])   # and its menu's sounds
        who = json.loads((out / "tables" / "characters.json").read_text(encoding="utf-8"))
        self.assertEqual((len(who["rows"]), [row["figure"] for row in who["rows"]][:3], who["columns"]["figure"]), (9, [0, 1, 2], "ref:figures"))

    @unittest.skipUnless(DATA and os.environ.get("FF8_PSX_DISC"), "needs FFRK_DATA and FF8_PSX_DISC")
    def test_the_whole_module_of_viii_with_the_tables_of_the_disc(self):
        builder, out, said = module_builder("ff8"), self.folder / "modules" / "ff8", []
        builder.build(data.FfrkGame(data.open_files(DATA)), builder.recipe(), out, said.append, disc=os.environ["FF8_PSX_DISC"])
        self.assertIn("39 tables, 1696 rows. Nothing wrong found", "\n".join(said))
        self.assertEqual(sorted(p.name for p in (out / "icons").iterdir()), ["ground.png", "hand.png", "window.png"])
        self.assertEqual(sorted(p.name for p in (out / "sounds").iterdir()), ["back.wav", "cursor.wav", "junctioned.wav", "refused.wav", "used.wav"])
        who = json.loads((out / "tables" / "characters.json").read_text(encoding="utf-8"))
        self.assertEqual([row["figure"] for row in who["rows"]], list(range(11)))
        self.assertEqual(sorted(p.stem for p in (out / "maps").glob("*.map")), ["domt1_1", "domt2_1", "doopen_1", "dotown_3"])

    def test_the_module_of_viii_is_built_the_same_way(self):
        builder = module_builder("ff8")
        book = json.loads(json.dumps(builder.recipe()))
        planned = builder.plan(book)                                                              # needs no file
        self.assertTrue("maps/doopen_1.map" in planned and "starting_gfs" in planned, planned)
        for m in book["maps"]:                                                                    # walls of one size, a start on a free square
            self.assertEqual(len({len(line) for line in m["walls"]}), 1, m["name"])
            self.assertEqual(m["walls"][m["start"]["y"]][m["start"]["x"]], ".", m["name"])
        content, _squares, drawn = maps()
        game = data.FfrkGame(data.open_files(self.write("maps", content)))
        series = next(name for name, numbers in tiles.maps_of(game).items() if 104001 in numbers)
        sheets = len(next(t for t in tiles.build(game, series)[0] if any(q.number == 104001 for q in t.maps)).sheets)
        book["maps"] = [{"name": "room", "place": "a made-up room", "from": {"dump": "Record Keeper", "map": 104001}, "label": "LOW",
                         "sheets": [f"room-{n + 1}" for n in range(sheets)], "start": {"x": 0, "y": 0, "facing": "down"},
                         "walls": ["." * len(drawn[104001][0])] * len(drawn[104001])}]
        from ffd.titles import ffsentinel
        made_up = ffsentinel.tool("ff8_module_tables").made_up(1)
        book["figures"] = [{"name": "walker", "from": {"dump": "Record Keeper", "hero": 107001}}]
        book["characters"] = [{"name": made_up["characters"]["rows"][0]["name"], "figure": "walker"}]
        book["module"]["start"] = {"party": [0], "map": "room"}
        out, said = self.folder / "modules" / "ff8", []
        self.assertEqual(builder.build(game, book, out, said.append, tables=made_up), [])
        self.assertIn("Nothing wrong found", "\n".join(said))
        for name in ("module.json", "ffseraph-game.txt", "tables.ffmd", "maps/room.map", "figures/walker.png", "icons/ground.png", "sounds/cursor.wav"):
            self.assertTrue((out / name).is_file(), name)
        self.assertIn("slot.abilities=ff8-junction", (out / "ffseraph-game.txt").read_text(encoding="utf-8"))

    @unittest.skipUnless(DATA and os.environ.get("FF9_PSX_DISC"), "needs FFRK_DATA and FF9_PSX_DISC")
    def test_the_whole_module_of_ix_with_the_tables_of_the_disc(self):
        builder, out, said = module_builder("ff9"), self.folder / "modules" / "ff9", []
        builder.build(data.FfrkGame(data.open_files(DATA)), builder.recipe(), out, said.append, disc=os.environ["FF9_PSX_DISC"])
        self.assertIn("43 tables, 6657 rows. Nothing wrong found", "\n".join(said))
        self.assertEqual(sorted(p.name for p in (out / "icons").iterdir()), ["hand.png", "window-1.png", "window-fill-1.png", "window-fill.png", "window.png"])    # two looks: the grey windows and the blue
        self.assertEqual(sorted(p.name for p in (out / "sounds").iterdir()), ["back.wav", "cursor.wav", "refused.wav", "used.wav", "worn.wav"])

    def chest_of(self, builder, chest):
        """A closed and an opened chest on the second and the third square of a sheet, dot for dot."""
        import types
        shades = {chest["from"]["closed"]: 90, chest["from"]["opened"]: 200}
        def part(address, name):
            self.assertTrue(address.startswith("lang/ab/original_scenario/"), address)
            return Picture(32, 32, pixels=np.full((32, 32, 4), (shades[name], 0, 0, 255), np.uint8))
        sheet = module_builder("ff7").chest_sheet(types.SimpleNamespace(store=types.SimpleNamespace(part=part)), chest).convert("RGBA")
        self.assertEqual((sheet.size, sheet.getpixel((31, 0))[3], sheet.getpixel((32, 0)), sheet.getpixel((95, 31)), sheet.getpixel((96, 0))[3]), ((512, 512), 0, (90, 0, 0, 255), (200, 0, 0, 255), 0))

    def test_a_chest_in_files_of_its_own_and_what_is_no_chest(self):
        """A chest of 16 x 16 dots fills the square, every dot four times; a ball of light stands on the square behind the two."""
        import types
        chest = module_builder().recipe()["chest_pictures"]
        shades = {f"lang/ab/{chest['from']['object']}/{chest['from'][state]}": shade for state, shade in (("closed", 90), ("opened", 200))}
        dots = lambda shade: np.dstack([np.indices((16, 16)).sum(axis=0).astype(np.uint8) % 2 * shade] + [np.zeros((16, 16), np.uint8)] * 2 + [np.full((16, 16), 255, np.uint8)])
        store = types.SimpleNamespace(picture=lambda address: Picture(16, 16, pixels=dots(shades[address])))
        sheet = module_builder().chest_sheet(types.SimpleNamespace(store=store), chest).convert("RGBA")
        at = lambda x, y: sheet.getpixel((x, y))
        self.assertEqual([at(32, 0), at(34, 0), at(35, 1), at(36, 0), at(66, 0)], [(0, 0, 0, 255), (90, 0, 0, 255), (90, 0, 0, 255), (0, 0, 0, 255), (200, 0, 0, 255)])
        self.assertEqual((at(96, 0)[3], at(96 + 16, 20)[3], at(128, 20)[3]), (0, 255, 0))
        with self.assertRaises(ValueError):
            module_builder().chest_sheet(types.SimpleNamespace(store=store), {**chest, "more": [{"name": "x", "drawn": "cube"}]})

    def test_the_module_of_ix_is_built_the_same_way(self):
        builder = module_builder("ff9")
        book = json.loads(json.dumps(builder.recipe()))
        planned = builder.plan(book)                                                              # the recipe itself needs no file
        self.assertTrue("maps/evil-forest-spring.map" in planned and "ability_points" in planned and "figure 109020 of the dump's theatre" in planned, planned)
        for m in book["maps"]:                                                                    # walls of one size, a start on a free square
            self.assertEqual(len({len(line) for line in m["walls"]}), 1, m["name"])
            self.assertEqual(m["walls"][m["start"]["y"]][m["start"]["x"]], ".", m["name"])
        from ffd.titles import ffsentinel
        ways = ffsentinel.tool("module_ways").of_recipe(book, {"game": "x", "edition": "y"})       # every way arrives on a free square
        self.assertEqual((len(ways["maps"]["rows"]), len(ways["exits"]["rows"])), (13, 26))
        self.assertTrue(all(row["song"] in [s["number"] for s in book["songs"]] for row in ways["maps"]["rows"][:11]))      # what plays there is one of the songs that are written
        there = ffsentinel.tool("module_people").of_recipe(book, {"game": "x"}, lambda p: [("", "made up")], lambda c: {"mark": c["field"] * 32 + c["entry"], "number": 1})
        self.assertEqual((len(there["people"]["rows"]), len(there["chests"]["rows"]), len({c["mark"] for c in there["chests"]["rows"]})), (5, 10, 10))
        self.assertEqual({(len(book["maps"][c["map"]]["sheets"]) * 256 + 1, 1) for c in there["chests"]["rows"]}, {(c["closed"], c["opened"] - c["closed"]) for c in there["chests"]["rows"]})
        self.chest_of(builder, book["chest_pictures"])
        fights = ffsentinel.tool("module_fights").of_recipe(book, {"game": "x"}, lambda lines: [("", "made up")], ffsentinel.tool("module_people").Talk())    # the battles that wait
        self.assertEqual([(f["battle"], f["needs"], f["asked"]) for f in fights["rows"]], [(302, -1, 0), (301, 302, 0), (303, -1, 0), (21, -1, 0), (6, -1, 1)])
        self.assertEqual({m.get("won_song") for m in book["maps"]}, {5})
        self.assertTrue(all(p["from"].get("figure") in {None, *(f["name"] for f in book["figures"])} for p in book["monsters"]["pictures"]))
        for name in ("people", "chests", "chest_pictures", "songs", "fights", "monsters", "backdrops"):     # those of the real places; the made-up room has none
            book.pop(name)
        content, _squares, drawn = maps()
        game = data.FfrkGame(data.open_files(self.write("maps", content)))
        series = next(name for name, numbers in tiles.maps_of(game).items() if 104001 in numbers)
        sheets = len(next(t for t in tiles.build(game, series)[0] if any(q.number == 104001 for q in t.maps)).sheets)
        book["maps"] = [{"name": "room", "place": "a made-up room", "from": {"dump": "Record Keeper", "map": 104001}, "label": "LOW",
                         "sheets": [f"room-{n + 1}" for n in range(sheets)], "start": {"x": 0, "y": 0, "facing": "down"},
                         "walls": ["." * len(drawn[104001][0])] * len(drawn[104001])}]
        made_up = lambda: ffsentinel.tool("ff9_module_tables").made_up(1)
        names = [row["name"] for row in made_up()["characters"]["rows"]]
        book["figures"] = [{"name": "walker", "from": {"dump": "Record Keeper", "hero": 107001}}, {"name": "player", "from": {"dump": "Record Keeper", "figure": 107001}}]
        book["characters"] = [{"name": names[0], "figure": "walker"}, {"name": names[1], "figure": "player"}]
        book["module"]["start"] = {"party": [0, 1], "map": "room"}
        out, said = self.folder / "modules" / "ff9", []
        self.assertEqual(builder.build(game, book, out, said.append, tables=made_up()), ["player: only the theatre shows this figure: it has no poses for a battle"])
        self.assertIn("Nothing wrong found", "\n".join(said))
        for name in ("module.json", "ffseraph-game.txt", "tables.ffmd", "maps/room.map", "figures/walker.png", "figures/player.png", "icons/fill-2.png", "sounds/cursor.wav"):
            self.assertTrue((out / name).is_file(), name)
        self.assertIn("slot.abilities=ff9-abilities", (out / "ffseraph-game.txt").read_text(encoding="utf-8"))
        book["figures"][1]["from"]["figure"] = 999999
        with self.assertRaises(LookupError):                                                      # nobody of that number walks in the dump
            builder.build(game, book, self.folder / "again" / "ff9", said.append, tables=made_up())

    def test_a_module_is_built_from_a_recipe(self):
        builder = module_builder()
        planned = builder.plan(builder.recipe())                                                  # the recipe itself needs no file
        self.assertTrue("maps/nrthmk.map" in planned and "materia_effects" in planned, planned)
        self.assertTrue("monsters/guard-scorpion.png" in planned and "backdrops/reactor.png" in planned, planned)
        content, _squares, drawn = maps()
        enemies = "lang/ab/character/enemy/"
        more, base = SHAPES(enemies + "107099/", {"idle": 1})                                         # somebody to meet, and where
        content.update({**more, enemies + "107099.sajson": base, "lang/ab/bg/10001/10001.json": content["lang/ab/original_scenario/battle_list/map/104001/map.json"]})
        game = data.FfrkGame(data.open_files(self.write("maps", content)))
        series = next(name for name, numbers in tiles.maps_of(game).items() if 104001 in numbers)
        sheets = len(next(t for t in tiles.build(game, series)[0] if any(q.number == 104001 for q in t.maps)).sheets)
        book = json.loads(json.dumps(builder.recipe()))
        book["maps"] = [{"name": "room", "place": "a made-up room", "from": {"dump": "Record Keeper", "map": 104001}, "label": "LOW",
                         "sheets": [f"room-{n + 1}" for n in range(sheets)], "start": {"x": 0, "y": 0, "facing": "down"},
                         "walls": ["." * len(drawn[104001][0])] * len(drawn[104001]), "front": ["3" * len(drawn[104001][0])] * len(drawn[104001])}]
        for name in ("ways", "people", "chests", "chest_pictures", "fights", "songs"):            # those of the real places; the made-up room has none
            del book[name]
        from ffd.titles import ffsentinel
        made_up = ffsentinel.tool("ff7_module_tables").made_up(ffsentinel.load_json("schemas/ff7_psx.json"), 1)     # the game's tables, with numbers of no game
        book["figures"] = [{"name": "walker", "from": {"dump": "Record Keeper", "hero": 107001}}]
        book["characters"] = [{"name": made_up["characters"]["rows"][0]["name"], "figure": "walker"}]
        book["module"]["start"] = {"party": [0], "map": "room"}
        met, other = (made_up["monsters"]["rows"][n]["name"].strip() for n in (1, 2))
        book["monsters"]["pictures"] = [{"name": "met", "from": {"dump": "Record Keeper", "monster": 107099}, "of": [met], "label": "LOW"}, {"name": "turned", "from": {"figure": "walker"}, "of": [other], "label": "LOW"}]
        book["backdrops"]["pictures"] = [{"name": "floor", "from": {"dump": "Record Keeper", "ground": 10001}, "grounds": [0, 3], "label": "LOW", "why": "made up"}]
        out = self.folder / "modules" / "ff7"
        said = []
        with self.assertRaises(ValueError):                                                       # the rules read the game's tables
            builder.build(game, book, out, said.append)
        self.assertEqual(builder.build(game, book, out, said.append, tables=made_up), [])
        self.assertIn("Nothing wrong found", "\n".join(said))
        for name in ("module.json", "ffseraph-game.txt", "tables.ffmd", "maps/room.json", "maps/room.map", "tilesets/room-1.png", "figures/walker.png", "monsters/met.png", "backdrops/floor.png"):
            self.assertTrue((out / name).is_file(), name)
        self.assertEqual(json.loads((out / "maps" / "room.json").read_text(encoding="utf-8"))["front"], book["maps"][0]["front"])    # who stands before what is painted over them
        self.assertIn("start.map=room", (out / "ffseraph-game.txt").read_text(encoding="utf-8"))
        rows = {name: json.loads((out / "tables" / f"{name}.json").read_text(encoding="utf-8"))["rows"] for name in ("monster_pictures", "backdrops")}
        self.assertEqual(rows["backdrops"], [{"ground": 0, "picture": "floor"}, {"ground": 3, "picture": "floor"}])
        self.assertEqual({(made_up["monsters"]["rows"][r["monster"]]["name"].strip(), r["picture"]) for r in rows["monster_pictures"]}, {(met, "met"), (other, "turned")})
        met = Image.open(out / "monsters" / "met.png")                                             # every dot twice, as the figures are
        self.assertEqual(met.tobytes(), met.resize((met.width // 2, met.height // 2), Image.NEAREST).resize(met.size, Image.NEAREST).tobytes())
        self.assertEqual((Image.open(out / "backdrops" / "floor.png").size, Image.open(out / "backdrops" / "floor.png").mode), ((320, 480), "RGB"))
        figure = Image.open(out / "figures" / "walker.png").convert("RGBA")
        self.assertEqual(figure.size, (256, 512))                                                 # laid out as Dimensions lays out a member's own sheet
        cell = lambda column, row: figure.crop((1 + column * 50, 1 + row * 50, 49 + column * 50, 49 + row * 50))
        stands = cell(0, 2); turned = Image.open(out / "monsters" / "turned.png")                 # one of the party on the other side: as it stands, looking the other way
        self.assertEqual(turned.transpose(Image.FLIP_LEFT_RIGHT).tobytes(), stands.crop(stands.getbbox()).tobytes())
        for row in range(3):
            self.assertEqual(len({cell(column, row).tobytes() for column in range(3)}), 3, row)     # down, up, left: no pose twice in a walk
        ours, _notes = port.sheet(game, 107001, "field")                                            # and the poses are the port's, every dot twice
        for (column, row), (to_column, to_row) in (((0, 0), (0, 0)), ((1, 1), (1, 1)), ((2, 2), (2, 2)), ((3, 1), (4, 1)), ((0, 3), (0, 3)), ((4, 3), (4, 3)), ((0, 5), (0, 5)), ((2, 5), (1, 5))):
            wanted = ours.crop((column * 24, row * 24, column * 24 + 24, row * 24 + 24)).resize((48, 48), Image.NEAREST)
            self.assertEqual(cell(to_column, to_row).tobytes(), wanted.tobytes(), (column, row))
        with self.assertRaises(FileExistsError):
            builder.build(game, book, out, said.append, tables=made_up)
        with self.assertRaises(ValueError):
            builder.build(game, book, self.folder / "modules" / "other", said.append, tables=made_up)


class PortTests(Kept):
    def test_battle_sheet(self):
        game = self.game()
        sheet, notes = port.sheet(game, 107001, "battle")
        self.assertEqual((sheet.size, notes), ((8 * 24, 2 * 24), []))
        for (column, row), wanted in port.BATTLE.items():
            self.assertEqual(sheet.getpixel((column * 24 + 12, row * 24 + 20)), colour(*wanted[0]), wanted)
        self.assertEqual(sheet.getchannel("A").crop((0, 0, 24, 24)).getbbox(), (4, 0, 20, 24))            # in the middle, on the ground

    def test_poses_land_where_the_android_game_reads_them(self):
        game = self.game()
        for kind, (cells, _columns, _rows, name) in port.SHEETS.items():
            sheet, _notes = port.sheet(game, 107001, kind)
            spec = port.adapt(load_mapping_spec(str(MAPPINGS / name)), kind)
            used = {int(k): v for k, v in spec["frame_map"].items() if (v.get("mobile_col"), v.get("mobile_row")) in cells}
            places = {i: {"x": n % 8 * 52, "y": n // 8 * 52, "w": 48, "h": 48} for n, i in enumerate(sorted(used))}
            frames = [places.get(i, {"x": 0, "y": 0, "w": 0, "h": 0}) for i in range(max(used) + 1)]
            spec["android_target"]["output_size"], spec["extra_frames"] = [420, 420], []
            out = convert_mobile_sheet_to_android(sheet, {"frames": frames}, spec)
            first = port.poses(game, port.figures_of(game, 107001, kind), kind)
            for i, entry in used.items():
                wanted = first[entry["mobile_col"], entry["mobile_row"]][0]
                x = places[i]["x"] + 24 + entry.get("x_offset", 0)
                self.assertEqual(out.getpixel((x, places[i]["y"] + 40)), colour(*wanted), (kind, i, wanted))

    def test_the_walk_to_the_side_shows_no_pose_twice(self):
        # as the game draws it: the walk is the standing pose and one stride in turn
        as_drawn = {("walk", 0): ("idle", 0), ("stop", 0): ("idle", 0)}
        cells = lambda sheet: [sheet.getpixel((column * 24 + 12, 2 * 24 + 20)) for column in range(3)]
        content = files()
        pictures, whole = figure(FIGURE, ALL_ROUND, as_drawn)
        content.update(pictures)
        content[FIGURE + "107001.sajson"] = whole
        game = data.FfrkGame(data.open_files(self.write("drawn", content)))
        self.assertEqual(port.side_steps(game, port.figures_of(game, 107001, "field")), [("walk", 1), ("attack", 0)])
        sheet, notes = port.sheet(game, 107001, "field")
        self.assertEqual(cells(sheet), [colour("idle", 0), colour("walk", 1), colour("attack", 0)])     # standing, the stride, the same stride with the arm back
        self.assertFalse([n for n in notes if "stride" in n])
        # a figure whose walk has two strides of its own keeps them
        game = self.game()
        self.assertEqual(port.side_steps(game, port.figures_of(game, 107001, "field")), [("walk", 0), ("walk", 1)])
        self.assertEqual(cells(port.sheet(game, 107001, "field")[0]), [colour("stop", 0), colour("walk", 0), colour("walk", 1)])
        # one stride and nothing else to take: both cells show it, and the notes say so
        bare = {move: count for move, count in ALL_ROUND.items() if move != "attack"}
        content = {"js/battle.js": b""}
        for folder, name, moves in ((HERO, "base.sajson", {m: c for m, c in MOVES.items() if m != "attack"}), (FIGURE, "107001.sajson", bare)):
            pictures, moved = figure(folder, moves, as_drawn)
            content.update(pictures)
            content[folder + name] = moved
        game = data.FfrkGame(data.open_files(self.write("bare", content)))
        sheet, notes = port.sheet(game, 107001, "field")
        self.assertEqual(cells(sheet), [colour("idle", 0), colour("walk", 1), colour("walk", 1)])
        self.assertTrue([n for n in notes if "only one stride" in n], notes)

    def test_only_who_turns_round_walks_everywhere(self):
        content = files()
        content[FIGURE + "107001.sajson"] = content[HERO + "base.sajson"].replace(HERO.encode(), HERO.encode())
        game = data.FfrkGame(data.open_files(self.write("flat", content)))
        self.assertFalse(port.turns(game, port.sources(game)[107001]))
        with self.assertRaises(LookupError):
            port.sheet(game, 107001, "field")

    def test_too_large_a_figure_says_what_is_lost(self):
        content = files()
        sheet = json.loads(content[HERO + "img.json"])
        content[HERO + "img.json"] = json.dumps({"frames": {k: {**v, "spriteSourceSize": {**v["spriteSourceSize"], "y": 10 if k == "dead_0.png" else 9}} for k, v in sheet["frames"].items()}}).encode()
        action = json.loads(content[HERO + "base.sajson"])
        action["action"]["idle"]["frame"][0]["layer"].append({"image": f"./{HERO}img.png", "uv": "walk_0.png", "offset": [0, -2]})
        content[HERO + "base.sajson"] = json.dumps(action).encode()
        _sheet, notes = port.sheet(data.FfrkGame(data.open_files(self.write("large", content))), 107001, "battle")
        self.assertEqual(len(notes), 1)
        self.assertIn("up to 2 dots cut at the edge: idle 0", notes[0])

    def test_items_keep_no_picture(self):
        game = self.game()
        source = port.item_source(game, 107001, "battle")
        self.assertEqual({k: v for k, v in source.items() if k != "path"}, {"slot": "Record Keeper", "pack": "figure", "entry": 107001, "palette": 0, "sheet": "battle"})
        port.remember(game)
        image, spec, kind, _notes = port.convert(source, {})
        self.assertEqual((image.size, spec, kind), ((192, 48), "character_battle.json", "battle"))


class SheetTests(Kept):
    ENEMIES = "lang/ab/character/enemy/"

    def with_enemies(self):
        content = files()
        for number in (101006, 101008, 105001):
            pictures, moves = figure(f"{self.ENEMIES}{number}/", {"idle": 1} if number != 105001 else {"walk": 1})
            content.update(pictures)
            content[f"{self.ENEMIES}{number}.sajson"] = moves
        return data.FfrkGame(data.open_files(self.write("enemies", content)))

    def test_people_of_a_game(self):
        self.assertEqual(sheets.people(["Cloud", "Cloud Cloudy Wolf", "Cid"]), {"Cloud": "Cloud", "Cloud Cloudy Wolf": "Cloud", "Cid": "Cid"})
        self.assertEqual(sheets.people(["Cecil Dark Knight", "Cecil Paladin", "Cecil Paladin Cosmic"]), dict.fromkeys(["Cecil Dark Knight", "Cecil Paladin", "Cecil Paladin Cosmic"], "Cecil"))
        self.assertEqual(sheets.people(["Dark Knight", "Dark Mage"]), {"Dark Knight": "Dark Knight", "Dark Mage": "Dark Mage"})

    def test_folder_names(self):
        self.assertEqual([sheets.game_folder(x) for x in ("FF VII", "World of FF", "Record Keeper", "other series", "")], ["Final Fantasy VII", "World of Final Fantasy", "Record Keeper", "Other", "Other"])
        self.assertEqual([sheets.beast("Garland I", "FF I"), sheets.beast("Ifrit VI / Shiva VI", "FF VI"), sheets.beast("Red XIII", "FF VII")], ["Garland", "Ifrit / Shiva", "Red XIII"])
        self.assertEqual(sheets.clean('A / B: "C"?. '), "A, B C")

    def test_what_there_is(self):
        found = {(s.folder, s.stem) for s in sheets.sheets(self.with_enemies())}
        self.assertEqual(found, {("Characters/Final Fantasy VII/Cloud", "Cloud 107001 battle"), ("Characters/Final Fantasy VII/Cloud", "Cloud 107001 field"), ("Monsters/Final Fantasy I/Unnamed 101006", "Unnamed 101006"),
                                 ("Monsters/Final Fantasy I/Unnamed 101008", "Unnamed 101008"), ("Monsters/Final Fantasy V/Unnamed 105001", "Unnamed 105001")})

    def test_monsters_are_written_twice_as_large_and_once(self):
        game, out = self.with_enemies(), self.folder / "out"
        beasts = [s for s in sheets.sheets(game) if s.kind == sheets.MONSTERS]
        self.assertEqual(sheets.write(game, None, out, beasts, True, lambda _line: None), 2)
        with Image.open(out / "Monsters/Final Fantasy I/Unnamed 101006/Unnamed 101006.png") as image:
            self.assertEqual((image.size, image.getbbox(), image.convert("RGBA").getpixel((0, 0))), ((32, 64), (0, 0, 32, 48), colour("idle", 0)))
        self.assertTrue((out / "Monsters/Final Fantasy I/Unnamed 101006/Unnamed 101006.dat").read_bytes().startswith(b"ICP"))
        self.assertFalse((out / "Monsters/Final Fantasy I/Unnamed 101008").exists())
        sheets.write(game, None, out, beasts[:1], False, lambda _line: None)                              # the list keeps the others
        rows = (out / "index.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(len(rows), 4)
        self.assertIn("the same picture as Unnamed 101006.png", "".join(rows))

    def test_characters_need_the_android_game(self):
        game = self.game()
        with self.assertRaises(LookupError):
            sheets.make(game, sheets.sheets(game)[0])

    def test_parts_of_a_boss_keep_their_dots(self):
        pixels = bytes(v for i in range(64) for v in (i, 0, 0, 255))
        canvas = sheets.Straight(20, 20)
        canvas.draw(Picture(8, 8, pixels), (1.02, .01, -.01, .99, 10.3, 9.8), 8, 8, .5, .5)
        self.assertEqual(canvas.image().crop((6, 6, 14, 14)).tobytes(), pixels)


class TileTests(Kept):
    """Two maps of one game from the same made-up squares, drawn 1.5 times as large by the app, 5 dots off the grid."""

    def setUp(self):
        super().setUp()
        content, self.squares, self.words = maps()
        self.maps = data.FfrkGame(data.open_files(self.write("maps", content)))

    def test_maps_come_apart_and_together_again(self):
        found, missing = tiles.build(self.maps, "Final Fantasy IV")
        self.assertEqual((len(found), missing), (1, {}))                                                  # both maps on one sheet
        self.assertEqual((found[0].used, len(found[0].sheets), [m.number for m in found[0].maps]), ((41,), 1, [104001, 104002]))
        self.assertFalse(found[0].sheets[0][0].any())                                                     # square 0 is empty
        for layout in found[0].maps:
            self.assertEqual((layout.width, layout.height, [over for _w, over in layout.layers]), (12, 9, [False, True]))
            rebuilt = np.asarray(tiles.map_picture(found[0], layout))
            wanted = np.concatenate([np.concatenate([self.squares[w] for w in row], axis=1) for row in self.words[layout.number]])
            wanted[32:48, 16:32] = self.squares[7][::-1]
            self.assertTrue((rebuilt == wanted).all())

    def test_files(self):
        found, missing = tiles.build(self.maps, "Final Fantasy IV")
        out = self.folder / "out"
        self.assertEqual(tiles.write(found, {"Final Fantasy IV": missing}, out, True, 80, lambda _line: None), 1)
        place = out / "Final Fantasy IV"
        with Image.open(place / "mc80_0.png") as image:
            self.assertEqual((image.mode, image.size), ("P", (512, 512)))
            dots = np.asarray(image.convert("RGBA"))
            self.assertTrue((dots[::2, ::2] == dots[1::2, 1::2]).all())                                   # every dot is 2 x 2
            self.assertFalse(dots[:32, :32, 3].any())
        self.assertTrue((place / "mc80_0.dat").read_bytes().startswith(b"ICP"))
        layout = json.loads((place / "maps/104002.json").read_text(encoding="utf-8"))
        self.assertEqual((layout["sheets"], [layer["overhead"] for layer in layout["layers"]], sum(w > 0 for w in layout["layers"][1]["words"])), (["mc80_0.png"], [False, True], 1))
        self.assertIn('source="../mc80_0.png"', (place / "maps/104002.tmx").read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            tiles.write(found, {}, out, first=128)

    def test_things_stay_whole_on_the_sheet(self):
        ground = np.zeros((20, 30), np.int32)                                                             # a floor of square 0 ...
        ground[5:8, 9:13] = [[1, 2, 3, 4], [5, 0, 6, 7], [8, 9, 10, 11]]                                  # ... with a house, and the floor seen through a gap in it
        ground[14, 3] = 12
        (sheet,), words = arrange.arrange(13, [(ground, False)], np.zeros((13, 16, 16, 4), np.uint8), 1)
        self.assertEqual((int(sheet[0, 0]), len(set(words.tolist()))), (-1, 13))
        y, x = divmod(int(words[1]), 16)
        self.assertTrue((sheet[y:y + 3, x:x + 4] == ground[5:8, 9:13]).all())                             # the gap is filled with the floor once more
        self.assertEqual([int(sheet[divmod(int(w), 16)]) for w in words], list(range(13)))

    def test_a_full_sheet_still_holds_everything(self):
        chance = np.random.default_rng(3)
        for count, sheets_ in ((255, 1), (510, 2), (700, 3)):
            ground = chance.permutation(np.resize(np.arange(count), 1200)).reshape(30, 40)
            lies, words = arrange.arrange(count, [(ground, False)], np.zeros((count, 16, 16, 4), np.uint8), sheets_)
            self.assertEqual(len(set(words.tolist())), count)
            self.assertTrue(all(lies[w >> 8][divmod(w & 255, 16)] == n and w & 255 for n, w in enumerate(words.tolist())))

    def test_shaded_squares_count_as_equal(self):
        chance = np.random.default_rng(5)
        floor = np.full((16, 16, 4), (90, 80, 70, 255), np.uint8)
        noise = [floor.copy() for _ in range(20)]
        for square in noise:
            square[..., :3] += (np.indices((16, 16)).sum(axis=0) % 2 * 6 + chance.integers(0, 2, (16, 16)))[..., None].astype(np.uint8)
        stone = floor.copy()
        stone[4:9, 4:9, :3] = 160
        stands = tiles._merged(np.stack([*noise, stone]), np.ones(21), tiles.UNSEEN)
        self.assertEqual((len(set(stands[:20].tolist())), len(set(stands.tolist()))), (1, 2))

    def test_colours_are_brought_down(self):
        sheet = np.zeros((256, 16, 16, 4), np.uint8)
        sheet[1:9] = np.random.default_rng(1).integers(0, 256, (8, 16, 16, 4))
        sheet[9] = 200
        less, before, change = tiles.reduced(sheet)
        self.assertGreater(before, 256)
        self.assertLessEqual(len(np.unique(less.reshape(-1, 4), axis=0)), 256)
        self.assertTrue(0 < change < 20 and not less[0].any() and len(np.unique(less[9].reshape(-1, 4), axis=0)) == 1)


class DrawingTests(Kept):
    def test_fast_canvas_equals_the_readers(self):
        pixels = bytes(v for i in range(16 * 16) for v in (i, 255 - i, i * 7 % 256, 255 if i % 5 else 90))
        fast, slow = Canvas(64, 48), M.Canvas(64, 48)
        for canvas, picture in ((fast, Picture(16, 16, pixels)), (slow, M.Picture(16, 16, pixels))):
            canvas.draw(picture, (1, 0, 0, 1, 20, 20), 16, 16, .5, .5)
            canvas.draw(picture, (2, 0, 0, 1.5, 40, 30), 16, 16, .5, .5, alpha=.5, colour=(1, .5, 1))
            canvas.draw(picture, (1, 0, 0, 1, 50, 12), 16, 16, .5, .5, add=True)
        a, b = fast.picture().data, bytes(slow.picture().data)
        self.assertEqual(len(a), len(b))
        self.assertLessEqual(max(abs(x - y) for x, y in zip(a, b)), 1)

    def test_playback_and_animated_png(self):
        game = self.game()
        show = game.shows("Heroes")[107001][0]
        play = Playback(game, show, "walk")
        self.assertEqual((play.count, play.fps, play.loop), (6, 30, True))                                # two pictures of 3 steps each
        middle = lambda i: play.render(i, None).getpixel((play.size[0] // 2, play.size[1] // 2))
        self.assertEqual([middle(i) for i in range(6)], [colour("walk", 0)] * 3 + [colour("walk", 1)] * 3)
        target = self.folder / "walk.png"
        play.save(str(target), 2)
        with Image.open(target) as image:
            self.assertTrue(image.is_animated)
            self.assertEqual((image.n_frames, image.size), (2, (32, 48)))                              # without the border; the same picture again only lasts longer


class BattleTests(unittest.TestCase):
    def test_damage(self):
        base = reckon(Attack()).normal
        self.assertAlmostEqual(base[0], 600 ** 1.8 / 5000 ** .5 * 2, delta=6)
        self.assertAlmostEqual(base[1] / base[0], 1.03, places=2)
        ratio = lambda **k: round(reckon(Attack(**k)).normal[0] / base[0], 2)
        self.assertEqual([ratio(element=150), ratio(breaks=(-50,)), ratio(equip=20, attach=50), ratio(rows="back to back"), ratio(rows="back to back", ranged=True), ratio(defending=True)],
                         [1.5, 1.41, 1.7, .3, 1.0, .5])
        self.assertLess(reckon(Attack(element=-100)).normal[1], 0)
        self.assertEqual(reckon(Attack(factor=30000)).normal, (9999, 9999))
        self.assertEqual(reckon(Attack(factor=30000, levels=1)).normal, (19999, 19999))

    def test_percents(self):
        self.assertEqual(percents("30, 50% -40"), (30, 50, -40))
        with self.assertRaises(ValueError):
            percents("a")


class WindowTests(Kept):
    def test_pages(self):
        import tkinter as tk
        from ffd.gui_core import registry
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.withdraw()
        store = FFData()
        store.set_archive("obb", str(self.write("short", maps()[0])))
        root.data = store
        made = {}
        for key in ("animation", "battle", "ports"):
            for page in registry.BY_KEY[key].pages_for("ffrk"):
                view = made[page.target.rsplit(":", 1)[1]] = page.cls(root, root)
                view.on_data_change()
        player, calculator, heroes = made["PlayerTab"], made["CalculatorTab"], made["FigurePortTab"]
        player.goto("Heroes", 107001)
        root.update()
        self.assertIn("Cloud: ", player.note.cget("text"))
        player._open(player.show, "walk")
        self.assertTrue(player.playing)
        player.toggle()
        self.assertFalse(player.playing or player.moving)
        self.assertIn("2,837 to 2,922", calculator.big.cget("text"))
        calculator.vars["stat"].set("x")
        self.assertIn("not a number", calculator.small.cget("text"))
        heroes.heroes.selection_set("107001")
        heroes._show()
        self.assertEqual(heroes.image.size, (512, 512) if heroes.targets else (2 * 8 * 24, 2 * 2 * 24))     # with Dimensions' own files at hand: fitted into its sheet
        page, out = made["TilesTab"], self.folder / "written"
        page.write()
        self.assertIn("Choose a folder", page.note.cget("text"))
        page.folder.set(str(out))
        page.number.set(True)
        page.write()
        until = time.monotonic() + 60
        while (page._thread is not None or "Finished" not in page.note.cget("text")) and time.monotonic() < until:
            root.update()
            time.sleep(.01)
        self.assertIn("Finished: 1 sheet ", page.note.cget("text"))
        self.assertTrue((out / "Final Fantasy IV/mc80_0.png").is_file())
        page.tree.selection_set(next(n for n, (_t, layout) in page._sets.items() if layout is not None))
        page._show()
        self.assertEqual([p.width() for p in page._photos], [512, 12 * 16])
        for view in made.values():
            view.destroy()


@unittest.skipUnless(DATA, "set FFRK_DATA to the data folder of Final Fantasy Record Keeper, or to an archive of it")
class OwnersFilesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = data.FfrkGame(data.open_files(DATA), data.open_files(APP) if APP else None)

    def test_tables_fill_and_their_links_resolve(self):
        tables = self.game.tables
        for key in tables.specs:
            rows = tables.rows(key)
            self.assertTrue(rows, key)
            for row in rows:
                for label, table, i in row.links:
                    if table in tables.specs:
                        self.assertIsNotNone(tables.row(table, i), (key, row.id, label, table, i))
        self.assertEqual([len(tables.rows(k)) for k in ("statuses", "bundles", "actions", "scripts")], [3924, 258, 242, 284])

    def test_everything_that_moves_opens(self):
        self.assertEqual([len(self.game.shows(kind)) for kind in ("Heroes", "Bosses", "Abilities", "Theatre", "Dungeon maps")], [311, 541, 3032, 557, 348])
        for kind in data.KINDS:
            shows = [show for files in self.game.shows(kind).values() for show in files]
            for show in shows[::max(1, len(shows) // 12)]:
                play = Playback(self.game, show)
                self.assertEqual(play.render(play.count // 2).size, play.size, show)

    def test_every_hero_becomes_a_sheet(self):
        found = port.sources(self.game)
        for number, source in found.items():
            _sheet, notes = port.sheet(self.game, number, "battle")
            self.assertFalse([n for n in notes if "no pose" in n], number)
        self.assertEqual((len(found), sum(port.turns(self.game, s) for s in found.values())), (311, 143))

    def test_monsters_by_game(self):
        found = sheets.sheets(self.game)
        self.assertEqual({s.game for s in found if s.number in (190011, 190012, 190013)}, {"Final Fantasy Dimensions II"})
        self.assertEqual({s.who for s in found if s.kind == sheets.CHARACTERS and s.number in (107001, 107013, 190021)}, {"Cloud"})
        beasts = [s for s in found if s.kind == sheets.MONSTERS]
        self.assertGreater(len(beasts), 900)
        for sheet in beasts[::60]:
            made, _notes = sheets.make(self.game, sheet)
            for one in made:
                small = one.image.resize((one.image.width // 2, one.image.height // 2), Image.NEAREST)
                self.assertEqual(small.resize(one.image.size, Image.NEAREST).tobytes(), one.image.tobytes(), sheet.stem)

    def test_tilesets(self):
        found, missing = tiles.build(self.game, "Final Fantasy IV")
        self.assertEqual((len(found), sum(len(t.maps) for t in found), missing), (11, 32, {}))
        for tileset in found:
            self.assertTrue(all(n <= 255 for n in tileset.used) and all(not s[0].any() for s in tileset.sheets))
            for layout in tileset.maps:
                pictures, _notes = tiles.planes(self.game, layout.number)
                whole = tiles._flat([tiles._clear(p.pixels) for p in pictures])
                y, x = (np.flatnonzero(whole[..., 3].any(axis=a))[0] for a in (1, 0))
                rebuilt = np.asarray(tiles.map_picture(tileset, layout))
                v, u = (np.flatnonzero(rebuilt[..., 3].any(axis=a))[0] for a in (1, 0))
                high, wide = min(whole.shape[0] - y, rebuilt.shape[0] - v), min(whole.shape[1] - x, rebuilt.shape[1] - u)
                far = np.abs(whole[y:y + high, x:x + wide].astype(int) - rebuilt[v:v + high, u:u + wide])[whole[y:y + high, x:x + wide, 3] > 0].max()
                self.assertLessEqual(far, 1 if max(tileset.colours) <= 256 else 24, layout.number)

    def test_scripts_and_cues(self):
        from ffd.titles.ffrk.scripts import FfrkAiService, FfrkEventService
        self.assertEqual(len(list(FfrkAiService(self.game).scripts(0))), 284)
        self.assertTrue(FfrkEventService(self.game).lines(self.game.shows("Abilities")[10908][0]))

    @unittest.skipUnless(APP, "set FFRK_APP to the Japanese app")
    def test_songs(self):
        self.assertEqual((len(self.game.songs), len(self.game.samples)), (13, 60))
        self.assertEqual(self.game.songs[0]["make"]()[:4], b"OggS")


if __name__ == "__main__":
    unittest.main()
