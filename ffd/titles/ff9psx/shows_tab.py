"""Effect Player of Final Fantasy IX for PlayStation: magic, eidolons, everybody's own arts, items and the opponents' attacks, shown by the disc's own battle program."""
from __future__ import annotations

from functools import cached_property

from ...effects.shows import Entry
from ...effects.stage_page import Order, StagedShows, StagePage
from ..ffsentinel import tool
from .data import KEY, game_of

#: group on the page -> kind of the bench
GROUPS = {"Black magic": "black magic", "White magic": "white magic", "Eidolons": "eidolons", "Blue magic": "blue magic", "Skill": "skills", "Dyne": "Dyne", "Dragon": "Dragon", "Flair": "Flair",
          "Elan": "Elan", "Sword Art": "Sword Art", "Sword Magic": "Sword Magic", "Seiken": "Seiken", "Commands": "commands", "Items": "items", "Throw": "throw"}
SEVERAL = (7, 8, 12)                       # whom an action is for: all of us, all of them, everyone


class Ff9Shows(StagedShows):
    STAGE = "ff9_stage"
    THEIRS = "Opponents' attacks"
    first_battle = 67
    WINDOWS = True

    @property
    def discs(self):
        return self.game.paths

    @cached_property
    def members(self):
        return list(tool("ff9_stage").CHARACTERS)

    @cached_property
    def battles(self):
        out = []
        for n in sorted(self.game.battles):
            who = [name for _i, name, _a in self._foes(n)]
            if who and tool("ff9_stage").ground_there(self.game.disc, n):
                out.append(f"{n}  {', '.join(f'{who.count(w)} {w}' if who.count(w) > 1 else w for w in dict.fromkeys(who))}")
        return out

    def party(self, member):
        return [member, *[m for m in (0, 1, 2, 3) if m != member][:3]]

    def _foes(self, battle):
        return tool("ff9_stage").opponents(self.game.disc, battle)

    def opponents(self, battle):
        return [n for n, _name, _attacks in self._foes(battle)]

    def _aim(self, word):
        """(at the other side, at several) as an order begins: the first word of an action, FFSentinel's ``ff9-psx-tables.md``."""
        aim = tool("ff9_tables").aim(word)
        return not (aim["ours"] or aim["whom"] in (1, 7, 13)), aim["whom"] in SEVERAL

    @cached_property
    def _own(self):
        """What the party can do, the same in every battle."""
        stage, tables, out = tool("ff9_stage"), self.game.kernel, {}
        for group, kind in GROUPS.items():
            entries = []
            for n, name in stage.names(self.game.disc, kind).items():
                command, who = stage.giver(self.game.disc, kind, n)
                if kind == "items":
                    theirs, several = self._aim(tables.row("effects", n - 224)["aim"])
                elif kind == "throw":
                    theirs, several = True, False
                else:
                    theirs, several = self._aim(tables.row("actions", tables.row("commands", command)["first"] if kind == "commands" else n)["aim"])
                by = None if kind == "items" else who
                entries.append(Entry(group, n, name if by is None else f"{name} ({self.members[who]})", Order(kind, n, by, theirs, several)))
            if entries:
                out[group] = entries
        out["Attack"] = [Entry("Attack", 1, "Attack with the weapon", Order("attack", 1))]
        return out

    def groups(self, battle):
        attacks = self.game.battles[battle]["attacks"]
        theirs = [Entry(self.THEIRS, k, f"{attack} ({name}, {who - 3})", Order("opponents", k, who, *self._aim(attacks[k]["aim"]))) for who, name, known in self._foes(battle) for k, attack in known]
        return {**self._own, self.THEIRS: theirs}


class ShowTab(StagePage):
    EDITION = KEY
    MISSING = "Load a disc of Final Fantasy IX (.chd, USA) in Project > Sources."

    def _find(self, edition):
        return game_of(self.data, KEY)

    def shows_of(self, game):
        return Ff9Shows(game)
