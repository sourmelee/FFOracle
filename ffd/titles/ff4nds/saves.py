"""The saved games of Final Fantasy IV for Nintendo DS, from an image of the cartridge's chip (.sav, or an emulator's .dsv).

FFSentinel's ``ff4_nds_save.py`` reads it; the cartridge's own program wrote and loaded such saves on a bench and agreed with it. They are only read here."""
from __future__ import annotations

from ..ffsentinel import tool
from ..saved_games import SavedGame, clock, members, part

SPELLS = (("white magic", "white"), ("black magic", "black"), ("summons", "summons"), ("songs", "songs"), ("ninjutsu", "ninjutsu"))


def saves(game):
    if not game.saved:
        return []
    with open(game.saved, "rb") as fh:
        chip = tool("ff4_nds_save").Save(fh.read())
    slots = [(f"slot {i}", g) for i, g in enumerate(chip.games, 1)] + [("quicksave", chip.quick)]
    out = [_saved(game, name, g) if g.why is None else SavedGame(name, g.why, ()) for name, g in slots if g.why != "empty"]
    return out + ([_shared(chip.shared)] if chip.shared.why is None else [])


def _named(game, numbers) -> str:
    return ", ".join(game.thing_name(n) for n in numbers if n > 0)


def _member(game, g, who, places) -> dict:
    m = g.member(who)
    return {"name": game.reader.schema["characters"][who], "in the party": f"place {places[who]}" if who in places else "no", "level": m["level"], "experience": m["experience"], "HP": f"{m['hp']} of {m['hp_most']}",
            "MP": f"{m['mp']} of {m['mp_most']}", "conditions": ", ".join(game.reader.conditions(m["conditions"] & 0xFFFFFFFF, m["conditions"] >> 32)) or "well", **m["stats"],
            **{k: game.thing_name(v) if v > 0 else "" for k, v in m["gear"].items()}, "commands": _named(game, m["commands"]), "command by itself": _named(game, [m["auto_command"]]),
            **{label: _named(game, m["spells"][key]) for label, key in SPELLS}}


def _saved(game, name, g):
    plans, monsters = game.plans, game.reader.monster_names()
    place = lambda file: plans.place(plans.numbers[file]).partition("  ")[2] or file if file in plans.numbers else file
    where, count, seconds = place(g.text("map")[:3] if g.text("map")[:1] == "f" else g.text("map")), g.number, g.number("seconds")
    places = {m["who"]: m["place"] + 1 for m in g.shown()}
    at, walked = g.places("at")[0], g.walked() or {}
    names = [game.reader.schema["characters"][who] for who in range(14)]
    return SavedGame(name, f"{where}, {count('gil'):,} gil, {clock(seconds)}", (
        members([_member(game, g, who, places) for who in range(len(names))]),
        *(part(label, ("thing", "number", "how many"), [(game.thing_name(n), n, many) for n, many in g.things(key)]) for label, key in (("Things", "items"), ("Key items", "key_items"))),
        part("Monsters", ("monster", "number", "beaten", "scanned"), [(monsters.get(n, "?"), n, many, "yes" if bits & 4 else "") for n, many, bits in g.beaten()]),
        part("The game", ("what", "value"), [
            ("place", f"{where} ({g.text('map')})"), ("where the party stands", f"{at[0]:.0f}, {at[2]:.0f} at height {at[1]:.0f}"), ("time", clock(seconds)), ("gil", count("gil")), ("written", g.date),
            ("times finished", count("finished")), ("rows", "places 2 and 4 in front" if count("rows") else "places 1, 3 and 5 in front"),
            *g.settings().items(), *((f"vehicle {i}", f"{x:.0f}, {z:.0f}") for i, (x, _y, z) in enumerate(g.places()[:6]) if x or z)]),
        part("Maps walked", ("number", "squares"), [(m, sum(bin(b).count("1") for b in squares)) for m, squares in walked.items()]),
        part("Flags", ("bank", "flag"), [(bank, f) for bank in range(2) for f in g.flags(bank)])))


def _shared(s):
    met = [(f"{y}-{m:02d}-{d:02d}", *texts) for texts, y, m, d, _address in s.opponents()]
    best = [(game + 1, k + 1, points, "{}-{:02d}-{:02d}".format(*when)) for game, rows in enumerate(s.best()) for k, (points, _party, when, _address) in enumerate(rows) if points >= 0]
    return SavedGame("shared by all", "Whyt fought {battles} battles, won {won}, lost {lost}".format(**s.played), (
        part("Whyt's opponents", ("date", "name", "Whyt's name", "comment"), met), part("Best of the small games", ("game", "place", "points", "date"), best)))
