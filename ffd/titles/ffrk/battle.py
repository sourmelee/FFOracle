"""What the calculator page reckons, without a window. Every rule is FFSentinel's ``ffrk_rules``, which gave the same answers as the game's own program in
138,000 of 138,000 cases."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from ..ffsentinel import tool

R = tool("ffrk_rules")
KINDS = {"physical": "Physical", "black": "Black magic", "white": "White magic", "summon": "Summon", "ninja": "Ninjutsu"}
#: kind -> the stats of attacker and target that count
STATS = {"physical": ("ATK", "DEF"), "black": ("MAG", "RES"), "white": ("MND", "RES"), "summon": ("MAG", "RES"), "ninja": ("MAG", "RES")}
ROWS = {"front to front": (1, 1), "front to back": (1, 2), "back to front": (2, 1), "back to back": (2, 2)}
HASTE = {"none": 100, "haste": 200, "slow": 50}


def _most(n):
    return n


def _least(_n):
    return 0


@dataclass
class Attack:
    kind: str = "physical"
    stat: float = 600                      # of the attacker, before boosts
    guard: float = 5000                    # of the target, before breaks
    factor: float = 200                    # percent
    foe: bool = True                       # the target is an enemy
    boosts: Tuple[float, ...] = ()         # percent on the attacker's stat
    breaks: Tuple[float, ...] = ()         # percent on the target's stat, breaks below 0
    element: float = 100                   # percent that the target takes of the element; below 0 it absorbs
    equip: float = 0                       # percent that equipment adds to the element
    attach: float = 0                      # percent of an attached element
    chain: int = 0                         # hits of the chain; 0: none
    chain_field: float = 0                 # percent that the chain's field adds
    critical: float = 150                  # percent of a critical hit
    targets: int = 1
    rows: str = "front to front"
    ranged: bool = False
    defending: bool = False
    levels: int = 0                        # raised limits of damage, 0 to 9
    speed: float = 160
    haste: str = "none"
    points: float = 0                      # Soul Break points the ability gives
    weakness: bool = False                 # it found a weakness
    acc: float = 100
    eva: float = 0


@dataclass
class Result:
    stat: float
    guard: float
    normal: Tuple[int, int] = (0, 0)       # least and most
    critical: Tuple[int, int] = (0, 0)
    lines: List[Tuple[str, str]] = field(default_factory=list)


_WORD = {"physical": "atk", "black": "matk", "white": "mnd", "summon": "matk", "ninja": "matk"}


def reckon(a: Attack) -> Result:
    """The damage of one hit, least and most, and what goes with it."""
    word, guarded = _WORD[a.kind], "def" if a.kind == "physical" else "mdef"
    stat = max(1, R.stat_now(word, a.stat, [(1, p) for p in a.boosts]))
    guard = max(1, R.stat_now(guarded, a.guard, [(1, p) for p in a.breaks]))
    shared = dict(foe=a.foe, targets=max(1, int(a.targets)), element=a.element / 10, equip=100 + R.element_bonus(0, a.equip), attach=100 + a.attach,
                  field=100 + (a.chain_field if a.chain else 0), defending=a.defending)
    after = R.chain(int(a.chain)) if a.chain else 1

    def one(chance, critical=False):
        if a.kind == "physical":
            value, _critical = R.physical(chance, stat, guard, a.factor, sure=True, sure_crit=critical, crit_factor=a.critical, rows=ROWS[a.rows], indirect=a.ranged, **shared)
        else:
            value = R.magic(chance, a.kind, stat, guard, a.factor, **shared)
        return R.capped(value * after, int(a.levels))
    ends = lambda critical: tuple(sorted((one(_least, critical), one(_most, critical))))
    out = Result(stat, guard, ends(False), ends(True) if a.kind == "physical" else (0, 0))
    who, whom = STATS[a.kind]
    top = R.CAP + R.CAP_STEP * min(max(int(a.levels), 0), R.CAP_LEVELS)
    out.lines = [(f"{who} in the fight", f"{stat:g}" + (f", {stat / a.stat:.2f} times {a.stat:g}" if a.boosts and a.stat else "")),
                 (f"{whom} in the fight", f"{guard:g}" + (f", {guard / a.guard:.2f} times {a.guard:g}" if a.breaks and a.guard else "")),
                 ("Bonuses of the element", f"{R.bonus_sum(shared['equip'], shared['attach'], shared['field']):.2f} times (they are added, and bent above 2.6)"),
                 ("Limit of damage", f"{top:,}")]
    if a.chain:
        out.lines.append((f"Chain at hit {int(a.chain)}", f"{after:.2f} times"))
    if a.kind == "physical":
        out.lines.append(("Chance to hit", f"{R.hit_chance(a.acc, a.eva)} %, for those that can miss"))
    bar = R.atb_time(a.speed)
    out.lines.append(("Turn comes after", f"{bar / 1000 * 100 / HASTE[a.haste]:.2f} s" + (f" ({bar / 1000:.2f} s without {a.haste})" if a.haste != "none" else "")))
    if a.points:
        out.lines.append(("Soul Break points", f"{R.gauge_attack(int(a.points), weakness=a.weakness)} of 250 for a bar"))
    if a.kind == "white":
        out.lines.append(("As healing with this factor", f"{-R.capped(R.heal(stat, a.factor), int(a.levels)):,}"))
    return out


def curve(a: Attack, by: str, values) -> Dict[float, int]:
    """Least damage for several values of one input, to see where more stops helping."""
    from dataclasses import replace
    return {v: reckon(replace(a, **{by: v})).normal[0] for v in values}


def percents(text: str) -> Tuple[float, ...]:
    """'30 50 -40' -> numbers; commas and percent signs may stand between them."""
    return tuple(float(word) for word in text.replace(",", " ").replace(";", " ").replace("%", " ").split())
