"""The rules of battle of Final Fantasy III for Nintendo DS, for the Battle Calculator.

Every rule here is FFSentinel's ``ff3_nds_rules``, which was run beside the cartridge's own routines on a bench until both left the
same bytes (its ``docs/games/ff3-nds-rules.md``). A rule with draws of chance is tried many times with draws from a seed, and the
least, the mean and the most are shown. No Tk.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import List, Optional, Tuple

from ..ffsentinel import tool
from .tables import JOBS, STATES

NONE = "(none)"
TRIES = 1000
CLASSES = ("damage", "mending", "states", "neither")
ARMOUR_SLOTS = {"left": 0, "head": 1, "body": 2, "arms": 3}        # the kind of a row of armour that goes there


@dataclass
class Setup:
    """What the page asks for. Things by number, 0 for none."""
    job: int = 2
    level: int = 20
    job_level: int = 20
    right: int = 0
    left: int = 0
    head: int = 0
    body: int = 0
    arms: int = 0
    back: bool = False
    monster: int = 1
    spell: int = 0
    targets: int = 1
    failures: int = 0                       # tries to run that failed before, in this battle


def _span(low, mean, high, what="") -> str:
    tail = f" {what}" if what else ""
    return f"{low:,}{tail}" if low == high else f"{low:,} to {high:,}{tail} (mean {mean:,.0f})"


def _percent(share) -> str:
    return f"{100 * share:.0f} %" if share in (0, 1) or 0.005 <= share <= 0.995 else f"{100 * share:.1f} %"


def _of_101(n) -> str:
    return "always" if n >= 101 else "never" if n <= 0 else f"{n} in 101 ({100 * n / 101:.0f} %)"


class Rules:
    """The lists the page chooses from, and the reckoning."""

    def __init__(self, game):
        self.R = tool("ff3_nds_rules")
        self.game, self.reader = game, game.reader
        self.T = self.R.Tables(self.reader)
        texts = self.reader.texts()
        name = lambda row: texts.get(row["name_message"], "")
        self.weapons = {r["number"]: name(r) for r in self.reader.table("weapons") if r["number"] != 1000}
        armour = self.reader.table("armour")
        self.armour = {slot: {r["number"]: name(r) for r in armour if r["kind"] == kind} for slot, kind in ARMOUR_SLOTS.items()}
        self.monsters = {r["number"]: name(r) for r in self.reader.table("monster_parameter")}
        self.spells = {r["number"]: name(r) for r in self.reader.table("magic")}

    # ------------------------------------------------------------- lists
    @staticmethod
    def label(number, name) -> str:
        return f"{number} {name}".strip()

    def choices(self, what) -> List[str]:
        """What a box of the page offers: 'job', 'right', 'left', 'head', 'body', 'arms', 'monster' or 'spell'."""
        if what == "job":
            return [self.label(i, name) for i, name in enumerate(JOBS)]
        if what == "monster":
            return [self.label(n, name) for n, name in sorted(self.monsters.items())]
        if what == "spell":
            return [NONE] + [self.label(n, name) for n, name in sorted(self.spells.items())]
        pool = dict(self.weapons) if what in ("right", "left") else {}
        if what != "right":
            pool.update(self.armour[what])
        return [NONE] + [self.label(n, name) for n, name in sorted(pool.items())]

    @staticmethod
    def number(text) -> int:
        """The number a choice stands for."""
        head = str(text).split(" ")[0]
        return int(head) if head.lstrip("-").isdigit() else 0

    def special_name(self, number) -> str:
        """The name of an attack that only monsters have."""
        row = self.game.tables.row("monster_special_attack", number)
        return (row.name if row else "") or f"attack {number}"

    # ----------------------------------------------------------- reckoning
    def member(self, s: Setup):
        return self.R.make_member(self.T, s.job, s.level, s.right, s.left, s.head, s.body, s.arms, job_level=s.job_level, back=s.back,
                                  skill=(s.job_level, s.job_level))

    def monster(self, number):
        return self.R.Battler(self.T, 1, self.T.monsters[number])

    def sheet(self, s: Setup) -> List[Tuple[str, str]]:
        """A member's numbers as the game works them out from job, level and what is worn."""
        m = self.member(s)
        strength, vitality, agility, intellect, mind = m.values()
        defence = m.defence()
        lines = [("Strength, vitality, agility", f"{strength}, {vitality}, {agility}"), ("Intellect, mind", f"{intellect}, {mind}")]
        for hand, side in enumerate(("Right hand", "Left hand")):
            attack, hit, chance, _u, _strong, elements, state, _v = m.hand(hand)
            extra = "".join(f"; lays {', '.join(self._bits(state, STATES))} in {chance} of 101" for _ in (1,) if state > 0)
            lines.append((side, f"attack {attack}, hit {hit}{extra}"))
        lines += [("Defence, evade", f"{defence[0]}, {defence[1]}"), ("Magic defence", str(m.magic_defence())),
                  ("Withstands", ", ".join(self._bits(defence[5], STATES)) or "no state"),
                  ("Weight of what is worn", str(m.weight())),
                  ("Uses of magic, levels 1 to 8", " ".join(str(m.m[0x21 + 2 * k]) for k in range(8)) if any(m.m[0x21:0x31:2]) else "none")]
        return lines

    @staticmethod
    def _bits(value, names) -> List[str]:
        return [names[i] if i < len(names) else f"bit {i}" for i in range(max(value, 0).bit_length()) if value >> i & 1]

    def blow(self, s: Setup, tries: int = TRIES) -> Tuple[str, str, List[Tuple[str, str]]]:
        """(headline, line below, lines of the table) of a blow of the member on the monster."""
        a, t = self.member(s), self.monster(s.monster)
        r = self.R.try_blows(a, t, tries)
        low, mean, high = r["damage"]
        hp = t.get_hp()[1]
        head = "always misses" if r["missed"] >= 1 else _span(low, mean, high, "damage")
        below = f"the monster has {hp:,} HP: {'never' if high < hp else 'always' if low >= hp else 'sometimes'} felled by one blow"
        lines = [("How it strikes", {"bare": "bare hands", "weapon": "with weapons", "bow": "bow and arrows", "harp": "a harp"}[r["way"]]),
                 ("Hits that land", _span(*r["hits"])), ("Misses altogether", _percent(r["missed"])), ("Critical hit", _percent(r["critical"])),
                 ("Lays its state", _percent(r["states"]))]
        return head, below, lines

    def spell(self, s: Setup, tries: int = TRIES) -> Optional[Tuple[str, List[Tuple[str, str]]]]:
        """(headline, lines) of the chosen spell cast by the member on the monster, or ``None`` without a spell."""
        if not s.spell:
            return None
        a, t = self.member(s), self.monster(s.monster)
        row = self.T.things[3][s.spell]
        r = self.R.try_spell(a, t, s.spell, max(1, min(s.targets, 12)), tries)
        low, mean, high = r["number"]
        kind = CLASSES[r["class"]]
        if kind in ("damage", "mending") and (high or low):
            head = _span(low, mean, high, "mended" if r["mends"] else "damage")
        elif r["missed"] >= 1:
            head = "never takes"
        else:
            head = f"takes in {_percent(1 - r['missed'])} of the tries"
        chance = self.R.state_chance(a, t, s.spell)
        elements, states = struct.unpack_from("<Hh", row, 0x2E)
        lines = [("Class of the spell", kind), ("Level of magic", str(row[0x28] + 1)), ("Power", str(struct.unpack_from("<h", row, 0x2A)[0])),
                 ("Misses or fails", _percent(r["missed"]))]
        if chance is not None:
            lines.append(("Chance of its state", _of_101(chance)))
        if states > 0:
            lines.append(("States", ", ".join(self._bits(states, STATES))))
        if elements & 1 and t.weak() & 1:
            lines.append(("On this monster", "it is undead: what mends hurts it"))
        return head, lines

    def turn(self, s: Setup) -> List[Tuple[str, str]]:
        """Who acts first, and what a turn takes from the monster whatever anybody does."""
        a, t = self.member(s), self.monster(s.monster)
        hp = t.get_hp()[1]
        theirs = self.R.order_number(t)

        def first(mine) -> str:
            ahead = sum(1 for x in range(mine, 2 * mine + 1) for y in range(theirs, 2 * theirs + 1) if x >= y)
            return f"member {mine} to {2 * mine}, monster {theirs} to {2 * theirs}: the member is first in {_percent(ahead / ((mine + 1) * (theirs + 1)))}"
        lines = [("Order of acting", first(self.R.order_number(a)))]
        if s.spell:
            a.attack = s.spell
            lines.append(("  with the spell", first(self.R.order_number(a))))
        lines += [("  with a stance or a song", "Guard, Defend, Retaliate, Sing and Provoke always come first"),
                  ("Actions of the monster in a turn", str(struct.unpack_from("<h", t.row, 0x18)[0])),
                  ("Poison takes from the monster", f"{max(hp // 30, 1):,} at each turn's end (a thirtieth of its most HP)"),
                  ("The airship's guns take from it", f"{max(hp * 2 // 3, 1):,} at each turn's start (two thirds of its most HP; while aboard vehicle 7)")]
        return lines

    def rewards(self, s: Setup) -> List[Tuple[str, str]]:
        """What the monster leaves when it falls, and what an action is worth to the job and to a hand."""
        exp, gil, any_thing, things = self.R.drop_chances(self.T, s.monster)
        names = self.reader.names()
        lines = [("Experience, gil", f"{exp:,} and {gil:,}; the experience is shared by the members who stand ({max(exp // 4, 1):,} each of four)"),
                 ("Leaves a thing", _of_101(any_thing) if things else "never")]
        for thing, n in sorted(things.items(), key=lambda kv: -kv[1]):
            lines.append(("  and then", f"{names.get(thing, thing)}: {_of_101(n)}"))
        if things:
            lines.append(("  in one battle", "one kind of thing only: the first that falls decides, others are lost"))
        points, actions = self.R.points_per_action(self.T, s.job, s.job_level)
        as_freelancer = s.job not in (0, 10) and s.job_level < 14
        lines += [("One action adds to the job", f"{points} points; {actions} actions make a job level (99 points, one level a battle at most)"
                   + ("; below job level 14 every job but the Scholar counts as the Freelancer" if as_freelancer else "")),
                  ("One attack adds to a hand", "3 points for each hand that strikes; 33 make a level of its skill")]
        return lines

    def chances(self, s: Setup) -> List[Tuple[str, str]]:
        """The rules that are one draw against a number."""
        a, t = self.member(s), self.monster(s.monster)
        c = self.R.chances(a, t, s.failures)
        steal = c["Steal"]
        names = self.reader.names()
        lines = [("Provoke takes", _of_101(c["Provoke"])), ("A thrown weapon hits", _of_101(c["Throw hits"])),
                 ("Run Away", _of_101(c["Run Away"]) + ("" if c["Run Away"] >= 101 else f" after {s.failures} failed tries; each failure adds 30"))]
        lost, won, after = c["Flee"]
        lines += [("Flee (a Thief): the test", f"lost outright {_percent(lost)}, won outright {_percent(won)}, else by levels"),
                  ("  after a lost test", _of_101(after) + f" ({s.failures} failed tries; each adds 60)")]
        if steal is None:
            lines.append(("Steal", "this monster has nothing"))
        else:
            for item, chance in steal:
                lines.append(("Steal" if item == steal[0][0] and chance == steal[0][1] else "  else", f"{names.get(item, item)}: draw of 0 to 100 below {chance}"))
        return lines
