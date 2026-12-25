"""Saved games of Final Fantasy II in the scratchpads of i-mode phones: three places of 1,200 bytes."""
from __future__ import annotations

from ..ff1imode.saves import _chests, flags_used
from ..ff2nes.tables import WEAPONS
from ..saved_games import SavedGame, clock, members, part

NUMBERS = ("strength", "agility", "stamina", "intelligence", "spirit", "magic power")
PLACES = ("on the world", "on the last map", "a further place", "a further place")


def _level(value: int, first: int = 0) -> str:
    """A skill in two bytes: its level, then its points on the way to the next."""
    return f"{(value >> 8) + first} ({value & 255} points)"


def saves(game):
    return [_saved(game, dump, slot) for dump in game.dumps for slot in dump.game.saved()]


def _saved(game, dump, slot):
    from .scripts import Ff2ImodeEventService
    tables, s = game.tables, dump.game.save(slot)
    party, people = s["members"][:s["party"]], []
    for m in party:
        right, left, head, body, arms, *things = m["worn"]
        people.append({"name": m["name"], "hit points": "{} of {}".format(*m["hp"]), "magic points": "{} of {}".format(*m["mp"]), "state": m["state"] or "well", "row": "back" if m["who"] & 0x40 else "front", **dict(zip(NUMBERS, m["numbers"])),
                       **{k: game.item(v) if v else "" for k, v in (("right hand", right), ("left hand", left), ("head", head), ("body", body), ("arms", arms))}, "things at hand": ", ".join(game.item(v) for v in things if v),
                       **{f"skill: {WEAPONS[k]}": _level(v) for k, v in enumerate(m["weapon_levels"])}, "evasion": _level(m["evade_levels"][0], 1), "magic defence": _level(m["evade_levels"][1], 1)})
    spells = [(m["name"], tables.name("spells", v - 1), _level(m["spell_levels"][k])) for m in party for k, v in enumerate(m["spells"]) if v]
    chests, uses = _chests(game), flags_used(game, Ff2ImodeEventService(game))
    return SavedGame(f"{dump.label}, game {slot + 1}", f"{game.map_label(s['map'])}, {s['gil']:,} gil, {clock(s['seconds'])}", (
        members(people),
        part("Magic", ("member", "spell", "level"), spells),
        part("Things", ("thing", "number", "how many"), [(game.item(n), n, many) for n, many in s["things"] if n]),
        part("Words learnt", ("word", "number"), [(game.words(dump.game.word(n)), n) for n in s["words"] if n]),
        part("The game", ("what", "value"), [("place", game.map_label(s["map"])), ("gil", s["gil"]), ("time", clock(s["seconds"])), ("steps", s["steps"]), *((what, "{},{}".format(*at[:2])) for what, at in zip(PLACES, s["places"]))]),
        part("Chests opened", ("chest", "holds", "where"), [(k, *chests.get(k, ("", "no square is this chest"))) for k in s["opened"]]),
        part("Flags set", ("flag", "events with it"), [(k, uses.get(k, "")) for k in s["flags"]])))
