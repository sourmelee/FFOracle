"""Event scripts of Final Fantasy IV for Nintendo DS, for Script Tools: the language of Final Fantasy III for Nintendo DS made longer (500 instructions for 297),
in the words of FFSentinel's ``ff4_nds_maps.py``. And what each monster can use; when it does so is in ``battle_ai.bbd``, which is not read yet. No Tk."""
from __future__ import annotations

from ...services.scripts import BscLine
from ..ff3nds.scripts import FLAG, SHARED, Ff3NdsAiService, Ff3NdsEventService
from ..ffsentinel import tool
from .tables import THINGS

BATTLES = "monster_party_table"


class Ff4NdsEventService(Ff3NdsEventService):
    USAGE = (*THINGS, BATTLES, "map", "scene", "flag", "message", "op")

    def __init__(self, game):
        super().__init__(game)
        module = tool("ff4_nds_maps")
        self.gives = {**{does: (i,) for does, i in module.THINGS.items()}, "equip": (1, 2, 3, 4, 5), "learn": (1,)}
        self.says = module.MESSAGES

    # ------------------------------------------------------------- links
    def links(self, name, op, words):
        """(kind, number) of everything an instruction names."""
        reader, does, out = self.reader, self.reader.ops[op]["name"], []
        for i in self.gives.get(does, ()):
            found = self.game.tables.thing(words[i]) if words[i] else None
            if found is not None:
                out.append((found[0], words[i]))
        fight = words[0] if does == "battle" else words[4] if does in ("chest", "chest_gil") else 0
        if fight:
            out.append((BATTLES, fight))
        to = words[0] if does in ("go_to_map", "go_to_world", "then_go_to", "way_back", "world_place") else words[1] if does in ("way", "way_closed") else None
        if to is not None and self.plans.number_of(to) is not None:
            out.append(("map", self.plans.number_of(to)))
        if does in ("play_event", "event_follows"):
            event, part = words[:2] if does == "play_event" else words[1:3]
            scene = self.plans.number_of(f"e{event:02d}_{part:02d}")
            if scene is not None:
                out.append(("scene", scene))
        if does in ("call", "call_if", "call_unless") and words[-2] == 2:
            out.append(("event", reader.shared(words[-1])))
        if reader.ops[op]["words"][:2] == ["bank", "flag"]:
            out.append(("flag", (2 if words[0] == 10 else words[0]) * FLAG + words[1]))
        elif does in ("chest", "chest_gil"):
            out.append(("flag", FLAG + words[3]))
        if does in self.says and does != "nothing_343":
            out.append(("message", words[self.says[does]]))
        return out

    def _label(self, kind, n):
        if kind == "scene":
            return f"scene {self.game.map_label(n)}"
        if kind == BATTLES:
            return f"battle {n}: {self.reader.battle(n) or '?'}"
        return super()._label(kind, n)


class Ff4NdsAiService(Ff3NdsAiService):
    note = "what each monster can use, from the table the battle loads; when it uses what is in battle_ai.bbd, which is not read yet"

    def listing(self, _bank, slot):
        tables, lines = self.game.tables, []

        def say(text, label=""):
            lines.append(BscLine(len(lines), "", text, label))
        row = tables.row("monster_08", slot)
        if row is None:
            say("no list of its own", "can use")
            return {"slot": slot}, lines
        for k in range(1, 11):
            ability = row.fields[f"ability_{k}"]
            if int(ability) >= 0:
                numbers = tables.row("magic_parameter", int(ability))
                what = ", ".join(f"{name.replace('_', ' ')} {numbers.fields[name]}" for name in ("power", "chance", "element", "condition") if numbers is not None and int(numbers.fields[name]))
                say(f"{getattr(ability, 'text', '') or ability}" + (f" ({what})" if what else ""), "can use" if not lines else "")
        return {"slot": slot}, lines


__all__ = ["BATTLES", "SHARED", "Ff4NdsAiService", "Ff4NdsEventService"]
