"""Event scripts of Final Fantasy for Game Boy Advance, for Script Tools: the lists and numbers of the WonderSwan Color, and a new one from
9000 on. A command brings its own length here and another layout of its values; the words come from FFSentinel's reader."""
from __future__ import annotations

from ...services.scripts import BscLine
from ..ff1wsc.scripts import BATTLE, BY_MAP, CALL, COMMON, FLAG, GO, JUMP, OWN, SHARED, THING, Ff1WscAiService, Ff1WscEventService
from ..ffsentinel import tool
from ..wsc_common import WscEventService

NEW = 5
LISTS = {SHARED: ("people", "Scripts that people and squares share, from 5000"), OWN: ("squares", "Scripts of single squares and people, from 8000"), COMMON: ("common", "Common scripts, from 4000"), NEW: ("more", "Scripts that are new here, from 9000")}
SAY, ASK = 0x05, 0x29
SPELL_LOT, ACT_LOT = 200, 128              # a spell or an act comes when its chance is above a lot of so many (79C74, 79CBE)
LAST_MASTER = 195                          # the first of the eight forms of the master of Labyrinth of Time, of the PSP line


class Ff1GbaEventService(Ff1WscEventService):
    USAGE = ("items", "flag", "dialogue", "formations", "map", "spells", "op")

    def __init__(self, game):
        WscEventService.__init__(self, game)
        book = game.book["scripts"]
        self.groups = {name: (book["counts"][name], first) for first, _many, _at, name in book["groups"]}

    def maps(self):
        own = [(BY_MAP, 0, m) for m in self.game.every_map if self._starts(m)]
        return own + [(group, 0, i) for group, (name, _label) in LISTS.items() for i in range(-(-self.groups[name][0] // self.BLOCK))]

    @staticmethod
    def group_label(group):
        return "Maps: on entering, their people and squares" if group == BY_MAP else LISTS[group][1]

    def _numbers(self, group, block):
        count, first = self.groups[LISTS[group][0]]
        return range(first + block * self.BLOCK, first + min(block * self.BLOCK + self.BLOCK, count))

    # ------------------------------------------------------------ commands
    @staticmethod
    def at(place):
        return f"{place:05X}"

    def _does(self, op, values):
        return [op, values.hex()]

    def _deed(self, op, values):
        found = self.game.rom.deed(op, values)
        if found and found[0] == "thing":
            return (*found[:2], self._older.get(found[2], ("new", found[2])))
        return found

    @property
    def _older(self):
        """Number of a thing here -> on the WonderSwan Color."""
        if not hasattr(self, "_things"):
            first = tool("ff1_gba").FIRST
            self._things = {first[kind] + new: int(old) for kind, pairs in self.game.book["from_wsc"].items() if kind in first for old, new in pairs.items()}
        return self._things

    def told(self, op, v):
        """(a command in words, links)"""
        game, deed = self.game, self.game.rom.deed(op, v)
        if op in (SAY, ASK):
            number = game.text_place["lines"] + deed[1]
            return f"{'says' if op == SAY else 'asks'} text {number} {game.own('lines', deed[1])}", [("dialogue", number)]
        if op == GO and len(deed) > 1:
            return f"goes to map {deed[1]} {game.place(deed[1])} at {deed[2]},{deed[3]}", [("map", deed[1])]
        if op == FLAG:
            return game.rom.say(op, v), [("flag", deed[1])] if deed[2] < 4 else []
        if op == BATTLE:
            formation, ground = game.rom.fixed(deed[1])
            return f"a battle: {formation} {game.tables.met(formation)}, on ground {ground}", [("formations", game.tables.formation_of(formation)[0])]
        if op == THING:
            return f"{'the party gets' if deed[1] < 2 else 'if the party has no'} {game.item(deed[2])}", [("items", deed[2])]
        if op in (JUMP, CALL):
            return game.rom.say(op, v), []
        return game.rom.say(op, v), []

    def place_of(self, number):
        try:
            return self.game.rom.script_at(number)
        except IndexError:
            return None

    # ------------------------------------------------------------ events
    def _square(self, t):
        game = self.game
        if "formation" in t:
            return [(-1, f"       a battle: {t['formation']} {game.tables.met(t['formation'])}", [("formations", game.tables.formation_of(t["formation"])[0])])]
        out = []
        for s in t.get("shops", ()):
            kind, goods = game.rom.shop(s)
            depth = "" if len(t["shops"]) == 1 else f", on floors {10 * (s - t['shops'][0]) + 1} to {10 * (s - t['shops'][0]) + 10}"
            out.append((-1, f"       shop {s}: {kind}{depth}", [("shops", s)]))
            out += [(-1, f"           {gil} gil  {name}", [(table, n)]) for table, n, name, gil in map(game.ware, goods)]
        return out

    def events(self, group, number):
        if group == BY_MAP:
            return {"events": [self._event(n, title, start if isinstance(start, list) else self.lines(start)) for title, n, start in self._starts(number) if start is not None]}
        places = ((n, self.game.rom.script_at(n)) for n in self._numbers(group, number))
        return {"events": [self._event(n, f"script {n}", self.lines(place)) for n, place in places if place is not None]}


class Ff1GbaAiService(Ff1WscAiService):
    RULE = "the rule of every monster, with the numbers of this version (its program draws the lots of the Java of the old Android version)"
    FIRST_SPELL = 0

    def listing(self, _bank, slot):
        rom, whom = self.game.rom, tool("ff1_nes").BOOK["whom"]
        monster, lines = rom.row("monsters", slot), [BscLine(0, "", self.RULE, "turn")]
        add = lambda text: lines.append(BscLine(len(lines), "", "  " + text, ""))
        add("held or asleep: it does nothing; confused: it strikes one of its own side")
        add(f"runs when {monster['morale']} - level of the first member, plus 0 to 49, is below 80, unless the formation forbids to run")
        if slot >= LAST_MASTER:
            add("the master of Labyrinth of Time: every fifth round it seals")
        if monster["acts"] != 0xFF:
            spell, act, spells, acts = rom.acts(monster["acts"])
            for chance, of, listed, what in ((spell, SPELL_LOT, spells, "a spell, unless it is silent,"), (act, ACT_LOT, [a + 65 for a in acts], "an act")):
                if chance and listed:
                    add(f"else {what} in {min(chance, of)} of {of} cases, in this order and from the front again:")
                    lines += [BscLine(len(lines) + k, f"{s:02x}", f"      {self.game.act(s)}, on {whom.get(str(rom.row('spells', s)['whom']), 'one')}", "") for k, s in enumerate(listed)]
        add("else it strikes a member who stands: the first in 100 of 200 cases, the second in 50, the third and the fourth in 25 each")
        return {"slot": slot}, lines
