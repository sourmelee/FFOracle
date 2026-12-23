"""Pictures of the phone versions, for the gallery pages and the export.

The same number can be another picture in another chapter, so pictures are told apart by what they show: equal ones
are listed once, with the dumps that have them."""
from __future__ import annotations

import hashlib
import io
import re
from collections import defaultdict
from typing import Iterator

from PIL import Image

from ..ffsentinel import tool
from ..rom_common import Picture
from .data import PhoneGame

KINDS = ("characters", "monsters", "tilesets", "backgrounds", "interface")
SMALL = 16, 24                             # a pose of a figure


def pictures(game: PhoneGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": lambda _g: iter(()), "interface": _interface}[kind](game)


def _found(game) -> dict:
    """(kind, number) -> [[part, pieces, [parts with the same picture], content]], the chapters before the scenarios."""
    cache = game.__dict__.setdefault("_pictures_found", {})
    if not cache:
        out, seen = defaultdict(list), {}
        for part in sorted(game.parts, key=lambda p: p.name not in ("000", "chapter")):
            for key, pieces in part.own.pictures().items():
                if not pieces or not pieces[0]:
                    continue
                content = _content(game, pieces[0])
                if (key, content) in seen:
                    entry = seen[key, content]
                    entry[2].append(part)
                    if len(pieces) > len(entry[1]):        # another chapter has more palettes of it
                        entry[0], entry[1] = part, pieces
                else:
                    seen[key, content] = [part, pieces, [part], content]
                    out[key].append(seen[key, content])
        cache.update(out)
    return cache


def _content(game, raw) -> bytes:
    """What a picture shows, whichever format holds it: the i-mode files are GIF, those of the S!-appli version PNG."""
    known = game.__dict__.setdefault("_contents", {})
    if raw not in known:
        image = Image.open(io.BytesIO(raw)).convert("RGBA")
        clear = Image.new("RGBA", image.size)              # the colour of a transparent dot differs between the formats
        clear.paste(image, mask=image.getchannel("A").point(lambda a: 255 if a else 0))
        known[raw] = hashlib.md5(repr(image.size).encode() + clear.tobytes()).digest()
    return known[raw]


def draw(pieces, palette=0) -> Image.Image:
    M = tool("ff4_phone_media")
    im = M.image(pieces[0])
    colours = list(im.palette)
    if palette and palette < len(pieces) and pieces[palette]:
        new = M.triples(pieces[palette])
        colours[:len(new)] = new
    out = Image.frombytes("P", (im.w, im.h), im.dots)
    alpha = lambda i: 0 if i == im.clear else 255
    out.putpalette([v for i, c in enumerate((colours + [(0, 0, 0)] * 256)[:256]) for v in (*c, alpha(i))], "RGBA")
    return out.convert("RGBA")


def _uses(game, kind, users) -> dict:
    """(content, palette) -> names. ``users``: (part, number, palette, name). A number is looked up in the files that its own part
    uses, since other chapters can have another picture there."""
    out = defaultdict(list)
    for part, number, palette, name in users:
        pieces = part.phone.pictures().get((kind, number)) or getattr(part.phone, "others", {}).get((kind, number))
        if name and pieces and pieces[0]:
            names = out[_content(game, pieces[0]), palette if palette < len(pieces) and pieces[palette] else 0]
            if name not in names:
                names.append(name)
    return out


def _some(names, most=3) -> str:
    return " / ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


def _each(game, kind, group, name, cell=None, only_used=None) -> Iterator[Picture]:
    """Every picture of a kind with its palettes. ``name(content, palette)``; ``only_used``: uses that limit the palettes shown."""
    for (_kind, number), entries in sorted((k, v) for k, v in _found(game).items() if k[0] == kind):
        for k, (_part, pieces, parts, content) in enumerate(entries):
            where = parts[0].label if len(entries) > 1 else ""
            for palette in range(len(pieces)):
                if palette and (not pieces[palette] or only_used is not None and (content, palette) not in only_used):
                    continue
                yield Picture(f"{kind}{number:03d}_{palette}" + chr(97 + k) * bool(k), ", ".join(filter(None, (name(content, palette), where))), group,
                              lambda p=pieces, c=palette: draw(p, c), cell)


def _of_members(game, figure, palette):
    """(part, picture, palette, name) of the members of each chapter. Members that a chapter does not use have picture 0, like Cecil."""
    P = tool("ff4_phone")
    for part in game.bases:
        for i, record in enumerate(P.members(part.phone.files)[0]):
            if record[figure] or not i:
                yield part, record[figure], record[palette], game.members[i] if i < len(game.members) else record["name"]


def _characters(game):
    members = _uses(game, "figure", _of_members(game, "figure", "figure_palette"))
    seen = _uses(game, "figure", ((game.source(n), person["picture"], person["raw"][20], game.place(n)) for n in game._maps for person in game.objects(n)["people"] if person["picture"] >= 0))

    def name(content, palette):
        who, where = members.get((content, palette)), seen.get((content, palette))
        return _some(who) if who else f"seen in {_some(where, 2)}" if where else ""
    yield from _each(game, "figure", "Figures on the maps: poses", name, SMALL, {**members, **seen})
    faces = _uses(game, "face", _of_members(game, "face", "face_palette"))
    yield from _each(game, "face", "Portraits", lambda c, p: _some(faces.get((c, p), [])))
    for (_kind, file), entries in sorted((k, v) for k, v in _found(game).items() if k[0] == "file" and k[1].startswith("ply/")):
        stem = file.split("/")[1].split(".")[0]
        i = int(stem[1:]) if stem[1:].isdigit() else -1
        for k, (_part, pieces, _parts, _content_) in enumerate(entries):
            name = game.tables.name("characters", i) if i >= 0 else {"flog": "Frog", "mini": "Mini", "pig": "Pig"}.get(stem, stem)
            yield Picture(f"battle_{stem}" + chr(97 + k) * bool(k), name, "Party in battle: poses", lambda p=pieces: draw(p), None)


def _monsters(game):
    P = tool("ff4_phone")
    known = [(i, part, m) for part in game.bases for i, m in enumerate(P.monsters(part.phone.files)[0]) if not re.fullmatch(r"(?:モンスター\d*|-*)", m["name"])]
    known.sort(key=lambda x: x[0])                          # the first monster with a picture names it first
    users = _uses(game, "monster", ((part, m["picture"], m["palette"], game.tables.name("monsters", i)) for i, part, m in known))
    yield from _each(game, "monster", "Monsters", lambda c, p: _some(users.get((c, p), [])))


def _tilesets(game):
    used = _uses(game, "tileset", ((game.source(n), t, p, game.place(n)) for n in game._maps for t, p in zip(game._parsed(n)["tilesets"], game._parsed(n)["palettes"]) if t != 255))
    yield from _each(game, "tileset", "Tilesets of the maps", lambda c, p: _some(used.get((c, p), [])))
    yield from _files(game, lambda f: f.startswith("wld/bmp/"), "Tilesets of the worlds")


def _backgrounds(game):
    M, seen, used = tool("ff4_phone_media"), {}, defaultdict(list)
    for number in game._maps:
        h, place = game._parsed(number), game.place(number)
        for key in ("background", "water_background") if h["encounters"] else ():
            if place and place not in used[h[key]]:
                used[h[key]].append(place)
    for part in game.bases:
        own = part.own.pictures()
        for number, move, _palette in M.backgrounds(part.phone):
            raw = part.phone.files["btl/bg/bganm"]
            needed = M.animation(raw, M.u16(raw, 2 * move))["pictures"]
            if number in seen or not any(own.get(("background", n)) and own["background", n][0] for n in needed):   # its picture belongs to another chapter
                continue
            seen[number] = part
    for number, part in sorted(seen.items()):
        yield Picture(f"background{number:02d}", ", ".join(used.get(number, [])[:2]), f"Battle backgrounds, {part.dump}" if len(game.dumps) > 1 else "Battle backgrounds",
                      lambda p=part, n=number: Image.frombytes("RGBA", (240, 152), M.background(p.phone, n)))


def _files(game, wanted, group):
    for (_kind, file), entries in sorted((k, v) for k, v in _found(game).items() if k[0] == "file" and wanted(k[1])):
        for k, (_part, pieces, _parts, _same) in enumerate(entries):
            yield Picture(file.replace("/", "_").rsplit(".", 1)[0] + chr(97 + k) * bool(k), file.rsplit("/", 1)[-1], group, lambda p=pieces: draw(p))


def _interface(game):
    yield from _files(game, lambda f: not f.startswith(("ply/", "wld/bmp/")), "Menus, titles and other pictures")
