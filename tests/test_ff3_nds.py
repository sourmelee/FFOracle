"""Final Fantasy III for Nintendo DS. The first tests need no game file. The retail tests read your own cartridge: set
``FF3_NDS_CARTRIDGE`` to its file (``.nds``, USA)."""
import gc
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ffd import titles
from ffd.data.ffdata import FFData
from ffd.files_io import sources
from ffd.gui_core import editions, registry
from ffd.titles.ff3nds.battle import NONE, Rules, Setup
from ffd.titles.ff3nds.data import JAPANESE, KEY, game_of
from ffd.titles.ff3nds.tables import BITS, FIRST, SHOWN, SIZES, Ff3NdsTables, schema
from ffd.titles.ffsentinel import tool

CARTRIDGE = os.environ.get("FF3_NDS_CARTRIDGE")


def _app():
    import tkinter as tk
    from ffd.gui_core import app as module
    with mock.patch.object(module, "load_config", dict), mock.patch.object(module, "save_config", lambda _c: None), \
            mock.patch.object(module, "get_last_project", lambda: None):
        try:
            return module.FFDApp()
        except tk.TclError as exc:
            raise unittest.SkipTest(str(exc))


class WithoutACartridgeTests(unittest.TestCase):
    def test_another_cartridge_is_not_taken(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "game.nds"
            path.write_bytes(b"FF4\0" + bytes(8) + b"YF4E" + bytes(4096))
            self.assertIsNone(titles.open_title(path))

    def test_the_schema_names_no_field_twice_and_no_byte_twice(self):
        for key, table in schema()["tables"].items():
            names = [f[2] for f in table["fields"]]
            self.assertEqual(len(names), len(set(names)), key)
            used = [o for place, kind, *_ in table["fields"] for o in range(place, place + SIZES[kind])]
            self.assertEqual(len(used), len(set(used)), key)
            self.assertLessEqual(max(used, default=0), table["size"] - 1, key)

    def test_what_the_pages_name_is_in_the_schema(self):
        tables = schema()["tables"]
        self.assertEqual([t for t in FIRST if t not in tables], ["shops"])
        for table, columns in SHOWN.items():
            if table != "shops":
                self.assertEqual([c for c in columns if c not in [f[2] for f in tables[table]["fields"]]], [], table)
        named = {f[2] for t in tables.values() for f in t["fields"]}
        self.assertEqual(set(BITS) - named, set())

    def test_tables_without_a_cartridge(self):
        context = Ff3NdsTables()
        self.assertFalse(context.available())
        self.assertEqual(len(context.specs), 31)
        self.assertIn("HIGH", context.meaning("monster_parameter", "actions"))
        self.assertEqual(context.byte_map("monster_parameter")["hp"], [12, 13, 14, 15])
        self.assertIn(2, context.unread_bytes("monster_parameter"))

    def test_the_edition_and_its_card(self):
        edition = editions.BY_KEY[KEY]
        self.assertEqual((edition.game, edition.family), ("Final Fantasy III", "ff3nds"))
        self.assertEqual([f.kind for card in sources.CARDS if card.edition == KEY for f in card.fields], ["title", "patch"])
        shown = {v.key: [p.label for p in v.pages_for(edition.family)] for v in registry.visible(edition, False)}
        self.assertEqual(shown, {"sources": ["Files"], "data": ["Browser"], "battle": ["Battle Calculator"], "text": ["Text"]})

    def test_the_rules_run_without_the_bench(self):
        rules = tool("ff3_nds_rules")
        self.assertEqual((rules.tdiv(-7, 2), rules.s32(0xFFFFFFFF), rules.mult(8, 8, 0), rules.mult(8, 0, 8), rules.mult(8, 0, 8, True)), (-3, -1, 2, 0, 1))
        self.assertEqual(Rules.number("1127 Excalibur"), 1127)
        self.assertEqual(Rules.number(NONE), 0)

    def test_pages_without_files(self):
        app = _app()
        self.addCleanup(gc.collect)
        errors = []
        app.report_callback_exception = lambda *e: errors.append(e[1])
        try:
            app.withdraw()
            edition = editions.BY_KEY[KEY]
            app.choose_edition(edition)
            for view in registry.visible(edition, False):
                for page in view.pages_for(edition.family):
                    self.assertIsInstance(app.open_view(page.cls), page.cls, page.target)
                    app.update()
            self.assertEqual(errors, [])
        finally:
            app.destroy()
            del app
            gc.collect()


@unittest.skipUnless(CARTRIDGE, "set FF3_NDS_CARTRIDGE to your cartridge of Final Fantasy III for Nintendo DS (.nds, USA)")
class RetailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = FFData()
        sources.add(cls.data, CARTRIDGE)
        cls.game = game_of(cls.data, KEY)

    def test_the_cartridge_is_known(self):
        title = titles.open_title(CARTRIDGE)
        self.assertEqual((title.key, title.version, self.game.version, self.game.fingerprint), (KEY, "USA", "Nintendo DS, USA", "ff3nds-1:AFFE"))

    def test_tables(self):
        tables = self.game.tables
        for key in tables.specs:
            rows = tables.rows(key)
            self.assertEqual(len(rows), len({row.id for row in rows}), key)
            for row in rows:
                for label, table, number in row.links:
                    self.assertIsNotNone(tables.row(table, number), (key, row.id, label))
            self.assertTrue(tables.export(key, "csv"))
        self.assertEqual({k: len(tables.rows(k)) for k in ("monster_parameter", "items", "weapons", "armour", "magic", "key_items", "geography")},
                         {"monster_parameter": 255, "items": 36, "weapons": 132, "armour": 73, "magic": 127, "key_items": 41, "geography": 33})
        goblin = tables.row("monster_parameter", 1)
        self.assertEqual((goblin.name, goblin.fields["hp"], goblin.fields["level"], goblin.fields["exp"], str(goblin.fields["drop_table"])), ("Goblin", 7, 1, 1, "1 (Potion ...)"))
        self.assertEqual(str(tables.row("magic", 4107).fields["elements"]), "32 (fire)")
        self.assertEqual(str(tables.row("items", 5103).fields["spell"]), "4107 (Fira)")
        self.assertEqual([r.name for r in tables.rows("monster_parameter") if r.fields["actions"] == 4], ["Iron Giant"])
        self.assertEqual(sorted(r.id for r in tables.rows("monster_parameter") if r.fields["divides"]), [135, 136, 137, 138, 151, 152, 153, 154])
        self.assertTrue(all(row.desc for row in tables.rows("shops")))
        bomb = next(r for r in tables.rows("monster_parameter") if r.name == "Bomb")
        self.assertEqual((str(bomb.fields["special_attack_1"]), bomb.fields["special_attack_1_percent"], bomb.fields["special_attack_1_hp_percent"]), ("6606 (Self-Destruct)", 50, 60))
        self.assertEqual(tables.row("monster_special_attack", 6619).name, "Fire, Blizzard, Thunder")
        self.assertEqual(str(tables.row("monster_special_attack", 6602).fields["value_1"]), "8 (lightning)")
        guest = tables.row("npc_parameter", 2)
        self.assertEqual((guest.name, guest.fields["level"], str(guest.fields["weapon_1"])), ("a blow, Thundara", 10, "1139 (Desch's Sword)"))
        self.assertEqual(tables.unread_bytes("npc_parameter"), [])

    def test_texts(self):
        texts = self.game.texts()
        self.assertEqual(len(texts), 211)
        battle = texts["eureka_battle.msd: battle"]()
        self.assertEqual((len(battle), battle[0].number, battle[0][0]), (403, 11, ["Attack"]))
        self.assertEqual(len(texts[JAPANESE]()), 1197)
        self.assertEqual(sum(len(make()) for label, make in texts.items() if label != JAPANESE), 6950)

    def test_rules(self):
        rules = self.game.rules
        setup = Setup(job=2, level=30, job_level=30, right=1111, left=3001, monster=30)
        self.assertEqual(dict(rules.sheet(setup))["Right hand"], "attack 30, hit 100")
        self.assertEqual(dict(rules.sheet(setup))["Withstands"], "poison")
        head, below, lines = rules.blow(setup, 200)
        self.assertEqual((head, below), rules.blow(setup, 200)[:2])                    # draws from a seed: the same each time
        self.assertIn("damage", head)
        self.assertIn("always felled", below)
        mage = Setup(job=5, level=30, job_level=30, monster=30, spell=4107)
        self.assertIn("damage", rules.spell(mage, 200)[0])
        mage.spell = 4001
        self.assertIn("mended", rules.spell(mage, 100)[0])
        mage.spell = 4103
        self.assertEqual(dict(rules.spell(mage, 100)[1])["Chance of its state"], "43 in 101 (43 %)")
        mage.spell = 4015
        self.assertEqual(rules.spell(mage, 50)[0], "takes in 100 % of the tries")
        self.assertIsNone(rules.spell(setup))
        chances = dict(rules.chances(setup))
        self.assertEqual((chances["Provoke takes"], chances["Steal"]), ("71 in 101 (70 %)", "Potion: draw of 0 to 100 below 56"))
        for what in ("job", "right", "left", "head", "body", "arms", "monster", "spell"):
            self.assertGreater(len(rules.choices(what)), 10, what)
        goblin = Setup(job=2, level=30, job_level=30, monster=1)
        rewards = rules.rewards(goblin)
        self.assertEqual(rewards[1], ("Leaves a thing", "4 in 101 (4 %)"))
        self.assertEqual(rewards[2], ("  and then", "Potion: 77 in 101 (76 %)"))
        self.assertIn("14 points; 8 actions", dict(rewards)["One action adds to the job"])
        goblin.job_level = 5
        self.assertIn("20 points; 5 actions", dict(rules.rewards(goblin))["One action adds to the job"])
        turn = dict(rules.turn(goblin))
        self.assertIn("the member is first in", turn["Order of acting"])
        self.assertEqual(turn["Actions of the monster in a turn"], "1")

    def test_the_pages(self):
        app = _app()
        self.addCleanup(gc.collect)
        errors = []
        app.report_callback_exception = lambda *e: errors.append(e[1])
        try:
            app.withdraw()
            sources.add(app.data, CARTRIDGE)
            edition = editions.BY_KEY[KEY]
            app.choose_edition(edition)
            pages = {}
            for view in registry.visible(edition, False):
                for page in view.pages_for(edition.family):
                    pages[page.label] = app.open_view(page.cls)
                    app.update()
            browser, text, calculator = pages["Browser"], pages["Text"], pages["Battle Calculator"]
            for _ in range(200):                           # the tables are read off the window's thread
                app.update()
                if browser.tree.get_children():
                    break
                import time
                time.sleep(0.05)
            self.assertTrue(browser.tree.get_children())
            self.assertEqual(len(text.tree.get_children()), 403)
            self.assertEqual(text.tree.item(text.tree.get_children()[0], "text"), "11")
            text.query.set("Goblin")
            text._fill()
            self.assertGreaterEqual(len(text.tree.get_children()), 1)
            calculator.vars["right"].set("1111 Salamand Sword")
            calculator.vars["monster"].set("30 Blood Worm")
            calculator.vars["spell"].set("4107 Fira")
            app.update()
            self.assertIn("damage", calculator.big.cget("text"))
            groups = [calculator.table.item(i, "text") for i in calculator.table.get_children()]
            self.assertEqual(groups, ["A blow", "The spell", "The member", "Chances", "A turn", "What it leaves"])
            calculator.vars["level"].set("abc")
            app.update()
            self.assertEqual(calculator.big.cget("text"), "-")
            self.assertEqual(errors, [])
        finally:
            app.destroy()
            del app
            gc.collect()


if __name__ == "__main__":
    unittest.main()
