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
def fighter(game, name, motion=0, frame=0, angle=TURN, size=SIZE, fit=None, weapon=0) -> Image.Image:
    """A body of a battle: ``CLOUD``, ``ENEMY016``; ``weapon`` is one of the 16 models a member's file brings."""
    body = game.disc.body(name)
    return psx3d.fitted(tool("ff7_battle_models").polygons(body, motion, frame, turned(angle), weapon), game.disc.kept("dots " + name, body.memory, last=12), size, size, frame=fit)


def figure(game, number, i, motion=0, frame=0, angle=TURN, size=SIZE, fit=None) -> Image.Image:
    """Figure ``i`` of a field."""
    figures = game.disc.figures(game.fields[number])
    model = figures.models[i]
    memory = game.disc.kept(f"dots {number} {i}", lambda: figures.pictures(face=model.face), last=12)
    return psx3d.fitted(tool("ff7_models").polygons(game.disc, model, motion, frame, turned(angle)), memory, size, size, frame=fit)


def walker(game, name, i) -> Image.Image:
    """A figure of the world: ``name`` a set (0 to C) or a file of members."""
    models, memory = game.disc.kept("people " + name, lambda: tool("ff7_world").people(game.disc, name), last=3)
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


def _characters(game):
    disc, names = game.disc, tool("ff7_psx").MEMBERS
    there = {name.partition("/")[2].partition(".")[0] for name in disc.body_files()}
    for name in (*(n for n in BODIES if n in there), *sorted(n for n in there if n not in BODIES and not n.startswith("ENEMY"))):
        yield Picture(f"battle_{name.lower()}", BODIES.get(name, name.capitalize()), "Members in battle", lambda n=name: fighter(game, n))
    for i, what in enumerate(disc.texts("weapon_names")):
        if what:
            name, model = armed(game, i)
            shown = BODIES[name].partition(",")[0]
            yield Picture(f"weapon{i:03d}", f"{what}, {shown}", "Weapons in battle", lambda n=name, m=model: fighter(game, n, weapon=m))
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
