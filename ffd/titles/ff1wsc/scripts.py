"""Event scripts of Final Fantasy for the WonderSwan Color, for Script Tools.

Everything on a map that does something names a script by its number: 4000 on the common ones, 5000 on those that people and squares
share, 8000 on those of one square each; every map has one more that runs when it opens. The commands are named by FFSentinel's
``ff1_wsc.json`` (their lengths are certain, most names say what the routine does). Monsters have no scripts.
"""
from __future__ import annotations

from ...services.scripts import BscLine
from ..ffsentinel import tool
from ..wsc_common import WscEventService
from .data import Ff1WscGame

BY_MAP, SHARED, OWN, COMMON, FIRST = range(5)          # the groups of the event tree
SAY, ASK, GO, FLAG, BATTLE, THING, JUMP, CALL = 0x05, 0x29, 0x03, 0x2D, 0x2B, 0x37, 0x0C, 0x48
#: group -> (its list in the JSON, label)
LISTS = {SHARED: ("people", "Scripts that people and squares share, from 5000"), OWN: ("squares", "Scripts of single squares and people, from 8000"), COMMON: ("common", "Common scripts, from 4000"),
         FIRST: ("first", "On walking through a way: 0 none, 1 any")}
PASSING = 4                                            # the flag command's kinds from here on are flags that last as long as the map


class Ff1WscEventService(WscEventService):
    def __init__(self, game: Ff1WscGame):
        super().__init__(game)
        self.groups = {name: (count, first) for name, _at, count, first in game.book["scripts"]["groups"]}

    def maps(self):
        own = [(BY_MAP, 0, m) for m in self.game.every_map if self._starts(m)]
        return own + [(group, 0, i) for group, (name, _label) in LISTS.items() for i in range(-(-self.groups[name][0] // self.BLOCK))]

    @staticmethod
    def group_label(group):
        return "Maps: on entering, their people and squares" if group == BY_MAP else LISTS[group][1]

    def _numbers(self, group, block):
        count, first = self.groups[LISTS[group][0]]
        return range(first + block * self.BLOCK, first + min(block * self.BLOCK + self.BLOCK, count))

    def map_label(self, group, _pack, number):
        if group == BY_MAP:
            return self.game.map_label(number)
        numbers = self._numbers(group, number)
        return f"scripts {numbers[0]} to {numbers[-1]}"

    # ------------------------------------------------------------ commands
    def _read(self, start):
        seen, bad = self.game.rom.walk([start])
        return [self._line(self.at(p), op, values) for p, (op, values, _next) in sorted(seen.items())] + [(-1, f"{self.at(p)}  cannot be read: {why}", []) for p, why in bad]

    @staticmethod
    def at(place):
        return f"{place:04X}"

    @staticmethod
    def _does(op, values):
        return tool("ff1_psx").alike(op, values)

    @staticmethod
    def _deed(op, values):
        return tool("ff1_gba").deeds_there(op, values)

    def told(self, op, v):
        """(a command in words, links)"""
        game = self.game
        if op in (SAY, ASK) and v[0] >= game.book["texts"]["lines"]["count"]:
            return f"says line {v[0]}, behind the end of the list", []
        if op in (SAY, ASK):
            number = game.text_place["lines"] + v[0]
            return f"{'says' if op == SAY else 'asks'} text {number} {game.said('lines', v[0])}", [("dialogue", number)]
        if op == GO and v[0]:
            return f"goes to map {v[1]} {game.place(v[1])} at {v[2]},{v[3]}", [("map", v[1])]
        if op == FLAG:
            return game.rom.told(op, v), [] if v[1] & PASSING else [("flag", v[0])]
        if op == BATTLE:
            formation = game.rom.b[game.rom.at(game.book["encounters"]["fixed"]) + 2 * v[0]]
            return f"a battle: {formation} {game.tables.met(formation)}", [("formations", game.tables.formation_of(formation)[0])]
        if op == THING:
            return f"the party {'loses' if v[0] else 'gets'} {game.item(v[1])}", [("items", v[1])]
        return game.rom.told(op, v), []

    def place_of(self, number):
        """Where the script of an element's number stands in the program, or ``None``."""
        try:
            return self.game.rom.script_at(number)
        except IndexError:
            return None

    def first(self, number):
        """The first line that a script says, by the way it is written; ``None`` when it says nothing."""
        start = self.place_of(number)
        links = (n for _op, _text, links in (self.lines(start) if start is not None else ()) for kind, n in links if kind == "dialogue")
        found = next(links, None)
        return None if found is None else found - self.game.text_place["lines"]

    # ------------------------------------------------------------ events
    def _starts(self, number):
        """[(title, number of the script, its place or its lines)] of what a map can start."""
        out, found = [], self.game.objects(number)
        opens = self.game.rom.script_at(number, "enter")
        if len(self.lines(opens)) > 1:
            out.append(("when the map opens", number, opens))
        for p in found["people"]:
            if p["number"]:
                out.append((f"person at {p['x']},{p['y']}", p["number"], self.place_of(p["number"])))
        for t in found["triggers"]:
            out.append((f"{'asked' if t['asked'] else 'square'} at {t['x']},{t['y']}", t["number"], self._square(t) or self.place_of(t["number"])))
        return out

    def _square(self, t):
        """What the program itself does on a square: a shop or a battle."""
        game = self.game
        if "formation" in t:
            return [(-1, f"      a battle: {t['formation']} {game.tables.met(t['formation'])}", [("formations", game.tables.formation_of(t["formation"])[0])])]
        out = []
        for s in t.get("shops", ()):
            kind, goods = game.rom.shop(s)
            out.append((-1, f"      shop {s}: {game.book['shops']['kinds'][str(kind)]}" + (", once a flag of the story is set" if t["shops"][0] != s else ""), [("shops", s)]))
            for x in goods:
                spell = kind in (4, 5)
                gil = game.rom.row("spell_prices", x - 1)["gil"] if spell else game.rom.price(x)
                out.append((-1, f"          {gil} gil  {game.act(x) if spell else game.item(x)}", [("spells", x) if spell else ("items", x)]))
        return out

    def events(self, group, number):
        if group == BY_MAP:
            return {"events": [self._event(n, title, start if isinstance(start, list) else self.lines(start)) for title, n, start in self._starts(number) if start is not None]}
        name = LISTS[group][0]
        return {"events": [self._event(n, f"script {n}", self.lines(self.game.rom.script_at(n, name))) for n in self._numbers(group, number)]}

    def _label(self, kind, n):
        return f"shop {n}" if kind == "shops" else f"spell {n} {self.game.act(n)}" if kind == "spells" else super()._label(kind, n)


class Ff1WscAiService:
    """What a monster does is a rule of the program and a row of spells and acts; the listing gives both for each."""

    RULE = "the rule of every monster, with its own numbers (that of the Famicom; the program's own was read, not run)"
    FIRST_SPELL = 1                        # number of the first row of the spells

    def __init__(self, game: Ff1WscGame):
        self.game = game

    def scripts(self, _bank):
        return [(i, self.game.tables.name("monsters", i), False) for i in range(self.game.rom.count("monsters"))]

    def listing(self, _bank, slot):
        rom, whom = self.game.rom, tool("ff1_nes").BOOK["whom"]
        monster = rom.row("monsters", slot)
        lines = [BscLine(0, "", self.RULE, "turn")]
        add = lambda text: lines.append(BscLine(len(lines), "", "  " + text, ""))
        add("asleep: it may wake, with the chance of a member; confused: it throws its fire at one of its own side")
        add(f"runs when {monster['morale']} - 2 x (level of the first member who stands - 1), plus 0 to 50, is below 80")
        if monster["acts"] != 0xFF:
            spell, act, spells, acts = rom.acts(monster["acts"])
            for chance, listed, what in ((spell, spells, "a spell"), (act, [a + 65 for a in acts], "an act")):
                if chance and listed:
                    add(f"else {what} in {chance} of 129 cases, in this order and from the front again:")
                    for s in listed:
                        lines.append(BscLine(len(lines), f"{s:02x}", f"      {self.game.act(s)}, on {whom.get(str(rom.row('spells', s - self.FIRST_SPELL)['whom']), 'one')}", ""))
        add("else it strikes a member who stands: the first in 4 of 8 cases, the second in 2, the third and the fourth in 1 each")
        return {"slot": slot}, lines

    def stepper(self, *_a, **_k):
        raise NotImplementedError("the monsters of this game have no scripts to step through")
