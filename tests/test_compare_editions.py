"""Compare page: matching of records, texts, scripts and pictures of two editions. Set FF5_SNES_ROM and FF5_GBA_ROM, or
FF6_SNES_ROM and FF6_SNES_USA_ROM, for the checks on real files."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

from ffd.comparison import editions as E
from ffd.comparison import matching as M
from ffd.comparison.matching import DIFFERENT, ONLY_A, ONLY_B, RECOLOURED, RENAMED, SAME, SIZE, WORDING, Line
from ffd.data.ffdata import FFData
from ffd.services.scripts import EventPacket
from ffd.services.tables import Row


class MatchingTests(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(M.by_number([1, 2, 4], [0, 1, 2, 3, 4, 9]), [(None, 0), (1, 1), (2, 2), (None, 3), (4, 4), (None, 9)])
        self.assertEqual(M.by_number([10, 11], [1, 5], lambda k: k - 10), [(10, None), (11, 1), (None, 5)])

    def test_names_in_any_language_and_order(self):
        a = [(1, ("Goblin",)), (2, ("Goblin",)), (3, ("Bat x2, Goblin",)), (4, ("",))]
        b = [(7, ("ゴブリン", "goblin")), (8, ("コウモリ", "Goblin, Bat x2")), (9, ("ゴブリン", "Goblin"))]
        self.assertEqual(M.by_name(a, b), [(1, 7), (2, 9), (3, 8), (4, None)])

    def test_texts_between_two_equal_ones_belong_together(self):
        self.assertEqual(M.by_text(["a", "old", "b", "x"], ["", "a", "new", "b", "y", "z"]),
                         [(0, 1), (1, 2), (2, 3), (3, None), (None, 4), (None, 5)])

    def test_a_coarser_form_pairs_what_changed(self):
        a, b = ["x 1", "y 1", "z 1"], ["y 2", "n", "x 1"]
        self.assertEqual(M.by_text(a, b, ([t[0] for t in a], [t[0] for t in b])), [(0, 2), (1, 0), (2, None), (None, 1)])

    def test_marks_in_texts(self):
        a, b = "The old man said", "The young man said so"
        left, right = M.text_spans(a, b)
        self.assertEqual([a[i:j] for i, j in left], ["old"])
        self.assertEqual("".join(b[i:j] for i, j in right), "young so")

    def test_a_number_of_another_record_is_followed(self):
        names = ({5: "Potion", 6: "Tent"}, {1: "Potion", 6: "Ether"})
        common = lambda side, table, n: {(0, 5): "p", (1, 1): "p"}.get((side, n), (side, n))
        compare = M.RowCompare(common, lambda side, _t, n: names[side].get(n, ""))
        a = {"drop": 5, "hp": 10, "text": "holds Potion x2", "old": 1}, [("drop", "items", 5)]
        b = {"drop": 1, "hp": 12, "text": "holds Potion x2", "new": 1}, [("drop", "items", 1)]
        self.assertEqual({f.name: f.state for f in compare.fields(a, b)}, {"drop": SAME, "hp": DIFFERENT, "text": SAME, "old": ONLY_A, "new": ONLY_B})
        self.assertEqual(M.RowCompare().value("drop", 6, 6, [("drop", "items", 6)], []), DIFFERENT)      # here a record, there a number

    def test_renamed_records_in_a_text_are_only_other_words(self):
        compare = M.RowCompare(name=lambda side, _t, n: ("Bolt 2", "Thundara")[side])
        self.assertEqual(compare.value("teaches", ["Bolt 2 x5"], ["Thundara x5"], [("a", "magic", 3)], [("a", "magic", 3)]), WORDING)
        self.assertEqual(compare.value("teaches", ["Bolt 2 x5"], ["Thundara x6"], [("a", "magic", 3)], [("a", "magic", 3)]), DIFFERENT)


class ScriptTests(unittest.TestCase):
    A = [Line("event 0: person at 3,4, 2 commands", "event", True), Line('says 5 "Hello "you" 2"', 1, ids=(("dialogue", 5),), bare='says @ "Hello"'),
         Line("waits 10", 2), Line("calls CA+01234", 3)]

    def test_words_and_addresses_do_not_count(self):
        b = [Line("event 3: person at 3,4, 3 commands", "event", True), Line('says 5 "Salut 7"', 1, ids=(("dialogue", 5),), bare='says @ "Salut 7"'),
             Line("waits 20", 2), Line("heals", 9), Line("calls CA+0FFFF", 3)]
        rows = M.align(self.A, b)
        self.assertEqual(rows, [(0, 0, SAME), (1, 1, WORDING), (2, 2, DIFFERENT), (None, 3, ONLY_B), (3, 4, SAME)])
        self.assertEqual(M.script_state(rows), (DIFFERENT, 2))
        self.assertEqual(M.align(self.A, b, commands=True)[2], (2, 2, WORDING))

    def test_a_new_event_does_not_shift_the_others(self):
        person, trigger = Line("event 0: person at 1,1", "event", True), Line("event 0: trigger at 5,5", "event", True)
        moved = Line("event 1: trigger at 5,5", "event", True)
        self.assertEqual(M.align([trigger], [person, moved]), [(None, 0, ONLY_B), (0, 1, SAME)])

    def test_byte_code_decides_where_it_is_shared(self):
        self.assertEqual(M.align([Line("casts Fire", raw="01ff")], [Line("wirkt Feuer", raw="01ff")]), [(0, 0, WORDING)])


class PictureTests(unittest.TestCase):
    @staticmethod
    def picture(colours, size=(4, 4), at=(0, 0)):
        image = Image.new("RGBA", size)
        for i, c in enumerate(colours):
            image.putpixel((at[0] + i % 2, at[1] + i // 2), (*c, 255))
        return image

    def test_states(self):
        red, blue, green = (200, 0, 0), (0, 0, 200), (0, 200, 0)
        a = self.picture([red, blue, blue, red])
        self.assertEqual(M.picture_state(a, a.copy()), (SAME, 0))
        self.assertEqual(M.picture_state(a, self.picture([green, red, red, green])), (RECOLOURED, 0))
        self.assertEqual(M.picture_state(a, self.picture([red, blue, blue, red], (8, 6), (3, 2))), (SAME, 0))         # empty space around it
        self.assertEqual(M.picture_state(a, a.resize((8, 8), Image.Resampling.NEAREST)), (SIZE, 0))
        self.assertEqual(M.picture_state(a, self.picture([red] * 4, (4, 4)))[0], DIFFERENT)
        self.assertEqual(M.picture_state(a, Image.new("RGBA", (5, 7), "white")), (SIZE, 0))

    def test_tiles_have_palettes_of_their_own(self):
        """Two squares: in the first one colour becomes two, in the second two become one; no colour stands for one other."""
        def tile(image, x, colours):
            for i in range(64):
                image.putpixel((x + i % 8, i // 8), (*colours[i % 5 % len(colours)], 255))
        a, b = (Image.new("RGBA", (24, 8), (0, 0, 0, 255)) for _ in range(2))
        c = [(20 * k + 15, 0, 0) for k in range(5)]
        d = [(0, 20 * k + 15, 0) for k in range(5)]
        tile(a, 0, [c[0], c[1], c[0], c[2]])
        tile(b, 0, [d[0], d[1], d[3], d[2]])
        tile(a, 8, [c[1], c[2], c[3], c[4]])
        tile(b, 8, [d[1], d[2], d[2], d[4]])
        tile(b, 16, [(0, 0, 9)])
        self.assertEqual(M.picture_state(a, b)[0], DIFFERENT)
        self.assertEqual(M.picture_state(a, b, True), (RECOLOURED, 0))
        for i in range(4):
            b.putpixel((3, i), (*d[4], 255))                                          # a real change stays
        self.assertEqual(M.picture_state(a, b, True)[0], DIFFERENT)

    def test_the_difference_is_marked(self):
        a = self.picture([(9, 9, 9), (200, 0, 0), (9, 9, 9), (9, 9, 9)])
        b = self.picture([(9, 9, 9), (9, 9, 9), (9, 9, 9), (9, 9, 9)])
        marked = M.difference(a, b)
        self.assertEqual([marked.getpixel((x, y)) == (255, 0, 255) for x, y in ((0, 0), (1, 0))], [False, True])
        self.assertIsNone(M.difference(a, Image.new("RGBA", (5, 7), "white")))


class FakeEvents:
    def __init__(self, scripts):
        self.scripts = scripts

    def maps(self):
        return [(0, 0, n) for n in self.scripts]

    def map_label(self, _group, _pack, number):
        return f"map {number}"

    def events(self, _group, number):
        return {"events": [{"summary": "person", "scripts": self.scripts[number]}]}

    def packets(self, script):
        return [EventPacket(i, op, b"", text, links) for i, (op, text, links) in enumerate(script)]


class FakeSide(E.Side):
    game, numbers, event_code, event_operands = "Fake", "fake", "fake", "fake"

    def __init__(self, key, tables, texts, scripts, pictures=(), language="en"):
        super().__init__(key, key.upper())
        self.language, self.languages = language, (language,)
        self.tables = SimpleNamespace(specs={k: SimpleNamespace(label=k.capitalize()) for k in tables}, rows=lambda k: tables[k])
        self._texts, self.events, self._pictures = texts, FakeEvents(scripts), dict(pictures)
        self.battle = None

    def texts(self):
        return {k: lambda v=v: [[[t]] for t in v] for k, v in self._texts.items()}

    def pictures(self, kind):
        return {k: E.Shown(k, lambda c=c: Image.new("RGBA", (2, 2), c)) for k, c in self._pictures.items()} if kind == "monsters" else {}


def two_sides():
    items = lambda *names: [Row(i, n, fields={"price": 10 * i}) for i, n in enumerate(names)]
    monsters = lambda hp, drop: [Row(0, "Bat", fields={"hp": hp, "drop": drop}, links=[("drop", "items", drop)])]
    a = FakeSide("a", {"items": items("Dirk", "Tonic"), "monsters": monsters(5, 1), "old": items("x")}, {"Dialogue": ["Hi!", "", "Bye"]},
                 {1: [(1, "waits 5", [])], 2: [(4, "ends", [])]}, {"m0": "red"})
    b = FakeSide("b", {"items": items("Dagger", "Tonic", "Ether"), "monsters": monsters(7, 1)}, {"Dialogue": ["Hi !", "new", "Farewell"]},
                 {1: [(1, "waits 6", [])], 3: []}, {"m0": "blue", "m1": "red"})
    return a, b


class ComparisonTests(unittest.TestCase):
    def test_every_list_is_compared(self):
        c = E.Comparison(*two_sides())
        self.assertEqual(c.parts(), ["tables", "texts", "scripts", "pictures", "maps"])
        self.assertEqual(c.single_tables(), [("Old", ONLY_A)])
        found = {label: {k: n for k, n in E.tally([check(p) for p in make()]).items() if n} for _part, _key, label, make, check in c.sections()}
        self.assertEqual(found["Items"], {SAME: 1, RENAMED: 1, ONLY_B: 1})
        self.assertEqual(found["Monsters"], {RECOLOURED: 1, ONLY_B: 1})               # the last list of this label: pictures
        self.assertEqual(found["Dialogue"], {WORDING: 1, DIFFERENT: 1, ONLY_B: 1})
        self.assertEqual(found["Events of the maps"], {DIFFERENT: 1, ONLY_A: 1, ONLY_B: 1})
        pair = c.table("monsters")[0]
        self.assertEqual((c.check_row("monsters", pair).state, pair.count), (DIFFERENT, 1))
        self.assertEqual([p.b for p in c.table("items", named=True)], [None, 1, 0, 2])

    def test_other_games_are_refused(self):
        a, b = two_sides()
        b.game = "Another"
        self.assertRaises(ValueError, E.Comparison, a, b)

    def test_the_differences_are_written(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(E.write_differences(E.Comparison(*two_sides()), folder, log=lambda _line: None), 5)
            names = sorted(str(p.relative_to(folder)).replace(os.sep, "/") for p in Path(folder).rglob("*.*"))
            self.assertEqual(names, ["overview.csv", "scripts/Events_of_the_maps.txt", "tables/Items.csv", "tables/Monsters.csv", "texts/Dialogue.csv"])
            self.assertIn("- waits 5\n+ waits 6", (Path(folder) / "scripts/Events_of_the_maps.txt").read_text(encoding="utf-8"))
            self.assertIn("hp,5,7", (Path(folder) / "tables/Monsters.csv").read_text(encoding="utf-8-sig"))


class PageTests(unittest.TestCase):
    def test_the_page_shows_every_kind_of_list(self):
        import tkinter as tk
        from ffd.comparison import page as module
        self.addCleanup(gc.collect)  # runs last: Tk freed later, on another test's worker thread, aborts Python
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.withdraw()
        try:
            with mock.patch.object(module, "sides", lambda _data, _android=None: list(two_sides())):
                page = module.CompareTab(root, FFData())
                page.on_data_change()
                for _ in range(200):
                    root.after(10)
                    root.update()
                    if page._thread is None:
                        break
                self.assertIsNone(page._thread)
                self.assertEqual([c.get() for c in page.choice], ["A", "B"])
                for iid, section in page.sections.items():
                    page.overview.selection_set(iid)
                    root.update()
                    self.assertTrue(page.pairs or section[0] in ("pictures", "maps"), section[2])
                    for row in page.list.get_children():
                        page.list.selection_set(row)
                        root.update()
                        self.assertNotIn("Error", page.title.cget("text"))
                values = {section[2]: page.overview.item(iid, "values") for iid, section in page.sections.items()}
                self.assertEqual([str(v) for v in values["Items"]], ["2", "", "1", "", "1"])
                page._swap()
                self.assertEqual([c.get() for c in page.choice], ["B", "A"])
                page.destroy()
        finally:
            root.destroy()
            gc.collect()

    def test_the_page_says_what_is_missing(self):
        import tkinter as tk
        from ffd.comparison.page import CompareTab
        self.addCleanup(gc.collect)  # runs last: Tk freed later, on another test's worker thread, aborts Python
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.withdraw()
        try:
            page = CompareTab(root, FFData())
            page.on_data_change()
            self.assertIn("Two editions", page.note.cget("text"))
            page.destroy()
        finally:
            root.destroy()
            gc.collect()


def side_of(path):
    data = FFData()
    data.set_archive("obb", path)
    return E.sides(data)[0]


def counts(comparison, label, part):
    _part, _key, _label, make, check = next(s for s in comparison.sections() if s[2] == label and s[0] == part)
    return {k: n for k, n in E.tally([check(p) for p in make()]).items() if n}


@unittest.skipUnless(os.environ.get("FF5_SNES_ROM") and os.environ.get("FF5_GBA_ROM"), "set FF5_SNES_ROM (Japan) and FF5_GBA_ROM")
class Ff5Tests(unittest.TestCase):
    def test_snes_and_advance(self):
        c = E.Comparison(side_of(os.environ["FF5_SNES_ROM"]), side_of(os.environ["FF5_GBA_ROM"]))
        self.assertEqual(counts(c, "Monsters", "tables"), {SAME: 381, DIFFERENT: 3, ONLY_B: 118})
        self.assertEqual(counts(c, "Jobs", "tables"), {SAME: 22, ONLY_B: 4})
        self.assertEqual(counts(c, "Battle scripts: monsters", "battle"), {WORDING: 380, DIFFERENT: 4, ONLY_B: 118})
        events = counts(c, "Events of the maps", "scripts")
        self.assertGreater(events[SAME] + events[WORDING], 2000)
        a, b = c.images("maps", next(p for p in c.pictures("maps") if p.a == 299))          # a moat of animated tiles
        self.assertEqual(M.picture_state(a, b), (RECOLOURED, 0))


@unittest.skipUnless(os.environ.get("FF6_SNES_ROM") and os.environ.get("FF6_SNES_USA_ROM"), "set FF6_SNES_ROM and FF6_SNES_USA_ROM")
class Ff6Tests(unittest.TestCase):
    def test_japan_and_usa(self):
        c = E.Comparison(side_of(os.environ["FF6_SNES_ROM"]), side_of(os.environ["FF6_SNES_USA_ROM"]))
        self.assertEqual(counts(c, "Levels", "tables"), {SAME: 12, DIFFERENT: 86})
        self.assertEqual(counts(c, "Monsters", "tables"), {SAME: 384})
        self.assertNotIn(DIFFERENT, counts(c, "Battle scripts: monsters", "battle"))
        events = counts(c, "Events of the maps", "scripts")                # the American version changed two scripts, one of them is on map 6
        self.assertEqual((events[DIFFERENT], ONLY_A in events, ONLY_B in events), (3, False, False))


if __name__ == "__main__":
    unittest.main()
