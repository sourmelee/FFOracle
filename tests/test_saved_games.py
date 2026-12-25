"""The Saves page. The synthetic tests need no game file. The retail tests read your own files: ``FF1_MSX_DISK`` with ``FF1_MSX_USER`` (disk 2),
and ``FF1_IMODE`` and ``FF2_IMODE``, folders with the dumps of i-mode phones. Names of players are never looked at here."""
import gc
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.gui_core import editions, registry
from ffd.titles import saved_games
from ffd.titles.saved_games import SavedGame, as_json, clock, members, part

DISK, USER, PHONES_1, PHONES_2 = (os.environ.get(name) for name in ("FF1_MSX_DISK", "FF1_MSX_USER", "FF1_IMODE", "FF2_IMODE"))
SAVED = SavedGame("game 1", "level 3", (members([{"name": "A", "level": 3}, {"name": "", "level": 4, "state": "well"}]), part("Things", ("thing", "how many"), [("Potion", 2)])))


def load(*paths):
    data = FFData()
    for path in paths:
        sources.add(data, path)
    return data


class ModelTests(unittest.TestCase):
    def test_members_stand_side_by_side(self):
        table = SAVED.parts[0]
        self.assertEqual((table.columns, table.rows), (("", "A", "member 2"), (("level", 3, 4), ("state", "", "well"))))

    def test_time_and_json(self):
        self.assertEqual(clock(53870), "14:57:50")
        self.assertEqual(json.loads(as_json([SAVED]))[0]["Things"], [{"thing": "Potion", "how many": 2}])

    def test_a_game_without_saves(self):
        self.assertEqual(saved_games.of_game(object()), [])

    def test_the_editions_with_the_page_are_those_with_saves(self):
        view = registry.BY_KEY["saved-games"]
        self.assertEqual({e.family for e in editions.EDITIONS if "saved-games" in e.capabilities}, set(view.other))
        self.assertEqual(set(view.other), set(registry.WITH_SAVES))


class PageTests(unittest.TestCase):
    def test_the_page_shows_one_game_and_keeps_the_chosen_table(self):
        import tkinter as tk
        from ffd.gui_core import app as module
        with mock.patch.object(module, "load_config", dict), mock.patch.object(module, "save_config", lambda _c: None), mock.patch.object(module, "get_last_project", lambda: None):
            self.addCleanup(gc.collect)
            try:
                app = module.FFDApp()
            except tk.TclError as error:
                self.skipTest(str(error))
            try:
                app.withdraw()
                app.choose_edition(editions.BY_KEY["ff1-msx"])
                page = app.open_view(registry.BY_KEY["saved-games"].pages_for("ff1msx")[0].cls)
                self.assertIn("Load the game disk", page.note.cget("text"))
                game = mock.Mock(saves=[SAVED, SAVED], version="")
                with mock.patch.object(type(page), "_game", lambda _self: game):
                    page.on_data_change()
                    self.assertEqual(page.note.cget("text"), "2 saved games. They are only read here.")
                    page.book.select(1)
                    page.list.selection_set("1")
                    app.update()
                    self.assertEqual([page.book.tab(t, "text") for t in page.book.tabs()], ["Members", "Things (1)"])
                    self.assertEqual(page.book.index("current"), 1)
                    with tempfile.TemporaryDirectory() as folder, mock.patch("ffd.titles.rom_pages.filedialog.asksaveasfilename", return_value=str(Path(folder) / "s.json")):
                        page._save()
                        self.assertEqual(len(json.loads((Path(folder) / "s.json").read_text(encoding="utf-8"))), 2)
                    game.saves, game.saves_note = [], ""
                    page.on_data_change()
                    self.assertEqual((page.note.cget("text"), page.book.tabs()), (page.NONE, ()))
            finally:
                app.destroy()
                del app
                gc.collect()


class RetailTests(unittest.TestCase):
    def check(self, saves, count):
        self.assertEqual(len(saves), count)
        for saved in saves:
            for table in saved.parts:
                self.assertEqual({len(row) for row in table.rows} - {len(table.columns)}, set(), f"{saved.name}: {table.label}")
        return {table.label: table for table in saves[0].parts}

    @unittest.skipUnless(DISK and USER, "set FF1_MSX_DISK and FF1_MSX_USER to your Final Fantasy for MSX2")
    def test_msx(self):
        from ffd.titles.ff1msx.data import game_of
        data = load(USER, DISK)
        self.assertEqual(sorted(data.titles), ["ff1-msx", "ff1-msx-user"])
        tables = self.check(game_of(data, "ff1-msx").saves, 1)
        self.assertIn(("level", 50, 50, 50, 50), tables["Members"].rows)
        self.assertIn(("C2F2", "the canal is dug", 1), tables["The story"].rows)
        sources.remove(data, sources.BY_KEY["title", "ff1-msx-user"])
        self.assertEqual(game_of(data, "ff1-msx").saves, [])

    @unittest.skipUnless(PHONES_1, "set FF1_IMODE to your folder with the dumps of Final Fantasy")
    def test_final_fantasy_on_phones(self):
        from ffd.titles.ff1imode.data import game_of
        tables = self.check(game_of(load(*sorted(Path(PHONES_1).rglob("*.sp"))), "ff1-imode").saves, 4)
        self.assertEqual(dict(tables["The game"].rows)["time"], "0:45:13")

    @unittest.skipUnless(PHONES_2, "set FF2_IMODE to your folder with the dumps of Final Fantasy II")
    def test_final_fantasy_2_on_phones(self):
        from ffd.titles.ff2imode.data import game_of
        tables = self.check(game_of(load(*sorted(Path(PHONES_2).rglob("*.sp"))), "ff2-imode").saves, 3)
        self.assertEqual([word for word, _n in tables["Words learnt"].rows], ["飛空船", "大戦艦", "ミスリル", "のばら"])
        self.assertTrue(all(row[2] != "no square is this chest" for row in tables["Chests opened"].rows))


if __name__ == "__main__":
    unittest.main()
