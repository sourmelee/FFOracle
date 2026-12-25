"""Event scripts of Final Fantasy II for the WonderSwan Color, for Script Tools.

This version tells its story by scripts, where the Famicom has routines and a list of scenes: 196 scripts of people and 541 that squares,
maps and other scripts call. The commands are named by FFSentinel's ``ff2_wsc.json`` (their lengths are certain, most names say what the
routine does). Monsters have no scripts.
"""
from __future__ import annotations

from ...services.scripts import BscLine
from ..ff2nes.data import SERVICE
from ..ffsentinel import tool
from ..wsc_common import WscEventService
from .data import Ff2WscGame

BY_MAP, PEOPLE, FIELD = range(3)           # the groups of the event tree
#: group -> (its list in the JSON, what is added to a number that calls it, label)
LISTS = {PEOPLE: ("people", 0x8000, "Scripts of people"), FIELD: ("field", 0, "Scripts of squares, maps and scenes")}
SAY, FLAG, FLAGS_AT = (0x05, 0x5D), (0x0F, 0x36), 0x091C
GO, BATTLE, GET, LOSE, JOINS, SONG = (0x09, 0x80, 0x96), 0x30, 0x42, 0x43, 0x3E, 0x17
MEMBER_WITH_LEON = 9


class Ff2WscEventService(WscEventService):
    USAGE = ("items", "flag", "dialogue", "formations", "map", "event", "op")
    LISTS, FLAGS_AT = LISTS, FLAGS_AT

    def __init__(self, game: Ff2WscGame):
        super().__init__(game)
        self.places = self._lists()

    def _lists(self) -> dict:
        """List of scripts -> their places."""
        self.base = {name: int(self.game.book["scripts"][name]["at"], 16) & 0xFF0000 for name, _add, _label in self.LISTS.values()}
        return {name: self.game.rom.scripts(name) for name in self.base}

    def maps(self):
        own = [(BY_MAP, 0, m) for m in self.game.every_map if self._starts(m)]
        return own + [(group, 0, i) for group, (name, _add, _label) in self.LISTS.items() for i in range(-(-len(self.places[name]) // self.BLOCK))]

    def group_label(self, group):
        return "Maps: their people and squares" if group == BY_MAP else self.LISTS[group][2]

    def _numbers(self, group, block):
        return range(block * self.BLOCK, min(block * self.BLOCK + self.BLOCK, len(self.places[self.LISTS[group][0]])))

    def map_label(self, group, _pack, number):
        if group == BY_MAP:
            return self.game.map_label(number)
        numbers = self._numbers(group, number)
        return f"scripts {numbers[0]} to {numbers[-1]}"

    def _called(self, group, number):
        return self.LISTS[group][1] + number

    # ------------------------------------------------------------ commands
    def start(self, number):
        """(list, place) of a script by the number that calls it: from 8000 on those of people."""
        name = "people" if number & 0x8000 else "field"
        n = number & 0x7FFF
        return (name, self.places[name][n]) if n < len(self.places[name]) else None

    def _walk(self, name, place):
        return self.game.rom.walk(self.base[name], [place])

    def _read(self, start):
        seen, _called, bad = self._walk(*start)
        return [self._line(f"{p:04X}", op, values) for p, (op, values, _next) in sorted(seen.items())] + [(-1, f"{p:04X}  cannot be read: {why}", []) for p, why in bad]

    def _does(self, op, values):
        return tool("ff2_psx").alike(self.game.rom, op, values)

    def told(self, op, v):
        """(a command in words, links)"""
        game, words = self.game, self.game.book["commands"]["%02X" % op]
        text, links = game.rom.told(op, v), []
        if op in SAY and v[0] < game.book["texts"]["lines"]["count"]:
            number = game.text_place["lines"] + v[0]
            return f"{'says' if op == SAY[0] else words['name']} text {number} {game.said('lines', v[0])}", [("dialogue", number)]
        if op in GO:
            return f"{words['name']}: {v[0]} {game.place(v[0])} at {v[1]},{v[2]}", [("map", v[0])]
        if op == BATTLE:
            return f"a battle: {v[0]} {game.tables.met(v[0])}", [("formations", game.tables.formation_of(v[0])[0])]
        if op in (GET, LOSE):
            return f"the party {'gets' if op == GET else 'loses'} {game.item(v[0])}", [("items", v[0])]
        if op == JOINS:
            return f"{game.tables.row('party', v[1]).name if v[1] <= MEMBER_WITH_LEON else v[1]} joins at place {v[0]}", [("party", v[1])]
        for k, (kind, value) in enumerate(zip(words["args"], v)):
            if kind == "s":
                links.append(("event", value))
            elif kind == "f" and value == self.FLAGS_AT:         # the number of the flag comes behind the field it is in
                links.append(("flag", v[k + 1]))
        return text, links

    def first(self, number):
        """The first line that a script says, by the way it is written; ``None`` when it says nothing."""
        start = self.start(number)
        found = next((n for _op, _text, links in (self.lines(start) if start else ()) for kind, n in links if kind == "dialogue"), None)
        return None if found is None else found - self.game.text_place["lines"]

    def songs_of(self, number) -> list:
        """The songs that the scripts of a map play, with those they call."""
        out, seen = [], set()
        todo = [self.start(n) for n in [*(p["script"] for p in self.game.objects(number)["people"]), *(t["script"] for t in self.game.objects(number)["triggers"])] if isinstance(n, int)]
        while todo:
            start = todo.pop()
            if start is None or start in seen:
                continue
            seen.add(start)
            for op, text, links in self.lines(start):
                todo += [self.start(n) for kind, n in links if kind == "event"]
                if op == SONG:
                    out.append(int(text.split()[-1]))
        return list(dict.fromkeys(out))

    # ------------------------------------------------------------ events
    def _starts(self, number):
        """[(title, number of the script, its lines)] of what a map can start."""
        out, found = [], self.game.objects(number)
        for p in found["people"]:
            if p["script"] is not None and self.start(p["script"]):
                out.append((f"person at {p['x']},{p['y']}", p["script"] & 0x7FFF, (self._wares(p["serves"]) if p["serves"] in self.game.SHOPS else []) + self.lines(self.start(p["script"]))))
        for t in found["triggers"]:
            if isinstance(t["script"], int) and self.start(t["script"]):
                out.append((f"square at {t['x']},{t['y']}", t["script"] & 0x7FFF, self.lines(self.start(t["script"]))))
        return out

    def _wares(self, who):
        """What a shop sells: the script only opens it, by the number of the person."""
        i = self.game.SHOPS[who]
        return [(-1, f"      shop {i}", [("shops", who)])] + [(-1, f"          {gil} gil  {self.game.item(x)}", [("items", x)]) for x, gil in self.game.rom.shop(i)[1]]

    def events(self, group, number):
        if group == BY_MAP:
            return {"events": [self._event(n, title, lines) for title, n, lines in self._starts(number)]}
        name = self.LISTS[group][0]
        return {"events": [self._event(n, f"script {n}", self.lines((name, self.places[name][n]))) for n in self._numbers(group, number)]}

    def _label(self, kind, n):
        if kind == "event":
            return f"script {n & 0x7FFF} of people" if n & 0x8000 else f"script {n}"
        return f"shop {self.game.SHOPS[n]}" if kind == "shops" and n in self.game.SHOPS else SERVICE[n] if kind == "shops" else self.game.tables.row("party", n).name if kind == "party" else super()._label(kind, n)


class Ff2WscAiService:
    """What a monster does is a rule of the program and a row of eight acts; the listing gives both for each."""

    RULE = "the rule of every monster as the Famicom has it, with the numbers of this version"

    def __init__(self, game: Ff2WscGame):
        self.game = game

    def scripts(self, _bank):
        return [(i, self.game.tables.name("monsters", i), False) for i in range(self.game.rom.count("monsters"))]

    def listing(self, _bank, slot):
        monster, tables = self.game.rom.row("monsters", slot), self.game.tables
        acts = tables._acts_of(slot)
        said = ["does nothing while dead, stone, asleep or paralysed",
                f"runs, unless the formation forbids it, when a number from 1 to 100 is below: (hit points of the party less those of the monsters) / 32 + its fear ({monster['fear']}) - 170",
                "else draws one of its acts:" if acts is not None else "else it attacks"]
        lines = [BscLine(0, "", self.RULE, "turn")]
        lines += [BscLine(k + 1, "", "  " + text, "") for k, text in enumerate(said)]
        for act, chance in tables.acts(acts) if acts is not None else ():
            lines.append(BscLine(len(lines), f"{act:02x}", f"      {chance} of 100: {tables.act(act)}", ""))
        return {"slot": slot}, lines

    def stepper(self, *_a, **_k):
        raise NotImplementedError("the monsters of this game have no scripts to step through")
