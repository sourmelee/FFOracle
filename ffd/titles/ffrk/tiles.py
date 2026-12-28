"""Dungeon maps of Record Keeper as tilesets of Final Fantasy Dimensions (Android).

The app keeps a dungeon map as whole pictures, but most of them were built from squares of 16 x 16 dots. This takes them apart again:

1. ``planes``: the pictures of a map dot for dot, ground and overhead apart (the game draws them 1.5 or 2 times as large, that is taken back).
2. ``cut``: the grid is where the fewest different squares are; every square is kept once, and squares that only differ in the pattern of their shading are one.
3. ``build``: maps of a game that share squares share a sheet of 255 squares; a map with more gets several (a map of Dimensions can load two). ``arrange`` lays the squares down so that whole things stay whole.

A sheet is 512 x 512 like ``mc{number}_{look}``: 16 x 16 squares of 32 dots, every dot of Record Keeper 2 x 2. Square 0 stays empty, because tile word 0 draws nothing. The layout of every map is kept as
tile words (sheet << 8 | square), the form of Dimensions' maps. What a square does (walking, water) is not in the app's files; it was the server's or nobody's.
"""
from __future__ import annotations

import csv
import json
from collections import OrderedDict, defaultdict
from pathlib import Path
from typing import Callable, Dict, List, NamedTuple, Optional, Tuple

import numpy as np
from PIL import Image

from .arrange import arrange
from .data import FfrkGame
from .drawing import M
from .sheets import clean, game_folder

DOTS, ACROSS, ROOM = 16, 16, 255                             # dots of a square, squares in a row, squares of a sheet beside the empty one
#: squares that differ by so little, of 255, that nobody sees it: taken for one where that saves a sheet
UNSEEN = 3
#: a map whose squares do not fit into two sheets may take squares for equal that differ by up to this (see ``_unlike``)
ALIKE = (3, 5, 7, 10)
#: a map of Dimensions loads two sheets at a time; one with more squares than that still gives sheets to draw with, up to this many
SHEETS = 8
#: two maps share a sheet when at least this part of the smaller one's squares is the same
SHARED = .25


#: a layer that covers nowhere more than this, of 255, is light or mist: it would fill a sheet with squares that nobody can use
LIGHT = 200


class Plane(NamedTuple):
    pixels: np.ndarray                     # height x width x 4
    over: bool                             # above the characters


class Cut(NamedTuple):
    """A map in squares."""
    number: int
    width: int
    height: int
    squares: np.ndarray                    # count x 16 x 16 x 4
    layers: Tuple[Tuple[np.ndarray, bool], ...]     # (height x width of numbers into squares, -1 for nothing; overhead)
    tolerance: int
    notes: Tuple[str, ...]


class Layout(NamedTuple):
    """A map in tile words."""
    number: int
    width: int
    height: int
    layers: Tuple[Tuple[np.ndarray, bool], ...]
    tolerance: int
    notes: Tuple[str, ...]


class Tileset(NamedTuple):
    game: str
    number: int                            # of its first map, gives the name
    sheets: Tuple[np.ndarray, ...]         # 256 x 16 x 16 x 4 each
    used: Tuple[int, ...]                  # squares in each
    maps: Tuple[Layout, ...]
    colours: Tuple[int, ...]               # colours that each sheet had; more than 256 were brought down
    change: Tuple[float, ...]              # by how much a dot changed for that on average, of 255


# ------------------------------------------------------------- 1. the pictures of a map
class _Recorder:
    """A canvas that only writes down what would be drawn."""

    def __init__(self):
        self.w = self.h = 4096
        self.found = []

    def draw(self, q, m, w, h, ax, ay, uv=None, colour=(1, 1, 1), alpha=1.0, add=False, wrap=False):
        self.found.append((q, m, w, h, ax, ay, uv, colour, alpha, add))


def _layers(tree) -> list:
    """The nodes that hold the layers of a map, from the ground up."""
    nodes = list(tree)
    while len(nodes) == 1 or (nodes and not any("layer" in str(n.get("name")) for n in nodes) and any(n.get("children") for n in nodes)):
        nodes = [c for n in nodes for c in n.get("children") or ()]
    return nodes


def planes(game: FfrkGame, number: int) -> Tuple[List[Plane], List[str]]:
    """The pictures of a map in its own dots, from the ground up, and what was left out."""
    show = next((s for s in game.shows("Dungeon maps")[number] if s.part == "map"), None)
    if show is None:
        return [], ["no map"]
    scene = M.scene(game.store, show.file)
    layers, groups, over = _layers(scene.tree), [], False
    layers, names = [n for n in layers if "map_ui" not in str(n.get("name"))], {n.get("name") for n in layers}
    tags = game.tags(show)
    tag = game.first_tag(tags)
    for node in layers:
        recorder = _Recorder()
        game.paint(recorder, show, tag, tags[tag][0], skip=names - {node.get("name")})
        groups.append((over, recorder.found))
        over = over or "char_layer" in str(node.get("name"))
    area, exact = defaultdict(float), {}
    for _over, found in groups:
        for q, m, w, h, _ax, _ay, uv, _c, alpha, add in found:
            if alpha > .9 and not add and abs(m[1]) + abs(m[2]) < .01 and m[0] > 0 and m[3] > 0 and abs(m[0] - m[3]) < .01 and _wide(q, uv) and m[0] * w / _wide(q, uv) > .2:
                at = m[0] * w / _wide(q, uv)
                area[round(at, 2)] += w * h * m[0] ** 2
                exact.setdefault(round(at, 2), at)
    if not area:
        return [], ["no picture that stands still"]
    size, out, left_out = exact[max(area, key=area.get)], [], 0
    whole = [d for _o, found in groups for d in found if _fits(d, size)]
    x0, y0 = min(_corner(d, size)[0] for d in whole), min(_corner(d, size)[1] for d in whole)
    x1, y1 = max(_corner(d, size)[2] for d in whole), max(_corner(d, size)[3] for d in whole)
    if (x1 - x0) * (y1 - y0) > 1 << 24:
        return [], ["too large"]
    for over, found in groups:
        first = True
        for d in found:
            if not _fits(d, size):
                left_out += d[8] > .02
                continue
            a, b, c, e = _corner(d, size)
            piece = _piece(d)
            if first or (c - a) * (e - b) > .3 * (x1 - x0) * (y1 - y0):
                out.append(Plane(np.zeros((y1 - y0, x1 - x0, 4), np.uint8), over))
                first = False
            _lay(out[-1].pixels, piece, a - x0, b - y0)
    return [p for p in out if p.pixels[..., 3].any()], [f"{left_out} moving or shining pictures are not in it"] if left_out else []


def _wide(q, uv) -> float:
    return uv[2] if uv else q.w                             # uv: x, y, width, height in dots


def _fits(d, size) -> bool:
    """A picture that lies there in the dots of the map."""
    q, m, w, _h, _ax, _ay, uv, _colour, alpha, add = d
    return alpha > .9 and not add and abs(m[1]) + abs(m[2]) < .01 and m[0] > 0 and m[3] > 0 and _wide(q, uv) > 0 and abs(m[0] * w / _wide(q, uv) - size) < .02


def _corner(d, size) -> Tuple[int, int, int, int]:
    q, m, w, h, ax, ay, uv, *_ = d
    left, top = round((m[4] - ax * w * m[0]) / size), round((m[5] - ay * h * m[3]) / size)
    high, wide, _four = _piece(d).shape
    return left, top, left + wide, top + high


def _piece(d) -> np.ndarray:
    q, uv, colour = d[0], d[6], d[7]
    out = q.pixels
    if uv:
        x, y, w, h = (round(v) for v in uv)
        out = out[max(0, y):y + h, max(0, x):x + w]
    if min(colour) < .99:                                   # a map in another light
        out = np.rint(out * np.array([*colour, 1], np.float32)).astype(np.uint8)
    return out


def _lay(ground, piece, x, y):
    """Put a picture over what is there."""
    here = ground[y:y + piece.shape[0], x:x + piece.shape[1]].astype(np.float32)
    alpha, below = piece[..., 3:] / 255, here[..., 3:] / 255
    whole = alpha + below * (1 - alpha)
    colours = np.divide(piece[..., :3] * alpha + here[..., :3] * below * (1 - alpha), whole, out=np.zeros_like(here[..., :3]), where=whole > 0)
    ground[y:y + piece.shape[0], x:x + piece.shape[1]] = np.rint(np.concatenate((colours, whole * 255), axis=2))


# ------------------------------------------------------------- 2. squares
_R = np.random.default_rng(16)
_DOWN, _RIGHT = (_R.integers(1, 1 << 63, DOTS, dtype=np.uint64) | np.uint64(1) for _ in range(2))


def _marks(pixels) -> np.ndarray:
    """A number for the square at every place of a picture; equal squares have equal numbers, empty ones 0."""
    v = np.zeros(pixels.shape[:2], np.uint64)
    for channel in range(4):
        v = v << np.uint64(8) | pixels[..., channel].astype(np.uint64)
    v[pixels[..., 3] == 0] = 0
    v = (v ^ (v >> np.uint64(13))) * np.uint64(0x9E3779B97F4A7C15)
    v ^= v >> np.uint64(29)
    high, wide = v.shape
    row, out = np.zeros((high, wide - DOTS + 1), np.uint64), np.zeros((high - DOTS + 1, wide - DOTS + 1), np.uint64)
    for i in range(DOTS):
        row += v[:, i:wide - DOTS + 1 + i] * _RIGHT[i]
    for i in range(DOTS):
        out += row[i:high - DOTS + 1 + i] * _DOWN[i]
    return out


def _grid(pictures) -> Tuple[int, int]:
    """How far the squares are moved to the right and down: where the fewest different ones are."""
    marks = [_marks(p) for p in pictures]
    best = min((np.unique(np.concatenate([m[y::DOTS, x::DOTS].ravel() for m in marks])).size, (x + y) % DOTS > 0, y, x) for y in range(DOTS) for x in range(DOTS))
    return best[3], best[2]


def _split(pictures, x, y) -> Tuple[np.ndarray, List[np.ndarray]]:
    """(different squares, for every picture their numbers by place)."""
    kept, known, numbers = [], {}, []
    for p in pictures:
        rows, columns = (p.shape[0] - y) // DOTS, (p.shape[1] - x) // DOTS
        cells = p[y:y + rows * DOTS, x:x + columns * DOTS].reshape(rows, DOTS, columns, DOTS, 4).swapaxes(1, 2)
        out = np.full((rows, columns), -1, np.int32)
        for r, c in zip(*np.nonzero(cells[..., 3].any(axis=(2, 3)))):
            cell = cells[r, c]
            at = known.setdefault(cell.tobytes(), len(kept))
            if at == len(kept):
                kept.append(cell.copy())
            out[r, c] = at
        numbers.append(out)
    return np.stack(kept) if kept else np.zeros((0, DOTS, DOTS, 4), np.uint8), numbers


def _looks(squares) -> Tuple[np.ndarray, np.ndarray]:
    """What the eye sees of squares: (mean colour of every 4 x 4 dots, the dots at half size), both with colours as strong as they are drawn."""
    seen = squares.astype(np.float32)
    seen[..., :3] *= seen[..., 3:] / 255
    halves = seen.reshape(-1, 8, 2, 8, 2, 4).mean(axis=(2, 4))
    return halves.reshape(-1, 4, 2, 4, 2, 4).mean(axis=(2, 4)).reshape(len(squares), -1), halves.reshape(len(squares), -1)


def _unlike(one, many) -> np.ndarray:
    """How far squares look apart, of 255. Shading in many maps is a pattern of single dots, which makes two equal floors differ in nearly every dot; in the mean of a few dots that is gone, while a small stone is not."""
    return np.maximum(np.abs(many[0] - one[0]).max(axis=1), 1.5 * np.abs(many[1] - one[1]).mean(axis=1))


def _merged(squares, often, limit, most=1 << 30) -> np.ndarray:
    """For every square the one that stands for it: the commonest first, each takes all that look like it. Ends early with more than ``most``."""
    blocks, halves = _looks(squares)
    stands, left, kept = np.full(len(squares), -1, np.int32), np.argsort(-often, kind="stable"), 0
    while len(left) and kept <= most:
        one = left[0]
        far = _unlike((blocks[one], halves[one]), (blocks[left], halves[left]))
        far[0] = 0
        stands[left[far <= limit]] = one
        left, kept = left[far > limit], kept + 1
    stands[left] = left
    return stands


def _less(squares, numbers, limit) -> Tuple[np.ndarray, List[np.ndarray]]:
    """Squares and numbers after squares that look alike were taken for one."""
    often = sum(np.bincount(n[n >= 0], minlength=len(squares)) for n in numbers)
    stands = _merged(squares, often, limit)
    kept, to = np.unique(stands, return_inverse=True)
    to = np.append(to, -1)
    return squares[kept], [to[n].astype(np.int32) for n in numbers]


def cut(game: FfrkGame, number: int) -> Tuple[Optional[Cut], List[str]]:
    """A map in squares, or nothing and the reason."""
    found, notes = planes(game, number)
    solid = [p for p in found if p.pixels[..., 3].max() > LIGHT]
    if not found:
        return None, notes
    if solid and len(solid) < len(found):
        notes.append("light and mist over the map are not in it")
        found = solid
    ground, over = [p.pixels for p in found if not p.over], [p.pixels for p in found if p.over]
    if not ground:
        ground, over = over[:1], over[1:]
    flat = lambda many: [_flat(many)] if len(many) > 1 else many
    ways = [(ground, over)] if len(ground) + len(over) <= 3 else []
    if len(ground) > 1 or len(over) > 1:
        ways += [(a, b) for a, b in ((flat(ground), over), (ground, flat(over)), (flat(ground), flat(over))) if len(a) + len(b) <= 3]
    best = None
    for a, b in ways or [(flat(ground), flat(over))]:
        pictures = [np.pad(_clear(p), ((DOTS, 2 * DOTS), (DOTS, 2 * DOTS), (0, 0))) for p in (*a, *b)]
        x, y = _grid(pictures)
        squares, numbers = _split(pictures, x, y)
        if best is None or len(squares) < len(best[0]):
            best = squares, numbers, pictures, x, y, len(a)
    squares, numbers, pictures, x, y, below = best
    different, tolerance = len(squares), 0
    if different > 2 * ROOM:                                # shaded with a pattern of dots: look for equal squares as the eye does
        ways = []
        for tolerance in ALIKE:
            ways.append((-(-len((less := _less(squares, numbers, tolerance))[0]) // ROOM), tolerance, less))
            if ways[-1][0] <= 2:
                break
        _sheets, tolerance, (squares, numbers) = min(ways, key=lambda way: way[:2])      # the fewest sheets, and for that the least difference
        if len(squares) > SHEETS * ROOM:
            return None, [f"{different} different squares, {len(squares)} that look different: painted, not built from tiles"]
        if len(squares) > 2 * ROOM:
            notes.append(f"{-(-len(squares) // ROOM)} sheets, but a map of Dimensions loads two at a time: for drawing, not for this map as a whole")
    elif different > ROOM:
        less = _less(squares, numbers, UNSEEN)
        if len(less[0]) <= ROOM:
            (squares, numbers), tolerance = less, UNSEEN
    if tolerance:
        notes.append(f"{different} different squares, {len(squares)} after squares that look alike (up to {tolerance} of 255 apart) were taken for one")
    used = np.any([n >= 0 for n in numbers], axis=0)
    rows, columns = np.flatnonzero(used.any(axis=1)), np.flatnonzero(used.any(axis=0))
    area = np.s_[rows[0]:rows[-1] + 1, columns[0]:columns[-1] + 1]
    layers = tuple((n[area], i >= below) for i, n in enumerate(numbers) if (n[area] >= 0).any())
    if len(squares) > .8 * sum(int((n >= 0).sum()) for n in numbers):
        notes.append("nearly every square is there once: a painting, of little use for other maps")
    return Cut(number, layers[0][0].shape[1], layers[0][0].shape[0], squares, layers, tolerance, tuple(notes)), notes


def _clear(p) -> np.ndarray:
    p = p.copy()
    p[p[..., 3] == 0] = 0
    return p


def _flat(many) -> np.ndarray:
    out = many[0].copy()
    for p in many[1:]:
        _lay(out, p, 0, 0)
    return out


# ------------------------------------------------------------- 3. sheets
def reduced(sheet: np.ndarray) -> Tuple[np.ndarray, int, float]:
    """(sheet with up to 256 colours, as every sheet of the Android game has; colours before; average change of a drawn dot). Nothing is dithered: equal squares and even floors stay even."""
    dots = _clear(sheet).reshape(-1, 4)
    colours, numbers, count = np.unique(dots, axis=0, return_inverse=True, return_counts=True)
    if len(colours) <= 256:
        return dots.reshape(sheet.shape), len(colours), 0.0
    drawn = colours[:, 3] > 0
    c, n = colours[drawn].astype(np.float32), count[drawn].astype(np.float32)
    seen = c * np.concatenate((np.repeat(c[:, 3:] / 255, 3, axis=1), np.ones((len(c), 1), np.float32)), axis=1)     # what is hardly visible counts for little
    middle = [int(i) for i in np.argsort(-n, kind="stable")[:96]]                          # the commonest colours, then always the one that is farthest from all
    far = np.min([((seen - seen[i]) ** 2).sum(axis=1) for i in middle], axis=0)
    weight = np.minimum(n, 64) ** .5
    while len(middle) < 255:
        middle.append(int((far * weight).argmax()))
        far = np.minimum(far, ((seen - seen[middle[-1]]) ** 2).sum(axis=1))
    centre = c[middle]
    for _turn in range(12):
        shown = centre * np.concatenate((np.repeat(centre[:, 3:] / 255, 3, axis=1), np.ones((255, 1), np.float32)), axis=1)
        near = ((seen ** 2).sum(axis=1)[:, None] - 2 * seen @ shown.T + (shown ** 2).sum(axis=1)).argmin(axis=1)
        whole = np.bincount(near, n, 255)
        for i in range(4):
            centre[:, i] = np.where(whole > 0, np.bincount(near, n * c[:, i], 255) / np.maximum(whole, 1), centre[:, i])
    final = np.zeros_like(colours)
    final[drawn] = np.clip(np.rint(centre), 0, 255).astype(np.uint8)[near]
    final[drawn, 3] = np.maximum(final[drawn, 3], 1)
    change = float((np.abs(final[drawn].astype(np.float32) - c).mean(axis=1) * n).sum() / n.sum())
    return final[numbers.reshape(-1)].reshape(sheet.shape), len(colours), change


def build(game: FfrkGame, series: str, log: Callable = lambda _line: None, stopped: Callable = lambda: False) -> Tuple[List[Tileset], Dict[int, str]]:
    """(tilesets of a game, maps without one with the reason). The result is kept."""
    kept = game.__dict__.setdefault("_tilesets", {})
    if series in kept:
        return kept[series]
    groups, missing = [], {}
    for number in maps_of(game).get(series, ()):
        if stopped():
            return [], {}
        log(number)
        found, notes = cut(game, number)
        game.store.forget()
        if found is None:
            missing[number] = "; ".join(notes)
            continue
        keys = [s.tobytes() for s in found.squares]
        mine, best = set(keys), None
        for group in groups:                                # larger ones share only when they are nearly the same map
            same, whole = len(mine & group[0].keys()), len(mine | group[0].keys())
            if whole <= ROOM * -(-max(len(mine), len(group[0])) // ROOM) and same >= (SHARED if whole <= ROOM else .9) * min(len(mine), len(group[0])) and (best is None or same > best[0]):
                best = same, group
        if best is None:
            best = 0, ({}, [])
            groups.append(best[1])
        squares, maps = best[1]
        for key in keys:
            squares.setdefault(key, len(squares))
        maps.append((found, [squares[key] for key in keys]))
    out = []
    for squares, maps in groups:
        layers = [(np.where(n >= 0, np.array(to + [-1])[n], -1), over) for found, to in maps for n, over in found.layers]
        pictures = np.stack([np.frombuffer(key, np.uint8).reshape(DOTS, DOTS, 4) for key in squares])
        lies, words = arrange(len(squares), layers, pictures, -(-len(squares) // ROOM))
        pictures, words = np.concatenate((pictures, np.zeros_like(pictures[:1]))), np.append(words, 0)     # the last one is "nothing"
        sheets, used, colours, change = [], [], [], []
        for s, place in enumerate(lies):
            sheet, before, by = reduced(pictures[place.ravel()])
            sheets.append(sheet)
            colours.append(before)
            change.append(by)
            used.append(int((words[:-1] >> 8 == s).sum()))
        layouts, at = [], 0
        for found, _to in maps:
            layouts.append(Layout(found.number, found.width, found.height, tuple((words[n], over) for n, over in layers[at:at + len(found.layers)]), found.tolerance, found.notes))
            at += len(found.layers)
        out.append(Tileset(series, layouts[0].number, tuple(sheets), tuple(used), tuple(layouts), tuple(colours), tuple(change)))
    kept[series] = out, missing
    return kept[series]


def maps_of(game: FfrkGame) -> Dict[str, List[int]]:
    """Game -> its dungeon maps."""
    out = OrderedDict()
    for number in game.map_numbers:
        out.setdefault(game_folder(game.series(number)), []).append(number)
    return out


# ------------------------------------------------------------- pictures and files
def sheet_picture(sheet: np.ndarray) -> Image.Image:
    """512 x 512, every dot 2 x 2; with a palette where 256 colours are enough, like the game's own."""
    whole = sheet.reshape(ACROSS, ACROSS, DOTS, DOTS, 4).swapaxes(1, 2).reshape(ACROSS * DOTS, ACROSS * DOTS, 4)
    return Image.fromarray(whole.repeat(2, axis=0).repeat(2, axis=1), "RGBA")


def paletted(image: Image.Image) -> Image.Image:
    """The same dots with a palette, like the game's own sheets."""
    pixels = np.asarray(image.convert("RGBA")).reshape(-1, 4)
    colours, numbers = np.unique(pixels, axis=0, return_inverse=True)
    out = Image.fromarray(numbers.reshape(image.height, image.width).astype(np.uint8), "P")
    out.putpalette(colours[:, :3].tobytes(), "RGB")
    out.info["transparency"] = bytes(colours[:, 3].tolist())
    return out


def map_picture(tileset: Tileset, layout: Layout) -> Image.Image:
    """The map put together again from the sheets, one dot for one."""
    squares = np.concatenate(tileset.sheets)
    out = np.zeros((layout.height * DOTS, layout.width * DOTS, 4), np.uint8)
    for words, _over in layout.layers:
        _lay(out, squares[words].swapaxes(1, 2).reshape(out.shape), 0, 0)
    return Image.fromarray(out, "RGBA")


def _tiled(names, layout: Layout) -> str:
    """The map for the free editor Tiled (.tmx)."""
    size = f'tilewidth="{2 * DOTS}" tileheight="{2 * DOTS}"'
    out = ['<?xml version="1.0" encoding="UTF-8"?>', f'<map version="1.10" orientation="orthogonal" renderorder="right-down" width="{layout.width}" height="{layout.height}" {size} infinite="0">']
    for i, name in enumerate(names):
        out.append(f' <tileset firstgid="{1 + 256 * i}" name="{name}" {size} tilecount="256" columns="{ACROSS}"><image source="../{name}.png" width="512" height="512"/></tileset>')
    for i, (words, over) in enumerate(layout.layers):
        rows = ",\n".join(",".join(str(int(w) + 1 if w else 0) for w in row) for row in words)
        out += [f' <layer id="{i + 1}" name="{"overhead" if over else "ground"} {i}" width="{layout.width}" height="{layout.height}">', f'  <data encoding="csv">\n{rows}\n</data>', " </layer>"]
    return "\n".join([*out, "</map>", ""])


BACKDROPS = "Battle backdrops"
INDEX = ("game", "map", "sheets", "squares", "shared with", "width", "height", "layers", "colours", "notes")


def backdrop(tileset: Tileset) -> bool:
    """The ground of a battle, painted as one picture of a screen's size: a map to look at, not one to take tiles from."""
    return all(m.width <= 16 and m.height == 27 and any("a painting" in n for n in m.notes) for m in tileset.maps)


def names(tileset: Tileset, first: Optional[int] = None) -> List[str]:
    """Names of the sheets without an ending: after their first map, or with ``first`` like files of the game (``mc80_0``)."""
    if first is not None:
        return [f"mc{first + i}_0" for i in range(len(tileset.sheets))]
    return [f"{tileset.number} tiles" + (f" {i + 1}" if len(tileset.sheets) > 1 else "") for i in range(len(tileset.sheets))]


def write(tilesets: List[Tileset], missing: Dict[str, Dict[int, str]], folder: Path, files: bool = False, first: Optional[int] = None, log: Callable = print, stopped: Callable = lambda: False,
          progress: Callable = lambda done, all_: None) -> int:
    """Write sheets, layouts and ``index.csv``; returns the number of sheets. ``first``: name them as files of the game from this number, up to 127."""
    from ...ports.convert import encode
    if first is not None and not 0 <= first <= 128 - sum(len(t.sheets) for t in tilesets):
        raise ValueError(f"{sum(len(t.sheets) for t in tilesets)} sheets do not fit into the numbers {first} to 127; choose fewer")
    folder, rows, total = Path(folder), [], 0
    for done, tileset in enumerate(tilesets):
        if stopped():
            break
        progress(done, len(tilesets))
        place, stems = folder / clean(tileset.game) / (BACKDROPS if backdrop(tileset) else ""), names(tileset, first)
        first = None if first is None else first + len(stems)
        (place / "maps").mkdir(parents=True, exist_ok=True)
        for stem, sheet in zip(stems, tileset.sheets):
            image = sheet_picture(sheet)
            paletted(image).save(place / f"{stem}.png")
            if files:
                raw, _container, _notes = encode(image, "ICP", 0, image.size)
                (place / f"{stem}.dat").write_bytes(raw)
            total += 1
        for layout in tileset.maps:
            stem = place / "maps" / str(layout.number)
            map_picture(tileset, layout).save(stem.with_suffix(".png"))
            stem.with_suffix(".tmx").write_text(_tiled(stems, layout), encoding="utf-8")
            stem.with_suffix(".json").write_text(json.dumps({"map": layout.number, "game": tileset.game, "sheets": [f"{s}.png" for s in stems], "width": layout.width, "height": layout.height,
                                                            "layers": [{"overhead": over, "words": words.ravel().tolist()} for words, over in layout.layers]}, separators=(",", ":")), encoding="utf-8")
            others = [str(m.number) for m in tileset.maps if m is not layout]
            rows.append([tileset.game, layout.number, " + ".join(stems), " + ".join(map(str, tileset.used)), " ".join(others), layout.width, layout.height,
                         " + ".join("overhead" if over else "ground" for _w, over in layout.layers), " + ".join(map(str, tileset.colours)), "; ".join([*layout.notes, *(f"{n} colours brought down to 256, a dot changes by {by:.1f} of 255 on average" for n, by in zip(tileset.colours, tileset.change) if n > 256)])])
        log(f"{tileset.game}: {', '.join(stems)}: {len(tileset.maps)} maps, {' + '.join(map(str, tileset.used))} squares")
    progress(len(tilesets), len(tilesets))
    rows += [[game, number, "", "", "", "", "", "", "", why] for game, found in missing.items() for number, why in found.items()]
    folder.mkdir(parents=True, exist_ok=True)
    path, fresh, old = folder / "index.csv", {str(r[1]) for r in rows}, []
    if path.is_file():
        with open(path, newline="", encoding="utf-8-sig") as f:
            old = [r for r in list(csv.reader(f))[1:] if len(r) == len(INDEX) and r[1] not in fresh]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows([INDEX, *sorted(old + rows, key=lambda r: int(r[1]))])
    return total
