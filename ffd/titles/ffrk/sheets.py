"""Every figure of Record Keeper as a sheet of Final Fantasy Dimensions (Android), into folders by game and character. Nobody of that game is replaced.

``Characters/Final Fantasy VII/Cloud/Cloud 107001 battle.png``, ``Monsters/Final Fantasy V/Iron Claw/Iron Claw 205001_1.png``; ``index.csv`` lists all.

* ``battle``: the sheet of a job, 512 x 512, and ``battle menu``, its small sheet: heroes and outfits.
* ``field``: a member's own sheet, 256 x 512, with the walk in four directions: heroes with a figure of the theatre, and all other people of the theatre.
* ``small``: heroes shrunk (``mini``) and as frogs, in the order of a battle sheet.
* ``monster``: a still picture like ``mon{model}_{variant}``: twice the size, at the top left of a canvas whose sides are powers of two.

The layout of the character sheets is read from the user's Android files, like every port (``ports.convert``). Monsters need none.
"""
from __future__ import annotations

import csv
import hashlib
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Callable, Dict, Iterable, List, NamedTuple, Optional, Tuple

from PIL import Image

from . import port
from .data import FfrkGame, Show
from .drawing import M, Canvas

CHARACTERS, MONSTERS = "Characters", "Monsters"
#: what can be chosen -> its label
WHAT = {"battle": "Battle sheets, with the small sheets of the menus", "field": "Own sheets: walks in four directions, also people of the theatre",
        "small": "Shrunk and as frogs", "monster": "Monsters: bosses, enemies and summoned beasts"}
#: a sheet of characters -> (its layout, stem of the Android sheet with that layout)
LAYOUTS = {"battle": ("battle", "fldchr30_0"), "field": ("field", "fldchr13_0"), "mini": ("battle", "fldchr30_0"), "frog": ("battle", "fldchr30_0")}
#: first words that say what somebody is, not who
TITLES = frozenset("Black Blue Captain Cid Dark Doctor Dr General Green Guard Judge King Knight Lady Lord Magic Master Princess Queen Red Sir The Warrior White".split())
EXTRAS = ("battle", "field", "mini", "frog")
INDEX = ("kind", "game", "character", "number", "name", "sheet", "file", "width", "height", "colours", "format", "source", "notes")


class Sheet(NamedTuple):
    """One sheet that can be written."""
    kind: str                              # CHARACTERS or MONSTERS
    game: str                              # folder
    who: str                               # folder in it
    number: int
    name: str
    what: str                              # battle, field, mini, frog, monster
    part: str                              # which of several files of one number
    files: Tuple[str, ...]

    @property
    def group(self) -> str:
        return "small" if self.what in ("mini", "frog") else self.what

    @property
    def folder(self) -> str:
        return f"{self.kind}/{self.game}/{self.who}"

    @property
    def stem(self) -> str:
        words = [self.name or self.who.rsplit(" ", 1)[0]]
        words += [self.part or str(self.number)] if self.what == "monster" else [str(self.number), self.what, self.part]
        return clean(" ".join(w for w in words if w))


class Made(NamedTuple):
    """A finished picture: end of the file's name, picture, logical size, file of the game (or nothing) and its format."""
    suffix: str
    image: Image.Image
    raw: bytes
    container: str


def clean(name: str) -> str:
    """A name that Windows takes for a file or a folder."""
    name = re.sub(r"\s*/\s*", ", ", name)
    return re.sub(r'[<>:"\\|?*\x00-\x1f]', "", re.sub(r"\s+", " ", name)).strip(" .")[:90].rstrip(" .") or "Unnamed"


def game_folder(series: str) -> str:
    """``FF VII`` -> ``Final Fantasy VII``."""
    return clean(re.sub(r"\bFF\b", "Final Fantasy", series)) if series and series != "other series" else "Other"


#: one person whom the list of names spells in two ways
SPELLINGS = {"Ysthola": "Yshtola"}


def people(names: Iterable[str]) -> Dict[str, str]:
    """Name of a hero or an outfit -> the person, among the names of one game: ``Cloud Cloudy Wolf`` is Cloud, and two Cecils without a plain one are Cecil."""
    names, first = sorted(set(names)), defaultdict(set)
    plain = {name: min((other for other in names if name == other or name.startswith(other + " ")), key=len) for name in names}
    word = {name: SPELLINGS.get(name.split()[0], name.split()[0]) for name in names}
    for name in plain.values():
        first[word[name]].add(name)
    return {name: word[name] if len(first[word[name]]) > 1 and word[name] not in TITLES else plain[name] for name in names}


def beast(name: str, series: str) -> str:
    """``Garland I`` in the folder of the first game is Garland."""
    return re.sub(rf" {series.split()[-1]}(?=$| /)", "", name) if series else name


def _characters(game: FfrkGame) -> List[Sheet]:
    figures, known = [], port.sources(game)
    for number, source in known.items():
        figures.append((number, "battle", "", (source.figure,)))
        for show in game.shows("Heroes")[number]:
            if show.part in ("mini", "frog"):
                figures.append((number, show.part, "", (show.file,)))
    for number, shows in game.shows("Theatre figures").items():
        for show in shows:
            if show.part.startswith("sa_"):
                continue                                    # a flash or a hand of a scene
            part = show.part[len(str(number)):].strip("_") if show.part.startswith(str(number)) else show.part
            part = part.replace("kousoku", "bound").replace("_", " ")
            turning = port._turns(game, show.file)
            if number in known and not turning:
                continue                                    # a gesture of a hero, who has whole figures
            figures.append((number, "field", part, (show.file, known[number].figure) if number in known else (show.file,)))
    names, by_game = {n: game.show_name("Heroes", n) for n, *_ in figures}, defaultdict(set)
    for number, name in names.items():
        if name and not name.startswith("("):
            by_game[game.series(number, "Heroes")].add(name)
    person = {series: people(found) for series, found in by_game.items()}
    out = []
    for number, what, part, files in figures:
        series = game.series(number, "Heroes")
        name = names[number] if not names[number].startswith("(") else ""
        who = re.sub(rf" {re.escape(series)}( \d+)?$", "", person[series][name]) if name else f"Unnamed {number}"
        out.append(Sheet(CHARACTERS, game_folder(series), clean(who), number, name, what, part, files))
    return out


def _monsters(game: FfrkGame) -> List[Sheet]:
    out = []
    for kind in ("Bosses", "Enemies", "Summons"):
        for number, shows in game.shows(kind).items():
            name = game.show_name(kind, number)
            name = "" if name.startswith("(") else beast(name, game.series(number, kind))
            for show in shows:
                if kind != "Enemies" and (show.figure or not re.fullmatch(rf"{number}(_\d+)?", show.part)):
                    continue                                # a wheel, a flash, a move of its own
                if number // 100000 == 6 and show.part.endswith("_2"):
                    continue                                # the gear behind the bosses of magicite dungeons
                out.append(Sheet(MONSTERS, game_folder(game.series(number, kind)), clean(name) if name else f"Unnamed {number}", number, name, "monster", show.part, (show.file,)))
    return out


def sheets(game: FfrkGame) -> List[Sheet]:
    """Everything that can be written, in the order of games, people and numbers."""
    kept = getattr(game, "_sheets", None)
    if kept is None:
        order = {name: i for i, name in enumerate(dict.fromkeys(game_folder(s) for s in _order()))}
        kept = game._sheets = sorted(_characters(game) + _monsters(game), key=lambda s: (s.kind, order.get(s.game, 99), s.game, s.who.startswith("Unnamed"), s.who, s.number,
                                                                                       EXTRAS.index(s.what) if s.what in EXTRAS else 9, s.part))
    return kept


def _order():
    from .data import SERIES
    return [SERIES[k] for k in sorted(SERIES)]


# ------------------------------------------------------------- monsters
class Straight(Canvas):
    """Parts of a boss that are turned or stretched by next to nothing are drawn as they are, dot for dot: the still picture then has the dots of the original."""
    LIMIT = .06

    def __init__(self, width, height, size=1.0):
        super().__init__(width, height)
        self.size = size                                    # how much the game enlarges the whole boss; that is taken back

    def draw(self, q, m, w, h, ax, ay, *more, **named):
        a, b, c, d, x, y = m
        if self.size != 1:
            a, b, c, d = (v / self.size for v in (a, b, c, d))
            x, y = self.w / 2 + (x - self.w / 2) / self.size, self.h / 2 + (y - self.h / 2) / self.size
        if abs(b) < self.LIMIT and abs(c) < self.LIMIT and abs(abs(a) - 1) < self.LIMIT and abs(abs(d) - 1) < self.LIMIT:
            a, d = 1 if a > 0 else -1, 1 if d > 0 else -1
            left, top = x + (-ax * w if a > 0 else (ax - 1) * w), y + (-ay * h if d > 0 else (ay - 1) * h)
            x, y, b, c = x + round(left) - left, y + round(top) - top, 0, 0
        return super().draw(q, (a, b, c, d, x, y), w, h, ax, ay, *more, **named)


class _Unrest:
    """A canvas that adds up how far the parts of a frame are turned or stretched, by their size."""

    def __init__(self, size):
        (self.w, self.h), self.sum, self.sizes = size, 0.0, defaultdict(float)

    def draw(self, _q, m, w, h, _ax, _ay, uv=None, colour=(1, 1, 1), alpha=1.0, add=False, wrap=False):
        if alpha > 0:
            a, b, c, d = m[:4]
            self.sizes[round(math.sqrt(abs(a * d - b * c)), 2)] += w * h
            self.sum += w * h * (abs(abs(a) - 1) + abs(b) + abs(c) + abs(abs(d) - 1) + (1 - min(alpha, 1)) + bool(add))

    def size(self) -> float:
        """The enlargement that most of the picture shares, 1 where there is none. Less than three quarters is a photograph of a rock or a bubble, not a boss."""
        size, area = max(self.sizes.items(), key=lambda t: t[1], default=(1, 0))
        near = sum(n for s, n in self.sizes.items() if abs(s - size) < .03)
        return size if .75 <= size <= 2 and abs(size - 1) > Straight.LIMIT and near > .6 * sum(self.sizes.values()) else 1.0


ROOM = (1024, 1024)
#: a figure of the theatre with more dots than this in a row is a dragon or a machine, not a person
GIANT = 34


def monster(game: FfrkGame, file: str) -> Optional[Image.Image]:
    """A still picture of a boss, an enemy or a beast, one dot for one, without its shadow: the calmest frame of its idle move, since a boss is put together from parts."""
    show = Show("Summons" if "/summon/" in file else "Bosses", 0, "", file)
    tags = game.tags(show)
    tag = game.first_tag(tags)
    first, last, _loop, _fps = tags[tag]
    frame, size, room, calm = first, 1.0, (200, 200) if show.figure else ROOM, _calm(game, file)
    if not show.figure:
        def unrest(f):
            ruler = _Unrest(room)
            game.paint(ruler, show, tag, f, skip=calm)
            return round(ruler.sum, 1), f
        size = _Unrest(room)
        game.paint(size, show, tag, first, skip=calm)
        size = size.size()
        frame = min(map(unrest, range(int(first), int(last) + 1, max(1, (int(last) - int(first)) // 40))))[1]
    canvas = Straight(*room, size)
    game.paint(canvas, show, tag, frame, skip=calm)
    image = canvas.image()
    game.store.forget()
    box = image.getchannel("A").getbbox()
    return image.crop(box) if box else None


def _calm(game, file) -> set:
    """Shadow and light: not part of the picture."""
    if file.endswith(".sajson"):
        return set(M.SHADOW)
    return {*M.SHADOW, *(node.get("name") for node, _depth in M.scene(game.store, file).nodes() if node.get("type") == "particle" or re.search(r"(^|_)shadow", str(node.get("name")).lower()))}


# ------------------------------------------------------------- making and writing
def make(game: FfrkGame, sheet: Sheet, base=None, encode: bool = False) -> Tuple[List[Made], List[str]]:
    """The pictures of a sheet and what there is to say about them. ``base`` are the Android files; ``encode`` adds the files of the game."""
    from ...ports import convert
    from ...ports.model import DEFAULTS, PortItem
    def still(*notes):
        image = monster(game, sheet.files[0])
        if image is None:
            return [], ["nothing is drawn while it stands still"]
        canvas, _place, content = convert.place(image, DEFAULTS["monster"])
        raw, container, more = convert.encode(canvas, "ICP", 1, content) if encode else (b"", "", [])
        return [Made("", canvas, raw, container)], [*notes, *more]
    if sheet.what == "monster":
        return still()
    if base is None or not base.file("btlanm_sp.dat") or not base.file("field_anm.dat"):
        raise LookupError("The layout of character sheets is read from Final Fantasy Dimensions for Android: load main.obb in Project > Sources")
    layout, stem = LAYOUTS[sheet.what]
    model, variant = re.fullmatch(r"fldchr(\d+)_(\d+)", stem).groups()
    port.remember(game)
    if sheet.what == "field" and max(monster(game, sheet.files[0]).size, default=0) > GIANT:
        return still("too large for a sheet of people: a still picture")
    source = {**port.item_source(game, sheet.number, layout), "files": list(sheet.files)}
    item = PortItem("character", source, {"mode": "replace", "id": int(model), "variant": int(variant)}, {"spec": "auto", "menu_sheet": True})
    done = convert.convert_item(item, None, base, {}, stem=stem, encode_files=encode)
    out = [Made("", done.image, done.raw, done.container if encode else "")]
    out += [Made(" menu", extra.image, extra.raw, extra.container if encode else "") for extra in done.extra]
    out = [one for one in out if one.image.getbbox()]
    if not out:
        return [], ["its picture is not in the files"]
    return out, list(dict.fromkeys(n for n in done.notes if not n.startswith(("spec ", "+ "))))


def write(game: FfrkGame, base, folder: Path, chosen: Iterable[Sheet], files: bool = False, log: Callable = print, stopped: Callable = lambda: False,
          progress: Callable = lambda done, all_: None) -> int:
    """Write the sheets below ``folder`` with an ``index.csv``; returns the number of pictures. Of equal pictures of one person only the first is written."""
    folder, chosen, rows, total, seen = Path(folder), list(chosen), [], 0, {}
    folder.mkdir(parents=True, exist_ok=True)
    for i, sheet in enumerate(chosen):
        if stopped():
            log("stopped")
            break
        progress(i, len(chosen))
        head = [sheet.kind, sheet.game, sheet.who, sheet.number, sheet.name]
        source = " + ".join(f.split("lang/ab/", 1)[-1] for f in sheet.files)
        try:
            made, notes = make(game, sheet, base, files)
        except (ValueError, KeyError, IndexError) as exc:
            made, notes = [], [f"cannot be read: {exc}"]
        if not made:
            log(f"{sheet.folder}/{sheet.stem}: {'; '.join(notes)}")
            rows.append([*head, sheet.what, "", "", "", "", "", source, "; ".join(notes)])
        for one in made:
            same = (sheet.what, one.suffix, one.image.size, hashlib.md5(one.image.tobytes()).digest())
            stem, mark = sheet.stem + one.suffix, (sheet.folder, same)
            if not sheet.name and (sheet.kind, sheet.game, same) in seen:
                mark = sheet.kind, sheet.game, same         # nobody knows a name, and the picture is there already
            if mark in seen:
                rows.append([*head, sheet.what + one.suffix, "", *one.image.size, "", "", source, f"the same picture as {seen[mark]}"])
                continue
            path = folder / sheet.folder / f"{stem}.png"
            n = 2
            while str(path).lower() in seen:
                path, n = path.with_name(f"{stem} ({n}).png"), n + 1
            seen[mark] = seen[str(path).lower()] = path.name
            seen.setdefault((sheet.kind, sheet.game, same), path.name)
            path.parent.mkdir(parents=True, exist_ok=True)
            one.image.save(path)
            if one.raw:
                path.with_suffix(".dat").write_bytes(one.raw)
            colours = one.image.getcolors(1 << 20) or ()
            rows.append([*head, sheet.what + one.suffix, path.relative_to(folder).as_posix(), *one.image.size, sum(1 for _n, c in colours if c[3]), one.container, source, "; ".join(notes)])
            total += 1
    progress(len(chosen), len(chosen))
    _index(folder / "index.csv", rows)
    return total


def _index(path: Path, rows: List[list]) -> None:
    """What was written into the folder before stays in the list."""
    place = lambda row: (str(row[3]), str(row[5]), str(row[11]))
    fresh, old = {place(row) for row in rows}, []
    if path.is_file():
        with open(path, newline="", encoding="utf-8-sig") as f:
            old = [row for row in list(csv.reader(f))[1:] if len(row) == len(INDEX) and place(row) not in fresh]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows([INDEX, *old, *rows])
