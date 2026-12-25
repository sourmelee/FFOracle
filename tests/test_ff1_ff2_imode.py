"""Final Fantasy and Final Fantasy II for i-mode phones. The synthetic tests need no game file. The retail tests read your own dumps: set
``FF1_IMODE`` and ``FF2_IMODE`` to the folders with the scratchpads (.sp, each with its .jar beside it; subfolders are searched). ``ORIGINS_DISC`` (.chd)
lends the English; ``FF1_WSC_ROM``, ``FF2_WSC_ROM`` and ``DAWN_ROM`` are for the comparisons."""
import os
import tempfile
import unittest
from pathlib import Path

from ffd import titles
from ffd.comparison import editions as E
from ffd.files_io import sources
from ffd.titles import imode
from ffd.titles.ff1imode import data as data1, export as export1, scripts as scripts1, tables as tables1
from ffd.titles.ff2imode import data as data2, export as export2, scripts as scripts2, tables as tables2
from ffd.titles.ffsentinel import load_json
from test_ff1_ff2_wsc import Retail, load


def dumps(name):
    folder = os.environ.get(name, "")
    return sorted(Path(folder).rglob("*.sp")) if folder else []


ONE, TWO = dumps("FF1_IMODE"), dumps("FF2_IMODE")
ORIGINS, WSC1, WSC2, DAWN = (os.environ.get(name) for name in ("ORIGINS_DISC", "FF1_WSC_ROM", "FF2_WSC_ROM", "DAWN_ROM"))


class SchemaTests(unittest.TestCase):
    def test_a_scratchpad_of_another_game_is_not_taken(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "game.sp"
            for size in imode.SIZES:
                path.write_bytes(bytes(size))
                self.assertIsNone(imode.identify(path))

    def test_what_each_card_asks_for(self):
        fields = {card.edition: [f.key for f in (*card.chapters, *card.fields)] for card in sources.CARDS}
        self.assertEqual(fields["ff1-imode"], [f"ff1-imode:{x}" for x in ("P900i", "P900iV", "N900iS", "N905i", "other")] + ["ff1-psx"])
        self.assertEqual(fields["ff2-imode"], [f"ff2-imode:{x}" for x in ("P900iV", "P901iS", "other")] + ["ff1-psx"])
        for key, order in imode.ORDER.items():
            self.assertEqual({f"{key}:{x}" for x in (*order, "other")}, set(fields[key]) - {"ff1-psx"})

    def test_the_browser_joins_tables_that_exist(self):
        for name, module in (("ff1_imode", tables1.Ff1ImodeTables), ("ff2_imode", tables2.Ff2ImodeTables)):
            schema = load_json(f"data/{name}.json")["tables"]
            for key, joined in module.SOURCE.items():
                self.assertTrue({table if isinstance(table, str) else table[0] for table in joined} <= set(schema), key)
            self.assertFalse(module().available())

    def test_partners_are_used_once(self):
        book = load_json("data/ff2_imode.json")
        self.assertEqual((len(book["chests_from_wsc"]), len(set(book["chests_from_wsc"]))), (234, 234))
        self.assertEqual((len(book["shops_from_wsc"]), len(set(book["shops_from_wsc"]))), (36, 28))
        lines = [n for n in book["lines_from_wsc"] if n is not None]
        self.assertEqual(len(lines), 439)

    def test_what_runs_on_a_map(self):
        """Maps that share a layout share its scripts, which ask where one is: 'if the map is not 5 go on behind the way to 1, else go there'."""
        script = [(0, data2.VALUE, [0]), (2, data2.NUMBER, [5]), (5, data2.SUM, [5]), (7, data2.WHEN, [15]), (10, data2.GO, [1, 2, 3, 0, 1]), (14, data2.ENDS, []), (15, data2.GO, [7, 2, 3, 0, 1])]
        ways = lambda number: [v[0] for _p, op, v in data2.reached(script, number) if op == data2.GO]
        self.assertEqual((ways(5), ways(6)), ([1], [7]))
        self.assertEqual([v[0] for _p, op, v in data2.reached([(0, data2.VALUE, [3]), *script[1:]], 5) if op == data2.GO], [1, 7])       # a flag: both may run


class PageTests(unittest.TestCase):
    def test_pages_without_files(self):
        import gc
        import tkinter as tk
        from unittest import mock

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
                for key in imode.LABELS:
                    edition = editions.BY_KEY[key]
                    app.choose_edition(edition)
                    for view in registry.VIEWS:
                        for page in view.other.get(edition.family, ()):
                            self.assertIsInstance(app.open_view(page.cls), page.cls, page.target)
                            app.update()
                self.assertEqual(errors, [])
            finally:
                app.destroy()
                del app
                gc.collect()


class Phones(Retail):
    """What holds for both games."""
    MEMBERS = "party"

    @classmethod
    def setUpClass(cls):
        cls.loaded = load(*cls.FILES)
        cls.game = cls.data.game_of(cls.loaded, cls.KEY)

    def test_the_cartridge_is_known(self):
        self.assertEqual([d.label for d in self.game.all_dumps], self.LABELS)
        self.assertEqual(self.game.views, [imode.JOINED, *self.LABELS])
        self.assertEqual(self.game.view, imode.JOINED)

    def test_pictures_text_and_sound(self):
        game = self.game
        for kind, count in self.PICTURES.items():
            found = list(game.pictures(kind))
            self.assertEqual((len(found), len({p.key for p in found})), (count, count), kind)
            for p in found[::9]:
                self.assertTrue(p.make().getbbox(), p.key)
        keys = {kind: {p.key for p in game.pictures(kind)} for kind in ("monsters", "characters")}
        for table in ("monsters", self.MEMBERS):
            named = [game.picture_of(table, row) for row in game.tables.rows(table)]
            self.assertEqual([at for at in named if at and at[1] not in keys[at[0]]], [], table)
        self.assertEqual(len(game.texts()["All text"]()), self.TEXTS)
        self.assertEqual([len(self.data.game_of(self.loaded, self.KEY, view).songs) for view in game.views], self.SONGS)
        names = [song["name"] for song in game.songs]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(song["make"]()[:4] == b"MThd" for song in game.songs[::7]))

    def test_a_dump_alone(self):
        """Apart from songs and sounds the dumps hold the same."""
        for label in self.LABELS:
            alone = self.data.game_of(self.loaded, self.KEY, label)
            self.assertEqual((alone.view, len(alone.dumps)), (label, 1))
            self.assertEqual([row.fields for row in alone.tables.rows("monsters")], [row.fields for row in self.game.tables.rows("monsters")])
            self.assertEqual(alone.texts()["All text"]()[:200], self.game.texts()["All text"]()[:200])

    def test_every_line_that_is_said(self):
        """Nothing that somebody says is left without words, and every jump leads to a line of the script."""
        service, empty = self.events(self.game), []
        for group, _pack, number in service.maps():
            for event in service.events(group, number)["events"]:
                places = {text[:4] for _op, text, _links in event["scripts"]}
                for _op, text, links in event["scripts"]:
                    if any(kind == "dialogue" for kind, _n in links) and text.rstrip().rpartition(" text ")[2].isdigit():
                        empty.append((number, text))
                    to = text.rpartition("goes on at ")[2] if "goes on at " in text else ""
                    if to and to not in places:
                        empty.append((number, text))
        self.assertEqual(empty, [])

    def beside(self, other, key):
        sides = {s.key: s for s in E.sides(load(*self.FILES, other))}
        compared, out = E.Comparison(sides[key], sides[self.KEY]), {}
        for part, table, _label, make, check in compared.sections():
            if part in ("tables", "battle"):
                found = {k: v for k, v in E.tally([check(p) for p in make()]).items() if v and k not in (E.SAME, E.WORDING, E.RENAMED)}
                if found:
                    out[table if part == "tables" else part] = found
        return out

    def test_the_dumps_beside_each_other(self):
        found = {s.key: s for s in E.sides(self.loaded)}
        self.assertEqual(list(found), [self.KEY, *(f"{self.KEY}:{label}" for label in self.LABELS)])
        first, last = found[f"{self.KEY}:{self.LABELS[0]}"], found[f"{self.KEY}:{self.LAST}"]
        states = set()
        for part, _key, _label, make, check in E.Comparison(first, last).sections():
            if part in ("tables", "scripts", "battle"):
                states |= {check(p).state for p in make()}
        self.assertEqual(states, {E.SAME})


@unittest.skipUnless(len(ONE) == 4, "set FF1_IMODE to a folder with the four known dumps of Final Fantasy")
class FirstTests(Phones, unittest.TestCase):
    KEY, FILES, LABELS = "ff1-imode", ONE, ["N905i", "N900iS", "P900iV", "P900i"]
    data, export, events, ai = data1, export1, scripts1.Ff1ImodeEventService, scripts1.Ff1ImodeAiService
    MEMBERS, LAST = "classes", "P900iV"
    MAPS, LOOK_AT, EVENTS = (68, 67), (0, 1, 18, 38, 45, 60, 67), 546
    ROWS = {"monsters": 128, "formations": 128, "encounters": 109, "items": 102, "weapons": 40, "armour": 40, "spells": 93, "acts": 45, "classes": 12, "levels": 294, "shops": 41, "inns": 13, "chests": 251, "map_headers": 68}
    PICTURES = {"characters": 75, "monsters": 128, "tilesets": 37, "backgrounds": 14, "effects": 45, "interface": 4}
    TEXTS, SONGS, LENT = 852, [218, 72, 72, 74, 74], 312
    SWORDS = ["16 (fire)", "32 (ice)"]
    BESIDE_WSC = {"monsters": {"different": 5}, "formations": {"different": 15}, "encounters": {"different": 107, "only A": 11, "only B": 2}, "items": {"different": 7, "only A": 1}, "weapons": {"different": 2},
                  "spells": {"different": 3}, "acts": {"only B": 1}, "shops": {"only A": 1, "only B": 2}, "chests": {"different": 1, "only A": 13, "only B": 2}, "map_headers": {"different": 11, "only A": 57, "only B": 1}}

    def test_what_was_mended(self):
        """Flame Sword and Ice Brand strike with what they are called after, and a chest has the sum that it had on the Famicom."""
        rows = self.game.tables.rows("weapons")
        self.assertEqual([str(row.fields["elements"]) for row in rows if row.name in ("フレイムソード", "アイスブランド")], self.SWORDS)
        self.assertEqual(self.game.tables.row("chests", 160).fields["holds"], "7690 gil")

    def test_the_first_version(self):
        """It writes the kind of a thing before its name; the later ones have a number for it and draw a sign."""
        alone = self.data.game_of(self.loaded, self.KEY, "P900i").tables
        for old, new in zip(alone.rows("items"), self.game.tables.rows("items")):
            sign = old.name[:1] if old.name != new.name else ""
            self.assertEqual((old.name, old.fields["kind"]), (sign + new.name, new.fields["kind"]))
        self.assertEqual(alone.row("weapons", 3).name, "剣レイピア")

    @unittest.skipUnless(WSC1, "set FF1_WSC_ROM to your Final Fantasy .wsc")
    def test_beside_the_wonderswan(self):
        self.assertEqual(self.beside(WSC1, "ff1-wsc"), self.BESIDE_WSC)

    @unittest.skipUnless(ORIGINS, "set ORIGINS_DISC to your Final Fantasy Origins .chd")
    def test_borrowed_english(self):
        game = self.data.game_of(load(*ONE[:1], ORIGINS), self.KEY)
        self.assertEqual(game.tables.row("monsters", 0).name, "ゴブリン [Origins: Goblin]")
        said = [text for text in game.texts()["Lines of people and squares"]() if "[Origins: " in text]
        self.assertEqual(len(said), self.LENT)


@unittest.skipUnless(len(TWO) == 2, "set FF2_IMODE to a folder with the two known dumps of Final Fantasy II")
class SecondTests(Phones, unittest.TestCase):
    KEY, FILES, LABELS = "ff2-imode", TWO, ["P900iV", "P901iS"]
    data, export, events, ai = data2, export2, scripts2.Ff2ImodeEventService, scripts2.Ff2ImodeAiService
    LAST = "P901iS"
    MAPS, LOOK_AT, EVENTS = (306, 304), (0, 1, 12, 48, 159, 252, 299, 305), 1156
    ROWS = {"monsters": 128, "formations": 128, "encounters": 116, "items": 192, "weapons": 64, "armour": 41, "spells": 79, "uses": 139, "acts": 58, "rewards": 60, "party": 10, "shops": 36, "chests": 234, "map_headers": 306}
    PICTURES = {"characters": 86, "monsters": 128, "tilesets": 30, "backgrounds": 30, "effects": 19, "interface": 3}
    TEXTS, SONGS, LENT = 1738, [139, 72, 72], 435
    BESIDE_WSC = {"monsters": {"different": 8}, "formations": {"different": 100}, "items": {"different": 77, "only A": 64, "only B": 1}, "weapons": {"different": 1}, "spells": {"different": 1}, "uses": {"different": 4, "only B": 1},
                  "acts": {"different": 5}, "party": {"different": 7}, "shops": {"only A": 4, "only B": 8}, "chests": {"different": 23, "only A": 19}, "map_headers": {"different": 4, "only A": 38}, "battle": {"different": 8}}
    BESIDE_DAWN = {"monsters": {"different": 3, "only A": 41}, "formations": {"only A": 60}, "spells": {"only A": 1}, "chests": {"only A": 43}, "shops": {"only A": 18, "only B": 8}, "armour": {"only A": 1}}

    def test_shops_stand_in_towns(self):
        rows = self.game.tables.rows("shops")
        self.assertEqual([row.id for row in rows if row.name.startswith("nowhere")], [])
        self.assertEqual([len(row.fields["places"]) for row in rows[:26]], [1] * 12 + [2] + [1] * 13)

    def test_who_begins(self):
        """The chance goes by the first monster here, not by the formation."""
        rom = self.game.rom
        for row in self.game.tables.rows("formations"):
            self.assertEqual(row.fields["ready_first"], rom.row("ready_first", rom.row("formations", row.id)["monster_0"])["chance"])

    @unittest.skipUnless(WSC2, "set FF2_WSC_ROM to your Final Fantasy II .wsc")
    def test_beside_the_wonderswan(self):
        self.assertEqual(self.beside(WSC2, "ff2-wsc"), self.BESIDE_WSC)

    @unittest.skipUnless(DAWN, "set DAWN_ROM to your Final Fantasy I & II: Dawn of Souls .gba (USA)")
    def test_beside_dawn_of_souls(self):
        """The balance is that of the Advance."""
        found = self.beside(DAWN, "ff2-gba")
        self.assertEqual({k: found[k] for k in ("monsters", "formations", "spells", "chests", "shops", "armour")}, self.BESIDE_DAWN)

    @unittest.skipUnless(ORIGINS, "set ORIGINS_DISC to your Final Fantasy Origins .chd")
    def test_borrowed_english(self):
        game = self.data.game_of(load(*TWO[:1], ORIGINS), self.KEY)
        self.assertEqual(game.map_label(1), "1  アルテアの町 [Origins: Altair]")
        said = [text for text in game.texts()["Lines of people and scenes"]() if "[Origins: " in text]
        self.assertEqual(len(said), self.LENT)


if __name__ == "__main__":
    unittest.main()
