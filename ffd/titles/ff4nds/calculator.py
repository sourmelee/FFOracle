"""Battle Calculator of Final Fantasy IV for Nintendo DS: a member's numbers, a blow, a spell, the gauges, Steal, what a monster leaves and what it does, from the
rules that were run beside the cartridge's own routines (``battle.py``). The page is that of Final Fantasy III for Nintendo DS with fields of its own."""
from __future__ import annotations

from ..ff3nds.calculator import CalculatorTab as _Calculator
from .battle import NONE, TRIES, Setup
from .data import KEY, game_of

MISSING = "Load the cartridge of Final Fantasy IV for Nintendo DS (.nds, USA) in Project > Sources."
HINT = ("The numbers of a blow, a spell, the gauges, Steal and the spoils come from rules that agreed with the cartridge's own routines on a bench (FFSentinel, docs/games/ff4-nds-rules.md). "
        f"A rule with chance in it is tried {TRIES:,} times with draws from a fixed seed, so the same choices always show the same numbers. The lists of gear offer what the member may use; any spell can be "
        "tried, and every thing that can be used in battle. Not asked: what the commands a member has set add to the levels above 70, and Defend or Cover on the other side. Most HP is the mean of what the levels give by chance.")
#: (key, label, what the box offers or None for a number, start)
MEMBER = (("who", "Member", "who", "1 Cecil, paladin"), ("level", "Level", None, "30"), ("right", "Right hand", "right", NONE), ("left", "Left hand", "left", NONE), ("head", "Head", "head", NONE),
          ("body", "Body", "body", NONE), ("arms", "Arms", "arms", NONE), ("ability", "Ability set", "ability", NONE), ("member_condition", "Lies on him", "member_condition", NONE),
          ("focus", "Times of Focus (0 to 3)", None, "0"), ("back", "Back row", bool, False), ("critical_hp", "A quarter of the HP left", bool, False))
TARGET = (("monster", "Monster", "monster", "0 Goblin"), ("monster_condition", "Lies on it", "monster_condition", NONE), ("spell", "Spell or thing", "spell", NONE), ("targets", "Targets of the spell", None, "1"))


class CalculatorTab(_Calculator):
    MISSING, HINT, MEMBER, TARGET, NUMBERS, LEADER = MISSING, HINT, MEMBER, TARGET, ("level", "focus", "targets"), "who"

    def _game(self):
        return game_of(self.data, KEY)

    def _worn(self, place, slot) -> list:
        return self.rules.choices(slot, self.rules.number(self.vars["who"].get()))

    def setup(self) -> Setup:
        given = self._given()
        for key in ("member_condition", "monster_condition"):
            given[key] = self.rules.number(self.vars[key].get(), none=-1)
        if not 1 <= given["level"] <= 99:
            raise ValueError("The level is 1 to 99.")
        if not 0 <= given["focus"] <= 3:
            raise ValueError("Focus is counted from 0 to 3.")
        if not 0 <= given["who"] < len(self.rules.members) or given["monster"] not in self.rules.monsters:
            raise ValueError("Choose a member and a monster.")
        return Setup(**given)

    def _groups(self, s):
        return [("The member", self.rules.sheet(s)), ("The gauges", self.rules.turn(s) + self.rules.time(s)), ("Commands", self.rules.commands(s)), ("What the monster does", self.rules.mind(s.monster)), ("Chances", self.rules.chances(s)),
                ("What it leaves", self.rules.rewards(s))]


__all__ = ["CalculatorTab"]
