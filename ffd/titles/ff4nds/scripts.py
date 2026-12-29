"""Event scripts of Final Fantasy IV for Nintendo DS, for Script Tools: the language of Final Fantasy III for Nintendo DS made longer (500 instructions for 297)
in the words of FFSentinel's ``ff4_nds_maps.py``; the scenes that run inside battles, a language of their own (``ff4_nds_scenes.py``); and what each monster does and
when (``ff4_nds_minds.py``). No Tk."""
from __future__ import annotations

from ...services.scripts import BscLine
from ..ff3nds.scripts import FLAG, HEAD, SHARED, Ff3NdsAiService, Ff3NdsEventService
from ..ffsentinel import tool
from .tables import THINGS

BATTLES, MONSTERS = "monster_party_table", "monster_parameter"
SCENES = 2                                 # the third group of the event tree
OF_SCENES = 1000                           # an instruction of a scene is this + its number, for Find usage


class Ff4NdsEventService(Ff3NdsEventService):
    USAGE = (*THINGS, BATTLES, MONSTERS, "map", "scene", "flag", "message", "op")

    def __init__(self, game):
        super().__init__(game)
        module = tool("ff4_nds_maps")
        self.gives = {**{does: (i,) for does, i in module.THINGS.items()}, "equip": (1, 2, 3, 4, 5), "learn": (1,)}
        self.says = module.MESSAGES

    # ------------------------------------------------ scenes inside battles
    @property
    def scenes(self):
        return self.game.scenes

    def maps(self):
        return super().maps() + [(SCENES, 0, n) for n in sorted(self.scenes.scenes)]

    @staticmethod
    def group_label(group):
        return "Scenes inside battles" if group == SCENES else Ff3NdsEventService.group_label(group)

    def map_label(self, group, pack, number):
        if group != SCENES:
            return super().map_label(group, pack, number)
        names = dict.fromkeys(name for battle, _when in self.scenes.battles.get(number, ()) for name in self._who(battle))
        return f"scene {number}: {', '.join(names) or 'run by no battle'}"

    def _who(self, battle):
        return dict.fromkeys(self.scenes.monsters.get(m, str(m)) for m in self.game.parties.get(battle, ()))

    def _made(self, group, number):
        if group != SCENES:
            return super()._made(group, number)
        scenes, lines = self.scenes, []
        when = tool("ff4_nds_scenes").WHEN
        for battle, k in scenes.battles.get(number, ()):
            lines.append((HEAD, f"battle {battle}, {when[k]}", [(BATTLES, battle)]))
        for op, words in scenes.scenes[number]:
            text = scenes.line(op, words)
            lines.append((OF_SCENES + op, text if op == 10 else f"    {text}", self._links_of_scene(op, words)))
        said = next((text.partition(": ")[2] for op, text, _links in lines if op == OF_SCENES + 14), "")
        return [{"event_id": number, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": lines, "summary": f"scene {number}" + (f": {said[:90]}" if said else "")}]

    def _links_of_scene(self, op, words):
        out, kinds = [], tool("ff4_nds_scenes").OPS[op][1]
        for i, (kind, n) in enumerate(zip(kinds, words)):
            if kind == "m" or kind == "w" and words[i - 1] == 1:
                out.append((MONSTERS, n))
            elif kind == "d":
                found = self.game.tables.thing(n)
                out += [(found[0], n)] if found else []
            elif kind == "t":
                out.append(("message", n))
        return out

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
        if kind == MONSTERS:
            return f"monster {n} {self.scenes.monsters.get(n, '')}".rstrip()
        return super()._label(kind, n)


class Ff4NdsAiService(Ff3NdsAiService):
    note = "a plan, others while something is so, and answers to what was just done to it; its stage is set by its deeds and the scenes of its battle"

    def listing(self, _bank, slot):
        minds, lines = self.game.rules.minds, []

        def say(text, label=""):
            lines.append(BscLine(len(lines), "", text, label))
        if slot not in minds.minds:
            say("no row of its own", "nothing")
            return {"slot": slot}, lines
        plan, instead, answers = minds.minds[slot]

        def steps(number):
            by_chance, found = minds.plans[number][0], minds.steps(number)
            if by_chance and len(found) > 1:
                say("one of these each time, by chance:")
            for does, whom in found or [(0, 0)]:
                say(f"    {minds.deed_name(does)}" + (f" at {minds.whom(whom)}" if does and whom else ""))
        say("in this order, then again from the first:" if not minds.plans[plan][0] and len(minds.steps(plan)) > 1 else "what it does:", "plan")
        steps(plan)
        for w in instead:
            gives, bits = minds.when[w]
            say(f"while {minds.asked(bits)}:", "instead")
            steps(gives)
        for w in answers:
            gives, bits = minds.when[w]
            say(f"after a deed, when {minds.asked(bits)}:", "answer")
            for does, whom, chance in minds.answers[gives]:
                if does != -1:
                    say(f"    {minds.deed_name(does)}" + (f" at {minds.whom(whom)}" if whom else "") + (f", {chance} in 100" if chance < 100 else ""))
        scenes = self.game.scenes
        for battle, monsters in sorted(self.game.parties.items()):
            for n, when in zip(scenes.of.get(battle, ()) if slot in monsters else (), tool("ff4_nds_scenes").WHEN):
                if n >= 0:
                    say(f"battle {battle} runs scene {n} {when} (Field events, Scenes inside battles)", "scene")
        return {"slot": slot}, lines


__all__ = ["BATTLES", "SCENES", "SHARED", "Ff4NdsAiService", "Ff4NdsEventService"]
