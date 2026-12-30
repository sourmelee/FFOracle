"""Effect Player of Final Fantasy VIII for PlayStation: spells, Guardian Forces, limits, items, blue magic, commands and the opponents' attacks, shown by the disc's own battle program."""
from __future__ import annotations

from functools import cached_property

from ...effects.shows import Entry
from ...effects.stage_page import Order, StagedShows, StagePage
from ..ffsentinel import tool
from .data import KEY, game_of

GROUPS = {"Magic": ("magic", "magic"), "Guardian Forces": ("GFs", "gfs"), "Blue magic": ("blue magic", "blue_magic"), "Items": ("items", "items"), "Commands": ("commands", "commands")}


class Ff8Shows(StagedShows):
    STAGE = "ff8_stage"
    THEIRS = "Opponents' attacks"
    first_battle = 15
    WINDOWS = True
    EMPTY = {("Commands", 29): "Card works only on an opponent that has a card. The soldiers have none: choose another battle, such as 40.",
             ("Items", 30): "In a new game nobody comes for the greens yet."}

    @cached_property
    def members(self):
        return list(tool("ff8_stage").CHARACTERS)

    @cached_property
    def battles(self):
        out, names = [], {i: m.name for i, m in self.game.monsters.items()}
        for battle in self.game.battles:
            who = [names.get(q["monster"]) for q in battle.monsters()]
            if who and all(who):
                out.append(f"{battle.number}  {', '.join(f'{who.count(w)} {w}' if who.count(w) > 1 else w for w in dict.fromkeys(who))}")
        return out

    def party(self, member):
        return [member, *[m for m in (0, 1, 2) if m != member][:2]]

    def _foes(self, battle):
        return tool("ff8_stage").opponents(self.game.disc, battle)

    def opponents(self, battle):
        return [n for n, _name, _attacks in self._foes(battle)]

    @cached_property
    def _own(self):
        """What the party can do. ``targets``: bit 6 the other side, bit 4 one alone (by the help texts, which say "one enemy" and "all enemies")."""
        stage, kernel, out = tool("ff8_stage"), self.game.kernel, {}
        for group, (kind, table) in GROUPS.items():
            entries = []
            for n, name in stage.names(self.game.disc, kind).items():
                aim = kernel.row(table, n)["targets"]
                if group == "Guardian Forces":
                    name = self.game.tables.name("gfs", n) or name
                if name:
                    entries.append(Entry(group, n, name, Order(kind, n, None, bool(aim & 64), not aim & 16)))
            out[group] = entries
        out["Limits"] = [self._limit(n, *limit) for n, limit in stage.LIMITS.items()]
        out["Attack"] = [Entry("Attack", 1, "Attack with the weapon", Order("attack", 1))]
        return out

    def _limit(self, n, who, command, _number, _fifth, table, row):
        """A limit as its owner's: what chance and the player's buttons would decide is chosen here (a finishing blow, a blow of Duel, the ammunition)."""
        found = self.game.kernel.row(table, row)
        name = found["name"].replace("{03 40}", "Angelo")
        if table == "finishers":
            name = f"Renzokuken, {name}"
        return Entry("Limits", n, f"{name} ({self.members[who]})", Order("limits", n, who, bool(found["targets"] & 64), not found["targets"] & 16))

    def groups(self, battle):
        theirs = [Entry(self.THEIRS, k, f"{attack} ({name}, {who - 2})", Order("opponents", k, who)) for who, name, known in self._foes(battle) for k, attack in known]
        return {**self._own, self.THEIRS: theirs}


class ShowTab(StagePage):
    EDITION = KEY
    MISSING = "Load a disc of Final Fantasy VIII (.chd, USA) in Project > Sources."

    def _find(self, edition):
        return game_of(self.data, KEY)

    def shows_of(self, game):
        return Ff8Shows(game)
