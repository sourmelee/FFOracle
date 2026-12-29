"""The rules of battle of Final Fantasy IV for Nintendo DS, for the Battle Calculator and the monsters' page of Script Tools.

Every rule here is FFSentinel's ``ff4_nds_rules``, which gave the same numbers as the cartridge's own routines with the same draws of chance; what a monster does
is its ``ff4_nds_minds``, commands and time its ``ff4_nds_deeds`` (``docs/games/ff4-nds-rules.md`` there). A rule with draws of chance is tried many times with draws from a seed. No Tk.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from typing import List, Optional, Tuple

from ..ffsentinel import tool

NONE = "(none)"
TRIES = 1000
#: place on the member -> the bit of a thing's slot
SLOTS = {"right": 1, "left": 2, "head": 4, "body": 8, "arms": 16}
#: abilities that change a number of the calculator
ABILITIES = (30, 55, 72, 167, 170, 171)
LUST, FARMER, HUNTER, THROWN = 172, 173, 174, 42
ITEM_LORE, THINGS_IN_BATTLE = 30, 2
#: the conditions a page offers: those that change a number or do something as time goes by
MEMBER_CONDITIONS = (4, 6, 7, 8, 11, 12, 13, 14, 17, 18, 21, 22, 23, 26, 27, 28, 32, 34, 35, 36, 37)
MONSTER_CONDITIONS = (4, 6, 7, 8, 11, 12, 13, 14, 15, 17, 18, 21, 22, 24, 29, 31, 32, 35, 36, 37)
#: the length of a beat of the clock at the six speeds of battle, in 4096ths, and which of them the page uses
BEAT = 4096


@dataclass
class Setup:
    """What the page asks for. Things, spells and conditions by number, 0 or -1 for none."""
    who: int = 0
    level: int = 20
    right: int = 0
    left: int = 0
    head: int = 0
    body: int = 0
    arms: int = 0
    ability: int = 0
    member_condition: int = -1
    focus: int = 0
    back: bool = False
    critical_hp: bool = False
    monster: int = 0
    monster_condition: int = -1
    spell: int = 0
    targets: int = 1


def _span(r, what="") -> str:
    tail = f" {what}" if what else ""
    return f"{r['least']:,}{tail}" if r["least"] == r["most"] else f"{r['least']:,} to {r['most']:,}{tail} (mean {r['mean']:,.0f})"


def _percent(n) -> str:
    return f"{n:.0f} %" if n in (0, 100) or 0.5 <= n <= 99.5 else f"{n:.1f} %"


class Rules:
    """The lists the page chooses from, and the reckoning."""

    def __init__(self, game):
        self.R, self.game, self.reader = tool("ff4_nds_rules"), game, game.reader
        self.names, self.monsters = self.reader.names(), {k: v for k, v in self.reader.monster_names().items() if v}
        self.members = self.reader.schema["characters"]
        self.things = self.R.things(self.reader)
        self.book = self.R.spells(self.reader)
        self.shuts, self.unwanted = self.R.condition_rules(self.reader)
        self.rows = {r["number"]: r for r in self.reader.table("monster_parameter")}
        self.abilities = {r["number"]: r for r in self.reader.table("ability")}
        self.deeds = tool("ff4_nds_deeds")
        self.used = {r["number"]: r for r in self.reader.table("items") if r["uses"] & THINGS_IN_BATTLE}
        self.given = {r["number"]: (r["hp"], r["mp"]) for r in self.reader.table("thing_mends")}
        self.lasting = self.reader.table("condition_parameter")

    @cached_property
    def minds(self):
        return tool("ff4_nds_minds").Minds(self.reader)

    # ------------------------------------------------------------- lists
    @staticmethod
    def label(number, name) -> str:
        return f"{number} {name}".strip()

    @staticmethod
    def number(text, none=0) -> int:
        head = str(text).split(" ")[0]
        return int(head) if head.lstrip("-").isdigit() else none

    def condition(self, k) -> str:
        return self.game.tables.condition_names[k]

    def choices(self, what, who=None) -> List[str]:
        """What a box of the page offers; for gear only what the member may use."""
        if what == "who":
            return [self.label(i, name) for i, name in enumerate(self.members)]
        if what == "monster":
            return [self.label(n, name) for n, name in sorted(self.monsters.items())]
        if what == "spell":
            return [NONE] + [self.label(n, self.names.get(n, "")) for n, r in sorted(self.book.items()) if self.names.get(n) and r["way"] < 2 and (r["power"] or r["condition"] or r["condition_high"])] + \
                [self.label(n, self.names.get(n, "")) for n in sorted(self.used) if n not in self.book]
        if what == "ability":
            return [NONE] + [self.label(n, self.names.get(n, "")) for n in ABILITIES]
        if what in ("member_condition", "monster_condition"):
            return [NONE] + [self.label(k, self.condition(k)) for k in (MEMBER_CONDITIONS if what[1] == "e" else MONSTER_CONDITIONS)]
        return [NONE] + [self.label(n, self.names.get(n, "")) for n, r in sorted(self.things.items()) if r["slot"] & SLOTS[what] and (who is None or r["who"] >> who & 1)]

    # ----------------------------------------------------------- reckoning
    def member(self, s: Setup, **more):
        laid = 1 << s.member_condition if s.member_condition >= 0 else 0
        m = self.R.member_at(self.reader, s.who, s.level, (s.right, s.left, s.head, s.body, s.arms), (s.ability,) if s.ability else (), conditions=laid, back=int(s.back), charge=s.focus, **more)
        if s.critical_hp:
            m.hp = max(self.R.hp_of(m)[1] // 4, 1)
        return m

    def monster(self, s: Setup):
        return self.R.monster_at(self.reader, s.monster, conditions=1 << s.monster_condition if s.monster_condition >= 0 else 0, blinks=1)

    def sheet(self, s: Setup) -> List[Tuple[str, str]]:
        """A member's numbers with what is worn and what lies on him."""
        m = self.member(s)
        five, a, d, g = self.R.five_of(m), self.R.attack_of(m), self.R.defence_of(m), self.R.magic_of(m)
        lines = [("Most HP", f"{self.R.hp_of(m)[1]:,} in the mean"), *zip(("Strength", "Stamina", "Speed", "Intellect", "Spirit"), map(str, five)),
                 ("Attack, hit", f"{a['attack']}, {a['hit']}"), ("Defence, evasion", f"{d['defence']}, {d['evasion']}"), ("Magic defence, evasion", f"{g['defence']}, {g['evasion']}")]
        for title, bits in (("The blow has", a["element"]), ("Halves", d["halves"]), ("Absorbs", d["absorbs"])):
            if bits:
                lines.append((title, ", ".join(self.reader.elements(bits))))
        if a["hurts"]:
            lines.append(("Hurts more", ", ".join(self.reader.kinds(a["hurts"]))))
        if d["immune"]:
            lines.append(("Withstands", ", ".join(self._conditions(d["immune"]))))
        return lines

    def _conditions(self, bits) -> List[str]:
        return [self.condition(k) for k in range(39) if bits >> k & 1]

    def _laid(self, r, title="Lays") -> List[Tuple[str, str]]:
        return [(f"{title} {self.condition(k)}", _percent(v)) for k, v in sorted(r["laid"].items())]

    def blow(self, s: Setup, tries: int = TRIES) -> Tuple[str, str, List[Tuple[str, str]]]:
        """(headline, line below, lines) of a blow of the member at the monster."""
        R, a, t = self.R, self.member(s), self.monster(s)
        r = R.tried(lambda draws: R.strike(a, t, draws, self.shuts), tries)
        hp = R.hp_of(t)[1]
        head = "always misses" if not r["hits"] else _span(r, "HP given" if r["heals"] else "damage")
        below = f"the monster has {hp:,} HP"
        if r["mean"] and not r["heals"]:
            blows = -(-hp // max(int(r["mean"] * r["hits"] / 100), 1))
            below += ": one blow fells it" if r["least"] >= hp and r["hits"] >= 100 else f": about {blows:,} blows"
        lines = [("Hits", f"{R.chance_to_hit(a, t)} in 100" if R.SURE not in a.abilities else "always"), ("Critical", _percent(r["critical"])), *self._laid(r)]
        back = R.tried(lambda draws: R.strike(t, a, draws, self.shuts), tries)
        struck = _span(back, "HP given" if back["heals"] else "damage")
        lines += [("The monster's blow at him", f"{struck}, hits {R.chance_to_hit(t, a)} in 100" if back["hits"] else "always misses"), *self._laid(back, "  and lays")]
        return head, below, lines

    def spell(self, s: Setup, tries: int = TRIES) -> Optional[Tuple[str, List[Tuple[str, str]]]]:
        """(headline, lines) of the chosen spell, at the monster when it harms and at the member when it heals; ``None`` without one."""
        if not s.spell:
            return None
        thing = self.used.get(s.spell)
        if thing and not thing["casts"]:
            return self._thing(s, thing)
        R, row, a = self.R, self.book[thing["casts"] if thing else s.spell], self.member(s)
        if thing:
            a.command = R.ITEMS
        targets, heals = max(1, min(s.targets, 6)), row["way"] == 1
        if heals:
            r = R.tried(lambda draws: R.mend(a, a, row, draws, targets), tries)
        else:
            t = self.monster(s)
            r = R.tried(lambda draws: R.cast(a, t, row, draws, self.shuts, self.unwanted, targets), tries)
        casts = f"{self.names.get(thing['casts'], '')}, power {row['power']}" if thing and thing["casts"] != s.spell else ""
        lines = [("Whom", "a member with the same numbers" if heals else self.monsters[s.monster]), ("Casts", casts) if casts else ("Power, cost", f"{row['power']}, {'one thing' if thing else str(row['cost']) + ' MP'}"),
                 ("Element", ", ".join(self.reader.elements(row["element"])) or "none"), ("Waits", f"{(thing or self.abilities.get(s.spell, {})).get('wait', 0)} on the second gauge")]
        bits = row["condition"] | row["condition_high"] << 32
        if row["power"] and not (heals and bits >> R.KO & 1):
            head = _span(r, "HP given" if r["heals"] else "damage")
        elif heals:
            head = "raises the fallen" if bits >> R.KO & 1 else "takes conditions away"
        else:
            head = f"takes in {_percent(max(r['laid'].values(), default=0))} of the tries"
        lines += [("Takes away" if heals else "Conditions", ", ".join(self._conditions(bits)))] if bits else []
        lasts = [] if heals else [(k, self.deeds.lies_for(k, self.lasting, s.spell)) for k in range(39) if bits >> k & 1]
        lines += [(f"{self.condition(k)} lies for", f"{n} beats of the clock") for k, n in lasts if n > 0]
        return head, lines + ([] if heals else self._laid(r))

    def _thing(self, s: Setup, thing) -> Tuple[str, List[Tuple[str, str]]]:
        """A thing that casts no spell of its own: what heals goes to a member with the same numbers, a fang or a Bomb Core at the monster."""
        R, a = self.R, self.member(s)
        harms, gives = s.spell in (*R.FANGS, R.BOMB_CORE), self.given.get(thing["gives"], (0, 0))
        r = R.used(a, self.monster(s) if harms else a, thing, gives, lore=s.ability == ITEM_LORE)
        lines = [("Whom", self.monsters[s.monster] if harms else "a member with the same numbers"), ("Waits", f"{thing['wait']} on the second gauge")]
        if harms:
            hp = R.hp_of(a)[0]
            lines.insert(1, ("Comes from", f"the {hp:,} HP he has" + (", which it takes from him" if r["spent"] else ": half of them, times the element")))
            return f"{r['number']:,} {'HP given' if r['heals'] else 'damage'}", lines
        said = [f"{r['number']:,} {'MP' if r['mp'] else 'HP'} given"] if r["number"] else []
        said += [f"{r['more_mp']:,} MP"] if r["more_mp"] else []
        if thing["cures"]:
            lines.append(("Takes away", ", ".join(self._conditions(thing["cures"]))))
        if thing["cures"] >> R.KO & 1:
            said = ["raises the fallen with a tenth of their HP"]
        if said and not r["mp"]:
            lines.append(("At the undead", "it harms them as much" if r["number"] else "it fells them"))
        return " and ".join(said) or ("takes conditions away" if thing["cures"] else "only shows something"), lines

    def commands(self, s: Setup) -> List[Tuple[str, str]]:
        """The commands that are neither a blow nor a spell, for this member."""
        D, m, pairs = self.deeds, self.member(s), []
        most = self.R.hp_of(m)[1]
        rows = [r for r in self.reader.table("battle_twincast") if s.who in (r["member_1"], r["member_2"])]
        usual = max({r["spell_2"] for r in rows}, key=[r["spell_2"] for r in rows].count)
        for r in rows:
            if r["spell_2"] != usual:
                other = self.members[r["member_2"] if r["member_1"] == s.who else r["member_1"]]
                pairs.append((f"    with {other}", f"{self.names[r['spell_2']]} for {r['cost_2']} MP each"))
        first, minds = rows[0], {}
        for r in self.reader.table("battle_recall"):
            minds.setdefault(r["chance"], []).append(self.names[r["spell"]] if r["spell"] else "nothing")
        return [("Pray", f"90 in 100: {most * 10 // 100:,} to {most * 15 // 100:,} HP, 5 to 10 in 100 of the MP"), ("Darkness", f"each blow costs him {D.darkness_costs(m):,} HP"),
                ("Twincast", "nothing, unless the two have the same share of their HP or MP left"), ("  the same in one", f"{self.names[first['spell_1']]} for {first['cost_1']} MP each; within a fifth is the same"),
                ("  the same in both", f"{self.names[usual]} for {first['cost_2']} MP each" + (", but" if pairs else "")), *pairs, *((f"Recall, {n} in 100" + (" each" if len(m) > 1 else ""), ", ".join(m)) for n, m in minds.items())]

    def time(self, s: Setup) -> List[Tuple[str, str]]:
        """What the chosen conditions do as the clock goes."""
        D, out = self.deeds, []
        for whose, k, w in (("him", s.member_condition, self.member(s)), ("the monster", s.monster_condition, self.monster(s))):
            if k < 0:
                continue
            lasts = D.SONG if k in D.LASTS_AS_THE_SONG else D.lies_for(k, self.lasting)
            said = {D.POISON: f"{D.poison_takes(w):,} HP every {D.POISON_TURN} beats", D.SAP: "half an HP in a beat", D.DOOM: f"counts from {D.DOOM_FROM}, one for 15 beats",
                    D.TURNING: f"stone after {D.STONE_AFTER} beats", D.ANTHEM: f"{D.anthem_gives(w):,} HP every {D.ANTHEM_TURN} beats"}.get(k)
            out.append((f"{self.condition(k)} on {whose}", ("until something takes it away" if lasts < 0 else f"{lasts} beats of the clock") + (f"; {said}" if said else "")))
        return out

    def turn(self, s: Setup) -> List[Tuple[str, str]]:
        """How fast the gauges fill."""
        R, m, t, row = self.R, self.member(s), self.monster(s), self.rows[s.monster]
        beats = lambda step: f"{R.FULL / max(step, 1):.0f} beats of the clock from empty"
        mine = R.gauge_step(m, BEAT)
        slow, fast = (R.monster_step(t, row[f"gauge_{x}"], BEAT) for x in ("least", "most"))
        return [("The member's gauge", beats(mine)), ("The monster's gauge", beats(fast) + ("" if slow == fast else f", at its slowest {R.FULL / max(slow, 1):.0f}")),
                ("At the start", "both are filled to 45 to 65 in 100; after a first strike or in an ambush one side is full and the other empty")]

    def chances(self, s: Setup) -> List[Tuple[str, str]]:
        """Steal, Throw, running away."""
        R, m, row = self.R, self.member(s), self.rows[s.monster]
        speed = R.five_of(m)[2]
        thing, chance = row["steal"], min(row["steal_chance"], 100)
        steal = f"{self.names.get(thing, thing)}: {_percent(speed * chance / 100)}" if thing >= 0 else "this monster has nothing"
        lines = [("Steal", steal)]
        held = self.things.get(s.right)
        if held is not None:
            r = R.tried(lambda draws: {"number": R.thrown(held, s.level, draws)}, TRIES)
            lines.append((f"Throw {self.names.get(s.right, '')}", _span(r, "damage")))
        ahead = s.level < row["level"]
        return lines + [("Running away", f"{89 if ahead else 49} in 100 each 45 beats, for a party of this level")]

    def rewards(self, s: Setup) -> List[Tuple[str, str]]:
        """What the monster leaves, alone in its battle."""
        row = self.rows[s.monster]
        lines = [("Experience, gil", f"{row['experience']:,} and {row['gil']:,}; the experience is shared by the members who still stand")]
        for title, twice in (("Leaves", 0), ("  with Treasure Hunter", 1)):
            left, said = 4096, []
            for k in (4, 3, 2, 1):
                n = min(row[f"drop_{k}_chance"] << twice, left)
                left -= n
                thing = row[f"drop_{k}"]
                if n and thing >= 0:
                    said.append(f"{self.names.get(thing, thing)} {_percent(100 * n / 4096)}")
            lines.append((title, ", ".join(reversed(said)) or "nothing"))
        return lines + [("  in one battle", "one thing at most: one of the fallen is drawn, then its things are asked")]

    def mind(self, monster) -> List[Tuple[str, str]]:
        """What the monster does, for the table of the page."""
        lines = self.minds.tell(monster) if monster in self.minds.minds else ["nothing: it has no row of its own"]
        out = [("Plan", lines[0])]
        for line in lines[1:]:
            when, _, does = line.partition(": ")
            out.append((when[0].upper() + when[1:], does))
        return out


__all__ = ["ABILITIES", "NONE", "SLOTS", "TRIES", "Rules", "Setup"]
