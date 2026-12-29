"""Final Fantasy VII for PlayStation (USA), read from any one of its three discs.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff7-psx*.md``. The discs hold the same files but for the
films, the program that starts and Super Nova, which is only on the third; so of several loaded discs the last one is read. A map
here is a field (its number in the game) or one of the three worlds, which get numbers from 1,000 on. No Tk.
"""
from __future__ import annotations

import re
from collections import defaultdict
from functools import cached_property
from typing import Dict, List, Optional

from PIL import Image

from .. import psx3d
from ..ffsentinel import tool
from ..rom_common import story_points

KEY = "ff7-psx"
LABELS = {KEY: "PlayStation"}
WORLD = 1000                               # number of the first world; the others follow as the program counts them
WORLDS = {WORLD: (0, "The world"), WORLD + 2: (2, "Under water"), WORLD + 3: (3, "Snow field")}
SQUARE = 16                                # dots a square of the marks on a map
LAND = 32                                  # dots a piece of a world
#: files with songs besides the fields and the worlds
SONG_FILES = ("MINI/", "ENEMY6/", "MOVIE/OPENING.BIN", "MOVIE/ENDING2E.BIN", "STARTUP/")


def one_line(text: str) -> str:
    return " ".join(text.replace("\f", " / ").split())


def name_of(text: str) -> str:
    """The name of a place without the marks around a character's name."""
    return re.sub(r"\{([^}]*)\}", r"\1", one_line(text))


def canvas_image(w, h, rgba) -> Image.Image:
    return Image.frombytes("RGBA", (w, h), bytes(rgba))


class Ff7Game:
    key = KEY
    worlds = len(WORLDS)
    world_numbers = tuple(WORLDS)
    world_scale = "a quarter of its"
    chest_table = "found"
    kept = 6                               # map pictures in memory

    def __init__(self, path, version: str = "USA", discs=()):
        """``path`` is the disc that is read, ``discs`` the numbers of all that are loaded."""
        class Disc(tool("ff7_world").Game, tool("ff7_battle_models").Game):
            """The fields, figures and worlds of one reader, the fighters and grounds of the other."""
        self.path, self.disc = str(path), Disc(str(path))
        self.discs = tuple(discs) or (self.disc.disc,)
        self.version = f"PlayStation, {version}, disc{'s' * (len(self.discs) > 1)} {', '.join(map(str, self.discs))}"
        self._images, self._objects = {}, {}

    @property
    def fingerprint(self) -> str:
        return f"ff7psx-1:{self.disc.boot}"

    # ----------------------------------------------------------- readers
    @cached_property
    def tables(self):
        from .tables import Ff7Tables
        return Ff7Tables(self)

    @cached_property
    def menus(self):
        return tool("ff7_menus").Menus(self.disc)

    @cached_property
    def shows(self):
        return tool("ff7_shows").Shows(self.disc)

    @cached_property
    def small(self):
        return tool("ff7_small").Small(self.disc)

    @cached_property
    def sound(self):
        return tool("ff7_sound").Sound(self.disc)

    # ------------------------------------------------------------- names
    def item(self, i: int) -> str:
        """Items, weapons, armour and accessories in one row of numbers."""
        names = self.disc.kept("items named", lambda: [n.strip() for n in self.disc.names("all_items")])
        return names[i] if 0 <= i < len(names) else ""

    def monster(self, i: int) -> str:
        return ((self.disc.monster(i) or {}).get("name") or "").strip()

    def battle_name(self, i: int) -> str:
        return self.disc.battle_name(i)

    def attack(self, i: int) -> str:
        """The game's own attacks (0 to 127), the limits (128 to 255), then those of the monsters."""
        if i < 256:
            names = self.disc.names("attacks")
            return names[i].strip(' "“”') if i < len(names) else ""
        return self.enemy_attacks.get(i, ("",))[0].strip()

    @cached_property
    def enemy_attacks(self) -> Dict[int, tuple]:
        """Number -> (name, record, [groups of battles that have it])."""
        out = {}
        for scene in range(256):
            for n, (name, record) in self.disc.attacks_of(scene).items():
                if n >= 128:
                    out.setdefault(n, (name, record, []))[2].append(scene)
        return out

    # -------------------------------------------------------------- maps
    @cached_property
    def fields(self) -> Dict[int, object]:
        """The fields that hold anything: number -> reader."""
        return {f.number: f for f in self.disc.every_field if f.there}

    @cached_property
    def map_numbers(self) -> tuple:
        return (*WORLDS, *self.fields)

    def place(self, number: int) -> str:
        """The name the menu shows, and the name of the file."""
        if number in WORLDS:
            return WORLDS[number][1]
        f = self.fields.get(number)
        return f"{name_of(f.shown_name)} ({f.name})".strip() if f else (self.disc.fields_list()[number] if 0 <= number < len(self.disc.fields_list()) else "")

    def map_label(self, number: int) -> str:
        return self.place(number) if number in WORLDS else f"{number}  {self.place(number)}"

    def corner(self, number: int) -> tuple:
        """The left upper corner of a field's picture, from the middle of the screen."""
        def make():
            tiles = [t for layer in self.fields[number].layers()[:2] for t in layer]
            return (min(t[0] for t in tiles), min(t[1] for t in tiles)) if tiles else (0, 0)
        return self.disc.kept(f"corner {number}", make)

    def _on_picture(self, number, at) -> dict:
        """Where a place of the floor lies, in squares of the picture."""
        seen, (x0, y0) = self.fields[number].seen(*at), self.corner(number)
        x, y = seen if seen else (0, 0)
        return {"x": round((x - x0) / SQUARE - .5, 1), "y": round((y - y0) / SQUARE - .5, 1)}

    def map_states(self, number: int) -> list:
        """The points of the story a field can be shown at: (progress, label), the start first, then every number its scripts compare the progress with."""
        if number in WORLDS:
            return []
        scene = tool("ff7_scene")

        def look(progress):
            m = self.moment(number, progress)
            return [(who, e["figure"], e["at"], e.get("facing"), e.get("shown")) for who, e in scene.people(m)], {p: v for p, v in m.pieces.items() if v}
        return story_points(scene.progress_of(self.fields[number])[0], look)

    def moment(self, number: int, state=None):
        """What the scripts of a field that run at once do on entering, as a new game or with the story's progress at ``state``: people and the pieces of the picture that are seen."""
        scene = tool("ff7_scene")
        return self.disc.kept(f"moment {number} {state or 0}", lambda: scene.Moment(self.fields[number], scene.at_progress(state or 0)), last=24)

    def objects(self, number: int, state=None) -> dict:
        key = (number, state) if state and number not in WORLDS else number
        if key not in self._objects:
            found = {"exits": [], "triggers": [], "people": [], "chests": []}
            if len(self._objects) > 400:
                self._objects.clear()
            self._objects[key] = found
            if number in WORLDS:
                self._world_objects(WORLDS[number][0], found)
                return found
            f, middle = self.fields[number], lambda e: [(a + b) / 2 for a, b in zip(e["from"], e["to"])]
            for e in f.gates["exits"]:
                exit_ = {**self._on_picture(number, middle(e)), "to": e["field"], "arrive": e["arrive"], "facing": e["facing"]}
                if e["field"] in self.fields:
                    exit_["map"] = e["field"]
                found["exits"].append(exit_)
            for t in f.gates["triggers"]:
                found["triggers"].append({**self._on_picture(number, middle(t)), **{k: t[k] for k in ("piece", "state", "kind", "sound")}})
            people = self.moment(number, state).people
            for who, e in sorted(people.items()):
                if "at" in e and ("figure" in e or "character" in e):
                    found["people"].append({**self._on_picture(number, e["at"]), "who": who, "name": f.people[who], "figure": e.get("figure"), "facing": e.get("facing"), "shown": e.get("shown", True)})
            for row in self.tables.found_in(number):
                who = row.fields["person_number"]
                at = people.get(who, {}).get("at") or f.standing.get(who, {}).get("at")          # else where its script sets it later
                found["chests"].append({**(self._on_picture(number, at) if at else {"x": 0, "y": 0, "nowhere": True}), "number": row.id, "what": row.name})
        return self._objects[key]

    def _world_objects(self, world, found):
        """Where the scripts of a world stand on the land: a piece is a square of 8,192."""
        scripts, land = self.disc.world_scripts(world), self.disc.world(world)
        wide, high = land.wide, tool("ff7_world").ROWS[world]
        for key, _at in scripts.keys:
            if key >= 0x8000:
                piece = key >> 4 & 1023
                x, y = piece % 36, piece // 36
                outside = {} if x < wide * 4 and y < high * 4 else {"nowhere": True}       # one under water
                found["triggers"].append({"x": x * LAND / SQUARE, "y": y * LAND / SQUARE, "wide": LAND // SQUARE, "high": LAND // SQUARE, "script": key, **outside})

    #: what the Maps page can draw into a field's picture, beside its marks (``map_image(number, layers)``)
    map_layers = {"figures": "People as figures", "floor": "Floor"}

    def map_image(self, number: int, layers=(), state=None):
        """(image, dots a square). ``layers``: names of ``map_layers`` to draw into a field's picture: the people where the scripts that run at
        once put them, standing as figures among the tiles (those they hide are left out), and the edges of the floor. A world has none.
        ``state``: the progress of the story, for the people and for the pieces of the picture the scripts show then."""
        layers = tuple(sorted(set(layers) & set(self.map_layers))) if number not in WORLDS else ()
        state = state if state and number not in WORLDS else None
        key = (number, layers, state) if layers or state else number
        if key not in self._images:
            if number in WORLDS:
                image = self._land(WORLDS[number][0])
            else:
                moment, field = self.moment(number, state), self.fields[number]
                made = tool("ff7_scene").scene(self.disc, field, floor="floor" in layers, with_people="figures" in layers, moment=moment) if layers else field.picture(pieces=moment.pieces)
                image = canvas_image(*made[:3]) if made else Image.new("RGBA", (64, 64))
            if len(self._images) >= self.kept:
                self._images.pop(next(iter(self._images)))
            self._images[key] = image
        return self._images[key], SQUARE

    def _land(self, world, change: int = 0) -> Image.Image:
        """A world from above, by the pictures of its triangles."""
        reader, D = tool("ff7_world"), tool("psx_3d")
        land, white, polygons = self.disc.world(world), ((128, 128, 128),), []
        scale, table = LAND / 8192, land.pictures.table
        for s in range(land.wide * reader.ROWS[world]):
            after, other = reader.CHANGED.get(s, (9, 0)) if world == 0 else (9, 0)
            for k in range(16):
                triangles, corners, _directions = land.piece(other if change >= after else s, k)
                x, y = (s % land.wide * 4 + k % 4) * LAND, (s // land.wide * 4 + k // 4) * LAND
                at = [(p[0] * scale + x, p[2] * scale + y, p[1]) for p in corners]
                for idx, _ground, _script, uv, picture, _region in triangles:
                    clut, page = table[picture]
                    polygons.append(D.Polygon([at[i] for i in idx], white, uv, page, clut))
        return psx3d.paint(polygons, land.pictures.memory(), land.wide * 4 * LAND, reader.ROWS[world] * 4 * LAND)

    def notes(self, number: int) -> List[str]:
        if number in WORLDS:
            world, scripts = self.disc.world(WORLDS[number][0]), self.disc.world_scripts(WORLDS[number][0])
            return [f"{world.wide} x {tool('ff7_world').ROWS[world.i]} squares of 4 x 4 pieces; {len(scripts.keys)} scripts", "", "Marks: pieces of land that start a script.",
                    "What one meets where is the table World battles."]
        f = self.fields[number]
        out = [f"file {f.name}", f"{len(f.people)} people in the script, {len(f.models)} figures, {len(f.texts)} texts, {len(f.floor)} triangles of floor"]
        if f.name == "tunnel_6" and self.disc.disc == 1:
            out.append("The file of this picture has a hole of 12,288 bytes on disc 1. Shown is tunnel_4's, which is the same file on discs 2 and 3.")
        songs = self.songs_of(number)
        if songs:
            out.append("songs " + ", ".join(map(str, songs)))
        for k, t in enumerate(f.battles):
            if t["used"]:
                out += ["", f"Battles, list {k + 1} (rate {t['rate']}):"]
                out += [f"  {w:2} of 64  {b} {self.battle_name(b)}" for b, w in t["battles"] if w]
                out += [f"  {what:8}  {b} {self.battle_name(b)}" for what, (b, w) in zip(("behind", "behind", "side", "both"), t["special"]) if w]
        return out

    def line(self, kind: str, item: dict) -> str:
        """An object of a map in words."""
        if kind == "exits":
            to = item["to"]
            return f"to {self.map_label(to) if to in self.fields else f'way {to} into the world' if to < 65 else f'field {to}'}"
        if kind == "triggers":
            if "script" in item:
                return tool("ff7_world").Scripts.key_words(item["script"])
            return f"piece {item['piece']} of the picture, state {item['state']}, kind {item['kind']}" + (f", sound {item['sound']}" if item["sound"] else "")
        if kind == "people":
            return f"{item['name']}" + (f", figure {item['figure']}" if item["figure"] is not None else "") + ("" if item["shown"] else ", not seen at first")
        return item["what"]

    @staticmethod
    def starts(item: dict, summary: str) -> bool:
        """Whether the event with this title belongs to an object of a map, for the jump to Script Tools."""
        return summary.startswith(f"{item['who']} {item['name']}:") if "who" in item else "script" in item and summary.startswith(tool("ff7_world").Scripts.key_words(item["script"]))

    # ------------------------------------------------------------- texts
    def texts(self) -> Dict[str, object]:
        """Label -> maker of a list of texts. A line of a field stands behind the field's name and its number there."""
        disc, menus = self.disc, self.menus
        words = {name: name.replace("_", " ").capitalize() for name in tool("ff7_psx").TEXTS}
        out = {"Dialogue of the fields": lambda: [f"[{f.name} {i}] " + t.replace("\f", "\n\n") for f in self.fields.values() for i, t in enumerate(f.texts)]}
        out.update({label: lambda n=name: disc.texts(n) for name, label in words.items()})
        out["World"] = lambda: disc.world_texts
        out["Menus"] = lambda: [f"[{name}] {t}" for name in tool("ff7_menus").TEXTS for _p, t in menus.texts(name)]
        return out

    # ---------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @staticmethod
    def picture_of(table: str, row) -> Optional[tuple]:
        """(gallery page, key) of the picture of a record, for the Data Browser."""
        if table == "monsters":
            return "monsters", f"enemy{row.id:03d}"
        if table == "weapons":
            return "characters", f"weapon{row.id:03d}"
        if table == "characters" and row.id < 9:
            from .pictures import BODIES
            return "characters", f"battle_{list(BODIES)[row.id].lower()}"
        return None

    @cached_property
    def drawn_shows(self) -> List[str]:
        """Files of shows, and those they read while they run, that bring pictures; the others work with those already in memory."""
        return [name for name in sorted({*self.shows.files, *self.shows.more}) if self.shows.pictures(name)]

    # ------------------------------------------------------------- music
    def _songs_in(self, blob) -> list:
        reader, out, at = tool("ff7_sound"), [], blob.find(b"AKAO")
        while at >= 0:
            if at + 16 < len(blob) and 0 < blob[at + 4] < 100 and blob[at + 10] == 0x96:
                out.append(reader.Song(blob, at))
            at = blob.find(b"AKAO", at + 4)
        return out

    def songs_of(self, number: int) -> List[int]:
        """Numbers of the songs a field brings with it."""
        f = self.fields[number]
        script = f.part("script")
        return [script[p + 4] for p in f.song_places if script[p:p + 4] == b"AKAO"]

    @cached_property
    def _songs(self) -> Dict[tuple, list]:
        """(number, its notes) -> [song, places]; songs of one number that differ stay apart."""
        found: Dict[tuple, list] = {}

        def add(blob, where):
            for song in self._songs_in(blob):
                entry = found.setdefault((song.number, bytes(song.b)), [song, []])
                if where not in entry[1]:
                    entry[1].append(where)
        for number, f in self.fields.items():
            script = f.part("script")
            if f.song_places:
                add(script[min(f.song_places):], name_of(f.shown_name) or f.name)
        for name in tool("ff7_world").SETS_OF:
            add(self.disc.pictures(name).b, "the world map" if name not in "BC" else "under water" if name == "B" else "the snow field")
        for name in self.disc.sizes:
            if name.startswith(SONG_FILES) and not name.endswith((".STR", ".MOV")):
                add(self.disc.file(name), name)
        return dict(sorted(found.items()))

    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, title, where, make}``; ``make()`` returns a MIDI file."""
        reader, out, seen = tool("ff7_sound"), [], defaultdict(int)
        for (number, _notes), (song, where) in self._songs.items():
            seen[number] += 1
            again = "" if seen[number] == 1 else "b" * (seen[number] - 1)
            out.append({"number": number, "name": f"song{number:02d}{again}", "title": "", "where": where, "make": lambda s=song: reader.midi(s, s.name)})
        return out

    @cached_property
    def samples(self) -> List[dict]:
        """Instruments as WAV, then the sounds, which are short songs, as MIDI."""
        reader, sound, out = tool("ff7_sound"), self.sound, []

        def instrument(i, second):
            samples, loop, rate = sound.wave(i, second)
            return reader.wav(samples, int(rate), loop)
        for second in (False, True):
            base, blob = sound.waves(second)
            for i, (start, _loop, _envelope, pitch) in enumerate(sound.instruments(second)):
                if pitch[0] and base <= start < base + len(blob):
                    out.append({"name": f"sample{i + 53 * second:03d}" + ("_last_battle" if second else ""), "make": lambda i=i, s=second: instrument(i, s)})
        return out + [{"name": f"sound{i:04d}", "ext": ".mid", "make": lambda s=s: reader.midi(s, s.name)} for i, s in sound.effects().items()]


def game_of(data, key: str) -> Optional[Ff7Game]:
    """The loaded discs of the edition as one game, shared by every view, or ``None``."""
    discs = {int(name.partition(":")[2] or 1): files for name, files in data.titles.items() if name.split(":")[0] == key}
    if not discs:
        return None
    wanted = tuple((n, discs[n].path) for n in sorted(discs))
    kept = data.__dict__.get("_ff7_game")
    if kept is None or kept[0] != wanted:
        best = max(discs, key=lambda n: (discs[n].path.lower().endswith(".chd"), n))       # the third has everything but the films of the others; a folder cannot run the shows
        kept = data.__dict__["_ff7_game"] = wanted, Ff7Game(discs[best].path, discs[best].version or "USA", sorted(discs))
    return kept[1]
