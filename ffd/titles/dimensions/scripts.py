"""Event scripts of Final Fantasy Dimensions (Android) and Legends (i-mode) in words, for Script Tools.

Operands come from the byte-exact layouts (``ffd.events.layouts``, ``ffd.mobile.events``). A number that names a map, song,
sound, item, message, job or character is shown with its name and is a link; a command that reads a variable shows ``var n``.
Constants written before a common event is called are followed inside the script, so a door says where it leads."""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Dict, List, Optional

from ...events.layouts import LAYOUTS, layout_for
from ...field import directions as _directions
from ...services import mobile as imode
from ...services.names import AndroidNames, ImodeNames
from ...services.scripts import EventPacket, EventService
from ..ffsentinel import load_json

PLAYER = 125                                       # field_constant.dat 0x0B: the event slot of the player
BATTLE, TREASURE, WARP, INN, VEHICLE = 257, 259, 260, 264, 269       # common events (map 10000) that take constants in bank 2
COMPARE = {0: "is", 1: "is not", 2: ">", 3: "<", 4: ">=", 5: "<=", 6: "has a bit of", 7: "or", 8: "is not"}
CALC = {0: "=", 1: "+=", 2: "-=", 3: "*=", 4: "/=", 5: "%=", 6: "&=", 7: "|=", 8: "^="}
SPECIAL = {(5, 0): "the story bank", (5, 2): "the page of flags", (5, 3): "the scenario", (5, 4): "the language"}
PARTY = {0: "position", 1: "x", 2: "y", 3: "layer", 4: "state", 5: "map"}
DIRECTION = dict(_directions.FACING)              # 0 up, 1 down, 2 left, 3 right (ARM: tools/direction_oracle.py)
#: how an event starts (docs/formats/events.md "Boot conditions")
START = {0: "called", 1: "talk to or examine", 2: "walk into", 3: "walks into the player", 4: "by itself", 5: "in the background", 6: "step on",
         7: "stand on", 8: "confirm on"}
#: command bytes of 0x68 (docs/formats/events.md)
MOVES = {0x08: "walk to the player", 0x09: "walk away from the player", 0x0A: "walk ahead", 0x0B: "pause", 0x0C: "fade out", 0x0D: "fade in",
         0x1A: "turn at random", 0x1B: "face anywhere", 0x1C: "face the player", 0x1D: "face away from the player", 0x45: "long pause", 0x90: "keep facing"}
#: how each command reads; ``{name}`` is an operand, see ``_words``
SAY = {
    0x02: "Show the name of the map", 0x07: "Gil {amount:+}", 0x08: "Item {item} {count:+}", 0x09: "Equip {item} on {member}",
    0x0B: "{member} becomes {job}", 0x13: "Heal {character}", 0x16: "Open the formation screen", 0x1B: "The camera follows {actor}",
    0x1F: "Speed of {actor}: {speed}", 0x26: "Remove effect {observe id}", 0x31: "Reset the message mode",
    0x32: "Wait {frames} frames", 0x35: "Song {bgm}", 0x36: "Sound {se}", 0x37: "Stop the music", 0x38: "Stop the sound", 0x3F: "Go to {block}",
    0x42: "Switch between 2D and 3D view", 0x51: "Open the item bag to save", 0x54: "End of the scenario: title screen", 0x57: "End",
    0x69: "Wait until the movement ends", 0x6F: "Bring the bags of both parties together", 0x75: "Jingle {jingle}",
    0x78: "Wait for the message", 0x79: "{character} is called {message}", 0xA1: "Remove button {button id}", 0xAA: "Open the world map",
}


class Line(bytes):
    """One command, with the constants that the script has put into bank 2 so far."""
    variables: Dict[int, int] = {}


def follow(scripts) -> List[bytes]:
    """The commands of an event as :class:`Line`: ``BulkSetVars`` fills ``variables``; a call uses them up."""
    out, known = [], {}
    for raw in scripts:
        line = Line(raw or b"")
        line.variables = dict(known)
        out.append(line)
        if not line:
            continue
        if line[0] == 0x6B and len(line) > 2 and line[1] == 2:
            for k in range(line[2]):
                row = line[3 + 6 * k:9 + 6 * k]
                if len(row) == 6:
                    known[int.from_bytes(row[:2], "big")] = int.from_bytes(row[2:], "big", signed=True)
        elif line[0] == 0x03:                      # computed: no longer a constant
            known.pop(int.from_bytes(line[5:7], "big"), None)
        elif line[0] in (0x66, 0x57):
            known = {}
    return out


def _runs(items) -> list:
    """[(item, times in a row)]."""
    out = []
    for item in items:
        if out and out[-1][0] == item:
            out[-1][1] += 1
        else:
            out.append([item, 1])
    return out


class Value(int):
    """A number that prints a name; ``{x:+}`` prints its sign."""

    def __new__(cls, number, text):
        self = super().__new__(cls, number)
        self.text = text
        return self

    def __str__(self):
        return self.text

    def __format__(self, spec):
        return f"{int(self):+}" if spec == "+" and self.text == str(int(self)) else self.text


def flag(bank, number) -> str:
    return f"flag {bank}:{number}"


def variable(bank, number) -> str:
    """Bank 2 holds the work variables that indirect operands read."""
    key = (int(bank), int(number)) if str(bank).isdigit() and str(number).isdigit() else None
    return f"var {number}" if str(bank) == "2" else SPECIAL.get(key) or f"variable {bank}:{number}"


class _Words:
    """What both platforms share. ``names``: the names service, ``ctx``: the tables."""
    USAGE = ("items", "magic", "abilities", "jobs", "effects", "songs", "sounds", "maps", "op")
    TABLE = {"item": "items", "magic": "magic", "ability": "abilities", "job": "jobs"}
    common: Dict[str, str] = {}

    # ---- to be given by the platform
    def operands(self, raw) -> Optional[dict]:
        """{operand: (number, reads a variable, kind of number)} or None when no layout fits."""
        raise NotImplementedError

    def said(self, number, system=False) -> tuple:
        """(speaker, text) of a message of the dialogue, or of the texts of the program."""
        raise NotImplementedError

    def character(self, number) -> str:
        raise NotImplementedError

    # ---- names
    def _record(self, table, number) -> str:
        try:
            row = self.ctx.row(table, number)
        except (FileNotFoundError, KeyError, ValueError):
            row = None
        return row.name if row else ""

    def _named(self, kind, number) -> str:
        if kind in self.TABLE:
            return f"{self._record(self.TABLE[kind], number)} ({number})".strip()
        if kind == "character":
            return "everyone" if number < 0 else self.character(number) or f"character {number}"
        if kind == "event":
            return "the player" if number == PLAYER else f"event {number}"
        if kind in ("bgm", "se", "jingle"):
            name = self.names.sound({"bgm": 0, "jingle": 1, "se": 2}[kind], number) if number >= 0 else ""
            return f"{number} {name}".strip()
        if kind == "message":
            return self.quote(number)
        if kind == "map":
            return self.place(number)
        return str(number)

    def place(self, number) -> str:
        return f"{self.map_name(number)} (map {number})".strip()

    def quote(self, number, system=False) -> str:
        speaker, text = self.said(number, system)
        if not text:
            return f"{'system text ' if system else ''}{number}"
        text = re.sub(r"<cha(\d+)>", lambda m: self.character(int(m[1])) or m[0], " / ".join(text.split("\n")))
        speaker = re.sub(r"<cha(\d+)>", lambda m: self.character(int(m[1])) or m[0], speaker)
        return f'{number}  {speaker + ": " if speaker else ""}"{text}"'

    # ---- references: FFOracle docs/formats/events.md "Variables, flags and references"
    def reference(self, target, p2, k, i) -> str:
        if target == 1:
            return flag(k, i)
        if target == 2:
            return "on" if i != "0" else "off"
        if target == 3:
            return variable(k, i)
        if target in (9, 10):
            return i
        if target == 5:
            if k == "1":
                return f"the player's {PARTY.get(int(i), i) if i.isdigit() else i}"
            if k == "2" and i in ("5", "6"):
                return "the leader" if i == "5" else "the number of members"
            return {"2": f"party member {i}", "3": "the gil", "5": f"job {i} is learned", "6": f"spell {i} is learned"}.get(k, f"party value {k}:{i}")
        if target == 6:
            who = "the player" if p2 == str(PLAYER) else f"event {p2}"
            return f"{who}, value {k}:{i}"
        if target == 7:
            item = self._named("item", int(p2)) if p2.isdigit() else p2
            return f"number of {item} held" if k == "3" else f"item {item}, value {k}:{i}"
        if target == 0xB and k == "0":
            return ("the timer", "the timer's minutes", "the timer's seconds", "hours played", "minutes played", "seconds played")[int(i)] if i in "012345" else f"time {i}"
        if target == 0xF:
            return f"a random number from {k} to {i}"
        return {4: f"character {p2}, value {k}:{i}", 8: f"battle value {k}:{i}", 0xE: f"map position {i}, value {k}",
                0x11: f"map value {k}:{i}", 0x12: f"encounter value {p2}:{k}"}.get(target, f"reference {target}:{p2}:{k}:{i}")

    # ---- one command
    def words(self, raw, variables=None) -> str:
        """The command in words."""
        op, args = raw[0], self.operands(raw)
        name = self.op_name(op)
        if args is None:
            return f"{name}  {raw[1:].hex(' ')}"
        show = {}
        for key, (number, indirect, kind) in args.items():
            show[key] = Value(number, f"var {number}" if indirect else self._named(kind, number) if kind else str(number))
        get = lambda key: str(show.get(key, ""))
        if op in (0x00, 0x01, 0xA0):                      # the text is one of the program where a bit says so
            system = not int(show["story message (inverted)"]) if op == 0 else op == 0xA0 and int(show["message bank"]) == 1
            what = {0x00: "Message", 0x01: "Caption"}.get(op) or f"Button {show['button id']}:"
            return f"{what} " + (get("message") if args["message"][1] else self.quote(int(show["message"]), system))
        if op == 0x03:
            return (f"{variable(show['bank'], show['index'])} {CALC.get(int(show['operation']), '?=')} "
                    + self.reference(int(show["reference target"]), get("p2"), get("k"), get("i")))
        if op == 0x04:
            return f"{flag(show['bank'], show['flag'])}: {('off', 'on', 'toggled')[int(show['control'])] if 0 <= int(show['control']) < 3 else show['control']}"
        if op in (0x0D, 0x0E, 0x6D):
            what = next((get(k) for k in ("ability", "magic", "job") if k in show), "")
            who = "the party" if int(show.get("bag table", 0)) or op == 0x6D else get("member")
            return f"{who} {'learns' if int(show['learn']) else 'forgets'} {what}"
        if op in (0x10, 0x11):
            who = "everyone" if int(show["every party slot"]) else get("character")
            return f"{'HP' if op == 0x10 else 'MP'} of {who} {'=' if int(show['absolute']) else '+'} {show['value']}"
        if op == 0x12:
            mask = int(show["status mask"]) & 0xFFFF
            states = [s for i, s in enumerate(self.states) if mask >> i & 1]
            who = "everyone" if int(show["every party slot"]) else get("character")
            return f"{who}: {'gets' if int(show['set']) else 'is cured of'} {'every status' if len(states) > 10 else ', '.join(states) or mask}"
        if op in (0x14, 0x17):
            who = [self._named("character", v[0]) for k, v in args.items() if "character" in k and v[0] >= 0]
            return ("Characters to choose from: " if op == 0x14 else "The party is ") + ", ".join(who)
        if op == 0x50 and all(v[1] for v in args.values()):
            return "Battle: formation, background, first strike, song and rules from var 0 to 6"
        if op == 0x18:
            return f"{show['character']} {'joins' if int(show['join']) else 'leaves'}"
        if op == 0x3B:
            text = get("message") if args["message"][1] else self.quote(int(show["message"]), bool(int(show["message flag"])))
            return f"Yes or no {text}; no: go to {show['no block']}"
        if op == 0x3C:
            rows = [f"{self.quote(int(show[f'value {i}']))} go to {show[f'block {i}']}" for i in range(1, 40) if f"value {i}" in show]
            return "Choice: " + "; ".join(rows)
        if op == 0x3D:
            sides = [(int(show[f"{s} target"]), self.reference(int(show[f"{s} target"]), get(f"{s} p2"), get(f"{s} k"), get(f"{s} i")))
                     for s in ("left", "right")]
            return f"If {sides[0][1]} {COMPARE.get(int(show['operator']), '?')} {sides[1][1]}; else go to {show['block']}"
        if op == 0x40:
            return "Go to one of " + ", ".join(get(k) for k in show if k.startswith("block"))
        if op in (0x41, 0x55):
            return f"{'Change to' if op == 0x41 else 'Move the player to'} {show['map']} at {show['x']},{show['y']}, layer {get('layer')}, facing {get('facing')}"
        if op == 0x4F:
            kind = "magic" if int(show["type"]) else "item"
            goods = [self._named(kind, int(show[f"slot {i}"])) for i in range(1, 40) if f"slot {i}" in show and int(show[f"slot {i}"]) > 0]
            return f"{'Magic' if kind == 'magic' else 'Item'} shop {show['title']}: " + ", ".join(goods)
        if op == 0x66:
            event, computed, _kind = args["event"]
            detail = "" if computed else self._called(event, variables or {})
            name = "" if computed else self.common.get(str(event), "")
            if detail:
                return f"{name[:1].upper()}{name[1:]}: {detail}"
            return f"Call {get('event') if computed else f'event {event}'}" + (f" ({name})" if name else "") + (f", from {show['block']}" if args["block"][1] or args["block"][0] else "")
        if op == 0x68:
            moves = [self.move(int(show[f"command {i}"])) for i in range(1, 256) if f"command {i}" in show]
            return f"Move {show['actor']}: " + (", ".join(f"{m} x{n}" if n > 1 else m for m, n in _runs(moves)) or "-")
        if op == 0x25:
            sides = [f"{get(f'{s} actor')}" if f"{s} actor" in show else f"{get(f'{s} x')},{get(f'{s} y')}" for s in ("source", "target")]
            return f"Effect {show['bank']}/{show['entry']} {self.effect(int(show['bank']), int(show['entry']))} from {sides[0]} to {sides[1]}, as number {show['observe id']}"
        if op == 0x6B:
            pairs = [f"{show[f'index {i}']} = {show[f'value {i}']}" for i in range(1, 200) if f"index {i}" in show]
            return "Set " + ("var " if int(show["bank"]) == 2 else f"variables of bank {show['bank']}: ") + ", ".join(pairs)
        on = lambda key: bool(args.get(key, (0,))[0])
        color = lambda: "#%02X%02X%02X" % tuple(args[c][0] & 255 for c in ("red", "green", "blue"))
        wait = ", and wait" if on("wait") else ""
        if op == 0x20:
            place = [f"{get('x')},{get('y')}"] if on("set x") and on("set y") else [f"{k} {get(k)}" for k in "xy" if on(f"set {k}")]
            place += [f"layer {get('layer')}"] if on("set layer") else []
            place += [f"facing {DIRECTION.get(args['facing'][0], get('facing')) if not args['facing'][1] else get('facing')}"] if on("set facing") else []
            return f"Place {show['actor']} at {', '.join(place)}"
        if op == 0x21:
            return f"{'Show' if on('visible') else 'Hide'} {show['actor']}"
        if op in (0x22, 0x23):
            return f"Shift {show['actor']} by {show['offset']} pixels {'to the right' if op == 0x22 else 'down'}"
        if op == 0x24:
            return f"{show['actor']} {'blocks the way' if on('collision') else 'can be walked through'}"
        if op == 0x2A:
            return f"Fade {'in' if on('direction') else 'out'}, {color()}, {show['frames']} frames{wait}"
        if op == 0x2B:
            return f"Flash {color()}, {show['frames']} frames"
        if op == 0x2C:
            return f"Shake the screen: {('rising', 'steady', 'decaying')[args['state'][0] % 3]}, {show['amplitude x']} by {show['amplitude y']} pixels, {show['duration']} frames{wait}"
        if op == 0x2F:
            layer = {0: "layer 0", 1: "layer 1", 2: "attributes of layer 0", 3: "attributes of layer 1"}.get(args["layer"][0], f"layer {get('layer')}")
            return f"Fill {show['width']} x {show['height']} cells at {show['x']},{show['y']}, {layer}, with {show['value']}"
        if op == 0x34:
            return f"Fade the music, {show['frames']} frames{wait}"
        if op == 0x43:
            return f"Angle of the view {show['angle']}, {show['frames']} frames{wait}"
        if op == 0x72:
            return f"Zoom {show['zoom']}, {show['frames']} frames{wait}"
        if op == 0x73:
            return f"{'everyone' if on('every member') else get('member')} gets {show['amount']} JP"
        if op == 0x5A:
            if not on("source"):
                parts = [f"{name} {get(key)}" for name, key, bit in (("sheet", "image id", "apply image id"), ("palette", "image variant", "apply image variant"),
                                                                    ("animation", "animation type", "apply animation type")) if on(bit)]
                return f"{show['actor']} looks like " + (", ".join(parts) or "before")
            source = {1: self._named("character", args["source value"][0]), 2: f"party member {get('source value')}", 3: self._named("event", args["source value"][0])}
            return f"{show['actor']} looks like {source.get(args['source'][0], get('source value')) if not args['source value'][1] else get('source value')}"
        if op == 0x7C:
            return f"Level of {'the party' if on('every party slot') else self._named('character', args['member'][0])} {'=' if on('absolute') else '+'} {show['level']}"
        if op in SAY:
            try:
                return SAY[op].format_map(show)
            except KeyError:
                pass
        parts = [f"{k} {v}" for k, v in show.items() if int(v) or v.text != "0"]
        return f"{name}  " + ", ".join(parts)

    def _called(self, event, v) -> str:
        """What the constants before a call mean to a common event."""
        get = lambda i: v.get(i, 0)
        if event == WARP and get(0) > 0:
            return f"{self.place(v[0])} at {get(2)},{get(3)}"
        if event == BATTLE and get(0) > 0:
            return f"formation {v[0]}{self.formation(v[0])}"
        if event == TREASURE and 12 in v:
            found = [self._named("item", get(8)) + (f" x{get(9)}" if get(9) > 1 else "")] if get(8) > 0 and get(9) > 0 else []
            found += [f"{get(10)} gil"] if get(10) > 0 else []
            guard = f", guarded by formation {get(0)}{self.formation(get(0))}" if get(14) else ""
            return f"{' and '.join(found) or 'nothing'}{guard} (flag 3:{get(12)})"
        if event == INN and 0 in v:
            return f"{get(0)} gil a night"
        if event == VEHICLE and 0 in v:
            return f"vehicle {get(0)} at {get(1)},{get(2)}" if get(3) else f"vehicle {get(0)} gone"
        return ""

    @staticmethod
    def move(n) -> str:
        if n < 8:
            return "walk " + _directions.name(n)
        for start, end, text in ((0x10, 0x13, "face "), (0x14, 0x19, "turn"), (0x20, 0x24, "opacity "), (0x25, 0x29, "speed "),
                                 (0x2A, 0x2D, "animation speed "), (0x30, 0x33, "jump"), (0x40, 0x44, "pose "), (0x80, 0x8D, "flag ")):
            if start <= n <= end:
                return text + (DIRECTION[n - start] if start == 0x10 else str(n - start) if text.endswith(" ") else "")
        return MOVES.get(n, f"{n:02x}")

    def effect(self, bank, entry) -> str:
        return ""

    def formation(self, number) -> str:
        return ""

    # ---- the interface of Script Tools
    def packets(self, script) -> List[EventPacket]:
        out = []
        for i, raw in enumerate(script):
            if not raw:
                out.append(EventPacket(i, -1, b"", "(empty)"))
            else:
                out.append(EventPacket(i, raw[0], bytes(raw), self.words(raw, getattr(raw, "variables", None)), self.links(raw)))
        return out

    def links(self, raw) -> list:
        args, out = self.operands(raw), []
        if args is None:
            return out

        def add(table, key, name):
            if (name, table, key) not in out:
                out.append((name, table, key))
        for key, (number, indirect, kind) in args.items():
            if indirect or number < (0 if kind == "event" else 1):
                continue
            if kind in self.TABLE:
                add(self.TABLE[kind], number, f"{kind} {self._named(kind, number)}")
            elif kind in ("bgm", "jingle", "se"):
                add({"bgm": "songs", "jingle": "jingles", "se": "sounds"}[kind], number, f"{'song' if kind == 'bgm' else 'sound'} {self._named(kind, number)}")
            elif kind == "map":
                self._map_link(add, number)
        if raw[0] == 0x25:
            pair = args["bank"][0], args["entry"][0]
            add("effect", pair, f"effect {pair[0]}/{pair[1]}")
        elif raw[0] == 0x4F:
            table = "magic" if args["type"][0] else "items"
            for i in range(1, 40):
                if args.get(f"slot {i}", (0,))[0] > 0:
                    number = args[f"slot {i}"][0]
                    add(table, number, f"sells {self._record(table, number)} ({number})")
        elif raw[0] == 0x66 and not args["event"][1]:
            v, event = getattr(raw, "variables", {}), args["event"][0]
            if event == WARP and v.get(0, 0) > 0:
                self._map_link(add, v[0])
            if event == TREASURE and v.get(8, 0) > 0 and v.get(9, 0) > 0:
                add("items", v[8], f"item {self._named('item', v[8])}")
            if v.get(0, 0) > 0 and (event == BATTLE or event == TREASURE and v.get(14)):
                self._formation_link(add, v[0])
        return out

    def _map_link(self, add, number):
        key = self.map_row(number)
        if key is not None:
            add("maps", key, f"map {self.place(number)}")

    def _formation_link(self, add, number):
        pass

    def _told(self, found):
        for event in found.get("events") or []:
            event["scripts"] = follow(event["scripts"])
            common = self.common.get(str(event["event_id"]), "") if event["event_id"] > 255 else ""
            head = event.get("header") or event["record"]
            needs = self.appears(head)
            sprite = f", sprite {event['chara_img']}_{event['chara_var']}" if event["chara_img"] else ""
            event["summary"] = (common or f"{head[2]},{head[3]}{sprite}, {START.get(event['boot'], event['boot'])}: {self.summary(event['scripts'])}") + (
                f", if {' and '.join(needs)}" if needs else "")
        return found

    def appears(self, head) -> List[str]:
        """The conditions under which an event is there: header bytes 9-39, six slots (``FieldClass::CheckEventAppear``)."""
        word = lambda at, n=2: int.from_bytes(head[at:at + n], "big", signed=True)
        out = []
        for at in (9, 14):
            if head[at]:
                out.append(f"{flag(head[at + 1], word(at + 2))} is {'on' if head[at + 4] else 'off'}")
        if head[19]:
            out.append(f"{variable(head[20], word(21))} {COMPARE.get(head[27], '?')} {word(23, 4)}")
        if head[28]:
            out.append(f"{self._named('item', word(29))} is held")
        if head[31]:
            out.append(f"{self._named('character', word(32))} is in the party")
        if head[34]:
            out.append("the timer says so")
        return out

    def summary(self, scripts) -> str:
        """One line for an event: where it leads, what it says or sells, or how many commands it has."""
        first = ""
        for raw in scripts:
            if not raw:
                continue
            if raw[0] == 0x4F or raw[0] == 0x66 and self._called(int.from_bytes(raw[3:5], "big"), raw.variables):
                return self.words(raw, raw.variables)
            if raw[0] == 0x00 and not first:
                first = self.words(raw)
        return first or f"{sum(1 for s in scripts if s)} commands"


class DimensionsEvents(_Words, EventService):
    """Field events of the ``.obb``: a group is a scenario."""

    def __init__(self, assets, tables):
        super().__init__(assets, tables)
        self.names: AndroidNames = tables.names
        self.common = self.names.labels.get("common_events", {})
        self.states = load_json("schemas/ffd_android_boot_data.json")["bitsets"]["status"]["bits"]
        self.group = 0

    def group_label(self, group):
        return f"{group}  {self.names.group_name(group)}"

    def map_label(self, group, pack, map_id):
        return f"{map_id}  {self.names.map_name(group, map_id)}".rstrip()

    def op_name(self, op):
        return LAYOUTS[op].name if op in LAYOUTS else f"op {op:02x}"

    def events(self, group, map_id):
        self.group = group
        return self._told(super().events(group, map_id))

    def operands(self, raw):
        layout = layout_for(bytes(raw))
        if layout is None:
            return None
        fields = layout.fields_for(bytes(raw))
        indirect = {f.controls for f in fields if f.role == "indirect" and f.read(raw)}
        return {f.name.lower(): (f.read(raw), f.name in indirect, f.reference) for f in fields if f.role in ("value", "mode", "block", "count")}

    def said(self, number, system=False):
        return ("", self.names.text("SystemText", number)) if system else self.names.message(self.group, number)

    def effect(self, bank, entry):
        name = self.names.effect_name(bank, entry)
        return f"({name})" if name else ""

    def character(self, number):
        return self.names.text("Character", number)

    def map_name(self, number):
        return self.names.map_name(self.group, number)

    def map_row(self, number):
        return self.ctx._map_ids.get((self.group, number))

    def formation(self, number):
        row = self.ctx.formation_row(self.group, number)
        return f": {row.name}" if row else ""

    def _formation_link(self, add, number):
        row = self.ctx.formation_row(self.group, number)
        if row:
            add("formations", row.id, f"formation {number}: {row.name}")

    def usage_index(self):
        """{(kind, key): [(group, map, event, script)]}; built once, a few seconds."""
        if self._index is None:
            from ...events.android import parse_android_event_pack
            index, shown = defaultdict(list), self.group
            self.maps()
            for (group, number), (_pack, blob) in self._maps.items():
                self.group = group
                for ei, event in enumerate(parse_android_event_pack(blob).get("events") or []):
                    for si, raw in enumerate(follow(event["scripts"])):
                        if raw:
                            index["op", raw[0]].append((group, number, ei, si))
                            for _label, kind, key in self.links(raw):
                                index[kind, key].append((group, number, ei, si))
            self._index, self.group = dict(index), shown
        return self._index


class LegendsEvents(_Words, imode.MobileEventService):
    """Field events of an i-mode chapter: a group is a map pack. ``english``: names of characters from a loaded ``.obb``."""
    platform = "mobile"

    def __init__(self, assets, tables, english: Optional[AndroidNames] = None):
        super().__init__(assets, tables)
        self.names: ImodeNames = tables.names
        self.english = english
        self.common = self.names.labels.get("common_events", {})
        self.states = load_json("schemas/ffd_android_boot_data.json")["bitsets"]["status"]["bits"]
        self._layouts = {}

    def group_label(self, group):
        return "Maps of the chapter"

    def map_label(self, group, pack, map_id):
        return f"{map_id}  {self.map_name(map_id)}".rstrip()

    def op_name(self, op):
        from ...mobile.events import describe
        return describe(op)["name"]

    def events(self, group, map_id):
        return self._told(super().events(group, map_id))

    def operands(self, raw):
        return imode_operands(raw)

    def said(self, number, system=False):
        if system:                                 # in the .jar; the .obb has the same list
            return "", self.english.text("SystemText", number) if self.english else ""
        rows = self.names.messages
        text, speaker = rows[number] if 0 <= number < len(rows) else ("", "")
        return speaker, text

    def character(self, number):
        return self.english.text("Character", number) if self.english else ""

    def map_name(self, number):
        info = self.names.maps.get(number)
        return info["name"] if info else ""

    def map_row(self, number):
        return self.ctx._map_ids.get(number)

    def usage_index(self):
        if self._index is None:
            index = defaultdict(list)
            for number, m in self._all().items():
                for ei, npc in enumerate(m["npcs"]):
                    for si, raw in enumerate(follow(npc["commands"])):
                        if raw:
                            index["op", raw[0]].append((0, number, ei, si))
                            for _label, kind, key in self.links(raw):
                                index[kind, key].append((0, number, ei, si))
            self._index = dict(index)
        return self._index


# ------------------------------------------------------------------ i-mode operands under the Android names
def imode_operands(raw) -> Optional[dict]:
    """The operands of an i-mode command. Most commands have the Android bytes, some narrower ones; these are widened to
    the Android form and read with its layout, so that both versions use the same words."""
    wide = WIDEN.get(raw[0], bytes)(bytes(raw))
    layout = layout_for(wide)
    if layout is None:
        return None
    fields = layout.fields_for(wide)
    indirect = {f.controls for f in fields if f.role == "indirect" and f.read(wide)}
    return {f.name.lower(): (f.read(wide), f.name in indirect, f.reference) for f in fields if f.role in ("value", "mode", "block", "count")}


def _wide(*sizes):
    """A function that rebuilds a command: ``sizes`` = width of each operand on the phone and in the Android form."""
    size = 1 + sum(a for a, _b in sizes)

    def change(b):
        if len(b) < size:
            return b
        out, p = b[:1], 1
        for a, wide in sizes:
            number = int.from_bytes(b[p:p + a], "big", signed=a > 1 or wide < 0)
            out, p = out + number.to_bytes(abs(wide), "big", signed=number < 0), p + a
        return out + b[p:]
    return change


#: opcode -> i-mode command in the Android form (widths: ``ffd.mobile.events``; a negative width keeps the sign)
WIDEN = {
    0x00: _wide((2, 2), (1, 1), (1, 2)),                                       # the argument
    0x01: _wide((2, 2), (1, 2), (1, 2), (1, 1), (1, 1), (1, 1), (1, 2), (2, 2), (1, 2)),
    0x22: _wide((1, 1), (1, -2)), 0x23: _wide((1, 1), (1, -2)),
    0x25: _wide((5, 5), (1, 1), (1, 2), (2, 2), (1, 1), (1, 2), (2, 2)),
    0x27: _wide((4, 4), (1, 2)), 0x2A: _wide((6, 6), (1, 2)),                  # frames
    0x2C: _wide((2, 2), (1, 2), (1, 1), (1, 2), (1, 1), (1, 2)),
    0x32: _wide((1, 2)), 0x34: _wide((2, 2), (1, 2)), 0x43: _wide((1, 1), (1, 2)), 0x72: _wide((1, 1), (1, 2)), 0x74: _wide((1, 1), (1, 2)),
    0x4F: lambda b: b.ljust(138, b"\0"),                                       # 16 places for goods, 64 on Android
}
