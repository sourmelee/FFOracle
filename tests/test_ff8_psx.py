"""Final Fantasy VIII for PlayStation. The first tests need no game file. The retail tests read your own disc: set
``FF8_PSX_DISC`` to the first disc as a ``.chd`` (USA). The other three are found beside it when its name says ``(Disc 1)``."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ffd import titles
from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.titles.ff8psx.data import KEY, SQUARE, WORLD, game_of, one_line
from ffd.browser.pictures import of_game
from ffd.titles.ff8psx.scripts import GOES, Ff8AiService, Ff8EventService
from ffd.titles.ff8psx.tables import OWN, Ff8Tables
from ffd.titles.ffsentinel import load_json, tool

DISC = os.environ.get("FF8_PSX_DISC")
DISCS = [DISC.replace("(Disc 1)", f"(Disc {n})") for n in (1, 2, 3, 4)] if DISC and "(Disc 1)" in DISC else []


class WithoutADiscTests(unittest.TestCase):
    def test_another_file_is_not_taken(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "game.chd"
            path.write_bytes(b"MComprHD" + bytes(4096))
            self.assertIsNone(titles.open_title(path))

    def test_the_disc_is_known_by_its_two_files(self):
        self.assertEqual(titles.identify({"SLUS_008.92": 1, "FF8DISC1.IMG": 2, "SYSTEM.CNF": 3}), KEY)
        self.assertNotEqual(titles.identify({"SLUS_008.92": 1}), KEY)
        self.assertEqual(titles.identify({"SLUS_009.10": 1, "FF8DISC4.IMG": 2, "SYSTEM.CNF": 3}), KEY + ":4")

    def test_each_disc_has_its_own_field(self):
        third = mock.Mock(key=KEY + ":3", also=())
        self.assertTrue(titles.fits(KEY + ":3", third))
        self.assertFalse(titles.fits(KEY + ":2", third))
        self.assertFalse(titles.fits(KEY, third))

    def test_the_tables_of_the_schema(self):
        tables = Ff8Tables()
        self.assertFalse(tables.available())
        schema = load_json("schemas/ff8_psx.json")["tables"]
        self.assertEqual(set(tables.specs), set(schema) | set(OWN))
        for key, table in schema.items():
            names = [f["name"] for f in table["fields"]]
            self.assertEqual(len(names), len(set(names)), key)
            self.assertLessEqual(len(tables.specs[key].columns), 9)
        with self.assertRaises(FileNotFoundError):
            tables.rows("magic")

    def test_a_going_to_a_field_is_found_in_a_line(self):
        self.assertEqual(GOES.search("  3286  go to field [73] (175, -454, -7877, 567, 32)").group(1), "175")
        self.assertEqual(GOES.search("  3066  go to field, no place(177, 0)").group(1), "177")
        self.assertIsNone(GOES.search("   426  model [11]"))
        self.assertEqual(one_line("one\n two{page}three"), "one / two // three")

    def test_a_scene_is_run_as_a_new_game(self):
        scene = tool("ff8_scene")
        self.assertEqual(scene.at_progress(300), {256: 44, 257: 1})
        self.assertEqual(scene.height([(0, 0, 0), (10, 0, 10), (0, 10, 0)], 5, 0), 5)
        self.assertTrue(scene.inside([(0, 0, 0), (10, 0, 0), (0, 10, 0)], 2, 2))
        self.assertFalse(scene.inside([(0, 0, 0), (10, 0, 0), (0, 10, 0)], 9, 9))

    def test_the_edition_has_a_card(self):
        card = next(c for c in sources.CARDS if c.edition == KEY)
        self.assertEqual(([f.key for f in card.chapters], card.heading, card.fields), ([KEY, KEY + ":2", KEY + ":3", KEY + ":4"], "Discs", ()))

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
                self.assertIn("Maps", opened)
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


@unittest.skipUnless(DISC, "set FF8_PSX_DISC to the first disc of your Final Fantasy VIII (.chd, USA)")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = FFData()
        sources.add(cls.data, DISC)
        cls.game = game_of(cls.data, KEY)

    def test_the_disc_is_known(self):
        title = titles.open_title(DISC)
        self.assertEqual((title.key, title.version), (KEY, "USA"))
        self.assertIs(game_of(self.data, KEY), self.game)

    def test_tables(self):
        tables = self.game.tables
        self.assertTrue(tables.available())
        self.assertEqual(len(tables.specs), 45)
        mesmerize, elvoret = (next(r for r in tables.rows("monsters") if r.name == n).fields for n in ("Mesmerize", "Elvoret"))
        self.assertEqual((mesmerize["carded"], mesmerize["carded_rarely"], mesmerize["renzokuken"], elvoret["renzokuken"]), ("Mesmerize", "Propagator", "4 to 8 blows", "6 blows"))
        self.assertEqual((tables.row("battle_settings", 0).fields["lasts_doom"], tables.row("battle_settings", 0).fields["pace"], [r.fields["limit_share"] for r in tables.rows("characters")].count(100)), (60, 10, 1))
        self.assertEqual((tables.row("slot_sets", 15).fields["spell8"], tables.row("slot_sets", 0).fields["spell5"], tables.row("slot_rows", 4).fields["set3"]), ("The End, once", "Fire, 1 to 3 times", 15))
        self.assertIn("Seifer", tables.row("cards", 108).name)
        self.assertRegex(tables.row("cards", 108).fields["where_it_is"], "^player 231: B-Garden- Headmaster's Office")
        self.assertRegex(tables.row("cards", 84).fields["where_it_is"], "^kept back .*card of Ifrit, always left$")
        self.assertEqual(tables.row("cards", 5).fields["where_it_is"], "-")
        self.assertEqual({r.fields["region"] for r in tables.rows("card_games") if "Balamb" in r.fields["field"]}, {"Balamb", "Fisherman's Horizon", "-"})
        self.assertEqual((tables.row("finishers", 3).fields["power"], tables.row("finishers", 3).fields["hits"]), (100, 17))
        self.assertEqual([tables.row("duels", 0).fields[f"button{n}"] for n in (1, 2, 3)], ["circle", "cross", "none"])
        self.assertEqual((tables.row("duel_rows", 0).name, tables.row("duel_rows", 0).fields["then1"], tables.row("duel_rows", 24).fields["then1"]), ("Punch Rush", "1: Booya", "-"))
        counts = {key: len(tables.rows(key)) for key in tables.specs}
        self.assertEqual((counts["magic"], counts["monsters"], counts["fields"]), (57, 143, 303))
        self.assertEqual(tables.name("magic", 1), "Fire")
        self.assertTrue(all(row.name for key in tables.specs for row in tables.rows(key)))
        battle = tables.rows("battles")[0]
        self.assertTrue(battle.links and all(tables.row(table, rid) is not None for _label, table, rid in battle.links))
        monster = next(row for row in tables.rows("monsters") if row.links)
        self.assertTrue(all(tables.row("battles", rid) is not None for _label, _table, rid in monster.links))
        self.assertGreater(tables.rows("monsters")[0].fields["hp_level_100"], tables.rows("monsters")[0].fields["hp_level_1"])
        self.assertTrue(tables.meaning("magic", "power"))
        self.assertIn("power", tables.byte_map("magic"))

    def test_maps(self):
        game = self.game
        hall = next(n for n, f in game.fields.items() if f.name == "bghall_1")
        self.assertEqual((len(game.map_numbers), game.place(hall), game.numbers_of[hall], game.place(WORLD), game.map_label(WORLD)), (304, "B-Garden- Hall (bghall_1)", 165, "The world", "The world"))
        plain, tile = game.map_image(hall)
        self.assertEqual((tile, plain.size), (SQUARE, (368, 368)))
        people, _tile = game.map_image(hall, ("figures",))
        floor, _tile = game.map_image(hall, ("floor",))
        both, _tile = game.map_image(hall, ("figures", "floor", "no such layer"))
        self.assertEqual({image.size for image in (people, floor, both)}, {plain.size})
        dots = lambda image: [image.tobytes()[i:i + 4] for i in range(0, 4 * image.width * image.height, 4)]
        differing = lambda a, b: sum(1 for x, y in zip(dots(a), dots(b)) if x != y)
        self.assertGreater(differing(plain, people), 100)
        self.assertGreater(differing(plain, floor), 1000)
        self.assertGreater(differing(people, both), 1000)
        self.assertIs(game.map_image(hall)[0], plain)
        found = game.objects(hall)
        self.assertEqual((len(found["exits"]), len(found["chests"])), (6, 0))
        self.assertTrue(found["people"] and all(game.line("people", item) for item in found["people"]))
        for item in found["exits"]:
            self.assertTrue(game.line("exits", item))
            self.assertIn(item.get("map", hall), game.fields)
        states = game.map_states(hall)
        self.assertEqual((states[0], [value for value, _label in states][1:]), ((0, "new game (progress 0)"), [30, 33, 135, 140, 142, 155, 195, 395, 570]))
        later = game.objects(hall, 135)
        self.assertGreater(len(later["people"]), len(found["people"]))    # more people stand in the hall at that point of the story
        self.assertIs(game.objects(hall, 0), found)
        at_135, _tile = game.map_image(hall, ("figures",), 135)
        self.assertGreater(differing(people, at_135), 100)
        self.assertIs(game.map_image(hall, (), 135)[0], plain)            # without figures the story changes nothing in the picture
        notes = " ".join(game.notes(hall))
        self.assertIn("field 165", notes)
        self.assertIn("135", notes)                                       # a number the progress of the story is compared with

    def test_the_world_from_above(self):
        game = self.game
        states = game.map_states(WORLD)
        self.assertEqual([label.split(":")[0] for _word, label in states], ["new game (state 0 of the world)", "progress 482", "progress 570", "progress 1750", "progress 2562"])
        image, tile = game.map_image(WORLD)                               # a new game: the city in the east is not on the map
        self.assertEqual((image.size, tile), ((1024, 768), SQUARE))
        self.assertGreater(len(image.getcolors(1 << 20)), 300)            # sixteen colours a picture, many lists of them
        later, _tile = game.map_image(WORLD, (), states[3][0])            # state 3: other segments, the city is there
        self.assertEqual(later.size, image.size)
        east = (680, 340, 800, 480)
        self.assertNotEqual(image.crop(east).tobytes(), later.crop(east).tobytes())
        south = (0, 500, 560, 768)                                        # far from every span that changes
        self.assertEqual(image.crop(south).tobytes(), later.crop(south).tobytes())

    def test_what_is_on_the_world(self):
        game = self.game
        found = game.objects(WORLD)
        self.assertEqual({kind: len(items) for kind, items in found.items()}, {"exits": 53, "triggers": 0, "people": 72, "chests": 118})
        gone = {e["way"] for e in found["exits"] if e.get("nowhere")}                 # doorways whose polygons are not on the map as a new game
        self.assertIn(26, gone)                                           # Esthar comes with progress 1750
        self.assertNotIn(0, gone)
        self.assertNotIn(11, gone)
        other = game.objects(WORLD, game.map_states(WORLD)[1][0])["exits"]         # from 482 on the Missile Base has no polygons any more
        self.assertTrue(all(e.get("nowhere") for e in other if e["way"] == 11))
        self.assertEqual(game.line("exits", next(e for e in found["exits"] if e["way"] == 11))[:7], "way 11 ")
        self.assertFalse([c for c in found["chests"] if c.get("nowhere")])
        squall = next(p for p in found["people"] if p["kind"] == 0)
        self.assertTrue(squall["nowhere"])                                # whoever one walks as stands where the saved game has it
        self.assertTrue(game.line("people", squall).startswith("Squall (kind 0h), where the saved game has it: progress 0 to 33, 205 to 391, "), game.line("people", squall))
        airship = next(p for p in found["people"] if p["kind"] == 1)
        self.assertTrue(airship["nowhere"] and airship["when"][0][0] == 3100)
        self.assertEqual(squall["script"], (1, 9, 0))
        tower = next(p for p in found["people"] if p["kind"] == 0x59 and not p.get("nowhere"))
        self.assertTrue(0 <= tower["x"] < 64 and 0 <= tower["y"] < 48)
        first = next(e for e in found["exits"] if "map" in e)             # a doorway whose field is on this disc opens that map
        self.assertIn(first["map"], game.fields)
        self.assertRegex(game.line("exits", first), r"^way \d+.*: to \d+  ")
        self.assertRegex(game.line("chests", found["chests"][0]), r"^draw point 128: \w+")
        self.assertEqual(len(game.objects(WORLD, game.map_states(WORLD)[3][0])["chests"]), 126)
        gate = next(n for n, f in game.fields.items() if f.name == "tigate1")     # a way out to a number below 72 comes out on the world
        out = next(e for e in game.objects(gate)["exits"] if e.get("map") == WORLD)
        self.assertEqual(game.line("exits", out), "to the world, place 4")
        notes = "\n".join(game.notes(WORLD))
        self.assertIn("Region 0 (13 segments):", notes)
        self.assertIn("Bite Bug (111 of 256)", notes)

    def test_every_tenth_field_has_a_picture_and_its_marks(self):
        for number in (0, 1, 2, 3):                                        # test rooms, some with lists of figures that have no names
            self.assertGreaterEqual(min(self.game.map_image(number, ("figures", "floor"))[0].size), 64, number)
        for number in list(self.game.fields)[::10]:
            image, _tile = self.game.map_image(number)
            self.assertGreaterEqual(min(image.size), 64, number)
            for kind, items in self.game.objects(number).items():
                for item in items:
                    self.assertTrue(self.game.line(kind, item), (number, kind))
            self.assertTrue(self.game.notes(number))

    def test_scripts(self):
        service = Ff8EventService(self.game)
        hall = next(n for n, f in self.game.fields.items() if f.name == "bghall_1")
        self.assertEqual(len(service.maps()), 303 + 4)                          # the fields and the four parts of the world's scripts
        events = service.events(0, hall)["events"]
        self.assertEqual(len(events), sum(count for _kind, _first, count in self.game.fields[hall].script.entities))
        self.assertTrue(all(e["scripts"] for e in events))
        packets = service.packets(next(e["scripts"] for e in events if any(links for _o, _r, _t, links in e["scripts"])))
        self.assertTrue(any(p.links for p in packets))
        person = self.game.objects(hall)["people"][0]
        self.assertTrue(any(self.game.starts(person, e["summary"]) for e in events))
        ai = Ff8AiService(self.game)
        listed = ai.scripts(0)
        self.assertEqual(len(listed), 143)
        _info, lines = ai.listing(0, listed[0][0])
        self.assertTrue(lines and lines[0].label == "start")

    def test_scripts_of_the_world(self):
        service = Ff8EventService(self.game)
        parts = [n for group, _pack, n in service.maps() if group == 1]
        self.assertEqual(parts, [7, 9, 11, 36])
        self.assertEqual(service.map_label(1, 0, 36), "part 36: events")
        events = {n: service.events(1, n)["events"] for n in parts}
        self.assertEqual({n: len(e) for n, e in events.items()}, {7: 38, 9: 20, 11: 4, 36: 92})
        self.assertTrue(all(e["scripts"] for found in events.values() for e in found))
        packets = [p for found in events.values() for e in found for p in service.packets(e["scripts"])]
        fields = [key for p in packets for _label, kind, key in p.links if kind == "map"]
        self.assertTrue(fields and all(n in self.game.fields for n in fields))       # a way out of the world opens its field, when that is on this disc
        battles = [key for p in packets for _label, kind, key in p.links if kind == "battles"]
        self.assertTrue(battles and all(self.game.battles[n].monsters() for n in battles))
        self.assertTrue(any("which is not on this disc" in p.text for p in packets))
        used = service.usage_index()
        self.assertTrue(any(group == 1 for group, *_ in used[("map", fields[0])]))

    def test_texts_and_pictures(self):
        texts = self.game.texts()
        self.assertGreater(len(texts["Dialogue of the fields"]()), 9000)
        self.assertIn("Fire", " ".join(texts["Magic"]()))
        self.assertEqual(len(texts["The world map"]()), 151)
        self.assertEqual(len(texts["Ways from the world into fields"]()), 30)
        characters = list(self.game.pictures("characters"))
        self.assertGreater(len(characters), 250)                         # the 71 shared bodies of the cast and each named figure of the fields once
        self.assertEqual(len({p.key for p in characters}), len(characters))
        world = [p for p in characters if p.key.startswith("world")]
        self.assertEqual(len(world), 7 + 33)
        party = [p for p in characters if p.key.startswith(("battle", "weapon"))]
        self.assertEqual(len(party), 17 + 27)
        self.assertEqual([p.name for p in party[:3]], ["Squall", "Squall in uniform", "Squall, Revolver"])
        self.assertEqual(sum(p.key.startswith("arm") for p in characters), 27)       # the weapons alone
        self.assertGreater(len(party[0].make().getcolors(1 << 20)), 100)
        for picture in (world[1], world[7], world[-1]):                  # the airship, the blue Garden, a ring of flames: sixteen colours a picture or a few lists of them
            self.assertGreater(len(picture.make().getcolors(1 << 20)), 12)
        for picture in (characters[0], characters[80]):
            image = picture.make()
            self.assertEqual(image.size, (256, 256))
            self.assertGreater(len(image.getcolors(1 << 20)), 40)
        monsters = list(self.game.pictures("monsters"))
        self.assertEqual(len(monsters), 143)
        image = next(p for p in monsters if p.name.endswith("Bite Bug")).make()
        self.assertEqual(max(image.size), 256)
        grounds = list(self.game.pictures("backgrounds"))
        self.assertEqual(len(grounds), 163)
        ground = grounds[1].make()
        self.assertEqual(ground.size, (480, 336))
        self.assertGreater(len(ground.getcolors(1 << 20)), 1000)
        battle = next(r for r in self.game.tables.rows("battles") if r.fields["scene"] == 1)
        self.assertEqual(of_game(self.game, "battles", battle).tobytes(), ground.tobytes())
        row = next(r for r in self.game.tables.rows("monsters") if r.name == "Bite Bug")
        self.assertEqual(of_game(self.game, "monsters", row).tobytes(), image.tobytes())
        self.assertGreater(len(image.getcolors(1 << 20)), 100)

    def test_the_menus(self):
        """Names of places, shops, refining, the SeeD tests and Information, from the menus' file and programs."""
        tables = self.game.tables
        counts = {key: len(tables.rows(key)) for key in OWN}
        self.assertEqual({k: counts[k] for k in ("item_uses", "shops", "weapon_parts", "refining", "places", "cards", "card_games", "seed_tests", "information", "dog_tricks", "new_game_characters", "new_game_gfs")},
                         {"item_uses": 198, "shops": 20, "weapon_parts": 33, "refining": 377, "places": 249, "cards": 110, "card_games": 146, "seed_tests": 300, "information": 425, "dog_tricks": 8, "new_game_characters": 8, "new_game_gfs": 16})
        for key in OWN:                                                                # no link leads nowhere
            for row in tables.rows(key):
                for name, table, i in row.links:
                    self.assertIsNotNone(tables.row(table, i), (key, row.id, name, table, i))
        potion = tables.row("item_uses", 1).fields
        self.assertEqual((potion["buy"], potion["sell"], potion["buy_with_haggle"], potion["sell_with_sell_high"]), (100, 50, 75, 75))
        self.assertEqual(tables.row("weapon_parts", 6).fields["parts"], "1 Adamantine, 4 Dragon Fang, 12 Pulse Ammo")
        self.assertEqual(tables.row("item_uses", 168).links[-1][1:], ("battles", 811))     # the Magical Lamp begins this battle
        self.assertIn("Diablos", tables.row("battles", 811).name)
        zell = tables.row("cards", 105)
        self.assertEqual((zell.name, zell.fields["level"], [zell.fields[k] for k in ("up", "down", "left", "right")]), ("Zell", 10, [8, "A", 6, 5]))
        test = [r.fields["right"] for r in tables.rows("seed_tests")[:3]]
        self.assertEqual(test, ["Yes", "No", "Yes"])
        hall = next(n for n, f in self.game.fields.items() if f.name == "bghall_1")
        self.assertIn(hall, [i for _n, _t, i in tables.row("places", self.game.menus.places_named(self.game.fields[hall])[0]).links])
        lines = [t for e in Ff8EventService(self.game).events(0, hall)["events"] for _o, _r, t, _l in e["scripts"]]
        self.assertTrue(any(t.endswith("B-Garden- Hall") for t in lines))
        self.assertEqual((tables.row("characters", 0).name, tables.row("gfs", 2).name, tables.row("other_items", 33).name), ("Squall", "Ifrit: Hell Fire", "Tent"))
        pictures = {p.key: p for p in self.game.pictures("interface")}
        self.assertEqual((sum(k.startswith("card") for k in pictures), sum(p.group == "Portraits" for p in pictures.values())), (111, 31))
        self.assertEqual((pictures["card105"].name, pictures["gf02"].make().size, pictures["card000"].make().size), ("Zell card", (32, 48), (64, 64)))
        self.assertEqual(of_game(self.game, "gfs", tables.row("gfs", 2)).tobytes(), pictures["gf02"].make().tobytes())

    def test_sound(self):
        songs = {s["number"]: s for s in self.game.songs}
        self.assertEqual((len(songs), len(self.game.samples)), (98, 6044 + 146))
        self.assertIn("the world map", songs[41]["where"])
        self.assertTrue(any("bggate_6" in place for place in songs[15]["where"]))
        self.assertEqual({songs[n]["make"]()[:4] for n in (0, 43, 45, 48)}, {b"MThd"})          # out of order, silent, and with tracks that follow another
        samples = {s["name"]: s for s in self.game.samples}
        self.assertEqual((samples["sample_set800_128"]["make"]()[:4], samples["sound146"]["make"]()[:4]), (b"RIFF", b"MThd"))
        hall = next(n for n, f in self.game.fields.items() if f.name == "bghall_1")
        self.assertIn("songs its scripts load: 15, 26, 40", self.game.notes(hall))

    def test_motions(self):
        from ffd.titles.ff8psx.pictures import GROUPS, actors
        listed = {group: actors(self.game, group) for group in GROUPS}
        self.assertEqual([len(listed[g]) for g in GROUPS], [44, 143, 40, 2629])
        everybody = {key: (name, actor) for rows in listed.values() for key, name, actor in rows}
        self.assertEqual(everybody["weapon06"][0], "Squall, Lion Heart")
        self.assertIn("Selphie", everybody["field064_05"][0])                # whose a shared body is, by the scripts
        for key in ("battle327", "weapon06", "monster093", "world00", "field064_00"):
            actor = everybody[key][1]
            frames = actor.motions()
            number = max(range(len(frames)), key=frames.__getitem__)
            fit = actor.fit(number, 200, 128)
            first, later = actor.draw(number, 0, 200, 128, fit), actor.draw(number, frames[number] // 2, 200, 128, fit)
            self.assertTrue(first.getbbox() and later.getbbox(), key)
            self.assertNotEqual(first.tobytes(), later.tobytes(), key)
        bare, armed = everybody["battle311"][1], everybody["weapon00"][1]
        self.assertEqual(bare.motions(), armed.motions())                    # the weapon moves with its owner
        self.assertEqual((bare.rate, everybody["field064_00"][1].rate), (15, 30))
        self.assertLessEqual(len(self.game.bodies), 12)

    def test_the_animation_page(self):
        import tkinter as tk
        from ffd.titles.ff8psx.motion_tab import MotionTab
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        try:
            root.withdraw()
            page = MotionTab(root, self.data)
            page.on_data_change()
            page.size.set("256")
            page.show("weapon00", 9)
            self.assertEqual((page.group.get(), page.count), ("The party in battle", 10))
            before = page._frame(0).tobytes()
            page._from = (0, page.turn.get(), 0, page._tilt)
            page._dragged(type("Event", (), {"x": 0, "y": 60}))              # down: seen from higher up
            self.assertEqual(page._tilt, 40)
            self.assertNotEqual(page._frame(0).tobytes(), before)
            page.show("field064_00")
            self.assertEqual(page.group.get(), "In the fields")
            page.destroy()
        finally:
            root.destroy()
            gc.collect()


@unittest.skipUnless(DISCS and all(Path(d).is_file() for d in DISCS), "the four discs of Final Fantasy VIII are not beside one another")
class FourDiscsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = FFData()
        cls.done, cls.failed = sources.add_all(cls.data, [DISCS[2], DISCS[0], DISCS[3], DISCS[1]])
        cls.game = game_of(cls.data, KEY)

    def test_they_are_one_game(self):
        self.assertEqual((len(self.done), self.failed, sorted(self.data.titles)), (4, [], [KEY, KEY + ":2", KEY + ":3", KEY + ":4"]))
        self.assertEqual((self.game.version, len(self.game.fields), len(self.game.field_numbers)), ("PlayStation, USA, discs 1, 2, 3, 4", 875, 873))
        self.assertIs(game_of(self.data, KEY), self.game)
        self.assertEqual(sum(len(f.texts) for f in self.game.fields.values()), 22513)

    def test_fields_of_later_discs(self):
        number = self.game.field_numbers[560]                              # stands on disc 4 alone
        self.assertGreater(number, 308)                                    # behind those of disc 1, which keep their places
        self.assertIn("on disc 4", self.game.notes(number)[0])
        self.assertIn("on discs 1, 2, 3", "".join(self.game.notes(n)[0] for n in list(self.game.fields)[:300]))
        plain, _tile = self.game.map_image(number)
        lit, _tile = self.game.map_image(number, ("particles",))
        self.assertEqual(plain.size, lit.size)
        self.assertNotEqual(plain.tobytes(), lit.tobytes())                # its torches burn on entering
        self.assertTrue(any("burning on entering: 0" in line for line in self.game.notes(number)))
        figures, _tile = self.game.map_image(number, ("figures", "particles", "floor"))
        self.assertEqual(figures.size, plain.size)
        ways = [e for n in self.game.fields for e in self.game.fields[n].ways()]
        self.assertEqual({w["field"] for w in ways if w["field"] >= 72 and self.game.leads_to(w["field"]) is None}, {980})

    def test_one_later_disc_is_enough(self):
        data = FFData()
        sources.add(data, DISCS[3])
        game = game_of(data, KEY)
        self.assertEqual((game.version, len(game.fields)), ("PlayStation, USA, disc 4", 195))
        self.assertEqual((len(game.monsters), len(game.battles)), (143, 1024))
        self.assertEqual(game.map_image(WORLD)[0].tobytes(), self.game.map_image(WORLD)[0].tobytes())      # the world is the same on every disc
        self.assertTrue(any("on none of the loaded discs" in game.line("exits", e) for e in game.objects(WORLD)["exits"]))

if __name__ == "__main__":
    unittest.main()
