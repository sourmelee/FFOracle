"""Final Fantasy III for Nintendo DS. The first tests need no game file. The retail tests read your own cartridge: set
``FF3_NDS_CARTRIDGE`` to its file (``.nds``, USA)."""
import gc
import os
import struct
import tempfile
import time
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


def built(reader) -> bytes:
    """The chip of a cartridge with one saved game in its second place."""
    body = bytearray(reader.BODY_SIZE)

    def put(name, data, at=0):
        at += reader.PLACE[name][0]
        body[at:at + len(data)] = data
    for i, name in enumerate((b"Luneth", b"Arc", b"Refia", b"Ingus")):
        put("members", bytes([1]) + name, i * reader.MEMBER)
        put("members", bytes([3]), i * reader.MEMBER + 0x0F)
    put("items", struct.pack("<hBx", 5001, 7) + struct.pack("<hBx", -1, 0) * 383)
    put("gil", struct.pack("<I", 1234))
    put("seconds", struct.pack("<I", 3725))
    put("map_file", b"t01_01")
    put("flags", b"\1", 1900)
    chip = bytearray(b"\xFF" * reader.CHIP)
    chip[reader.SLOT:2 * reader.SLOT] = reader.seal(body)
    return bytes(chip)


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
        self.assertEqual([f.kind for card in sources.CARDS if card.edition == KEY for f in card.fields], ["title", "patch", "title", "title"])
        shown = {v.key: [p.label for p in v.pages_for(edition.family)] for v in registry.visible(edition, False)}
        self.assertEqual(shown, {"sources": ["Files"], "export": ["Extract"], "maps": ["Maps"], "scripts": ["Scripts"], "saved-games": ["Saves"], "compare": ["Compare"],
                                 "gallery": ["Characters", "Tilesets", "Backgrounds", "Battle effects", "Interface"],
                                 "data": ["Browser"], "battle": ["Battle Sandbox", "Battle Calculator"], "text": ["Text"], "music": ["Music"]})

    def test_what_the_ground_says(self):
        says = tool("ff3_nds_maps").Ground.says
        floor, wall, hop, sea = says(0x100102), says(0x4), says(1 << 36 | 0x40), says(1 << 42 | 0x100102)
        self.assertEqual((floor["floor"], floor["zone"], floor["battles"], floor["exit"], floor["stops"]), (True, 1, 1, None, []))
        self.assertEqual((wall["floor"], wall["stops"]), (False, ["people in maps, the Enterprise at sea"]))
        self.assertEqual((hop["hop"], hop["stops"], sea["sea battles"], says(1 << 27)["exit"]), (True, ["everything, airships too"], True, 3))
        self.assertEqual(says(1)["other"], 1)                                          # a bit nobody has explained is not passed over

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

    def test_maps(self):
        game = self.game
        plans, number = game.plans, {name: n for n, name in game.plans.names.items()}
        self.assertEqual((len(game.map_numbers), len(set(game.map_numbers)), game.world_numbers), (356, 356, (1, 2, 3, 4)))
        self.assertEqual((game.place(number["t01_01"]), game.place(number["t01_02"]), game.place(1)), ("t01_01  Ur", "t01_02  (Ur)", "Floating Continent"))
        self.assertEqual((plans.number_of("f01_63"), plans.number_of("t01_04#03"), plans.number_of("back_field_map")), (1, number["t01_04"], None))
        ur = game.objects(number["t01_01"])
        self.assertEqual({k: len(v) for k, v in ur.items()}, {"exits": 9, "triggers": 2, "people": 33, "chests": 2})
        self.assertEqual(game.line("exits", ur["exits"][0]), "exit 1 to Floating Continent (f01_63), at its exit 2")
        self.assertEqual(game.line("chests", ur["chests"][0]), "Potion (script 15, box 22)")
        self.assertIn("locked, flag 806", game.line("exits", game.objects(number["d17_01"])["exits"][1]))
        self.assertIn("The floor hurts in zone 3.", game.notes(number["d09_02"]))
        self.assertEqual([e for n in game.map_numbers for e in game.objects(n)["exits"] if "map" not in e and e["to"] and not e["to"].startswith("back_")], [])
        for name in ("t01_01", "d09_02", "f01_01", "f04_01", "s01_01", "world_talk_01"):
            image, tile = game.map_image(number[name], ("zones",))
            left, upper, right, lower = plans._box(number[name])
            units, scale = plans.unit(number[name])
            self.assertEqual((image.width, tile), (int((right - left) * scale), units * scale), name)
            for kind, found in game.objects(number[name]).items():
                for item in found:
                    self.assertTrue(game.line(kind, item))
                    if kind == "exits":
                        self.assertTrue(-2 <= item["x"] * tile <= image.width and -2 <= item["y"] * tile <= image.height, (name, item))
            self.assertTrue(game.notes(number[name]))

    def test_scripts(self):
        from ffd.titles.ff3nds.scripts import SHARED, Ff3NdsAiService, Ff3NdsEventService
        game, events = self.game, Ff3NdsEventService(self.game)
        number = {name: n for n, name in game.plans.names.items()}
        self.assertEqual((len(events.maps()), len(events.events(SHARED, 0)["events"])), (357, 18))
        found = events.events(0, number["d01_01"])["events"]
        self.assertTrue(found[0]["summary"].startswith("script 1 (nobody's, runs from the start): "))
        self.assertTrue(any("Leather Cap" in text and ("armour", 3101) in links for _op, text, links in found[0]["scripts"]))
        self.assertTrue(game.starts(game.objects(number["t01_01"])["chests"][0], next(e["summary"] for e in events.events(0, number["t01_01"])["events"] if e["event_id"] == 15)))
        usage = events.usage_index()
        for (kind, n), places in usage.items():
            if kind in game.tables.specs:
                self.assertIsNotNone(game.tables.row(kind, n), (kind, n))
        self.assertIn(("armour", 3101), usage)
        group, where, index, line = usage["flag", 10008][0]
        self.assertIn("flag=8", events.events(group, where)["events"][index]["scripts"][line][1])
        ai = Ff3NdsAiService(game)
        self.assertEqual(len(ai.scripts(0)), 255)
        bomb = next(slot for slot, name, _empty in ai.scripts(0) if name == "Bomb")
        lines = [line.text for line in ai.listing(0, bomb)[1]]
        self.assertEqual(lines[:2], ["1 action in a turn; for each of them:", "a number from 0 to 100 not above 50, and its HP not above 60 % of the most:"])
        self.assertIn("Self-Destruct", lines[2])

    def test_export(self):
        from ffd.titles.ff3nds import export
        with tempfile.TemporaryDirectory() as folder:
            count = export.export(self.game, Path(folder), ["tables", "text", "scripts"], lambda _line: None)
            self.assertEqual(count, len([p for p in Path(folder).rglob("*") if p.is_file()]))
            self.assertIn("place_name message=1000501   ; Ur", (Path(folder) / "events" / "t01_01.txt").read_text(encoding="utf-8"))

    def test_the_pictures(self):
        shown = {kind: list(self.game.pictures(kind)) for kind in ("characters", "monsters", "tilesets", "backgrounds", "effects", "interface")}
        self.assertEqual({kind: len(all_) for kind, all_ in shown.items()}, {"characters": 92, "monsters": 0, "tilesets": 2101, "backgrounds": 93, "effects": 835, "interface": 255})
        for kind, all_ in shown.items():
            self.assertEqual(len({p.key for p in all_}), len(all_), kind)
        heads = {p.key: p for p in shown["characters"]}
        self.assertEqual(heads["pc1_01"].name, "Luneth, Freelancer")
        self.assertEqual(shown["backgrounds"][0].make().width % 8, 0)
        self.assertEqual(next(p for p in shown["interface"] if p.group.startswith("Menus: ")).make().size, (256, 192))
        skins = {p.key: p for p in shown["tilesets"]}
        self.assertEqual((skins["f001__001"].name, skins["f001_040__001"].name, skins["f001__001"].make().size), ("Goblin", "Knocker", (64, 64)))
        cure = shown["effects"][0]                                                  # the spell with the lowest number
        self.assertEqual((cure.group, cure.name[:5]), ("Effect 301: Cure", "Cure,"))
        tables = self.game.tables
        page, key = self.game.picture_of("magic", tables.row("magic", 4101))
        self.assertGreater(next(p for p in shown[page] if p.key == key).make().width, 64)
        self.assertIsNone(self.game.picture_of("magic", tables.row("magic", 4201)))
        row = tables.row("set_player_normal_magic", 4101)
        self.assertEqual((row.name, str(row.fields["effect_part"]), str(row.fields["sound"])), ("Fire", "1 (fire_sqe_a_0)", "0 (SE_BLACK1_01)"))

    def test_the_names_on_the_worlds(self):
        plans = self.game.plans
        found = {name: {said: flag for flag, said, _x, _z in plans.spots(plans.numbers[name])} for name in ("f01_01", "f03_01", "f04_01", "t01_01")}
        self.assertEqual((found["f01_01"]["Ur"], found["f03_01"]["Amur"], found["f04_01"]["Sunken Cave"], found["t01_01"]), (900, 934, 964, {}))
        bare, named = (plans.image(1, layers)[0] for layers in ((), ("names",)))
        self.assertEqual(bare.size, named.size)
        self.assertNotEqual(bare.tobytes(), named.tobytes())
        self.assertTrue(any("Legendary Smith is here 20 times in 100" in line for line in self.game.notes(plans.numbers["t01_10"])))

    def test_a_saved_game(self):
        """No real save is at hand: this one is built, with the sums that the game's own program accepts (FFSentinel, ff3_nds_save.py --check)."""
        reader = tool("ff3_nds_save")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "game.sav"
            path.write_bytes(built(reader))
            self.assertEqual((titles.open_title(path).key, titles.open_title(path).version), ("ff3-nds-save", "saved game"))
            data = FFData()
            sources.add(data, CARTRIDGE)
            self.assertEqual(game_of(data, KEY).saves, [])
            sources.add(data, str(path))
            game = game_of(data, KEY)
            (saved,) = game.saves
            parts = {p.label: p for p in saved.parts}
            self.assertEqual((saved.name, saved.summary), ("slot 2", "Ur, 1,234 gil, 1:02:05"))
            self.assertEqual(parts["Members"].columns[1:3], ("Luneth", "Arc"))
            self.assertEqual([tuple(r) for r in parts["Things"].rows], [("Potion", 5001, 7)])
            self.assertIn((1, 900), [tuple(r) for r in parts["Flags"].rows])
            sources.remove(data, sources.BY_KEY["title", "ff3-nds-save"])
            self.assertEqual(game_of(data, KEY).saves, [])

    def test_the_songs(self):
        game = self.game
        self.assertEqual((len(game.songs), len(game.samples)), (59, 1685))
        self.assertIn("Ur", next(s for s in game.songs if s["number"] == 22)["where"])
        self.assertEqual(game.songs[0]["make"]()[:4], b"MThd")
        self.assertEqual(game.samples[0]["make"]()[:4], b"RIFF")
        self.assertEqual(game.samples[-1]["make"]()[:4], b"MThd")

    def test_what_a_job_may_do(self):
        tables, rules = self.game.tables, self.game.rules
        knight = tables.row("player_initialize_paramter", 8)
        self.assertEqual([str(v) for v in knight.fields.values()], ["1 (Attack)", "6 (Magic)", "21 (Defend)", "4 (Item)", "10 (Cover)", "0"])
        self.assertEqual(str(tables.row("weapons", 1127).fields["jobs"]), "323 (Freelancer, Onion Knight, Red Mage, Knight)")
        may = lambda job, place, number: rules.R.may_wear(rules.T, job, place, number)
        self.assertEqual((may(8, 0, 1127), may(8, 2, 1127), may(3, 0, 1127)), (True, False, False))
        harp, bow, arrow, sword = (next(n for n, row in rules.T.weapons.items() if row[0] == kind) for kind in (16, 7, 8, 2))
        agree = lambda right, left: rules.R.hands_agree(rules.T, right, left)
        self.assertEqual((agree(harp, 0), agree(harp, sword), agree(bow, arrow), agree(bow, sword), agree(arrow, 0), agree(sword, sword)), (True, False, True, False, False, True))

    def test_the_sandbox(self):
        from ffd.titles.ff3nds.sandbox import HEROES, Battle, Fighter, Order, Plan, encounter, outfit
        rules = self.game.rules
        gear = [outfit(rules, job, 20) for job in range(23)]
        for job, things in enumerate(gear):
            self.assertTrue(rules.R.hands_agree(rules.T, things["right"], things["left"]), job)
            for place, slot in enumerate(("right", "left", "head", "body", "arms")):
                self.assertTrue(not things[slot] or rules.R.may_wear(rules.T, job, place, things[slot]), (job, slot))
        party = [Fighter(HEROES[i], job, 20, 20, **gear[job]) for i, job in enumerate((2, 5, 4, 9))]
        foes = encounter(rules, 40, False)
        self.assertEqual({rules.monsters[n] for n in foes}, {"Pugman"})

        def played(seed):
            battle = Battle(rules, Plan(party, foes, 2, 2, seed=seed, stock={5001: 3}))
            self.assertEqual([name for _k, name in battle.commands(3)], ["Attack", "Steal", "Flee", "Item", "Front / Rear", "Run Away"])
            self.assertIn("Fire (level 1", battle.choices(1, 5)[0][1])
            while not battle.result:
                orders = {i: battle.suggested(i) for i in range(4) if battle.can_be_told(i)}
                if battle.turns == 0 and 3 in orders:
                    orders[1], orders[2], orders[3] = Order(5, 4101, battle.names[4]), Order(7, 5001, "Luneth"), Order(8, 0, battle.names[5])
                battle.play(orders)
            return battle
        first, again, other = played(3), played(3), played(4)
        self.assertEqual(first.lines, again.lines)                                     # the same seed and orders: the same battle
        self.assertNotEqual(first.lines, other.lines)
        self.assertEqual((first.result, first.fight.stock[5001] <= 3), ("won", True))
        told = "\n".join(text for _kind, text in first.lines)
        for words in ("Arc casts Fire: Pugman A", "Refia uses Potion: Luneth 50 HP back", "Ingus tries to steal", "Pugman A falls", "experience"):
            self.assertIn(words, told)
        for i, b in first.fight.battlers.items():
            self.assertGreaterEqual(b.get_hp()[0], 0)
        with self.assertRaises(ValueError):
            Battle(rules, Plan([None] * 4, foes))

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
            sandbox = pages["Battle Sandbox"]
            app.open_view(type(sandbox))
            sandbox.start()
            app.update()
            self.assertGreaterEqual(len(sandbox.state.get_children()), 5)
            sandbox.orders[1]["kind"].set("Magic")
            sandbox._ordered(1)
            self.assertTrue(sandbox.orders[1]["what"].get())
            sandbox.play()
            sandbox.play_out()
            app.update()
            self.assertIn(sandbox.battle.result, ("won", "lost", "away"))
            self.assertIn("Turn 1", sandbox.story.get("1.0", "end"))
            maps, scripts = pages["Maps"], pages["Scripts"]
            app.open_view(type(maps))
            maps.goto(1)
            app.update()
            self.assertEqual((maps.current, len(maps.lists["exits"].get_children())), (1, 88))
            maps.goto(11)
            app.update()
            box = maps._objects()["chests"][0]
            maps._open_scripts(box)
            for _ in range(100):
                app.update()
                if scripts.e_pk.get_children():
                    break
                time.sleep(0.05)
            self.assertIn("script 15 (a box", scripts.e_pk.item(next(i for i in scripts.e_pk.get_children() if scripts.e_pk.item(i, "open")), "values")[1])
            maps._open_chest(box)
            app.update()
            self.assertEqual(errors, [])
        finally:
            app.destroy()
            del app
            gc.collect()


if __name__ == "__main__":
    unittest.main()
