"""The Data Browser page shared by all games, whole poses instead of rows of tiles, and names for pictures."""
import gc
import os
import unittest
from types import SimpleNamespace

from PIL import Image

from ffd.browser import pictures, tab as browser
from ffd.services.tables import DataContext, Row, TableSpec
from ffd.titles.ffsentinel import picture_names, tool


class Labels(unittest.TestCase):
    def test_field_keys_read_as_words(self):
        for key, title in (("magic_defence", "Magic defence"), ("max_hp", "Max HP"), ("str_pct", "Strength %"), ("id", "ID"), ("elem_weak", "Element weak")):
            self.assertEqual(browser._title(key), title)

    def test_tables_lose_their_place_in_the_file(self):
        self.assertEqual(browser._table_name("Items (section 5)"), "Items")
        self.assertEqual(browser._table_name("Mix (Chemist) (section 15)"), "Mix (Chemist)")
        self.assertEqual(browser._table_name("Set battles (events, chests)"), "Set battles (events, chests)")

    def test_removed_and_empty_records_say_so(self):
        self.assertEqual([browser._name(Row(0, n)) for n in ("削除", "-", "", "Knife")], ["(removed)", "(empty)", "(no name)", "Knife"])

    def test_thumbnail_grows_by_whole_numbers(self):
        image = Image.new("RGBA", (64, 64))
        image.paste((255, 0, 0, 255), (10, 10, 26, 34))
        self.assertEqual(browser.thumbnail(image).size, (64, 96))
        self.assertIsNone(browser.thumbnail(Image.new("RGBA", (8, 8))))


class Names(unittest.TestCase):
    def test_every_picture_has_one(self):
        ff5, android, ff6 = (picture_names(k) for k in ("ff5", "ff5_android", "ff6"))
        self.assertEqual(set(ff5["field_sprites"]), {f"{i:02X}" for i in range(0x69)})
        self.assertEqual((len(ff5["backgrounds"]), len(android["backgrounds"]), len(ff6["backgrounds"])), (34, 34, 56))
        self.assertEqual(set(ff6["field_sprites"]), {str(i) for i in range(14, 165)})
        for group in (ff5, android, ff6, picture_names("ffd")):
            for kind, names in group.items():
                if isinstance(names, dict):
                    self.assertTrue(all(isinstance(v, str) and v.strip() for v in names.values()), kind)


class Poses(unittest.TestCase):
    """A made-up cartridge: tile n is filled with colour n % 15 + 1."""

    def rom(self):
        media = tool("ff5_snes_media")
        b = bytearray(0x20000)
        figure = type("Made", (media.Figures,), {"POSES": 0x100, "FIELD_POSES": 0x1000})()
        for pose in range(11):
            b[0x100 + 6 * pose:0x106 + 6 * pose] = bytes([0, 1, 2, 3, 40 + pose % 4, 5])       # one head for all
        b[0x100 + 66:0x100 + 72] = bytes(range(48, 54))
        for pose in range(64):
            b[0x1000 + 16 * pose:0x1010 + 16 * pose] = bytes([0, 252, 4, 0, 8, 252, 5, 0, 0, 4, 6, 0, 8, 4, 7, 0])
        b[0x1000 + 16 * 5:0x1010 + 16 * 5] = bytes([0, 252, 5, 0x40, 8, 252, 4, 0x40, 0, 4, 7, 0x40, 8, 4, 6, 0x40])       # the mirror image
        b[0x1000 + 16 * 6 + 2] = 9
        figure.b = bytes(b)
        figure.party_tiles = lambda who, job: [[bytes([n % 15 + 1]) * 8] * 8 for n in range(54)]
        figure.party_palette = lambda who, job: [(0, 0, 0)] * 16
        return figure

    def test_shared_tiles_are_drawn_in_every_pose(self):
        canvas, _palette = self.rom().character(0, 0)
        self.assertEqual((canvas.w, canvas.h), (200, 24))
        self.assertEqual([canvas.rows[0][16 * n] for n in range(11)], [1] * 11)
        self.assertEqual([canvas.rows[8][176 + 8 * n] for n in range(3)], [n % 15 + 1 for n in (48, 49, 50)])           # lies below the middle
        self.assertEqual(canvas.rows[0][176], 0)

    def test_equal_and_mirrored_field_poses_are_left_out(self):
        self.assertEqual(len(self.rom().field_poses()), 2)


class Thumbnails(unittest.TestCase):
    def test_the_first_figure_of_a_sheet(self):
        from ffd.services.graphics import first_figure
        row = Image.new("RGBA", (200, 24))
        row.paste((9, 9, 9, 255), (1, 1, 199, 24))                    # poses that touch
        self.assertEqual(first_figure(row).size, (15, 23))
        grid = Image.new("RGBA", (512, 512))
        for x in range(0, 512, 64):
            grid.paste((9, 9, 9, 255), (x + 10, 12, x + 40, 60))
        self.assertEqual(first_figure(grid).size, (30, 48))
        face = Image.new("RGBA", (40, 40), (1, 2, 3, 255))
        self.assertIs(first_figure(face), face)


class Page(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: (self.__dict__.pop("root", None), gc.collect()))  # runs last: Tk freed later, on another test's worker thread, aborts Python
        try:
            import tkinter as tk
            self.root = tk.Tk()
        except Exception:
            self.skipTest("no display")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def page(self):
        rows = {"items": [Row(0, "-"), Row(1, "Knife", "ナイフ", "A blade", b"\x01\x50", {"item_type": 1, "price": 80})],
                "monsters": [Row(0, "Goblin", fields={"level": 1}, links=[("drops", "items", 1)])]}

        class Tables(DataContext):
            def __init__(self):
                self._rows, self.files = {}, {}
                self.specs = {"items": TableSpec("items", "Items (section 5)", ["price"]), "monsters": TableSpec("monsters", "Monsters", ["level"])}

            def available(self):
                return True

            def rows(self, key):
                return self._rows.setdefault(key, rows[key])

            def row(self, key, rid):
                return next((r for r in rows[key] if r.id == rid), None)

            byte_map = lambda self, key: {"item_type": [0], "price": [1]} if key == "items" else {}
            unread_bytes = lambda self, key: []
            meaning = lambda self, key, name: f"about {name}"
            engine_view = lambda self, key, row: []

        class View(browser.DataBrowserTab):
            PLATFORM_CHOICE = None
            HAS_CALC = HAS_RAW_FOLDER = False
            _build_source = lambda self, top: None
            _make_context = lambda self: Tables()
            record_picture = lambda self, table, row: Image.new("RGBA", (8, 8), (255, 0, 0, 255))
        return View(self.root, SimpleNamespace(add_listener=lambda _f: None, remove_listener=lambda _f: None))

    def settle(self, view):
        import time
        end = time.time() + 5
        while time.time() < end and len(view.ctx._rows) < 2:
            self.root.update()
            time.sleep(0.02)
        for _ in range(25):
            self.root.update()
            time.sleep(0.02)

    def test_the_first_named_record_is_shown_with_its_links(self):
        view = self.page()
        self.settle(view)
        self.assertEqual([view.tables.item(i, "text") for i in view.tables.get_children()], ["Items", "Monsters"])
        self.assertEqual(view.tree.selection(), ("1",))
        self.assertEqual(view.title.cget("text"), "Knife")
        self.assertIn("ナイフ", view.subtitle.cget("text"))
        self.assertIsNotNone(view._photo)
        self.assertEqual([view.links.item(i, "values")[0] for i in view.links.get_children()], ["Monsters 0: Goblin"])       # read in the background
        view.ftree.selection_set("f:price")
        self.root.update()
        self.assertEqual(view.meaning.cget("text"), "about price")
        view.tables.selection_set("monsters")
        self.settle(view)
        self.assertEqual(view.title.cget("text"), "Goblin")


ANDROID5 = os.environ.get("FF5_ANDROID_OBB")


@unittest.skipUnless(ANDROID5, "set FF5_ANDROID_OBB")
class RetailAndroidFive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ffd.data.ffdata import FFData
        from ffd.titles import open_title
        from ffd.titles.ff5.pictures import Ff5Pictures
        cls.data = FFData()
        title = open_title(ANDROID5)
        cls.data.titles[title.key] = title
        cls.catalog = Ff5Pictures(cls.data)

    def identity(self, kind, *names):
        assets = self.catalog.build(kind)
        return [assets[f"{n}.dat"].metadata["identity"] for n in names]

    def test_figures_name_member_and_job(self):
        self.assertEqual(self.identity("characters", "svchr1_1_1", "svchr2_0_1", "svchr10_0_1", "svchr11_0_1", "svchr15_0_1", "svchr24_4_1", "svchr39_3_1", "face13_0"),
                         ["Lenna, Frog", "Bartz, Mini", "Bartz, Freelancer", "Lenna, Freelancer", "Bartz, Knight", "Krile, White Mage", "Faris, Mime", "Boko"])

    def test_every_weapon_names_a_picture(self):
        from ffd.titles.ff5.data import game_of
        game = game_of(self.data)
        found = [pictures.ff5_android(game.files, "items", r) is not None for r in game.tables.rows("items") if r.fields["attack_effect"]]
        self.assertEqual((len(found), all(found)), (117, True))
        self.assertEqual(self.identity("effects", "efcimg0_10_0", "efcimg0_7_0"), ["Flametongue", "Blood Sword"])


if __name__ == "__main__":
    unittest.main()
