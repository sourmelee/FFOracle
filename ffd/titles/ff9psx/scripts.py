"""Scripts of Final Fantasy IX for PlayStation, for Script Tools: those of the fields, of the world map and of the battles.

One language serves all three. A script has entries (code, regions, persons), each with functions known by number: 0 when it is made, 1 again and again, 2 when it is
touched, 3 spoken to, 8 asked to play cards. An event here is one function of one entry, in the words of FFSentinel's ``ff9_script.py``. No Tk.
"""
from __future__ import annotations

from collections import defaultdict

from ...services.scripts import BscLine, EventPacket
from ..ffsentinel import tool
from .data import WORLD, Ff9Game, one_line

FIELDS, ON_WORLD = 0, 1                                                    # the two groups of the list
FOLDER = {FIELDS: 4, ON_WORLD: 3}
TO_FIELD, TO_WORLD, BATTLE, BATTLE_GROUP, MEETS, CARDS, GIVE = 0x2B, 0xB6, 0x2A, 0x8C, 0x3C, 0xAE, 0x48
KINDS = {0: "code", 1: "region", 2: "person"}


class Ff9EventService:
    """The interface of ``services.scripts.EventService``. A script line is ``(op, raw, text, links)``."""
    USAGE = ("map",)

    def __init__(self, game: Ff9Game):
        self.game, self._index, self._kept = game, None, {}

    def maps(self):
        return [(FIELDS, 0, n) for n in self.game.fields] + [(ON_WORLD, 0, n) for n in self.game.disc.folders[3] if self.game.script(3, n)]

    @staticmethod
    def group_label(group):
        return "The world map" if group == ON_WORLD else "Fields"

    def map_label(self, group, _pack, number):
        return f"script {number}" if group == ON_WORLD else self.game.map_label(number)

    def place_of(self, key):
        return (ON_WORLD, 0, WORLD) if tuple(key) == (FIELDS, 0, WORLD) else key

    def _links(self, c) -> list:
        """What a command leads to: a field, the world, a battle, an opponent at cards, a thing."""
        a = [v for v in c.args if not isinstance(v, list)]
        if len(a) != len(c.args):
            return []
        if c.op == TO_FIELD:
            return [("map", a[0])] if a[0] in self.game.fields else []
        if c.op == TO_WORLD:
            return [("map", WORLD)]
        if c.op in (BATTLE, BATTLE_GROUP, MEETS):
            return [("battles", n) for n in dict.fromkeys(a[1:] if c.op == MEETS else a[-1:]) if n in self.game.battles]
        if c.op == CARDS:
            return [("card_players", a[0])] if a[0] < 128 else []
        if c.op == GIVE and a[0] < 612:
            table, n = ("things", a[0]) if a[0] < 256 else ("key_things", a[0] - 256) if a[0] < 512 else ("cards", a[0] - 512)
            return [(table, n)] if n < {"things": 256, "key_things": 80, "cards": 100}[table] and n != 255 else []
        return []

    def _told(self, script, c, texts) -> str:
        """A command in words; what it names by number gets its name."""
        text = one_line(script.words(c, texts))
        for kind, n in self._links(c):
            if kind != "map" or n != WORLD:
                text += f" [{self._label(kind, n)}]"
        return text

    def _made(self, group, number):
        script, out = self.game.script(FOLDER[group], number), []
        texts = self.game.field_texts(number) if group == FIELDS else None
        names = tool("ff9_script").S["functions_of"]
        for n, (entry, function, start, end) in enumerate(script.functions()):
            lines = [(c.op, script.b[c.at:c.end], f"{c.at:04X}  {self._told(script, c, texts)}", self._links(c)) for c in script.function(start, end)]
            kind = KINDS.get(script.entries[entry]["kind"], "?")
            if function >= 0x8000:
                when = f"on tile {function >> 2 & 63}, {function >> 8 & 63}, mark {function & 3}"
            else:
                when = names.get(str(function), "called")
            out.append({"event_id": n, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": lines, "summary": f"entry {entry} ({kind}): function {function} ({when}), {len(lines)} commands"})
        return out

    def events(self, group, number):
        key = group, number
        if key not in self._kept:
            if len(self._kept) > 20:
                self._kept.clear()
            self._kept[key] = self._made(group, number)
        return {"events": self._kept[key]}

    def _label(self, kind, n):
        if kind == "battles":
            return f"battle {n}: {self.game.tables.who(n)}"
        if kind == "map":
            return self.game.map_label(n)
        return self.game.tables.name(kind, n)

    def packets(self, lines):
        return [EventPacket(i, op, raw, text, [(self._label(kind, n), kind, n) for kind, n in links]) for i, (op, raw, text, links) in enumerate(lines)]

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)] over the scripts of all fields and of the world."""
        if self._index is None:
            index = defaultdict(list)
            for group, _pack, number in self.maps():
                script = self.game.script(FOLDER[group], number)
                for n, (_entry, _function, start, end) in enumerate(script.functions()):
                    for line, c in enumerate(script.function(start, end)):
                        for link in self._links(c):
                            index[link].append((group, number, n, line))
            self._index = dict(index)
        return self._index


class Ff9AiService:
    """The script of each battle: what the monsters do at their turn, when struck and when they fall."""

    def __init__(self, game: Ff9Game):
        self.game = game

    def scripts(self, _bank):
        return [(n, f"battle {n}: {self.game.tables.who(n)}", False) for n in self.game.battles]

    def listing(self, _bank, slot):
        script, battle, lines = self.game.script(5, slot), self.game.battles[slot], []
        names = tool("ff9_script").S["functions_of"]
        for entry, function, start, end in script.functions():
            kind = script.entries[entry]["kind"]
            who = f"entry {entry}" + (f", {battle['monsters'][entry - 1]['name']}" if 0 < entry <= len(battle["monsters"]) else ", the battle itself" if entry == 0 else "")
            for j, c in enumerate(script.function(start, end)):
                lines.append(BscLine(len(lines), script.b[c.at:c.end].hex(" "), f"{c.at:04X}  {one_line(script.words(c, battle['texts']))}",
                                     f"{one_line(who)} ({KINDS.get(kind, '?')}): function {function} ({names.get(str(function), 'called')})" if j == 0 else ""))
        return {"slot": slot}, lines or [BscLine(0, "", "no script: nothing happens of its own", "")]

    def stepper(self, *_a, **_k):
        raise NotImplementedError("listing only: the scripts of these battles are read, not run")
