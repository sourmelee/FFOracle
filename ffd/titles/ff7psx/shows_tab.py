"""Effect Player of Final Fantasy VII for PlayStation: spells, summons, limits, items and the opponents' attacks, shown by the disc's own battle program."""
from __future__ import annotations

from functools import cached_property

from ...effects.shows import Entry
from ...effects.stage_page import Order, StagedShows, StagePage
from ..ffsentinel import tool
from .data import KEY, game_of

ALL = {"Magic": ("magic", 0), "Summons": ("summons", 56), "Enemy skills": ("enemy skills", 72)}


class Ff7Shows(StagedShows):
    STAGE = "ff7_stage"
    THEIRS = "Opponents' attacks"
    first_battle = 300
    WINDOWS = True

    @cached_property
    def members(self):
        return list(tool("ff7_psx").CHARACTERS[:9])

    @cached_property
    def battles(self):
        disc, out = self.game.disc, []
        names = [self.game.monster(i) for i in range(disc.MONSTERS)]
        for n in range(disc.BATTLES):
            who = [names[p["monster"]] for p in disc.battle(n)["places"]]
            if who:
                out.append(f"{n}  {', '.join(f'{who.count(w)} {w}' if who.count(w) > 1 else w for w in dict.fromkeys(who))}")
        return out

    def party(self, member):
        return [member, *[m for m in (0, 1, 3) if m != member][:2]]

    def opponents(self, battle):
        return [n for n, _name, _attacks in tool("ff7_stage").opponents(self.game.disc, battle)]

    def _order(self, kind, number, targets, by=None):
        """bit 1: the opponents first, bit 2: several at first (FFSentinel, ``ff7_psx.json``, ``targets``)."""
        return Order(kind, number, by, bool(targets & 2), bool(targets & 4))

    @cached_property
    def _own(self):
        """What the party can do, the same in every battle."""
        disc, stage, out = self.game.disc, tool("ff7_stage"), {}
        for group, (kind, first) in ALL.items():
            out[group] = [Entry(group, n, name, self._order(kind, n, disc.fields("attacks", first + n)["targets"] & (0xFB if kind == "magic" else 0xFF)))
                          for n, name in stage.names(disc, kind).items() if name]      # magic: several only with the Materia All
        owner = stage.owners(disc)
        out["Limits"] = [Entry("Limits", n, f"{name} ({self.members[owner[n]]})", self._order("limits", n, disc.limit(n)["targets"], owner[n]))
                         for n, name in stage.names(disc, "limits").items() if name and n in owner]
        out["Items"] = [Entry("Items", n, name, self._order("items", n, disc.fields("items", n)["targets"])) for n, name in stage.names(disc, "items").items()]
        out["Commands"] = [      # FFh: the command itself says nothing
            Entry("Commands", n, name, self._order("commands", n, 2 if disc.fields("commands", n)["targets"] == 255 else disc.fields("commands", n)["targets"])) for n, name in stage.names(disc, "commands").items()]
        out["Attack"] = [Entry("Attack", 0, "Attack with the weapon", Order("attack", 0))]
        return out

    def groups(self, battle):
        disc, theirs = self.game.disc, []
        attacks = disc.attacks_of(battle // 4)
        for who, name, known in tool("ff7_stage").opponents(disc, battle):
            theirs += [Entry(self.THEIRS, n, f"{disc.attack_name(n, battle // 4).strip()} ({name}, {who - 3})",
                             self._order("enemies", n, attacks[n][1]["targets"], who)) for n in known if n in attacks]
        return {**self._own, self.THEIRS: theirs}

    def lacks(self, query):
        """Super Nova: the program finds it by its place on the third disc, where the others hold parts of films."""
        if query["kind"] != "enemies":
            return ""
        attack = self.game.disc.attacks_of(query["battle"] // 4).get(query["number"])
        return "it is only on disc 3 of the game; load that one too in Project > Sources" if attack and self.game.shows.missing("enemies", attack[1]["show"]) else ""


class ShowTab(StagePage):
    EDITION = KEY
    MISSING = "Load a disc of Final Fantasy VII (.chd, USA) in Project > Sources."

    def _find(self, edition):
        return game_of(self.data, KEY)

    def shows_of(self, game):
        return Ff7Shows(game)
