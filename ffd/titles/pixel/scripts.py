"""Scripts of a Pixel Remaster, for Script Tools: those of the floors, those that belong to no floor, the scenes of battles, and what monsters do.

A script is a file of commands under the makers' names. An event here is one script; a line is one command in words, from FFSentinel's
``data/pr_commands.json`` (evidence: its ``docs/games/pr-scripts.md``). What that list does not explain stays at the end of a line as it is. No Tk.
"""
from __future__ import annotations

import os
from collections import defaultdict

from ...services.scripts import BscLine, EventPacket
from .data import PixelGame

MAPS, LOOSE, BATTLES = 0, 1, 2
#: kind of an operand -> the table its number is a row of
TABLE_OF = {"monster": "monster", "content": "content", "product": "product", "ability": "ability", "item": "item", "party": "monster_party",
            "character": "character_status", "conditionrow": "condition", "song": "bgm_asset", "sound": "se_asset", "vehicle": "transportation"}


class PixelEventService:
    """The interface of ``services.scripts.EventService``. A script line is ``(-1, b"", text, links)``; a link is ``(kind, number)``."""
    USAGE = ("map", "monster", "monster_party", "content", "item", "ability", "product", "character_status", "condition", "bgm_asset", "se_asset")

    def __init__(self, game: PixelGame):
        self.game, self.files, self._index, self._kept = game, game.files, None, {}
        self.commands = game.reader.COMMANDS

    # -------------------------------------------------------------- lists
    @property
    def loose(self) -> list:
        """(label, [paths]) of scripts no floor names: the shared ones by their folder, then those of map folders."""
        if "loose" not in self._kept:
            G, game = self.files, self.game
            named = {path.lower() for n in game.map_numbers for _name, path in game.scripts_of(n)}
            groups = defaultdict(list)
            for path in G.scripts("shared"):
                groups["Shared: " + (os.path.basename(os.path.dirname(path)) or "Map_Script")].append(path)
            for path in G.scripts("field"):
                if path.lower() not in named:
                    groups["In a map's folder, named by no floor"].append(path)
            self._kept["loose"] = list(groups.items())
        return self._kept["loose"]

    def maps(self):
        out = [(MAPS, 0, n) for n in self.game.map_numbers if self.game.scripts_of(n)]
        out += [(LOOSE, 0, i) for i in range(len(self.loose))]
        return out + ([(BATTLES, 0, 0)] if self.files.scripts("battle") else [])

    @staticmethod
    def group_label(group):
        return ("Floors", "Scripts of no floor", "Scenes of battles")[group]

    def map_label(self, group, _pack, number):
        return self.game.map_label(number) if group == MAPS else self.loose[number][0] if group == LOOSE else "BattleScript"

    def _paths(self, group, number) -> list:
        if group == MAPS:
            return [path for _name, path in self.game.scripts_of(number)]
        return self.loose[number][1] if group == LOOSE else self.files.scripts("battle")

    @property
    def places(self) -> dict:
        """Name of a script in small letters -> (group, number, event index)."""
        if "places" not in self._kept:
            self._kept["places"] = {os.path.basename(path)[:-5].lower(): (group, n, i) for group, _pack, n in reversed(self.maps())
                                    for i, path in enumerate(self._paths(group, n))}
        return self._kept["places"]

    def place_of(self, key):
        return self.places[key]

    # ------------------------------------------------------------ events
    def _links(self, c) -> list:
        """What a command names: rows of tables, floors, other scripts."""
        entry, G, out = self.commands.get(c.name), self.files, []
        if not entry:
            return out
        for o in entry.get("operands", ()):
            at, kind = (o["at"][0], int(o["at"][1:])), G.kind(o)
            values = {"i": c.whole, "r": c.real, "s": c.words}[at[0]]
            v = values[at[1]] if at[1] < len(values) else None
            if kind == "map" and isinstance(v, int) and self.game.row(v):
                out.append(("map", v))
            elif kind in TABLE_OF and isinstance(v, int) and v > 0 and v in G.rows(TABLE_OF[kind]):
                out.append((TABLE_OF[kind], v))
            elif kind == "script" and isinstance(v, str) and v.lower() in self.places:
                out.append(("event", v.lower()))
        for k in ("acts", "times"):
            if k in entry:
                out += [("ability", v) for v in c.whole[entry[k]:] if v and v in G.rows("ability")]
        return out

    def steps(self, path) -> list:
        """(whether it is the name of a segment, text, links) for every line of a script; a segment begins with a line of its name."""
        G = self.files
        try:
            script = G.script(path)
        except self.game.reader.NoScript:
            return [(False, "this file is named as a script and holds something else", [])]
        start = {at: name for name, at, _count in script.segments}
        start.setdefault(sum(count for _n, _a, count in script.segments), "(behind the last segment)")
        out = []
        for c in script.commands:
            if start.get(c.number):
                out.append((True, f"{start[c.number]}:", []))
            words = G.worded(c, start) if c.name in self.commands else G.bare(c)
            out.append((False, f"{c.number:04d}  {words}" + (f"   # {c.comment}" if c.comment else ""), self._links(c)))
        return out

    def events(self, group, number):
        if (group, number) not in self._kept:
            made = []
            for i, path in enumerate(self._paths(group, number)):
                steps = self.steps(path)
                made.append({"event_id": i, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": [(-1, b"", text, links) for _head, text, links in steps],
                             "summary": f"{os.path.basename(path)[:-5]}: {sum(not head for head, _t, _l in steps)} commands" + self._older(os.path.basename(path)[:-5])})
            if len(self._kept) > 40:
                self._kept = {k: v for k, v in self._kept.items() if isinstance(k, str)}
            self._kept[group, number] = made
        return {"events": self._kept[group, number]}

    def _older(self, name) -> str:
        """The events of the first version that say the same lines."""
        old = self.game.older.scene(name) if self.game.older else []
        return f", old event{'s' if len(old) > 1 else ''} " + ", ".join(map(str, old[:6])) + (" and others" if len(old) > 6 else "") if old else ""

    # ------------------------------------------------------------- links
    def _label(self, kind, n) -> str:
        if kind == "map":
            return f"floor {self.game.map_label(n)}"
        if kind == "event":
            return f"script {n}"
        return f"{kind} {n} {self.game.tables.name(kind, n)}".rstrip()

    def packets(self, lines):
        return [EventPacket(i, op, raw, text, [(self._label(kind, n), kind, n) for kind, n in links]) for i, (op, raw, text, links) in enumerate(lines)]

    def usage_index(self):
        """(kind, number) -> [(group, number of the floor or list, event index, line)] over every script."""
        if self._index is None:
            index = defaultdict(list)
            for group, _pack, number in self.maps():
                for i, path in enumerate(self._paths(group, number)):
                    for line, (_head, _text, links) in enumerate(self.steps(path)):
                        for link in links:
                            if link[0] != "event":
                                index[link].append((group, number, i, line))
            self._index = dict(index)
        return self._index


class PixelAiService:
    """What a monster does in battle: the script that its row names, a line a command."""
    note = "the script a monster's row names; a segment is a part that other commands jump to or call"

    def __init__(self, game: PixelGame):
        self.game, self.files, self._events = game, game.files, PixelEventService(game)
        names = game.files.rows("monster_ai_script")
        #: monster -> (its name, name of its script, path or None)
        self.owners = {}
        for i, row in game.files.rows("monster").items():
            name = names.get(row.get("script_id"), {}).get("script_name")
            if name:
                self.owners[i] = (game.reader.plain(game.files.title("monster", i)), str(name), game.script_paths.get(str(name).lower()))

    def scripts(self, _bank):
        return [(i, f"{name}  ({script}{'' if path else ', not in the game'})", path is None) for i, (name, script, path) in self.owners.items()]

    def listing(self, _bank, slot):
        _name, script, path = self.owners[slot]
        if path is None:
            return {"slot": slot}, [BscLine(0, "", f"its row names {script}, and the game has no such file", "")]
        lines, label = [], ""
        for head, text, _links in self._events.steps(path):
            if head:
                label = text[:-1]
            else:
                lines.append(BscLine(len(lines), "", text.strip(), label))
                label = ""
        return {"slot": slot}, lines or [BscLine(0, "", "an empty script", "")]

    def stepper(self, *_a, **_k):
        raise NotImplementedError("listing only: the Pixel Remasters have no reference interpreter yet")
