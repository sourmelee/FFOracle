"""Final Fantasy VIII for PlayStation (USA), one disc or up to all four: what the shared pages ask of a game.

Everything but the fields, the films and the ending is the same on the four discs, so the fields of all loaded discs stand in one list. The readers are FFSentinel's ``ff8_*.py``: the disc's own lists of files, the kernel's tables, the monsters and battles, the fields with their scripts,
painted pictures, walking ground and figures. Places are painted pictures with a ground of triangles under them and figures of polygons on it. No Tk.
"""
from __future__ import annotations

import re
from collections import OrderedDict
from functools import cached_property
from pathlib import Path
from typing import Dict, List, Optional

from PIL import Image

from ..ffsentinel import tool
from ..rom_common import story_points

KEY = "ff8-psx"
LABELS = {KEY: "PlayStation"}
SQUARE = 16                                # dots a square of the marks on a map
WORLD = 1000                               # the number this page gives the world map
LAND = 8                                   # dots for a block of the world (2,048 of its own measure)
# The states of the world, each by the word of switches the game makes of it (FFSentinel's ``ff8_world.STATES``), with the progress of the story at which the scripts set it.
WORLD_STATES = ((0x11D, "new game (state 0 of the world)"), (0x10D, "progress 482: the Missile Base is gone"), (0x101, "progress 570: Balamb Garden and Galbadia Garden have left"),
                (0x100, "progress 1750: Esthar is on the map"), (0x180, "progress 2562: other monsters in the east"))
GOING = {0x80: "on foot", 0x84: "in a vehicle of the second group"}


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
    map_layers = {"figures": "People as figures", "particles": "Particles", "floor": "Floor"}

    def __init__(self, paths, version: str = "USA"):
        paths = [str(paths)] if isinstance(paths, (str, Path)) else [str(p) for p in paths]
        self.path, self.disc = paths[0], tool("ff8_psx").Game(paths)
        self.discs = tuple(self.disc.discs)
        self.version = f"PlayStation, {version}, disc{'s' * (len(self.discs) > 1)} {', '.join(map(str, self.discs))}"
        self._images, self._objects = {}, {}
        self.bodies = OrderedDict()            # figures with their picture memory, those used last (``pictures.Body``)
        self.cast = {}                         # the shared bodies of the fields

    @property
    def fingerprint(self) -> str:
        return f"ff8psx-1:{self.discs}:{len(self.disc.files)}:{self.disc.files.get('root/128')}"

    # ----------------------------------------------------------- readers
    @cached_property
    def tables(self):
        from .tables import Ff8Tables
        return Ff8Tables(self)

    @cached_property
    def kernel(self):
        return tool("ff8_tables").Tables(self.disc)

    @cached_property
    def menus(self):
        """The file of the menus and the tables of their programs (FFSentinel's ``ff8_menu``)."""
        return tool("ff8_menu").Menus(self.disc)

    @cached_property
    def place_names(self) -> list:
        return self.menus.places()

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

    def leads_to(self, number: int) -> Optional[int]:
        """The map a field's number leads to: numbers below 72 are places of the world map; None when the field is not on a loaded disc."""
        return WORLD if 0 <= number < 72 else self.field_numbers.get(number)

    def place(self, number: int) -> str:
        if number == WORLD:
            return "The world"
        f = self.fields.get(number)
        if f is None:
            return ""
        named = self.menus.places_named(f)                       # the place its scripts name for the menu and the save, where they do
        return f"{one_line(self.place_names[named[0]])} ({f.name})" if named else f.name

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
            return list(WORLD_STATES)
        asked, _given = tool("ff8_scene").progress_of(self.fields[number])
        shown = ("entity", "model", "at", "facing", "shown", "motion")
        return story_points(asked, lambda n: [tuple(e.get(k) for k in shown) for e in self.people(number, n) if "at" in e])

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
            if number == WORLD:
                self._objects[key] = self._on_world(found, state or WORLD_STATES[0][0])
                return self._objects[key]
            f = self.fields[number]
            try:
                figures = tool("ff8_figures").Figures(self.disc, number).entries
            except Exception:
                figures = []
            for w in f.ways():
                (a, b), to = w["line"], self.leads_to(w["field"])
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

    @cached_property
    def world_file(self):
        """The world map's own file: scripts, texts, what one meets, draw points."""
        return tool("ff8_world").Own(self.disc)

    @cached_property
    def walkers(self):
        """The figures with bones that go about the world."""
        return tool("ff8_world").Walkers(self.disc)

    @cached_property
    def world_ways(self) -> list:
        """The main program's 72 ways into fields: (across, down, triangle, field number, facing)."""
        return self.world_file.fields()

    @cached_property
    def way_names(self) -> list:
        return [self.text(t) for t in self.world_file.texts(31)] + [""]

    @cached_property
    def _land(self):
        return tool("ff8_world").Land(self.disc, 0)

    def _on_world(self, found: dict, word: int) -> dict:
        """The marks of the world in a state: the doorways into fields (part 7 of the world's own file, with the main program's list of ways) and the draw points that count."""
        world = tool("ff8_world")
        own, land = self.world_file, self._land
        other, state = land.swap(word), {v: k for k, v in world.STATES.items()}[word]
        at = lambda segment, across, down: {"x": round(((segment % 32) * 4 + across) * LAND / SQUARE - .5, 1), "y": round(((segment // 32) * 4 + down) * LAND / SQUARE - .5, 1)}
        fields, names, ways = self.world_ways, self.way_names, {}
        for w in own.ways():
            ways.setdefault((w["segment"], w["way"], w["progress"], tuple(w["where"])), []).append(w["going"])
        for (segment, way, progress, where), going in ways.items():
            doors = land.middles(other.get(segment, segment), 8)
            for word_, n in where:                          # the place within the segment that the script asks for
                doors = [d for d in doors if (word_ == 0xFF0F and d[0] * 2048 < n) or (word_ == 0xFF11 and d[0] * 2048 > n) or (word_ == 0xFF10 and d[1] * 2048 < n)
                         or (word_ == 0xFF12 and d[1] * 2048 > n) or word_ not in (0xFF0F, 0xFF10, 0xFF11, 0xFF12)]
            place = at(segment, sum(d[0] for d in doors) / len(doors), sum(d[1] for d in doors) / len(doors)) if doors else {**at(segment, 2, 2), "nowhere": True}
            field = fields[way][3]
            exit_ = {**place, "to": field, "way": way, "name": names[way], "progress": progress, "going": going, "arrive": tuple(fields[way][:2]), "facing": fields[way][4]}
            if field in self.field_numbers:
                exit_["map"] = self.field_numbers[field]
            found["exits"].append(exit_)
        spans, places = own.things()
        stand = {}                                               # (kind, place) -> the scripts of part 9 that put it there
        for i, span in enumerate(spans):
            for kind, place in span["things"]:
                stand.setdefault((kind, None if kind in (1, 0x40, 0x41) else place), []).append((i, span["progress"]))      # the airship and the Garden stand where they were left
        for (kind, place), when in stand.items():
            if place is None or not any(places[place][:3]):      # it stands where the saved game says; place 0 is all zeros, for whoever one walks as
                spot = {"x": 0, "y": 0, "nowhere": True}
            else:
                across, _height, down, _turn, _more = places[place]
                spot = {"x": round((across + 0x20000) % 0x40000 / 2048 * LAND / SQUARE - .5, 1), "y": round((0x18000 - down) % 0x30000 / 2048 * LAND / SQUARE - .5, 1)}
            found["people"].append({**spot, "kind": kind, "when": [progress for _i, progress in when], "script": (1, 9, when[0][0])})
        draws, magic, n, middles = own.draws(), own.magic(), 128, {}
        for group, records in enumerate(draws):
            for block, polygon, _fourth in records:
                segment, k = (block // 128 >> 2) * 32 + (block % 128 >> 2), (block // 128 & 3) * 4 + (block % 128 & 3)
                if group in own.draw_lists(state):
                    if segment not in middles:
                        middles[segment] = {(m[2], m[3]): m for m in land.middles(other.get(segment, segment))}
                    m = middles[segment].get((k, polygon))
                    spell, fills, rich = magic[n]
                    what = f"draw point {n}: {self.kernel.row('magic', spell)['name']}" + (", fills again" if fills else "") + (", rich" if rich else "")
                    found["chests"].append({**(at(segment, m[0], m[1]) if m else {**at(segment, 2, 2), "nowhere": True}), "what": what})
                n += 1
        return found

    def text(self, raw: bytes) -> str:
        return tool("ff8_psx").letters(raw, self.disc.words)

    def particles(self, number: int, state=None) -> tuple:
        """(reader of the field's particles or ``None``, the sources that burn on entering: number -> place of a figure, or ``None`` for their own)."""
        try:
            found = tool("ff8_particles").Particles(self.disc, number, self.fields[number])
        except (ValueError, KeyError, IndexError):
            return None, {}
        if found.sheet is None:
            return None, {}
        scene = tool("ff8_scene")
        return found, scene.sources(self.fields[number], scene.at_progress(state) if state else None)

    def _sparks(self, number: int, state=None) -> list:
        """The particles of a field two seconds after it is first shown, as dots with their depth: of the sources that burn on entering, or, where none does, of those its scripts switch on later."""
        show = self._show(number, state)
        if show is None:
            return []
        for _frame in range(60):
            show.step()
        return show.dots(self.fields[number].views()[0])

    def _show(self, number: int, state=None):
        """The particles of a field in flight as it is first shown, or ``None``."""
        found, on = self.particles(number, state)
        if found is None or not self.fields[number].views():
            return None
        on = on or {n & 15: None for _i, what, n in found.switches() if n is not None and what != "off"}
        show = tool("ff8_particles").Show(found, tool("ff8_field").chance(self.disc)[0], on)
        show.before()
        return show

    map_rate = 30                             # rounds of a field in a second

    def map_moves(self, number: int) -> str:
        """What moves in the picture of a field: its particles, where it has a sheet of them."""
        if number == WORLD:
            return ""
        if ("moves", number) not in self._objects:
            found = self.particles(number)[0]
            self._objects["moves", number] = f"{sum(s.used for s in found.sources)} source(s) of particles" if found is not None and self.fields[number].views() else ""
        return self._objects["moves", number]

    def map_motion(self, number: int, layers=(), state=None):
        """The picture of a field, round by round, with its particles in flight from the moment it is first shown: ``layers`` and ``state`` as for ``map_image``."""
        layers = tuple(name for name in layers if name != "particles")
        show, view = self._show(number, state), self.fields[number].views()[0]
        back, still, (left, top) = self._background(number), {}, self.corner(number)
        image = self.map_image(number, layers, state)[0].convert("RGB")
        if "figures" in layers:
            scene = tool("ff8_scene")
            for at, dot in scene.figures(self.disc, number, kept=scene.at_progress(state) if state else None)[0].items():
                still[at] = [(dot[0], *at, *dot[1:])]
        w, h = image.size
        while True:
            show.step()
            out = image.copy()
            for (x, y), colour in back.touched(show.dots(view), still).items():
                x, y = x - left, y - top
                if 0 <= x < w and 0 <= y < h and (image.getpixel((x, y)) != (0, 255, 0) or "floor" not in layers):
                    out.putpixel((x, y), colour)
            yield out

    def map_image(self, number: int, layers=(), state=None):
        """(image, dots a square). ``layers``: names of ``map_layers`` to draw into the picture: the figures where their scripts put them on entering,
        among the tiles by depth, with the first character of the cast at the first way in; the particles in flight; and the edges of the walking ground. ``state``: the progress
        of the story (``map_states``); it changes the picture only with the figures drawn."""
        layers = tuple(sorted(set(layers) & set(self.map_layers))) if number != WORLD else ()
        state = state if state and ({"figures", "particles"} & set(layers) or number == WORLD) else None
        key = (number, layers, state) if state else (number, layers) if layers else number
        if key not in self._images:
            image = Image.new("RGBA", (64, 64))
            back = self._background(number) if number != WORLD else None
            if number == WORLD:                    # the land from above, every polygon in its own picture
                world = tool("ff8_world")
                word = state or WORLD_STATES[0][0]
                image = canvas_image(*self._land.above(LAND, world.Pictures(self.disc, word), switches=word))
            if back is not None:
                sparks = self._sparks(number, state) if "particles" in layers else ()
                if "figures" in layers:
                    scene = tool("ff8_scene")
                    made = scene.scene(self.disc, number, ground="floor" in layers, kept=scene.at_progress(state) if state else None, more=sparks)[:3]
                else:
                    made = back.image(layer=sparks)[:3]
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
            return self._world_notes()
        f, scene = self.fields[number], tool("ff8_scene")
        kinds = [kind for kind, _first, _count in f.script.entities]
        called = self.numbers_of.get(number)
        on = self.disc.on.get(called, [self.discs[0]])
        out = [f"file {f.name}; the scripts call it field {'?' if called is None else called}; on disc{'s' * (len(on) > 1)} {', '.join(map(str, on))}",
               f"{kinds.count('figure')} figures, {kinds.count('line')} lines, {kinds.count('door')} doors and {kinds.count('background')} pieces of the picture in the script; "
               f"{len(f.texts)} texts, {len(f.ground()[0])} triangles of walking ground, {len(f.views())} view(s)"]
        asked, given = scene.progress_of(f)
        if asked or given:
            out.append("progress of the story: " + "; ".join(x for x in (f"compared with {', '.join(map(str, asked))}" if asked else "", f"set to {', '.join(map(str, given))}" if given else "") if x))
        songs = [n for n, fields in sorted(self.sound.loaded().items()) if number in fields]
        if songs:
            out.append("songs its scripts load: " + ", ".join(map(str, songs)))
        try:
            chances = f.chances()
        except Exception:
            chances = None
        sparks, burning = self.particles(number)
        if sparks is not None:
            switched = sorted({n & 15 for _i, what, n in sparks.switches() if n is not None and what != "off"})
            words = lambda ns: ", ".join(map(str, sorted(ns)))
            out.append(f"particles: {sum(s.used for s in sparks.sources)} source(s) of {sum(k.used for k in sparks.kinds)} kind(s); "
                       + (f"burning on entering: {words(burning)}" if burning else "none burns on entering")
                       + (f"; scripts switch on {words(switched)}" if switched else "; no script switches one on"))
        if chances:
            out += ["", f"Battles met by chance (rate {chances[0]}): " + ", ".join(str(b) for b in chances[1])]
        out += ["", "People are placed as their first two scripts place them on entering, at the point of the story chosen above the map (a new game at first); later scripts place more."]
        return out

    def _world_notes(self) -> List[str]:
        own = self.world_file
        regions, lists, chances, grounds = own.regions(), own.lists(), own.chances(), tool("ff8_world").GROUNDS
        out = ["The land from above: 768 segments, 32 across and 24 down, each of 16 blocks; every polygon painted with its own picture as the world map's program does it.",
               "The list Story holds the five states of the world (a number of the saved game), each from the progress at which a script sets it (482, 570 and 1750 are read; 2562 is that of the "
               "field that sets the last one): in each, other segments stand in for parts of the map.",
               "", "Exits are the doorways into fields, each with the span of the story's progress in which it is open; one whose polygons are not on the map in the chosen state "
               "is listed with no place. Chests are the draw points that count in the chosen state. People are the "
               "figures, vehicles and objects the world's part 9 puts there, each with its span of progress (from 11,000 on the numbers are the makers' own tests).",
               "", f"What one meets, by the region of the segment and the kind of ground one walks on (a battle's share of 256 is given; the chance is the list's, to which the game adds as one walks on):"]
        met = {}
        for region, kind, n in own.grounds():
            if kind not in (27, 28):                     # on these two kinds of ground the game never rolls
                met.setdefault(region, []).append((kind, n))
        for region in sorted(met):
            out.append(f"Region {region} ({sum(r == region for r in regions)} segments):")
            for kind, n in sorted(met[region]):
                chance, battles = lists[n]
                seen = []
                for b in dict.fromkeys(battles):
                    who = ", ".join(self.monsters[m["monster"]].name if m["monster"] in self.monsters else "?" for m in self.battles[b].monsters())
                    seen.append(f"{who} ({sum(c for c, x in zip(chances, battles) if x == b)} of 256)")
                out.append(f"    {grounds.get(kind, 'ground')} (ground {kind}), chance {chance}: " + "; ".join(seen))
        late = own.late()
        out += ["", "In state 4 of the world lists 80 to 83 give way to four others: " + "; ".join(
            ", ".join(dict.fromkeys(", ".join(self.monsters[m["monster"]].name if m["monster"] in self.monsters else "?" for m in self.battles[b].monsters()) for b in battles)) for _c, battles in late)]
        return out

    def line(self, kind: str, item: dict) -> str:
        """An object of a map in words."""
        if kind == "people" and "when" in item:                   # an object or figure of the world
            joined = []
            for lo, hi in item["when"]:                          # spans that follow each other make one
                if joined and joined[-1][1] == lo:
                    joined[-1][1] = hi
                else:
                    joined.append([lo, hi])
            where = "" if "nowhere" not in item else ", where the saved game has it"
            return f"{tool('ff8_world').KINDS[item['kind']]} (kind {item['kind']:X}h){where}: progress " + ", ".join(f"{lo} to {hi - 1}" for lo, hi in joined)
        if kind == "exits" and "way" in item:                     # a doorway of the world
            lo, hi = item["progress"]
            span = "" if (lo, hi) == (0, 0x10000) else f", progress {lo} and on" if hi == 0x10000 else f", progress {lo} to {hi - 1}"
            going = ", ".join(GOING.get(g, "any way of going" if g is None else f"vehicle {g:X}h") for g in item["going"])
            to = self.map_label(item["map"]) if "map" in item else f"field {item['to']}, which is on none of the loaded discs"
            return f"way {item['way']}{' ' + item['name'] if item['name'] else ''}: to {to}{span}; {going}"
        if kind == "exits":
            if item.get("map") == WORLD:                          # to one of the places where one comes out on the world
                return f"to the world, place {item['to']}"
            return f"to {self.map_label(item['map'])}" if "map" in item else f"to field {item['to']}, which is on none of the loaded discs"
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
        out["The world map"] = lambda: [f"[{i}] " + self.text(t).replace("{page}", "\n\n") for i, t in enumerate(self.world_file.texts(13))]
        out["Ways from the world into fields"] = lambda: [f"[{i}] {name}" for i, name in enumerate(self.way_names) if name]
        for name, table in kernel.tables.items():
            if any(x.get("text") for x in table["fields"]):
                out[name.replace("_", " ").capitalize()] = lambda n=name: [" | ".join(str(v) for k, v in kernel.row(n, i).items() if isinstance(v, str) and v) for i in range(kernel.tables[n]["count"])]
        menus, reader = self.menus, tool("ff8_menu")
        out["Menus"] = lambda: [f"[part {n}, list {k}, {i}] {t}" for n in (0, 1, 2) for k, texts in menus.lists(n).items() for i, t in enumerate(texts) if t]
        out["Information"] = lambda: [f"[{i}] {p['title'].strip()}\n{p['text']}" for i, p in enumerate(menus.pages())]
        out["SeeD tests"] = lambda: [f"[test {n + 1}] {q.replace('{page}', '')}\nright: {'Yes' if yes else 'No'}" for n, test in enumerate(menus.tests()) for q, yes in test]
        out["Tutorials and magazines"] = lambda: [f"[part {n}, {i}] {t}" for n in range(206) if menus.kind(n) == "texts" for i, t in enumerate(menus.texts(n)) if t]
        out["Refining"] = lambda: [f"[{k}, {i}] {row[0]}" for k in reader.REFINE for i, row in enumerate(menus.refine(k))]
        out["Places"] = lambda: [f"[{i}] {name}" for i, name in enumerate(self.place_names) if name.strip()]
        out["Monsters"] = lambda: [f"[{i}] {m.name}" for i, m in self.monsters.items()]
        return out

    # ---------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @staticmethod
    def picture_of(table: str, row) -> Optional[tuple]:
        """(gallery page, key) of the picture that belongs to a row of the Data Browser."""
        if table == "battles":
            return "backgrounds", f"ground{row.fields['scene']:03d}"
        if table == "characters" or table == "gfs":
            return "interface", f"{'character' if table == 'characters' else 'gf'}{row.id:02d}"
        if table == "cards":
            return "interface", f"card{row.id:03d}"
        if table == "refining" and "card" in row.fields:
            return "interface", f"card{row.fields['card']:03d}"
        return ("monsters", f"monster{row.id:03d}") if table == "monsters" else None

    # ------------------------------------------------------------- sound
    @cached_property
    def sound(self):
        return tool("ff8_sound").Sounds(self.disc)

    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, title, where, make}``; ``make()`` returns a MIDI file. Where a song is heard: the fields whose scripts load it by a fixed number, and the world map."""
        where = {n: [self.place(f) for f in fields if f in self.fields] for n, fields in self.sound.loaded().items()}
        for _file, n in self.sound.of_the_world():
            if n is not None and "the world map" not in where.setdefault(n, []):
                where[n].insert(0, "the world map")
        return [{"number": n, "name": f"song{n:02d}", "title": "", "where": list(dict.fromkeys(where.get(n, ()))), "make": song.midi} for n, (song, _bank) in self.sound.songs().items()]

    @cached_property
    def samples(self) -> List[dict]:
        """The waves every scene has, those of the songs and the sets of the fields' sounds as WAV; the game's sounds, which are short songs, as MIDI."""
        reader, sets = tool("ff8_sound"), [(f"set{number:03d}", bank) for number, bank in self.sound.banks().items()]
        sets += [(f"song{n:02d}", bank) for n, (_song, bank) in self.sound.songs().items() if bank]

        def made(wave):
            samples, loop = reader.wave(wave)
            return reader.wav(samples, loop=loop)
        out = [{"name": f"sample_{name}_{i:03d}", "make": lambda w=wave[0]: made(w)} for name, bank in sets for i, wave in bank.waves().items()]
        return out + [{"name": f"sound{i:03d}", "ext": ".mid", "make": lambda i=i, t=tracks: reader.S.midi(t, f"sound {i}")} for i, (tracks, _needs) in self.sound.sounds().items()]


def game_of(data, key: str) -> Optional[Ff8Game]:
    """The loaded discs of the edition as one game, shared by every view, or ``None``."""
    discs = [files for name, files in sorted(data.titles.items()) if name.split(":")[0] == key]
    if not discs:
        return None
    wanted = tuple(files.path for files in discs)
    kept = data.__dict__.get("_ff8_game")
    if kept is None or kept[0] != wanted:
        kept = data.__dict__["_ff8_game"] = wanted, Ff8Game(wanted, discs[0].version or "USA")
    return kept[1]
