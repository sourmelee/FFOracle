"""People of Final Fantasy for the Famicom and the NES, for Script Tools.

What a person says is a routine of the program with four bytes of its own; FFSentinel's ``ff1_nes_people.py`` holds the 42
routines as rules (conditions, line, what changes), checked beside the program. An event here is those rules in words.
Persons are numbered in hexadecimal, as in FFSentinel's page; a person's number is also the byte that says whether they
are there and whether their own matter is done. The game has no scenes and its monsters have no scripts.
"""
from __future__ import annotations

from collections import defaultdict

from ...services.scripts import BscLine, EventPacket
from ..ffsentinel import tool
from .data import Ff1Game

BY_MAP, PEOPLE = 0, 1                      # the groups of the event tree
BLOCK, COUNT = 32, 208                     # persons per entry of the list by number, and how many there are
RULE = -1                                  # every line is what the program does: there are no steps with a code


class People:
    """The rules of FFSentinel's reader as lines ``(op, text, links)``."""

    def __init__(self, game: Ff1Game):
        self.game, self.reader = game, tool("ff1_nes_people").People(game.rom)

    def rules(self, kind):
        return self.reader.rules(kind) if kind < COUNT else []

    def first(self, kind):
        """The first line a kind can say, or ``None``."""
        return next((line for _conditions, line, _effects in self.rules(kind) if line is not None), None)

    def _thing(self, n):
        """(name, links) of byte ``n`` of 6000: a vehicle or place of the story, a crystal's light, or a thing."""
        fixed = tool("ff1_nes_people").BYTES.get(n)
        return (fixed, []) if fixed else (self.game.item(n - 0x20), [("items", n - 0x20)])

    def condition(self, c):
        what, n, want = c
        if what == "room":
            return f"a member has {'a' if want else 'no'} free place for a weapon", []
        if what == "P":
            return f"person {n:02X} is {'there' if want else 'away'}", [("flag", n)]
        if what == "M":
            return f"person {n:02X}'s own matter is {'done' if want else 'not done'}", [("flag", n)]
        name, links = self._thing(n)
        return f"the party {'has' if want else 'does not have'} {name}", links

    def effect(self, e):
        what, n = e
        if what in "+-":
            name, links = self._thing(n)
            return (f"the party gets {name}" if what == "+" else f"{name} is taken"), links
        if what == "battle":
            return f"a battle: {n & 0x7F} {self.game.tables.met(n)}", [("formations", n & 0x7F)]
        if what == "way":
            to, x, y = self.game.media.way(n)[:3]
            return f"into map {to} {self.game.place(to)} at {x},{y}", [("map", to)]
        if what == "weapon":
            return f"a member gets the weapon {self.game.item(0x1B + n)}", [("items", 0x1B + n)]
        text = {"zero": "the canal is dug", "leave": f"person {n:02X} leaves", "come": f"person {n:02X} comes", "mark": f"person {n:02X}'s own matter is done",
                "classes": "every member changes its class for the higher one (0E:95AE)", "jingle": "a jingle"}[what]
        return text, [("flag", n)] if what in ("leave", "come", "mark") else []

    def said(self, line):
        number = self.game.text_place["lines"] + line
        return f"says text {number} {self.game.said('lines', line)}", [("dialogue", number)]

    def record(self, kind):
        rules, out = self.rules(kind), []
        for conditions, line, effects in rules:
            pad = "    " if len(rules) > 1 else ""
            if len(rules) > 1:
                parts = [self.condition(c) for c in conditions]
                head = ("else if " if out else "if ") + " and ".join(text for text, _links in parts) if parts else "else"
                out.append((RULE, head + ":", [link for _text, links in parts for link in links]))
            for text, links in map(self.effect, effects):
                out.append((RULE, pad + text, links))
            text, links = self.said(line) if line is not None else ("says nothing of its own", [])
            out.append((RULE, pad + text, links))
        return out or [(RULE, "nobody: there is no person of this number", [])]


class Ff1EventService:
    """The interface of ``services.scripts.EventService``. A script line is ``(op, text, links)``."""
    USAGE = ("items", "flag", "dialogue", "formations", "map")

    def __init__(self, game: Ff1Game):
        self.game, self.people, self._index = game, game.people, None

    def maps(self):
        own = [(BY_MAP, 0, m) for m in self.game.map_numbers if self._starts(m)]
        return own + [(PEOPLE, 0, i) for i in range((COUNT + BLOCK - 1) // BLOCK)]

    @staticmethod
    def group_label(group):
        return ("Maps: their people and squares", "Every person, by number")[group]

    def map_label(self, group, _pack, number):
        if group == BY_MAP:
            return self.game.map_label(number)
        return f"persons {number * BLOCK:02X} to {min(number * BLOCK + BLOCK, COUNT) - 1:02X}"

    # ------------------------------------------------------------ events
    def _square(self, t):
        """What a square of a map does, as lines."""
        what, n = t["what"], t.get("number")
        text, links = self.game.trigger(t), []
        if "shop" in t:
            links = [("shops", t["shop"])]
            _kind, goods, price = self.game.rom.shop(t["shop"])
            return [(RULE, text if price is not None else text.partition(":")[0] + ": " + text.partition(": ")[2].partition(":")[0], links)] + [(RULE, f"    {self.game.rom.price(x)} gil  {self.game.item(x)}", [("items", x)]) for x in goods]
        if what == "battle":
            links = [("formations", n & 0x7F)]
        elif what in ("says", "locked"):
            said, links = self.people.said(n)
            return [(RULE, "without the key:", [("items", 5)]), (RULE, "    " + said, links)] if what == "locked" else [(RULE, said, links)]
        return [(RULE, text, links)]

    def _starts(self, number):
        """[(title, number of the person, lines)] of what a map can start; ``lines()`` makes them."""
        out, found = [], self.game.objects(number)
        for p in found["people"]:
            out.append((f"person at {p['x']},{p['y']}: {p['who']:02X}" + ("" if p["there"] else ", not there in a new game"), p["who"], lambda k=p["who"]: self.people.record(k)))
        for t in found["triggers"]:
            out.append((f"square at {t['x']},{t['y']}", 0, lambda t=t: self._square(t)))
        return out

    def events(self, group, number):
        if group == PEOPLE:
            return {"events": [self._event(k, f"person {k:02X}", self.people.record(k)) for k in range(number * BLOCK, min(number * BLOCK + BLOCK, COUNT))]}
        return {"events": [self._event(n, title, lines()) for title, n, lines in self._starts(number)]}

    @staticmethod
    def _event(number, title, lines):
        first = next((text.partition("text ")[2].partition(" ")[2] for _op, text, links in lines if any(k == "dialogue" for k, _n in links)), "") or lines[0][1].strip()
        return {"event_id": number, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": lines, "summary": f"{title}{'' if title.startswith('person at') else ':'} {first[:80]}"}

    # ------------------------------------------------------------- links
    def packets(self, lines):
        return [EventPacket(i, op, b"", text, [(self._label(kind, n), kind, n) for kind, n in links]) for i, (op, text, links) in enumerate(lines)]

    def _label(self, kind, n):
        if kind == "items":
            return f"thing {n} {self.game.item(n)}".rstrip()
        if kind == "formations":
            return f"formation {n} {self.game.tables.name('formations', n)}"
        if kind == "map":
            return f"map {self.game.map_label(n)}"
        return f"text {n}" if kind == "dialogue" else f"person {n:02X}" if kind == "flag" else f"shop {n}"

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)]: every person by number, the maps where they stand, and the squares of maps."""
        if self._index is None:
            index = defaultdict(list)
            for group, _pack, number in self.maps():
                for i, event in enumerate(self.events(group, number)["events"]):
                    for line, (_op, _text, links) in enumerate(event["scripts"]):
                        for link in links:
                            index[link].append((group, number, i, line))
            self._index = dict(index)
        return self._index


class Ff1AiService:
    """What a monster does is a rule of the program (0C:B197) and a row of spells and acts; the listing gives both for each."""

    def __init__(self, game: Ff1Game):
        self.game = game

    def scripts(self, _bank):
        return [(i, self.game.tables.name("monsters", i), False) for i in range(self.game.rom.count("monsters"))]

    def listing(self, _bank, slot):
        rom, tables = self.game.rom, self.game.tables
        monster = rom.row("monsters", slot)
        lines = [BscLine(0, "", "the rule of every monster (0C:B197), with its own numbers", "turn")]
        add = lambda text, code="": lines.append(BscLine(len(lines), code, "  " + text, ""))
        add("asleep: it wakes, and does nothing else; stunned: free again in 25 of 256 cases, else nothing")
        add("confused: free again in 64 of 256 cases, else it throws the first fire spell at one of its own side")
        add(f"runs when {monster['morale']} - 2 x (level of the first member - 1), plus 0 to 50 if that is not below 0, is below 80")
        if monster["acts"] != 0xFF:
            spell, act, spells, acts = rom.acts(monster["acts"])
            for chance, listed, what in ((spell, spells, "a spell"), (act, acts, "an act")):
                if chance and listed:
                    add(f"else {what} in {chance} of 129 cases, in this order and from the front again:")
                    for s in listed:
                        row = rom.row("spells", s)
                        lines.append(BscLine(len(lines), f"{s:02x}", f"      {tables.name('spells', s)}, on {self.game.book['whom'].get(str(row['whom']), 'one')}", ""))
        add("else it strikes a member who stands: the first in 4 of 8 cases, the second in 2, the third and the fourth in 1 each")
        return {"slot": slot}, lines

    def stepper(self, *_a, **_k):
        raise NotImplementedError("the monsters of this game have no scripts to step through")
