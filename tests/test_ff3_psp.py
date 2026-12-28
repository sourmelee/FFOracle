"""Final Fantasy III for PSP. The first tests need no game file. The retail tests read your own disc: set ``FF3_PSP_DISC`` to its file (``.chd``, USA) and,
for the comparison, ``FF3_NDS_CARTRIDGE`` to your cartridge for Nintendo DS (``.nds``, USA)."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ffd import titles
from ffd.comparison.editions import FF3, Comparison, CountedLine, sides
from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.gui_core import editions, registry
from ffd.titles.ff3psp.data import KEY, LISTS, game_of
from ffd.titles.ffsentinel import load_json

DISC, CARTRIDGE = os.environ.get("FF3_PSP_DISC"), os.environ.get("FF3_NDS_CARTRIDGE")


def _app():
    import tkinter as tk
    from ffd.gui_core import app as module
    with mock.patch.object(module, "load_config", dict), mock.patch.object(module, "save_config", lambda _c: None), \
            mock.patch.object(module, "get_last_project", lambda: None):
        try:
            return module.FFDApp()
        except tk.TclError as exc:
            raise unittest.SkipTest(str(exc))


def _open_all(test, load=None):
    """Every page of the edition, opened once; the errors its window met."""
    app = _app()
    test.addCleanup(gc.collect)
    errors, pages = [], {}
    app.report_callback_exception = lambda *e: errors.append(e[1])
    try:
        app.withdraw()
        if load:
            sources.add(app.data, load)
        edition = editions.BY_KEY[KEY]
        app.choose_edition(edition)
        for view in registry.visible(edition, False):
            for page in view.pages_for(edition.family):
                pages[page.label] = app.open_view(page.cls)
                test.assertIsInstance(pages[page.label], page.cls, page.target)
                app.update()
        test.assertEqual(errors, [])
        return {k: (len(v.tree.get_children()) if k == "Text" else None) for k, v in pages.items()}
    finally:
        app.destroy()
        del app, pages
        gc.collect()


class WithoutADiscTests(unittest.TestCase):
    def test_the_lists_of_the_schema_are_named(self):
        self.assertEqual(list(LISTS), load_json("data/ff3_psp.json")["messages"])

    def test_the_edition_and_its_card(self):
        edition = editions.BY_KEY[KEY]
        self.assertEqual((edition.game, edition.family), ("Final Fantasy III", "ff3psp"))
        self.assertEqual([(f.kind, f.key) for card in sources.CARDS if card.edition == KEY for f in card.fields], [("title", KEY)])
        shown = {v.key: [p.label for p in v.pages_for(edition.family)] for v in registry.visible(edition, False)}
        self.assertEqual({k: shown[k] for k in ("maps", "scripts", "gallery", "data", "text", "music")},
                         {"maps": ["Maps"], "scripts": ["Scripts"], "gallery": ["Characters", "Tilesets", "Backgrounds", "Battle effects", "Interface"], "data": ["Browser"], "text": ["Text"], "music": ["Music"]})
        self.assertIn("compare", shown)
        self.assertFalse({"battle", "saved-games"} & set(shown))

    def test_lines_whose_places_moved_are_the_same(self):
        a, b, c = CountedLine("  L12 call kind=2 global_10"), CountedLine("   L9 call kind=2 global_11"), CountedLine("   L9 call kind=0 part_3")
        self.assertEqual(a.said, b.said)
        self.assertNotEqual(a.said, c.said)

    def test_pages_without_files(self):
        _open_all(self)


@unittest.skipUnless(DISC, "set FF3_PSP_DISC to your disc of Final Fantasy III for PSP (.chd, USA)")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = FFData()
        sources.add(cls.data, DISC)
        cls.game = game_of(cls.data, KEY)

    def test_the_disc_is_known(self):
        title = titles.open_title(DISC)
        self.assertEqual((title.key, title.version, self.game.version, self.game.fingerprint), (KEY, "USA", "PSP, USA", "ff3psp-1:ULUS10566"))

    def test_tables_and_texts(self):
        tables, texts = self.game.tables, self.game.texts()
        for key in tables.specs:
            for row in tables.rows(key):
                for label, table, number in row.links:
                    self.assertIsNotNone(tables.row(table, number), (key, row.id, label))
        self.assertEqual((len(tables.rows("monster_parameter")), len(tables.rows("shops"))), (255, 65))
        self.assertEqual([len(make()) for make in list(texts.values())[:9]], [407, 968, 654, 32, 8, 40, 2160, 203, 269])
        self.assertEqual([texts[k]()[0][0] for k in ("battle: battle", "battle, French", "battle, Spanish")], [["Attack"], ["Attaque"], ["Atacar"]])

    def test_maps_and_scripts(self):
        from ffd.titles.ff3psp.scripts import Ff3PspEventService
        game, number = self.game, {name: n for n, name in self.game.plans.names.items()}
        self.assertEqual((len(game.map_numbers), game.place(number["t01_01"])), (354, "t01_01  Ur"))
        for name in ("t01_01", "f01_01", "f04_01", "s01_01"):
            self.assertTrue(game.map_image(number[name], ("names",))[0].getbbox(), name)
            self.assertTrue(game.notes(number[name]))
        events = Ff3PspEventService(game)
        self.assertEqual((len(events.maps()), len(events.events(1, 0)["events"])), (355, 20))
        lines = [text for event in events.events(0, number["d01_03"])["events"] for _op, text, _links in event["scripts"]]
        self.assertTrue(any("picture_load name=ope_00 layer=5" in text for text in lines))

    def test_pictures(self):
        shown = {kind: list(self.game.pictures(kind)) for kind in ("characters", "monsters", "tilesets", "backgrounds", "effects", "interface")}
        self.assertEqual({k: len(v) for k, v in shown.items()}, {"characters": 93, "monsters": 0, "tilesets": 1701, "backgrounds": 208, "effects": 837, "interface": 141})
        for kind, all_ in shown.items():
            self.assertEqual(len({p.key for p in all_}), len(all_), kind)
        scenes = {p.key: p for p in shown["backgrounds"]}
        self.assertEqual((scenes["g_001"].name, scenes["g_014"].name, scenes["mastercard_002"].name), ("Ninja (1990)", "not in the gallery", "Onion Knight"))
        self.assertEqual((scenes["mastercard_002"].make().size, shown["characters"][1].make().size), ((480, 272), (56, 56)))
        panel = next(p for p in shown["interface"] if p.key == "menu_000_main_piece_00").make()
        self.assertEqual((panel.size, panel.getbbox()), ((480, 272), (0, 0, 480, 272)))
        page, key = self.game.picture_of("magic", self.game.tables.row("magic", 4101))
        self.assertIn(key, {p.key for p in shown[page]})

    def test_songs_and_sounds(self):
        game = self.game
        self.assertEqual((len(game.songs), len(game.samples)), (118, 401))
        self.assertEqual((game.songs[22]["title"], game.songs[81]["title"], game.songs[22]["where"][0]), ("Hometown of Ur", "Hometown of Ur, Famicom", "Ur"))
        self.assertEqual((game.songs[0]["make"]()[:4], game.samples[0]["make"]()[:4]), (b"RIFF", b"RIFF"))

    def test_export(self):
        from ffd.titles.ff3psp import export
        with tempfile.TemporaryDirectory() as folder:
            count = export.export(self.game, Path(folder), ["tables", "text"], lambda _line: None)
            self.assertEqual(count, len([p for p in Path(folder).rglob("*") if p.is_file()]))
            self.assertTrue((Path(folder) / "text" / "french" / "battle.csv").is_file())

    def test_the_pages(self):
        self.assertEqual(_open_all(self, DISC)["Text"], 407)

    @unittest.skipUnless(CARTRIDGE, "set FF3_NDS_CARTRIDGE to compare the two")
    def test_beside_the_cartridge(self):
        from ffd.titles.ff3nds.data import game_of as cartridge
        data = FFData()
        sources.add(data, CARTRIDGE)
        self.assertEqual(cartridge(data, "ff3-nds").songs[22]["title"], "")
        sources.add(data, DISC)
        self.assertEqual(cartridge(data, "ff3-nds").songs[22]["title"], "Hometown of Ur (title from the PSP disc)")
        a, b = (side for side in sides(data) if side.game == FF3)
        found = Comparison(a, b)
        states = lambda table: {found.check_row(table, p).state for p in found.table(table)}
        self.assertEqual((states("monster_parameter"), states("weapons")), ({"same"}, {"same"}))
        self.assertEqual([p.a for p in found.table("monster_offset") if found.check_row("monster_offset", p).state == "different"], [204, 217])
        self.assertEqual(set(a.texts()), set(b.texts()))
        self.assertEqual(set(a.event_maps()) - set(b.event_maps()), {"debug01", "new_talk_01"})
