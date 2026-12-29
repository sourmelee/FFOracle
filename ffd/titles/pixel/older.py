"""What a number of a Pixel Remaster was in the first version of its game (Famicom for I to III, Super Famicom for IV to VI).

The pairs are FFSentinel's ``data/pr_concord.json``; how they were found, and how surely, is told in its ``docs/games/pr-concord.md``. No cartridge is
needed to show them. No Tk."""
from __future__ import annotations

from functools import cached_property
from typing import Dict, List, Optional

from ..ffsentinel import tool

#: table -> kind of the pairs; the rows of ``item``, ``weapon`` and ``armor`` go by their number in ``content``
KINDS = {"monster": "monsters", "ability": "spells", "job": "jobs", "character_status": "characters", "product_group": "shops", "monster_party": "fights", "bgm_asset": "songs", "content": "items"}
GOODS = {"item": 1, "weapon": 2, "armor": 3}
#: the column these numbers stand in
COLUMN = "first_version"
MEANING = ("the number in the first version of this game: FFSentinel, data/pr_concord.json (docs/games/pr-concord.md there); spells of FF1 from 66 on are what monsters do; "
           "empty where nothing there is the same")
SURE = {"H": "HIGH", "M": "MEDIUM", "L": "LOW"}


class Older:
    def __init__(self, game):
        self.game, self.number, self.C = game, game.number, tool("pr_concord")
        self.book = self.C.book()["games"][str(game.number)]

    @property
    def lead(self) -> str:
        """The first version in words, such as ``Famicom, Japan``."""
        return self.book["lead"]

    @cached_property
    def machine(self) -> str:
        return self.lead.partition(",")[0]

    @cached_property
    def _back(self) -> Dict[str, Dict[int, int]]:
        """Kind -> {new number: old number}."""
        out = {kind: {new: old for old, new in self.C.pairs(self.number, kind).items()} for kind in dict.fromkeys(KINDS.values()) if kind in self.book}
        for old, more in self.book["songs"].get("also", {}).items():
            out["songs"].update({new: int(old) for new in more})
        out["meetings"] = self.C.pairs(self.number, "meetings")                 # these stand the other way round already
        return out

    @cached_property
    def _goods(self) -> Dict[tuple, int]:
        """(kind, number in its table) -> old number of the item."""
        back = self._back.get("items", {})
        return {(r.get("type_id"), r.get("type_value")): back[i] for i, r in self.game.files.rows("content").items() if i in back}

    def knows(self, table: str) -> bool:
        return table in GOODS or table == "monster_set" or KINDS.get(table) in self._back

    def row(self, table: str, number) -> Optional[int]:
        """The old number of a row, or ``None``."""
        if table in GOODS:
            return self._goods.get((GOODS[table], number))
        return self._back.get("meetings" if table == "monster_set" else KINDS.get(table, ""), {}).get(number)

    # -------------------------------------------------------------- maps
    @cached_property
    def _maps(self) -> dict:
        return self.C.pairs(self.number, "maps")

    def map_notes(self, floor: str) -> List[str]:
        """Which old map, or old world, a floor is, and how far it moved."""
        found, world = self._maps.get(floor), self.book["worlds"]["floors"].get(floor[4:])
        if not found and not world:
            return []
        old, right, down = (found or world)[:3]
        moved = [f"{abs(n)} {word[n < 0]}" for n, word in ((right, ("right", "left")), (down, ("down", "up"))) if n]
        return [f"{self.machine}: {'map' if found else 'world'} {old}, {'moved ' + ' and '.join(moved) if moved else 'on the same squares'}{f' ({SURE[found[3]]})' if found else ''}"]

    # ------------------------------------------------------------- texts
    @cached_property
    def lines(self) -> Dict[str, tuple]:
        """Name of a line of the story -> (old message, grade); empty for a build with other lines than those that were paired."""
        try:
            return self.C.spoken(self.number, self.game.files)
        except (AssertionError, KeyError):
            return {}

    def scene(self, script: str) -> List[int]:
        """The old events that say the lines of a script such as ``sc_e_0008``."""
        number = script.lower().removeprefix("sc_e_")[:4]
        return self.book.get("scenes", {"of": {}})["of"].get(str(int(number)), []) if script.lower().startswith("sc_e_") and number.isdigit() else []
