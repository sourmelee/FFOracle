"""Events and monster scripts of Final Fantasy IV for Script Tools.

A map's people and points hold lists: flags that must be on or off, and the event script that then
runs. A person's own messages are numbers in the list of the map, so they can only be read there.
"""
from __future__ import annotations

from collections import defaultdict

from ...services.scripts import BscLine, EventPacket
from .data import WORLD, WORLDS, RomGame, flags_text

BY_MAP, BY_NUMBER = 0, 1                   # the groups of the event tree
BLOCK = 32                                 # scripts per entry of the second group
REPEAT, SAY, SAY_MAP, GO, FIGHT = 0xEB, 0xEE, 0xEF, 0xFE, 0xEC
TABLE = {"item": "items", "spell": "spells", "shop": "shops", "price": "inns"}
SPOKEN = {"message": 0, "message_2": 256, "message_3": 512}                  # operand -> first number in ``RomGame.messages``


class RomEventService:
    """The interface of ``services.scripts.EventService``. A script line is ``(op, text, links)``."""
    USAGE = ("items", "spells", "shops", "inns", "formations", "characters", "flag", "map", "event", "dialogue", "op")

    def __init__(self, game: RomGame):
        self.game, self._index = game, None
        table = game.rom.table("members")[2]
        self._members = {game.rom.fields("members", i)["id"]: i for i in range(table)}

    def maps(self):
        own = [(BY_MAP, 0, m) for m in self.game.map_numbers if self.game.objects(m)["people"] or self.game.objects(m)["triggers"]]
        return own + [(BY_NUMBER, 0, i) for i in range(self.game.SCRIPTS // BLOCK)]

    @staticmethod
    def group_label(group):
        return ("Maps: people and points", "Every script, by number")[group]

    def map_label(self, group, _pack, number):
        if group == BY_NUMBER:
            return f"scripts {number * BLOCK} to {number * BLOCK + BLOCK - 1}"
        return self.game.place(number) if number >= WORLD else f"map {number}  {self.game.place(number)}".rstrip()

    # ------------------------------------------------------------ events
    def events(self, group, number):
        if group == BY_NUMBER:
            return {"events": [self._event(i) for i in range(number * BLOCK, (number + 1) * BLOCK)]}
        found, out = self.game.objects(number), []
        for kind, who, name in (("people", "person", "picture"), ("triggers", "point", "event")):
            for item in found[kind]:
                rows, said = self.game.rows_of(kind, item)
                label = f"{who} at {item['x']},{item['y']}: {name} {item[name]}"
                out += [self._event(script, f"{label}, {flags_text(on, off)}", number, said, (*on, *off)) for on, off, script in rows]
        return {"events": out}

    def _event(self, number, who="", place=None, said=(), flags=()):
        lines = self._lines(number, place, said)
        first = next((text for _op, text, _links in lines if '"' in text), "") if not who else ""
        users = self.game.callers.get(number, []) if place is None else ()
        where = ", ".join(dict.fromkeys(self.game.place(n) or f"map {n}" for n in users[:4]))
        return {"event_id": number, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": flags, "scripts": lines,
                "summary": who or " | ".join(filter(None, (" ".join(first.split())[:90] or f"{len(lines)} commands", where)))}

    def _lines(self, number, place=None, said=()):
        """``place``: the map whose person or point runs the script; ``said``: numbers of a person's messages."""
        rom, out = self.game.rom, []
        users = [place] if place is not None else self.game.callers.get(number, [])
        half = {self._low(n) for n in users}
        low = half.pop() if len(half) == 1 else None       # is it below the ground or on the Moon? Decides which 256 formations are meant
        for raw in self.game.script(number):
            text = f"{raw[1]} times:" if raw[0] == REPEAT else rom.command_words(raw)
            if raw[0] == GO:
                low = self._low(self._target(raw))
            if raw[0] in (SAY, SAY_MAP) and place is not None:
                text += self._spoken(place, raw[1] if raw[0] == SAY_MAP else said[raw[1]] if raw[1] < len(said) else None)
            links = self.links(raw, low)
            fight = next((n for kind, n in links if kind == "formations"), None)
            if fight is not None:
                text = f"battle {fight}: {self.game.tables.name('formations', fight)}"
            out.append((raw[0], text, links))
        return out

    def _spoken(self, place, k):
        """A text of a map. A few people name one that the map has not: they only stand there for a scene."""
        texts = self.game.map_messages.get(place, []) if k is not None else []
        return f': "{texts[k]}"' if texts and k < len(texts) else ""

    @staticmethod
    def _low(number):
        return number > WORLD if number >= WORLD else number > 255

    @staticmethod
    def _target(raw):
        """Map that command FE goes to."""
        return min(WORLD + raw[1] - 0xFB, WORLD + len(WORLDS) - 1) if raw[1] >= 0xFB else raw[1] | (raw[4] & 0x80) << 1

    # ------------------------------------------------------------- links
    def links(self, raw, low=None):
        """(kind, number) of everything a command names."""
        op = raw[0]
        if op < 0xD0 or op == REPEAT:
            return []
        if op == GO:
            return [("map", self._target(raw))]
        if op == FIGHT:
            return [] if low is None else [("formations", raw[1] + 256 * low)]
        out = []
        for kind, value in zip(self.game.rom.commands()["commands"].get(f"{op:02X}", ("",))[1:], raw[1:]):
            if kind in SPOKEN:
                out.append(("dialogue", SPOKEN[kind] + value))
            elif kind == "flag":
                out.append(("flag", value))
            elif kind == "member" and value in self._members:
                out.append(("characters", self._members[value]))
            elif kind in TABLE and value < len(self.game.tables.rows(TABLE[kind])):
                out.append((TABLE[kind], value))
        return out

    def packets(self, lines):
        return [EventPacket(i, op, b"", text, [(self._label(kind, n), kind, n) for kind, n in links]) for i, (op, text, links) in enumerate(lines)]

    def _label(self, kind, n):
        if kind == "map":
            return self.game.place(n) if n >= WORLD else f"map {n} {self.game.place(n)}".rstrip()
        if kind in self.game.tables.specs:
            return f"{kind.replace('_', ' ')} {n} {self.game.tables.name(kind, n)}".rstrip()
        return f"{kind} {n}"

    def place_of(self, event):
        """(group, number, index) of a script in the second group."""
        return BY_NUMBER, event // BLOCK, event % BLOCK

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)]: every script, and where maps ask for a flag or start a script."""
        if self._index is None:
            index = defaultdict(list)
            for number in range(self.game.SCRIPTS):
                where = self.place_of(number)
                for line, (op, _text, links) in enumerate(self._lines(number)):
                    index["op", op].append((*where, line))
                    for link in links:
                        index[link].append((*where, line))
            for group, _pack, number in self.maps():
                if group == BY_MAP:
                    for i, event in enumerate(self.events(BY_MAP, number)["events"]):
                        index["event", event["event_id"]].append((BY_MAP, number, i, 0))
                        for flag in event["flags"]:
                            index["flag", flag].append((BY_MAP, number, i, 0))
            self._index = dict(index)
        return self._index


class RomAiService:
    """Monster scripts as listings: what it does in its turns, then its answers to what is done to it."""

    def __init__(self, game: RomGame):
        self.game = game

    def scripts(self, _bank):
        rom, out, seen = self.game.rom, [], {}
        for i, name in enumerate(rom.names("monsters")):
            m = rom.monster(i)
            same = seen.setdefault((m["scripts"], m["reactions"]), i)
            out.append((i, name + (f" (same as {same})" if same != i else ""), False))
        return out

    def listing(self, _bank, slot):
        rom, m, lines, banks = self.game.rom, self.game.rom.monster(slot), [], self.game.tables.banks(slot)
        for moon in banks:
            for label, index in (("turn", m["scripts"]), ("answer", m["reactions"])):
                for conditions, script in rom.pairs(index, moon) if index is not None else ():
                    when = [rom.condition(c) for c in conditions]
                    raw = b"".join(rom.b[0x76700 + 4 * c:0x76704 + 4 * c] for c in conditions)
                    title = label + (" (on the Moon)" if moon and len(banks) > 1 else "")
                    lines.append(BscLine(len(lines), raw.hex(), "always" if when in ([], ["always"]) else "if " + " and ".join(when), title))
                    lines += [BscLine(len(lines) + k, r.hex(), "    " + words) for k, (r, words) in enumerate(rom.battle_steps(script))]
        return {"slot": slot}, lines

    def stepper(self, *_a, **_k):
        raise NotImplementedError("listing only: FF4 has no reference interpreter yet")
