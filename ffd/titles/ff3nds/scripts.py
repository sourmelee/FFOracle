"""Event scripts of Final Fantasy III for Nintendo DS, for Script Tools, and what each monster does in battle.

A map's file holds numbered scripts; a figure's script has the figure's number. A script has three stages (start, body, end), each a place in
one common code. An event here is one script with everything its stages can reach in this file, in the words of FFSentinel's
``ff3_nds_maps.py``. The routines all maps share (``global.script``) are a group of their own. No Tk.
"""
from __future__ import annotations

from collections import defaultdict

from ...services.scripts import BscLine, EventPacket

MAPS, SHARED = 0, 1                        # the groups of the event tree
HEAD = -1                                  # a line that is a heading, not an instruction
STAGES = ("start", "body", "end")
THINGS = ("items", "weapons", "armour", "magic", "key_items")
BATTLES = "event_monster_party_table"
#: instruction -> which of its words are things
GIVES = {"give": (0,), "take": (0,), "jump_if_thing_used": (0,), "jump_if_have": (0,), "chest": (1,), "equip": (1, 2, 3, 4, 5)}
#: instruction -> which of its words is a battle of an event
FIGHTS = {"battle": 0, "chest": 4, "chest_gil": 4}
FLAG = 10000                               # a flag of bank b is b x 10000 + its number in Usage


class Ff3NdsEventService:
    """The interface of ``services.scripts.EventService``. A script line is ``(op, text, links)``."""
    USAGE = (*THINGS, BATTLES, "map", "flag", "message", "op")

    def __init__(self, game):
        self.game, self.plans, self.reader = game, game.plans, game.plans.reader
        self._kept, self._index = {}, None

    def maps(self):
        return [(MAPS, 0, n) for n in self.plans.names] + [(SHARED, 0, 0)]

    @staticmethod
    def group_label(group):
        return ("Maps", "Shared by all maps")[group]

    def map_label(self, group, _pack, number):
        return "global.script" if group == SHARED else self.game.map_label(number)

    # ------------------------------------------------------------ events
    def _lines(self, name, places):
        """The instructions that can run from ``places`` [(heading, place)], each heading before its own."""
        reader = self.reader
        script, marks, out, done = reader.script(name), reader.marks(name), [], set()
        for head, at in places:
            if at not in script.places:
                continue
            if at in done:
                out.append((HEAD, f"{head}: from {marks.get(at, at)}, above", []))
                continue
            out.append((HEAD, head, []))
            for place, op, words in script.part(at):
                if place in done:
                    continue
                done.add(place)
                mark = f"{marks[place]}:" if place in marks else ""
                out.append((op, f"{mark:>10} {reader.said(name, op, words, marks)}", self.links(name, op, words)))
        return out

    def _event(self, number, title, lines):
        first = next((text.partition(";")[2] for op, text, _links in lines if op == 100), "")
        first = first or next((text.strip() for op, text, _links in lines if op != HEAD and op not in (5, 14)), "nothing" if len(lines) < 4 else "")
        return {"event_id": number, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": lines,
                "summary": f"{title}: {' '.join(first.split())[:90]}"}

    def _made(self, group, number):
        reader = self.reader
        if group == SHARED:
            script, marks = reader.script("global"), reader.marks("global")
            return [self._event(k, f"routine global_{k}", self._lines("global", [(marks[at], at)])) for k, at in enumerate(sorted(script.labels.values()), 1)]
        name = self.plans.names[number]
        figures, chests, out = {f["number"]: f for f in reader.figures(name)}, self.plans._chests, []
        for who, *stages in reader.script(name).entries:
            f = figures.get(who)
            held = chests.get((name, who))
            what = "no figure" if f is None else f"a box: {f'{held[0]} gil' if held[1] else self.game.thing_name(held[0])}" if held else ("nobody's" if f["name"] == "Logic" else f"figure {f['name']}")
            out.append(self._event(who, f"script {who} ({what}{', runs from the start' if f and f['running'] else ''})",
                                   self._lines(name, [(f"{stage} of script {who}", at) for stage, at in zip(STAGES, stages)])))
        return out

    def events(self, group, number):
        key = (group, number)
        if key not in self._kept:
            if len(self._kept) > 30:
                self._kept.clear()
            self._kept[key] = self._made(group, number)
        return {"events": self._kept[key]}

    # ------------------------------------------------------------- links
    def links(self, name, op, words):
        """(kind, number) of everything an instruction names."""
        reader, does, out = self.reader, self.reader.ops[op]["name"], []
        for i in GIVES.get(does, ()):
            found = self.game.tables.thing(words[i]) if words[i] else None
            if found is not None and found[0] in THINGS:
                out.append((found[0], words[i]))
        if does in FIGHTS and words[FIGHTS[does]]:
            out.append((BATTLES, words[FIGHTS[does]]))
        if does in ("go_to_map", "go_to_world"):
            to = self.plans.number_of(words[0])
            if to is not None:
                out.append(("map", to))
        if does in ("call", "call_if", "call_unless") and words[-2] == 2:
            out.append(("event", reader.shared(words[-1])))
        names = reader.ops[op]["words"]
        if names[:2] == ["bank", "flag"]:
            bank = 2 if words[0] == 10 else words[0]
            out.append(("flag", bank * FLAG + words[1]))
        elif does in ("chest", "chest_gil"):
            out.append(("flag", FLAG + words[3]))
        if does == "message":
            out.append(("message", words[1]))
        return out

    def packets(self, lines):
        return [EventPacket(i, op, b"", text, [(self._label(kind, n), kind, n) for kind, n in links]) for i, (op, text, links) in enumerate(lines)]

    def _label(self, kind, n):
        if kind == "map":
            return f"map {self.game.map_label(n)}"
        if kind == "event":
            return f"shared routine global_{n}"
        if kind == "flag":
            return f"flag {n % FLAG} of bank {n // FLAG}"
        if kind == BATTLES:
            return f"battle {n}: {self.reader.battle(n, True) or '?'}"
        return f"message {n}" if kind == "message" else f"{n} {self.game.tables.name(kind, n)}".rstrip()

    @staticmethod
    def place_of(routine):
        """(group, number, index) of a shared routine."""
        return SHARED, 0, routine - 1

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)] over every script; the code that several scripts reach is counted with each."""
        if self._index is None:
            index = defaultdict(list)
            for group, _pack, number in self.maps():
                for i, event in enumerate(self._made(group, number)):
                    for line, (op, _text, links) in enumerate(event["scripts"]):
                        if op == HEAD:
                            continue
                        index["op", op].append((group, number, i, line))
                        for link in links:
                            index[link].append((group, number, i, line))
            self._index = dict(index)
        return self._index


class Ff3NdsAiService:
    """What a monster does is a rule of the program (overlay 0, 020D3A70); the listing gives it with the numbers of the monster."""
    note = "the monsters of this game have no scripts: the rule of the program, with each one's own numbers"

    def __init__(self, game):
        self.game = game

    def scripts(self, _bank):
        return [(row.id, row.name, False) for row in self.game.tables.rows("monster_parameter")]

    def _special(self, number):
        """What a special attack is, in words, from its row or as a spell."""
        tables = self.game.tables
        row, found = tables.row("monster_special_attack", number), tables.thing(number)
        if row is None:
            return [f"casts {found[1]}" if found else f"attack {number}"]
        values = [v for k, v in row.fields.items() if k.startswith("value_") and int(v)]
        if int(row.fields["kind"]) == 1:
            return ["casts one of these, each place as likely:", *(f"    {getattr(v, 'text', '') or v}" for v in values)]
        extra = ", ".join(getattr(v, "text", "") or str(v) for v in values)
        name = row.name or (found[1] if found else "") or f"attack {number}"
        return [f"{name} (its own attack, kind {row.fields['kind']}{': ' + extra if extra and extra != name else ''})"]

    def listing(self, _bank, slot):
        f = self.game.tables.row("monster_parameter", slot).fields
        lines = []

        def say(text, label=""):
            lines.append(BscLine(len(lines), "", text, label))
        n = int(f["actions"])
        say(f"{n} action{'' if n == 1 else 's'} in a turn; for each of them:" if n else "no action of its own in a turn", "turn")
        specials = [k for k in (1, 2) if int(f[f"special_attack_{k}"])]
        for k in specials:
            number, percent, share = (int(f[f"special_attack_{k}{x}"]) for x in ("", "_percent", "_hp_percent"))
            say(f"{'else, ' if k == 2 and 1 in specials else ''}a number from 0 to 100 not above {percent}" + (f", and its HP not above {share} % of the most" if share < 100 else "") + ":", f"special {k}")
            for text in self._special(number):
                say("    " + text)
        if n:
            say("else a blow at a member by chance" if specials else "a blow at a member by chance")
        if specials:
            say("One special attack or spell in a turn at most. Silenced it casts no spell; as a toad or confused it only strikes, confused at a monster.", "rules")
        if int(f["divides"]):
            say("Divides when it is hurt, still stands and is free to act, while at most two monsters stand.", "" if specials else "rules")
        return {"slot": slot}, lines

    def stepper(self, *_a, **_k):
        raise NotImplementedError("the monsters of this game have no scripts to step through")


