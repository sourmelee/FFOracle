"""Events and monster scripts of the phone versions for Script Tools.

A map holds its people and points, and each has one script. Texts that nobody dumped are shown by number; behind such a script
stand the lines of the Super Famicom cartridge when that is loaded, marked as borrowed.
"""
from __future__ import annotations

import struct
from collections import defaultdict

from ...services.scripts import BscLine, EventPacket
from .data import FIGHT, GO, LOST, SHOP, PhoneGame, clean

BY_MAP = 0
#: operand of a command -> table whose record it names
NAMES = {"item": "items", "spell": "spells", "formation": "formations", "member": "characters"}
SHOWN = {"items": "item", "spells": "spell", "formations": "battle", "characters": "member"}


class PhoneEventService:
    """The interface of ``services.scripts.EventService``. A script line is ``(op, text, links)``."""
    USAGE = ("items", "spells", "formations", "characters", "shops", "flag", "map", "song", "op")

    def __init__(self, game: PhoneGame):
        self.game, self._index = game, None

    def maps(self):
        return [(BY_MAP, 0, n) for n in self.game._maps if any(script for _e, script in self.game._parsed(n)["events"])]

    @staticmethod
    def group_label(_group):
        return "Maps: people and points"

    def map_label(self, _group, _pack, number):
        return f"map {self.game.map_label(number)}"

    # ------------------------------------------------------------ events
    def events(self, _group, number):
        M, out = tool_media(), []
        for index, (e, script) in enumerate(self.game._parsed(number)["events"]):
            if not script and e[5] in (2, 3, 4):           # moving tiles, chests and doors without commands: on the Maps page
                continue
            lines = self._lines(number, index)
            first = next((text.partition('"')[2].split('"')[0] for _op, text, _links in lines if '"' in text), "")
            what = M.KINDS[e[5]] if e[5] < len(M.KINDS) else str(e[5])
            look = f", picture {M.s16(e, 18) - 1}" if e[5] == 0 else ""
            when = f", if {M.condition(e[7], e[8:18])}" if e[6] else ""
            flags = (M.s16(e, 8),) if e[6] and e[7] == 1 else ()
            out.append({"event_id": e[0], "type": e[5], "boot": 0, "chara_img": 0, "chara_var": 0, "flags": flags, "scripts": lines, "index": index,
                        "summary": f"{e[0]} {what} at {e[1]},{e[2]}{look}{when}" + (f": {' '.join(first.split())[:70]}" if first else "")})
        return {"events": out}

    def _lines(self, number, index):
        M, part, out, silent = tool_media(), self.game.source(number), [], False
        for op, d in self.game.script(number, index):
            links = self.links(number, op, d)
            text = clean(M.words(op, d, part.messages or ())) if op != 0 else M.words(op, d, part.messages or ())
            if part.messages is None and op in M.COMMANDS and "message" in _operands(M, op, d):
                silent = True
                text += "  (text not dumped)"
            fight = next((n for kind, n in links if kind == "formations"), None)
            if op == SHOP:
                row = self.game.tables.row("shops", links[0][1])
                text = f"shop: {row.name}" if row else text
            elif fight is not None:
                text = text.replace(f"battle {fight}", f"battle {fight} ({self.game.tables.name('formations', fight)})", 1)
            elif op == GO and links:
                text += f" ({self.game.place(links[0][1])})"
            else:
                named = [f"{SHOWN[kind]} {n} {self.game.tables.name(kind, n)}" for kind, n in links if kind in ("items", "spells")]
                text += f"   ({', '.join(named)})" if named else ""
            out.append((op, text, links))
        if silent:
            out += self._borrowed(number, index)
        return out

    def _borrowed(self, number, index):
        """What the cartridge says there, for a text that is lost."""
        what, texts = self.game.lost_lines(number, index)
        if not texts:
            return [(LOST, "(the text was never dumped" + ("; no line of the cartridge was matched)" if self.game.japan else ")"), [])]
        head = "Super Famicom, same person (by place and looks; 9 of 10 right):" if what == "person" else "Super Famicom, all scenes of this place:"
        return [(LOST, head, [])] + [(LOST, "    " + " / ".join(filter(None, map(str.strip, text.replace("\r", "").split("\n")))), []) for text in texts]

    # ------------------------------------------------------------- links
    def links(self, number, op, d):
        """(kind, number) of everything a command names."""
        M, out = tool_media(), []
        if op not in M.COMMANDS:
            return out
        if op == SHOP:
            shop = self.game.tables.shop_of(d)
            return [("shops", shop)] if shop is not None else []
        try:
            values = _operands(M, op, d)
        except (ValueError, struct.error):
            return out
        part = self.game.source(number)
        for name, value in values.items():
            if not isinstance(value, int) or value < 0:
                continue
            if name in NAMES and self.game.tables.name(NAMES[name], value):
                out.append((NAMES[name], value))
            elif name == "map" and op == GO:
                there = self.game.there(part, value)
                out += [("map", there)] if there is not None else []
            elif name == "flag":
                out.append(("flag", value))
            elif name == "song":
                out.append(("song", value))
        if op == 61 and values["about"] == 1:              # a test of a flag
            out.append(("flag", M.s16(values["test"], 0)))
        elif op == 61 and values["about"] == 2 and self.game.tables.name("items", M.s16(values["test"], 0)):
            out.append(("items", M.s16(values["test"], 0)))
        return out

    def packets(self, lines):
        return [EventPacket(i, op, b"", text, [(self._label(kind, n), kind, n) for kind, n in links]) for i, (op, text, links) in enumerate(lines)]

    def _label(self, kind, n):
        if kind == "map":
            return f"map {self.game.map_label(n)}"
        if kind in self.game.tables.specs:
            return f"{SHOWN.get(kind, kind.rstrip('s'))} {n} {self.game.tables.name(kind, n)}".rstrip()
        return f"song {self.game.song_title(n)}" if kind == "song" else f"{kind} {n}"

    def place_of(self, event):
        return BY_MAP, event, 0

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)]"""
        if self._index is None:
            index = defaultdict(list)
            for group, _pack, number in self.maps():
                for i, event in enumerate(self.events(group, number)["events"]):
                    for line, (op, _text, links) in enumerate(event["scripts"]):
                        index["op", op].append((group, number, i, line))
                        for link in links:
                            index[link].append((group, number, i, line))
                    for flag in event["flags"]:
                        index["flag", flag].append((group, number, i, 0))
            self._index = dict(index)
        return self._index


class PhoneAiService:
    """Monster scripts as listings: what it does in its turn, then its answer to an attack."""

    def __init__(self, game: PhoneGame):
        self.game, B, self.found = game, tool_battle(), {}
        for part in game.bases:
            for i, places in B.entries(part.phone.files["btl/eth.bin"])[0].items():
                self.found.setdefault(i, (part, places))
        tables = game.tables
        self.names = {"monster": _Names(tables, "monsters"), "spell": _Names(tables, "spells"), "item": _Names(tables, "items"), "ability": _Names(tables, "commands")}

    def scripts(self, _bank):
        return [(i, self.game.tables.name("monsters", i) or "(no monster of that number)", False) for i in sorted(self.found)]

    def listing(self, _bank, slot):
        if slot not in self.found:
            return {"slot": slot}, []
        B, lines, (part, places) = tool_battle(), [], self.found[slot]
        raw = part.phone.files["btl/eth.bin"]
        for label, at in zip(("turn", "answer"), places):
            if at is None:
                continue
            code = B.script(raw, at)
            line_of = {p: len(lines) + 1 + k for k, (p, *_rest) in enumerate(code)}
            lines.append(BscLine(len(lines), "", f"from {part.dump}", label))
            for p, op, d, jump in code:
                text = B.words(op, d, jump, self.names)
                if jump is not None:
                    text = text.replace(f"{jump:05X}", f"line {line_of.get(jump, '?')}")
                lines.append(BscLine(len(lines), (bytes((op,)) + d).hex(), "    " + text))
        return {"slot": slot}, lines

    def stepper(self, *_a, **_k):
        raise NotImplementedError("listing only: FF4 has no reference interpreter yet")


class _Names:
    """Names of a table by number, as the reader of the scripts wants them."""

    def __init__(self, tables, key):
        self.tables, self.key = tables, key

    def __len__(self):
        return max(self.tables._raw(self.key), default=-1) + 1

    def __getitem__(self, i):
        return self.tables.name(self.key, i)


def _operands(M, op, d) -> dict:
    """The operands of a command; none where the PSP gave it others than the phones."""
    try:
        return M.operands(op, d)
    except (ValueError, struct.error):
        return {}


def tool_media():
    from ..ffsentinel import tool
    return tool("ff4_phone_media")


def tool_battle():
    from ..ffsentinel import tool
    return tool("ff4_phone_battle")
