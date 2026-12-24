"""Android pictures that no phone file has, drawn the phone's way.

The approved recipes replace an Android texture by the phone's own picture. What no scratchpad holds stayed in Android's finer style,
so that both styles met on one screen. Here such a texture is made of the phone's big pixels (2 x 2 of Android's) and as few
colours as the phone's pictures of that kind have:

* **recoloured**: the phone has the same picture in other colours. Every colour of it is moved as Android's two versions differ at
  its places. The shapes are the phone's own. On 60 monsters that the phone has in both colours, 94 % of the pixels come out right
  (within 16 of 255); a tile sheet is taken only if nine tenths of its tiles agree with Android's in tone.
* **reduced**: of each 2 x 2 pixels the one that differs least from the other three stays, so that no new colour appears; then
  near colours are joined. On 292 monsters that both versions have, 69 % of the pixels come out as the phone's own (within 8 of 255).

Nothing is scaled by anything but whole numbers. These are stand-ins, not the phone's art, and are marked so (:data:`RECIPES`).
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Tuple

import numpy as np
from PIL import Image, ImageFilter

RECIPES = {"recoloured": "phone-style-recoloured", "reduced": "phone-style-reduced"}
#: colours of a picture on the phone, by the kind of texture (medians of the phone's own); 0 = as many as there are
COLOURS = {"fldchr": 15, "mon": 15, "mc": 128, "btlbg": 32, "efcimg": 15, "feimg": 32}
NAME = re.compile(r"(fldchr|mon|mc|btlbg|efcimg|feimg)(\d+(?:_\d+)*)_(\d+)$")
TITLES = "efcimg3_"                                             # names of chapters, logos: words must stay readable
TILE = 32
SAME_SHAPE, BIG_ALREADY = 0.99, 0.99
OFF_TONE, OFF_TONE_SHARE = 24, 0.1


def _blocks(a: np.ndarray) -> np.ndarray:
    h, w = a.shape[0] // 2, a.shape[1] // 2
    return a[:2 * h, :2 * w].reshape(h, 2, w, 2, 4).transpose(0, 2, 1, 3, 4).reshape(h, w, 4, 4).astype(np.int32)


def _double(p: np.ndarray, like: np.ndarray) -> np.ndarray:
    out = np.zeros_like(like)
    big = p.clip(0, 255).astype(np.uint8).repeat(2, 0).repeat(2, 1)
    out[:big.shape[0], :big.shape[1]] = big
    for axis in (0, 1):                                            # an odd line at the edge repeats the one before it
        if like.shape[axis] % 2 and like.shape[axis] > 1:
            np.moveaxis(out, axis, 0)[-1] = np.moveaxis(out, axis, 0)[-2]
    return out


def _middle(b: np.ndarray) -> np.ndarray:
    """The pixel of each block that differs least from the others; soft edges keep their mean opacity in eight steps."""
    seen = b[..., 3] > 0
    c = b[..., :3]
    far = (np.abs(c[:, :, :, None] - c[:, :, None]).sum(-1) * seen[:, :, None]).sum(-1) + np.where(seen, 0, 10 ** 6)
    out = np.take_along_axis(b, far.argmin(-1)[..., None, None], 2)[:, :, 0].copy()
    if np.isin(b[..., 3], (0, 255)).all():
        out[..., 3] = np.where(seen.sum(2) >= 2, 255, 0)
    else:
        out[..., 3] = np.minimum((b[..., 3].mean(2) + 16) // 32 * 32, 255)
    out[out[..., 3] == 0] = 0
    return out


def fewer_colours(p: np.ndarray, count: int) -> np.ndarray:
    """Joins the nearest colours, the rarer into the more frequent one, until ``count`` are left."""
    seen = p[..., 3] > 0
    c = p[seen][:, :3]
    if not count or not len(c):
        return p
    u, back, n = np.unique(c, axis=0, return_inverse=True, return_counts=True)
    back = back.ravel()
    if len(u) <= count:
        return p
    out = p.copy()
    if len(u) > 512:                                               # a painting: cut the colours first, then take real ones
        groups = np.asarray(Image.fromarray(u.astype(np.uint8)[None]).quantize(count, dither=Image.Dither.NONE)).ravel()
        for g in np.unique(groups):
            k = np.flatnonzero(groups == g)
            mean = (u[k] * n[k, None]).sum(0) / n[k].sum()
            u[k] = u[k[np.abs(u[k] - mean).sum(1).argmin()]]
        out[seen, :3] = u[back]
        return out
    v, weight, to, alive = u.astype(float), n.astype(float), np.arange(len(u)), np.ones(len(u), bool)
    cost = ((v[:, None] - v[None]) ** 2).sum(-1) * (weight[:, None] * weight[None] / (weight[:, None] + weight[None]))
    np.fill_diagonal(cost, np.inf)
    for _ in range(len(u) - count):
        i, j = np.unravel_index(cost.argmin(), cost.shape)
        if weight[i] < weight[j]:
            i, j = j, i
        weight[i] += weight[j]
        alive[j] = False
        to[to == j] = i
        cost[j], cost[:, j] = np.inf, np.inf
        row = ((v[i] - v) ** 2).sum(-1) * (weight[i] * weight / (weight[i] + weight))
        row[~alive], row[i] = np.inf, np.inf
        cost[i], cost[:, i] = row, row
    out[seen, :3] = u[to[back]]
    return out


def reduced(android: np.ndarray, colours: int) -> Optional[np.ndarray]:
    """``None`` where the picture is made of big pixels already."""
    b = _blocks(android)
    if not b.size or (b == b[:, :, :1]).all((2, 3)).mean() >= BIG_ALREADY and b[..., 3].any():
        return None
    return _double(fewer_colours(_middle(b), colours), android)


def recoloured(phone: np.ndarray, android_same: np.ndarray, android: np.ndarray, tiles: bool = False) -> Optional[np.ndarray]:
    """``phone``: the phone's picture on Android's canvas; ``android_same``: Android's in the same colours; ``android``: the colours wanted."""
    if not phone.shape == android_same.shape == android.shape:
        return None
    if ((android_same[..., 3] > 127) == (android[..., 3] > 127)).mean() < SAME_SHAPE:
        return None
    p, a, b = phone.astype(np.int32), android_same.astype(np.int32), android.astype(np.int32)
    shift, valid = b[..., :3] - a[..., :3], (a[..., 3] > 127) & (b[..., 3] > 127)
    out, step = p.copy(), TILE if tiles else max(p.shape)
    for y in range(0, p.shape[0], step):
        for x in range(0, p.shape[1], step):
            cell = (slice(y, y + step), slice(x, x + step))
            q, s, ok = p[cell], shift[cell], valid[cell]
            seen = q[..., 3] > 0
            if not seen.any():
                continue
            rest = np.median(s[ok], axis=0) if ok.any() else np.zeros(3)
            for colour in np.unique(q[seen][:, :3], axis=0):
                here = seen & (q[..., :3] == colour).all(-1)
                moves = s[here][ok[here]]
                out[cell][here, :3] = np.rint(colour + (np.median(moves, axis=0) if len(moves) >= 16 else rest))
    return out.clip(0, 255).astype(np.uint8)


def off_tone(got: np.ndarray, android: np.ndarray) -> float:
    """Share of the tiles of a sheet whose colour, or whose hole, is not that of Android's tile."""
    bad = all_ = 0
    for y in range(0, android.shape[0], TILE):
        for x in range(0, android.shape[1], TILE):
            a, g = android[y:y + TILE, x:x + TILE].astype(int), got[y:y + TILE, x:x + TILE].astype(int)
            on, there = a[..., 3] > 127, g[..., 3] > 127
            if on.any():
                all_ += 1
                bad += (on != there).mean() > 0.1 or np.abs(a[on][:, :3].mean(0) - g[there][:, :3].mean(0)).max() > OFF_TONE
    return bad / max(all_, 1)


def retoned(phone: np.ndarray, android: np.ndarray) -> Optional[np.ndarray]:
    """A ground of the phone in the light of Android's painting: every colour moves by the difference of both, seen from afar."""
    if phone.shape != android.shape:
        return None
    far = lambda a: np.asarray(Image.fromarray(a[..., :3]).filter(ImageFilter.BoxBlur(32))).astype(int)      # noqa: E731
    shift, out = far(android) - far(phone), phone.astype(int)
    for colour in np.unique(phone[..., :3].reshape(-1, 3), axis=0):
        here = (phone[..., :3] == colour).all(-1)
        out[here, :3] = colour + np.rint(np.median(shift[here], axis=0)).astype(int)
    return out.clip(0, 255).astype(np.uint8)


def _key(name: str) -> Optional[Tuple[str, str]]:
    m = NAME.match(name)
    return (m.group(1), m.group(1) + m.group(2)) if m and not name.startswith(TITLES) else None


def fill(names: Iterable[str], android: Callable[[str], Image.Image], phone: Mapping[str, Callable[[], Image.Image]],
         log: Callable[[str], None] = lambda t: None) -> Dict[str, Tuple[Image.Image, str]]:
    """``names``: stems of Android's textures; ``android(stem)``: its picture; ``phone``: stems that a recipe gave already. Gives
    ``{stem: (picture on Android's canvas, "recoloured" or "reduced")}`` for the rest of characters, monsters, tile sheets, grounds and effects."""
    read = lambda im: np.asarray(im.convert("RGBA"))                                             # noqa: E731
    family: Dict[str, List[str]] = defaultdict(list)
    for stem in phone:
        k = _key(stem)
        if k:
            family[k[1]].append(stem)
    out: Dict[str, Tuple[Image.Image, str]] = {}
    for stem in sorted(names):
        k = _key(stem)
        if k is None or stem in phone:
            continue
        kind, model = k
        wanted, got, how = read(android(stem)), None, "recoloured"
        if kind in ("mon", "mc", "btlbg", "fldchr"):
            others = {same: read(android(same)) for same in sorted(family[model])}
            others = {same: a for same, a in others.items() if a.shape == wanted.shape}
            for same in sorted(others, key=lambda n: np.abs(others[n].astype(int) - wanted).mean()):       # the nearest colours first
                own = read(phone[same]())
                got = retoned(own, wanted) if kind == "btlbg" else recoloured(own, others[same], wanted, kind == "mc")
                if got is not None and kind == "mc" and off_tone(got, wanted) > OFF_TONE_SHARE:
                    got = None
                if got is not None:
                    break
        if got is None:
            got, how = reduced(wanted, COLOURS[kind]), "reduced"
        if got is not None:
            out[stem] = (Image.fromarray(got), how)
    log(f"{len(out)} textures in the phone's style: {sum(h == 'recoloured' for _i, h in out.values())} recoloured, {sum(h == 'reduced' for _i, h in out.values())} reduced")
    return out
