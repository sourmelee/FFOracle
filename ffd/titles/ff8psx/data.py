"""Final Fantasy VIII for PlayStation, the first disc (USA): what the shared pages ask of a game.

The readers are FFSentinel's ``ff8_*.py``: the disc's own lists of files, the kernel's tables, the monsters and battles, the fields with their scripts,
painted pictures, walking ground and figures. Places are painted pictures with a ground of triangles under them and figures of polygons on it. No Tk.
"""
from __future__ import annotations

import re
from functools import cached_property
from typing import Dict, List, Optional

from PIL import Image

from ..ffsentinel import tool

KEY = "ff8-psx"
LABELS = {KEY: "PlayStation"}
SQUARE = 16                                # dots a square of the marks on a map
WORLD = 1000                               # the number this page gives the world map
LAND = 8                                   # dots for a block of the world (2,048 of its own measure)


def one_line(text: str) -> str:
    return re.sub(r"\s*\n\s*", " / ", text.replace("{page}", " // ")).strip()


def canvas_image(w, h, rgba) -> Image.Image:
    return Image.frombytes("RGBA", (w, h), bytes(rgba))


class Ff8Game:
    key = KEY
    worlds = 1
    world_numbers = (WORLD,)
    world_scale = "1/256 of its"
    chest_table = "fields"
    kept = 6                               # map pictures in memory
    #: what the Maps page can draw into a field's picture, beside its marks (``map_image(number, layers)``)
    map_layers = {"figures": "People as figures", "floor": "Floor"}

    def __init__(self, path, version: str = "USA"):
        self.path, self.disc, self.version = str(path), tool("ff8_psx").Disc(str(path)), f"PlayStation, {version}"
        self._images, self._objects = {}, {}

    @property
    def fingerprint(self) -> str:
        return f"ff8psx-1:{len(self.disc.files)}:{self.disc.files.get('root/128')}"

    # ----------------------------------------------------------- readers
    @cached_property
    def tables(self):
        from .tables import Ff8Tables
        return Ff8Tables(self)

    @cached_property
    def kernel(self):
        return tool("ff8_tables").Tables(self.disc)

    @cached_property
    def monsters(self) -> Dict[int, object]:
        return dict(tool("ff8_monsters").monsters(self.disc))

    @cached_property
    def battles(self) -> list:
        return tool("ff8_battles").battles(self.disc)

    @cached_property
    def fields(self) -> Dict[int, object]:
        """The fields of the disc that have a script: which of the disc's fields -> reader."""
        return {f.number: f for f in tool("ff8_field").fields(self.disc) if not f.empty and f.script is not None}

    @cached_property
    def field_numbers(self) -> Dict[int, int]:
        """The number the scripts use for a field -> which of the disc's fields it is."""
        return {n: i for n, i in tool("ff8_field").numbers(self.disc).items() if i in self.fields}

    @cached_property
    def numbers_of(self) -> Dict[int, int]:
        out = {}
        for n, i in self.field_numbers.items():
            out.setdefault(i, n)
        return out

    @cached_property
    def map_numbers(self) -> tuple:
        return (WORLD, *self.fields)

    def place(self, number: int) -> str:
        if number == WORLD:
            return "The world"
        f = self.fields.get(number)
        return f.name if f else ""

    def map_label(self, number: int) -> str:
        return self.place(number) if number == WORLD else f"{number}  {self.place(number)}"

    # -------------------------------------------------------------- maps
    def _background(self, number):
        try:
            return tool("ff8_background").Background(self.disc, number)
        except (ValueError, KeyError, IndexError):
            return None

    def corner(self, number: int) -> tuple:
        """The left upper corner of a field's picture, from its middle."""
        if ("corner", number) not in self._objects:
            back = self._background(number)
            tiles = [t for t in back.tiles if t["page_word"] & 0x10] if back else []
            self._objects["corner", number] = (min(t["x"] for t in tiles), min(t["y"] for t in tiles)) if tiles else (0, 0)
        return self._objects["corner", number]

    def _on_picture(self, number, at) -> dict:
        """Where a place of the field lies, in squares of the picture."""
        f = self.fields[number]
        views = f.views()
        seen = f.see(views[0], at) if views else None
        (x, y), (x0, y0) = (seen[:2] if seen else (0, 0)), self.corner(number)
        return {"x": round((x - x0) / SQUARE - .5, 1), "y": round((y - y0) / SQUARE - .5, 1), **({} if seen else {"nowhere": True})}

    def map_states(self, number: int) -> list:
        """The points of the story a field can be shown at: (progress, label), the start first, then every number its scripts compare the progress with."""
        if number == WORLD:
            return []
        asked, _given = tool("ff8_scene").progress_of(self.fields[number])
        return [(0, "new game (progress 0)")] + [(n, f"progress {n}") for n in asked if n]

    def people(self, number: int, state=None) -> list:
        """The figures of a field as its scripts place them on entering, in a new game or with the progress of the story at ``state`` (FFSentinel's ``ff8_scene.entering``)."""
        scene, f = tool("ff8_scene"), self.fields[number]
        ground = f.ground()[0]
        out = []
        for e in scene.entering(f, scene.at_progress(state) if state else None):
            if "at" in e:
                x, y, z = e["at"]
                if z is None:
                    z = scene.height(ground[e["triangle"]], x, y) if 0 <= e["triangle"] < len(ground) else 0
                e = {**e, "at": (x, y, z)}
            out.append(e)
        return out

    def objects(self, number: int, state=None) -> dict:
        key = (number, state) if state else number
        if key not in self._objects:
            found = {"exits": [], "triggers": [], "people": [], "chests": []}
            if number == WORLD:                    # what stands on the world is not read yet
                self._objects[key] = found
                return found
            f = self.fields[number]
            try:
                figures = tool("ff8_figures").Figures(self.disc, number).entries
            except Exception:
                figures = []
            for w in f.ways():
                (a, b), to = w["line"], self.field_numbers.get(w["field"])
                exit_ = {**self._on_picture(number, [(p + q) / 2 for p, q in zip(a, b)]), "to": w["field"], "arrive": tuple(w["arrival"][:2]), "facing": w["facing"]}
                if to is not None:
                    exit_["map"] = to
                found["exits"].append(exit_)
            for i, d in enumerate(f.doors()):
                if isinstance(d, dict) and d.get("door", 255) != 255:
                    found["triggers"].append({**self._on_picture(number, [(p + q) / 2 for p, q in zip(*d["line"])]), "door": d["door"]})
            for e in self.people(number, state):
                if "at" in e and "model" in e:
                    name = figures[e["model"]]["name"] if 0 <= e["model"] < len(figures) else ""
                    found["people"].append({**self._on_picture(number, e["at"]), "who": e["entity"], "name": name, "figure": e["model"], "facing": e.get("facing"), "shown": e.get("shown", True)})
            self._objects[key] = found
        return self._objects[key]

    def map_image(self, number: int, layers=(), state=None):
        """(image, dots a square). ``layers``: names of ``map_layers`` to draw into the picture: the figures where their scripts put them on entering,
        among the tiles by depth, with the first member of the cast at the first way in; and the edges of the walking ground. ``state``: the progress
        of the story (``map_states``); it changes the picture only with the figures drawn."""
        layers = tuple(sorted(set(layers) & set(self.map_layers))) if number != WORLD else ()
        state = state if state and "figures" in layers else None
        key = (number, layers, state) if state else (number, layers) if layers else number
        if key not in self._images:
            image = Image.new("RGBA", (64, 64))
            back = self._background(number) if number != WORLD else None
            if number == WORLD:                    # the land from above, every polygon in its own picture
                world = tool("ff8_world")
                image = canvas_image(*world.Land(self.disc, 0).above(LAND, world.Pictures(self.disc)))
            if back is not None:
                if "figures" in layers:
                    scene = tool("ff8_scene")
                    made = scene.scene(self.disc, number, ground="floor" in layers, kept=scene.at_progress(state) if state else None)[:3]
                else:
                    made = back.image()[:3]
                    if "floor" in layers and made[0]:
                        made = self._with_floor(number, back, *made)
                if made[0]:
                    image = canvas_image(*made)
            if len(self._images) >= self.kept:
                self._images.pop(next(iter(self._images)))
            self._images[key] = image
        return self._images[key], SQUARE

    def _with_floor(self, number, back, w, h, rgba):
        f, (x0, y0) = self.fields[number], self.corner(number)
        views, out = f.views(), bytearray(rgba)
        for t in f.ground()[0] if views else ():
            q = [f.see(views[0], k[:3]) for k in t]
            if None in q:
                continue
            for (ax, ay, _a), (bx, by, _b) in ((q[0], q[1]), (q[1], q[2]), (q[2], q[0])):
                n = int(max(abs(bx - ax), abs(by - ay))) + 1
                for i in range(n + 1 if n < 4000 else 0):
                    x, y = int(ax + (bx - ax) * i / n) - x0, int(ay + (by - ay) * i / n) - y0
                    if 0 <= x < w and 0 <= y < h:
                        out[4 * (y * w + x):4 * (y * w + x) + 4] = b"\0\xff\0\xff"
        return w, h, bytes(out)

    def notes(self, number: int) -> List[str]:
        if number == WORLD:
            return ["The land from above: 768 segments, 32 across and 24 down, each of 16 blocks; 517,639 polygons, each painted with its own picture as the world map's program does it.",
                    "", "An area in the east stays empty: the program lays other pictures there, which are not read yet. What stands on the world, its scripts and what one meets there are not read yet either."]
        f, scene = self.fields[number], tool("ff8_scene")
        kinds = [kind for kind, _first, _count in f.script.entities]
        out = [f"file {f.name}; the scripts call it field {self.numbers_of.get(number, '?')}",
               f"{kinds.count('figure')} figures, {kinds.count('line')} lines, {kinds.count('door')} doors and {kinds.count('background')} pieces of the picture in the script; "
               f"{len(f.texts)} texts, {len(f.ground()[0])} triangles of walking ground, {len(f.views())} view(s)"]
        asked, given = scene.progress_of(f)
        if asked or given:
            out.append("progress of the story: " + "; ".join(x for x in (f"compared with {', '.join(map(str, asked))}" if asked else "", f"set to {', '.join(map(str, given))}" if given else "") if x))
        try:
            chances = f.chances()
        except Exception:
            chances = None
        if chances:
            out += ["", f"Battles met by chance (rate {chances[0]}): " + ", ".join(str(b) for b in chances[1])]
        out += ["", "People are placed as their first two scripts place them on entering, at the point of the story chosen above the map (a new game at first); later scripts place more."]
        return out

    def line(self, kind: str, item: dict) -> str:
        """An object of a map in words."""
        if kind == "exits":
            return f"to {self.map_label(item['map'])}" if "map" in item else f"to field {item['to']}, which is not on this disc"
        if kind == "triggers":
            return f"door {item['door']}"
        if kind == "people":
            return f"entity {item['who']} {item['name']}, model {item['figure']}" + ("" if item["shown"] else ", not seen at first")
        return item.get("what", "")

    @staticmethod
    def starts(item: dict, summary: str) -> bool:
        """Whether the event with this title belongs to an object of a map, for the jump to Script Tools."""
        return "who" in item and summary.startswith(f"entity {item['who']} ")

    # ------------------------------------------------------------- texts
    def texts(self) -> Dict[str, object]:
        """Label -> maker of a list of texts."""
        kernel = self.kernel
        out = {"Dialogue of the fields": lambda: [f"[{f.name} {i}] " + t.replace("{page}", "\n\n") for f in self.fields.values() for i, t in enumerate(f.texts)]}
        for name, table in kernel.tables.items():
            if any(x.get("text") for x in table["fields"]):
                out[name.replace("_", " ").capitalize()] = lambda n=name: [" | ".join(str(v) for k, v in kernel.row(n, i).items() if isinstance(v, str) and v) for i in range(kernel.tables[n]["count"])]
        out["Monsters"] = lambda: [f"[{i}] {m.name}" for i, m in self.monsters.items()]
        return out

    # ---------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @staticmethod
    def picture_of(table: str, row) -> Optional[tuple]:
        return None

    songs: List[dict] = []
    samples: List[dict] = []


def game_of(data, key: str) -> Optional[Ff8Game]:
    """The loaded game of the edition, shared by every view, or ``None``."""
    files = data.titles.get(key)
    if files is None:
        return None
    if getattr(files, "game", None) is None:
        files.game = Ff8Game(files.path, re.sub(r", disc 1$", "", files.version or "USA"))
    return files.game
