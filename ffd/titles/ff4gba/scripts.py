"""Events and monster scripts of Final Fantasy IV Advance for Script Tools.

One machine runs both. A map has a script of its own, and its people start at places inside it, so an event here is a
script from such a place to where it ends. Numbers in front of the lines are places in the script, which jumps name.
"""
from __future__ import annotations

from collections import defaultdict

from ...services.scripts import BscLine, EventPacket
from .data import MONSTERS, AdvanceGame

BY_MAP, BY_NUMBER = 0, 1                   # the groups of the event tree
BLOCK = 32                                 # scripts per entry of the second group
END, LOST = 0xFF, None                     # what the reader gives for the end of a part and for bytes that nothing runs
#: commands that nothing follows: stay here, a message that ends, jumps without a condition
STOPS = (0x05, 0x0F, 0x10, 0x1D, 0x1E, 0x1F, 0x43, END)
#: kind of an argument -> table of the browser
TABLE = {"item": "items", "spell": "spells", "monster": "monsters", "shop": "shops", "formation": "formations"}
NUMBERS = {"flag": "flag", "map": "map", "text": "dialogue"}


class AdvanceEventService:
    """The interface of ``services.scripts.EventService``. A script line is ``(op, text, links)``."""
    USAGE = ("items", "spells", "shops", "formations", "characters", "flag", "map", "event", "dialogue", "op")

    def __init__(self, game: AdvanceGame):
        self.game, self._index = game, None

    def maps(self):
        own = [(BY_MAP, 0, m) for m in self.game.map_numbers if self._starts(m)]
        return own + [(BY_NUMBER, 0, i) for i in range(self.game.rom.nscripts // BLOCK + 1)]

    @staticmethod
    def group_label(group):
        return ("Maps: their scripts and people", "Every script, by number")[group]

    def map_label(self, group, _pack, number):
        if group == BY_NUMBER:
            first = max(number * BLOCK, 1)
            return f"scripts {first} to {min(number * BLOCK + BLOCK - 1, self.game.rom.nscripts)}"
        return self.game.place(number) if number in self.game.world_numbers else f"map {number}  {self.game.place(number)}".rstrip()

    # ------------------------------------------------------------ events
    def _starts(self, number):
        """[(title, script, place in it)] of what a map runs."""
        out, own = [], self.game.own_script(number)
        if own:
            out.append(("on entering the map", own, 0))
        found = self.game.objects(number)
        for kind, who in (("people", "person"), ("triggers", "square")):
            for item in found[kind]:
                if item["script"]:
                    look = f"picture {item['figure']}, " if kind == "people" else ""
                    out.append((f"{who} at {item['x']},{item['y']}: {look}script {item['script']} at {item['offset']}", item["script"], item["offset"]))
        return out

    def events(self, group, number):
        if group == BY_NUMBER:
            return {"events": [self._event(i) for i in range(max(number * BLOCK, 1), min((number + 1) * BLOCK, self.game.rom.nscripts + 1))]}
        return {"events": [self._event(script, place, title) for title, script, place in self._starts(number)]}

    def _event(self, number, place=None, title=""):
        lines = self._lines(number, place)
        if not title:
            first = next((text.partition('"')[2] for _op, text, _links in lines if '"' in text), "")
            where = "a monster" if number in MONSTERS else ", ".join(dict.fromkeys(self.game.place(n) for n in self.game.callers.get(number, [])[:4]))
            title = " | ".join(filter(None, (" ".join(first.split())[:90].rstrip('"') or f"{len(lines)} commands", where)))
        return {"event_id": number, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": lines, "summary": title}

    def _part(self, number, start):
        """The commands that a run from ``start`` can reach, in the order of the script."""
        code, jumps, found, waiting = self.game.rom.script(number)[0], defaultdict(list), set(), [start]
        for at, other, goal in self.game.rom.targets(number):
            if other == number:
                jumps[at].append(goal)
        order = {at: i for i, (at, _op, _args) in enumerate(code)}
        while waiting:
            i = order.get(waiting.pop())
            while i is not None and i < len(code) and i not in found:
                found.add(i)
                at, op, _args = code[i]
                waiting += jumps.get(at, ())
                if op in STOPS:
                    break
                i += 1
        return [code[i] for i in sorted(found)]

    def _lines(self, number, start=None):
        rom = self.game.rom
        said = {at: (words, arguments) for at, _op, words, arguments in rom.listing(number)}
        code = rom.script(number)[0] if start is None else self._part(number, start)
        out = []
        for at, op, args in code:
            words, arguments = said[at]
            if op is not LOST and op != END and "text" in args:
                spoken = f'"{" / ".join(self.game.words(args["text"]).splitlines())}"' if args["text"] < len(rom.codes) else ""
                arguments = [f"text {args['text']} {spoken}" if a.startswith("text ") else a for a in arguments]
            if op is not LOST and op != END and "formation" in args:
                arguments = [f"formation {args['formation']} {self.game.tables.name('formations', args['formation'])}"]
            out.append((-1 if op is LOST else op, f"{at:5}  {words}" + (f": {', '.join(map(str.strip, arguments))}" if arguments else ""), self.links(number, op, args)))
        return out

    # ------------------------------------------------------------- links
    def links(self, number, op, args):
        """(kind, number) of everything a command names."""
        if op in (LOST, END):
            return []
        out = []
        for f in self.game.rom.commands[op]["args"]:
            kind, value = f[2] if len(f) > 2 else "", args[f[0]]
            if kind in NUMBERS:
                out.append((NUMBERS[kind], value))
            elif kind == "member" and value < 14:
                out.append(("characters", value))
            elif kind in TABLE and value < len(self.game.tables.rows(TABLE[kind])):
                out.append((TABLE[kind], value))
            elif kind == "jump" and f[1] != "u16x32":
                keys = [k for k in ("script", "script_2", f[0] + "_script") if k in args and (k != "script_2") == (f[0] != "place_2")]
                there = self.game.rom.goal(number, value, args[keys[0]] if keys else 0xFFFF)[0]
                if there != number and 0 < there <= self.game.rom.nscripts:
                    out.append(("event", there))
        return out

    def packets(self, lines):
        return [EventPacket(i, op, b"", text, [(self._label(kind, n), kind, n) for kind, n in links]) for i, (op, text, links) in enumerate(lines)]

    def _label(self, kind, n):
        if kind == "map":
            return self.game.place(n) if n in self.game.world_numbers else f"map {n} {self.game.place(n)}".rstrip()
        if kind in self.game.tables.specs:
            return f"{kind.replace('_', ' ')} {n} {self.game.tables.name(kind, n)}".rstrip()
        return f"{kind} {n}"

    def place_of(self, event):
        """(group, number, index) of a script in the second group."""
        return BY_NUMBER, event // BLOCK, event - max(event // BLOCK * BLOCK, 1)

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)]: every script, and the maps that start one."""
        if self._index is None:
            index = defaultdict(list)
            for number in range(1, self.game.rom.nscripts + 1):
                where = self.place_of(number)
                for line, (_at, op, args) in enumerate(self.game.rom.script(number)[0]):
                    if op not in (LOST, END):
                        index["op", op].append((*where, line))
                        for link in self.links(number, op, args):
                            index[link].append((*where, line))
            for group, _pack, number in self.maps():
                if group == BY_MAP:
                    for i, (_title, script, _place) in enumerate(self._starts(number)):
                        index["event", script].append((BY_MAP, number, i, 0))
            self._index = dict(index)
        return self._index


class AdvanceAiService:
    """Monster scripts as listings: what it does in its turns, and from a place in the same script on, what it does when it is hit."""

    def __init__(self, game: AdvanceGame):
        self.game, self.events = game, AdvanceEventService(game)

    def _scripts(self, slot):
        """(script, place where the answer to a hit begins or ``None``)"""
        answer = self.game.rom.row("monster_reactions", slot)
        return self.game.rom.row("monster_scripts", slot)["script"], answer["place"] if answer["script"] else None

    def scripts(self, _bank):
        out, seen = [], {}
        for i in range(self.game.rom.count("monsters")):
            same = seen.setdefault(self._scripts(i), i)
            out.append((i, self.game.tables.name("monsters", i) + (f" (same as {same})" if same != i else ""), False))
        return out

    def listing(self, _bank, slot):
        number, answer = self._scripts(slot)
        places = [at for at, _op, _args in self.game.rom.script(number)[0]]
        lines = [BscLine(0, "", f"script {number}", "turn")]
        for at, (op, text, _links) in zip(places, self.events._lines(number)):
            lines.append(BscLine(len(lines), f"{op:02x}" if op >= 0 else "", "  " + text, "when hit" if at == answer else ""))
        return {"slot": slot}, lines

    def stepper(self, *_a, **_k):
        raise NotImplementedError("listing only: FF4 Advance has no reference interpreter yet")
