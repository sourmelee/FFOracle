"""tools/ffd_module.py: Final Fantasy Dimensions as a game module of FFSeraph.

The rule of the walls is tested on a made-up map; the whole module needs the game's files (``Android/raw_obb`` beside the
repository, or ``$FFD_RAW_OBB``) and is skipped without them."""
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = os.environ.get("FFD_RAW_OBB") or str(ROOT.parent / "Android" / "raw_obb")
HAVE = all(os.path.isfile(os.path.join(RAW, name)) for name in ("boot_data.dat", "chara_set.dat", "capk.dat", "field_anm.dat", "mpkh0.dat", "mc19_0.dat", "fldchr13_0.dat"))


def builder():
    spec = importlib.util.spec_from_file_location("fforacle_ffd_module", ROOT / "tools" / "ffd_module.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class WallsTests(unittest.TestCase):
    def test_the_signs_of_a_made_up_map(self):
        from ffd.field import chips as C
        b = builder()
        # one layer of 4 x 2 squares; chips 1 to 4 of the first sheet: all sides, no side, three sides, blocked by its flags
        world = C.ChipWorld(4, 2, [C.Layer(tiles=True, plane=True, tile=[1, 2, 3, 4, 1, 1, 1, 0], flags_plane=bytes([0, 0, 0, 0, 1, 2, 3, 0]))])
        for chip, (sides, flags) in {0: (15, 0), 1: (15, 0), 2: (0, 0), 3: (0xE, 0), 4: (15, 1)}.items():
            world.records[0][chip][1], world.records[0][chip][2] = sides, flags
        walls, counted = b.walls_of(world, 0)
        # the plane's effects 1, 2 and 3 are the flags 1 (blocked), 2 (open) and 8 (lifts to layer 1, which the format cannot say yet)
        self.assertEqual(walls, [".0e#", "#+.."])
        self.assertEqual((counted["free"], counted["blocked"], counted["some sides open"], counted["open whatever the sides say"], counted["not said: lifts to layer 1"]), (3, 2, 2, 1, 1))

    def test_open_comes_before_blocked(self):
        from ffd.field import chips as C
        b = builder()
        world = C.ChipWorld(1, 1, [C.Layer(tiles=True, tile=[1])])
        world.records[0][1][1], world.records[0][1][2] = 0, 3                     # both flags: CheckMovePass asks for flag 2 first
        self.assertEqual(b.walls_of(world, 0)[0], ["+"])

    def test_names(self):
        b, taken = builder(), set()
        self.assertEqual([b.slug("Lux", 501, taken), b.slug("", 9, taken), b.slug("Mt. Liene: South Base", 2400, taken)], ["lux-501", "unnamed-9", "mt-liene-south-base-2400"])

    def test_the_plan_needs_no_file(self):
        said = builder().plan()
        for word in ("jobs: 83 columns, name, name_ja, help", "ffd-jobs", "party 5 in 3 parties", "ffd-parties", "begins on map 501 of group 0"):
            self.assertIn(word, said)


def vectors():
    spec = importlib.util.spec_from_file_location("fforacle_ffd_module_vectors", ROOT / "tools" / "ffd_module_vectors.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class VectorsTests(unittest.TestCase):
    def test_the_programs_answers_as_lines(self):
        counted = {}
        for said in vectors().from_program():
            self.assertRegex(said, r"^program [a-z]+( -?\d+)* =( -?\d+)+$")
            counted[said.split()[1]] = counted.get(said.split()[1], 0) + 1
        self.assertEqual(counted, {"gains": 180, "may": 60, "worth": 120, "slots": 60, "innate": 30, "selects": 60, "mastered": 27, "level": 72, "adds": 16})

    def test_the_answers_about_cells_as_lines(self):
        counted = {}
        for said in vectors().cells_of_program():
            self.assertRegex(said, r"^program [a-z]+( -?\d+)* =( -?\d+)*$")
            counted[said.split()[1]] = counted.get(said.split()[1], 0) + 1
        self.assertEqual(counted, {"sets": 10, "joins": 20, "releases": 18, "fits": 4, "above": 24, "lists": 38, "sorts": 12, "covers": 8})

    def test_the_answers_about_what_is_worn_as_lines(self):
        counted = {}
        for said in vectors().worn_of_program():
            self.assertRegex(said, r"^program [a-z]+( -?\d+)* =( -?\d+)*$")
            counted[said.split()[1]] = counted.get(said.split()[1], 0) + 1
        self.assertEqual(counted, {"maywear": 21, "open": 6, "holdsboth": 3, "wears": 30, "takesoff": 10, "strips": 10, "canstrip": 8, "arranges": 16, "strongest": 30, "shown": 6, "counts": 24})

    def test_the_answers_about_magic_and_things_as_lines(self):
        counted = {}
        for said in vectors().magic_of_program():
            self.assertRegex(said, r"^program [a-z]+( -?\d+)* =( -?\d+)*$")
            counted[said.split()[1]] = counted.get(said.split()[1], 0) + 1
        self.assertEqual(counted, {"commands": 14, "spells": 13, "opens": 2, "casts": 59, "uses": 20, "chooses": 14})

    def test_the_programs_parties_and_bags(self):
        counted = {}
        for said in vectors().parties_of_program():
            self.assertRegex(said, r"^program [a-z]+( -?\d+)* =( -?\d+)*$")
            counted[said.split()[1]] = counted.get(said.split()[1], 0) + 1
        self.assertEqual(counted, {"linesup": 56, "comes": 113, "leads": 132, "unites": 55})


@unittest.skipUnless(HAVE, "needs the Android game's files (Android/raw_obb or FFD_RAW_OBB)")
class ModuleTests(unittest.TestCase):
    def test_the_module_with_its_first_map(self):
        b, said = builder(), []
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "modules" / "ffd"
            counted = b.build(b.open_source(RAW), out, "start", said.append)
            self.assertRegex("\n".join(said), r"19 tables, \d+ rows\. Nothing wrong found")       # the table maps has a row for every map of the packs that are there
            self.assertEqual((counted["maps"], counted["tilesets"], counted["figures"], counted["squares"], counted["some sides open"]), (1, 2, 21, 294, 11))
            card = (out / "ffseraph-game.txt").read_text(encoding="utf-8")
            for line in ("ruleset=dimensions", "module=ffd", "party=5 3 3", "slot.abilities=ffd-jobs", "slot.resources=ffd-use", "slot.resources=ffd-parties", "start.party=0 3 1 2", "start.map=lux-501"):
                self.assertIn(line, card)
            parties = json.loads((out / "tables" / "parties.json").read_text(encoding="utf-8"))["rows"]        # as the first chapter's scripts leave them
            self.assertEqual([(p["name"], p["members"], p["back"]) for p in parties], [("Warriors of Light", [0, 3, 1, 2], [0, 1, 0, 1]), ("Warriors of Darkness", [4, 6, 5, 7], [0, 1, 1, 0]), ("", [], [])])
            room = json.loads((out / "maps" / "lux-501.json").read_text(encoding="utf-8"))
            self.assertEqual((room["size"], room["sheets"], [l["under"] for l in room["layers"]], room["start"]),
                             ([21, 14], ["sheet-19-0", "sheet-20-0"], [True, False], {"x": 6, "y": 10, "facing": "up"}))
            self.assertEqual(room["walls"][5], "#...0...#....0#.....#")              # a table: no side open
            who = json.loads((out / "tables" / "characters.json").read_text(encoding="utf-8"))
            self.assertEqual((len(who["rows"]), who["rows"][0]["job"], who["rows"][0]["figure"], who["columns"]["right_hand"]), (21, 1, 0, "ref:items"))
            self.assertEqual([who["rows"][0][k] for k in ("level", "hp", "mp", "strength", "speed", "vitality", "intellect", "mind", "side_mask", "job_system")], [3, 20, 5, 3, 3, 2, 0, 0, 1, 1])
            worn = json.loads((out / "tables" / "outfits.json").read_text(encoding="utf-8"))["rows"]
            named = json.loads((out / "tables" / "figures.json").read_text(encoding="utf-8"))["rows"]
            self.assertEqual((len(worn), len(named), worn[0]["character"], worn[0]["job"], named[worn[0]["figure"]]["name"]), (101, 122, 0, 2, "sol-warrior"))
            from PIL import Image
            sheet, job = (Image.open(out / "figures" / name).convert("RGBA") for name in ("sol.png", "sol-warrior.png"))
            self.assertEqual((sheet.size, job.size), ((256, 512), (256, 512)))                      # the game's own sheet as it is
            self.assertEqual(sheet.crop((0, 0, 256, 150)).tobytes(), job.crop((0, 0, 256, 150)).tobytes())     # in a job the walk stays the member's
            self.assertNotEqual(sheet.crop((1, 151, 49, 199)).tobytes(), job.crop((1, 151, 49, 199)).tobytes())  # the battle is the job's
            self.assertEqual(sheet.crop((1, 251, 49, 299)).tobytes(), job.crop((1, 251, 49, 299)).tobytes())     # but for who has fallen
            self.assertEqual((Image.open(out / "icons" / "hand.png").size, counted["the hand"]), ((23, 22), 1))
            items = json.loads((out / "tables" / "items.json").read_text(encoding="utf-8"))["rows"]
            self.assertEqual((items[0]["name"], items[1]["name"], items[1]["help"]), ("", "Knife", "ATK 7"))    # item 0 is nothing: no item
            self.assertFalse(any("\n" in r["help"] for r in items))
            left = [r["name"] for r in items if r["unused"]]                                                    # 23 rows the game never gives
            self.assertEqual((len(left), sum("reserved" in n for n in left), sum("Debug" in n for n in left)), (23, 17, 5))
            caps = {r["start_job_cap"] for r in json.loads((out / "tables" / "scenarios.json").read_text(encoding="utf-8"))["rows"]}
            self.assertEqual(caps, {3})                                              # how far a new game lets a job be mastered; the highest level there is is 20
            v = vectors()
            asked = v.from_module(v.Module(out), 5, 7)
            self.assertIn("ffd-jobs start 0 = 1 3 1", [" ".join(line.split()[:7]) for line in asked])
            with self.assertRaises(FileExistsError):                                # a module is built into a folder of its own
                b.build(b.open_source(RAW), out, "start", said.append)


if __name__ == "__main__":
    unittest.main()
