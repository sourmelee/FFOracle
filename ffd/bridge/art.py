"""Pictures and animations for the phone.

* :func:`write_ic` / :func:`write_entry`: the phone's picture format (8 x 8 tiles, table with mirrored tiles) and a pack entry
  (picture, then other palettes);
* :func:`write_anim`, :func:`android_record`: a ``field_anm.dat`` record of Android as a phone record (section 19). The 34 records
  that both have with the same sprites fix the rule: half the dots, half the frames, a loop [0, end) becomes "from key 0 to key n";
* :func:`half`: an approved Android picture (every phone dot is 2 x 2 dots) back to the phone's size;
* ``placeholder_*``: what stands in for a picture that nobody has drawn or approved. They are meant to be seen: magenta stripes and
  the number of the missing picture.
"""
from __future__ import annotations

import struct
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from PIL import Image

from ..effects.archive import AnmRecord
from ..mobile.anim import Anim, Frame, Part, Sequence_
from .packs import write_pack

Rect = Tuple[int, int, int, int]
#: colours of the placeholders
STRIPE, DARK, LIGHT, PAPER = (255, 0, 200), (40, 16, 48), (250, 210, 245), (150, 90, 150)
_FONT = {c: rows for c, rows in zip("0123456789", (
    "111101101101111", "010110010010111", "111001111100111", "111001111001111", "101101111001001",
    "111100111001111", "111100111101111", "111001001010010", "111101111101111", "111101111001111"))}


# ---------------------------------------------------------------- pictures
def half(im: Image.Image) -> Tuple[Image.Image, int]:
    """(the picture at the phone's size, how many 2 x 2 blocks are not of one colour)."""
    im = im.convert("RGBA")
    w, h = im.width // 2, im.height // 2
    im = im.crop((0, 0, 2 * w, 2 * h))
    small = im.resize((w, h), Image.NEAREST, box=(0, 0, 2 * w, 2 * h))
    px, sp, uneven = im.load(), small.load(), 0
    for y in range(h):
        for x in range(w):
            four = [px[2 * x + i, 2 * y + j] for j in (0, 1) for i in (0, 1)]
            four = [(0, 0, 0, 0) if c[3] < 128 else (*c[:3], 255) for c in four]
            best = max(four, key=four.count)
            uneven += four.count(best) < 4
            sp[x, y] = best
    return small, uneven


def _dots(im: Image.Image) -> List[Optional[Tuple[int, int, int]]]:
    b = im.convert("RGBA").tobytes()
    return [(b[i], b[i + 1], b[i + 2]) if b[i + 3] >= 128 else None for i in range(0, len(b), 4)]


def index_pictures(pictures: Sequence[Image.Image], limit: int = 255) -> Tuple[List[int], List[List[Tuple[int, int, int]]]]:
    """(dots, one palette per picture). The pictures are the same drawing in other colours; number 0 is transparent. More colour
    sets than ``limit``: the rarest become their nearest neighbours."""
    size = pictures[0].size
    if any(p.size != size for p in pictures):
        raise ValueError("variants of one picture differ in size")
    dots = list(zip(*map(_dots, pictures)))
    count: Dict[tuple, int] = {}
    for d in dots:
        if any(d):
            count[d] = count.get(d, 0) + 1
    keep = sorted(count, key=lambda d: -count[d])
    chosen = keep[:limit - 1]
    number = {d: i + 1 for i, d in enumerate(chosen)}
    for d in keep[limit - 1:]:
        far = lambda e: sum((a - b) ** 2 for u, v in zip(d, e) for a, b in zip(u or (0, 0, 0), v or (0, 0, 0)))      # noqa: E731
        number[d] = number[min(chosen, key=far)]
    palettes = [[(0, 0, 0)] + [d[k] or (0, 0, 0) for d in chosen] for k in range(len(pictures))]
    return [number.get(d, 0) if any(d) else 0 for d in dots], palettes


def write_ic(width: int, height: int, dots: Sequence[int], palette: Sequence[Tuple[int, int, int]]) -> bytes:
    """An ``ic`` picture. Sides are filled up to whole tiles by the caller (:func:`pad`)."""
    if width % 8 or height % 8 or not 8 <= width <= 1024 or not 8 <= height <= 1024:
        raise ValueError(f"ic: {width} x {height}")
    n = max(len(palette), 1)
    four, large = n <= 16, width * height >= 4096

    def pack(t):
        return bytes(t[i] << 4 | t[i + 1] for i in range(0, 64, 2)) if four else bytes(t)
    known: Dict[bytes, Tuple[int, int]] = {}
    table, order = [], []
    for ty in range(0, height, 8):
        for tx in range(0, width, 8):
            t = [dots[(ty + y) * width + tx + x] for y in range(8) for x in range(8)]
            key = bytes(t)
            if key not in known:
                number = len(order)
                order.append(t)
                rows = [t[i:i + 8] for i in range(0, 64, 8)]
                for flip, view in ((3, [r[::-1] for r in rows[::-1]]), (2, rows[::-1]), (1, [r[::-1] for r in rows]), (0, rows)):
                    known[bytes(sum(view, []))] = number, flip
            table.append(known[key])
    head = b"ic" + struct.pack(">HHB", width, height, n) + b"".join(bytes((b, g, r)) for r, g, b in palette)
    if large:
        body = b"".join(struct.pack(">H", i | (f & 1) << 15 | (f >> 1) << 14) for i, f in table)
    elif len(order) < 63:
        body = bytes(i | (f & 1) << 7 | (f >> 1) << 6 for i, f in table)
    else:
        body, order = b"\xff", [[dots[(ty + y) * width + tx + x] for y in range(8) for x in range(8)] for ty in range(0, height, 8) for tx in range(0, width, 8)]
    return head + body + b"".join(pack(t) for t in order)


def pad(im: Image.Image) -> Image.Image:
    w, h = max(8, (im.width + 7) // 8 * 8), max(8, (im.height + 7) // 8 * 8)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(im, (0, 0))
    return out


def write_entry(pictures: Sequence[Image.Image]) -> bytes:
    """A pack entry: the first picture, and the other pictures as palettes of it."""
    pictures = [pad(p) for p in pictures]
    dots, palettes = index_pictures(pictures)
    first = write_ic(*pictures[0].size, dots, palettes[0])
    return write_pack([first] + [b"".join(bytes(c) for c in p) for p in palettes[1:]])


# ---------------------------------------------------------------- animations
def write_anim(a: Anim) -> bytes:
    images = bytes([len(a.images), int(a.has_ids)]) + (b"".join(struct.pack(">h", i) for i in a.images) if a.has_ids else b"")
    sprites = bytes([len(a.sprites)]) + b"".join(bytes(s[:5] if len(a.images) > 1 else s[:4]) for s in a.sprites)
    runs = []
    for seq in a.anims:
        frames = [bytes([min(f.duration, 255), len(f.parts)]) + b"".join(map(_part, f.parts)) for f in seq.frames]
        at, places = 3 + 2 * len(frames), []
        for f in frames:
            places.append(at)
            at += len(f)
        runs.append(bytes([len(frames), seq.loop_from, seq.loop_to]) + struct.pack(f">{len(places)}h", *places) + b"".join(frames))
    at, places = 1 + 2 * len(runs), []
    for r in runs:
        places.append(at)
        at += len(r)
    anims = bytes([len(runs)]) + struct.pack(f">{len(places)}h", *places) + b"".join(runs)
    return struct.pack(">3h", 6, 6 + len(images), 6 + len(images) + len(sprites)) + images + sprites + anims


def _part(p: Part) -> bytes:
    if p.kind == 1:
        return b"\x01" + struct.pack(">hhBB", p.x, p.y, p.w, p.h) + bytes(p.rgb)
    flags, out = 0, b""
    for v, short, tiles in ((p.x, 0x80, 0x08), (p.y, 0x40, 0x04)):
        if -128 <= v <= 127:
            flags |= short
            out += struct.pack(">b", v)
        elif v % 8 == 0 and -1024 <= v <= 1016:
            flags |= tiles
            out += struct.pack(">b", v >> 3)
        else:
            out += struct.pack(">h", v)
    if p.attr:
        flags |= 0x20
        out += bytes([p.attr])
    if p.alpha != 255:
        flags |= 0x10
        out += bytes([p.alpha])
    return bytes([flags, p.sprite]) + out


#: DrawImageEx orientation -> phone attribute (the inverse of ``ffd.ports.effects.ORIENT``)
ATTRIBUTE = (0, 1, 2, 3, 4, 6, 7, 5)
LARGEST = 128                                 # a phone sprite is at most 255 dots wide; larger pictures are cut


def android_record(r: AnmRecord) -> Tuple[Anim, List[Tuple[Rect, Tuple[int, int]]], Tuple[int, int]]:
    """(the record for the phone, [(rectangle in Android's sheet, place in the phone's)], size of the phone's sheet). The sheet keeps
    Android's arrangement at half size; the accepted phone sheets of these records are drawn that way."""
    sprites, cuts, pieces, width, height = [], [], {}, 8, 8
    for number, (_image, u, v, w, h) in enumerate(r.sprites):
        pieces[number] = []
        for oy in range(0, max(h, 1), 2 * LARGEST):
            for ox in range(0, max(w, 1), 2 * LARGEST):
                pw, ph = min(w - ox, 2 * LARGEST), min(h - oy, 2 * LARGEST)
                x, y, sw, sh = (u + ox) // 2, (v + oy) // 2, max(1, (pw + 1) // 2), max(1, (ph + 1) // 2)
                if x > 255 or y > 255:
                    raise ValueError("the phone's sheet would be larger than 256 x 256")
                pieces[number].append((len(sprites), ox // 2, oy // 2, sw, sh))
                sprites.append((x, y, sw, sh, 0))
                cuts.append(((2 * x, 2 * y, 2 * sw, 2 * sh), (x, y)))
                width, height = max(width, x + sw), max(height, y + sh)
    anims = []
    for nk, fk, nl, fl in r.anims[:r.n_anims]:
        keys, times = r.keys[fk:fk + nk], []
        seq = Sequence_(0, 0)
        for duration, n, first in keys:
            frame = Frame(max(1, (duration + 1) // 2))
            for spr, x, y, _a, _b, orient, colour, _rot in r.parts[first:first + n]:
                if not 0 <= spr < len(r.sprites):
                    continue
                attr = ATTRIBUTE[orient & 7]
                whole = (r.sprites[spr][3] + 1) // 2, (r.sprites[spr][4] + 1) // 2
                for index, ox, oy, sw, sh in pieces[spr]:
                    if attr & 1:
                        ox = whole[0] - ox - sw
                    if attr & 2:
                        oy = whole[1] - oy - sh
                    if attr & 4:
                        ox, oy = oy, ox
                    frame.parts.append(Part(0, x // 2 + ox, y // 2 + oy, index, attr, colour[0]))
            seq.frames.append(frame)
            times.append(duration)
        for start, end, _limit in r.loops[fl:fl + nl][:1]:
            if end > start:
                at = [sum(times[:i]) for i in range(len(times) + 1)]
                inside = [i for i in range(len(times)) if start <= at[i] < end]
                if len(inside) > 1:
                    seq.loop_from, seq.loop_to = inside[0], inside[-1]
        anims.append(seq)
    return Anim([-1], sprites, anims, False), cuts, (width, height)


def matching_cuts(p: Anim, r: AnmRecord) -> Optional[Tuple[List[Tuple[Rect, Tuple[int, int]]], Tuple[int, int]]]:
    """For a record that the phone has: where in Android's sheet each phone sprite lies. ``None`` when the two records differ."""
    if len(p.sprites) != len(r.sprites) or len(p.anims) != r.n_anims:
        return None
    shift: Dict[int, Tuple[int, int]] = {}
    for seq, (nk, fk, _nl, _fl) in zip(p.anims, r.anims):
        for f, key in zip(seq.frames, r.keys[fk:fk + nk]):
            for a, b in zip(f.parts, r.parts[key[2]:key[2] + key[1]]):
                if a.kind == 0 and a.sprite == b[0] and a.sprite not in shift and a.attr == b[5] == 0:
                    shift[a.sprite] = 2 * a.x - b[1], 2 * a.y - b[2]
    cuts = []
    for k, ((x, y, w, h, _s), (_i, u, v, aw, ah)) in enumerate(zip(p.sprites, r.sprites)):
        dx, dy = shift.get(k, ((aw - 2 * w) // 2, ah - 2 * h))
        cuts.append(((u + dx, v + dy, 2 * w, 2 * h), (x, y)))
    size = max((s[0] + s[2] for s in p.sprites), default=8), max((s[1] + s[3] for s in p.sprites), default=8)
    return cuts, size


def cut_sheet(sheet: Image.Image, cuts, size) -> Tuple[Image.Image, int]:
    """The phone's sheet from Android's (an approved picture: whole 2 x 2 dots)."""
    out, uneven = Image.new("RGBA", size, (0, 0, 0, 0)), 0
    for (u, v, w, h), at in cuts:
        piece = Image.new("RGBA", ((w + 1) // 2 * 2, (h + 1) // 2 * 2), (0, 0, 0, 0))
        piece.paste(sheet.crop((u, v, u + w, v + h)), (0, 0))
        small, n = half(piece)
        uneven += n
        out.paste(small, at)
    return out, uneven


# ---------------------------------------------------------------- placeholders
def _number(im: Image.Image, text: str, x: int, y: int, colour=(255, 255, 255, 255)):
    px = im.load()
    for c in text:
        for i, bit in enumerate(_FONT[c]):
            if bit == "1" and 0 <= x + i % 3 < im.width and 0 <= y + i // 3 < im.height:
                px[x + i % 3, y + i // 3] = colour
        x += 4


def placeholder_figure(w: int, h: int, number: int, palette: int = 0) -> Image.Image:
    """A figure of w x h dots: a head on a body, magenta stripes, dark rim, its number."""
    im = Image.new("RGBA", (max(w, 1), max(h, 1)), (0, 0, 0, 0))
    px = im.load()
    stripe = [STRIPE, (0, 200, 255), (255, 170, 0), (90, 220, 60)][palette % 4]
    r = min(w, h) * 0.28
    cx, cy, top = (w - 1) / 2, r + 0.5, 2 * r

    def inside(x, y):
        if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
            return True
        if y < top - r * 0.3 or y > h - 1:
            return False
        reach = (w / 2 - 0.5) * (0.55 + 0.45 * min(1.0, (y - top + r) / max(1.0, h - top)))
        return abs(x - cx) <= reach
    if w < 8 or h < 8:
        inside = lambda x, y: True                                                              # noqa: E731
    for y in range(h):
        for x in range(w):
            if inside(x, y):
                rim = not all(0 <= x + i < w and 0 <= y + j < h and inside(x + i, y + j) for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                px[x, y] = (*(DARK if rim else stripe if (x + y) // 2 % 3 == 0 else LIGHT), 255)
    text = str(number)
    if w >= 4 * len(text) + 1 and h >= 12:
        x, y = (w - 4 * len(text) + 1) // 2, h - 7
        for j in range(-1, 6):
            for i in range(-1, 4 * len(text)):
                if 0 <= x + i < w and 0 <= y + j < h:
                    px[x + i, y + j] = (*DARK, 255)
        _number(im, text, x, y)
    return im


def placeholder_sheet(sprites: Iterable[Sequence[int]], size: Tuple[int, int], number: int, palette: int = 0) -> Image.Image:
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    for x, y, w, h, *_ in sprites:
        out.paste(placeholder_figure(w, h, number, palette), (x, y))
    return out


def placeholder_tiles(android: Image.Image, walls: Sequence[int], number: int) -> Image.Image:
    """256 x 256: every tile that Android's sheet draws, in flat colours: light where one can walk, dark where not. Only the outline
    (what is transparent) comes from Android's sheet."""
    out = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    a = android.convert("RGBA").getchannel("A").resize((256, 256), Image.NEAREST).load()
    px = out.load()
    for t in range(256):
        wall = walls[t] if t < len(walls) else 0
        base, line = ((96, 72, 104), DARK) if wall else ((206, 186, 206), PAPER)
        for y in range(16):
            for x in range(16):
                X, Y = t % 16 * 16 + x, t // 16 * 16 + y
                if a[X, Y] >= 128:
                    px[X, Y] = (*(STRIPE if (x, y) in ((0, 0), (15, 15)) else line if x == 0 or y == 0 or (wall and (x + y) % 8 == 0) else base), 255)
    return out
