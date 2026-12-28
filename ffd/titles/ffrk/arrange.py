"""How the squares of a map lie on a tileset, so that a person can read and use it.

A sheet made by hand shows whole things: a house, a tree, a stretch of cliff. So the sheet is put together from connected pieces of the map itself: a piece grows from the place with the most squares
that are not on a sheet yet, and what stands side by side on the map stands side by side on the sheet. Then the pieces are laid out from the largest to the smallest, with a gap between them where there is room.
A gap inside a piece, where the map has a square that is on the sheet already, is filled with that square once more, so that a window or a stretch of floor is not missing; the maps never use the second one.
"""
from __future__ import annotations

import heapq
from collections import Counter
from typing import Dict, List, NamedTuple, Sequence, Tuple

import numpy as np

SIDE = 16
#: the largest piece, in squares across and down: one row less than a sheet, because square 0 stays empty
WIDEST, HIGHEST = 16, 15
AROUND = ((0, 1), (1, 0), (0, -1), (-1, 0))


class Piece(NamedTuple):
    cells: Dict[Tuple[int, int], int]      # (down, across) on the map -> square
    layer: int


def pieces(count: int, layers: Sequence[np.ndarray], order: Sequence[int]) -> List[Piece]:
    """Every square once, in connected pieces of the layers; layers of a lower ``order`` come first."""
    often = np.ones(count + 1)
    for numbers in layers:
        often[:count] += np.bincount(numbers[numbers >= 0], minlength=count)
    worth = 1 / often
    worth[count] = 0                                        # -1: nothing there
    waiting, out = np.zeros(count + 1, bool), []
    waiting[:count] = True
    for turn in sorted(set(order)):
        mine = [i for i, o in enumerate(order) if o == turn]
        while True:
            best = None
            for i in mine:
                value = np.where(waiting[layers[i]], worth[layers[i]], 0)
                if not value.any():
                    continue
                near = _around(value, 2)
                near[value == 0] = 0
                at = np.unravel_index(int(near.argmax()), near.shape)
                if best is None or near[at] > best[0]:
                    best = near[at], i, (int(at[0]), int(at[1]))
            if best is None:
                break
            piece = _grow(layers[best[1]], best[2], waiting, worth)
            waiting[list(piece.values())] = False
            out.append(Piece(piece, best[1]))
    return out


def _around(value, reach):
    """Sum of the values in a window around every place."""
    s = np.pad(value, reach + 1).cumsum(axis=0).cumsum(axis=1)
    n = 2 * reach + 1
    return (s[n:, n:] - s[:-n, n:] - s[n:, :-n] + s[:-n, :-n])[:value.shape[0], :value.shape[1]]


def _grow(numbers, seed, waiting, worth) -> Dict[Tuple[int, int], int]:
    high, wide = numbers.shape
    cells, taken = {}, set()
    top = low = seed[0]
    left = right = seed[1]
    heap, tick = [(0, 0, seed)], 0
    while heap:
        _rank, _tick, (y, x) = heapq.heappop(heap)
        n = int(numbers[y, x])
        if (y, x) in cells or n in taken or max(low, y) - min(top, y) >= HIGHEST or max(right, x) - min(left, x) >= WIDEST:
            continue
        cells[y, x] = n
        taken.add(n)
        top, low, left, right = min(top, y), max(low, y), min(left, x), max(right, x)
        for dy, dx in AROUND:
            v, u = y + dy, x + dx
            if 0 <= v < high and 0 <= u < wide and (v, u) not in cells:
                m = int(numbers[v, u])
                if m >= 0 and waiting[m] and m not in taken:
                    beside = sum((v + a, u + b) in cells for a, b in AROUND)
                    tick += 1                               # compact pieces, and what is rare before what is everywhere
                    heapq.heappush(heap, (-beside - worth[m] + .15 * max(abs(v - seed[0]), abs(u - seed[1])), tick, (v, u)))
    return cells


def _filled(piece: Piece, numbers) -> Dict[Tuple[int, int], int]:
    """The squares inside a piece that are on the sheet already: where at least two neighbours belong to it, twice over."""
    whole = dict(piece.cells)
    ys, xs = [y for y, _x in whole], [x for _y, x in whole]
    for _turn in range(2):
        more = {}
        for y in range(min(ys), max(ys) + 1):
            for x in range(min(xs), max(xs) + 1):
                if (y, x) not in whole and numbers[y, x] >= 0 and sum((y + a, x + b) in whole for a, b in AROUND) >= 3 - (_turn == 0):
                    more[y, x] = int(numbers[y, x])
        whole.update(more)
    return whole


def _parts(cells) -> List[Dict[Tuple[int, int], int]]:
    """Connected parts."""
    left, out = dict(cells), []
    while left:
        at = next(iter(left))
        part, todo = {}, [at]
        while todo:
            y, x = todo.pop()
            if (y, x) in left:
                part[y, x] = left.pop((y, x))
                todo += [(y + a, x + b) for a, b in AROUND]
        out.append(part)
    return out


def _halves(cells) -> List[Dict[Tuple[int, int], int]]:
    """A piece that fits nowhere, cut across its longer side where the cut is shortest."""
    ys, xs = [y for y, _x in cells], [x for _y, x in cells]
    axis = 0 if max(ys) - min(ys) >= max(xs) - min(xs) else 1
    first, last = (min(ys), max(ys)) if axis == 0 else (min(xs), max(xs))
    step = (1, 0) if axis == 0 else (0, 1)
    middle = (first + last + 1) / 2
    cost = {c: sum((y + step[0], x + step[1]) in cells for y, x in cells if (y, x)[axis] == c - 1) + 1.5 * abs(c - middle) for c in range(first + 1, last + 1)}
    at = min(cost, key=cost.get)
    return [p for side in (True, False) for p in _parts({k: n for k, n in cells.items() if (k[axis] < at) is side})]


def _place(cells, taken, gap) -> Tuple[int, int, int, int, int]:
    """(sheet, down, across, top, left) of the first place with room, or nothing."""
    top, left = min(y for y, _x in cells), min(x for _y, x in cells)
    shape = np.zeros((max(y for y, _x in cells) - top + 1, max(x for _y, x in cells) - left + 1), bool)
    for y, x in cells:
        shape[y - top, x - left] = True
    high, wide = shape.shape
    if wide > SIDE or high > SIDE:
        return None
    ys, xs = np.nonzero(shape)
    for s, sheet in enumerate(taken):
        wall = sheet.copy()
        if gap:                                             # nothing directly beside another piece
            used = sheet.copy()
            used[0, 0] = False
            wall[1:] |= used[:-1]
            wall[:-1] |= used[1:]
            wall[:, 1:] |= used[:, :-1]
            wall[:, :-1] |= used[:, 1:]
        for y in range(SIDE - high + 1):
            for x in range(SIDE - wide + 1):
                if not wall[ys + y, xs + x].any():
                    return s, y, x, top, left
    return None


def arrange(count: int, layers: Sequence[Tuple[np.ndarray, bool]], squares: np.ndarray, sheets: int) -> Tuple[List[np.ndarray], np.ndarray]:
    """([16 x 16 numbers of squares for every sheet, -1 for empty], tile word of every square)."""
    numbers = [n for n, _over in layers]
    found = pieces(count, numbers, [int(over) for _n, over in layers])
    best = None
    for gap, fill in ((True, True), (True, False), (False, True), (False, False)):
        best = _laid(count, found, numbers, squares, sheets, gap, fill)
        if best is not None:
            return best
    raise ValueError(f"{count} squares do not fit on {sheets} sheets")


def _laid(count, found, numbers, squares, sheets, gap, fill):
    taken = [np.zeros((SIDE, SIDE), bool) for _ in range(sheets)]
    for sheet in taken:
        sheet[0, 0] = True
    out, words = [np.full((SIDE, SIDE), -1, np.int32) for _ in range(sheets)], np.zeros(count, np.int32)

    laid = []

    def put(own, cells, at, layer):
        s, y, x, top, left = at
        laid.append((s, y - top, x - left, layer, own))
        for (v, u), n in cells.items():
            taken[s][v - top + y, u - left + x] = True
            out[s][v - top + y, u - left + x] = n
            if (v, u) in own:
                words[n] = s << 8 | (v - top + y) * SIDE + u - left + x
    large, small = [], []
    for piece in found:
        (large if len(piece.cells) > 2 else small).append(piece)
    todo = [(-len(p.cells), i, p.cells, p.layer) for i, p in enumerate(large)]
    heapq.heapify(todo)
    tick = len(todo)
    while todo:
        _size, _i, cells, layer = heapq.heappop(todo)
        whole = _filled(Piece(cells, layer), numbers[layer]) if fill else cells
        at = _place(whole, taken, gap)
        if at is None and gap and len(cells) <= 6:
            at = _place(whole, taken, False)
        if at is None and whole is not cells:
            whole, at = cells, _place(cells, taken, False)
        if at is not None:
            put(cells, whole, at, layer)
            continue
        if gap or fill:
            return None                                     # the next way needs less room
        for part in _halves(cells) if len(cells) > 1 else ():
            tick += 1
            heapq.heappush(todo, (-len(part), tick, part, layer))
    # single squares: beside a neighbour from the map, else beside what looks alike
    look = squares.reshape(count, 4, 4, 4, 4, 4).mean(axis=(2, 4)).reshape(count, -1) if count else np.zeros((0, 64))
    beside = [Counter() for _ in AROUND]
    for n in numbers:
        for i, (dy, dx) in enumerate(AROUND[:2]):
            a, b = (n[:, :-1], n[:, 1:]) if dx else (n[:-1], n[1:])
            for p, q in zip(a.ravel().tolist(), b.ravel().tolist()):
                if p >= 0 and q >= 0:
                    beside[i][p, q] += 1
                    beside[i + 2][q, p] += 1
    for piece in small:
        for n in piece.cells.values():
            places = []
            for s in range(sheets):
                for y, x in zip(*np.nonzero(~taken[s])):
                    score = 0.0
                    for i, (dy, dx) in enumerate(AROUND):
                        v, u = y + dy, x + dx
                        if 0 <= v < SIDE and 0 <= u < SIDE and out[s][v, u] >= 0:
                            m = int(out[s][v, u])
                            score += 100 * bool(beside[i][n, m]) + 40 - min(40, float(np.abs(look[n] - look[m]).mean()))
                    places.append((-score, s, int(y), int(x)))
            if not places:
                return None
            _score, s, y, x = min(places)
            taken[s][y, x], out[s][y, x], words[n] = True, n, s << 8 | y * SIDE + x
    # room that is left: what is missing inside a piece, once more
    for _turn in range(3):
        for s, down, across, layer, own in laid:
            ys, xs = [y for y, _x in own], [x for _y, x in own]
            for y in range(min(ys), max(ys) + 1):
                for x in range(min(xs), max(xs) + 1):
                    v, u = y + down, x + across
                    if not taken[s][v, u] and numbers[layer][y, x] >= 0 and sum(_same(out[s], numbers[layer], v + a, u + b, y + a, x + b) for a, b in AROUND) >= 2:
                        taken[s][v, u], out[s][v, u] = True, int(numbers[layer][y, x])
    return out, words


def _same(sheet, numbers, v, u, y, x) -> bool:
    return 0 <= v < SIDE and 0 <= u < SIDE and 0 <= y < numbers.shape[0] and 0 <= x < numbers.shape[1] and sheet[v, u] >= 0 and sheet[v, u] == numbers[y, x]
