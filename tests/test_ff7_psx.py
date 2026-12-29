"""Final Fantasy VII for PlayStation. The synthetic tests need no game file. The retail tests read your own disc: set
``FF7_PSX_DISC`` to the first disc as a ``.chd`` (USA). The other two are found beside it when its name says ``(Disc 1)``."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ffd import titles
from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.titles.ff7psx.data import KEY, SQUARE, WORLDS, game_of, name_of
from ffd.titles.ff7psx.pictures import BODIES, LISTS, Fighter, Figure, actors, armed
from ffd.titles.ff7psx.scripts import Ff7AiService, Ff7EventService
from ffd.titles.ff7psx.tables import TABLES
from ffd.titles.ffsentinel import load_json, tool

DISC = os.environ.get("FF7_PSX_DISC")
DISCS = [DISC.replace("(Disc 1)", f"(Disc {n})") for n in (1, 2, 3)] if DISC and "(Disc 1)" in DISC else []


class WithoutADiscTests(unittest.TestCase):
    def test_another_file_is_not_taken(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "game.chd"
            path.write_bytes(b"MComprHD" + bytes(4096))
            self.assertIsNone(titles.open_title(path))

    def test_columns_are_named_once(self):
        for key, (_label, columns) in TABLES.items():
            self.assertEqual(len(columns), len(set(columns)), key)

    def test_the_schema_names_no_field_twice(self):
        for key, table in load_json("schemas/ff7_psx.json").items():
            if isinstance(table, dict) and "fields" in table:
                names = [f["name"] for f in table["fields"]]
                self.assertEqual(len(names), len(set(names)), key)

    def test_a_figure_is_set_into_a_field_upright_and_by_its_facing(self):
        scene = tool("ff7_scene")
        matrix, place = scene.root((10, 20, 30), 0, 512)                  # facing 0: the front (less z) along less y, an eighth of its size
        moved = lambda p: tuple(round(sum(matrix[3 * i + j] * p[j] for j in range(3)) + place[i], 6) for i in range(3))
        self.assertEqual(moved((0, 0, -8)), (10, 19, 30))
        self.assertEqual(moved((0, -8, 0)), (10, 20, 31))                 # its up (less y) is the field's z
        matrix, place = scene.root((0, 0, 0), 64, 4096)                   # facing 64: along more x
        self.assertEqual(tuple(round(matrix[3 * i + 2] * -1, 6) for i in range(3)), (1, 0, 0))

    def test_the_first_bodies_are_the_members_in_order(self):
        self.assertEqual(list(BODIES)[:9], list(tool("ff7_battle_models").MEMBER_FILES))

    def test_a_weapon_chooses_body_and_model(self):
        class Disc:
            rows = {0: {"characters": 1 | 1 << 9, "figure": 0x05}, 1: {"characters": 1 << 1, "figure": 0x2A}, 2: {"characters": 1 << 7, "figure": 0x13}, 3: {"characters": 1 << 10, "figure": 0},
                    4: {"characters": 1 << 1, "figure": 0x0B}}

            def fields(self, _table, i):
                return self.rows[i]
        game = mock.Mock(disc=Disc())
        self.assertEqual([armed(game, i) for i in range(5)], [("CLOUD", 5), ("BARRETT3", 10), ("VINSENT2", 3), ("SEFIROS", 0), ("BARRETT", 11)])

    def test_names_of_places(self):
        self.assertEqual(name_of("{Tifa}'s\n House"), "Tifa's House")

    def test_each_disc_has_its_own_field(self):
        third = mock.Mock(key=KEY + ":3", also=())
        self.assertEqual([titles.fits(key, third) for key in (KEY + ":3", KEY + ":2", KEY)], [True, False, False])
        card = next(c for c in sources.CARDS if c.edition == KEY)
        self.assertEqual(([f.key for f in card.chapters], card.heading, card.fields), ([KEY, KEY + ":2", KEY + ":3"], "Discs", ()))

    def test_discs_are_told_apart_by_their_program(self):
        files = {"FIELD/FIELD.BIN": 1, "BATTLE/SCENE.BIN": 1, "MENU/SHOPMENU.MNU": 1}
        self.assertEqual([titles.identify({f"SCUS_941.6{n}": 1, **files}) for n in (3, 4, 5, 6)], [KEY, KEY + ":2", KEY + ":3", None])

    def test_any_disc_opens_the_edition(self):
        from ffd.gui_core import editions
        there = editions.BY_KEY[KEY].loaded
        self.assertEqual([bool(there(mock.Mock(titles={key: 1}))) for key in (KEY, KEY + ":2", KEY + ":3", "ff8-psx:2")], [True, True, True, False])

    def test_of_several_discs_the_last_image_is_read(self):
        """The third has all but the others' films; a folder of files cannot run the shows."""
        disc = lambda path: mock.Mock(path=path, version="USA")
        with mock.patch("ffd.titles.ff7psx.data.Ff7Game", lambda path, version, discs: (path, version, discs)):
            made = lambda **by: game_of(mock.Mock(titles={KEY + k[1:].replace("_", ":"): disc(p) for k, p in by.items()}), KEY)
            self.assertEqual(made(d="1.chd"), ("1.chd", "USA", [1]))
            self.assertEqual(made(d_3="3.chd", d="1.chd", d_2="2.CHD"), ("3.chd", "USA", [1, 2, 3]))
            self.assertEqual(made(d_3="third", d="1.chd"), ("1.chd", "USA", [1, 3]))
            self.assertIsNone(made())
            data = mock.Mock(titles={KEY: disc("1.chd")})
            first = game_of(data, KEY)
            self.assertIs(game_of(data, KEY), first)
            data.titles[KEY + ":3"] = disc("3.chd")
            self.assertEqual(game_of(data, KEY)[0], "3.chd")                # another disc loaded later is taken in

    def test_the_show_of_the_last_battle_is_only_on_the_third_disc(self):
        """Lists of places as in BATTLE.X, over a disc whose files are made up."""
        import struct
        from ffd.titles.ff7psx.shows_tab import Ff7Shows
        reader = tool("ff7_shows")
        lists = bytearray(0x10000)
        put = lambda at, *numbers: struct.pack_into(f"<{len(numbers)}I", lists, at - 0x800E0000, *numbers)
        for i in range(reader.FILE_COUNT + 1):
            put(reader.FILES + 8 * i, 1000 + i, 1)
        for i in range(reader.MORE_COUNT + reader.LAST_COUNT):
            put(reader.MORE + 8 * i, 5000 + i, 1)
        at, _n = reader.LISTS["enemies"]
        struct.pack_into("<3h", lists, at - 0x800E0000, 7, reader.FILE_COUNT, -1)

        def shows(last):
            made = object.__new__(reader.Shows)
            made.b, made.base = bytes(lists), 0x800E0000
            where = {1000 + i: f"MAGIC/S{i}.BIN" for i in range(reader.FILE_COUNT)} | {5000 + i: f"MAGIC/M{i}.LZS" for i in range(reader.MORE_COUNT)}
            where |= {1000 + reader.FILE_COUNT: last("LAST.BIN")} | {5000 + reader.MORE_COUNT + i: last(f"LAST{i}.LZS") for i in range(reader.LAST_COUNT)}
            made.g = mock.Mock(kept=lambda _name, _make: where)
            return made
        first, third = shows(lambda _n: "MOVIE/A.MOV"), shows(lambda n: "SNOVA/" + n)
        self.assertEqual([(len(s.files), len(s.more)) for s in (first, third)], [(318, 29), (319, 45)])
        self.assertEqual([s.list("enemies")[:3] for s in (first, third)], [["MAGIC/S7.BIN", None, None], ["MAGIC/S7.BIN", "SNOVA/LAST.BIN", None]])
        self.assertEqual([[s.missing("enemies", i) for i in range(3)] for s in (first, third)], [[False, True, False], [False] * 3])
        attacks = {300: ("Bite", {"show": 0}), 301: ("Star", {"show": 1})}
        page = lambda s: Ff7Shows(mock.Mock(shows=s, path="a.chd", disc=mock.Mock(attacks_of=lambda _scene: attacks)))
        order = lambda number, kind="enemies": {"battle": 8, "kind": kind, "number": number}
        self.assertEqual([bool(page(first).lacks(q)) for q in (order(300), order(301), order(302), order(1, "magic"))], [False, True, False, False])
        self.assertIn("disc 3", page(first).lacks(order(301)))
        self.assertEqual(page(third).lacks(order(301)), "")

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
                opened = []
                for view in registry.VIEWS:
                    for page in view.other.get(edition.family, ()):
                        self.assertIsInstance(app.open_view(page.cls), page.cls, page.target)
                        opened.append(page.label)
                        app.update()
                self.assertNotIn("Tilesets", opened)
                self.assertIn("Interface", opened)
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


@unittest.skipUnless(DISC, "set FF7_PSX_DISC to the first disc of your Final Fantasy VII (.chd, USA)")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = FFData()
        sources.add(cls.data, DISC)
        cls.game = game_of(cls.data, KEY)

    def test_the_disc_is_known(self):
        title = titles.open_title(DISC)
        self.assertEqual((title.key, title.version, self.game.version), (KEY, "USA", "PlayStation, USA, disc 1"))

    def test_tables(self):
        tables = self.game.tables
        for key in tables.specs:
            rows = tables.rows(key)
            self.assertEqual(len(rows), len({row.id for row in rows}), key)
            for row in rows:
                for label, table, number in row.links:
                    self.assertIsNotNone(tables.row(table, number), (key, row.id, label))
            self.assertTrue(tables.export(key, "csv"))
        self.assertEqual({k: len(tables.rows(k)) for k in ("monsters", "battles", "enemy_attacks", "materia", "shops", "found", "levels", "fields", "shows")},
                         {"monsters": 352, "battles": 996, "enemy_attacks": 696, "materia": 83, "shops": 80, "found": 651, "levels": 882, "fields": 703, "shows": 318})
        self.assertEqual((tables.row("monsters", 21).name, tables.row("monsters", 21).fields["hp"]), ("Sweeper", 140))

    def test_maps(self):
        game = self.game
        self.assertEqual((len(game.map_numbers), len(WORLDS), game.place(332), game.place(1000)), (706, 3, "Inn: 2f (elminn_2)", "The world"))
        for number in (1002, 1003, 117, 332):
            image, tile = game.map_image(number)
            self.assertEqual(tile, SQUARE)
            for kind, items in game.objects(number).items():
                for item in items:
                    # people may wait outside the picture and walk in
                    self.assertTrue(kind == "people" or item.get("nowhere") or item["x"] * tile < image.width and item["y"] * tile < image.height, (number, kind, item))
                    self.assertTrue(game.line(kind, item))
            self.assertTrue(game.notes(number))
        self.assertEqual([t.get("nowhere") for t in game.objects(1002)["triggers"]], [True])

    def test_people_and_floor_are_drawn_into_a_field(self):
        game = self.game
        self.assertEqual(set(game.map_layers), {"figures", "floor"})
        number = next(n for n, f in game.fields.items() if f.name == "jetin1")
        plain, _tile = game.map_image(number)
        people, _tile = game.map_image(number, ("figures",))
        floor, _tile = game.map_image(number, ("floor",))
        both, _tile = game.map_image(number, ("floor", "figures", "no such layer"))
        self.assertEqual({image.size for image in (people, floor, both)}, {plain.size})
        dots = lambda image: [image.tobytes()[i:i + 4] for i in range(0, 4 * image.width * image.height, 4)]
        differing = lambda a, b: sum(1 for x, y in zip(dots(a), dots(b)) if x != y)
        self.assertGreater(differing(plain, people), 300)                # thirteen people stand in it
        self.assertGreater(differing(plain, floor), 300)
        self.assertGreater(differing(people, both), 300)
        self.assertEqual(sum(1 for dot in dots(floor) if dot == bytes((0, 255, 0, 255))), differing(plain, floor))
        self.assertIs(game.map_image(number)[0], plain)                    # the plain picture is still the kept one
        world, _tile = game.map_image(1000, ("figures",))
        self.assertIs(world, game.map_image(1000)[0])                      # a world has no such layers
        scene = tool("ff7_scene")
        ways, means = scene.facing_check(game.disc)
        self.assertEqual(max(means, key=means.get), (1, 3))                # facing 0 looks along less y
        self.assertGreater(means[(1, 3)], 0.85)

    def test_a_field_at_any_point_of_the_story(self):
        game = self.game
        house = next(n for n, f in game.fields.items() if f.name == "ealin_1")          # its people come and go with the story
        states = game.map_states(house)
        self.assertEqual([s for s, _label in states], [0, 158, 164, 170, 203, 248, 253, 255, 257, 260, 1008])
        self.assertEqual(states[-1][1], "progress 1008, looks as before")
        who = lambda state: {p["name"] for p in game.objects(house, state)["people"] if p["shown"]}
        self.assertEqual(who(None), set())
        self.assertEqual(who(248), {"cloud", "ballet", "tifa", "haha"})
        self.assertEqual(who(203), {"haha"})
        start, _tile = game.map_image(house, ("figures",))
        later, _tile = game.map_image(house, ("figures",), 248)
        self.assertEqual(start.size, later.size)
        self.assertNotEqual(start.tobytes(), later.tobytes())
        temple = next(n for n, f in game.fields.items() if f.name == "jtempl")           # only the pieces its scripts switch on: the temple stands, its fall is not painted over it
        whole = game.map_image(temple)[0]
        every = game.fields[temple].picture()
        self.assertNotEqual(whole.tobytes(), bytes(every[2]))
        self.assertEqual(game.map_states(1000), [])                                      # a world has no such list
        self.assertGreater(sum(len(game.map_states(n)) > 1 for n in game.fields), 380)

    def test_every_field_has_a_picture(self):
        for number in self.game.fields:
            image, _tile = self.game.map_image(number)
            self.assertGreaterEqual(min(image.size), 64, number)
        self.assertGreater(len(self.game.map_image(778)[0].getcolors(1 << 20)), 100)       # its own file has a hole
        self.assertIn("hole", " ".join(self.game.notes(778)))

    def test_memory_stays_small(self):
        """A console's picture memory is about 5 MB in Python: only the last ones may stay."""
        for picture in list(self.game.pictures("characters"))[300:360]:
            picture.make()
        kept = self.game.disc._kept["last", "dots"]
        self.assertLessEqual(len(kept), 12)

    def test_motions(self):
        everybody = {key: actor for group in LISTS for key, _name, actor in actors(self.game, group)}
        self.assertEqual(len(everybody), 5652 + 370)
        for key in ("battle_cloud", "weapon038", "enemy022", "field332_03", "world_member0"):
            actor = everybody[key]
            frames = actor.motions()
            number = max(range(len(frames)), key=frames.__getitem__)
            fit = actor.fit(number, 200, 128)
            first, later = actor.draw(number, 0, 200, 128, fit), actor.draw(number, frames[number] // 2, 200, 128, fit)
            self.assertTrue(first.getbbox() and later.getbbox(), key)
            self.assertNotEqual(first.tobytes(), later.tobytes(), key)
        self.assertEqual((Fighter(self.game, "CLOUD").motions()[2], Figure(self.game, 332, 3).motions()[10]), (45, 55))

    def test_the_animation_page(self):
        import tkinter as tk
        from ffd.titles.ff7psx.motion_tab import MotionTab
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        try:
            root.withdraw()
            page = MotionTab(root, self.data)
            page.on_data_change()
            page.size.set("256")
            page.show("enemy022", 4)
            self.assertEqual(page.count, 2)
            page.start()
            root.update()
            self.assertTrue(page.playing)
            page.stop()
            with tempfile.TemporaryDirectory() as folder:
                page.write(Path(folder) / "a.png")
                from PIL import Image
                with Image.open(Path(folder) / "a.png") as image:
                    self.assertEqual(image.n_frames, 2)
            page.destroy()
        finally:
            root.destroy()
            gc.collect()

    def test_scripts(self):
        events = Ff7EventService(self.game)
        for group, _pack, number in events.maps():
            for event in events.events(group, number)["events"]:
                self.assertTrue(event["summary"], (group, number))
        first = events.events(0, 117)["events"]
        self.assertTrue(all(events.packets(event["scripts"]) for event in first))
        self.assertIn(("map", 116), events.usage_index())
        ai, tables = Ff7AiService(self.game), self.game.tables
        for slot, name, _empty in ai.scripts(0):
            self.assertTrue(ai.listing(0, slot)[1])
            if slot < ai.CHARACTERS_AT:
                self.assertEqual(name, tables.row("monsters", slot).name)

    def test_pictures_text_and_sound(self):
        for kind, count in (("characters", 5652), ("monsters", 370), ("tilesets", 0), ("backgrounds", 87), ("effects", 278), ("interface", 133)):
            found = list(self.game.pictures(kind))
            self.assertEqual((len(found), len({p.key for p in found})), (count, count), kind)
            self.assertTrue(all(p.name for p in found), kind)
            for p in found[::max(1, count // 12)]:
                self.assertTrue(p.make().getbbox(), p.key)
        for table in ("weapons", "characters", "monsters"):
            keys = {p.key for p in self.game.pictures("characters")} | {p.key for p in self.game.pictures("monsters")}
            for row in self.game.tables.rows(table):
                self.assertIn(self.game.picture_of(table, row)[1], keys)
        texts = {label: make() for label, make in self.game.texts().items()}
        self.assertEqual((len(texts["Dialogue of the fields"]), texts["Item names"][0]), (56048, "Potion"))
        self.assertEqual((len(self.game.songs), len(self.game.samples)), (93, 820))
        self.assertTrue(self.game.songs[10]["make"]().startswith(b"MThd"))
        self.assertTrue(self.game.samples[3]["make"]().startswith(b"RIFF"))


@unittest.skipUnless(DISCS and all(Path(d).is_file() for d in DISCS), "the three discs of Final Fantasy VII are not beside one another")
class ThreeDiscsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = FFData()
        cls.done, cls.failed = sources.add_all(cls.data, [DISCS[2], DISCS[0], DISCS[1]])
        cls.game = game_of(cls.data, KEY)

    def test_they_are_one_game(self):
        self.assertEqual((len(self.done), self.failed, sorted(self.data.titles)), (3, [], [KEY, KEY + ":2", KEY + ":3"]))
        game, tables = self.game, self.game.tables
        self.assertEqual((game.version, game.disc.disc, len(game.fields)), ("PlayStation, USA, discs 1, 2, 3", 3, 703))
        self.assertNotIn("hole", " ".join(game.notes(778)))                 # that file is whole on the third disc
        last = tables.rows("shows")[-1]
        self.assertEqual((last.id, last.fields["file"], last.fields["used_by"], last.links), (318, "SNOVA/LASBOSS3.BIN", "Super Nova", [("used by", "enemy_attacks", 958)]))
        effects = {p.key: p for p in game.pictures("effects")}
        self.assertEqual((len(effects), effects["snova3_lzs"].name), (289, "Super Nova"))
        self.assertTrue(effects["snova3_lzs"].make().getbbox())

    def test_one_later_disc_is_enough(self):
        data = FFData()
        sources.add(data, DISCS[1])
        game = game_of(data, KEY)
        self.assertEqual((game.version, len(game.fields), len(game.tables.rows("shows")), len(game.songs)), ("PlayStation, USA, disc 2", 703, 318, 93))

    def test_what_the_first_disc_lacks_is_said(self):
        from ffd.effects.stage_page import StagedReel
        from ffd.titles.ff7psx.shows_tab import Ff7Shows
        data = FFData()
        sources.add(data, DISCS[0])
        for game, words in ((game_of(data, KEY), "it is only on disc 3 of the game; load that one too in Project > Sources"), (self.game, "")):
            shows = Ff7Shows(game)
            nova = next(e for e in shows.groups(926)[shows.THEIRS] if e.number == 958)
            query = {"battle": 926, "party": [0, 1, 3], "kind": nova.show.kind, "number": nova.show.number, "user": nova.show.by, "at": [0, 1, 2]}
            self.assertEqual(shows.lacks(query), words)
            if words:
                self.assertEqual(StagedReel(shows, nova, query).run().error, words)


if __name__ == "__main__":
    unittest.main()
