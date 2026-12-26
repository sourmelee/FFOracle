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
def fighter(game, name, motion=0, frame=0, angle=TURN, size=SIZE, fit=None) -> Image.Image:
    """A body of a battle: ``CLOUD``, ``ENEMY016``."""
    body = game.disc.body(name)
    return psx3d.fitted(tool("ff7_battle_models").polygons(body, motion, frame, turned(angle)), game.disc.kept("dots " + name, body.memory), size, size, frame=fit)


def figure(game, number, i, motion=0, frame=0, angle=TURN, size=SIZE, fit=None) -> Image.Image:
    """Figure ``i`` of a field."""
    figures = game.disc.figures(game.fields[number])
    model = figures.models[i]
    memory = game.disc.kept(f"dots {number} {i}", lambda: figures.pictures(face=model.face))
    return psx3d.fitted(tool("ff7_models").polygons(game.disc, model, motion, frame, turned(angle)), memory, size, size, frame=fit)


def walker(game, name, i) -> Image.Image:
    """A figure of the world: ``name`` a set (0 to C) or a file of members."""
    models, memory = game.disc.kept("people " + name, lambda: tool("ff7_world").people(game.disc, name))
    model = models[i]
    motion = next((k for k, m in enumerate(model.motions) if m.frames), 0)
    return psx3d.fitted(tool("ff7_models").polygons(game.disc, model, motion, 0, turned(TURN), light=False), memory, SIZE, SIZE)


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


# ------------------------------------------------------------------ lists
def _characters(game):
    disc, names = game.disc, tool("ff7_psx").MEMBERS
    for name in disc.body_files():
        name = name.partition("/")[2].partition(".")[0]
        if not name.startswith("ENEMY"):
            yield Picture(f"battle_{name.lower()}", ("Hi-" + name[2:].capitalize()) if name.startswith("HI") else name.capitalize(), "Members in battle", lambda n=name: fighter(game, n))
    roles = tool("ff7_world").ROLE_NAMES
    for i, who in enumerate((*names[:9], "chocobo", "chocobo")):
        yield Picture(f"world_member{i}", who, "On the world map", lambda i=i: walker(game, "WM3.BSZ", i))
    seen = set()
    for name in tool("ff7_world").SETS_OF:
        for role, i in enumerate(disc.roles(name)):
            if i is not None and role not in seen:
                seen.add(role)
                yield Picture(f"world_role{role:02d}", roles.get(role, f"role {role}"), "On the world map", lambda n=name, i=i: walker(game, n, i))
    for number, f in game.fields.items():
        whose = {e["figure"]: f.people[who] for who, e in f.standing.items() if "figure" in e}
        whose.update({e["figure"]: names[e["member"]] for e in f.standing.values() if "figure" in e and e.get("member", 99) < len(names)})
        for i in range(len(f.models)):
            yield Picture(f"field{number:03d}_{i:02d}", f"{whose.get(i, 'nobody')}, {f.name}", "In the fields", lambda n=number, i=i: figure(game, n, i))


def _monsters(game):
    for name in game.disc.body_files():
        name = name.partition("/")[2].partition(".")[0]
        if name.startswith("ENEMY"):
            i = int(name[5:])
            yield Picture(f"enemy{i:03d}", game.monster(i) or f"enemy {i}, without a name", "Monsters", lambda n=name: fighter(game, n))


def _backgrounds(game):
    for i, name in enumerate(game.disc.stage_files()):
        n = int(name.rpartition("STAGE")[2].partition(".")[0])
        yield Picture(f"ground{n:02d}", f"ground {n}", "Battle grounds", lambda n=n: ground(game, n))


def _effects(game):
    shows, menus = game.shows, tool("ff7_menus").Menus
    users = shows.users()

    def make(name):
        found = shows.pictures(name)
        return sheet([rgba((w, h, menus.rgba(c[0], d))) for _p, c, w, h, d in found]) if found else Image.new("RGBA", (16, 16))
    for name in sorted(set(shows.files)):
        who = ", ".join(dict.fromkeys(n.strip(' "“”') for _k, _i, n in users.get(name, [])))
        yield Picture(name.partition("/")[2].replace(".", "_").lower(), who[:60] or f"{name.partition('/')[2]}, no known user", "Pictures in the shows", lambda n=name: make(n))


def _interface(game):
    menus, reader, small = game.menus, tool("ff7_menus"), game.small
    for i, name in enumerate(reader.PORTRAIT_NAMES):
        yield Picture(f"portrait{i:02d}", name, "Portraits", lambda i=i: rgba(menus.portrait(i)))
    for part, label in ((0, "window"), (1, "letters")):
        colours, w, h, dots = menus.picture(menus.window[part])
        for k in range(len(colours)):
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
