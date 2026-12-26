"""Pictures of Final Fantasy VII for PlayStation: figures and fighters painted from their polygons, grounds, shows, menus. No Tk."""
from __future__ import annotations

from PIL import Image

from .. import psx3d
from ..ffsentinel import tool
from ..rom_common import Picture

SIZE = 256                                 # a figure
TURN = 30                                  # degrees from the front
GROUND = (640, 360)


def turned(angle: float):
    D = tool("psx_3d")
    return D.turn(0, int(angle * 4096 / 360), 0), (0, 0, 0)


def rgba(made) -> Image.Image:
    w, h, dots = made
    return Image.frombytes("RGBA", (w, h), bytes(dots))


# ---------------------------------------------------------------- figures
class Actor:
    """A body with its motions. Files are read when it is first drawn, and only the last ones stay in memory."""
    rate = 30                              # frames a second | MEDIUM: from how it looks, not read in the program

    def __init__(self, game):
        self.game, self.disc = game, game.disc

    def motions(self) -> list:
        """How many frames each motion has; 0 for an empty one."""
        raise NotImplementedError

    def _polygons(self, motion, frame, root):
        raise NotImplementedError

    def _memory(self):
        raise NotImplementedError

    first = 0                              # the motion of the gallery

    def draw(self, motion=None, frame=0, angle=TURN, size=SIZE, fit=None) -> Image.Image:
        return psx3d.fitted(self._polygons(self.first if motion is None else motion, frame, turned(angle)), self._memory(), size, size, frame=fit)

    def fit(self, motion, angle=TURN, size=SIZE, most=24):
        """(scale, x, y) at which every frame of a motion stays on the canvas; long motions are looked at in ``most`` places."""
        frames = max(1, self.motions()[motion])
        points = [p for f in range(0, frames, max(1, frames // most)) for q in self._polygons(motion, f, turned(angle)) for p in q.at]
        return tool("psx_3d").fit(points, size, size, 8) if points else None


class Fighter(Actor):
    """A body of a battle: ``CLOUD``, ``ENEMY016``; ``weapon`` is one of the 16 models a member's file brings."""
    rate = 15

    def __init__(self, game, name, weapon=0):
        super().__init__(game)
        self.name, self.weapon = name, weapon

    def motions(self):
        body = self.disc.body(self.name)
        own = body.motions[:body.second] if body.settings["armed"] or body.member else body.motions      # those behind move the weapon
        return [len(body.frames(i)) for i in range(len(own))]

    def _polygons(self, motion, frame, root):
        return tool("ff7_battle_models").polygons(self.disc.body(self.name), motion, frame, root, self.weapon)

    def _memory(self):
        return self.disc.kept("dots " + self.name, self.disc.body(self.name).memory, last=12)


class Figure(Actor):
    """Figure ``i`` of a field."""

    def __init__(self, game, number, i):
        super().__init__(game)
        self.number, self.i = number, i

    @property
    def model(self):
        return self.disc.figures(self.game.fields[self.number]).models[self.i]

    def motions(self):
        return [m.frames for m in self.model.motions]

    def _polygons(self, motion, frame, root):
        return tool("ff7_models").polygons(self.disc, self.model, motion, frame, root)

    def _memory(self):
        figures = self.disc.figures(self.game.fields[self.number])
        return self.disc.kept(f"dots {self.number} {self.i}", lambda: figures.pictures(face=self.model.face), last=12)


class Walker(Actor):
    """A figure of the world: ``name`` a set (0 to C) or a file of members."""

    def __init__(self, game, name, i):
        super().__init__(game)
        self.name, self.i = name, i

    @property
    def _people(self):
        return self.disc.kept("people " + self.name, lambda: tool("ff7_world").people(self.disc, self.name), last=3)

    @property
    def model(self):
        return self._people[0][self.i]

    @property
    def first(self):
        return next((k for k, n in enumerate(self.motions()) if n), 0)

    def motions(self):
        return [m.frames for m in self.model.motions]

    def _polygons(self, motion, frame, root):
        return tool("ff7_models").polygons(self.disc, self.model, motion, frame, root, light=False)

    def _memory(self):
        return self._people[1]


def ground(game, i) -> Image.Image:
    """A battle's ground, seen from inside, with depth."""
    D, reader, stage = tool("psx_3d"), tool("ff7_battle_models"), game.disc.stage(i)
    (w, h), polygons = GROUND, []
    view = D.times(D.turn(int(12 * 4096 / 360), 0, 0), D.turn(0, int(TURN * 4096 / 360), 0))
    far = w * .9
    for part in stage.parts:
        for q in reader.drawn(part, (view, (0, 1500, 9000))):
            if min(p[2] for p in q.at) > 200:
                q.at = [(w / 2 + far * p[0] / p[2], h * .55 + far * p[1] / p[2], p[2]) for p in q.at]
                polygons.append(q)
    return psx3d.paint(polygons, stage.memory(), w, h)


def sheet(images, wide=1024) -> Image.Image:
    """Pictures beside each other, in rows."""
    x = y = high = right = 0
    places = []
    for im in images:
        if x and x + im.width > wide:
            x, y, high = 0, y + high + 4, 0
        places.append((x, y))
        x, high = x + im.width + 4, max(high, im.height)
        right = max(right, x)
    out = Image.new("RGBA", (max(1, right - 4), max(1, y + high)))
    for im, at in zip(images, places):
        out.paste(im, at)
    return out


def armed(game, weapon: int):
    """(name of the body, model) for a weapon: the low half of its byte is the model, the high half chooses
    among the bodies of Barret and Vincent, which differ in their motions | HIGH"""
    row = game.disc.fields("weapons", weapon)
    who = next((i for i in range(16) if row["members"] >> i & 1), 0)
    name = "SEFIROS" if who == 10 else list(BODIES)[who % 9]
    kind = row["figure"] >> 4
    return name + (str(kind + 1) if kind and name in ("BARRETT", "VINSENT") else ""), row["figure"] & 15


# ------------------------------------------------------------------ lists
#: files of the bodies in battle, in the order of the members, then who else has one | names of the files HIGH, who it is from the picture
BODIES = {"CLOUD": "Cloud", "BARRETT": "Barret", "TIFA": "Tifa", "EARITH": "Aeris", "RED13": "Red XIII", "YUFI": "Yuffie", "KETCY": "Cait Sith", "VINSENT": "Vincent", "CID": "Cid",
          "BARRETT2": "Barret, moves for machine guns", "BARRETT3": "Barret, moves for cannons", "BARRETT4": "Barret, moves for the laser",
          "VINSENT2": "Vincent, moves for shotguns", "VINSENT3": "Vincent, moves for rifles", "HICLOUD": "Cloud, HICLOUD", "SEFIROS": "Sephiroth", "GALL": "Galian Beast", "DEATHGIG": "Death Gigas", "HELLMASK": "Hellmasker", "CHAOS": "Chaos"}


def _people(game):
    """(key, name, group, actor) of everybody but the monsters."""
    disc, names = game.disc, tool("ff7_psx").MEMBERS
    there = {name.partition("/")[2].partition(".")[0] for name in disc.body_files()}
    for name in (*(n for n in BODIES if n in there), *sorted(n for n in there if n not in BODIES and not n.startswith("ENEMY"))):
        yield (f"battle_{name.lower()}", BODIES.get(name, name.capitalize()), "Members in battle", Fighter(game, name))
    for i, what in enumerate(disc.texts("weapon_names")):
        if what:
            name, model = armed(game, i)
            shown = BODIES[name].partition(",")[0]
            yield (f"weapon{i:03d}", f"{what}, {shown}", "Weapons in battle", Fighter(game, name, model))
    roles = tool("ff7_world").ROLE_NAMES
    for i, who in enumerate((*names[:9], "chocobo", "chocobo")):
        yield (f"world_member{i}", who, "On the world map", Walker(game, "WM3.BSZ", i))
    seen = set()
    for name in tool("ff7_world").SETS_OF:
        for role, i in enumerate(disc.roles(name)):
            if i is not None and role not in seen:
                seen.add(role)
                yield (f"world_role{role:02d}", roles.get(role, f"role {role}"), "On the world map", Walker(game, name, i))
    for number, f in game.fields.items():
        whose = {e["figure"]: f.people[who] for who, e in f.standing.items() if "figure" in e}
        whose.update({e["figure"]: names[e["member"]] for e in f.standing.values() if "figure" in e and e.get("member", 99) < len(names)})
        for i in range(len(f.models)):
            yield (f"field{number:03d}_{i:02d}", f"{whose.get(i, 'nobody') or 'without a name'}, {game.place(number)}", "In the fields", Figure(game, number, i))


def _enemies(game):
    for name in game.disc.body_files():
        name = name.partition("/")[2].partition(".")[0]
        if name.startswith("ENEMY"):
            i = int(name[5:])
            yield (f"enemy{i:03d}", game.monster(i) or f"enemy {i}, without a name", "Monsters", Fighter(game, name))


def actors(game):
    """(key, name, group, actor) of every figure, for the page that plays their motions."""
    yield from _people(game)
    yield from _enemies(game)


def _characters(game):
    return (Picture(key, name, group, actor.draw) for key, name, group, actor in _people(game))


def _monsters(game):
    return (Picture(key, name, group, actor.draw) for key, name, group, actor in _enemies(game))


def _backgrounds(game):
    for name in game.disc.stage_files():
        if game.disc.sizes[name] < 1000:       # 0, 60 and 82: four parts without a polygon
            continue
        n = int(name.rpartition("STAGE")[2].partition(".")[0])
        yield Picture(f"ground{n:02d}", f"ground {n}", "Battle grounds", lambda n=n: ground(game, n))


def _effects(game):
    shows, menus = game.shows, tool("ff7_menus").Menus
    users = shows.users()

    def make(name):
        return sheet([rgba((w, h, menus.rgba(c[0], d))) for _p, c, w, h, d in shows.pictures(name)])
    for name in game.drawn_shows:
        who = ", ".join(dict.fromkeys(n.strip(' "“”') for _k, _i, n in users.get(name, [])))
        yield Picture(name.partition("/")[2].replace(".", "_").lower(), who[:60] or f"{name.partition('/')[2]}, no known user", "Pictures in the shows", lambda n=name: make(n))


def _interface(game):
    menus, reader, small = game.menus, tool("ff7_menus"), game.small
    for i, name in enumerate(reader.PORTRAIT_NAMES):
        yield Picture(f"portrait{i:02d}", name, "Portraits", lambda i=i: rgba(menus.portrait(i)))
    for part, label in ((0, "window"), (1, "letters")):
        colours, w, h, dots = menus.picture(menus.window[part])
        for k in range(len(colours)):
            if not rgba((w, h, menus.rgba(colours[k], dots))).getbbox():      # every second list of the letters is clear
                continue
            yield Picture(f"{label}{k:02d}", f"{label}, colours {k}", "Window and letters", lambda c=colours[k], w=w, h=h, d=dots: rgba((w, h, menus.rgba(c, d))))
    for name in sorted(n[5:] for n in game.disc.sizes if n.startswith("MINI/") and n.endswith((".LZS", ".TIZ", ".BIN"))):
        if name.partition(".")[0] in reader_programs() or name.startswith(("INITDAT", "XBINADR", "TEXADR", "CDREND", "DATA")):
            continue
        for p, c, w, h, d in small.pictures(name):
            yield Picture(f"{name.replace('.', '_').lower()}_{p:06x}", name, "Small games", lambda c=c, w=w, h=h, d=d: rgba((w, h, menus.rgba(c[0], d))))


def reader_programs():
    return tool("ff7_small").PROGRAMS


KINDS = {"characters": _characters, "monsters": _monsters, "tilesets": lambda _g: (), "backgrounds": _backgrounds, "effects": _effects, "interface": _interface}


def pictures(game, kind: str):
    return KINDS[kind](game)
