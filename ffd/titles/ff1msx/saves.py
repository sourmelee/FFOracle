"""The saved game on the user disk of Final Fantasy for MSX2."""
from __future__ import annotations

from ..ffsentinel import tool
from ..saved_games import SavedGame, members, part

NUMBERS = ("strength", "agility", "intelligence", "vitality", "luck")


def saves(game):
    if not game.user:
        return []
    reader = tool("ff1_msx")
    return [_saved(game, slot, s) for slot, s in reader.saves(reader.Disk(game.user)).items()]


def _saved(game, slot, s):
    tables, people = game.tables, []
    worn = lambda what, things: {f"{what} {i}": game.item(n) + (" (in use)" if used else "") for i, (n, used) in enumerate(things, 1)}
    for m in s["members"]:
        people.append({"name": m["name"], "class": tables.name("classes", m["class"]), "level": m["level"], "experience": m["experience"], "hit points": "{} of {}".format(*m["hp"]), "state": tables.bits(m["state"], "states") if m["state"] else "well",
                       **dict(zip(NUMBERS, m["numbers"])), **worn("weapon", m["weapons"]), **worn("armour", m["armour"]), "charges of magic": " ".join(map(str, m["charges"])), "most charges": " ".join(map(str, m["most_charges"]))})
    flag = tool("ff1_msx_people").flag
    named = lambda byte, value: game.item(byte - 0xC1FF) + (" (used up)" if value == 2 else "") if byte < 0xC210 else flag(byte, value)       # the things of the story stand first
    story = [(f"{byte:04X}", named(byte, value), value) for byte, value in s["story"].items() if value or 0xC2D8 < byte < 0xC2F0]
    spells = [(m["name"], (n - 0xB0) // 8 + 1, game.item(n)) for m in s["members"] for n in sorted(m["spells"])]
    return SavedGame(f"user disk, game {slot + 1}", f"level {max(m['level'] for m in s['members'])}, {game.map_label(_map(s))}, {s['gil']:,} gil", (
        members(people),
        part("Magic", ("member", "level", "spell"), spells),
        part("Things", ("thing", "number", "how many"), [(game.item(n), n, many) for n, many in s["things"].items()]),
        part("The game", ("what", "value"), [("place", game.map_label(_map(s))), ("square", f"{s['across']},{s['down']}"), ("gil", s["gil"]), ("chests not opened", s["chests_left"])]),
        part("The story", ("byte", "what it says", "value"), story)))


def _map(s) -> int:
    """The game counts the world as 0 and its maps from 1."""
    from ..ff1nes.data import WORLD
    return s["map"] - 1 if s["map"] else WORLD
