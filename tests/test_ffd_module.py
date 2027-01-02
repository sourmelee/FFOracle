"""tools/ffd_module.py and ffd_module_events.py: Final Fantasy Dimensions as a game module of FFSeraph.

The rule of the walls and what is read of a map's events are tested on made-up maps; the whole module needs the game's files (``Android/raw_obb`` beside the
repository, or ``$FFD_RAW_OBB``) and is skipped without them."""
import importlib.util
import json
import os
import struct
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


def head(number, x=0, y=0, wide=1, high=1, options=0, kind=1, boot=1, appear=b"", layer=0, image=0, **at):
    """An event's head of 63 bytes; ``at``: more bytes, as b36=1."""
    h = bytearray(struct.pack(">HBBBBBBB", number, x, y, wide, high, options, kind, boot).ljust(63, b"\0"))
    h[9:9 + len(appear)], h[0x2B:0x2D], h[0x2E] = appear, struct.pack(">H", image), layer
    for place, value in at.items():
        h[int(place[1:], 16)] = value
    return bytes(h)


def sets(**values):
    """Variables of bank 2: v0=5, v2=7 ..."""
    return bytes([0x6B, 2, len(values)]) + b"".join(struct.pack(">hi", int(k[1:]), v) for k, v in values.items())


def calls(number):
    return struct.pack(">BBBhh", 0x66, 1, 0, number, 0)


def unless(bank, flag, to, want=1):
    """Goes on when the flag is ``want``, else jumps to the line ``to``."""
    return bytes([0x3D, 0, 0, 1]) + struct.pack(">hhiBBhhihh", 0, bank, flag, 0, 2, 0, 0, want, 0, to)


def says(number):
    return struct.pack(">BhBhBB", 0, number, 0, 0, 0x72, 0)


END = b"\x57"


class Words:
    """What a made-up story asks of the game."""
    key_rows = [["", "", "", ""], ["", "", "Welcome,  <cha0>.\nCome in.", "<cha3>"], ["", "", "The gate is shut.", ""], ["", "", "You get <ite<tmp0>>!", ""], ["", "", ":", ""]]

    class names:
        map_records = {}

        @staticmethod
        def messages(_group):
            return Words.key_rows


def land(event_list, tiles, flags, wide, party=(0,), lifts=()):
    """A made-up map: ``tiles`` of each layer, ``flags`` of chip n."""
    from ffd.field import chips as C
    b = builder()
    high = len(tiles[0]) // wide
    one = b.E.Land.__new__(b.E.Land)
    one.world = C.ChipWorld(wide, high, [C.Layer(tiles=True, tile=list(t)) for t in tiles])
    for chip, (sides, bits) in flags.items():
        one.world.records[0][chip][1], one.world.records[0][chip][2] = sides, bits
    story = b.E.Story.__new__(b.E.Story)
    story.game, story.party, story.jobs, story.blocks, story.people, story.said_not = Words, list(party), {0: 13}, [0, 0, 1], {0: "Sol", 3: "Sarah"}, b.Counter()
    one.key, one.story, one.party, one.jobs, one.walked, one.over, one.info = (2, 100), story, story.party, story.jobs, 0, 0, {"words": {}}
    one.events = [{"event_id": struct.unpack(">H", h[:2])[0], "header": h, "scripts": list(s)} for h, *s in event_list]
    one.here, one.common = {e["event_id"]: e for e in one.events}, {}
    one.levels, one.walls, one._of = [0], {}, {}
    one.reach(lifts)
    return b.E, one


GROUND = {0: (15, 0), 1: (15, 0), 2: (0, 0), 3: (0xE, 0), 4: (15, 1), 5: (15, 8), 6: (15, 4), 7: (0, 3), 8: (15, 0x21)}


class WallsTests(unittest.TestCase):
    def test_the_signs_of_a_made_up_map(self):
        from ffd.field import chips as C
        _e, one = land([], [[1] * 8], GROUND, 4)
        # chips 1 to 4 of the first sheet: all sides, no side, three sides, blocked by its flags; the plane's effects 1 and 2 are the flags 1 (blocked) and 2 (open)
        one.world.layers = [C.Layer(tiles=True, plane=True, tile=[1, 2, 3, 4, 1, 1, 1, 7], flags_plane=bytes([0, 0, 0, 0, 1, 2, 158, 0]))]
        one._of = {}
        one.reach(())
        self.assertEqual(one.walls[0], [".0e#", "#+.+"])         # both flags: CheckMovePass asks for flag 2 first; an effect behind the game's table says nothing

    def test_levels(self):
        # the lower layer lifts on its square 2 to layer 1, that one on its square 0 back; layer 2 is there and nobody comes to it
        _e, one = land([], [[1, 1, 5, 4], [6, 1, 1, 1], [1, 1, 1, 1]], GROUND, 4)
        self.assertEqual((one.levels, one.walls), ([0, 1], {0: ["...#"], 1: ["...."]}))
        self.assertEqual([one.lift(0, x, 0) for x in range(4)] + [one.lift(1, x, 0) for x in range(4)], [None, None, 1, None, 0, None, None, None])
        _e, one = land([], [[1, 1, 1, 4], [6, 1, 1, 1], [1, 1, 1, 1]], GROUND, 4, lifts=(2,))
        self.assertEqual(one.levels, [0, 2])                     # a way arrives there


class EventsTests(unittest.TestCase):
    def ways(self, *events, wide=6):
        e, one = land(events, [[1] * (3 * wide)], GROUND, wide)
        counted = builder().Counter()
        return e.ways_on(7, one, {5: 40, 6: 41}, counted), counted

    def test_a_door(self):
        rows, _n = self.ways((head(1, 2, 1, 2, 1, boot=7), sets(v0=5, v1=1, v2=8, v3=9, v4=2, v5=3, v7=1), calls(0x104), END))
        self.assertEqual([{k: r[k] for k in ("map", "x", "y", "wide", "high", "to_map", "to_number", "to_layer", "to_x", "to_y", "facing_to", "sound", "dark", "scene", "there", "asked")} for r in rows],
                         [dict(map=7, x=2, y=1, wide=2, high=1, to_map=40, to_number=200005, to_layer=1, to_x=8, to_y=9, facing_to=2, sound=3, dark=0, scene=0, there=1, asked=0)])

    def test_a_door_that_leads_elsewhere_later(self):
        # flag 9 of the first bank is not set in a new game: line 0 jumps to the other half
        rows, _n = self.ways((head(1), unless(0, 9, 4), sets(v0=6), calls(0x104), END, sets(v0=5), calls(0x104), END))
        self.assertEqual([(r["to_map"], r["scene"], r["there"], r["asked"]) for r in rows], [(40, 0, 1, 1)])

    def test_a_door_behind_a_scene(self):
        rows, n = self.ways((head(1, boot=6), unless(1, 9, 4), sets(v0=6), calls(0x104), END, says(1), sets(v0=5), calls(0x104), END),
                            (head(2, boot=6), unless(1, 9, 4), sets(v0=6), calls(0x104), END, says(2), END),
                            (head(3, boot=6), says(1), sets(v0=5), calls(0x104), END))
        self.assertEqual([(r["event"], r["to_map"], r["scene"], r["there"]) for r in rows], [(1, 41, 1, 1), (2, 41, 1, 1), (3, 40, 2, 0)])

    def test_a_door_that_is_not_there_or_leads_nowhere(self):
        there = bytes([1, 1]) + struct.pack(">h", 4) + b"\x01"    # flag 4 of bank 1 has to be set
        rows, _n = self.ways((head(1, appear=there), sets(v0=5), calls(0x104)), (head(2), sets(v0=9), calls(0x104)), (head(3, boot=4), sets(v0=5), calls(0x104)))
        self.assertEqual([(r["event"], r["to_map"], r["there"]) for r in rows], [(1, 40, 0), (2, -1, 0)])

    def test_where_the_party_stands(self):
        # x of arrival = the party's x + 10: each square of the edge leads to its own
        script = (sets(v0=5, v3=1), struct.pack(">BBBhhhhhi", 3, 5, 0, 2, 2, 0, 0, 1, 1), struct.pack(">BBBhhhhhi", 3, 9, 0, 2, 2, 1, 0, 0, 10), calls(0x104))
        rows, n = self.ways((head(1, 1, 2, 3, 1, boot=6), *script))
        self.assertEqual([(r["x"], r["y"], r["wide"], r["to_x"]) for r in rows], [(1, 2, 1, 11), (2, 2, 1, 12), (3, 2, 1, 13)])

    def test_a_call_of_another_event(self):
        rows, _n = self.ways((head(1), calls(2), END), (head(2, boot=0), sets(v0=5, v2=3), calls(0x104)))
        self.assertEqual([(r["event"], r["to_x"]) for r in rows], [(1, 3)])

    def test_what_is_said(self):
        e, one = land([(head(1), says(1), says(4), says(3), END), (head(2), says(2), bytes([0x3B]) + struct.pack(">hBh", 1, 0x0F, 9), says(2)), (head(3), bytes([0x2A] + [0] * 8), says(1)),
                       (head(4), sets(v0=50), calls(0x108)), (head(5), says(1), b"\x13\xff"), (head(6), unless(0, 1, 2), says(2), says(1))], [[1] * 9], GROUND, 3)
        d = e.Dwellers.__new__(e.Dwellers)
        d.story = one.story
        d.story.game = type("Game", (Words,), {"tables": type("T", (), {"sysmsg": staticmethod(lambda: {"SystemText": [{"en": "It costs <tmp0>.\nWill you stay?"}] * 361})})})
        said = {n: d.said(one, one.here[n]) for n in range(1, 7)}
        welcome = ("Sarah", "Welcome, Sol. Come in.")
        self.assertEqual({n: s[0] for n, s in said.items()}, {1: [welcome], 2: [("", "The gate is shut."), welcome], 3: [], 4: [("", "It costs 50 gil. Will you stay?")], 5: [welcome], 6: [welcome]})
        self.assertEqual((said[4][1]["inn"], said[5][1]["heals"], said[1][1]["heals"]), (50, 1, 0))
        self.assertEqual(dict(one.story.said_not), {"without English words": 1, "with words that are filled in later": 1})

    def test_a_chest(self):
        opens = sets(v8=3, v9=2, v12=18), calls(0x103)
        thief = bytes([0x3D, 0, 0, 4]) + struct.pack(">hhiBBhhihh", 0, 1, 1, 0, 9, 0, 0, 12, 0, 3)          # the first of the party has job 12
        e, one = land([(head(1, 1, 1), *opens), (head(2), thief, *opens), (head(3), sets(v0=44, v10=700, v14=1), calls(0x103)), (head(4), says(1))], [[1] * 9], GROUND, 3)
        d = e.Dwellers.__new__(e.Dwellers)
        self.assertEqual([d.holds(one, one.here[n]) for n in range(1, 5)], [
            {"holds": 3, "count": 2, "gil": 0, "battle": -1, "flag": 18, "locked": 0}, {"holds": 3, "count": 2, "gil": 0, "battle": -1, "flag": 18, "locked": 1},
            {"holds": 0, "count": 0, "gil": 700, "battle": 44, "flag": 0, "locked": 0}, None])

    def test_who_waits_for_a_scene(self):
        e, one = land([(head(1, 0, 0),), (head(2, 1, 0),), (head(3, 0, 1),), (head(4, 0, 0), says(1))], [[4, 1, 1, 4, 1, 1]], GROUND, 3)
        self.assertEqual([e.Dwellers.parked(one, one.here[n], *at) for n, at in ((1, (0, 0)), (2, (1, 0)), (3, (0, 1)), (4, (0, 0)), (1, (0, 9)))], [True, False, True, False, True])

    def test_squares_only_the_party_enters(self):
        e, one = land([], [[1, 1, 9, 1, 4, 1]], {**GROUND, 9: (15, 0x200)}, 6)
        self.assertEqual((e.Dwellers.kept(one, 0, 0, 0, {}), e.Dwellers.kept(one, 0, 5, 0, {})), ([0, 1], []))

    def test_an_events_head_in_the_places_of_v(self):
        e, _one = land([], [[1]], GROUND, 1)
        h = head(0x1234, 5, 6, 7, 8, 1, 0, 1, bytes(range(1, 32)), 2, 0x0156, b28=9, b29=2, b2a=3, b2d=4, b36=1, b37=5, b38=3, b39=1, b3a=2, b3b=2)
        r = e.as_v(h)
        self.assertEqual((len(r), r[0:6], r[8:0x0B], r[0x0B:0x2A], r[0x2A:0x31]), (70, h[0:6], bytes([1, 0, 1]), bytes(range(1, 32)), bytes([9, 2, 3, 1, 0x56, 4, 2])))
        self.assertEqual((r[0x3B], r[0x3C], r[0x3D], r[0x3E], r[0x3F], r[0x40]), (1, 5, 3, 1, 2, 2))


class NamesTests(unittest.TestCase):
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
            counted = b.build(b.open_source(RAW), out, "start", said.append, music=False)
            self.assertRegex("\n".join(said), r"28 tables, \d+ rows\. Nothing wrong found")
            monitors = json.loads((out / "tables" / "formation_scripts.json").read_text(encoding="utf-8"))["rows"]
            self.assertIn(1000, {s["script"] for s in monitors})
            scripts = json.loads((out / "tables" / "monster_scripts.json").read_text(encoding="utf-8"))["rows"]
            by_monster = {s["monster"]: s for s in scripts}
            self.assertEqual(len(by_monster), len(scripts))
            self.assertGreaterEqual(by_monster[46]["init"], 0)
            self.assertGreaterEqual(by_monster[49]["counter"], 0)
            for row in scripts:
                code = row["code"]
                self.assertEqual(len(code) % 5, 0)
                self.assertTrue(all(-1 <= x < len(code) // 5 for x in code[4::5]))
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
            self.assertEqual((room["view"], room["beyond"], "round" in room, "levels" in room), ("free", 32, False, False))
            table = lambda name: json.loads((out / "tables" / f"{name}.json").read_text(encoding="utf-8"))["rows"]       # noqa: E731
            row = next(i for i, r in enumerate(table("maps")) if r["map"] == "lux-501")
            self.assertEqual((table("maps")[row]["title"], table("maps")[row]["song"]), ("Lux", 18))
            doors = [(r["map"], r["x"], r["y"], r["to_number"], r["to_x"], r["to_y"], r["facing_to"], r["asked"], r["there"]) for r in table("exits")]
            self.assertEqual(doors, [(row, 6, 12, 500, 37, 28, 1, 0, 1), (row, 6, 12, 1700, 37, 28, 1, 0, 0)])      # to Harmonia, once Lux has another name
            songs = {r["number"]: (r["name"], r["repeats"], r["loop_first"] < r["loop_last"] or r["loop_first"] == -1) for r in table("songs")}
            self.assertEqual((songs[1], songs[18]), (("Prelude", 1, True), ("Town", 1, True)))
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
