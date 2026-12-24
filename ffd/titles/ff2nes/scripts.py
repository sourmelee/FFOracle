"""People and scenes of Final Fantasy II for the Famicom, for Script Tools.

What a person says is a routine of the program, one for each of 192 kinds; FFSentinel's ``ff2_nes_people.py`` reads it as a
tree of conditions, and an event here is that tree in words, with what follows an answer and the scene it starts written
out below. A scene is a script of its own. Persons and scenes are numbered in hexadecimal, as in FFSentinel's page; a
person's number is also the flag that says whether they are there. Monsters have no scripts: they draw one of eight acts.
"""
from __future__ import annotations

import re
from collections import defaultdict
from functools import cached_property

from ...services.scripts import BscLine, EventPacket
from ..ffsentinel import tool
from .data import SERVICE, SERVICES, SHOPS, THINGS, WORLD, Ff2Game

BY_MAP, PEOPLE, SCENES = 0, 1, 2           # the groups of the event tree
BLOCK = 32                                 # persons per entry of the list by number
CHOICE = -1                                # a line that is a condition, or what the program does, not a step of a scene
WORD, SHOWN = 0x7B20, 0x7B30               # answers to the words asked about and to the things shown
SCENE, BATTLE = 0x6C, 0x6A
FLAG = re.compile(r"flag ([0-9A-F]{2}) is (set|clear)")


class People:
    """The trees of FFSentinel's reader as lines ``(op, text, links)``."""

    def __init__(self, game: Ff2Game):
        self.game, self.rom = game, game.rom
        self.walk = tool("ff2_nes_people").Walk(game.rom)
        self._first = {}

    def tree(self, kind):
        return self.walk.tree(self.walk.place(kind))

    def _said(self, value, kind):
        """(list of texts, number) of a line a tree names, or ``None``."""
        name, row = self.rom.person(kind)
        number = row[value[1]] if value and value[0] == "row" else value[1] if value and value[0] == "imm" else None
        return None if number is None else (name, number)

    def first(self, kind):
        """The first line a kind can say that is not empty."""
        if kind not in self._first:
            lines = [self._said(v, kind) for v in self.walk.says(self.tree(kind))] if kind else []
            self._first[kind] = next((at for at in lines if at and self.game.pair(*at)[0]), None)
        return self._first[kind]

    def _line(self, at):
        """(text, links) of a line that is said."""
        if at is None:
            return "a line worked out by the program", []
        number = self.game.text_place[at[0]] + at[1]
        return f"text {number} {self.game.said(*at)}", [("dialogue", number)]

    def _condition(self, condition):
        """A condition in words. A flag is the person of its number, so it reads as whether that person is there."""
        text = self.game.readable(self.walk.cond(condition))
        return FLAG.sub(lambda m: f"person {m[1]} is {'there' if m[2] == 'set' else 'away'}", text)

    # ------------------------------------------------------------ links
    def _asked(self, value):
        """Links of what a condition looks at."""
        if not isinstance(value, tuple):
            return []
        thing = self.walk.thing_bit(value) if value and value[0] == "and" else None
        if thing is not None:
            return [("items", thing)]
        if value and value[0] == "flag" and value[1] and value[1][0] == "imm":
            return [("flag", value[1][1])]
        return [link for part in value for link in self._asked(part)]

    def _effect(self, effect, kind):
        """(text, links) of one thing a routine does; no text for what only prepares a condition."""
        what, row = effect[0], self.rom.person(kind)[1]
        number = lambda v: row[v[1]] if v and v[0] == "row" else v[1] if v and v[0] == "imm" else kind if v and v[0] == "who" else None
        if what == "store":
            at, n = effect[1], number(effect[2])
            for base, words, first in ((WORD, "asked about the word", 0xF0), (SHOWN, "shown", 0)):
                if base < at < base + 16:
                    text, links = self._line(self._said(effect[2], kind))
                    return f"{words} {self.game.item(first + at - base)}: {text}", [("items", first + at - base), *links]
            if at == SCENE and n is not None:
                return f"scene {n:02X} begins", [("event", n)] if n < tool("ff2_nes_scenes").COUNT else []
            if at == BATTLE and n is not None:
                return f"the battle to come: {n & 0x7F} {self.game.tables.met(n)}", [("formations", n & 0x7F)]
        text = self.walk.effect(effect, kind, row)
        if not text:
            return "", []
        n = number(effect[1]) if len(effect) > 1 and isinstance(effect[1], tuple) else None
        if n is None:
            return self.game.readable(text), []
        if what == "battle":
            return f"a battle: {n & 0x7F} {self.game.tables.met(n)}", [("formations", n & 0x7F)]
        links = [("flag", n)] if what in ("appears", "set", "leaves", "cleared") else [("items", n)] if what in ("gets", "gets new", "takes") else [("items", 0xF0 + n)] if what == "learns" else []
        if what == "learns":
            text = f"the party learns the word {self.game.item(0xF0 + n)}"
        return self.game.readable(text), links

    def _lines(self, tree, kind, depth, scenes):
        pad, out = "    " * depth, []
        for item in tree:
            if item[0] == "say":
                text, links = self._line(self._said(item[1], kind))
                out.append((CHOICE, f"{pad}says {text}", links))
            elif item[0] == "if":
                condition = item[1]
                out.append((CHOICE, f"{pad}if {self._condition(condition)}:", self._asked(condition[1])))
                out += self._lines(item[2], kind, depth + 1, scenes)
                out.append((CHOICE, f"{pad}else:", []))
                out += self._lines(item[3], kind, depth + 1, scenes)
            elif item[0] == "do":
                text, links = self._effect(item[1], kind)
                if text:
                    out.append((CHOICE, pad + text, links))
                    scenes += [n for k, n in links if k == "event"]
        return out

    @cached_property
    def after(self):
        """Kind of person -> [(conditions, effects)] of what follows an answer about a word or a thing (0E:9251, 0E:93CD)."""
        out = defaultdict(list)
        for shown in (False, True):
            for conditions, effects in self.walk.paths(self.walk.after(shown)):
                same = [c for c in conditions if c[0] == "zero" and c[1] and c[1][0] == "compare" and c[2]]
                who = next((c[1][2] for c in same if c[1][1] == ("who",)), None)
                what = next((c[1][2] for c in same if c[1][1] in (("word",), ("thing",))), None)
                if who is not None and what is not None and effects:
                    others = [c for c in conditions if not (c[0] == "zero" and c[1] and c[1][0] == "compare")]
                    out[who].append((shown, what, others, effects))
        return out

    def record(self, kind):
        """All lines of a kind of person; what follows an answer and the scenes that start come last."""
        game = self.game
        if kind in THINGS or not kind:
            return [(CHOICE, "a thing that stands here; speaking to it does nothing (0F:CBC7)", [("flag", kind)])]
        if kind in SHOPS:
            return [(CHOICE, f"shop {kind - 0xC0} (0E:8EEF):", [("shops", kind)]), *((CHOICE, f"    {price} gil  {game.item(x)}", [("items", x)]) for x, price in game.tables.wares(kind - 0xC0))]
        if kind in SERVICES:
            return [(CHOICE, f"{SERVICE[kind]}: {text}", links) for text, links in self._service(kind)]
        scenes = []
        out = self._lines(self.tree(kind), kind, 0, scenes)
        for shown, what, others, effects in self.after.get(kind, ()):
            thing = what if shown else 0xF0 + what
            need = "".join(f", if {self._condition(c)}" for c in others)
            out.append((CHOICE, f"after {'being shown' if shown else 'the answer about'} {game.item(thing)}{need}:", [("items", thing), *(link for c in others for link in self._asked(c[1]))]))
            out += self._lines([("do", e) for e in effects], kind, 1, scenes)
        for scene in dict.fromkeys(scenes):
            out.append((CHOICE, f"scene {scene:02X}:", [("event", scene)]))
            out += self.scene(scene, "    ")
        return out

    def _service(self, kind):
        rom = self.rom
        if kind == 0xDC:
            return [(f"{rom.ferry()} gil for one way (0E:8E00)", [("event", 1), ("event", 2)])]
        if kind == 0xDD:
            return [("flies to {},{} of the world for {} gil (0E:8C27)".format(*rom.airship(i)), []) for i in range(4)]
        if kind == 0xDE:
            return [("a night costs a quarter of the hit points missing and all of the magic points missing, of members who are neither dead nor stone; then scene 14 (0E:8D83)", [("event", 0x14)])]
        return [("the dead live again with 1 hit point, for nothing; then scene 15 (0E:8CB2)", [("event", 0x15)])]

    # ----------------------------------------------------------- scenes
    def scene(self, number, indent=""):
        """The steps of a scene: (first byte, text, links). A walk with its count is one line."""
        reader, out = tool("ff2_nes_scenes"), []
        if not 0 <= number < reader.COUNT:
            return [(CHOICE, f"{indent}(no scene {number:02X})", [])]
        steps = [step for _at, step in self.game.scenes.steps(number)[0]]
        for i, step in enumerate(steps):
            code, n = step[0], step[-1]
            if code == 0xF9:
                continue
            text, links = self.game.readable(self.game.scenes.word(step)), []
            if code == 0xF0:
                at = self.game.text_place["scenes"] + n
                text, links = f"says text {at} {self.game.said('scenes', n)}", [("dialogue", at)]
            elif code == 0xF1:
                text = "out to the world at {},{}".format(*self.game.media.world_way(n))
            elif code in (0xF2, 0xF4):
                text, links = f"into map {n} {self.game.place(n)}".rstrip(), [("map", n)]
            elif code == 0xF3:
                text, links = f"a battle: {n & 0x7F} {self.game.tables.met(n)}", [("formations", n & 0x7F)]
            elif code == 0xF5:
                text = f"song {n & 0x3F}" if n & 0x40 else text
            elif code in (0xF6, 0xF7):
                text, links = f"person {n:02X} {'appears' if code == 0xF6 else 'leaves'}", [("flag", n)]
            if i + 1 < len(steps) and steps[i + 1][0] == 0xF9:
                text = f"{text}, {steps[i + 1][1]} times"
            out.append((code, f"{indent}{code:02X}  {text}", links))
        return out


class Ff2EventService:
    """The interface of ``services.scripts.EventService``. A script line is ``(op, text, links)``."""
    USAGE = ("items", "flag", "event", "dialogue", "formations", "map", "op")

    def __init__(self, game: Ff2Game):
        self.game, self.people, self._index = game, game.people, None
        self.scenes = tool("ff2_nes_scenes").COUNT

    def maps(self):
        own = [(BY_MAP, 0, m) for m in self.game.map_numbers if self._starts(m)]
        return own + [(PEOPLE, 0, i) for i in range(256 // BLOCK)] + [(SCENES, 0, 0)]

    @staticmethod
    def group_label(group):
        return ("Maps: their people and squares", "Every person, by number", "Every scene")[group]

    def map_label(self, group, _pack, number):
        if group == BY_MAP:
            return self.game.map_label(number)
        return "scenes 00 to {:02X}".format(self.scenes - 1) if group == SCENES else f"persons {number * BLOCK:02X} to {number * BLOCK + BLOCK - 1:02X}"

    # ------------------------------------------------------------ events
    def _starts(self, number):
        """[(title, number of the person or scene, lines)] of what a map can start; ``lines()`` makes them."""
        game, out, found = self.game, [], self.game.objects(number)
        for p in found["people"]:
            out.append((f"person at {p['x']},{p['y']}: {p['who']:02X}" + ("" if p["there"] else ", not there in a new game"), p["who"], lambda k=p["who"]: self.people.record(k)))
        for t in found["triggers"]:
            text = game.line("triggers", t)
            scene = t.get("scene", 0x16 if t.get("special") == 0 else None)
            out.append((f"square at {t['x']},{t['y']}", scene or 0, lambda s=scene, w=text: [(CHOICE, w, [("event", s)] if s is not None else []), *(self.people.scene(s, "    ") if s is not None else ())]))
        return out

    def events(self, group, number):
        if group == PEOPLE:
            return {"events": [self._event(k, f"person {k:02X}", self.people.record(k)) for k in range(number * BLOCK, number * BLOCK + BLOCK)]}
        if group == SCENES:
            starts = self.game.scenes.starts()
            return {"events": [self._event(n, f"scene {n:02X}", [(CHOICE, self.game.readable(f"starts by {s}"), []) for s in starts[n]] + self.people.scene(n)) for n in range(self.scenes)]}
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
        return f"scene {n:02X}" if kind == "event" else f"text {n}" if kind == "dialogue" else f"person {n:02X} is there" if kind == "flag" else f"shop {n - 0xC0}"

    def place_of(self, event):
        """(group, number, index) of a scene in the list by number."""
        return SCENES, 0, event

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)]: every person and scene by number, and the maps where a person who does it stands."""
        if self._index is None:
            index = defaultdict(list)
            stands = defaultdict(list)
            for group, _pack, number in self.maps():
                if group == BY_MAP and number != WORLD:
                    for i, p in enumerate(self.game.objects(number)["people"]):
                        stands[p["who"]].append((number, i))
            for group, _pack, number in self.maps():
                if group == BY_MAP:
                    continue
                for i, event in enumerate(self.events(group, number)["events"]):
                    own = True                              # the steps of a scene are counted with the scene, not with the person who starts it
                    for line, (op, text, links) in enumerate(event["scripts"]):
                        own = own and not (group == PEOPLE and op == CHOICE and text.startswith("scene ") and text.endswith(":"))
                        if op != CHOICE and group == SCENES:
                            index["op", op].append((group, number, i, line))
                        for link in links if own else ():
                            index[link].append((group, number, i, line))
                            if group == PEOPLE:
                                index[link] += [(BY_MAP, m, at, line) for m, at in stands[event["event_id"]]]
            self._index = dict(index)
        return self._index


class Ff2AiService:
    """What a monster does is a rule of the program (0C:A35E) and a row of eight acts; the listing gives both for each."""

    def __init__(self, game: Ff2Game):
        self.game = game

    def scripts(self, _bank):
        return [(i, self.game.tables.name("monsters", i), False) for i in range(self.game.rom.count("monsters"))]

    def listing(self, _bank, slot):
        monster = self.game.rom.monster(slot)
        said = ["does nothing while dead, stone, asleep or paralysed",
                f"runs, unless the formation forbids it, when a number from 1 to 100 is below: (hit points of the party less those of the monsters) / 32 + its fear ({monster['fear']}) - 170",
                "else draws one of its acts:" if monster["acts"] is not None else "else it attacks"]
        lines = [BscLine(0, "", "the rule of every monster (0C:A35E), with its own numbers", "turn")]
        for text in said:
            lines.append(BscLine(len(lines), "", "  " + text, ""))
        if monster["acts"] is not None:
            for act, chance in self.game.tables.acts(monster["acts"]):
                lines.append(BscLine(len(lines), f"{act:02x}", f"      {chance} of 100: {self.game.tables.act(act)}", ""))
        lines.append(BscLine(len(lines), "", "  its attack falls on a living member by chance, never on one in the back row", ""))
        return {"slot": slot}, lines

    def stepper(self, *_a, **_k):
        raise NotImplementedError("the monsters of this game have no scripts to step through")
