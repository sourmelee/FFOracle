"""Battle Calculator of a Pixel Remaster: an ordinary attack both ways, a spell, the numbers of both sides. The page is that of Final Fantasy III for Nintendo DS with fields of its own;
the rules are ``battle.py``'s."""
from __future__ import annotations

from ..ffsentinel import tool
from ..ff3nds.calculator import CalculatorTab as _Calculator
from . import STEAM, TITLES
from .battle import NONE, OWN, TRIES, Setup
from .data import game_of

HINT = (f"The rules gave the same answers as the Steam program's own routines (FFSentinel, docs/games/pr-rules.md; try each one in Rules of Battle). Chance is tried {TRIES:,} times with draws from a fixed seed, "
        "so the same choices always show the same numbers. The lists of gear offer what the job may wear. A field of the character's own numbers that stays empty takes the start and the mean growth of the game. "
        "Not reckoned: who leads the party, relics and abilities that change a blow, conditions, and weapons with a word of their own.")
GEAR = (("right", "Right hand", "right", NONE), ("left", "Left hand", "left", NONE), ("body", "Body", "body", NONE), ("head", "Head", "head", NONE), ("hands", "Hands", "hands", NONE))
AGAINST = (("monster", "Monster", "monster", ""), ("monster_back", "Monster in the back row", bool, False), ("spell", "Spell", "spell", NONE), ("targets", "Targets of the spell", None, "1"))


def fields(number: int, has) -> tuple:
    """The fields for one game: jobs where they are chosen, levels where there are some."""
    who = {1: (("job", "Class", "job", ""),), 3: (("job", "Job", "job", ""),), 5: (("who", "Character", "who", ""), ("job", "Job", "job", ""))}.get(number, (("who", "Character", "who", ""),))
    grown = {2: (("skill", "Level of weapon skill and spell", None, "1"),), 3: (("level", "Level", None, "20"), ("job_level", "Job level", None, "20"), ("skill", "Skill of the hands", None, "20"))}.get(number, (("level", "Level", None, "20"),))
    gear = GEAR if number < 5 else (*GEAR[:4], ("hands", "Accessory" if number == 5 else "Relic", "hands", NONE)) + ((("relic", "Second relic", "relic", NONE),) if number == 6 else ())
    return who + grown + gear + (("back", "Back row", bool, False),) + tuple((k, f"Own {k}", None, "") for k in OWN if k in has)


class CalculatorTab(_Calculator):
    NUMBER = 1
    TARGET, HINT = AGAINST, HINT
    NUMBERS = ("level", "job_level", "skill", "targets", *OWN)

    def __init__(self, parent, data):
        super().__init__(parent, data)
        self.table.column("#0", width=300)

    def _game(self):
        return game_of(self.data, STEAM[self.NUMBER])

    def on_data_change(self):
        game = self._game()
        self.rules = game.battle if game else None
        if self.rules is not None:
            for what, box in self.boxes.items():
                values = self.rules.choices(what)
                box.configure(values=values)
                key = next(k for k, _l, v, _s in (*self.MEMBER, *self.TARGET) if v == what)
                if self.vars[key].get() not in values and values:
                    self.vars[key].set(values[0])
            self._gear()
        self._reckon()

    def _job(self) -> int:
        number = self.rules.number
        return number(self.vars["job"].get()) if "job" in self.vars else self.rules.job_of(number(self.vars["who"].get()))

    def _worn(self, _place, slot) -> list:
        return self.rules.choices(slot, self._job())

    def _gear(self):
        if self.rules is None or not self.vars[self.LEADER].get():
            return
        for slot in ("right", "left", "body", "head", "hands", "relic"):
            if slot in self.boxes:
                values = self._worn(0, slot)
                self.boxes[slot].configure(values=values)
                if self.vars[slot].get() not in values:
                    self.vars[slot].set(NONE)

    def setup(self) -> Setup:
        given = self._given()
        if "level" in given and not 1 <= given["level"] <= 99:
            raise ValueError("The level is 1 to 99.")
        if not 1 <= given["targets"] <= 9 or not 1 <= given.get("skill", 1) <= 99 or not 1 <= given.get("job_level", 1) <= 99:
            raise ValueError("Targets are 1 to 9, skill and job level 1 to 99.")
        if any(not 0 <= given.get(k, 0) <= 255 for k in OWN):
            raise ValueError("The character's own numbers are 1 to 255.")
        if "who" not in given and given["job"]:
            given["who"] = self.rules.person(given["job"])
        if not given.get("who") or not given["monster"]:
            raise ValueError("Choose a character and a monster.")
        clash = self.rules.clash(given["right"], given["left"])
        if clash:
            raise ValueError(clash)
        return Setup(**given)

    def _groups(self, s):
        return [("The monster's attack", self.rules.struck(s)), ("The character", self.rules.sheet(s)), ("The monster", self.rules.beast(s))]


def make_page(number: int) -> type:
    """The page of one game."""
    has = tool("pr_calc").HAS[number]
    leader = "job" if number in (1, 3, 5) else "who"
    return type(f"Pr{number}CalculatorTab", (CalculatorTab,), {"NUMBER": number, "EDITION": STEAM[number], "MEMBER": fields(number, has), "LEADER": leader,
                                                               "MISSING": f"Load the Steam folder of {TITLES[number]} (Pixel Remaster) in Project > Sources.", "__doc__": f"Battle Calculator of {TITLES[number]} (Pixel Remaster)."})


__all__ = ["CalculatorTab", "make_page"]
