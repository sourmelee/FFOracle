"""Effects that only Android has, for the phone (``btlefc.dat``, ``btlanm.dat``, ``bip.dat``).

Android's records grew out of the phone's (``docs/formats/mobile_effects.md`` §5): the same banks and numbers, two ticks for each phone
frame, twice the size. So an effect that no dump has is played with FFOracle's Android model (:mod:`ffd.effects.keyframe`), every second
tick is looked at, and each layer is written down again with what a phone record can say:

* a picture, an animation of ``btlanm.dat`` or a filled box, shown or hidden, mirrored or turned by a quarter, with an alpha value;
* a place relative to the acting figure, the target or the screen, with straight moves between two places;
* sounds.

What a phone cannot do is replaced: another size of a picture (Android scales while drawing) becomes a picture of its own, enlarged by
whole numbers or halved; a tint becomes a picture in these colours; other angles are rounded to quarters; light that is added becomes
half transparent; circles become dotted discs. Nested effects are laid flat. All of it is new work and listed as such.
"""
from __future__ import annotations

import struct
from collections import Counter
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from PIL import Image

from ..effects import keyframe as K
from ..effects.archive import AnmRecord, Archive, EfcRecord, anm_record_end
from ..mobile.anim import Anim, Frame, Part, Sequence_, parse_anim
from ..ports import phone_style
from . import art, packs

SCREEN = (640, 384)
BASE, TARGET = (480.0, 200.0), (176.0, 200.0)
FIELD_BANKS = (6, 7)                       # played on the map: the middle of the screen is the place that the script names
PICTURES = 2                               # group of bip.dat that takes new pictures
LAST = 255                                 # the phone counts key frames in a byte
MOST_LAYERS = 40
SIZES = (0.25, 0.5, 1, 2)
LARGEST = 255
#: phone attribute of a drawn picture: mirror x 1, mirror y 2, 3 both, 4 and 5 quarter turns, 6 and 7 mirrored turns (matrix a b c d)
ATTRIBUTES = {(1, 0, 0, 1): 0, (-1, 0, 0, 1): 1, (1, 0, 0, -1): 2, (-1, 0, 0, -1): 3, (0, 1, -1, 0): 4, (0, -1, 1, 0): 5,
              (0, 1, 1, 0): 6, (0, -1, -1, 0): 7}
#: the same for a whole animation: bit 1 mirrors x, 2 mirrors y, then 4 turns it by a quarter
TURNS = {(1, 0, 0, 1): 0, (-1, 0, 0, 1): 1, (1, 0, 0, -1): 2, (-1, 0, 0, -1): 3, (0, 1, -1, 0): 4, (0, 1, 1, 0): 5,
         (0, -1, -1, 0): 6, (0, -1, 1, 0): 7}
MATRIX = {v: k for k, v in ATTRIBUTES.items()}


def _mul(a, b):
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3])


def _turn(m) -> Tuple[Tuple[int, int, int, int], Tuple[float, float]]:
    """(the nearest of the eight ways to lay a picture, its size across and down)."""
    size = (m[0] ** 2 + m[2] ** 2) ** 0.5, (m[1] ** 2 + m[3] ** 2) ** 0.5
    best = max(ATTRIBUTES, key=lambda t: sum(x * y for x, y in zip(t, m)))
    return best, size


def _rotation(degrees: float):
    import math
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return (c, -s, s, c)


class Leaf:
    """What one drawn layer shows in one phone frame."""
    __slots__ = ("kind", "source", "shown", "matrix", "anchor", "place", "colour", "alpha", "light", "bound")

    def __init__(self, **k):
        for n in self.__slots__:
            setattr(self, n, k.get(n))


class _Player:
    """An Android record, played tick by tick."""

    def __init__(self, archive: Archive, bank: int, entry: int, nested: bool = False):
        self.data = K.EffectData(*archive.record(bank, entry))
        self.record = EfcRecord.parse(*archive.record(bank, entry))
        self.states = [K.KeyFrameParam() for _ in range(self.data.nlayers)]
        self.nested, self.archive = nested, archive
        self.children: Dict[int, "_Player"] = {}
        self.at = -1
        obj = lambda p: K.ObjView(p[0], p[1], 32.0, 48.0)                                            # noqa: E731
        self.view = K.View(*SCREEN, obj(BASE), obj(TARGET), BASE, TARGET, nested)

    def go(self, tick: int):
        if tick < self.at:
            self.states = [K.KeyFrameParam() for _ in range(self.data.nlayers)]
            self.at = -1
        while self.at < tick:
            self.at += 1
            K.set_view_param(self.data, self.states, self.at, self.view)

    def leaves(self, tick: int, matrix=(1, 0, 0, 1), place=(0.0, 0.0), colour=(1.0, 1.0, 1.0, 1.0), anchor=None, path=()):
        self.go(tick)
        parent, out = None, {}
        for li in range(self.data.nlayers):
            layer, kp = self.data.layer(li), self.states[li]
            if layer[0]:
                continue
            m, p, c, a = matrix, place, colour, anchor
            child = layer[6] != 0
            if child and li > 1 and parent is not None:
                if not self.nested and parent.b[0xb0]:
                    p, a = self._move(m, p, parent.gf(0x98), parent.gf(0x9c)), bytes(parent.b[0x40:0x44])
                p = self._move(m, p, parent.gf(0xa4), parent.gf(0xa8))
                m = self._shape(m, parent)
                c = tuple(x * parent.gf(o) for x, o in zip(c, (0x6c, 0x70, 0x74, 0x78)))
            if not self.nested and kp.b[0xb0]:
                p = self._move(m, p, kp.gf(0x98), kp.gf(0x9c))
                a = a or bytes(kp.b[0x40:0x44])
            p = self._move(m, p, kp.gf(0xa4), kp.gf(0xa8))
            m = self._shape(m, kp)
            c = tuple(x * kp.gf(o) for x, o in zip(c, (0x6c, 0x70, 0x74, 0x78)))
            if not child:
                parent = kp
            kind = layer[1]
            tracks = self.record.layer_tracks(li)
            keyed = [bool(t[1]) for t in tracks] + [False] * 8
            if kind == 3 and layer[2] in (0, 1):                                                   # the figures themselves
                out[path + (li,)] = Leaf(kind="figure", source=(layer[2], layer[3]), matrix=self._mirror(m, kp.gh(0xa)), anchor=a,
                                         shown=self._shown(kp, tick) if keyed[0] else None, place=p if keyed[1] or keyed[2] else None,
                                         colour=(1, 1, 1), alpha=c[3], light=False, bound=kp.gi(0) == 1)
                continue
            if kp.gi(0) != 1 or c[3] <= 0.004:
                continue
            leaf = Leaf(source=(layer[2], layer[3]), matrix=m, anchor=a, place=p, colour=c[:3], alpha=min(c[3], 1.0), light=kp.gi(0x7c) not in (0, 1))
            if kind in (2, 3):
                leaf.kind, leaf.matrix, leaf.shown = "animation", self._mirror(m, kp.gh(0xa)), self._shown(kp, tick)
            elif kind == 1:
                leaf.kind, leaf.shown = "picture", tuple(int(round(kp.gf(o))) for o in (4, 8, 0xc, 0x10))
                leaf.matrix = _mul(m, MATRIX[art.ATTRIBUTE[kp.gi(0x14) & 7]])
                if leaf.shown[2] <= 0 or leaf.shown[3] <= 0:
                    continue
            elif kind == 5:
                leaf.kind, leaf.shown = "box", (kp.gf(8), kp.gf(0xc))
            elif kind == 7:
                filled = kp.gi(4) != 0
                leaf.kind, leaf.shown = "disc", (kp.gf(8), kp.gf(0x10) if filled else 1.0, kp.gf(0x14) if filled else 0.0, filled)
            elif kind == 4 and not self.nested:
                if li not in self.children:
                    self.children[li] = _Player(self.archive, layer[2], layer[3], True)
                start, speed = kp.gh(8), kp.gf(0xc)
                t = start + (0 if kp.gh(4) else int(speed * (kp.gf(0x90) - kp.gf(0x94))))
                out.update(self.children[li].leaves(max(t, 0), self._mirror(m, kp.gh(6)), p, c, a, path + (li,)))
                continue
            else:
                continue
            out[path + (li,)] = leaf
        return out

    @staticmethod
    def _move(m, p, x, y):
        return p[0] + m[0] * x + m[1] * y, p[1] + m[2] * x + m[3] * y

    @staticmethod
    def _shape(m, kp):
        return _mul(_mul(m, _rotation(kp.gf(0x5c))), (kp.gf(0x60), 0, 0, kp.gf(0x64)))

    @staticmethod
    def _mirror(m, flip):
        return _mul(m, (-1 if flip & 1 else 1, 0, 0, -1 if flip & 2 else 1))

    @staticmethod
    def _shown(kp, tick):
        """(animation, tick inside it, the key it started at, standing)."""
        still = kp.gh(4) != 0
        speed = kp.gf(0xc)
        t = kp.gh(8) + (0 if still else speed * (kp.gf(0x90) - kp.gf(0x94)))
        return kp.gh(6), max(t, 0.0), tick - int(kp.gf(0x90) - kp.gf(0x94)), still, kp.gh(8), speed


def phone_frame(seq: Sequence_, time: float) -> int:
    """The frame of an animation that a phone shows ``time`` phone frames after its start."""
    lengths = [max(1, f.duration) for f in seq.frames]
    at, i = 0, 0
    if not lengths:
        return 0
    for _ in range(4096):
        if time < at + lengths[i]:
            return i
        at += lengths[i]
        if seq.loop_to > seq.loop_from and i == seq.loop_to:
            i = seq.loop_from
        elif i + 1 < len(lengths):
            i += 1
        else:
            return i
    return i


class Workshop:
    """The effect files of a chapter while effects are added to them."""

    def __init__(self, android: Mapping[str, bytes], animations: List[List[bytes]], pictures: List[List[bytes]]):
        self.android, self.animations, self.pictures = android, animations, pictures
        self._own = [{i for i, e in enumerate(b) if e} for b in animations], [{i for i, e in enumerate(b) if e} for b in pictures]
        self._effects: Dict[Tuple[int, int], Optional[bytes]] = {}
        self.records, self.sheets = Archive(android["btlefc_sp.dat"]), Archive(android["btlanm_sp.dat"])
        self.notes: Counter = Counter()
        self.made: Dict[Tuple[int, int], List[str]] = {}                                             # effect -> notes
        self.new_pictures: Dict[int, str] = {}                                                      # entry of group 2 -> origin
        self._animation: Dict[tuple, Optional[Tuple[int, Anim]]] = {}
        self._picture: Dict[tuple, Optional[int]] = {}
        self._cache: Dict[str, Optional[Image.Image]] = {}
        self._same: Dict[bytes, int] = {}
        self.named: Dict[int, Anim] = {}                                                             # animation layers -> their records
        self._bare: Dict[Tuple[int, int], Optional[Anim]] = {}

    # ---- pictures
    def texture(self, group: int, entry: int) -> Optional[Image.Image]:
        stem = f"efcimg{group}_{entry}_0"
        if stem not in self._cache:
            from ..ports.android import decode_container
            b = self.android.get(stem + ".dat")
            self._cache[stem] = decode_container(b).convert("RGBA") if b else None
        return self._cache[stem]

    def add_picture(self, im: Image.Image, origin: str) -> int:
        rows, made = self.pictures[PICTURES], art.write_entry([im])
        if made in self._same:
            return self._same[made]
        number = next((i for i in range(len(rows)) if i > 110 and not rows[i]), len(rows))
        if number == len(rows):
            rows.append(b"")
        if number >= 0x7FF:
            raise ValueError("more pictures than a phone can number")
        rows[number] = made
        self._same[made] = number
        self.new_pictures[number] = origin
        return number

    @staticmethod
    def small(im: Image.Image, words: bool = False, light: bool = False) -> Image.Image:
        """An Android picture at the phone's size, in few colours, with whole dots or none."""
        import numpy as np
        a = np.asarray(im.convert("RGBA")).astype(np.int32)
        if light:                                                                                  # black adds nothing
            a = a.copy()
            top = a[..., :3].max(axis=2)
            a[..., 3] = a[..., 3] * top // 255
            a[..., :3] = np.minimum(a[..., :3] * 255 // np.maximum(top, 1)[..., None], 255)
        w, h = (a.shape[1] + 1) // 2, (a.shape[0] + 1) // 2
        full = np.zeros((h * 2, w * 2, 4), np.int32)
        full[:a.shape[0], :a.shape[1]] = a
        if words:                                                                                  # letters keep their edges
            b = full.reshape(h, 2, w, 2, 4)
            alpha = b[..., 3].sum(axis=(1, 3))
            rgb = (b[..., :3] * b[..., 3:4]).sum(axis=(1, 3)) // np.maximum(alpha, 1)[..., None]
            dots = np.dstack([rgb, alpha // 4])
        else:
            b = phone_style.blocks(full)
            dots = np.take_along_axis(b, phone_style.middle(b)[..., None, None], 2)[:, :, 0]
        dots = dots.astype(np.uint8)
        dots[..., 3] = np.where(dots[..., 3] > (100 if words or light else 80), 255, 0)
        dots[dots[..., 3] == 0] = 0
        if (dots[..., 3] > 0).any():
            dots = phone_style.fewer_colours(dots, 32 if words else phone_style.COLOURS["efcimg"])
        return Image.fromarray(dots.astype(np.uint8), "RGBA")

    @staticmethod
    def finish(im: Image.Image, tint, size: Tuple[float, float]) -> Image.Image:
        import numpy as np
        if tint != (4, 4, 4):
            a = np.asarray(im).astype(np.int32).copy()
            a[..., :3] = a[..., :3] * np.array(tint) // 4
            im = Image.fromarray(a.astype(np.uint8), "RGBA")
        w, h = (max(1, int(v * f)) for v, f in zip(im.size, size))
        if (w, h) != im.size:                                                                         # whole dots, or every second or fourth
            a = np.asarray(im)
            at = lambda n, f, limit: np.minimum(((np.arange(n) + (0.5 if f < 1 else 0)) / f).astype(int), limit - 1)       # noqa: E731
            im = Image.fromarray(a[at(h, size[1], im.height)][:, at(w, size[0], im.width)].copy(), "RGBA")
        return im

    # ---- animations
    def bare(self, bank: int, entry: int) -> Optional[Anim]:
        """The record as the phone has it (``None``: only Android has it)."""
        key = bank, entry
        if key not in self._bare:
            rows = self.animations[bank] if bank < len(self.animations) else []
            self._bare[key] = parse_anim(rows[entry]) if entry < len(rows) and rows[entry] else None
        return self._bare[key]

    def android_animation(self, bank: int, entry: int) -> Optional[AnmRecord]:
        if not (0 <= bank < self.sheets.bank_count() and 0 <= entry < self.sheets.entry_count(bank)):
            return None
        raw, off = self.sheets.record(bank, entry)
        try:
            r = AnmRecord.parse(raw, off, anm_record_end(self.sheets, bank, entry))
        except struct.error:
            return None
        return r if r.n_anims else None

    def animation(self, bank: int, entry: int, tint=(4, 4, 4), size: Tuple[float, float] = (1, 1), light: bool = False) -> Optional[Tuple[int, Anim]]:
        """(bank and entry as a layer names them, the record). Always drawn from Android's record: of the 105 numbers that both editions
        have, 81 hold other animations or the same ones in another order."""
        own = self.bare(bank, entry)
        key = bank, entry, tint, size, light
        if key in self._animation:
            return self._animation[key]
        self._animation[key] = None
        r = self.android_animation(bank, entry)
        if r is None:
            return (bank << 12 | entry, own) if own is not None else None
        made = self._redrawn(r, tint, size, light, f"{bank}:{entry}")
        if made is None and max(size) > 1:
            self.notes["sizes that no phone picture can have"] += 1
            return self.animation(bank, entry, tint, tuple(v - 1 if v == max(size) else v for v in size), light)
        if made is None:
            return None
        rows = self.animations[bank]
        if own is None and tint == (4, 4, 4) and size == (1, 1) and not light:
            while len(rows) <= entry:
                rows.append(b"")
            number = entry
        else:
            while len(rows) < 200:                                                                    # beside Android's own numbers
                rows.append(b"")
            rows.append(b"")
            number = len(rows) - 1
        rows[number] = art.write_anim(made)
        self._animation[key] = bank << 12 | number, made
        return self._animation[key]

    def _redrawn(self, r: AnmRecord, tint, size: Tuple[float, float], light: bool, origin: str) -> Optional[Anim]:
        """An Android record with its pictures on sheets of the phone's size."""
        used = sorted({p[0] for nk, fk, _a, _b in r.anims[:r.n_anims] for _d, n, first in r.keys[fk:fk + nk] for p in r.parts[first:first + n]
                       if 0 <= p[0] < len(r.sprites)})
        sheets: List[list] = [[]]                                                                    # rows of (picture, x, y)
        x = y = row = 0
        where: Dict[int, List[tuple]] = {}
        sprites, same = [], {}
        smalls: Dict[int, Optional[Image.Image]] = {}
        for number in used:
            image, u, v, w, h = r.sprites[number]
            where[number] = []
            if not 0 <= image < len(r.bindings) or w <= 0 or h <= 0:
                continue
            if image not in smalls:
                t = self.texture(*r.bindings[image])
                smalls[image] = None if t is None else self.finish(self.small(t, r.bindings[image][0] == 3, light), tint, size)
            if smalls[image] is None:
                continue
            hx, hy = size[0] / 2, size[1] / 2
            whole = int(w * hx + 0.5), int(h * hy + 0.5)
            cell = smalls[image].crop((int(u * hx), int(v * hy), int(u * hx) + max(1, whole[0]), int(v * hy) + max(1, whole[1])))
            step = 128 if max(cell.size) > LARGEST else LARGEST
            for oy in range(0, cell.height, step):
                for ox in range(0, cell.width, step):
                    piece = cell.crop((ox, oy, min(ox + step, cell.width), min(oy + step, cell.height)))
                    box = piece.getbbox()
                    if box is None:
                        continue
                    piece, px, py = piece.crop(box), ox + box[0], oy + box[1]
                    key = piece.size, piece.tobytes()
                    if key not in same:
                        if x + piece.width > 256:
                            x, y, row = 0, y + row, 0
                        if y + piece.height > 256:
                            sheets.append([])
                            x = y = row = 0
                        if x > 255 or y > 255:
                            return None
                        sheets[-1].append((piece, x, y))
                        same[key] = len(sprites)
                        sprites.append((x, y, piece.width, piece.height, len(sheets) - 1))
                        x, row = x + piece.width, max(row, piece.height)
                    where[number].append((same[key], px, py, piece.width, piece.height))
        if len(sprites) > 255 or len(sheets) > (2 if max(size) > 1 else 8):
            return None
        anims = []
        scaled = lambda v, k: int((v * size[k] / 2) // 1)                                              # noqa: E731
        for nk, fk, nl, fl in r.anims[:r.n_anims]:
            seq, times = Sequence_(0, 0), []
            for duration, n, first in r.keys[fk:fk + nk]:
                frame = Frame(max(1, min(255, (duration + 1) // 2)))
                for spr, px, py, _a, _b, orient, colour, _rot in r.parts[first:first + n]:
                    attr = art.ATTRIBUTE[orient & 7]
                    if spr not in where:
                        continue
                    whole = int(r.sprites[spr][3] * size[0] / 2 + 0.5), int(r.sprites[spr][4] * size[1] / 2 + 0.5)
                    for index, ox, oy, sw, sh in where[spr]:
                        if attr & 1:
                            ox = whole[0] - ox - sw
                        if attr & 2:
                            oy = whole[1] - oy - sh
                        if attr & 4:
                            ox, oy = oy, ox
                        if colour[0]:
                            frame.parts.append(Part(0, scaled(px, 0) + ox, scaled(py, 1) + oy, index, attr, colour[0]))
                frame.parts = frame.parts[:255]
                seq.frames.append(frame)
                times.append(duration)
            seq.frames = seq.frames[:255] or [Frame(1)]
            for start, end, _limit in r.loops[fl:fl + nl][:1]:
                at = [sum(times[:i]) for i in range(len(times) + 1)]
                inside = [i for i in range(len(seq.frames)) if start <= at[i] < end] if end > start else []
                if len(inside) > 1:
                    seq.loop_from, seq.loop_to = inside[0], inside[-1]
            anims.append(seq)
        images = []
        for sheet in sheets:
            if not sheet:
                continue
            im = Image.new("RGBA", (max(px + p.width for p, px, _y in sheet), max(py + p.height for p, _x, py in sheet)), (0, 0, 0, 0))
            for p, px, py in sheet:
                im.paste(p, (px, py))
            images.append(PICTURES << 12 | self.add_picture(im, f"animation {origin}"))
        return Anim(images or [0x2800], sprites or [(0, 0, 1, 1, 0)], anims, True)

    def picture(self, source: Tuple[int, int], rect, tint, size: Tuple[float, float], light: bool) -> Optional[Tuple[int, int, int]]:
        """(number as a layer names it, width, height) of a cut of an Android picture."""
        key = "picture", source, rect, tint, size, light
        if key not in self._picture:
            t = self.texture(*source)
            self._picture[key] = None
            if t is not None:
                x, y, w, h = rect
                im = self.finish(self.small(t.crop((x, y, x + w, y + h)), source[0] == 3, light), tint, size)
                if max(im.size) > LARGEST:
                    left, top = max(0, (im.width - LARGEST) // 2), max(0, (im.height - LARGEST) // 2)
                    im = im.crop((left, top, left + min(LARGEST, im.width), top + min(LARGEST, im.height)))
                if im.getbbox() is not None:
                    self._picture[key] = PICTURES << 12 | self.add_picture(im, f"picture {source[0]}:{source[1]}"), im.width, im.height
        return self._picture[key]

    def disc(self, radius: int, outer: float, inner: float, filled: bool, tint) -> Optional[Tuple[int, int, int]]:
        """A disc whose light goes from its middle to its edge, in dots; a circle where it is not filled."""
        key = "disc", radius, round(outer * 4), round(inner * 4), filled, tint
        if key not in self._picture:
            order = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)
            side = min(2 * radius, LARGEST)
            im = Image.new("RGBA", (side, side), (0, 0, 0, 0))
            colour = tuple(min(255, 255 * c // 4) for c in tint) + (255,)
            for y in range(side):
                for x in range(side):
                    d = ((x + .5 - side / 2) ** 2 + (y + .5 - side / 2) ** 2) ** .5 / radius
                    if d > 1 or not filled and d * radius < radius - 1.5:
                        continue
                    if inner + (outer - inner) * d > (order[(y & 3) * 4 + (x & 3)] + .5) / 16:
                        im.putpixel((x, y), colour)
            self._picture[key] = (PICTURES << 12 | self.add_picture(im, "disc"), side, side) if im.getbbox() else None
        return self._picture[key]

    # ---- effects
    def effect(self, bank: int, entry: int) -> Optional[bytes]:
        """The record for the phone; ``None`` where Android has none or it says nothing that a phone could show."""
        key = bank, entry
        if key not in self._effects:
            self._effects[key] = None
            if bank < self.records.bank_count() and entry < self.records.entry_count(bank):
                self._effects[key] = self.convert(bank, entry)
        return self._effects[key]

    def needed(self, records: Sequence[bytes]) -> Tuple[List[List[bytes]], List[List[bytes]]]:
        """(animations, pictures) of a chapter: the phone's own and what these new records use."""
        animations, pictures = [set(b) for b in self._own[0]], [set(b) for b in self._own[1]]
        for r in records:
            at = 11
            for _ in range(r[10]):
                kind, ident = r[at], struct.unpack_from(">H", r, at + 1)[0]
                at += 3
                for _track in range(2):
                    at += 1 + 2 * r[at]
                if kind == 1 and ident >> 12 > 2 and ident >> 12 != 5:
                    animations[ident >> 12].add(ident & 0xFFF)
                    named = self.named.get(ident)
                    images = named.images if named else ()
                else:
                    images = [ident] if kind == 0 else ()
                for i in images:
                    if i >= 0 and not i & 0x800 and i >> 12 <= 2:
                        pictures[i >> 12].add(i & 0xFFF)
        cut = lambda rows, keep: [[e if i in k else b"" for i, e in enumerate(b)][:max(k, default=-1) + 1]                          # noqa: E731
                                  for b, k in zip(rows, keep)]
        return cut(self.animations, animations), cut(self.pictures, pictures)

    def convert(self, bank: int, entry: int, sounds=lambda number: True) -> bytes:
        player = _Player(self.records, bank, entry)
        length = max(1, (player.data.duration + 1) // 2)
        notes: Counter = Counter()
        frames = [player.leaves(2 * k) for k in range(min(length, LAST))]
        if length > LAST:
            notes["longer than a phone can count: the last state stays"] += 1
        tracks: Dict[tuple, Dict[int, tuple]] = {}
        weight: Counter = Counter()                                                                 # how much a layer shows: area and alpha value
        order: List[tuple] = []
        for path in sorted({p for f in frames for p in f}):
            shapes = self._steady([f.get(path) for f in frames])
            for k, f in enumerate(frames):
                leaf = f.get(path)
                if leaf is None:
                    continue
                got = self._look(leaf, shapes[k], k, bank, notes)
                if got is None:
                    continue
                name = path, got[0]
                if name not in tracks:
                    tracks[name] = {}
                    order.append(name)
                tracks[name][k] = got[1:]
                weight[name] += 1 << 20 if leaf.kind == "figure" else leaf.alpha * self._area(name[1], got[1])
        for most, coarse in [(MOST_LAYERS, c) for c in range(8)] + [(MOST_LAYERS // 2, c) for c in (4, 7)]:
            keep = set(sorted(order, key=lambda n: -weight[n])[:most])
            writer = _Writer(coarse, self.named)
            for name in order:
                if name in keep:
                    writer.layer(name[1], tracks[name], bank, len(frames))
            if writer.fits():
                break
        else:
            raise ValueError(f"effect {bank}:{entry} is too much for a phone record")
        if len(keep) < len(order):
            notes["layers left out, more than a phone can hold"] += len(order) - len(keep)
        self.made[bank, entry] = sorted(notes)
        self.notes.update(notes)
        return writer.record(length, self._sounds(player.record, sounds))

    def _area(self, what, show) -> int:
        if show is None or what[1] != 1:
            return show[3] * show[4] if show and what[1] == 0 else show[4] * show[5] if show else 0
        a = self.named.get(what[2])
        if a is None or show[1] >= len(a.anims):
            return 1
        frame = a.anims[show[1]].frames[phone_frame(a.anims[show[1]], show[2])]
        return sum(a.sprites[p.sprite][2] * a.sprites[p.sprite][3] for p in frame.parts if p.kind == 0 and p.sprite < len(a.sprites))

    @staticmethod
    def _steady(leaves) -> List[Optional[tuple]]:
        """Tint and size of a layer in every frame, in few steps; a new step only where the value is clearly nearer to it."""
        out, tint, size = [], None, None
        for leaf in leaves:
            if leaf is None or leaf.kind in ("figure", "box"):
                out.append(((4, 4, 4), (1, 1)))
                continue
            want = tuple(min(max(c, 0.0), 1.0) * 4 for c in leaf.colour)
            if tint is None or max(abs(a - b) for a, b in zip(want, tint)) > 1.1:
                tint = tuple(int(round(v / 2)) * 2 for v in want)
            real = _turn(leaf.matrix)[1]
            near = lambda real: min(SIZES, key=lambda s: abs(s - real) / max(s, real, 0.01))             # noqa: E731
            if leaf.kind == "disc":
                size = 1, 1
            elif size is None or not all(s * 0.7 <= v <= s * 1.45 for s, v in zip(size, real)):
                size = near(real[0]), near(real[1])
            out.append((tint, size))
        return out

    def _look(self, leaf: Leaf, shape, k: int, bank: int, notes: Counter):
        """(what the phone layer shows for good, what changes)."""
        tint, size = shape
        way, real = _turn(leaf.matrix)
        alpha = int(round(min(max(leaf.alpha, 0.0), 1.0) * 255))
        if leaf.light:
            notes["light that is added, as half transparent"] += 1
            alpha = alpha * 3 // 4
        if tint == (0, 0, 0) and leaf.light:
            return None
        if min(real) < 0.1:
            return None
        if leaf.kind == "figure":
            show = None
            if leaf.shown is not None:
                show = ("anim", *self._time(leaf.shown, k), TURNS[way], alpha) if leaf.bound else ("hidden",)
            return ("figure", 1, leaf.source[0] << 12 | leaf.source[1]), show, leaf.place, leaf.anchor
        if leaf.kind == "animation":
            b, e = leaf.source
            if b < 0 or e < 0:
                return None
            if b in (2, 5):                                                                       # weapon, monsters: as they are
                own = self.bare(b, e)
                if own is None:
                    notes["monsters or weapons that the phone has not"] += 1
                    return None
                self.named[b << 12 | e] = own
                return ("weapon", 1, b << 12 | e), ("anim", *self._time(leaf.shown, k), TURNS[way], alpha), leaf.place, leaf.anchor
            got = self.animation(b, e, tint, size, leaf.light)
            if got is None:
                notes["animations without a picture"] += 1
                return None
            if not 0 <= leaf.shown[0] < len(got[1].anims):
                return None
            self.named[got[0]] = got[1]
            return ("animation", 1, got[0]), ("anim", *self._time(leaf.shown, k), TURNS[way], alpha), leaf.place, leaf.anchor
        if leaf.kind == "picture":
            got = self.picture(leaf.source, leaf.shown, tint, size, leaf.light)
            if got is None:
                return None
            return ("picture", 0, got[0]), ("rect", 0, 0, got[1], got[2], ATTRIBUTES[way], alpha), leaf.place, leaf.anchor
        if leaf.kind == "disc":
            radius, outer, inner, filled = leaf.shown
            radius = radius * (real[0] * real[1]) ** 0.5 / 2
            radius = int(min(max(4, round(radius / 4) * 4), 120))
            alpha = int(alpha * max(outer, inner))
            top = max(outer, inner, 0.01)
            got = self.disc(radius, outer / top, inner / top, filled, tint)
            notes["circles as dotted discs"] += 1
            if got is None or not alpha:
                return None
            return ("picture", 0, got[0]), ("rect", 0, 0, got[1], got[2], 0, alpha), leaf.place, leaf.anchor
        w, h = abs(leaf.matrix[0] * leaf.shown[0]) / 2, abs(leaf.matrix[3] * leaf.shown[1]) / 2
        if w < 0.5 or h < 0.5:
            return None
        w, h = (LARGEST if v >= f else max(1, int(round(v))) for v, f in ((w, 240), (h, 184)))
        rgb = tuple(int(round(min(max(c, 0.0), 1.0) * 255)) for c in leaf.colour)
        return ("box", 2, 0x4000), ("box", *rgb, w, h, alpha), leaf.place, leaf.anchor

    @staticmethod
    def _time(shown, k: int):
        """(animation, phone time inside it, phone frame it started at, speed or 0 where it stands, is it started at its beginning)."""
        anim, t, key, still, start, speed = shown
        return anim, t / 2, key, 0.0 if still else speed, start == 0

    @staticmethod
    def _sounds(r: EfcRecord, there) -> List[Tuple[int, int]]:
        out: Dict[int, int] = {}
        for li, layer in enumerate(r.layers):
            if not layer[0]:
                continue
            for t in r.layer_tracks(li)[1:2]:
                for frame, _i, value in r.track_keys(t):
                    number = struct.unpack("<h", r.value(22, value))[0]
                    k = min(frame // 2, LAST)
                    if number > 0 and there(number):
                        while k in out and k < LAST:
                            k += 1
                        out.setdefault(k, number)
        return sorted(out.items())


class _Writer:
    """A phone record in the making. ``coarse`` widens what counts as a straight line."""

    def __init__(self, coarse: int, named: Mapping[int, Anim]):
        self.named = named
        self.near = 0.75 * 1.6 ** coarse
        self.shade = 6 * 1.5 ** coarse
        self.params: List[bytes] = []
        self.motions: List[bytes] = []
        self.layers: List[bytes] = []
        self.full, self.fades = False, True

    def fits(self) -> bool:
        return not self.full and len(self.params) <= 256 and len(self.motions) <= 256 and len(self.layers) <= 255

    @staticmethod
    def _number(rows: List[bytes], row: bytes) -> int:
        if row not in rows:
            rows.append(row)
        return min(rows.index(row), 255)

    def layer(self, what, seen: Dict[int, tuple], bank: int, length: int):
        _name, kind, ident = what
        anim = self.named.get(ident) if kind == 1 else None
        self.fades = _name != "figure"                                                           # a fade still running stops the program when the figure changes its picture
        shows = {k: v[0] for k, v in seen.items() if v[0] is not None}
        shown = self._show(kind, anim, shows, length) if shows or kind != 1 or what[0] != "figure" else []
        moved = self._moves({k: (v[1], v[2]) for k, v in seen.items() if v[1] is not None}, bank)
        if len(shown) > 255 or len(moved) > 255:
            self.full = True
            return
        keys = lambda rows, t: bytes([len(rows)]) + b"".join(bytes([k, self._number(t, r)]) for k, r in rows)       # noqa: E731
        self.layers.append(bytes([kind]) + struct.pack(">H", ident) + keys(shown, self.params) + keys(moved, self.motions))

    # what is seen
    def _show(self, kind: int, anim: Optional[Anim], shows: Dict[int, tuple], length: int) -> List[Tuple[int, bytes]]:
        out: List[Tuple[int, bytes]] = []
        run: List[int] = []
        ks = sorted(shows)
        if ks and ks[0] > 0:
            out.append((0, b"\x01\x00"))
        for i, k in enumerate(ks):
            if shows[k][0] == "hidden":
                if run:
                    out += self._run(kind, anim, shows, run)
                    run = []
                if not out or out[-1][1] != b"\x01\x00":
                    out.append((k, b"\x01\x00"))
                continue
            run.append(k)
            if i + 1 == len(ks) or ks[i + 1] != k + 1:
                out += self._run(kind, anim, shows, run)
                run = []
                if k + 1 < length:
                    out.append((k + 1, b"\x01\x00"))
        return out

    def _run(self, kind, anim, shows, run) -> List[Tuple[int, bytes]]:
        if kind != 1:
            same = lambda k: shows[k][:-1]                                                            # noqa: E731
            return self._pieces(run, same, lambda k: shows[k][-1], lambda k, a, tween: self._param(kind, shows[k], a, tween))
        played = lambda k: (shows[k][1], shows[k][3], shows[k][4], shows[k][6])                        # noqa: E731
        out, i = [], 0
        while i < len(run):
            j = i
            while j + 1 < len(run) and played(run[j + 1]) == played(run[i]):
                j += 1
            part, first = run[i:j + 1], shows[run[i]]
            _n, number, _t, key, speed, whole, turn, _a = first
            alpha = lambda k: shows[k][-1]                                                            # noqa: E731
            pace = int(round(speed * 16))
            begins = whole and speed > 0 and 0 < pace <= 255 and abs(run[i] - key / 2) < 1
            single = anim is not None and number < len(anim.anims) and len(anim.anims[number].frames) == 1
            if begins or single:
                pace = pace if begins else 16
                flags = turn_bits(turn) | (16 if pace != 16 else 0)
                made = self._pieces(part, lambda k: 0, alpha,
                                    lambda k, a, tween: bytes([flags, 0x40 | (0x20 if tween else 0), number]) + (bytes([pace]) if pace != 16 else b"")
                                    + bytes([a]))
                if len(made) == 1 or single and self.fades:
                    out += made
                    i = j + 1
                    continue
            frame = lambda k: phone_frame(anim.anims[number], shows[k][2]) if anim is not None and number < len(anim.anims) else 0    # noqa: E731
            out += self._pieces(part, frame, alpha, lambda k, a, tween: bytes([turn_bits(turn) | 2, 0x40, number, min(frame(k), 255), a]), False)
            i = j + 1
        return out

    @staticmethod
    def _param(kind: int, show, alpha: int, tween: bool) -> bytes:
        b = 0x40 | (0x20 if tween else 0)
        if kind == 0:
            _n, x, y, w, h, attr, _a = show
            return bytes([turn_bits(attr), b, x, y, w, h, alpha])
        _n, r, g, bl, w, h, _a = show
        return bytes([0, b, r, g, bl, w, h, alpha])

    def _pieces(self, run, same, alpha, write, fades: bool = True) -> List[Tuple[int, bytes]]:
        """Keys for a stretch of frames: a new one where something changes at once or where the alpha value bends (a standing frame of an
        animation does not fade, there it goes in steps)."""
        fades = fades and self.fades
        out, i = [], 0
        while i < len(run):
            j = i
            while j + 1 < len(run) and same(run[j + 1]) == same(run[i]) and \
                    (self._straight([alpha(k) for k in run[i:j + 2]], self.shade) if fades else abs(alpha(run[j + 1]) - alpha(run[i])) <= self.shade * 2):
                j += 1
            flat = not fades or max(alpha(k) for k in run[i:j + 1]) - min(alpha(k) for k in run[i:j + 1]) <= self.shade / 3
            more = j + 1 < len(run)
            if flat or not more and i == j:
                out.append((run[i], write(run[i], alpha(run[i]), False)))
                i = j + 1
            elif more and same(run[j + 1]) == same(run[i]) and j > i:                                     # the bend is a key of both stretches
                out.append((run[i], write(run[i], alpha(run[i]), True)))
                i = j
            elif j > i:                                                                              # the end value needs a key of its own
                out.append((run[i], write(run[i], alpha(run[i]), True)))
                out.append((run[j], write(run[j], alpha(run[j]), False)))
                i = j + 1
            else:
                out.append((run[i], write(run[i], alpha(run[i]), False)))
                i = j + 1
        return out

    @staticmethod
    def _straight(v, near: float) -> bool:
        n = len(v) - 1
        return all(abs(v[0] + (v[-1] - v[0]) * i / n - x) <= near for i, x in enumerate(v)) if n > 1 else True

    # where it is
    def _moves(self, places: Dict[int, tuple], bank: int) -> List[Tuple[int, bytes]]:
        out: List[Tuple[int, bytes]] = []
        ks = sorted(places)
        i = 0
        while i < len(ks):
            j = i
            anchor = places[ks[i]][1]
            while j + 1 < len(ks) and ks[j + 1] == ks[j] + 1 and places[ks[j + 1]][1] == anchor \
                    and self._straight([places[k][0][0] / 2 for k in ks[i:j + 2]], self.near) \
                    and self._straight([places[k][0][1] / 2 for k in ks[i:j + 2]], self.near):
                j += 1
            (x0, y0), (x1, y1) = places[ks[i]][0], places[ks[j]][0]
            still = abs(x1 - x0) < 1 and abs(y1 - y0) < 1
            out.append((ks[i], self._motion(places[ks[i]], bank, not still)))
            if still:
                i = j + 1
            elif j + 1 < len(ks) and ks[j + 1] == ks[j] + 1 and places[ks[j + 1]][1] == anchor:
                i = j
            else:
                out.append((ks[j], self._motion(places[ks[j]], bank, False)))
                i = j + 1
        clean: List[Tuple[int, bytes]] = []
        for k, r in out:
            if clean and clean[-1][0] == k:
                clean.pop()
            if clean and clean[-1][1] == r and not r[5]:
                continue
            clean.append((k, r))
        return clean

    @staticmethod
    def _motion(place, bank: int, moving: bool) -> bytes:
        (x, y), anchor = place
        anchor = anchor or b"\0\1\0\1"
        obj = lambda p: K.ObjView(p[0], p[1], 32.0, 48.0)                                            # noqa: E731
        ax, ay = K.calc_anchor(K.View(*SCREEN, obj(BASE), obj(TARGET), BASE, TARGET), anchor)
        source, across, down = anchor[0], anchor[1], anchor[3]
        dx, dy = (x - ax) / 2, (y - ay) / 2
        align = {0: 1, 1: 0, 2: 2}
        if source == 0:
            if bank in FIELD_BANKS:                                                                  # the place that the script names
                mode = 1 | 8
                dx, dy = dx + (across - 1) * 120, dy + (down - 1) * 120
            else:
                mode = 0
                dx, dy = 120 + dx + (across - 1) * 120, 92 + dy + (down - 1) * 92
        else:
            mode = (1 if source in (1, 3, 5) else 2) | (8 if source not in (3, 4) else 0) | align.get(across, 0) << 4 | align.get(down, 0) << 6
        s16 = lambda v: max(-32768, min(32767, int(round(v))))                                          # noqa: E731
        return struct.pack(">BhhB", mode, s16(dx), s16(dy), 1 if moving else 0)

    def record(self, length: int, sounds: Sequence[Tuple[int, int]]) -> bytes:
        def table(rows):
            at, places = 2 * len(rows), []
            for r in rows:
                places.append(at)
                at += len(r)
            return struct.pack(f">{len(rows) + 1}h", len(rows), *places) + b"".join(rows)
        events = [bytes([k, 1, n & 255]) for k, n in sounds][:42]
        listed = bytes([len(events)]) + bytes(len(events) + 3 * i for i in range(len(events))) + b"".join(events)
        params, motions, variants = table(self.params), table(self.motions), b"\0"
        layers = bytes([len(self.layers)]) + b"".join(self.layers)
        at = 10 + len(layers)
        head = struct.pack(">h", length)
        for part in (params, motions, listed, variants):
            head += struct.pack(">h", at)
            at += len(part)
            if at > 32767:
                raise ValueError("a phone record is at most 32 KB")
        return head + layers + params + motions + listed + variants


def turn_bits(turn: int) -> int:
    return (128 if turn & 1 else 0) | (64 if turn & 2 else 0) | (32 if turn & 4 else 0)
