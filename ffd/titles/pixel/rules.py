"""The rules of battle of the Pixel Remasters, to read and to try. They are FFSentinel's: written out as plain functions (``pr_rules*.py``), each run beside the
routine of the Steam program it stands for, and told in words in its ``docs/games/pr-rules.md``. No game file is needed here. No Tk.

A rule takes a case, which is made up of plain numbers, lists and names, and draws chance where the program does. ``Rule.kept`` are cases whose answers the
program itself gave; any of their numbers can be changed and the rule asked again."""
from __future__ import annotations

import ast
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Tuple

from .. import ffsentinel
from ..ffsentinel import load_json, tool

TRIES = 2000
PAGE = "docs/games/pr-rules.md"
#: the groups of the list, and the section of FFSentinel's page that tells each rule: name of its function (one with a game's number first) -> heading
GROUPS = ("What an act does", "The numbers that go in", "Who acts when", "How a character grows", "The calculator between", "What a fight brings")
TOLD = {
    "ff1_attack": "FF1: one attack with a weapon", "ff1_magic": "FF1: the damage of a spell", "ff1_recovery": "FF1: healing", "ff1_condition": "FF1: a condition laid by a spell",
    "ff1_word": "FF1: the spells told by a word", "ff2_attack": "FF2: one attack with a weapon", "ff2_adds": "FF2: the conditions that a blow adds", "ff2_hand": "FF2: the attack that a hand brings",
    "ff2_magic": "FF2: the damage of a spell", "ff2_recovery": "FF2: healing", "ff2_condition": "FF2: a spell that lays a condition", "ff2_word": "FF2: the spells and weapons told by a word",
    "ff3_corrected": "FF3: what the routines share", "ff3_recovery": "FF3: healing", "ff3_magic": "FF3: the damage of a spell", "ff3_condition": "FF3: whether a spell lays its condition",
    "ff3_steal": "FF3: Steal", "ff3_throw": "FF3: Throw", "ff3_adds": "FF3: whether a monster's blow lays its condition", "ff3_word": "FF3: the abilities told by a word",
    "ff3_attack": "FF3: one attack with weapons", "ff3_weapons_add": "FF3: the conditions that weapons add", "ff4_attack": "FF4: one attack with weapons", "ff4_magic": "FF4: the damage of a spell",
    "ff4_condition": "FF4: whether a spell lays its condition", "ff4_adds": "FF4: whether a monster's blow lays its condition", "ff4_steal": "FF4: Steal", "ff4_throw": "FF4: Throw",
    "ff4_word": "FF4: the moves told by a word", "ff4_together": "FF4: the moves told by a word", "formula": "FF5: words and formulas", "action": "FF5: one action on one target",
    "beside": "FF5: what weapons, conditions, equipment and abilities make of the numbers", "effect": "FF5: what a word does besides its damage", "question": "FF5: four small questions",
    "blow": "FF6: one blow", "helper": "FF6: one blow", **dict.fromkeys(("element", "evades", "spell", "throw", "steal", "tapir"), "FF6: spells, elements, Throw, Steal, Tapir"),
    **dict.fromkeys(("word", "after", "before", "levels", "rises", "tentacle"), "FF6: the abilities with a word of their own"),
    **dict.fromkeys(("dispel_1", "dispel_2", "swap", "monsters_4", "lamp", "meets"), "FF1 to FF5: what a word does besides its answer"),
    **{f"member_{n}": "What a member brings" for n in range(1, 7)}, "rule": "What the parts add up to", "passive_5": "What the parts add up to",
    "ambush": "How a fight begins", "escape": "Running", "turn": "The order of a turn (FF1, FF2, FF3)", "practice_2": "Doing (FF2)",
    **dict.fromkeys(("gauge_start", "gauge_limit", "wait_6"), "The gauge (FF4, FF5, FF6)"), **{f"grow_{n}": "Levels (FF1, FF3 to FF6)" for n in range(1, 7)},
    **{f"between_{n}": "The calculator between" for n in range(1, 7)}, **dict.fromkeys(("fallen_brings", "shared"), "What a fight brings"), **{f"learns_{n}": "What a member learns" for n in range(3, 7)}}
#: rules with one name for two things are told apart by their title
TOLD_BY_TITLE = {"how fast the gauge fills": "The gauge (FF4, FF5, FF6)"}
GROUP_OF = {"What a member brings": 1, "What the parts add up to": 1, "How a fight begins": 2, "Running": 2, "The order of a turn (FF1, FF2, FF3)": 2, "The gauge (FF4, FF5, FF6)": 2,
            "Doing (FF2)": 3, "Levels (FF1, FF3 to FF6)": 3, "The calculator between": 4, "What a fight brings": 5, "What a member learns": 5}
KINDS = {-1: "nothing taken, or a fall", 0: "a hit", 1: "a critical blow", 2: "a miss", 4: "healing"}
#: where in an answer the amount stands, and the kind of hit; a rule that is not here answers with neither
WHERE = {**dict.fromkeys(("ff1_attack", "ff2_attack", "ff2_magic", "ff2_recovery", "ff2_word", "ff3_attack", "ff3_magic", "ff3_throw", "ff4_attack", "ff4_magic", "ff4_word", "element", "spell"), ((0,), (1,))),
         **dict.fromkeys(("ff1_magic", "ff1_recovery", "ff2_condition", "ff2_hand", "ff3_recovery", "ff3_corrected", "ff4_throw", "throw", "rule", "member_1", "member_3", "member_5", "member_6"), ((), None)),
         **dict.fromkeys(("ff1_condition", "ff3_condition", "ff4_condition", "evades"), (None, ())), "ff1_word": (None, (0,)), "ff3_word": ((0,), None), "ff3_steal": (None, (1,)), "ff4_steal": ((0,), (2,)),
         "steal": (None, (2,)), "action": ((0, 0), (0, 1)), "blow": ((0, 0), (0, 1)), "tapir": ((0, 0), (0, 1))}


@lru_cache(maxsize=1)
def sections() -> Dict[str, str]:
    """Heading -> text of every section of FFSentinel's page, what stands below it included."""
    text = (Path(ffsentinel.__file__).parent / PAGE).read_text(encoding="utf-8")
    found = [(m.start(), len(m[1]), m[2].strip(), m.end()) for m in re.finditer(r"^(#{2,3}) (.+)$", text, re.M)]
    out = {}
    for i, (_at, depth, head, end) in enumerate(found):
        stop = next((at for at, deep, _h, _e in found[i + 1:] if deep <= depth), len(text))
        out[head] = text[end:stop].strip()
    return out


def plain(text: str) -> str:
    """Markdown as text for a window: no link targets, no stars and ticks; lines that the page only wrapped are joined."""
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text).replace("**", "").replace("`", "")
    out: List[str] = []
    for line in text.split("\n"):
        fresh = not line.strip() or not out or not out[-1] or re.match(r"\s*(\d+\.|- |\||#)", line)
        if fresh:
            out.append(line.rstrip())
        else:
            out[-1] += " " + line.strip()
    return "\n".join(re.sub(r"^#+ ", "", line) for line in out)


class Rule:
    def __init__(self, number: int, title: str, routine, function, model, kept: dict):
        self.number, self.title, self.function, self.model = number, title, function, model
        self.routines = [routine] if isinstance(routine, str) else list(routine)
        self.heading = TOLD_BY_TITLE.get(title) or TOLD[function.__name__]
        self.group = GROUPS[GROUP_OF.get(self.heading, 0)]
        self.limits: dict = kept["numbers"]
        self.kept: List[tuple] = kept["cases"]

    # ------------------------------------------------------------ reading
    @property
    def words(self) -> str:
        return plain(sections()[self.heading])

    @property
    def about(self) -> str:
        """What goes in and comes out, as the function says it."""
        lines = [line.strip() for line in (self.function.__doc__ or "").strip().split("\n")]
        return "\n".join(lines)

    @property
    def inputs(self) -> Tuple[str, ...]:
        """Names for the parts of a case; the last part, limits set otherwise, is left out by ``rows``."""
        code = self.function.__code__
        names = [n for n in code.co_varnames[:code.co_argcount] if n not in ("K", "n", "draw", "name")]
        parts = len(self.case(0)) - 1
        return tuple(names) if len(names) == parts else tuple(["what is asked", *names]) if len(names) == parts - 1 else tuple(f"part {i + 1}" for i in range(parts))

    # ------------------------------------------------------------- trying
    def case(self, i: int):
        return ast.literal_eval(self.kept[i % len(self.kept)][0])

    def answer(self, case, seed: int = 0):
        """(answer, numbers drawn as (from, up to but not, what fell))."""
        chance = tool("pr_rules").Chance(seed)
        answer = self.model(_Limits(self.limits), case, chance)
        return answer, [(*asked, fell) for asked, fell in zip((a for a in chance.asked if a[0] != "seed"), chance.given)]

    def as_the_program(self, i: int):
        """What the program answered to a kept case."""
        return ast.literal_eval(self.kept[i % len(self.kept)][2])

    def spread(self, case, tries: int = TRIES) -> Counter:
        """Answer (as text) -> how often it came, with chance from a fixed seed."""
        out = Counter()
        limits, new = _Limits(self.limits), tool("pr_rules").Chance
        for seed in range(tries):
            chance = new(seed)
            out[repr(self.model(limits, case, chance))] += 1
            if not chance.given:                            # nothing left to chance: one answer
                return Counter({next(iter(out)): 1})
        return out


class _Limits(dict):
    """The game's own limits that a rule reads; one that no kept case needed is named."""

    def __missing__(self, key):
        raise KeyError(f"the rule asks for the game's number {key}, which no kept case needed")


@lru_cache(maxsize=None)
def rules(number: int) -> List[Rule]:
    """The rules of a game, in the order of their groups."""
    kept = load_json("data/pr_rule_vectors.json")[str(number)]
    found = [Rule(number, title, routine, function, model, kept[title]) for title, routine, _own, function, _case, _run, model in tool("pr_rules").RULES[number]]
    return sorted(found, key=lambda r: (GROUPS.index(r.group), r.function.__name__.split("_")[-1] not in ("attack", "blow", "action")))


# ---------------------------------------------------------------- a case as lines
def rows(value, path=()) -> List[tuple]:
    """[(path, value)] of every plain value in a case; an empty list or dictionary stands as one value."""
    if isinstance(value, dict) and value:
        return [r for k, v in value.items() for r in rows(v, (*path, k))]
    if isinstance(value, (list, tuple)) and any(isinstance(v, (dict, list, tuple)) for v in value):
        return [r for i, v in enumerate(value) for r in rows(v, (*path, i))]
    return [(path, value)]


def changed(value, path, new):
    """The case with one value changed; the case itself stays."""
    if not path:
        return new
    if isinstance(value, dict):
        return {k: changed(v, path[1:], new) if k == path[0] else v for k, v in value.items()}
    return type(value)(changed(v, path[1:], new) if i == path[0] else v for i, v in enumerate(value))


def typed(text: str, before):
    """What the user typed, as the kind of value that stood there; ``ValueError`` says what is wanted."""
    try:
        new = ast.literal_eval(text.strip())
    except (ValueError, SyntaxError):
        new = text.strip()
    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    if before is None or new is None or type(new) is type(before) or number(new) and number(before) or isinstance(before, bool) and new in (0, 1):
        return bool(new) if isinstance(before, bool) and new is not None else new
    if isinstance(before, (list, tuple)):
        if isinstance(new, (list, tuple)):
            return type(before)(new)
        raise ValueError(f"A list is wanted here, such as {before!r} or [].")
    if isinstance(before, dict):
        raise ValueError("Numbers in pairs are wanted here, such as {1: 2} or {}.")
    raise ValueError(f"{'A number' if number(before) else 'A word' if isinstance(before, str) else 'Yes or no (True, False)'} is wanted here, as {before!r}.")


def _part(value, path):
    for i in path:
        value = value[i]
    return value


def in_short(rule: Rule, spread: Counter) -> str:
    """What came out, in a sentence: the amount from its least to its most, and how often it was a hit, a critical blow, a miss or healing."""
    amount, kind = WHERE.get(rule.function.__name__, (None, None))
    answers = [(ast.literal_eval(text), many) for text, many in spread.items()]
    total, out = sum(spread.values()), []
    if amount is not None:
        found = [(_part(v, amount), many) for v, many in answers]
        low, high = min(v for v, _m in found), max(v for v, _m in found)
        out.append(f"{low:,g}" if low == high else f"{low:,g} to {high:,g}, {sum(v * m for v, m in found) / total:,.1f} in the mean")
    if kind is not None:
        kinds = Counter()
        for v, many in answers:
            kinds[_part(v, kind)] += many
        out.append(", ".join(f"{KINDS.get(k, f'kind {k}')} {100 * many / total:.4g} %" for k, many in kinds.most_common()))
    return "; ".join(out)
