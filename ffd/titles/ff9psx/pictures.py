"""Pictures of Final Fantasy IX for PlayStation: the figures of the fields and of the world map, the party and the monsters of battle with their motions, weapons,
the grounds of battle, battles as they begin, the cards. Everything but the cards is painted from its polygons. No Tk."""
from __future__ import annotations

from collections import OrderedDict

from PIL import Image

from .. import psx3d
from ..actors import Actor
from ..ffsentinel import tool
from ..rom_common import Picture

GROUPS = PARTY, MONSTERS, WORLD, FIELDS = ("The party in battle", "Monsters", "On the world map", "In the fields")
#: frames a second: how often each program goes round (800A8D10, 800A8B50, 800A81D4) | HIGH
RATES = {PARTY: 15, MONSTERS: 15, WORLD: 20, FIELDS: 30}
KEPT = 12                                  # bodies with their picture memory


class Body(Actor):
    """A figure as FFSentinel's ``ff9_actors`` gives it; ``make`` reads it when it is first drawn, and only the last ones stay."""

    def __init__(self, game, key, make, group=FIELDS):
        super().__init__(game)
        self.key, self.make, self.rate = key, make, RATES[group]

    def _made(self):
        kept = self.game.bodies
        if self.key not in kept:
            kept[self.key] = self.make()
            while len(kept) > KEPT:
                kept.popitem(last=False)
        kept.move_to_end(self.key)
        return kept[self.key]

    def motions(self):
        return self._made().motions()

    def _polygons(self, motion, frame, root):
        return self._made().polygons(motion if motion < len(self.motions()) else 0, frame, root)

    def _memory(self):
        return self._made().memory()


def _party(game):
    for i, (name, n, make) in enumerate(tool("ff9_actors").party(game.disc)):
        yield f"party{i:02d}", name, PARTY, Body(game, f"party{i:02d}", make, PARTY)


def _enemies(game):
    names = OrderedDict()
    for m in game.monsters:
        names.setdefault(m["record"]["body"], OrderedDict())[" ".join(m["name"].split())] = 1
    reader, bodies = tool("ff9_actors"), tool("ff9_bodies")
    for n in game.disc.folders[reader.FIGHTERS]:
        make = lambda n=n: reader.Figure(bodies.Archive(game.disc, reader.FIGHTERS, n), n)
        yield f"monster{n:04d}", ", ".join(names.get(n, ())) or f"body {n}", MONSTERS, Body(game, f"monster{n:04d}", make, MONSTERS)


def _weapons(game):
    for name, n, make in tool("ff9_actors").weapons(game.disc, game.kernel):
        yield f"weapon{n:04d}", name, "Weapons", Body(game, f"weapon{n:04d}", make)


def _of_the_world(game):
    for name, n, make in tool("ff9_actors").walkers(game.disc):
        yield f"world{n:03d}", f"{name[0].upper()}{name[1:]} (body {n})", WORLD, Body(game, f"world{n:03d}", make, WORLD)


def _person(game, field, body):
    """A body of a field with the motions its entry of the script asks for; those that no entry brings in, with every motion that fits."""
    reader = tool("ff9_actors")
    made = next((make for _entry, n, make in reader.people(game.disc, field) if n == body), None)
    return made() if made else reader.Figure(tool("ff9_bodies").Archive(game.disc, reader.FIELDS, field), body)


def _bodies_of_fields(game):
    """(field, body) of every body that a field brings along."""
    if "bodies" not in game._objects:
        reader = tool("ff9_psx")
        game._objects["bodies"] = [(f, n) for f in game.fields for _k, n, _p, _q in reader.Slow(game.disc, 4, f).things((2,))]
    return game._objects["bodies"]


def _of_the_fields(game):
    for f, n in _bodies_of_fields(game):
        yield f"field{f:04d}_{n:04d}", f"{game.body_name(n)}, {game.map_label(f)}", FIELDS, Body(game, f"field{f:04d}_{n:04d}", lambda f=f, n=n: _person(game, f, n))


def actors(game, group):
    """(key, name, actor) of every figure of a group, for the page that plays their motions."""
    return [(key, name, actor) for key, name, _g, actor in {PARTY: _party, MONSTERS: _enemies, WORLD: _of_the_world, FIELDS: _of_the_fields}[group](game)]


def _pictures(rows, group=None):
    return (Picture(key, name, group or its, actor.draw) for key, name, its, actor in rows)


def _characters(game):
    """The characters as they walk, then every other body of the fields once, the party in battle, weapons, the world."""
    reader, bodies = tool("ff9_actors"), tool("ff9_bodies")
    for n, name in reader.CAST.items():
        yield Picture(f"cast{n:04d}", name, "The characters in fields", Body(game, f"cast{n:04d}", lambda n=n: reader.Figure(bodies.Archive(game.disc, reader.FIGURES, n), n)).draw)
    seen = OrderedDict()
    for f, n in _bodies_of_fields(game):
        seen.setdefault(n, []).append(f)
    for n, there in seen.items():
        yield Picture(f"field{there[0]:04d}_{n:04d}", f"Body {n} ({game.fields[there[0]]}{f' and {len(there) - 1} more' if len(there) > 1 else ''})", "People and objects of the fields",
                      Body(game, f"field{there[0]:04d}_{n:04d}", lambda f=there[0], n=n: _person(game, f, n)).draw)
    yield from _pictures(_party(game))
    yield from _pictures(_weapons(game))
    yield from _pictures(_of_the_world(game), "The world map: figures, vehicles and objects")


def _monsters(game):
    yield from _pictures(_enemies(game))


def _shown(canvas) -> Image.Image:
    return Image.frombytes("RGBA", (canvas.w, canvas.h), bytes(canvas.rows()))


def _ground(game, n) -> Image.Image:
    """A ground by itself, from where the reader stands."""
    reader = tool("ff9_battle")
    ground = reader.Ground(game.disc, n)
    return psx3d.paint(ground.polygons(reader.eye(size=(640, 448))), ground.memory, 640, 448)


def _backgrounds(game):
    """Every ground by itself, then every battle as it begins. The place of the eye is the reader's choice: the ways of the game's camera are not read."""
    reader, fought = tool("ff9_battle"), {}
    for row in game.tables.rows("battles"):
        fought.setdefault(row.fields["ground"], []).append(row.id)
    for n in game.disc.folders[reader.GROUNDS]:
        there = fought.get(n, ())
        yield Picture(f"ground{n:03d}", f"Ground {n}" + (f" ({len(there)} battles, first {there[0]})" if there else " (no battle)"), "Grounds of battle", lambda n=n: _ground(game, n))
    for row in game.tables.rows("battles"):
        yield Picture(f"battle{row.id:03d}", f"Battle {row.id}: {row.name}", "Battles as they begin", lambda n=row.id: _shown(reader.paint(game.kernel, n)))


#: what the pictures of folder 1 show | by eye
MENU_PICTURES = {1: "letters and signs", 10010: "letters and signs, American", 11000: "chocographs: the map and its frame", 11001: "chocographs: the map and its frame", 12000: "a card before the title", 12001: "a card before the title",
                 12100: "the end and blackjack"}


def _interface(game):
    """The hundred cards and the pictures of folder 1."""
    cards, bodies, files = tool("ff9_cards"), tool("ff9_bodies"), tool("ff9_psx")
    image = lambda made: Image.frombytes("RGBA", made[:2], made[2])
    for i, name in enumerate(game.card_names):
        yield Picture(f"card{i:02d}", f"{name} card", "Cards", lambda i=i: image(cards.picture(game.cards, i)))
    for f in game.disc.folders[1]:
        for _k, n, p, q in files.Slow(game.disc, 1, f).things((4,)):
            yield Picture(f"menu{f}_{n}", f"file {f}, picture {n}: {MENU_PICTURES.get(f, 'a picture')}", "Pictures of the menus", lambda f=f, p=p, q=q: image(bodies.tim(files.Slow(game.disc, 1, f).get(p, q - p))))


KINDS = {"characters": _characters, "monsters": _monsters, "tilesets": lambda _g: (), "backgrounds": _backgrounds, "effects": lambda _g: (), "interface": _interface}


def pictures(game, kind: str):
    return KINDS[kind](game)
