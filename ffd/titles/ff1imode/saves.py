"""Saved games of Final Fantasy in the scratchpads of i-mode phones: three places of 1,000 bytes."""
from __future__ import annotations

from ..saved_games import SavedGame, clock, members, part


def saves(game):
    """The saved games of every dump that is shown."""
    return [_saved(game, dump, slot) for dump in game.dumps for slot in dump.game.saved()]


def _saved(game, dump, slot):
    tables, s = game.tables, dump.game.save(slot)
    armour = lambda n: tables.name("armour", n - 1) if n else ""
    people = []
    for m in s["members"]:
        weapon, shield, head, body, hands = m["worn"]
        people.append({"name": m["name"], "class": tables.name("classes", m["class"]), "level": m["level"], "experience": m["experience"], "hit points": f"{m['hp']} of {m['most_hp']}", "state": m["state"] or "well",
                       **{k: m[k] for k in ("strength", "agility", "intelligence", "vitality", "luck", "hit", "evade")}, "magic defence": m["magic_defence"],
                       "weapon": tables.name("weapons", weapon - 1) if weapon else "", "shield": armour(shield), "head": armour(head), "body": armour(body), "hands": armour(hands)})
    place = dump.game.place(s["map"], *s["at"][:2])
    spells = [(m["name"], level, f"{now} of {most}", ", ".join(tables.name("spells", v) for v in known if v)) for m in s["members"] for level, (now, most, *known) in enumerate(m["charges"], 1) if most or any(known)]
    where = {number: item for number, item in _chests(game).items()}
    uses = _flags(game)
    return SavedGame(f"{dump.label}, game {slot + 1}", f"level {max(m['level'] for m in s['members'])}, {game.map_label(s['map'])}, {s['gil']:,} gil, {clock(s['seconds'])}", (
        members(people),
        part("Magic", ("member", "level", "charges", "spells"), spells),
        part("Things", ("thing", "number", "how many"), [(game.item(n), n, "a thing of the story") for n in s["story"] if n] + [(game.item(n), n, many) for n, many in s["things"] if n]),
        part("The game", ("what", "value"), [("place", f"{game.map_label(s['map'])}, {place}"), ("square", "{},{}".format(*s["at"][:2])), ("gil", s["gil"]), ("time", clock(s["seconds"])), ("steps", s["steps"]),
                                             ("ship", "{},{}".format(*s["ship"][:2])), ("airship", "{},{}".format(*s["airship"][:2])), ("settings", ", ".join(map(str, s["settings"])))]),
        part("Chests opened", ("chest", "holds", "where"), [(k, *where.get(k, ("", "no square is this chest"))) for k in s["opened"]]),
        part("Flags set", ("flag", "events with it"), [(k, uses.get(k, "")) for k in s["flags"]])))


def _chests(game):
    """Chest -> (what it holds, the map it stands on)."""
    if "chests" not in game.tables.specs:
        return {}
    return {row.id: (str(row.fields.get("holds", row.name)), ", ".join(map(str, row.fields["places"])) if isinstance(row.fields.get("places"), list) else str(row.fields.get("places", ""))) for row in game.tables.rows("chests")}


def _flags(game):
    """Flag -> the maps whose events set it or ask for it."""
    from .scripts import Ff1ImodeEventService
    return flags_used(game, Ff1ImodeEventService(game))


def flags_used(game, events, most: int = 4):
    out = {}
    for (kind, number), places in events.usage_index().items():
        if kind == "flag":
            labels = list(dict.fromkeys(events.map_label(group, 0, m) for group, m, _event, _line in places))
            out[number] = ", ".join(labels[:most]) + (f" and {len(labels) - most} more" if len(labels) > most else "")
    return out
