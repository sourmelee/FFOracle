"""Field events and monster scripts of the FF5 console editions for Script Tools."""
from __future__ import annotations

from collections import defaultdict

from ...services.scripts import BscLine, EventPacket
from .data import RomGame

BY_MAP, BY_NUMBER = 0, 1                   # the two groups of the event tree
BLOCK = 50                                 # events per entry of the second group
TABLE = {"magic": "magic", "items": "items", "jobs": "jobs", "shops": "shops", "event_battles": "event_battles"}


class RomEventService:
    """The interface of ``services.scripts.EventService``. Maps list what their people and triggers
    start; a second group holds every script by number. A script line is ``(op, text, links)``."""
    USAGE = ("items", "magic", "jobs", "shops", "event_battles", "map", "event", "dialogue", "op")

    def __init__(self, game: RomGame):
        self.game, self._index = game, None

    def maps(self):
        own = [(BY_MAP, 0, m) for m in self.game.map_numbers
               if self.game.objects(m)["people"] or self.game.objects(m)["triggers"]]
        return own + [(BY_NUMBER, 0, i) for i in range((self.game.script.events + BLOCK - 1) // BLOCK)]

    @staticmethod
    def group_label(group):
        return ("Maps: people and triggers", "Every script, by number")[group]

    def map_label(self, group, _pack, number):
        if group == BY_NUMBER:
            return f"events {number * BLOCK} to {min(number * BLOCK + BLOCK, self.game.script.events) - 1}"
        return f"map {number}  {self.game.place(number)}".rstrip()

    # ------------------------------------------------------------ events
    def events(self, group, number):
        if group == BY_NUMBER:
            last = min((number + 1) * BLOCK, self.game.script.events)
            return {"events": [self._event(i, "") for i in range(number * BLOCK, last)]}
        found, out, seen = self.game.objects(number), [], set()
        for kind, items in (("person", found["people"]), ("trigger", found["triggers"])):
            for item in items:
                if (kind, item["list"]) in seen:
                    continue
                seen.add((kind, item["list"]))
                out += self._list(item, self._who(kind, item))
        return {"events": out}

    @staticmethod
    def _who(kind, item):
        look = f", picture {item['sprite']:02X}" if kind == "person" else ""
        return f"{kind} at {item['x']},{item['y']}{look}, list {item['list']}"

    def _list(self, item, who):
        """The rows of the event list of a person or square as events; its dialogues lead each of them."""
        script, number = self.game.script, item["list"]
        rows, talk, _left = script.lists_of(item)
        said = [(-1, f'list dialogue {k}: {n}  "{script.said(n)}"', [("dialogue", n)]) for k, n in enumerate(talk)]
        if not rows:
            return [self._pack(number, who, said)] if said else []
        out = []
        for conditions, event in rows:
            when = " and ".join(map(script.condition, conditions)) or "always"
            entry = self._event(event, f"{who}: {when}")
            entry["scripts"] = said + entry["scripts"]
            out.append(entry)
        return out

    def _event(self, number, who):
        lines = [(raw[0], text, links) for _at, raw, text, links in self.game.script.event(number)]
        first = next((text for _op, text, _links in lines if '"' in text), "") if not who else ""
        return self._pack(number, who or first[:90] or f"{len(lines)} commands", lines)

    @staticmethod
    def _pack(number, summary, lines):
        return {"event_id": number, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "summary": summary, "scripts": lines}

    # ------------------------------------------------------------- links
    def packets(self, lines):
        return [EventPacket(i, op, b"", text, [(self._label(kind, n), kind, n) for kind, n in links])
                for i, (op, text, links) in enumerate(lines)]

    def _label(self, kind, n):
        if kind == "map":
            return f"map {n} {self.game.place(n)}".rstrip()
        if kind in TABLE:
            return f"{kind.replace('_', ' ')} {n} {self.game.tables.name(kind, n) if kind in ('items', 'magic', 'jobs') else ''}".rstrip()
        return f"{kind} {n}"

    def place_of(self, event):
        """(group, number, index) of an event script in the second group."""
        return BY_NUMBER, event // BLOCK, event % BLOCK

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)], over every script."""
        if self._index is None:
            index = defaultdict(list)
            for i in range(self.game.script.events):
                where = self.place_of(i)
                for line, (_at, raw, _text, links) in enumerate(self.game.script.event(i)):
                    index["op", raw[0]].append((*where, line))
                    for link in links:
                        index[link].append((*where, line))
            self._index = dict(index)
        return self._index


class RomAiService:
    """Monster scripts as listings: the turn part, then the reaction part."""

    def __init__(self, game: RomGame):
        self.game = game
        self._offsets = game.rom.ai_offsets()

    def scripts(self, _bank):
        used = {row.id: row.name for row in self.game.tables.rows("monsters")}
        out, seen = [], {}
        for i, at in enumerate(self._offsets):
            same = seen.setdefault(at, i)
            out.append((i, used.get(i, "") + (f" (same as {same})" if same != i else ""), i not in used))
        return out

    def listing(self, _bank, slot):
        lines, at, fresh = [], self._offsets[slot], True
        for part, kind, raw, text, _links in self.game.script.ai(slot):
            label = ("turn" if part == 0 else "reaction") if fresh else ""
            fresh = kind == "end"
            lines.append(BscLine(at, raw.hex(), ("if " if kind == "if" else "" if kind == "end" else "    ") + text, label))
            at += len(raw)
        # the marks between conditions and actions take a byte each, so positions here only order the lines
        return {"slot": slot}, lines

    def stepper(self, *_a, **_k):
        raise NotImplementedError("listing only: FF5 has no reference interpreter yet")
