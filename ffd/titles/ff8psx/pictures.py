"""Pictures of Final Fantasy VIII for PlayStation: the figures of the fields, those of the world map with its vehicles, the party and the
monsters of battle with their motions, and the grounds of battle, painted from their polygons. No Tk."""
from __future__ import annotations

from collections import OrderedDict
from functools import lru_cache

from PIL import Image

from ..actors import Actor
from ..ffsentinel import tool
from ..rom_common import Picture

GROUPS = PARTY, MONSTERS, WORLD, FIELDS = ("The party in battle", "Monsters", "On the world map", "In the fields")
KEPT = 12                                  # bodies with their picture memory (some 5 MB each)


class Body(Actor):
    """A figure as FFSentinel's ``ff8_actors`` gives it; ``make`` reads it when it is first drawn, and only the last ones stay."""
    tilt = 10                              # of the reader's choice, as the turn is

    def __init__(self, game, key, make, rate=30):
        super().__init__(game)
        self.key, self.make, self.rate = key, make, rate

    def _made(self):
        kept = self.game.bodies
        if self.key not in kept:
            body = self.make()
            kept[self.key] = body, body.memory(), body.motions()
            while len(kept) > KEPT:
                kept.popitem(last=False)
        kept.move_to_end(self.key)
        return kept[self.key]

    @property
    def first(self):
        return next((k for k, n in enumerate(self.motions()) if n), 0)

    def motions(self):
        return self._made()[2]

    def _polygons(self, motion, frame, root):
        return self._made()[0].polygons(motion if motion < len(self.motions()) else 0, frame, root)

    def _memory(self):
        return self._made()[1]


def _fighter(game, key, make):
    return Body(game, key, make, tool("ff8_actors").Fighter.rate)


def _party(game):
    """The party as it stands in battle: every body in its costumes, then with each of its weapons in hand (those worn on the hands have no body)."""
    bodies, reader = tool("ff8_bodies"), tool("ff8_actors")
    for character, (own, _arms) in bodies.files_of(game.disc).items():
        for n in own:
            yield f"battle{n}", bodies.WHO[n], PARTY, _fighter(game, f"battle{n}", lambda n=n: reader.character(game.disc, n))
        for i, (name, body, weapon) in enumerate(reader.party(game.disc)):
            if weapon and body == own[0]:
                yield (f"weapon{i:02d}", f"{reader.CHARACTERS[character]}, {name}", PARTY, _fighter(game, f"weapon{i:02d}", lambda b=body, w=weapon: reader.armed(game.disc, b, w)))


def _weapons(game):
    reader = tool("ff8_actors")
    for i, (name, body, weapon) in enumerate(reader.party(game.disc)):
        if weapon:
            yield f"arm{i:02d}", f"{name}, {tool('ff8_bodies').WHO[body]}", "The party's weapons", _fighter(game, f"arm{i:02d}", lambda n=weapon: reader.character(game.disc, n))


def _enemies(game):
    for n, m in game.monsters.items():
        yield f"monster{n:03d}", f"{n}  {m.name}", MONSTERS, _fighter(game, f"monster{n:03d}", lambda n=n: tool("ff8_actors").monster(game.disc, n))


def _of_the_world(game):
    world, reader = tool("ff8_world"), tool("ff8_actors")
    for kind, name in world.KINDS.items():
        if kind < world.FIRST_MODEL:
            make = lambda kind=kind: reader.walker(game.walkers, kind)
        else:
            make = lambda kind=kind: reader.Vehicle(world.Thing(game.world_file, kind))
        yield f"world{kind:02x}", f"{name[0].upper()}{name[1:]} (kind {kind:X}h)", WORLD, Body(game, f"world{kind:02x}", make)


def cast_name(n) -> str:
    """A shared body of the fields: whose it is by the scripts, else its number."""
    reader = tool("ff8_actors")
    return f"{reader.CHARACTERS[reader.CAST[n]]}, shared body {n}" if n in reader.CAST else f"Shared body {n}"


def _of_the_fields(game):
    """Every figure of every field, with the motions it has there."""
    reader = tool("ff8_actors")
    for number in game.fields:
        for i, (name, shared, make) in enumerate(reader.people(game.disc, number, game.cast)):
            if make:
                yield (f"field{number:03d}_{i:02d}", f"{cast_name(shared) if shared is not None else name}, {game.place(number)}", FIELDS, Body(game, f"field{number:03d}_{i:02d}", make))


def actors(game, group):
    """(key, name, actor) of every figure of a group, for the page that plays their motions."""
    return [(key, name, actor) for key, name, _g, actor in {PARTY: _party, MONSTERS: _enemies, WORLD: _of_the_world, FIELDS: _of_the_fields}[group](game)]


def _pictures(rows, group=None):
    return (Picture(key, name, group or its, actor.draw) for key, name, its, actor in rows)


def _characters(game):
    """The cast once each, then every other figure of the fields once, the party in battle, its weapons, the world."""
    figures, reader = tool("ff8_figures"), tool("ff8_actors")
    for n in range(76):
        if game.disc.files["module/%d" % n][1] >= 64:
            def make(n=n):
                shared = figures.Shared(game.disc, n)
                return reader.Person(shared.body, shared.b, shared.pictures, shared.b, shared.rest)
            yield Picture(f"cast{n:02d}", cast_name(n), "The cast (shared bodies)", Body(game, f"cast{n:02d}", make).draw)
    seen = set()
    for number, f in game.fields.items():
        for i, (name, shared, make) in enumerate(reader.people(game.disc, number, game.cast)):
            if make and shared is None and name not in seen:
                seen.add(name)
                yield Picture(f"field{number:03d}_{i:02d}", f"{name} ({f.name})", "People and objects of the fields", Body(game, f"field{number:03d}_{i:02d}", make).draw)
    yield from _pictures(_party(game))
    yield from _pictures(_weapons(game))
    yield from _pictures(_of_the_world(game), "The world map: figures, vehicles and objects")


def _monsters(game):
    yield from _pictures(_enemies(game))


def _ground(game, n) -> Image.Image:
    w, h, rgba = tool("ff8_bodies").Ground(game.disc, n).view()
    return Image.frombytes("RGBA", (w, h), rgba)


def _backgrounds(game):
    """The ground of scene n is file n + 1. The place of the eye is the reader's choice: the ways of the game's camera are not read."""
    fought = {}
    for number, b in enumerate(game.battles):
        if b.monsters():
            fought.setdefault(b.scene, []).append(number)
    for scene in range(tool("ff8_bodies").GROUNDS):
        there = fought.get(scene, ())
        yield Picture(f"ground{scene:03d}", f"Scene {scene}" + (f" ({len(there)} battles, first {there[0]})" if there else " (no battle)"), "Grounds of battle", lambda n=scene + 1: _ground(game, n))


#: the pictures of the menus' file by what they show | by eye
MENU_PICTURES = {9: "portraits of characters", 10: "portraits of GFs", 12: "ground of a window", 16: "the title", 24: "dogs", 44: "Occult Fan", 45: "Occult Fan",
                 **{n: "weapons of a magazine" for n in (20, *range(28, 35))}, **{n: "cards" for n in range(48, 58)}, **{n: "the buttons" for n in range(63, 66)},
                 **{n: "tutorial of the cards" for n in range(71, 74)}, 74: "tutorial of battle", 75: "tutorial of battle", **{n: "Chocobo World" for n in range(180, 185)}}


def _interface(game):
    """Portraits, the cards and the pictures of the menus' file."""
    menus, reader = game.menus, tool("ff8_menu")

    @lru_cache(12)
    def whole(n):
        w, h, rgba = menus.picture(n)
        return Image.frombytes("RGBA", (w, h), rgba)
    cut = lambda n, column, row, w, h: whole(n).crop((column * w, row * h, column * w + w, row * h + h))
    for part, names in reader.PORTRAITS.items():
        for i, name in enumerate(names or [g["name"] for g in menus.start()["gfs"]]):
            if name:
                yield Picture(f"{'gf' if names is None else 'character'}{i:02d}", name, "Portraits", lambda p=part, i=i: cut(p, i % 8, i // 8, 32, 48))
    for i, (name, part, column, row) in enumerate(menus.cards()):
        yield Picture(f"card{i:03d}", f"{name} card", "Cards", lambda at=(part, column, row): cut(*at, 64, 64))
    yield Picture("card_back", "The back of a card", "Cards", lambda: cut(reader.CARDS, 3, 2, 64, 64))
    for n in range(len(menus.parts)):
        if menus.kind(n) == "picture":
            yield Picture(f"menu{n:03d}", f"part {n}: {MENU_PICTURES.get(n, 'picture')}", "Pictures of the menus", lambda n=n: whole(n))


KINDS = {"characters": _characters, "monsters": _monsters, "tilesets": lambda _g: (), "backgrounds": _backgrounds, "effects": lambda _g: (), "interface": _interface}


def pictures(game, kind: str):
    return KINDS[kind](game)
