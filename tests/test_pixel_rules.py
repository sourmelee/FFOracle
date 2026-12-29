"""The rules of battle of the Pixel Remasters (FFSentinel's ``pr_rules``, copied): against the kept cases, and against the games themselves.

The first tier needs nothing: each rule is run on made-up cases with the chance as it once fell, and must give what the program gave.
The retail tier runs the routines of your own Steam programs: set ``FFPR_STEAM`` to the folder that holds their Steam folders
(``steamapps/common``) and install ``unicorn``.
"""
from __future__ import annotations

import importlib.util
import os
import unittest
from pathlib import Path

from ffd.titles.ffsentinel import tool

STEAM = os.environ.get("FFPR_STEAM")
ROMAN = ("", " II", " III", " IV", " V", " VI")


class KeptCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = tool("pr_rules")

    def test_every_rule_gives_what_the_program_gave(self):
        out = self.rules.replay()
        self.assertEqual(len(out), sum(len(v) for v in self.rules.RULES.values()))          # no rule without kept cases
        for game, title, cases, differ in out:
            with self.subTest(game=game, rule=title):
                self.assertGreaterEqual(cases, 40)
                self.assertEqual(differ, 0)

    def test_a_rule_is_a_plain_function(self):
        """FINAL FANTASY, one blow: 205 + accuracy - evasion against a number; attack + a number - defense; a critical blow adds the blow again."""
        K = {"MAX_ACCURACY_RATE": 255, "MAX_ATTACK": 255, "MAX_EVASION_RATE": 255, "MAX_HIT_VALUE": 99999}
        user = dict(attack=20, critical=5, accuracy=10, multiplier=1, speed=1, conditions=[], races=[], elements=[])
        target = dict(evasion=6, defense=4, conditions=[], races=[], elements={})
        given = iter([100, 7])
        self.assertEqual(self.rules.ff1_attack(K, user, target, {"elements": []}, lambda a, b: next(given)), (23, self.rules.HIT, 1, []))
        given = iter([3, 7])                                                                  # 3 is not above the chance of a critical blow
        self.assertEqual(self.rules.ff1_attack(K, user, target, {"elements": []}, lambda a, b: next(given)), (23 + 27, self.rules.CRITICAL, 1, []))
        given = iter([201, 7])
        self.assertEqual(self.rules.ff1_attack(K, dict(user, accuracy=0), dict(target, evasion=255), {"elements": []}, lambda a, b: next(given))[1], self.rules.MISS)

    def test_ultima_of_final_fantasy_ii(self):
        """Mean level 4 of five skills and spells: 100 + (4 x 1.5) squared x 11 = 496; one blow of 496 + a number, no second helping above 4 in 100."""
        user = dict(spirit=30, intelligence=44, hindered=12, skills={0: 3, 1: 5, 3: 2, 8: 16, 9: 16}, spells=[(2, 4), (2, 6), (3, 16)])
        spell = dict(word="WM_ULTIMA", value=11, minwu=False, all=False)
        given = iter([10, 20])
        self.assertEqual(self.rules.ff2_word({}, user, {}, spell, lambda a, b: next(given)), (506, self.rules.HIT, 0))
        given = iter([10, 4])                                                                 # below 5: the base once more
        self.assertEqual(self.rules.ff2_word({}, user, {}, dict(spell, all=True), lambda a, b: next(given)), (124 + 10 + 124, self.rules.HIT, 0))
        given = iter([0, 99])
        self.assertEqual(self.rules.ff2_word({}, user, {}, dict(spell, minwu=True), lambda a, b: next(given))[0], (100 + 30) * 3 * 11)

    def test_one_blow_of_final_fantasy_iii(self):
        """Attack 50 + strength 20 - guard 10, twice for a weak element, 0.8 by chance = 96; a single blow that lands is worth three tenths more: 124."""
        limits = dict(MAX_ATTACK_SPEED=16, MAX_ACCURACY_RATE=255)
        user = dict(agility=0, level=1, attack=50, power=20, critical=0, intelligence=0, spirit=0, weight=0, accuracy=100, job=5)
        target = dict(agility=40, evasion=0, vitality=10, defense=10, spirit=0, elements={3: self.rules.WEAK, 5: 0}, party=False)
        sword = dict(kind=1, category=1, back=False, adds=[3])
        blow = dict(kind=3, element=0, level=1, skills=(1, 1), right=sword, left=None)
        for given, wanted in (([0, 0, 99, 99, 50, 8], (124, self.rules.HIT, 1, True, False)), ([89, 0, 99, 99], (0, self.rules.MISS, 0, False, False))):
            draws = iter(given)
            self.assertEqual(self.rules.ff3_attack(limits, user, target, blow, lambda a, b: next(draws)), wanted)
            self.assertEqual(list(draws), [])

    def test_a_resisted_condition_of_the_right_weapon_guards_against_the_left_one(self):
        rule = self.rules.ff3_weapons_add
        self.assertEqual(rule({}, dict(conditions=[], withstands={14: 1}), ([(14, 100)], [(15, 100)]), lambda a, b: 0), ([], False))
        self.assertEqual(rule({}, dict(conditions=[], withstands={14: 1}), ([(15, 100)], [(14, 100)]), lambda a, b: 0), ([15], True))

    def test_one_blow_of_final_fantasy_iv(self):
        """Attack 40 + a number, less defense 10, twice for a weak element; the same weapon against its own species four times; 403 is no shelter from a weapon."""
        rules = self.rules
        sword = dict(attack=40, elements=[2], races=[6], adds=[(8, 30)])
        user = dict(attack=40, accuracy=99, critical=0, tries=1, luck=0, conditions=[], elements=[], races=[], weapons=[sword, None], armors=[None] * 5, hold="")
        target = dict(party=False, defense=10, dodges=0, evasion=0, conditions=[], elements={}, races=[], withstands={})
        blow = {"rear": False, "their rear": False, "leads": False, "their lead": False, "jumps": False, "bangles": False, "their bangles": False, "reaches": False, "kind": 0, "chance": 0}
        for change, wanted in (({}, 35), ({"elements": {2: 1}}, 80), ({"races": [6]}, 170), ({"elements": {2: 403}}, 170)):
            draws = iter([50, 0, 99, 5, 29])                                                  # hit, dodge, critical, the number, the weapon's condition
            self.assertEqual(rules.ff4_attack({}, user, dict(target, **change), blow, lambda a, b: next(draws)), (wanted, rules.HIT, 1, [8]))
            self.assertEqual(list(draws), [])

    def test_two_who_cast_together_need_the_mp_both(self):
        rule = self.rules.ff4_together
        move = {"free": True, "group": [(57, 1, 50), (59, 1, 50)], "needs": {1: [430]}, "costs": {57: 20, 59: 10}, "else": 221}
        for mp, number, wanted in ((25, 0, 57), (25, 50, 59), (15, 0, 221), (15, 50, 59)):
            party = [{"paired": True, "mp": 99}, {"paired": True, "mp": mp}, {"paired": False, "mp": 0}]
            self.assertEqual(rule({}, {"conditions": [430]}, party, move, lambda a, b: number), wanted)

    def test_knives_and_bows_of_final_fantasy_v_lose_their_agility(self):
        """Level 99 x agility 50 = 4,950 is cut to one byte (86) before it is divided by 128: 99 x 40 / 128 + 0 + 2 = 32 blows instead of 70."""
        rule = tool("pr_rules_ff5").formula
        case = {"user": dict(level=99, power=40, agility=50, mp=0), "target": {}, "word": "DAGGER", "critical": False}
        self.assertEqual(rule({}, "Multiply16", case, lambda a, b: 0)[0], 32)
        case["user"]["agility"] = 53                                                          # 5,247 -> 127: still nothing
        self.assertEqual(rule({}, "Multiply16", case, lambda a, b: 0)[0], 32)

    def test_goblin_punch_of_final_fantasy_v_at_the_same_level(self):
        rule = tool("pr_rules_ff5").beside
        ability = dict(id=400, word="GOBLIN_PUNCH", system=3, ai=1, accuracy=128, type=504, element=0, elements=[], range=1, flags=[])
        weapon = dict(word="SWORD", flags=0, attack=50, category=1, elements=[], species=[], back=False)
        user = dict(party=True, level=30, power=30, agility=30, conditions=[], wears=[], ids=[], abilities=[], pieces=[], corps=1, races=[])
        user["worn races"] = []
        target = dict(party=False, level=30, conditions=[], wears=[], abilities=[], defense=20, races=[], elements={}, safe=False, corps=1, stopped=False, shell=False, withstands=[])
        case = {"ability": ability, "word": "GOBLIN_PUNCH", "A": 0, "critical": 0, "weapon": weapon, "item": None, "user": user, "target": target, "chance": 100, "dodge": 0, "attack": 50, "defense": 20,
                "count": 9, "shield": 0, "leans": True, "magic weapon": False, "own side": False, "all": False, "in battle": True, "weak": 0, "weak to": [], "by weapon": False, "sure": True, "times": 1.0,
                "gil": 0, "kept": 0, "actor": dict(ids=[], abilities=[]), "enhances": {}, "field": [], "whole": [], "sword": None, "takes": False, "lays": 0, "hands": (0, 0), "arms": []}
        self.assertEqual(rule({}, case, lambda a, b: 50)[0][:3], (0, 400, 0))                 # attack x 8, no defense
        self.assertEqual(rule({}, dict(case, target=dict(target, level=31)), lambda a, b: 50)[0][:3], (0, 50, 20))

    def test_what_a_word_of_final_fantasy_v_does_besides(self):
        rule = tool("pr_rules_ff5").effect
        target = {"party": True, "level": 9, "hp": 500, "max hp": 800, "plain max hp": 800, "max mp": 90, "undead": True, "safe": False, "bears": [], "elements": {}, "withstands": {5: 1}, "wears": []}
        case = {"A": 90, "B": 20, "C": 4, "value": 0, "own": 0, "ability": 1, "word": "", "elements": [], "user": dict(level=30, hp=1, elements=[]), "target": target, "bearer": dict(hp=1), "all": False,
                "in battle": True, "field": [1], "conditions": {5: 5, 34: 34}, "group": [], "turned": []}
        self.assertEqual(rule({}, "Golem", case, None), ((2, 0, None, 0, 0), {"field": [("remove", 1), ("add", 1, 1600)]}))       # level x B + 1,000; the old one goes
        self.assertEqual(rule({}, "CureDead", case, lambda a, b: 10)[0][0], 3)                # an undead that resists being raised is not killed by it ...
        self.assertEqual(rule({}, "CureDead", dict(case, target=dict(target, wears=[225])), lambda a, b: 10)[0][0], 10)            # ... unless it wears the Bone Mail
        self.assertEqual(rule({}, "HealAll", case, lambda a, b: 4)[0][:2], (1, 495))

    def test_gil_toss_of_final_fantasy_vi_is_paid_only_when_it_hits(self):
        rule = tool("pr_rules_ff6_words").word
        user = dict(party=True, level=10, conditions=[]); target = dict(party=False, conditions=[]); target["shuts out"] = False
        case = {"user": user, "targets": [target, target], "ability": dict(id=15, A=0, B=0, C=0), "item": None, "gil": 5000, "lost gil": 0, "purse": 0, "answers": [(120, 0, 1), (0, 2, 0)]}
        out, _own, also, asked = rule({}, "GIL_THROW", case, None)
        self.assertEqual((out[0], also, asked), ((120, 0, 1), [("pays", 300)], [("fixed spell", 300)] * 2))          # 10 x 30 gil, twice as much for two
        self.assertEqual(rule({}, "GIL_THROW", dict(case, answers=[(0, 2, 0)] * 2), None)[2], [])

    def test_flare_star_of_final_fantasy_vi_goes_by_the_level_of_each_target(self):
        rule = tool("pr_rules_ff6_words").word
        targets = [dict(party=True, level=level, conditions=[]) for level in (50, 10)]
        case = {"user": dict(party=False, conditions=[]), "targets": targets, "ability": dict(id=335, elements=[1]), "item": None, "answers": [], "elements": [(2000, 0), (400, 3)]}
        out, _own, also, _asked = rule({}, "FLARE_STAR", case, None)
        self.assertEqual(also, [("elements", 0, 2000, [1]), ("elements", 1, 400, [1])])       # level x 80 / 2 targets
        self.assertEqual(out, {0: (2000, 0, 1), 1: (400, 3, 1)})

    def test_lv_holy_of_final_fantasy_vi_goes_by_the_last_digit_of_the_gil(self):
        rule = tool("pr_rules_ff6_words").levels
        self.assertEqual([rule({}, "LEVEL_RANDOM_HOLY", 48, gil) for gil in (12346, 12345, 12340)], [True, False, False])
        self.assertTrue(rule({}, "LEVEL5", 45, 1))

    def test_the_magic_lamp_of_final_fantasy_v_ends_with_egg_chop(self):
        rule = tool("pr_rules_words").lamp
        self.assertEqual([rule({}, 23, used) for used in (0, 13, 31, 32, 99)], [(654, 1), (640, 14), (640, 32), (576, 33), (576, 100)])
        self.assertIsNone(rule({}, 22, 0))

    def test_dispel_of_final_fantasy_leaves_the_weakness_one_is_born_with(self):
        case = {"born": {1: 1, 2: 3}, "now": {1: 3, 2: 3, 3: 0}, "marks": [{"kind": 20, "elements": {1: 3}, "conditions": {}}, {"kind": 21, "elements": {4: 1}, "conditions": {}}]}
        self.assertEqual(tool("pr_rules_words").dispel_1({}, case), [("ends", 20), ("element", 1, 1), ("element", 2, 0), ("conditions", 7)])

    def test_brave_blade_and_chicken_knife_of_final_fantasy_v(self):
        rule = tool("pr_rules_numbers").member_5
        member = {"hands": {1: {"empty": False, "id": 37, "attack": 150}, 2: None}, "fled": 0, "brave": 0, "relief": 0, "top": 255, "standard": 150, "contents": []}
        self.assertEqual([rule({}, "attack", dict(member, brave=fled, relief=relief)) for fled, relief in ((0, 0), (40, 0), (40, 50), (200, 0), (0, 500))], [150, 110, 120, 0, 150])
        knife = {"hands": {1: {"empty": False, "id": 14, "attack": 0}, 2: None}}
        self.assertEqual([rule({}, "attack", dict(member, **knife, fled=fled)) for fled in (0, 100, 300)], [0, 50, 127])

    def test_an_imp_of_final_fantasy_vi_is_at_home_in_its_own_things_alone(self):
        rule = tool("pr_rules_numbers").member_6
        hand = lambda number, attack: {"empty": False, "id": number, "attack": attack, "accuracy": 0, "critical": 0}
        member = {"hands": {1: hand(38, 253), 2: hand(5, 100)}, "arm": 1, "born": {}, "armor": [], "relics": []}
        self.assertEqual([rule({}, "weapons", dict(member, imp=imp)) for imp in (True, False)], [254, 101])

    def test_the_attack_of_final_fantasy_vi_may_pass_its_limit(self):
        numbers = tool("pr_rules_numbers")
        parts = {"born": 0, "grown": 0, "job": 0, "now": 0, "worn": 0, "brought": 50, "arms": 250, "skill": 0, "both": 1, "raw": True}
        self.assertEqual([numbers.sums(n)({"MAX_ATTACK": 255}, "attack", parts) for n in (4, 6)], [255, 300])

    def test_the_order_of_a_turn(self):
        """Agility and a number from 0 to 40; whoever defends first; what goes above the limit of monsters in a row is lost."""
        rule = tool("pr_rules_turns").turn
        acts = [{"monster": True, "agility": 50, "kind": 1}, {"monster": True, "agility": 40, "kind": 1}, {"monster": False, "agility": 10, "kind": 1}, {"monster": False, "agility": 1, "kind": 5}]
        draws = iter([0, 0, 25, 0])
        self.assertEqual(rule({"ENEMY_CONTINUOUS_ACT_TIMES_LIMIT_2": 2}, acts, 2, 0, 0, lambda a, b: next(draws)), ([3, 0, 1, 2], 0))
        self.assertEqual(rule({"ENEMY_CONTINUOUS_ACT_TIMES_LIMIT_2": 1}, acts, 2, 0, 0, lambda a, b: 0), ([3, 0, 2], 0))
        song = [dict(acts[0]), dict(acts[2], kind=11)]
        self.assertEqual(rule({"ENEMY_CONTINUOUS_ACT_TIMES_LIMIT_1": 1}, song, 1, 0, 0, lambda a, b: 0, True)[0], [1, 0])

    def test_the_gauge_of_final_fantasy_iv(self):
        limits = {"ATP_COEFFICIENT": 32, "ENEMY_ATP_COEFFICIENT": 1, "MAX_HIGH_SPEED": 100, "MAX_LOW_SPEED": 50}
        figure = {"agility": 32, "weight": 0, "monster": False, "boss": False, "speeds": [], "pace": 1.0, "time": 1.0}
        rule = tool("pr_rules_turns").gauge(4)
        self.assertEqual(rule(limits, figure), 60.0)                                         # 30 x (32 / 32 + 1) in a second
        self.assertAlmostEqual(rule(limits, dict(figure, speeds=[-10] * 9)), 30.0)           # Slow stops at a half

    def test_doing_in_final_fantasy_ii(self):
        """A shield learns with the sword beside it, a bare hand beside a sword does not; blows of luck bring hit points."""
        rule = tool("pr_rules_growth").practice_2
        act = {"right": 1, "left": "shield", "hit": "right"}
        case = {"logs": [act] * 3, "points": {0: 0, 6: 0, 7: 0}, "rank": 1, "ladder": [0, 50]}
        self.assertEqual(rule({}, "weapons", case, None), {0: 13, 6: 13, 7: 0})
        case["logs"] = [{"right": 1, "left": 43, "hit": "left"}] * 3
        self.assertEqual(rule({}, "weapons", case, None), {0: 0, 6: 0, 7: 0})
        body = {"hurt": 50, "highest": 100, "vitality": 12, "natural": (100, 12), "fights": 0, "by fights": False}
        limits = {"MAX_HP": 9999, "MAX_VITALITY": 99}
        self.assertEqual([rule(limits, "hit points", body, lambda a, b, n=n: n) for n in (1, 2)], [(0, 0, 0), (12, 1, 0)])

    def test_an_esper_of_final_fantasy_vi_brings_hundredths_of_a_level(self):
        grown = {k: 0 for k in ("hit points", "magic points", "strength", "vitality", "agility", "intelligence", "spirit", "magic", "luck")}
        level = {"kinds": (1, 1, 1), "hit points": (40, 0), "magic points": (7, 0)}
        case = {"old": 5, "new": 6, "id": 1, "seed": 3, "grown": grown, "rows": {6: level}, "esper": 85}
        out = tool("pr_rules_growth").grow_6({}, case, type("Chance", (), {"seed": lambda self, x: None})())
        self.assertEqual((out["hit points"], out["magic points"]), (60, 7))

    def test_what_an_act_asks(self):
        """A healing spell hands over its power, its rank and nothing else; the fallen are out of its reach; in FINAL FANTASY V an act that is no word misses."""
        rules = tool("pr_rules_between")
        case = {"act": "healing", "away": [], "ability": True, "target conditions": [], "user conditions": [], "races": [], "set": {}, "condition": 0, "overlaps": False, "given": [0, 0]}
        asks, answer, _hand = rules.between_1({}, case)
        self.assertEqual([(a, b["baseValue"], b["rank"]) for a, b in asks], [("RecoveryExection", "ability.standard_value", "info.rank")])
        self.assertEqual(answer[1], rules.HEALING)
        self.assertEqual(rules.between_1({}, dict(case, away=[5], **{"target conditions": [5]}))[0], [])
        spell = dict(case, act="spell", set={"ability.attribute_id": 9})
        self.assertEqual((rules.between_1({}, spell)[1][1], len(rules.between_1({}, dict(spell, races=[5]))[0])), (rules.MISS, 1))      # Dia, on the living and on the undead

    def test_a_rule_that_asks_for_more_chance_than_the_program_fails(self):
        with self.assertRaises(ValueError):
            self.rules.Again([])(0, 5)


@unittest.skipUnless(STEAM and importlib.util.find_spec("unicorn"), "set FFPR_STEAM to the folder with the Steam folders of the Pixel Remasters and install unicorn")
class RetailTests(unittest.TestCase):
    def test_the_rules_beside_the_routines_of_the_program(self):
        rules = tool("pr_rules")
        for number in sorted(rules.RULES):
            folder = Path(STEAM) / ("FINAL FANTASY%s PR" % ROMAN[number - 1])
            if not folder.is_dir():
                continue
            for title, routine, cases, differ, first, share in rules.test(str(folder), 200):
                with self.subTest(game=number, rule=title):
                    self.assertEqual(differ, 0, first)
                    self.assertGreater(share, {"Tapir": 0.15, "what a member gains with a level": 0.25}.get(title, 0.3))       # the rest is error handling, or another rule of the same routine; Tapir's is mostly left over from the fourth game, and III's gain of a level also hands out abilities (not written out)



class PageTests(unittest.TestCase):
    """The page Rules of Battle: every rule in words, and to try."""

    def test_every_rule_is_told_and_answers(self):
        from ffd.titles.pixel import rules as page
        told = 0
        for n in range(1, 7):
            found = page.rules(n)
            self.assertEqual(len(found), len(tool("pr_rules").RULES[n]))
            self.assertEqual([page.GROUPS.index(r.group) for r in found], sorted(page.GROUPS.index(r.group) for r in found))
            for rule in found:
                self.assertGreater(len(rule.words), 100, (n, rule.title))
                case = rule.case(1)
                self.assertEqual(len(rule.inputs), len(case) - 1, (n, rule.title))
                self.assertTrue(page.rows(case[0], (0,)))
                spread = rule.spread(case, 20)
                self.assertIn(sum(spread.values()), (1, 20))
                page.in_short(rule, spread)
                told += 1
        self.assertEqual(told, 105)

    def test_a_case_can_be_changed(self):
        from ffd.titles.pixel import rules as page
        rule = page.rules(1)[0]
        self.assertEqual((rule.title, rule.inputs), ("one attack with a weapon", ("user", "target", "weapon")))
        case = page.changed(page.changed(rule.case(0), (0, "attack"), 10), (1, "defense"), 500)
        self.assertEqual((case[0]["attack"], case[1]["defense"], rule.case(0)[0]["attack"]), (10, 500, rule.case(0)[0]["attack"]))
        for path, value in ((0, "critical"), 0), ((0, "multiplier"), 1), ((0, "speed"), 1), ((0, "accuracy"), 255), ((1, "evasion"), 0), ((0, "conditions"), []), ((1, "conditions"), []):
            case = page.changed(case, path, value)
        self.assertRegex(page.in_short(rule, rule.spread(case, 200)), r"^1 to 20, 1\.\d in the mean; a hit 99")            # a critical blow (1 in 201) goes through any armour
        drawn = rule.answer(case)[1]
        self.assertEqual([d[:2] for d in drawn[:2]], [(0, 201), (0, 11)])

    def test_what_is_typed(self):
        from ffd.titles.pixel.rules import changed, plain, rows, typed
        self.assertEqual([typed("12", 3), typed("1.5", 3), typed("[1, 2]", []), typed("sword", "axe"), typed("1", False), typed("None", 4)], [12, 1.5, [1, 2], "sword", True, None])
        for text, before in (("sword", 3), ("3", []), ("4", {}), ("[1]", "axe")):
            with self.assertRaises(ValueError):
                typed(text, before)
        self.assertEqual(rows({"a": 1, "b": {"c": [2, 3]}, "d": [{"e": 4}], "f": {}}), [(("a",), 1), (("b", "c"), [2, 3]), (("d", 0, "e"), 4), (("f",), {})])
        self.assertEqual(changed(({"a": (1, 2)}, 3), (0, "a"), (5, 6)), ({"a": (5, 6)}, 3))
        self.assertEqual(plain("A **bold** [link](x.md) and\nmore `code`.\n\n1. One\n   goes on\n2. Two"), "A bold link and more code.\n\n1. One goes on\n2. Two")

    def test_the_page_opens(self):
        import tkinter as tk
        from ffd.data.ffdata import FFData
        from ffd.titles.pixel import views
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        try:
            page = views.Pr2RulesTab(root, FFData())
            page.on_data_change()
            root.update()
            self.assertEqual(page.rule.title, "one attack with a weapon")
            self.assertIn("the program answered", page.which.cget("text"))
            page.change((0, "attack") if "attack" in page.case[0] else (0, "speed"), "7")
            self.assertIn("changed", page.which.cget("text"))
            page._case(-1)
            self.assertEqual(page.number, len(page.rule.kept) - 1)
            self.assertTrue(page.answers.get_children())
        finally:
            root.destroy()


    def test_the_calculator_has_its_fields(self):
        import tkinter as tk
        from ffd.data.ffdata import FFData
        from ffd.titles.pixel import views
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        try:
            for n in range(1, 7):
                page = getattr(views, f"Pr{n}CalculatorTab")(root, FFData())
                page.on_data_change()
                self.assertIn("Load the Steam folder", page.small.cget("text"))
                self.assertEqual(("level" in page.vars, "job" in page.vars, "relic" in page.vars), (n != 2, n in (1, 3, 5), n == 6))
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
