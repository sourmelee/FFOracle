"""Battle Calculator of the Pixel Remasters: a character, what is worn, a monster and a spell by name, for ``calculator.py``. No Tk.

The numbers come from the tables of the Steam game that is loaded, the rules from FFSentinel (``pr_calc.py`` puts them together; evidence: its ``docs/games/pr-rules.md``, "From names to numbers")."""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from typing import Dict, List, Optional, Tuple

from ..ffsentinel import tool

NONE, TRIES = "-", 1000
#: the fields for gear -> place in the game's own count
PLACES = {"right": 1, "left": 2, "body": 3, "head": 4, "hands": 5, "relic": 6}
#: what a number field leaves to the game when it is empty
OWN = ("strength", "vitality", "agility", "intelligence", "spirit", "magic", "luck")
SHOWN = (*OWN, "attack", "blows", "accuracy", "critical", "defense", "dodges", "evasion", "magic defense", "guards", "magic evasion", "hindered")
WORDS = {"guards": "magic dodges", "hindered": "spells hindered by", "magic": "magic power"}


@dataclass
class Setup:
    who: int
    monster: int
    job: int = 0
    level: int = 0
    job_level: int = 1
    skill: int = 1
    right: int = 0
    left: int = 0
    body: int = 0
    head: int = 0
    hands: int = 0
    relic: int = 0
    back: bool = False
    monster_back: bool = False
    spell: int = 0
    targets: int = 1
    strength: int = 0
    vitality: int = 0
    agility: int = 0
    intelligence: int = 0
    spirit: int = 0
    magic: int = 0
    luck: int = 0


def _span(least, mean, most, what="") -> str:
    return (f"{least:,}" if least == most else f"{least:,} to {most:,}, {mean:,.1f} in the mean") + (f" {what}" if what else "")


def _percent(share) -> str:
    return "never" if share == 0 else "always" if share == 1 else f"{100 * share:.1f} %"


class Rules:
    """The calculator of one game. Things to choose stand as ``number name``; a hand holds a weapon, or a piece of armor whose number is written with an ``a`` before it."""

    def __init__(self, game):
        self.game, self.C = game, tool("pr_calc")
        self.calc = self.C.Calc(game.files)
        self.n = game.number

    # ------------------------------------------------------------ to choose
    @cached_property
    def _named(self) -> Dict[str, Dict[int, str]]:
        c = self.calc
        return {"who": c.people, "job": c.jobs, "monster": c.named("monster"), "weapon": c.named("weapon"), "armor": c.named("armor"), "spell": {i: name for i, (name, _f) in c.spells().items()}}

    def job_of(self, who: int, job: int = 0) -> int:
        """The job somebody has; in I, III and V it is chosen."""
        return job if job and self.n in (1, 3, 5) else self.calc.g.rows("character_status")[who]["job_id"]

    def person(self, job: int) -> int:
        """Who has a job where only that is chosen: in I the class before its promotion, in III the one start all four share."""
        rows = self.calc.g.rows("character_status")
        first = next(iter(self.calc.people))
        return next((i for i in self.calc.people if rows[i]["job_id"] == (job - 1) % 6 + 1), first) if self.n == 1 else first

    def choices(self, what: str, job: int = 0) -> List[str]:
        """What a list offers; gear only what the job may wear."""
        if what in PLACES:
            place, c = PLACES[what], self.calc
            fits = lambda table: [i for i in self._named[table] if place in c.places(table, i) and (not job or c.may(table, i, job))]
            hands = [f"{i} {self._named['weapon'][i]}" for i in fits("weapon")] if place < 3 else []
            return [NONE, *hands, *(f"a{i} {self._named['armor'][i]}" for i in fits("armor"))]
        return ([NONE] if what == "spell" else []) + [f"{i} {name}" for i, name in self._named[what].items()]

    @staticmethod
    def number(label: str) -> int:
        """The number of a choice; a piece of armor in a hand counts below zero."""
        first = str(label).split(" ")[0]
        if first in ("", NONE):
            return 0
        return -int(first[1:]) if first.startswith("a") else int(first)

    def clash(self, right: int, left: int) -> str:
        """Why two hands cannot hold these things together, by the flags and kinds of the table ``weapon``; empty when they can."""
        rows, held = self.calc.g.rows("weapon"), [v for v in (right, left) if v]
        kinds = [rows[v]["category_type"] if v > 0 else None for v in held]
        if len(held) < 2:
            return ""
        if sorted(k or 0 for k in kinds) == [self.C.BOW, self.C.ARROW]:
            return ""
        if self.C.ARROW in kinds or self.C.BOW in kinds:
            return "A bow goes with arrows, and with nothing else."
        return "A weapon for both hands leaves the other one empty." if any(v > 0 and rows[v]["two_handed_flag"] for v in held) else ""

    # ------------------------------------------------------------ reckoned
    def member(self, s: Setup) -> dict:
        hold = lambda v: None if not v else ("weapon", v) if v > 0 else ("armor", -v)
        m = self.calc.member(s.who, s.level or None, self.job_of(s.who, s.job), right=hold(s.right), left=hold(s.left), wear=[abs(v) for v in (s.body, s.head, s.hands, s.relic) if v], rear=s.back, skill=s.skill, **{"job level": s.job_level})
        return {**m, **{k: getattr(s, k) for k in OWN if getattr(s, k)}}

    def foe(self, s: Setup) -> dict:
        return self.calc.foe(s.monster, s.monster_back)

    def lines(self, told) -> List[Tuple[str, str]]:
        out = [("Strikes", _percent(told.hit)), ("Critical", _percent(told.critical))]
        if self.n in (2, 3, 4):
            out.append(("Blows that land", f"{told.blows:.2f} in the mean"))
        return out + [("Lays " + self.condition(k), _percent(v)) for k, v in told.laid.items()]

    def condition(self, kind) -> str:
        """The name of a kind of condition."""
        rows = self.calc.g.rows("condition")
        found = next((i for i, r in rows.items() if r["condition_type"] == kind and self.calc.title("condition", i)), None)
        return self.calc.title("condition", found) if found is not None else f"condition {kind}"

    def blow(self, s: Setup, tries: int = TRIES) -> Tuple[str, str, List[Tuple[str, str]]]:
        """(headline, line below, lines of the table) of an ordinary attack."""
        foe = self.foe(s)
        told = self.C.tried(self.calc.blow(self.member(s), foe), tries)
        if told.most <= 0 <= told.least:
            head = "no damage"
        elif told.mean < 0:
            head = f"heals it by {_span(-told.most, -told.mean, -told.least)}"
        else:
            head = _span(told.least, told.mean, told.most, "damage")
        felled = "never" if told.most < foe["hp"] else "always" if told.least >= foe["hp"] else "sometimes"
        return head, f"the monster has {foe['hp']:,} HP: {felled} felled by one attack", self.lines(told)

    def struck(self, s: Setup, tries: int = TRIES) -> List[Tuple[str, str]]:
        """The monster's ordinary attack on the character."""
        told = self.C.tried(self.calc.struck(self.foe(s), self.member(s)), tries)
        return [("Damage", _span(told.least, told.mean, told.most)), *self.lines(told)]

    def spell(self, s: Setup, tries: int = TRIES) -> Optional[Tuple[str, List[Tuple[str, str]]]]:
        """(headline, lines) of the chosen spell, by the character and by the monster; ``None`` without one."""
        if not s.spell:
            return None
        m, foe, out = self.member(s), self.foe(s), []
        kind = self.calc.spells()[s.spell][1]
        heals = kind == self.C.HEALING
        for who, act in (("cast by the character", self.calc.cast(m, s.spell, foe, s.targets)), ("cast by the monster", self.calc.suffered(foe, s.spell, m, s.targets))):
            told = self.C.tried(act, tries)
            if kind in (self.C.DAMAGE, self.C.HEALING):
                out.append((f"{'Heals, ' if heals else 'Damage, '}{who}", _span(abs(told.least), abs(told.mean), abs(told.most))))
            out.append((f"Takes hold, {who}", _percent(told.hit)))
            out += [(f"Lays {self.condition(k)}, {who}", _percent(v)) for k, v in told.laid.items()]
        return "heals the one who casts it" if heals else "on the monster, and on the character", out

    # ------------------------------------------------------------ to read
    def sheet(self, s: Setup) -> List[Tuple[str, str]]:
        """The character's numbers in battle, with what is worn."""
        m = self.member(s)
        sheet = self.calc.sheet(m)
        return [("Job", self.calc.jobs.get(m["job"], "")), ("Level", str(m["level"]))] + [(WORDS.get(k, k).capitalize(), str(sheet[k])) for k in SHOWN if k in sheet and (k not in OWN or k in self.C.HAS[self.n])]

    def beast(self, s: Setup) -> List[Tuple[str, str]]:
        """The monster's numbers and what it leaves."""
        foe, row, g = self.foe(s), self.calc.g.rows("monster")[s.monster], self.calc.g
        thing = lambda i: self.calc.title("content", i) or f"content {i}"
        old = self.game.older.row("monster", s.monster) if self.game.older else None
        drops = [thing(row[f"drop_content_id{k}"]) + (f" x {v}" if (v := row.get(f"drop_content_id{k}_value") or 1) > 1 else "") for k in range(1, 9) if row.get(f"drop_content_id{k}")]
        steals = [thing(row[f"steal_content_id{k}"]) for k in range(1, 5) if row.get(f"steal_content_id{k}")]
        shown = [("Level", foe["level"]), ("HP", f"{foe['hp']:,}")] + [(WORDS.get(k, k).capitalize(), foe[k]) for k in SHOWN if foe.get(k)]
        rest = [("Experience", f"{row['exp']:,}"), ("Gil", f"{row['gill']:,}")]
        if drops:
            rest.append((f"Leaves ({row['drop_rate']} in 100)" if row.get("drop_rate") else "Leaves", ", ".join(dict.fromkeys(drops))))
        if steals:
            rest.append(("To steal", ", ".join(dict.fromkeys(steals))))
        if old is not None:
            rest.append((f"On the {self.game.older.machine}", f"monster {old}"))
        return [(a, str(b)) for a, b in shown + rest]
