"""Maps of Final Fantasy III for Nintendo DS: plans painted from the walking ground, with exits, figures, areas and boxes.

The game's own maps are models, which are not read yet; a plan shows where one can walk, what stops whom, and what the numbers on the
ground mean. Places are the game's units; an object's ``x`` and ``y`` are in squares of the plan (8 units on a map, 16 on a world). No Tk.
"""
from __future__ import annotations

from collections import defaultdict
from functools import cached_property
from typing import Dict, List, Optional

from PIL import Image, ImageDraw, ImageFont

from ..ffsentinel import tool

WORLDS = {"f01_01": "Floating Continent", "f02_01": "The Surface World under water", "f03_01": "Surface World", "f04_01": "Under the sea"}
#: the parchment maps that show each world as the story goes on
SHEETS = {"f01_01": range(4), "f02_01": range(4, 9), "f03_01": range(4, 9), "f04_01": (9,)}
OTHERS = {"s01_01": "A shop", "debug01": "A map of the makers", "new_talk_01": "Talks, unused", "d27_01": "no name, and nothing leads here"}
MARGIN = 6                                  # units about a plan
BACK, OPEN = (16, 18, 24), (34, 52, 88)
LOW, HIGH = (58, 66, 84), (196, 204, 214)   # floors from the lowest to the highest
STOPS = {2: (150, 156, 170), 3: (70, 140, 235), 4: (240, 150, 60), 5: (225, 185, 70), 6: (225, 80, 80), 7: (150, 90, 200)}
EXIT, HOP = (60, 200, 230), (120, 230, 120)
ZONES = {1: (90, 160, 90), 2: (190, 150, 60), 3: (180, 90, 90), 4: (110, 110, 200), 5: (170, 90, 170)}
FLOORS = {1: (104, 146, 84), 2: (48, 104, 62), 3: (196, 176, 112), 4: (142, 122, 104), 5: (62, 96, 156), 6: (120, 90, 120), 7: (84, 150, 186), 8: (96, 124, 70),
          9: (128, 110, 86), 10: (76, 120, 96), 11: (48, 78, 134), 12: (92, 104, 96)}
WHO = {0: "nobody (never open)", 1: "", 2: "only a party that is small", 4: "only a party of toads"}
INSIDE = ("jump_if_inside", "jump_unless_inside", "jump_if_inside_now", "jump_unless_inside_now")


class Plans:
    """What the Maps page asks of the game: ``Ff3NdsGame`` hands these on."""
    #: names of the choices next to *Draw*
    layers = {"zones": "battle zones", "floors": "kinds of floor", "names": "names of places"}
    kept = 6

    def __init__(self, game):
        self.reader = tool("ff3_nds_maps").Maps(game.reader)
        self._objects, self._images, self._grounds = {}, {}, {}

    # ------------------------------------------------------------ numbers
    @cached_property
    def numbers(self) -> Dict[str, int]:
        """File name -> number: that of its script file; two files share one, and get numbers of their own."""
        own = {name: self.reader.script(name).number for name in self.reader.names()}
        shared = {n for n in own.values() if list(own.values()).count(n) > 1}
        return {name: 9000 + i if n in shared else n for i, (name, n) in enumerate(own.items())}

    @cached_property
    def names(self) -> Dict[int, str]:
        worlds = [n for n in WORLDS if n in self.numbers]
        return {self.numbers[n]: n for n in (*worlds, *(n for n in self.numbers if n not in WORLDS))}

    def number_of(self, name: str) -> Optional[int]:
        """The number of the map an exit names; a square of a world is that world. ``t01_04#03`` is t01_04, told to be shop 3."""
        name = name.partition("#")[0]
        if self.reader.square(name):
            return self.numbers.get(f"{name[:3]}_01")
        return self.numbers.get(name)

    def place(self, number: int) -> str:
        name = self.names[number]
        if name in WORLDS:
            return WORLDS[name]
        said, own = self.reader.place(name)
        if said:
            said = " ".join(said.split())
            return f"{name}  {said if own else f'({said})'}"
        return f"{name}  {OTHERS.get(name, 'A shop' if name[0] == 's' else '')}".rstrip()

    # ------------------------------------------------------------- ground
    def squares(self, number: int) -> List[tuple]:
        """[(file name, x, z, ground)]: a map alone at 0, 0; the drawn squares of a world each with its middle."""
        if number not in self._grounds:
            name, maps = self.names[number], self.reader
            if name in WORLDS:
                columns, rows, _filled = maps.world(int(name[1:3]))
                found = []
                for c in range(columns):
                    for r in range(rows):
                        square = f"{name[:3]}_{c:x}{r:x}"
                        ground = maps.ground(square)
                        if ground is not None:
                            found.append((square, *maps.middle(square), ground))
            else:
                ground = maps.ground(name)
                found = [(name, 0.0, 0.0, ground)] if ground is not None else []
            if len(self._grounds) > 12:
                self._grounds.clear()
            self._grounds[number] = found
        return self._grounds[number]

    def _box(self, number) -> tuple:
        """(left, upper, right, lower) of a plan in units."""
        spots = []
        for _name, x, z, ground in self.squares(number):
            spots += [(x + ground.low[0], z + ground.low[2]), (x + ground.high[0], z + ground.high[2])]
        if spots and self.names[number] in WORLDS:          # the whole world, its open sea too
            name = self.names[number]
            columns, rows, _filled = self.reader.world(int(name[1:3]))
            (x1, z1), (x2, z2) = self.reader.middle(f"{name[:3]}_00"), self.reader.middle(f"{name[:3]}_{columns - 1:x}{rows - 1:x}")
            spots += [(x1 - 108, z1 - 96), (x2 + 108, z2 + 96)]
        if not spots:
            spots = [(f["x"], f["z"]) for f in self.reader.figures(self.names[number])] or [(0, 0)]
            spots += [(-60, -60), (60, 60)]
        return (min(p[0] for p in spots) - MARGIN, min(p[1] for p in spots) - MARGIN, max(p[0] for p in spots) + MARGIN, max(p[1] for p in spots) + MARGIN)

    def unit(self, number) -> tuple:
        """(units a square, dots a unit)."""
        if self.names[number] in WORLDS:
            return 16, 1
        left, upper, right, lower = self._box(number)
        return 8, 3 if max(right - left, lower - upper) <= 900 else 2

    def _spot(self, number, x, z) -> dict:
        square, (left, upper, _r, _b) = self.unit(number)[0], self._box(number)
        return {"x": round((x - left) / square - .5, 2), "y": round((z - upper) / square - .5, 2)}

    # ------------------------------------------------------------ objects
    def objects(self, number: int) -> dict:
        if number not in self._objects:
            self._objects[number] = {"exits": self._exits(number), "triggers": self._areas(number), "people": self._figures(number), "chests": self._boxes(number)}
        return self._objects[number]

    def _exits(self, number) -> List[dict]:
        out, name = [], self.names[number]
        for square, x, z, ground in self.squares(number) or [(name, 0, 0, None)]:
            parameters = self.reader.parameters(square) if name[0] in "dtf" else None
            if parameters is None:
                continue
            on = defaultdict(list)
            for corners, kind, _normal in ground.faces if ground else ():
                said = ground.says(ground.kinds[kind])
                if said["exit"] and not (said["hop"] and name in WORLDS):
                    on[said["exit"]] += [ground.corners[c] for c in corners]
            for i, e in enumerate(parameters["exits"], 1):
                if i not in on and (not e["to"] or name in WORLDS):          # the squares of a world hold copies of each other's lists
                    continue
                spots = on.get(i)
                item = {"exit": i, "to": e["to"], "at": e["exit"], "who": e["who"], "lock": e["lock"], "square": square if name in WORLDS else ""}
                if spots:
                    item.update(self._spot(number, x + sum(p[0] for p in spots) / len(spots), z + sum(p[2] for p in spots) / len(spots)))
                else:                                       # not on the ground: where one stands who comes in by it
                    item.update(self._spot(number, e["x"], e["z"]), scripts=True)
                target = self.number_of(e["to"]) if e["to"] else None
                if target is not None:
                    item["map"] = target
                out.append(item)
        return out

    @cached_property
    def _chests(self) -> Dict[tuple, tuple]:
        out = {}
        for name, figure, what, gil, flag, battle in self.reader.boxes():
            out.setdefault((name, figure), (what, gil, flag, battle))
        return out

    def _placed(self, figure) -> bool:
        return any((figure["x"], figure["y"], figure["z"]))

    def _figures(self, number) -> List[dict]:
        name, out = self.names[number], []
        for f in self.reader.figures(name):
            if f["name"] == "Logic" or (name, f["number"]) in self._chests:
                continue
            out.append({**self._spot(number, f["x"], f["z"]), "who": f["number"], "model": f["name"], "facing": f["turn"][1], **({} if self._placed(f) else {"nowhere": True})})
        return out

    def _boxes(self, number) -> List[dict]:
        name, out = self.names[number], []
        for f in self.reader.figures(name):
            found = self._chests.get((name, f["number"]))
            if found is None:
                continue
            what, gil, flag, battle = found
            out.append({**self._spot(number, f["x"], f["z"]), "who": f["number"], "gil" if gil else "number": what, "flag": flag, "battle": battle, **({} if self._placed(f) else {"nowhere": True})})
        return out

    def _areas(self, number) -> List[dict]:
        """The boxes that scripts ask about (is the leader inside?), and the scripts of figures nobody sees that have a place."""
        name, reader, out, seen = self.names[number], self.reader, [], set()
        script, square = reader.script(name), self.unit(number)[0]
        for who, *stages in script.entries:
            for at in stages:
                if at not in script.places:
                    continue
                for _place, op, words in script.part(at):
                    if reader.ops[op]["name"] not in INSIDE:
                        continue
                    x1, _y1, z1, x2, _y2, z2 = (v / 4096 for v in words[1:7])
                    x1, x2, z1, z2 = min(x1, x2), max(x1, x2), min(z1, z2), max(z1, z2)
                    if (who, x1, z1, x2, z2) in seen:
                        continue
                    seen.add((who, x1, z1, x2, z2))
                    first = self._spot(number, x1, z1)
                    out.append({"x": first["x"] + .5, "y": first["y"] + .5, "wide": max((x2 - x1) / square, .5), "high": max((z2 - z1) / square, .5), "who": who, "area": (x1, z1, x2, z2)})
        for f in reader.figures(name):
            if f["name"] == "Logic" and self._placed(f):
                out.append({**self._spot(number, f["x"], f["z"]), "who": f["number"]})
        return out

    # -------------------------------------------------------------- plan
    def image(self, number: int, layers=()):
        """(image, dots a square). The floor from low (dark) to high, a kind of colour for whom an edge stops; exits blue."""
        layers = tuple(sorted(set(layers) & set(self.layers)))
        units, scale = self.unit(number)
        key = (number, layers)
        if key not in self._images:
            if len(self._images) >= self.kept:
                self._images.pop(next(iter(self._images)))
            self._images[key] = self._paint(number, layers, scale)
        return self._images[key], units * scale

    def _paint(self, number, layers, scale) -> Image.Image:
        left, upper, right, lower = self._box(number)
        image = Image.new("RGBA", (max(int((right - left) * scale), 64), max(int((lower - upper) * scale), 64)), (*BACK, 255))
        draw, world = ImageDraw.Draw(image), self.names[number] in WORLDS
        floors, marks, edges = [], [], []
        for _square, x, z, ground in self.squares(number):
            said = [ground.says(bits) for bits in ground.kinds]
            spots = [((c[0] + x - left) * scale, (c[2] + z - upper) * scale) for c in ground.corners]
            for corners, kind, _normal in ground.faces:
                what, bits = said[kind], ground.kinds[kind]
                height = sum(ground.corners[c][1] for c in corners) / 3
                points = [spots[c] for c in corners]
                if what["floor"]:
                    floors.append((height, points, what))
                if what["exit"] and not (world and what["hop"]):
                    marks.append((points, EXIT))
                elif world and what["hop"]:
                    marks.append((points, HOP))
                stops = [k for k in STOPS if bits >> k & 1]
                if stops:
                    edges.append((points, STOPS[stops[-1] if stops[-1] != 7 or len(stops) == 1 else stops[-2]], stops[-1]))
        if world:                                           # squares without files of their own: the open sea, drawn darker
            name = self.names[number]
            columns, rows, filled = self.reader.world(int(name[1:3]))
            for i, kind in enumerate(filled):
                if kind:
                    x, z = self.reader.middle(f"{name[:3]}_{i // rows:x}{i % rows:x}")
                    draw.rectangle(((x - 108 - left) * scale, (z - 96 - upper) * scale, (x + 108 - left) * scale - 1, (z + 96 - upper) * scale - 1), fill=(*OPEN, 255))
        low, high = min((f[0] for f in floors), default=0), max((f[0] for f in floors), default=0)
        for height, points, what in sorted(floors, key=lambda f: f[0]):
            part = (height - low) / (high - low) if high - low > 1 else .4
            colour = tuple(int(a + (b - a) * part) for a, b in zip(LOW, HIGH))
            tint = ZONES.get(what["battles"]) if "zones" in layers else FLOORS.get(what["zone"]) if world or "floors" in layers else None
            if tint:
                colour = tuple(int(.8 * t + .2 * c) for t, c in zip(tint, colour))
            draw.polygon(points, fill=colour, outline=None if world else tuple(max(c - 14, 0) for c in colour))
        if not world:
            image, draw = self._dimmed(number, image, floors, edges + [(points, None, 0) for points, _colour in marks], scale)
        order = {7: 0, 2: 1, 3: 2, 5: 3, 4: 4, 6: 5}
        for points, colour, _kind in sorted(edges, key=lambda e: order[e[2]]):
            self._edge(draw, points, colour, 1 if world else 2)
        for points, colour in marks:
            self._edge(draw, points, colour, 2 if world else 4)
        if world and "names" in layers:
            self._write(draw, image, [(name, (x - left) * scale, (z - upper) * scale) for _flag, name, x, z in self.spots(number) if name])
        return image

    @staticmethod
    def _write(draw, image, names):
        """Names beside their places, each where no other name stands: above, below, or further off."""
        size, taken = max(12, image.width // 90), []
        try:
            font = ImageFont.load_default(size)
        except TypeError:                                   # an older Pillow has one size
            font = ImageFont.load_default()
        for _name, x, y in names:
            draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(255, 255, 255), outline=BACK)
        for name, x, y in names:
            _x, _y, wide, high = draw.textbbox((0, 0), name, font=font)
            x = min(max(x - wide / 2, 2), image.width - wide - 2)
            free = lambda t: all(x > b[2] or x + wide < b[0] or t > b[3] or t + high < b[1] for b in taken)
            tops = [y - high - 8, y + 8, y - 2 * high - 8, y + high + 8, y - 3 * high - 8, y + 2 * high + 8]
            top = next(filter(free, tops), tops[0])
            taken.append((x, top, x + wide, top + high))
            draw.text((x, top), name, fill=(255, 255, 255), font=font, stroke_width=2, stroke_fill=BACK)

    def spots(self, number) -> List[tuple]:
        """(flag, name or "", x, z) of the places that the parchment maps of a world mark, each once, in the world's own units."""
        out = {}
        for sheet in SHEETS.get(self.names[number], ()):
            for _n, _sign, x, z, flag, said in self.sheets[sheet][2]:
                out.setdefault(flag, (flag, said, x, z))
        return [out[f] for f in sorted(out)]

    @cached_property
    def sheets(self):
        return self.reader.spots()

    def _dimmed(self, number, image, floors, edges, scale):
        """The plan with everything darker that cannot be reached from where one comes in. Floors above each other are one floor to this."""
        name, (left, upper, _r, _b) = self.names[number], self._box(number)
        parameters = self.reader.parameters(name) if name[0] in "dt" else None
        starts = [(e["x"], e["z"]) for e in parameters["exits"] if e["to"]] if parameters else []
        if not starts:
            return image, ImageDraw.Draw(image)
        half = scale / 2                                    # two dots a unit
        wide, high = int(image.width / half) + 1, int(image.height / half) + 1
        open_ = Image.new("L", (wide, high), 0)
        draw = ImageDraw.Draw(open_)
        for _height, points, _what in floors:
            draw.polygon([(x / half, y / half) for x, y in points], fill=1)
        for points, _colour, kind in edges:
            if kind != 7:
                self._edge(draw, [(x / half, y / half) for x, y in points], 0, 1)
        free, todo = bytearray(open_.tobytes()), [int((z - upper) * 2) * wide + int((x - left) * 2) for x, z in starts if 0 <= (x - left) * 2 < wide and 0 <= (z - upper) * 2 < high]
        while todo:
            at = todo.pop()
            if free[at] != 1:
                continue
            row = at - at % wide
            first, last = at, at
            while first > row and free[first - 1] == 1:
                first -= 1
            while last < row + wide - 1 and free[last + 1] == 1:
                last += 1
            free[first:last + 1] = bytes([255]) * (last + 1 - first)
            for side in (-wide, wide):
                if 0 <= first + side < len(free):
                    line = free[first + side:last + side + 1]
                    k = line.find(1)
                    while k >= 0:
                        todo.append(first + side + k)
                        while k < len(line) and line[k] == 1:
                            k += 1
                        k = line.find(1, k)
        seen = Image.frombytes("L", (wide, high), bytes(free)).point(lambda v: 255 if v == 255 else 0)
        if not seen.getbbox():
            return image, ImageDraw.Draw(image)
        seen = seen.resize((int(wide * half), int(high * half)), Image.NEAREST).crop((0, 0, *image.size))
        dark = Image.blend(image, Image.new("RGBA", image.size, (*BACK, 255)), .72)
        dark.paste(image, (0, 0), seen)
        return dark, ImageDraw.Draw(dark)

    @staticmethod
    def _edge(draw, points, colour, wide):
        """A wall seen from above is a line between its two corners that lie furthest apart."""
        a, b = max(((p, q) for i, p in enumerate(points) for q in points[i + 1:]), key=lambda pq: (pq[0][0] - pq[1][0]) ** 2 + (pq[0][1] - pq[1][1]) ** 2)
        draw.line((*a, *b), fill=colour, width=wide)
