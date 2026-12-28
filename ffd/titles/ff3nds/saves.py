"""The saved games of Final Fantasy III for Nintendo DS, from an image of the cartridge's chip (.sav, or an emulator's .dsv).

FFSentinel's ``ff3_nds_save.py`` reads it; the cartridge's own program wrote and loaded such saves on a bench and agreed with it. They are only read here."""
from __future__ import annotations

from ..ffsentinel import tool
from ..saved_games import SavedGame, clock, members, part
from .tables import JOBS

VALUES = ("strength", "vitality", "agility", "intellect", "mind")
DEEDS = (("Clear Time", "end_seconds"), ("Chests Opened", "boxes"), ("Enemies Defeated", "monsters_beaten"), ("Battles Fled", "battles_run"), ("Max Damage", "most_damage"), ("Max Hits", "most_hits"))
SETTINGS = (("speed of messages", "message_speed", ("slow", "normal", "quick")), ("the hand remembers its place", "cursor", ("no", "yes")), ("moving without a button", "run", ("walks", "runs")))


def saves(game):
    if not game.saved:
        return []
    with open(game.saved, "rb") as fh:
        chip = tool("ff3_nds_save").Save(fh.read())
    slots = [(f"slot {i}", g) for i, g in enumerate(chip.games, 1)] + [("quicksave", chip.quick)]
    return [_saved(game, name, g) if g.why is None else SavedGame(name, g.why, ()) for name, g in slots if g.why != "empty"]


def _member(game, m) -> dict:
    job = JOBS[m["job"]] if 0 <= m["job"] < len(JOBS) else m["job"]
    return {"name": m["name"], "in the party": "yes" if m["there"] else "no", "job": job, "level": m["level"], "experience": m["exp"], "HP": f"{m['hp']} of {m['hp_most']}",
            "row": "back" if m["back_row"] else "front", "state": f"{m['states']:02X}h" if m["states"] else "well",
            **{f"{n}, with gear": f"{a}, {b}" for n, a, b in zip(VALUES, m["values"], m["values_worn"])},
            "uses of magic": " ".join(f"{a}/{b}" for a, b in m["magic"]), **{k: game.thing_name(v) for k, v in m["gear"].items()},
            "skill of the two hands": f"{m['hands'][0][0]}, {m['hands'][1][0]}"}


def _saved(game, name, g):
    place = lambda file: " ".join((game.plans.reader.place(file)[0] or "").split()) or file
    monsters = game.reader.monster_names()
    rows = g.members()
    where = place(g.text("map_file"))
    count, seconds, flags = g.number, g.number("seconds"), g.flags(0)
    ships = game.plans.reader.game and [(i, *(round(v) for v in s[:3])) for i, s in enumerate(g.places("ships")) if s[0] or s[2]]
    lead = g.places("figures")[0]
    return SavedGame(name, f"{where}, {count('gil'):,} gil, {clock(seconds)}", (
        members([_member(game, m) for m in rows]),
        part("Jobs", ("job", *(m["name"] for m in rows)), [(JOBS[j], *(m["jobs"][j][0] for m in rows)) for j in range(len(JOBS))]),
        *(part(label, ("thing", "number", "how many"), [(game.thing_name(n), n, many) for _i, n, many in g.things(key)])
          for label, key in (("Things", "items"), ("Key items", "key_items"), ("Fat Chocobo", "chocobo"))),
        part("Monsters", ("monster", "number", "beaten"), [(monsters.get(n, "?"), n, many) for n, many, _bits in g.beaten()]),
        part("The game", ("what", "value"), [
            ("place", f"{where} ({g.text('map_file')})"), ("where the leader stands", f"{lead[0]:.0f}, {lead[2]:.0f} at height {lead[1]:.0f}"), ("last map that is no world", place(g.text("last_map"))),
            ("time", clock(seconds)), ("gil", count("gil")), ("written", g.date), ("story", f"{game.plans.reader.stage(set(flags))} of 9"),
            *((label, clock(count(key)) if key == "end_seconds" else f"{count(key)} of 370" if key == "boxes" else count(key)) for label, key in DEEDS),
            *((label, words[count(key)] if 0 <= count(key) < len(words) else count(key)) for label, key, words in SETTINGS),
            *((f"ship {i}", f"{x}, {z} at height {y}") for i, x, y, z in ships)]),
        part("Flags", ("bank", "flag"), [(bank, f) for bank in range(3) for f in g.flags(bank)])))
