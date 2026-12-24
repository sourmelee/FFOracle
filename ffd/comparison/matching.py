"""Matching the records, texts and script lines of two editions, and what differs in a pair. No Tk, no file format.

States of a pair: ``same``; ``renamed`` (only the name differs); ``wording`` (the same content in another language, or a text
with other spaces and line breaks); ``recoloured`` (a picture with other colours); ``size`` (a picture of another size);
``different``; ``only A``; ``only B``; ``""`` when nobody compared it yet.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import cached_property
from typing import Callable, Dict, Hashable, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image

SAME, RENAMED, WORDING, RECOLOURED, SIZE, DIFFERENT, ONLY_A, ONLY_B = (
    "same", "renamed", "wording", "recoloured", "size", "different", "only A", "only B")
STATES = (SAME, RENAMED, WORDING, RECOLOURED, SIZE, DIFFERENT, ONLY_A, ONLY_B)


@dataclass
class Pair:
    """An entry of A and the entry of B that belongs to it; one of them is ``None`` when the other edition lacks it."""
    a: Optional[Hashable]
    b: Optional[Hashable]
    name_a: str = ""
    name_b: str = ""
    state: str = ""
    count: int = 0                         # differences found

    def __post_init__(self):
        if self.a is None or self.b is None:
            self.state = ONLY_B if self.a is None else ONLY_A


# ------------------------------------------------------------------ which entries belong together
def plain_name(text) -> str:
    """A name for comparisons: without case, spaces and width, and with a list ("Nutkin x2, Goblin") in one order."""
    text = unicodedata.normalize("NFKC", str(text or "")).casefold()
    return ",".join(sorted("".join(part.split()) for part in text.split(","))).strip(",")


def by_number(a: Sequence[Hashable], b: Sequence[Hashable], common_a: Callable = lambda k: k, common_b: Callable = lambda k: k) -> List[Tuple]:
    """Equal numbers belong together; ``common_a`` and ``common_b`` give the shared number of an own one. Order of A; what
    only B has follows the entry it comes after there."""
    own_a, own_b = {common_a(k): k for k in a}, {common_b(k): k for k in b}
    return [(own_a.get(i), own_b.get(j)) for i, j in _by_key(list(own_a), list(own_b))]


def _by_key(a, b):
    out, seen, known = [], set(b), set(a)
    after, last = {}, None
    for key in b:
        if key in known:
            last = key
        else:
            after.setdefault(last, []).append(key)
    out += [(None, key) for key in after.pop(None, ())]
    for key in a:
        out.append((key, key if key in seen else None))
        out += [(None, k) for k in after.pop(key, ())]
    return out


def by_name(a: Sequence[Tuple], b: Sequence[Tuple]) -> List[Tuple]:
    """Equal names belong together, the first with the first, the second with the second. ``a``, ``b``: (key, names); an
    entry can have a name per language."""
    def places(rows, k):
        found, count = {}, Counter()
        for key, names in rows:
            name = plain_name(names[k]) if k < len(names) else ""
            if name:
                found[name, count[name]] = key
                count[name] += 1
        return found
    best = {}
    for i in range(max((len(n) for _k, n in a), default=0)):
        for j in range(max((len(n) for _k, n in b), default=0)):
            left, right = places(a, i), places(b, j)
            found = {left[n]: right[n] for n in left if n in right}
            best = max(best, found, key=len)
    used = set(best.values())
    return [(key, best.get(key)) for key, _names in a] + [(None, key) for key, _names in b if key not in used]


def by_text(left: Sequence[str], right: Sequence[str], loose: Tuple[Sequence[str], Sequence[str]] = ((), ())) -> List[Tuple]:
    """Lists whose numbers do not agree: equal entries belong together, then those that are alike in ``loose`` (the same
    lists in a coarser form), and between two such pairs as many entries on both sides are taken as each other's counterpart."""
    match, taken = {}, set()
    for one, other in ((left, right), loose):
        places: Dict[str, List[int]] = {}
        for j in reversed(range(len(other))):
            if other[j] and right[j] and j not in taken:
                places.setdefault(other[j], []).append(j)
        for i, text in enumerate(one):
            if text and left[i] and i not in match and places.get(text):
                match[i] = places[text].pop()
                taken.add(match[i])
    anchors = [(-1, -1)] + sorted(match.items()) + [(len(left), len(right))]
    for (i, j), (k, m) in zip(anchors, anchors[1:]):
        if k - i == m - j > 1 and not taken & set(range(j + 1, m)):
            for step in range(1, k - i):
                if left[i + step] and right[j + step]:
                    match[i + step] = j + step
                    taken.add(j + step)
    return [(i, match.get(i)) for i in range(len(left)) if left[i]] + [(None, j) for j in range(len(right)) if right[j] and j not in taken]


# ------------------------------------------------------------------ texts
def plain_text(text) -> str:
    """A text without line breaks, spaces and differences of width."""
    return "".join(unicodedata.normalize("NFKC", str(text or "")).split())


def text_spans(a: str, b: str) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]]]:
    """The stretches of A and of B that the other text lacks, by words where there are spaces."""
    split = lambda t: re.findall(r"\s+|[\w'’]+|[^\w\s]", t) if " " in a and " " in b else list(t)
    left, right = split(a), split(b)
    at = lambda parts: [0, *np.cumsum([len(p) for p in parts]).tolist()] if parts else [0]
    pa, pb, out = at(left), at(right), ([], [])
    for tag, i, j, k, m in SequenceMatcher(None, left, right, autojunk=False).get_opcodes():
        if tag != "equal":
            if j > i:
                out[0].append((pa[i], pa[j]))
            if m > k:
                out[1].append((pb[k], pb[m]))
    return out


# ------------------------------------------------------------------ records
@dataclass
class FieldDiff:
    name: str
    a: object
    b: object
    state: str                             # ``only A`` / ``only B``: the other edition's record has no such field


def _stem(words: str) -> str:
    return re.sub(r"ies\b", "y", re.sub(r"(?<=[a-z])s\b", "", re.sub(r"ies\b", "ys", words.replace("_", " "))))


def _numbers(text) -> list:
    return re.findall(r"\d+", str(text))


def _target(links, name, value):
    """(table, number) that a value of a field stands for, from the links of its record."""
    want = _stem(name)
    for label, table, number in links:
        if number == value and (_stem(label) == want or _stem(label).startswith(want) or want.startswith(_stem(label))):
            return table, number
    return None


class RowCompare:
    """Compares records of a table. A field that stands for another record is compared by that record: ``common(side, table,
    number)`` gives the number that both editions share for a record of A (side 0) or B (1), ``None`` when the other
    edition lacks it; ``name(side, table, number)`` says what the record is called."""

    def __init__(self, common: Callable = lambda side, table, number: number, name: Callable = lambda side, table, number: "",
                 same_language=True, ordered=True):
        """``ordered``: lists of records have the same order, and flags the same bits."""
        self.common, self.name, self.same_language, self.ordered = common, name, same_language, ordered

    def value(self, name, a, b, links_a, links_b) -> str:
        if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
            if not self.ordered and len(a) == len(b) and any(_target(links_a, name, x) for x in a):
                left, right = ([self._moved(k, name, x, links) for x in v] for k, v, links in ((0, a, links_a), (1, b, links_b)))
                return SAME if sorted(map(str, left)) == sorted(map(str, right)) else DIFFERENT
            if len(a) != len(b):
                return DIFFERENT
            states = [self.value(name, x, y, links_a, links_b) for x, y in zip(a, b)]
            return DIFFERENT if DIFFERENT in states else WORDING if WORDING in states else SAME
        if isinstance(a, str) or isinstance(b, str):
            if str(a) == str(b):
                return SAME
            left, right = self._named(0, a, links_a), self._named(1, b, links_b)                # the same records, called otherwise
            if left and left == right:
                return WORDING
            return WORDING if not self.same_language and _numbers(a) == _numbers(b) else DIFFERENT
        if a is None or b is None:
            return SAME if not a and not b else DIFFERENT
        if self._moved(0, name, a, links_a) == self._moved(1, name, b, links_b):
            return SAME
        words = lambda v: str(v).partition("(")[2]                  # unlike editions can keep the same flags in other bits
        return SAME if not self.ordered and words(a) and words(a) == words(b) else DIFFERENT

    def _named(self, side, text, links):
        """(records named in the text, the text without their names), or ``None`` when it names none."""
        text, found = str(text), []
        for name, record in sorted(((self.name(side, t, n), (t, self.common(side, t, n))) for _label, t, n in links), reverse=True, key=lambda x: len(x[0])):
            if name and name in text:
                text = text.replace(name, "@")
                found.append(record)
        return (sorted(found, key=str), text) if found else None

    def _moved(self, side, name, value, links):
        found = _target(links, name, value) if isinstance(value, int) else None
        return value if found is None else (found[0], self.common(side, *found))

    def fields(self, a, b) -> List[FieldDiff]:
        """``a``, ``b``: (fields, links) of a record."""
        (left, links_a), (right, links_b) = a, b
        out = [FieldDiff(n, v, right[n], self.value(n, v, right[n], links_a, links_b)) if n in right
               else FieldDiff(n, v, None, ONLY_A) for n, v in left.items()]
        return out + [FieldDiff(n, None, v, ONLY_B) for n, v in right.items() if n not in left]


# ------------------------------------------------------------------ script lines
ADDRESS = re.compile(r"\b[C-F][0-9A-F][+/][0-9A-F]{4,5}\b|->\s*L_[0-9a-f]+|\bL_[0-9a-f]+\b|(?<=ELSE )0x[0-9a-f]+|(?<=JMP )0x[0-9a-f]+"
                     r"|^[0-9A-F]{4,5}(?=  )|(?<=, to )[0-9A-F]{4,5}$")
#: what the title of an event says about its place in the script and its length
MOVES = re.compile(r"^event \d+: |\b\d+ commands?\b")


@dataclass(frozen=True)
class Line:
    """A line of a script."""
    text: str
    op: object = None
    head: bool = False                     # the title of an event or part
    ids: tuple = ()                        # (table, number) of the records it names, with numbers that both editions use
    bare: Optional[str] = None             # the text without names of records and without numbers that moved, if it has any
    raw: str = ""                          # its bytes, where the editions share a byte code
    place: object = field(default=None, compare=False)         # what a jump needs to find it

    @cached_property
    def said(self) -> str:
        """The text without addresses and event numbers, which move from edition to edition."""
        return self._clean(self.text)

    @cached_property
    def frame(self) -> tuple:
        """What a line does without its words: its bytes, or command, numbers and the records it names."""
        if self.raw:
            return self.head, self.raw
        text = self._clean(self.bare) if self.bare is not None else self.said
        return self.head, self.op, self.ids, tuple(re.findall(r"\d+", re.sub(r'".*"|"[^"]*$', "", text, flags=re.S)))

    def _clean(self, text) -> str:
        return ADDRESS.sub("@", MOVES.sub("", text) if self.head else text)

    @cached_property
    def command(self) -> tuple:
        """The command and the records it names, for editions that store the other operands in another way."""
        return self.head, self.op, self.ids

    @cached_property
    def kind(self) -> tuple:
        text = self._clean(self.bare) if self.bare is not None else self.said
        return self.head, self.op, re.sub(r"[\dA-F]*\d[\dA-F]*", "#", text.split('"')[0])


def without(text, names) -> str:
    """A text with every name in it replaced by one sign."""
    for name in sorted(filter(None, names), key=len, reverse=True):
        text = text.replace(name, "@")
    return text


def align(a: Sequence[Line], b: Sequence[Line], commands=False) -> List[Tuple[Optional[int], Optional[int], str]]:
    """Rows (line of A, line of B, state) of two scripts side by side. Lines that do the same with other words (another
    language, a renamed monster) are ``wording``. ``commands``: compare commands and the records they name, no other operands."""
    out = []

    def blocks(key, i0, i1, k0, k1):
        for tag, i, j, k, m in SequenceMatcher(None, [key(x) for x in a[i0:i1]], [key(x) for x in b[k0:k1]], autojunk=False).get_opcodes():
            yield tag == "equal", i0 + i, i0 + j, k0 + k, k0 + m
    for equal, i, j, k, m in blocks(lambda x: x.command if commands else x.frame, 0, len(a), 0, len(b)):
        if equal:
            out += [(x, y, SAME if a[x].said == b[y].said else WORDING) for x, y in zip(range(i, j), range(k, m))]
            continue
        for alike, i, j, k, m in blocks(lambda x: x.kind, i, j, k, m):         # the same command with other numbers
            both = 0
            while both < min(j - i, m - k) and (alike or not a[i + both].head and not b[k + both].head):
                both += 1
            out += [(i + n, k + n, DIFFERENT) for n in range(both)]
            out += [(x, None, ONLY_A) for x in range(i + both, j)] + [(None, y, ONLY_B) for y in range(k + both, m)]
    return out


def script_state(rows) -> Tuple[str, int]:
    """State and number of different lines of an ``align`` result."""
    count = sum(state in (DIFFERENT, ONLY_A, ONLY_B) for _a, _b, state in rows)
    return (DIFFERENT, count) if count else (WORDING if any(s == WORDING for _a, _b, s in rows) else SAME, 0)


# ------------------------------------------------------------------ pictures
def _pixels(image) -> np.ndarray:
    """One number a pixel; every transparent pixel is 0."""
    rgba = np.asarray(image.convert("RGBA"), dtype=np.uint32)
    value = rgba[..., 0] << 24 | rgba[..., 1] << 16 | rgba[..., 2] << 8 | rgba[..., 3]
    return np.where(rgba[..., 3] == 0, 0, value)


def _unexplained(p, q) -> np.ndarray:
    """Pixels of two pictures that no change of colours explains: every colour of the one stands for a single colour of the
    other, whichever way round fits better."""
    values_p, i = np.unique(p, return_inverse=True)
    values_q, j = np.unique(q, return_inverse=True)
    i, j = i.reshape(-1), j.reshape(-1)
    pairs, which, counts = np.unique(i.astype(np.int64) * len(values_q) + j, return_inverse=True, return_counts=True)
    best = None
    for own, size in ((pairs // len(values_q), len(values_p)), (pairs % len(values_q), len(values_q))):
        order = np.lexsort((counts, own))                      # the most frequent partner of a colour comes last
        chosen = np.zeros(len(pairs), dtype=bool)
        chosen[order[np.append(np.nonzero(np.diff(own[order]))[0], len(order) - 1)]] = True
        wrong = ~chosen[which.reshape(-1)]
        if best is None or wrong.sum() < best.sum():
            best = wrong
    return best.reshape(p.shape)


def _by_tile(p, q, mask, size: int = 8) -> np.ndarray:
    """``mask`` without the squares whose own colours explain them: on a map every tile has a palette of its own, so one
    colour of a picture may stand for two of the other in different places. A square is let off only when nothing in it is
    left and it does not have twice the colours in one picture."""
    out = mask.copy()
    seen: Dict[bytes, bool] = {}
    for row, column in {(y // size, x // size) for y, x in zip(*(k.tolist() for k in np.nonzero(mask)))}:
        cut = np.s_[row * size:(row + 1) * size, column * size:(column + 1) * size]
        one, two = p[cut], q[cut]
        key = one.tobytes() + two.tobytes()
        if key not in seen:
            few, many = sorted((len(np.unique(one)), len(np.unique(two))))
            seen[key] = few * 2 > many and not _unexplained(one, two).any()
        if seen[key]:
            out[cut] = False
    return out


def trimmed(image):
    """A picture without its transparent edges."""
    image = image.convert("RGBA")
    box = image.getchannel("A").getbbox()
    return image.crop(box) if box and box != (0, 0, *image.size) else image


def to_same_size(a, b):
    """Both pictures at one size when one is a whole number of times as large as the other (nearest pixel), else as they are."""
    if a.size != b.size:
        for small, large in ((a, b), (b, a)):
            n = large.width // max(small.width, 1)
            if n > 1 and (small.width * n, small.height * n) == large.size:
                grown = small.resize(large.size, Image.Resampling.NEAREST)
                return (grown, b) if small is a else (a, grown)
    return a, b


def fitted(a, b) -> tuple:
    """Two pictures as they are compared: without the empty space around them and at one size, where that is possible."""
    if a.size == b.size:
        return a, b
    small = trimmed(a), trimmed(b)
    if small[0].size == small[1].size:
        return small
    for pair in (to_same_size(a, b), to_same_size(*small)):
        if pair[0].size == pair[1].size:
            return pair
    return a, b


def _changed(a, b, tiles: bool = False) -> tuple:
    """(both pictures as compared, mask of the pixels that differ, whether that is after a change of colours), the mask is
    ``None`` when the sizes do not fit. ``tiles``: the pictures are made of tiles with several palettes."""
    a, b = fitted(a, b)
    if a.size != b.size:
        return a, b, None, False
    p, q = _pixels(a), _pixels(b)
    mask = p != q
    colours = sorted(len(np.unique(x[x != 0])) for x in (p, q)) if mask.any() else (0, 0)
    if colours[0] * 2 > colours[1]:                             # fewer colours are not other colours
        left = _unexplained(p, q)
        if left.sum() * 2 < mask.sum():
            return a, b, _by_tile(p, q, left) if tiles else left, True
    return a, b, mask, False


def picture_state(a, b, tiles: bool = False) -> Tuple[str, int]:
    """State of two pictures and how many pixels differ, those that only have another colour left out."""
    small = (a, b) if a.size == b.size else (trimmed(a), trimmed(b))
    _left, _right, mask, recoloured = _changed(a, b, tiles)
    if mask is None:
        return SIZE, 0
    count = int(mask.sum())
    if small[0].size != small[1].size:                         # one is drawn larger
        return SIZE, count
    if not count:
        return (RECOLOURED if recoloured else SAME), 0
    return (RECOLOURED if recoloured and count * 200 <= mask.size else DIFFERENT), count


def difference(a, b, tiles: bool = False) -> Optional[Image.Image]:
    """A in dark grey with the pixels that differ from B in magenta; ``None`` when the sizes do not fit."""
    left, _right, mask, _recoloured = _changed(a, b, tiles)
    if mask is None:
        return None
    grey = np.asarray(left.convert("RGBA").convert("L"), dtype=np.uint8) // 2
    out = np.dstack([grey, grey, grey])
    out[mask] = (255, 0, 255)
    return Image.fromarray(out, "RGB")
