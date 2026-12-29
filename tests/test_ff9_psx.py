"""Final Fantasy IX for PlayStation. The first tests need no game file. The retail tests read your own discs: set
``FF9_PSX_DISC`` to the first disc as a ``.chd`` (USA). The other three are found beside it when its name says ``(Disc 1)``."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ffd import titles
from ffd.browser.pictures import of_game
from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.titles.ff9psx.data import KEY, SQUARE, WORLD, game_of, one_line
from ffd.titles.ff9psx.scripts import Ff9AiService, Ff9EventService
from ffd.titles.ff9psx.tables import OWN, Ff9Tables
from ffd.titles.ffsentinel import load_json, tool

DISC = os.environ.get("FF9_PSX_DISC")
DISCS = [DISC.replace("(Disc 1)", f"(Disc {n})") for n in (1, 2, 3, 4)] if DISC and "(Disc 1)" in DISC else []


def colours(image) -> int:
    return len(image.getcolors(1 << 20))


class WithoutADiscTests(unittest.TestCase):
    def test_another_file_is_not_taken(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "game.chd"
            path.write_bytes(b"MComprHD" + bytes(4096))
            self.assertIsNone(titles.open_title(path))

    def test_the_discs_are_known_by_their_programs(self):
        for number, program in enumerate(("SLUS_012.51", "SLUS_012.95", "SLUS_012.96", "SLUS_012.97"), 1):
            self.assertEqual(titles.identify({program: 1, "FF9.IMG": 2, "SYSTEM.CNF": 3}), KEY + (f":{number}" if number > 1 else ""))
        self.assertNotEqual(titles.identify({"SLUS_012.51": 1}), KEY)

    def test_each_disc_has_its_own_field(self):
        third = mock.Mock(key=KEY + ":3", also=())
        self.assertTrue(titles.fits(KEY + ":3", third))
        self.assertFalse(titles.fits(KEY + ":2", third))
        self.assertFalse(titles.fits(KEY, third))
        card = next(c for c in sources.CARDS if c.edition == KEY)
        self.assertEqual(([f.key for f in card.chapters], card.heading, card.fields), ([KEY, KEY + ":2", KEY + ":3", KEY + ":4"], "Discs", ()))

    def test_the_tables_of_the_schema(self):
        tables = Ff9Tables()
        self.assertFalse(tables.available())
        schema = load_json("schemas/ff9_psx.json")["tables"]
        self.assertEqual(set(tables.specs), set(schema) | set(OWN))
        for key, table in schema.items():
            names = [f["name"] for f in table["fields"]]
            self.assertEqual(len(names), len(set(names)), key)
        with self.assertRaises(FileNotFoundError):
            tables.rows("things")

    def test_what_the_program_reckons(self):
        flow, cards = tool("ff9_flow"), tool("ff9_cards")
        self.assertEqual(-(-flow.bar(20) // flow.STEPS[1]) / flow.PICTURES, 640 / 60)       # a bar at the middle setting: 10.7 seconds
        self.assertEqual((cards.title(0), cards.title(1699), cards.title(1700)), (0, 30, 32))      # with every point the program names text 32, not the last title
        self.assertEqual(one_line("one\n two"), "one / two")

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
                self.assertTrue({"Maps", "Animation"} <= set(opened))
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


@unittest.skipUnless(DISC, "set FF9_PSX_DISC to the first disc of your Final Fantasy IX (.chd, USA)")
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
        counts = {key: len(tables.rows(key)) for key in tables.specs}
        self.assertEqual({key: counts[key] for key in OWN}, {"monsters": 121, "battles": 337, "fields": 222, "cards": 100, "card_players": 128, "card_hands": 64, "collectors": 32, "world_battles": 355, "buried": 33, "ways_of_travel": 11})
        self.assertEqual((counts["things"], counts["actions"], counts["support"], counts["synthesis"]), (256, 192, 64, 64))
        for key in tables.specs:                                                    # every row has a name, and no link leads nowhere
            for row in tables.rows(key):
                self.assertTrue(row.name, (key, row.id))
                for label, table, i in row.links:
                    self.assertIsNotNone(tables.row(table, i), (key, row.id, label, table, i))
        self.assertEqual((tables.name("things", 1), tables.name("base", 1), tables.name("actions", 1)), ("Dagger", "Vivi", "Cure"))
        ogre = next(r for r in tables.rows("battles") if r.name == "Ogre")
        self.assertIn("in 100", ogre.fields["groups"])
        self.assertTrue(tables.meaning("actions", "power") and tables.byte_map("things"))
        goblin = next(r for r in tables.rows("monsters") if r.name == "Goblin")
        self.assertTrue([i for _label, table, i in goblin.links if table == "battles"])
        self.assertIsNotNone(of_game(self.game, "monsters", goblin))
        self.assertEqual(of_game(self.game, "cards", tables.row("cards", 0)).size, (42, 51))

    def test_a_field(self):
        game = self.game
        self.assertEqual((len(game.map_numbers), game.place(WORLD), game.map_label(100)), (223, "The world", "100  Alexandria/Main Street"))
        plain, tile = game.map_image(100)
        self.assertEqual((tile, plain.size), (SQUARE, (320, 592)))
        people, floor = (game.map_image(100, (layer,))[0] for layer in ("figures", "floor"))
        self.assertEqual({people.size, floor.size}, {plain.size})
        self.assertEqual(len({plain.tobytes(), people.tobytes(), floor.tobytes()}), 3)
        self.assertIs(game.map_image(100)[0], plain)
        found = game.objects(100)
        self.assertEqual({kind: len(items) for kind, items in found.items()}, {"exits": 3, "triggers": 1, "people": 13, "chests": 1})
        self.assertEqual(sorted(e["map"] for e in found["exits"]), [101, 107, 114])
        self.assertTrue(game.line("people", found["people"][0]).startswith("entry 19: Vivi"))
        self.assertEqual(game.line("chests", found["chests"][0]), "Ticket")
        self.assertEqual(game.map_states(100), [(0, "new game (progress 0)")])
        cave = game.map_states(300)
        self.assertEqual([value for value, _label in cave][:3], [0, 2500, 2501])
        self.assertEqual({e["map"] for e in game.objects(300)["exits"]}, {301, WORLD})
        self.assertIn("songs its scripts name: 60", game.notes(300))
        for number in list(game.fields)[::9]:
            image, _tile = game.map_image(number, ("figures", "floor"))
            self.assertGreaterEqual(min(image.size), 64, number)
            for kind, items in game.objects(number).items():
                self.assertTrue(all(game.line(kind, item) for item in items), (number, kind))
            self.assertTrue(game.notes(number))

    def test_the_world_from_above(self):
        game = self.game
        states = game.map_states(WORLD)
        self.assertEqual((len(states), states[0]), (11, (1000, "the beginning (progress 1000)")))
        image, tile = game.map_image(WORLD)
        self.assertEqual((image.size, tile), ((960, 800), SQUARE))
        self.assertGreater(colours(image), 1000)
        later, _tile = game.map_image(WORLD, (), states[-1][0])                     # places that are laid waste and rise
        self.assertNotEqual(image.tobytes(), later.tobytes())
        found = game.objects(WORLD)
        self.assertEqual(len(found["exits"]), 22)
        for item in found["exits"]:
            self.assertRegex(game.line("exits", item), r"^place \d+: ")
            self.assertIn(item.get("map", WORLD), game.map_numbers)
        dug = {game.line("chests", item): (item["x"], item["y"]) for item in found["chests"]}
        self.assertEqual(len(dug), 33)
        first = "Chocograph 1, Streamside: Elixir x 2, Hi-Potion x 3, Ether x 4, Germinas Boots x 2"
        self.assertEqual(dug[first], (39.8, 38.5))
        self.assertTrue(all(0 < x < 60 and 0 < y < 50 for x, y in dug.values()))
        notes = "\n".join(game.notes(WORLD))
        self.assertIn("ground 0, mist: Python, Goblin (battle 358, 168); Mu (battle 362, 88)", notes)

    def test_scripts(self):
        service = Ff9EventService(self.game)
        places = service.maps()
        self.assertEqual(len([1 for group, _p, _n in places if not group]), 222)
        events = service.events(0, 100)["events"]
        self.assertTrue(events and all(e["scripts"] for e in events))
        packets = [p for e in events for p in service.packets(e["scripts"])]
        self.assertTrue({101, 107, 114} <= {key for p in packets for _label, kind, key in p.links if kind == "map"})
        person = self.game.objects(100)["people"][0]
        self.assertTrue(any(self.game.starts(person, e["summary"]) for e in events))
        world = next(n for group, _p, n in places if group == 1)
        self.assertTrue(service.events(1, world)["events"])
        ai = Ff9AiService(self.game)
        listed = ai.scripts(0)
        self.assertEqual(len(listed), 337)
        _info, lines = ai.listing(0, listed[0][0])
        self.assertTrue(lines and lines[0].label.startswith("entry 0, the battle itself"))

    def test_texts_and_pictures(self):
        texts = {label: make() for label, make in self.game.texts().items()}
        self.assertEqual((len(texts["Dialogue of the fields"]), len(texts["Menus and small games"]), len(texts["Things"])), (7260, 712, 256))
        characters = list(self.game.pictures("characters"))
        self.assertEqual((len(characters), len({p.key for p in characters})), (341, 341))
        self.assertEqual([p.name for p in characters[:3]], ["Zidane", "Vivi", "Steiner"])
        self.assertEqual(len(list(self.game.pictures("monsters"))), 101)
        grounds = [p for p in self.game.pictures("backgrounds") if p.key.startswith("ground")]
        self.assertEqual(len(grounds) + 337, 488)
        interface = list(self.game.pictures("interface"))
        self.assertEqual((sum(p.key.startswith("card") for p in interface), interface[0].name, interface[0].make().size), (100, "Goblin card", (42, 51)))
        for picture in (characters[0], characters[60], grounds[0], interface[3]):
            self.assertGreater(colours(picture.make()), 40, picture.name)
        self.assertEqual(grounds[0].make().size, (640, 448))

    def test_sound(self):
        songs = {s["number"]: s for s in self.game.songs}
        self.assertEqual(songs[60]["make"]()[:4], b"MThd")
        self.assertTrue(any("Ice Cavern" in place for place in songs[60]["where"]))
        kinds = {s["name"][:4]: s for s in self.game.samples}
        self.assertTrue({s["make"]()[:4] for s in kinds.values()} <= {b"RIFF", b"MThd"})
        self.assertGreater(len(self.game.samples), 16000)

    def test_motions(self):
        from ffd.titles.ff9psx.pictures import GROUPS, KEPT, actors
        listed = {group: actors(self.game, group) for group in GROUPS}
        self.assertEqual([len(listed[g]) for g in GROUPS], [33, 101, 17, 791])
        for group, rate in zip(GROUPS, (15, 15, 20, 30)):                           # how often each program goes round in a second
            for key, name, actor in listed[group][::40]:
                self.assertEqual(actor.rate, rate, name)
                frames = actor.motions()
                number = max(range(len(frames)), key=frames.__getitem__)
                self.assertTrue(actor.draw(number, frames[number] // 2, 200, 128, actor.fit(number, 200, 128)).getbbox(), key)
        zidane = listed[GROUPS[0]][0][2]
        self.assertGreater(len(zidane.motions()), 30)
        self.assertNotEqual(zidane.draw(0, 0, 200, 128).tobytes(), zidane.draw(1, 3, 200, 128).tobytes())
        self.assertLessEqual(len(self.game.bodies), KEPT)

    def test_the_animation_page(self):
        import tkinter as tk
        from ffd.titles.ff9psx.motion_tab import MotionTab
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        try:
            root.withdraw()
            page = MotionTab(root, self.data)
            page.on_data_change()
            page.size.set("256")
            page.show("party00", 0)
            self.assertEqual((page.group.get(), page.count), ("The party in battle", 15))
            self.assertTrue(page._frame(0).getbbox())
            page.show(next(k for k, *_ in page.rows) if getattr(page, "rows", None) else "party00")
            page.destroy()
        finally:
            root.destroy()
            gc.collect()


@unittest.skipUnless(DISCS and all(Path(d).is_file() for d in DISCS), "the four discs of Final Fantasy IX are not beside one another")
class FourDiscsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = FFData()
        cls.done, cls.failed = sources.add_all(cls.data, [DISCS[2], DISCS[0], DISCS[3], DISCS[1]])
        cls.game = game_of(cls.data, KEY)

    def test_they_are_one_game(self):
        self.assertEqual((len(self.done), self.failed, sorted(self.data.titles)), (4, [], [KEY, KEY + ":2", KEY + ":3", KEY + ":4"]))
        game = self.game
        self.assertEqual((game.version, len(game.fields), len(game.battles), len(game.monsters), len(game.songs)), ("PlayStation, USA, discs 1, 2, 3, 4", 818, 562, 226, 113))
        self.assertEqual({kind: len(list(game.pictures(kind))) for kind in ("characters", "monsters", "backgrounds", "interface")}, {"characters": 480, "monsters": 182, "backgrounds": 740, "interface": 135})
        self.assertTrue(all(game.tables.row(table, i) is not None for key in game.tables.specs for row in game.tables.rows(key) for _label, table, i in row.links))

    def test_the_last_disc_has_another_world(self):
        states = self.game.map_states(WORLD)
        self.assertEqual([value for value, _label in states][-2:], [11090, 11091])
        self.assertNotEqual(self.game.map_image(WORLD, (), 10700)[0].tobytes(), self.game.map_image(WORLD, (), 11090)[0].tobytes())
        self.assertEqual(self.game.notes(300)[0], "on discs 1, 2, 3")

    def test_one_later_disc_is_enough(self):
        data = FFData()
        sources.add(data, DISCS[3])
        game = game_of(data, KEY)
        self.assertEqual((game.version, len(game.fields), len(game.battles)), ("PlayStation, USA, disc 4", 215, 356))
        self.assertEqual([value for value, _label in game.map_states(WORLD)], [11090, 11091])
        self.assertTrue(all("map" in e for e in game.objects(WORLD)["exits"]))      # the last world leads only to fields of its own disc
        self.assertTrue(any("none of the loaded discs" in game.line("exits", e) for e in game.objects(2508)["exits"]))


if __name__ == "__main__":
    unittest.main()
