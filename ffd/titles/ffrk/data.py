"""Final Fantasy Record Keeper: the files that the Android app kept, as one game object for the pages.

Two files: the folder ``com.dena.west.FFRK`` of the app's data (or an archive that ``ffrk_cache.py --pack`` made), and, if wanted, the Japanese
app, which holds the only songs. FFSentinel's readers do the reading: ``ffrk_cache`` (files), ``ffrk_db`` (the server's answers),
``ffrk_program`` and ``ffrk_tables`` (the battle program), ``ffrk_media`` (pictures and scenes). Files of the account (cookies, sign-in,
preferences) are never opened, and what the answers say of a player is left out by the reader.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import zipfile
from collections import OrderedDict, defaultdict
from functools import cached_property
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional

from .. import TitleImage
from ..ffsentinel import load_json, tool
from .drawing import M, SOFT_LIMIT, Canvas, Store, cropped

KEY, APP = "ffrk-android", "ffrk-app"
LABELS = {KEY: "Android (global)"}
SONGS, SOUNDS = "assets/Content/lang/bgm/bgm_ogg/", "assets/se_ogg/"
AB = "lang/ab/"

#: the two digits of a number that say which game of the series it belongs to
SERIES = {f"{i:02d}": f"FF {roman}" for i, roman in enumerate("I II III IV V VI VII VIII IX X XI XII XIII XIV XV".split(), 1)}
SERIES.update({"00": "Record Keeper", "27": "FF VII", "51": "FF Tactics", "50": "FF Tactics", "60": "FF Type-0", "70": "Kingdom Hearts", "90": "other series"})

#: what can be shown moving: kind -> (what it is, pattern of its files with the number as the first group)
KINDS = OrderedDict((
    ("Heroes", ("heroes and their outfits", AB + r"character/player/sab/(\d+)/(base|mini|frog)\.sajson")),
    ("Bosses", ("bosses, in the order of their numbers", AB + r"character/boss/(\d+)/(?!img_|pb_)([^/]+)\.(?:sajson|json)")),
    ("Enemies", ("ordinary enemies", AB + r"character/enemy/(\d+)()\.sajson")),
    ("Summons", ("summoned beasts", AB + r"character/summon/(\d+)/(?!img_|pb_)([^/]+)\.(?:sajson|json)")),
    ("Abilities", ("shows of abilities, Soul Breaks and enemies' acts", AB + r"ability/(\d+)/(?!img_|pb_)([^/]+)\.(?:sajson|json)")),
    ("Theatre", ("scenes of the story", AB + r"theatre/scenes/(\d+)/(?!img_|pb_)([^/]+)\.(?:sajson|json)")),
    ("Theatre figures", ("the figures of those scenes", AB + r"(?:character/dot|theatre/character)/(?:player|boss|mob|chat)/(\d+)/([^/]+)\.sajson")),
    ("Grounds", ("grounds of battle", AB + r"bg/(\d+)/(?!img_|pb_)([^/]+)\.(?:sajson|json)")),
    ("Dungeon maps", ("maps of dungeons", AB + r"original_scenario/battle_list/map/(\d+)/(?!img_|pb_)([^/]+)\.(?:sajson|json)")),
))
MENUS = "Menus and other scenes"
#: edges that hide what lies outside a dungeon map
EDGES = ("map_ui_nul",)


class Show(NamedTuple):
    """A file that moves."""
    kind: str
    number: int                            # -1: it has none
    part: str                              # which file of that number
    file: str                              # short name in the store

    @property
    def figure(self) -> bool:
        return self.file.endswith(".sajson")


# ------------------------------------------------------------- finding the files
def _folder_of_app(path: Path) -> Optional[Path]:
    """The folder that holds ``cache/ddb_cache``: ``path`` itself or one up to two levels below it."""
    level = [path]
    for _depth in range(3):
        for folder in level:
            if (folder / "cache" / "ddb_cache").is_dir():
                return folder
        try:
            level = [Path(e.path) for folder in level for e in os.scandir(folder) if e.is_dir()][:200]
        except OSError:
            return None
    return None


_opened: Dict[tuple, TitleImage] = {}


def open_files(path) -> Optional[TitleImage]:
    """The app's data folder, an archive of it, or the Japanese app; ``None`` for anything else."""
    path = Path(path)
    if path.is_dir():
        folder = _folder_of_app(path) if not (path / "lang" / "ab").is_dir() else path
    else:
        folder = path if path.suffix.lower() in (".zip", ".apk") else None
    if folder is None:
        return None
    mark = (str(folder), folder.stat().st_mtime_ns)
    if mark not in _opened:
        found = _read_files(folder)
        if found is None:
            return None
        if len(_opened) > 2:                                # reading the list of 197,000 files takes a moment, and one choice asks several times
            _opened.clear()
        _opened[mark] = found
    known = _opened[mark]
    title = TitleImage(known.key, path, known, known.version)
    title.dump = known.dump
    return title


def _read_files(path: Path) -> Optional[TitleImage]:
    if path.is_file():
        try:
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
        except (OSError, zipfile.BadZipFile):
            return None
        songs = [n for n in names if n.startswith((SONGS, SOUNDS)) and n.endswith(".ogg")]
        if songs:
            title = TitleImage(APP, path, dict.fromkeys(songs), "songs and sounds")
            title.dump = None
            return title
        if "@replies/names" not in names:
            return None
        # Cache only the index. Keeping a Dump here pins its ZIP on Windows.
        index = dict.fromkeys(n for n in names if not n.startswith("@"))
        if not any(n.endswith("/js/battle.js") or n == "js/battle.js" for n in index):
            return None
        title = TitleImage(KEY, path, index, "global version, September 2022")
        title.dump = None
        return title
    try:
        dump = tool("ffrk_cache").Dump(str(path))
    except (OSError, FileNotFoundError, zipfile.BadZipFile):
        return None
    if not any(n.endswith("/js/battle.js") or n == "js/battle.js" for n in dump.index):
        return None
    title = TitleImage(KEY, path, dict.fromkeys(dump.index), "global version, September 2022")
    title.dump = dump
    return title


# ------------------------------------------------------------- the battle program
class _Source:
    """The program's files, unpacked when they are asked for."""

    def __init__(self, dump):
        self.packed = tool("ffrk_program").Packed(dump)
        self._kept = {}

    def read(self, name):
        if name not in self._kept:
            self._kept[name] = self.packed.read(name)
        return self._kept[name]

    def names(self):
        return self.packed.names()


class KeptProgram(tool("ffrk_program").Program):
    """The program whose tables are built once and then kept on disk: building them takes about ten seconds."""

    def __init__(self, dump):
        self.source, self._k, self._ready = _Source(dump), {}, False
        self._lock = threading.RLock()

    @cached_property
    def _disk(self):
        from ...services.cache import GraphicsDiskCache
        return GraphicsDiskCache()

    @cached_property
    def _mark(self):
        root = Path(tool("ffrk_program").__file__).parent
        parts = [self.source.read("battle").encode("utf-8"), (root / "js_lite.py").read_bytes(), (root / "ffrk_program.py").read_bytes()]
        return "ffrk-" + hashlib.sha256(b"\0".join(parts)).hexdigest()

    def table(self, what):
        with self._lock:
            if what in self._k:
                return self._k[what]
            kept = self._disk.get_json(f"{self._mark}-{what}")
            if kept is None:
                if not self._ready:
                    values, disk = self._k, self._disk
                    super().__init__(self.source)
                    self._k, self._ready = values, True
                    self.__dict__["_disk"] = disk
                kept = json.loads(json.dumps(getattr(self, what)()))
                self._disk.put_json(f"{self._mark}-{what}", kept)
            self._k[what] = kept
            return kept


# ------------------------------------------------------------- the game
class FfrkGame:
    key, worlds, world_numbers = KEY, 0, ()

    def __init__(self, title, app=None):
        self.title, self.app = title, app
        self.dump = title.dump if title.dump is not None else tool("ffrk_cache").Dump(title.path)
        self.store = Store(self.dump)
        self.fingerprint = f"{len(title)}-{Path(title.path).name}"
        self._shows, self._images = {}, OrderedDict()
        self._kinds_lock = threading.Lock()

    @property
    def version(self) -> str:
        return "Android, global version" + (", songs of the Japanese app" if self.app is not None else "")

    # ---- parts that are read when they are needed
    @cached_property
    def database(self):
        return tool("ffrk_db").Database(self.dump)

    @cached_property
    def program(self):
        return tool("ffrk_tables").Tables(KeptProgram(self.dump))

    @cached_property
    def tables(self):
        from .tables import FfrkTables
        return FfrkTables(self)

    @cached_property
    def names(self) -> dict:
        """Names of figures by number, from a list that people made; numbers are texts there."""
        return load_json("data/ffrk_names.json")

    # ---- names
    @cached_property
    def heroes(self) -> Dict[int, str]:
        """Number of a figure -> hero. For three heroes the number of the figure is another one, which the list of names knows."""
        rows = {int(str(i)[:6]): h["name"] for i, h in self.database.rows.get("heroes", {}).items()}
        return {**rows, **{int(n): name for n, name in self.names["heroes"].items()}}

    @cached_property
    def named_shows(self) -> Dict[int, str]:
        """Folder of a show -> the Soul Breaks and abilities it belongs to."""
        rows, out = self.database.rows, {}
        for number, users in self.database.shows().items():
            words = []
            for table, i in users:
                row = rows[table][i]
                who = rows["heroes"].get(row.get("allowed_buddy_id"), {}).get("name") if table == "soul_breaks" else None
                words.append(f"{row['name']} ({who})" if who else row["name"])
            words = list(dict.fromkeys(words))
            out[number] = ", ".join(words[:3]) + (f" and {len(words) - 3} more" if len(words) > 3 else "")
        return out

    def series(self, number, kind="") -> str:
        """The game of the series, from the digits before the last three. For figures (``kind``) the list of names knows those that the digits leave open."""
        if kind in ("Heroes", "Theatre figures", "Bosses"):
            known = self.names["games"].get(str(int(number)))
            if known:
                return known
        digits = f"{int(number):06d}"[-5:-3]
        return SERIES["00"] if digits == "70" and kind == "Bosses" else SERIES.get(digits, "")

    def show_name(self, kind, number) -> str:
        number = int(number)
        unnamed = f"({self.series(number, kind)})" if self.series(number, kind) else ""
        if kind in ("Heroes", "Theatre figures"):
            return self.heroes.get(number) or self.names["others"].get(str(number)) or self.names["bosses"].get(str(number)) or unnamed
        if kind in ("Bosses", "Summons"):
            return self.names["bosses"].get(str(number)) or self.names["others"].get(str(number)) or unnamed
        if kind == "Abilities":
            return self.named_shows.get(number, "")
        if kind in ("Enemies", "Dungeon maps"):
            return unnamed
        return ""

    # ---- what moves
    def shows(self, kind) -> "OrderedDict[int, List[Show]]":
        """number -> its files; menus are grouped by their folder, under numbers from 0."""
        with self._kinds_lock:
            if kind not in self._shows:
                out = defaultdict(list)
                if kind == MENUS:
                    folders = {}
                    known = re.compile("|".join(f"(?:{pattern})" for _what, pattern in KINDS.values()))
                    other = re.compile(AB + r"(?!ability/|bg/|theatre/|character/)(.+)/(?!img_|pb_)([^/]+)\.(?:sajson|json)$")
                    for name in sorted(self.store.by):
                        m = other.match(name)
                        if m and not known.match(name):
                            number = folders.setdefault(m[1], len(folders))
                            out[number].append(Show(kind, number, m[2], name))
                    self.menu_folders = {n: folder for folder, n in folders.items()}
                else:
                    pattern = re.compile(KINDS[kind][1] + "$")
                    for name in self.store.by:
                        m = pattern.match(name)
                        if m:
                            out[int(m[1])].append(Show(kind, int(m[1]), m[2], name))
                self._shows[kind] = OrderedDict((n, sorted(l, key=_natural)) for n, l in sorted(out.items()))
            return self._shows[kind]

    def label(self, kind, number) -> str:
        if kind == MENUS:
            self.shows(kind)
            return self.menu_folders[number]
        return f"{number}  {self.show_name(kind, number)}".rstrip()

    def tags(self, show: Show) -> "OrderedDict[str, tuple]":
        """Name of a move or part of a scene -> (first frame, last frame, again and again?, frames a second)."""
        out = OrderedDict()
        if show.figure:
            for name, move in M.figure(self.store, show.file).moves.items():
                frames = round(sum(s for s, _l in move["frames"]) * 30)
                out[name] = (0, max(frames - 1, 0), move["loop"], 30)
            return out
        scene = M.scene(self.store, show.file)
        for name, (first, last, *loop) in sorted(scene.tags.items(), key=lambda t: t[1][0]):
            out[name] = (min(first, last), max(first, last), bool(loop and loop[0]), scene.fps)
        return out or OrderedDict({"all": (0, 60, False, scene.fps)})

    @staticmethod
    def first_tag(tags) -> str:
        return next((t for t in ("idle", "play", "B_base_idle", "init") if t in tags and tags[t][1] > tags[t][0]), next(iter(tags)))

    def size(self, show: Show) -> tuple:
        return (160, 160) if show.figure else M.scene(self.store, show.file).size

    def draw(self, show: Show, tag, frame, size=None, ground=None, skip=(), shift=(0, 0)):
        """One frame as a picture."""
        width, height = size or self.size(show)
        canvas = Canvas(width, height)
        self.paint(canvas, show, tag, frame, skip, shift)
        return canvas.image(ground)

    def paint(self, canvas, show: Show, tag, frame, skip=(), shift=(0, 0)):
        if show.figure:
            for image, part, x, y in M.figure(self.store, show.file).at(tag, frame / 30):
                if self.store.has(image) and part in self.store.sheet(image):
                    q = self.store.part(image, part)
                    canvas.draw(q, (1, 0, 0, 1, canvas.w / 2 + x + shift[0], canvas.h / 2 + y + shift[1]), q.w, q.h, .5, .5)
            return
        scene = M.scene(self.store, show.file)
        start = scene.tags[tag][0] if tag in scene.tags else 0
        if shift == (0, 0) and self._about_zero(show):
            shift = canvas.w / 2, canvas.h / 2
        if shift == (0, 0):
            scene.show(canvas, frame, start, skip)
        else:
            scene.draw(canvas, frame, (1, 0, 0, 1, *shift), start, skip=skip)

    def _about_zero(self, show: Show) -> bool:
        """Whether a scene is built around the point 0,0, for the game to put it onto its target; the others have the place of the target on the screen."""
        if show.kind in ("Bosses", "Theatre", "Grounds", "Dungeon maps"):
            return False
        place = lambda node: ((node.get("attrs") or {}).get("frame") or (0, 0))[:2]
        top = M.scene(self.store, show.file).tree
        below = [place(n) for node in top for n in node.get("children") or ()]
        return bool(below) and all(node.get("type") == "null" and abs(place(node)[0]) + abs(place(node)[1]) < 1 for node in top) \
            and all(abs(x) < 100 and abs(y) < 140 for x, y in below)

    def still(self, show: Show, skip=None):
        """A picture for lists: the first frame of an idle move, or a show in its middle, without the clear border."""
        tags = self.tags(show)
        tag = self.first_tag(tags)
        first, last, loop, _fps = tags[tag]
        frame = first if loop or show.figure else first + (last - first) * .45
        picture = cropped(self.draw(show, tag, frame, size=None if show.figure else (640, 640) if show.kind == "Bosses" else None,
                                    skip=M.SHADOW if skip is None else skip))
        self.store.forget()
        return picture

    # ---- maps
    @cached_property
    def map_numbers(self) -> list:
        return [n for n, files in self.shows("Dungeon maps").items() if any(s.part == "map" for s in files)]

    def place(self, number) -> str:
        return self.series(number)

    def map_label(self, number) -> str:
        return f"{number}  {self.series(number)}"

    def _map(self, number):
        show = next(s for s in self.shows("Dungeon maps")[number] if s.part == "map")
        tags = self.tags(show)
        return show, "idle" if "idle" in tags else next(iter(tags)), tags

    def map_image(self, number):
        """(picture, size of a square for marks). The whole map, though the phone shows a part of 320 x 480."""
        if number not in self._images:
            show, tag, tags = self._map(number)
            frame = tags[tag][0]
            box = measure(self.store, show, frame, EDGES)
            size = (max(1, min(SOFT_LIMIT, box[2] - box[0])), max(1, min(SOFT_LIMIT, box[3] - box[1])))
            canvas = Canvas(*size)
            self.paint(canvas, show, tag, frame, EDGES, (-box[0], -box[1]))
            self._images[number] = canvas.image((0, 0, 0)), 16
            while len(self._images) > 6:
                self._images.popitem(last=False)
        return self._images[number]

    def objects(self, number) -> dict:
        """What moves on a map, as marks; the game keeps no people, doors or chests in it."""
        show, tag, tags = self._map(number)
        left, top = measure(self.store, show, tags[tag][0], EDGES)[:2]
        out = []

        def walk(node, x, y):
            attrs = node.get("attrs") or {}
            frame = attrs.get("frame") or (0, 0, 0, 0)
            x, y = x + frame[0], y + frame[1]
            if node.get("name") in EDGES:
                return
            if node.get("type") in ("particle", "sprite", "abjson"):
                source = attrs.get({"particle": "particle", "sprite": "sprite", "abjson": "link"}[node["type"]]) or {}
                out.append({"x": int(x - left) // 16, "y": int(y - top) // 16, "name": node["name"], "what": node["type"],
                            "file": (source.get("file") or source.get("url") or "").rsplit("/", 1)[-1], "tag": source.get("action") or source.get("node") or ""})
            for child in node.get("children") or ():
                walk(child, x, y)
        for node in M.scene(self.store, show.file).tree:
            walk(node, 0, 0)
        return {"exits": [], "triggers": out, "people": [], "chests": []}

    def notes(self, number) -> list:
        show, tag, _tags = self._map(number)
        image = self.map_image(number)[0]
        pictures = sum(1 for node, _depth in M.scene(self.store, show.file).nodes() if node.get("type") == "image")
        return [f"{image.width} x {image.height} dots, {pictures} picture{'s' if pictures != 1 else ''} in layers", f"file {show.file[len(AB):]}",
                "", "The phone shows a part of 320 x 480 dots. Who stands where came from the server."]

    @staticmethod
    def line(_kind, item) -> str:
        words = {"particle": "light, smoke or water", "sprite": "a figure", "abjson": "a scene of its own"}[item["what"]]
        return f"{item['name']}: {words}, {item['file']}{' ' + item['tag'] if item['tag'] else ''}"

    @staticmethod
    def starts(_item, _summary) -> bool:
        return False

    # ---- text, pictures, sound
    def texts(self) -> dict:
        from .texts import sources
        return sources(self)

    def pictures(self, kind):
        from .pictures import pictures
        return pictures(self, kind)

    def picture_of(self, table, row):
        from .pictures import picture_of
        return picture_of(self, table, row)

    @cached_property
    def loops(self) -> Dict[str, dict]:
        """Song -> {start, end} of its loop in seconds."""
        return {name: loop for name, loop in M.music(self.store)}

    def _of_app(self, folder):
        return sorted((n for n in self.app or () if n.startswith(folder)), key=str.lower)

    def _app_bytes(self, name) -> bytes:
        with zipfile.ZipFile(self.app.path) as archive:
            return archive.read(name)

    @property
    def songs(self) -> list:
        out = []
        for name in self._of_app(SONGS):
            stem = name.rsplit("/", 1)[-1][:-4]
            loop = self.loops.get(stem)
            number = re.findall(r"\d+", stem)
            out.append({"name": stem, "number": stem[4:], "ext": ".ogg", "title": SERIES.get(number[0], "") if number else "",
                        "where": [f"loop from {loop['start']:.2f} to {loop['end']:.2f} seconds"] if loop else ["no loop is known"], "make": lambda n=name: self._app_bytes(n)})
        return out

    @property
    def samples(self) -> list:
        return [{"name": name.rsplit("/", 1)[-1][:-4], "ext": ".ogg", "make": lambda n=name: self._app_bytes(n)} for name in self._of_app(SOUNDS)]


class _Measure:
    """A canvas that only notes where something would be drawn; light that is added does not count."""

    def __init__(self):
        self.w = self.h = 0
        self.box = None

    def draw(self, _q, m, w, h, ax, ay, uv=None, colour=(1, 1, 1), alpha=1.0, add=False, wrap=False):
        if add or alpha <= 0:
            return
        a, b, c, d, x, y = m
        xs = [a * i + c * j + x for i in (-ax * w, (1 - ax) * w) for j in (-ay * h, (1 - ay) * h)]
        ys = [b * i + d * j + y for i in (-ax * w, (1 - ax) * w) for j in (-ay * h, (1 - ay) * h)]
        old = self.box or (min(xs), min(ys), max(xs), max(ys))
        self.box = (min(old[0], *xs), min(old[1], *ys), max(old[2], *xs), max(old[3], *ys))


def measure(store, show: Show, frame, skip=()) -> tuple:
    """(left, top, right, bottom) of the pictures of a scene, though the screen is smaller. Particles do not count."""
    ruler, scene = _Measure(), M.scene(store, show.file)
    particles = {node.get("name") for node, _depth in scene.nodes() if node.get("type") == "particle"}
    scene.draw(ruler, frame, start=frame, skip={*skip, *particles})
    box = ruler.box or (0, 0, *scene.size)
    return tuple(int(round(v)) for v in box)


def _natural(show: Show):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", show.part)], show.file


def game_of(data, key: str = KEY) -> Optional[FfrkGame]:
    """The loaded game, made once for the files that are loaded."""
    title, app = data.titles.get(KEY), data.titles.get(APP)
    if title is None:
        return None
    game = getattr(title, "game", None)
    if game is None or game.app is not app:
        game = title.game = FfrkGame(title, app)
        from .port import remember
        remember(game)
    return game
