"""Maps of Final Fantasy IV for Nintendo DS: the game's own drawn maps with ways, figures, areas and boxes on them.

The maps themselves are models, which are not read yet. But 248 of them have a map on the touch screen, and that drawing lies in the game's own units, so
everything stands on it where it stands in the game. A map without one is a plan painted from the walking ground, like those of Final Fantasy III. An object's
``x`` and ``y`` are in squares of the picture. No Tk.
"""
from __future__ import annotations

from collections import namedtuple
from functools import cached_property
from typing import Dict, List, Optional

from PIL import Image, ImageDraw

from ..ff3nds.maps import BACK, HIGH, INSIDE, LOW, Plans as GroundPlans

WORLDS = {"f00": "The world", "f01": "The underworld", "f02": "The moon"}
DRAWN = {"f00": "field_00_00", "f01": "field_01_00", "f02": "field_02_00"}
WALL, LINE = 4, (214, 60, 60)              # the bit of a face that stops; the colour of its edge
ZONES = {0: (70, 150, 70), 1: (60, 110, 210), 2: (210, 160, 40), 3: (200, 70, 70), 4: (150, 80, 190)}
WALKED = (40, 120, 220)
MARGIN = 6

#: how a map's units become dots: where 0, 0 lies, dots a unit across and down, the picture's size, dots a square
Frame = namedtuple("Frame", "left upper across down wide high square")


class Plans(GroundPlans):
    layers = {"ground": "walking ground", "zones": "battle zones", "squares": "squares to walk"}

    def __init__(self, game):
        super().__init__(game)
        self.drawn = game.drawn
        self._frames: Dict[int, Frame] = {}

    # ------------------------------------------------------------ numbers
    @cached_property
    def names(self) -> Dict[int, str]:
        first = {"f": 0, "t": 1, "d": 2, "e": 3}
        return {self.numbers[n]: n for n in sorted(self.numbers, key=lambda n: (first.get(n[0], 4), n))}

    def number_of(self, name: str) -> Optional[int]:
        """The number of the map a way names; a square of a world is that world."""
        return self.numbers.get(name[:3] if self.reader.square(name) else name)

    def place(self, number: int) -> str:
        name = self.names[number]
        if name in WORLDS:
            return f"{name}  {WORLDS[name]}"
        said, own = self.reader.place(name)
        if said:
            return f"{name}  {said if own else f'({said})'}"
        return f"{name}  {'A scene' if name[0] == 'e' else 'A summon' if name[0] == 's' and name[1].isdigit() else 'A map of the makers' if name[0] in 'sx' else ''}".rstrip()

    # ----------------------------------------------------------- geometry
    def squares(self, number: int) -> List[tuple]:
        name, maps = self.names[number], self.reader
        if name not in WORLDS:
            return super().squares(number)
        if number not in self._grounds:
            columns, rows, _ = maps.world(int(name[1:3]))
            squares = [f"{name}_{c:x}{r:x}" for c in range(columns) for r in range(rows)]
            self._grounds[number] = [(s, *maps.middle(s), maps.ground(s)) for s in squares]
        return self._grounds[number]

    def _drawing(self, number) -> Optional[str]:
        """The name of the map's drawing, when it has one that can be painted."""
        name = self.names[number]
        name = DRAWN.get(name, name)
        return name if name in self.drawn.files and self.drawn.layers(name) else None

    def frame(self, number) -> Frame:
        if number not in self._frames:
            name = self._drawing(number)
            if name:                                        # a drawing spans 256 x 192 dots, shown larger by whole dots
                marks, zoom = self.drawn.marks(name), 8 if self.names[number] in WORLDS else 4
                (wide, high), (x, z) = marks["size"], marks["middle"]
                self._frames[number] = Frame(x + wide / 2, z + high / 2, 256 * zoom / wide, 192 * zoom / high, 256 * zoom, 192 * zoom, 4 * zoom)
            else:
                spots = [(c[0], c[2]) for _name, _x, _z, ground in self.squares(number) for c in ground.corners] or [(f["x"], f["z"]) for f in self.reader.figures(self.names[number])] or [(0, 0)]
                left, upper = (min(p[i] for p in spots) - MARGIN for i in (0, 1))
                right, lower = (max(p[i] for p in spots) + MARGIN for i in (0, 1))
                scale = 3 if max(right - left, lower - upper) <= 500 else 2 if max(right - left, lower - upper) <= 900 else 1
                self._frames[number] = Frame(-left, -upper, scale, scale, max(int((right - left) * scale), 64), max(int((lower - upper) * scale), 64), 8 * scale)
        return self._frames[number]

    def _dot(self, frame, x, z) -> tuple:
        return (x + frame.left) * frame.across, (z + frame.upper) * frame.down

    def _spot(self, number, x, z) -> dict:
        frame = self.frame(number)
        across, down = self._dot(frame, x, z)
        return {"x": round(across / frame.square - .5, 2), "y": round(down / frame.square - .5, 2)}

    def _field(self, number, corners) -> dict:
        """A box between two corners: its upper left square and how far it reaches."""
        frame = self.frame(number)
        (x1, _y1, z1), (x2, _y2, z2) = corners
        a, b = self._dot(frame, min(x1, x2), min(z1, z2)), self._dot(frame, max(x1, x2), max(z1, z2))
        return {"x": round(a[0] / frame.square, 2), "y": round(a[1] / frame.square, 2), "wide": max(round((b[0] - a[0]) / frame.square, 2), .5), "high": max(round((b[1] - a[1]) / frame.square, 2), .5)}

    # ------------------------------------------------------------ objects
    def _exits(self, number) -> List[dict]:
        out, seen = [], set()
        for way in self.reader.ways(self.names[number]):
            key = (way["name"], way["to"], way["corners"])
            if not way["reached"] or key in seen:           # older versions of a map's scripts lay down ways that nothing comes to
                continue
            seen.add(key)
            corners = [[v / 4096 for v in c] for c in way["corners"]]
            target = self.number_of(way["to"])
            out.append({**self._field(number, corners), "way": way["name"], "to": way["to"], "closed": way["closed"], "at": tuple(round(way[k] / 4096) for k in "xz"), **({} if target is None else {"map": target})})
        return out

    def _areas(self, number) -> List[dict]:
        name, reader, out, seen = self.names[number], self.reader, [], set()
        script = reader.script(name)
        for who, *stages in script.entries:
            for at in stages:
                if at not in script.places:
                    continue
                for _place, op, words in script.part(at):
                    if reader.ops[op]["name"] not in INSIDE:
                        continue
                    box = tuple(v / 4096 for v in words[1:7])
                    if (who, box) not in seen:
                        seen.add((who, box))
                        out.append({**self._field(number, (box[:3], box[3:])), "who": who, "area": (min(box[0], box[3]), min(box[2], box[5]), max(box[0], box[3]), max(box[2], box[5]))})
        for f in reader.figures(name):
            if f["name"] == "Logic" and self._placed(f):
                out.append({**self._spot(number, f["x"], f["z"]), "who": f["number"]})
        return out

    def spots(self, _number) -> List[tuple]:
        return []                                           # the names of places stand with the ways

    # ------------------------------------------------------------ picture
    def image(self, number: int, layers=()):
        """(image, dots a square)."""
        layers = tuple(sorted(set(layers) & set(self.layers)))
        key = (number, layers)
        if key not in self._images:
            if len(self._images) >= self.kept:
                self._images.pop(next(iter(self._images)))
            self._images[key] = self._made(number, layers)
        return self._images[key], self.frame(number).square

    def _made(self, number, layers) -> Image.Image:
        frame, name = self.frame(number), self._drawing(number)
        if name:
            wide, high, dots = self.drawn.paint(name, marks=False)
            image = Image.frombytes("RGBA", (wide, high), bytes(dots)).crop((0, 0, 256, 192)).resize((frame.wide, frame.high), Image.NEAREST)
            faces = self._faces(number, frame) if {"ground", "zones"} & set(layers) else []
        else:
            image, faces = Image.new("RGBA", (frame.wide, frame.high), (*BACK, 255)), self._faces(number, frame)
            self._floors(ImageDraw.Draw(image), faces)
        if "zones" in layers:
            image = self._tinted(image, [(points, ZONES[said["zone"]]) for points, _height, said, _wall in faces if said["floor"] and said["zone"] in self._fought(number)])
        if "squares" in layers and name:
            grid = self.drawn.squares(name)
            step = frame.wide / 32
            cells = [(i % 32 * step, i // 32 * step) for i, on in enumerate(grid or ()) if on]
            image = self._tinted(image, [([(x, y), (x + step - 1, y), (x + step - 1, y + step - 1), (x, y + step - 1)], WALKED) for x, y in cells])
        if "ground" in layers or not name:
            draw = ImageDraw.Draw(image)
            for points, _height, _said, wall in faces:
                if wall:
                    self._edge(draw, points, LINE if name else (150, 156, 170), 1 if self.names[number] in WORLDS else 2)
        return image

    def _faces(self, number, frame) -> List[tuple]:
        """[(corners in dots, height, what the ground says, whether it stops)]."""
        out = []
        for _square, x, z, ground in self.squares(number):
            said = [ground.says(bits) for bits in ground.kinds]
            dots = [self._dot(frame, c[0] + x, c[2] + z) for c in ground.corners]
            out += [([dots[c] for c in corners], sum(ground.corners[c][1] for c in corners) / 3, said[kind], bool(ground.kinds[kind] & WALL)) for corners, kind, _normal in ground.faces]
        return out

    def _fought(self, number) -> set:
        """The zones of a map in which battles are met; of a world all."""
        name = self.names[number]
        if name in WORLDS:
            return set(ZONES)
        p = self.reader.parameters(name)
        return {i for i, zone in enumerate(p["battles"]) if any(b != -1 for b in zone)} if p else set()

    @staticmethod
    def _floors(draw, faces):
        floors = sorted(((height, points) for points, height, said, _wall in faces if said["floor"]), key=lambda f: f[0])
        low, high = (floors[0][0], floors[-1][0]) if floors else (0, 0)
        for height, points in floors:
            part = (height - low) / (high - low) if high - low > 1 else .4
            colour = tuple(int(a + (b - a) * part) for a, b in zip(LOW, HIGH))
            draw.polygon(points, fill=colour, outline=tuple(max(c - 14, 0) for c in colour))

    @staticmethod
    def _tinted(image, parts) -> Image.Image:
        """Faces laid over a picture in half their colour."""
        cover = Image.new("RGBA", image.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(cover)
        for points, colour in parts:
            draw.polygon(points, fill=(*colour, 120))
        return Image.alpha_composite(image, cover)
