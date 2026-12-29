"""Final Fantasy IX for PlayStation (USA), one disc or up to all four: what the shared pages ask of a game.

Each disc has fields, battles and scripts of the world of its own; what several discs have is the same on all, so the loaded discs stand as one. The readers are
FFSentinel's ``ff9_*.py``: archives, the tables of the programs, the script language, painted pictures in layers with walking ground, bodies with bones, the world map
as blocks of polygons. Places are painted pictures with a ground of triangles under them and figures of polygons among their layers. No Tk.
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

KEY = "ff9-psx"
LABELS = {KEY: "PlayStation"}
SQUARE = 16                                # dots a square of the marks on a map
WORLD = 9000                               # the number this page gives the world map: that of its first script
LAND = 20                                  # dots for a tile of the world (8,192 of its own measure)
# What the world looks like and which doors are open changes at these points of the story (FFSentinel's ``ff9_world``: second forms of blocks, mist, the script that runs).
WORLD_STATES = ((1000, "the beginning (progress 1000)"), (2990, "progress 2990"), (4990, "progress 4990"), (5598, "progress 5598"), (5990, "progress 5990: the mist is gone, another script"),
                (6200, "progress 6200"), (6990, "progress 6990"), (8800, "progress 8800"), (10400, "progress 10400: another script"), (10600, "progress 10600"), (10700, "progress 10700"),
                (11090, "progress 11090: the map of the last disc"), (11091, "progress 11091: the mist is back"))
LATE = 11090                               # from here on the last disc's map counts


def one_line(text: str) -> str:
    return re.sub(r"\s*\n\s*", " / ", text.replace("{page}", " // ")).strip()


def canvas_image(w, h, rgba) -> Image.Image:
    return Image.frombytes("RGBA", (w, h), bytes(rgba))


class Ff9Game:
    key = KEY
    worlds = 1
    world_numbers = (WORLD,)
    world_scale = "1/410 of its"
    chest_table = "fields"
    kept = 6                               # map pictures in memory
    #: what the Maps page can draw into a field's picture, beside its marks (``map_image(number, layers)``)
    map_layers = {"figures": "People as figures", "floor": "Floor"}

    def __init__(self, paths, version: str = "USA"):
        paths = [str(paths)] if isinstance(paths, (str, Path)) else [str(p) for p in paths]
        self.path, self.paths, self.disc = paths[0], paths, tool("ff9_psx").Game(paths)
        self.discs = tuple(sorted(self.disc.discs))
        self.version = f"PlayStation, {version}, disc{'s' * (len(self.discs) > 1)} {', '.join(map(str, self.discs))}"
        self._images, self._objects, self._scripts = {}, {}, OrderedDict()
        self.bodies = OrderedDict()            # figures with their picture memory, those used last (``pictures.Body``)

    @property
    def fingerprint(self) -> str:
        return f"ff9psx-1:{self.discs}:{[len(f) for f in self.disc.folders]}"

    # ----------------------------------------------------------- readers
    @cached_property
    def tables(self):
        from .tables import Ff9Tables
        return Ff9Tables(self)

    @cached_property
    def kernel(self):
        """The tables of the programs and the records of the battles (FFSentinel's ``ff9_tables.Tables``)."""
        return tool("ff9_tables").Tables(self.disc)

    @cached_property
    def cards(self):
        return tool("ff9_cards").Data(self.disc)

    @cached_property
    def battles(self) -> Dict[int, dict]:
        """Battle -> its record."""
        found = {n: self.kernel.battle(n) for n in self.disc.folders[5]}
        return {n: b for n, b in found.items() if b}

    @cached_property
    def monsters(self) -> List[dict]:
        """Every kind of monster once, though the records of many battles repeat it: ``{name, record, battles}``. A record that differs in anything but its place among texts is a kind of its own."""
        kinds = OrderedDict()
        for n, battle in self.battles.items():
            for m in battle["monsters"]:
                same = (m["name"], *(v for k, v in m.items() if k not in ("texts", "raw", "name")))
                kinds.setdefault(same, {"name": m["name"], "record": m, "battles": []})["battles"].append(n)
        return list(kinds.values())

    @cached_property
    def fields(self) -> Dict[int, str]:
        """Field -> the name its script carries, a place and a spot in it."""
        name = tool("ff9_script").name_of
        return {n: name(self.disc, 4, n) for n in self.disc.folders[4]}

    def script(self, folder: int, number: int):
        """The script of a field (4), a battle (5) or the world (3); the last ones asked for stay."""
        key = folder, number
        if key not in self._scripts:
            self._scripts[key] = tool("ff9_script").of(self.disc, folder, number)
            while len(self._scripts) > 40:
                self._scripts.popitem(last=False)
        self._scripts.move_to_end(key)
        return self._scripts[key]

    def field_texts(self, number: int):
        return tool("ff9_script").texts(self.disc, number)

    @cached_property
    def map_numbers(self) -> tuple:
        return (WORLD, *self.fields)

    def place(self, number: int) -> str:
        return "The world" if number == WORLD else self.fields.get(number, "")

    def map_label(self, number: int) -> str:
        return self.place(number) if number == WORLD else f"{number}  {self.place(number)}"

    def led_to(self, number: int) -> str:
        return self.map_label(number) if number in self.fields else f"field {number}, which is on none of the loaded discs"

    # -------------------------------------------------------------- maps
    def scene(self, number: int, state=None):
        """A field after some turns of its scripts (FFSentinel's ``ff9_scene.Scene``), at a point of the story."""
        key = "scene", number, state
        if key not in self._objects:
            for old in [k for k in self._objects if k[0] == "scene"][:-3]:
                del self._objects[old]
            self._objects[key] = tool("ff9_scene").Scene(self.disc, number, kept={0: state} if state else None)
        return self._objects[key]

    @staticmethod
    def _camera(scene) -> int:
        return scene.run.camera if scene.run.camera < len(scene.field.picture.cameras) else 0

    def map_states(self, number: int) -> list:
        """The points of the story a field can be shown at: (progress, label), the start first, then every number at which a comparison of its scripts turns."""
        if number == WORLD:
            return list(self._world_states)
        asked, _given = tool("ff9_scene").progress_of(self.script(4, number))

        def look(n):
            scene = tool("ff9_scene").Scene(self.disc, number, kept={0: n} if n else None)
            return [(r.number, r.body, at, r.angle, r.motion, r.motions.get("motion standing")) for r, at, _t, _a in scene.figures()], sorted(scene.run.layers.items())
        return story_points(asked, look)

    @property
    def _world_states(self):
        """Discs 1 to 3 have one map of the world, disc 4 another."""
        return [s for s in WORLD_STATES if (s[0] >= LATE) == (4 in self.discs) or len(self.discs) > 1 and 4 in self.discs] or list(WORLD_STATES[-2:])

    def objects(self, number: int, state=None) -> dict:
        key = "objects", number, state or None
        if key not in self._objects:
            found = {"exits": [], "triggers": [], "people": [], "chests": []}
            self._objects[key] = self._on_world(found, state or self._world_states[0][0]) if number == WORLD else self._in_field(found, number, state)
        return self._objects[key]

    def _in_field(self, found, number, state) -> dict:
        reader, scene = tool("ff9_scene"), self.scene(number, state)
        camera = scene.field.picture.cameras[self._camera(scene)]

        def spot(x, z, y=None):
            """Where a place of the field lies, in squares of the picture."""
            if y is None:
                on = scene.under(x, z)
                y = on[1] if on else 0
            seen = camera.see(x, y, z)
            return {"x": round(seen[0] / SQUARE - .5, 1), "y": round(seen[1] / SQUARE - .5, 1)} if seen else {"x": 0, "y": 0, "nowhere": True}
        script = self.script(4, number)
        for entry, corners, leads in reader.regions(script):
            place = spot(sum(c[0] for c in corners) / len(corners), sum(c[1] for c in corners) / len(corners))
            for to, way in leads:
                exit_ = {**place, "to": to, "way": way, "entry": entry}
                if to is None or to in self.fields:
                    exit_["map"] = WORLD if to is None else to
                found["exits"].append(exit_)
            if not leads:
                found["triggers"].append({**place, "entry": entry})
        stand = {}
        for r, at, _triangle, _archive in scene.figures(hidden=True):
            stand[r.entry] = spot(at[0], at[2], at[1])
            found["people"].append({**stand[r.entry], "entry": r.entry, "body": r.body, "facing": r.angle, "shown": bool(r.marks & 1)})
        middles = {entry: spot(sum(c[0] for c in corners) / len(corners), sum(c[1] for c in corners) / len(corners)) for entry, corners, _leads in reader.regions(script)}
        for entry, given in reader.gifts(script):
            where = stand.get(entry) or middles.get(entry) or {"x": 0, "y": 0, "nowhere": True}
            found["chests"].append({**where, "entry": entry, "what": ", ".join(f"{q[1]} gil" if q[0] == "gil" else f"{self.item(q[1])}{f' x {q[2]}' if q[2] != 1 else ''}" for q in given)})
        return found

    def item(self, n: int) -> str:
        """An item by the number scripts use: items, key items from 256 on, cards from 512 on."""
        if n < 256:
            return self.kernel.item(n)
        if n < 512:
            return self.kernel.row("key_items", n - 256)["name"] if n - 256 < 80 else f"key item {n - 256}"
        return f"{self.card_names[n - 512]} card" if n - 512 < 100 else f"item {n}"

    @cached_property
    def card_names(self) -> list:
        return tool("ff9_text").cards(self.disc)

    # -- the world
    def _land(self, progress: int):
        """The world map that counts at a point of the story: that of the last disc from ``LATE`` on, where it is loaded."""
        late = [d for n, d in self.disc.discs.items() if (n == 4) == (progress >= LATE)] or list(self.disc.discs.values())
        key = "land", late[0].number
        if key not in self._objects:
            self._objects[key] = tool("ff9_world").World(late[0])
        return self._objects[key]

    def _on_world(self, found, progress) -> dict:
        """The marked spots of the map that lead into fields, by the script of the world that runs at this point of the story; those of one place make one exit."""
        world = tool("ff9_world")
        spots, places = self._land(progress).marked(world.changed(progress)), {}
        for mark, (place, field) in world.doors(self.disc, progress).items():
            places.setdefault((place, field), []).append(spots.get(mark))
        for (place, field), at in sorted(places.items(), key=lambda q: q[0][0]):
            if field is None:
                continue
            there = [p for p in at if p]
            exit_ = {"to": field, "number": place, "way": None, "entry": 0}
            if there:
                exit_.update(x=round(sum(p[0] for p in there) / len(there) * LAND / SQUARE - .5, 1), y=round(sum(p[1] for p in there) / len(there) * LAND / SQUARE - .5, 1))
            else:
                exit_.update(x=0, y=0, nowhere=True)
            if field in self.fields:
                exit_["map"] = field
            found["exits"].append(exit_)
        for row in self.buried:                                  # what a chocobo digs up there
            there = [row["at"]] if row["at"] else [spots.get(m) for m in row["marks"] if spots.get(m)] or [(m[0] + .5, m[1] + .5) for m in row["marks"]]
            x, y = (sum(p[i] for p in there) / len(there) for i in (0, 1))
            found["chests"].append({"x": round(x * LAND / SQUARE - .5, 1), "y": round(y * LAND / SQUARE - .5, 1), "entry": 0, "what": f"{row['name']}: {row['what']}"})
        return found

    @cached_property
    def buried(self) -> List[dict]:
        """What a chocobo digs up on the world: 24 chocographs at a point of the map, five cracks and four bubbles on a marked spot; ``at`` in tiles, ``marks`` as the world knows its spots."""
        reader, out = tool("ff9_chocobo"), []
        places, more = reader.dug(self.disc)
        names, needs = reader.names(self.disc)
        said = lambda row, empty: ", ".join(f"{self.item(n)}{f' x {many}' if many != 1 else ''}" for n, many in row) or empty
        for n, (x, z, far, near, row) in places.items():
            out.append({"name": f"Chocograph {n}, {names[n - 1]}", "needs": reader.ABILITIES[needs[n - 1]], "at": (x / 8192, -z / 8192), "marks": (), "far": far, "near": near, "row": row, "what": said(row, "the chocobo learns")})
        spots = reader.spots(self.disc)
        for n, row in more.items():
            crack = n < 6
            out.append({"name": f"{'Crack' if crack else 'Bubbles'} {n if crack else n - 6}", "needs": "mountains, a Dead Pepper" if crack else "the sea, a Dead Pepper", "at": None, "marks": spots[n], "far": None, "near": None, "row": row,
                        "what": said(row, {1: "Mognet Central", 4: "Chocobo's Paradise"}.get(n, "nothing"))})
        return out

    def map_image(self, number: int, layers=(), state=None):
        """(image, dots a square). ``layers``: names of ``map_layers`` to draw into the picture: the figures where their scripts put them, among the layers by depth, and the
        edges of the walking ground. ``state``: the progress of the story (``map_states``); it also decides which layers of the picture show."""
        layers = tuple(sorted(set(layers) & set(self.map_layers))) if number != WORLD else ()
        key = number, layers, state or None
        if key not in self._images:
            if number == WORLD:
                world, progress = tool("ff9_world"), state or self._world_states[0][0]
                image = canvas_image(*world.paint(self._land(progress), LAND, world.changed(progress)))
            else:
                scene = self.scene(number, state)
                image = canvas_image(*scene.image(self._camera(scene), ground="floor" in layers, people="figures" in layers))
            while len(self._images) >= self.kept:
                self._images.pop(next(iter(self._images)))
            self._images[key] = image
        return self._images[key], SQUARE

    def notes(self, number: int) -> List[str]:
        if number == WORLD:
            return self._world_notes()
        script, scene, on = self.script(4, number), self.scene(number), self.disc.on[4][number]
        kinds = [e["kind"] for e in script.entries if e["size"]]
        texts = self.field_texts(number)
        picture = scene.field.picture
        out = [f"on disc{'s' * (len(on) > 1)} {', '.join(map(str, on))}",
               f"{kinds.count(2)} persons and objects, {kinds.count(1)} regions, {kinds.count(0)} pieces of code in the script; {len(texts) if texts else 0} texts (shared by a region of the world), "
               f"{len(picture.layers)} layers and {len(picture.cameras)} camera(s) in the picture, {len(scene.field.ground.triangles)} triangles of walking ground"]
        asked, given = tool("ff9_scene").progress_of(script)
        if asked or given:
            out.append("progress of the story: " + "; ".join(x for x in (f"changes at {', '.join(map(str, asked))}" if asked else "", f"set to {', '.join(map(str, given))}" if given else "") if x))
        songs = [n for n, fields in sorted(self.players.items()) if number in fields]
        if songs:
            out.append("songs its scripts name: " + ", ".join(map(str, songs)))
        fights = self.tables.met_in(number)
        if fights:
            out += ["", "Battles met by chance (96, 72, 56 and 32 in 256, or by another row of shares): " + ", ".join(f"{b} ({self.tables.who(b)})" for b in fights)]
        out += ["", "People stand where 30 turns of the scripts put them, at the point of the story chosen above the map (progress 0 at first); layers of the picture that a script shows or hides follow it too."]
        return out

    def _world_notes(self) -> List[str]:
        world, land = tool("ff9_world"), self._land(self._world_states[0][0])
        out = [f"The land from above: {land.wide} by {land.high} blocks of four tiles, every face painted with its own picture. Discs 1 to 3 hold one map, disc 4 another.",
               "The list Story holds the points at which blocks take their second form, the mist goes and comes back, or another script of the world begins.",
               "Exits are the marked spots of the ground that this script knows; one place may have several.", "",
               "Battles met on foot, by the zone of the ground and its kind (shares of 256):"]
        zones, shares = {}, lambda row: [b - a for a, b in zip((0, *row), (*row, 256))]
        for zone, kind, m, four, choice in land.meetings()[:254]:
            chance = OrderedDict()
            for b, c in zip(four, shares(world.CHOICES[choice])):
                chance[b] = chance.get(b, 0) + c
            zones.setdefault(zone, []).append(f"    ground {kind}{', mist' if m else ''}: " + "; ".join(f"{self.tables.who(b)} (battle {b}, {c})" for b, c in chance.items()))
        for zone, lines in sorted(zones.items()):
            out += [f"Zone {zone} (areas {', '.join(str(a) for a, z in enumerate(world.AREAS) if z == zone)}):", *lines]
        out += ["", "Ways of travel, with their speed and the kinds of ground that stop them:"]
        out += [f"    {name}: {speed}; " + (", ".join(map(str, stops)) if stops else "nothing") for name, _by, speed, stops in world.WAYS]
        return out

    def line(self, kind: str, item: dict) -> str:
        """An object of a map in words."""
        if kind == "exits" and "number" in item:                  # a spot of the world
            return f"place {item['number']}: to {self.led_to(item['to'])}"
        if kind == "exits":
            way = f", entrance {item['way']}" if item["way"] is not None else ""
            return f"to the world{way}" if item["to"] is None else f"to {self.led_to(item['to'])}{way}"
        if kind == "triggers":
            return f"region, entry {item['entry']} of the script"
        if kind == "people":
            return f"entry {item['entry']}: {self.body_name(item['body'])}" + ("" if item["shown"] else ", not seen")
        return item.get("what", "")

    @cached_property
    def _bodies_named(self) -> dict:
        return dict(tool("ff9_actors").CAST)

    def body_name(self, body) -> str:
        name = self._bodies_named.get(body)
        return f"{name}, body {body}" if name else f"body {body}"

    @staticmethod
    def starts(item: dict, summary: str) -> bool:
        """Whether the event with this title belongs to an object of a map, for the jump to Script Tools."""
        return "entry" in item and summary.startswith(f"entry {item['entry']} ")

    # ------------------------------------------------------------- texts
    def texts(self) -> Dict[str, object]:
        """Label -> maker of a list of texts."""
        reader, out = tool("ff9_text"), {}

        def fields():
            for n in sorted(self.disc.folders[2]):
                for k, b in self.disc.archive(2, n).of(6).items():
                    t = reader.Texts(b)
                    for i in range(len(t)):
                        yield f"[list {n}, {i}] {t.plain(i)}".replace("{page}", "\n\n")
        out["Dialogue of the fields"] = lambda: list(fields())
        out["Battles"] = lambda: [f"[battle {n}, {i}] {b['texts'].plain(i)}" for n, b in self.battles.items() if b["texts"] for i in range(len(b["texts"]))]
        out["Menus and small games"] = lambda: [f"[{what}, {i}] {t.plain(i)}" for _n, what, t in reader.in_programs(self.disc) for i in range(len(t))]
        for name, table in self.kernel.tables.items():
            if any(x.get("text") for x in table["fields"]):
                out[name.replace("_", " ").capitalize()] = lambda n=name: [" | ".join(v for v in self.kernel.row(n, i).values() if isinstance(v, str) and v) for i in range(self.kernel.tables[n]["count"])]
        out["Places"] = lambda: [f"[{n}] {name}" for n, name in self.fields.items()]
        out["Monsters"] = lambda: [f"[{i}] {m['name']}" for i, m in enumerate(self.monsters)]
        return out

    # ---------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @staticmethod
    def picture_of(table: str, row) -> Optional[tuple]:
        """(gallery page, key) of the picture that belongs to a row of the Data Browser."""
        if table == "monsters":
            return "monsters", f"monster{row.fields['body']:04d}"
        if table == "cards":
            return "interface", f"card{row.id:02d}"
        return ("characters", f"weapon{row.fields['body']:04d}") if table == "weapons" else None

    # ------------------------------------------------------------- sound
    @cached_property
    def sound(self):
        return tool("ff9_sound").Sounds(self.disc)

    @cached_property
    def players(self) -> Dict[int, set]:
        """Song -> the fields and scripts of the world that name it."""
        return tool("ff9_sound").players(self.disc)

    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, title, where, make}``; ``make()`` returns a MIDI file."""
        out = []
        for n, song in sorted(self.sound.songs().items()):
            where = ["the world map" if f >= WORLD else self.map_label(f) for f in sorted(self.players.get(n, ()))]
            out.append({"number": n, "name": f"song{n:03d}", "title": "", "where": list(dict.fromkeys(where)), "make": song.midi})
        return out

    @cached_property
    def samples(self) -> List[dict]:
        """The waves of every set and the long waves as WAV; the sounds, which are short songs, as MIDI."""
        reader, out = tool("ff9_sound"), []

        def made(wave):
            samples, loop = reader.wave(wave)
            return reader.wav(samples, loop=loop)
        for n, bank in sorted(self.sound.banks().items()):
            out += [{"name": f"sample_set{n:03d}_{i:03d}", "make": lambda w=wave[0]: made(w)} for i, wave in bank.waves().items()]
        for n, b in sorted(self.sound.long().items()):
            long = reader.Long(b)
            for side in range(len(long.sides)):
                out.append({"name": f"long{n:03d}{'_' + ('left', 'right')[side] if len(long.sides) > 1 else ''}", "make": lambda x=long, k=side: reader.wav(x.samples(k), rate=x.rate)})
        return out + [{"name": f"sound{n:04d}", "ext": ".mid", "make": lambda n=n, b=b: reader.S.midi([t for part in reader.parts(b)[1] for t in part], f"sound {n}")} for n, b in sorted(self.sound.sounds().items())]


def game_of(data, key: str) -> Optional[Ff9Game]:
    """The loaded discs of the edition as one game, shared by every view, or ``None``."""
    discs = [files for name, files in sorted(data.titles.items()) if name.split(":")[0] == key]
    if not discs:
        return None
    wanted = tuple(files.path for files in discs)
    kept = data.__dict__.get("_ff9_game")
    if kept is None or kept[0] != wanted:
        kept = data.__dict__["_ff9_game"] = wanted, Ff9Game(wanted, discs[0].version or "USA")
    return kept[1]
