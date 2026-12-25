"""Android pictures that no phone file has, drawn the phone's way.

The approved recipes replace an Android texture by the phone's own picture. What no scratchpad holds stayed in Android's finer style,
so that both styles met on one screen. Here such a texture is made of the phone's big pixels (2 x 2 of Android's) and as few
colours as the phone's pictures of that kind have:

* **recoloured**: the phone has the same picture in other colours. Every colour of it is moved as Android's two versions differ at
  its places. The shapes are the phone's own. On 40 monsters that the phone has in both colours, 98 % of the pixels come out right
  (within 16 of 255). Not for tile sheets: of 40 pairs only 52 % come out right, because the phone's nights are not Android's.
* **reduced**: of each 2 x 2 pixels the one that differs least from the other three stays, so that no new colour appears; then
  near colours are joined. On 292 monsters that both versions have, 69 % of the pixels come out as the phone's own (within 8 of 255).

Nothing is scaled by anything but whole numbers. These are stand-ins, not the phone's art, and are marked so (:data:`RECIPES`).
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageFilter

RECIPES = {"recoloured": "phone-style-recoloured", "reduced": "phone-style-reduced"}
#: colours of a picture on the phone, by the kind of texture (medians of the phone's own); 0 = as many as there are
COLOURS = {"fldchr": 15, "mon": 15, "mc": 128, "btlbg": 32, "efcimg": 15, "feimg": 32}
NAME = re.compile(r"(fldchr|mon|mc|btlbg|efcimg|feimg)(\d+(?:_\d+)*)_(\d+)$")
TITLES = "efcimg3_"                                             # names of chapters, logos: words must stay readable
SAME_SHAPE, BIG_ALREADY = 0.99, 0.99


def blocks(a: np.ndarray) -> np.ndarray:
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


def middle(b: np.ndarray) -> np.ndarray:
    """Which pixel of each block (0 to 3) differs least from the others."""
    seen, c = b[..., 3] > 0, b[..., :3]
    far = (np.abs(c[:, :, :, None] - c[:, :, None]).sum(-1) * seen[:, :, None]).sum(-1) + np.where(seen, 0, 10 ** 6)
    return far.argmin(-1)


def _middle(b: np.ndarray) -> np.ndarray:
    """The pixel of :func:`middle`; soft edges keep their mean opacity in eight steps."""
    seen = b[..., 3] > 0
    out = np.take_along_axis(b, middle(b)[..., None, None], 2)[:, :, 0].copy()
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
    b = blocks(android)
    if not b.size or (b == b[:, :, :1]).all((2, 3)).mean() >= BIG_ALREADY and b[..., 3].any():
        return None
    return _double(fewer_colours(_middle(b), colours), android)


def recoloured(phone: np.ndarray, android_same: np.ndarray, android: np.ndarray, tiles: bool = False) -> Optional[np.ndarray]:
    """``phone``: the phone's picture on Android's canvas; ``android_same``: Android's in the same colours; ``android``: the colours wanted.
    One new colour for each colour of the phone, as its palettes are: the change where Android's own colour is nearest to it."""
    if not phone.shape == android_same.shape == android.shape:
        return None
    if ((android_same[..., 3] > 127) == (android[..., 3] > 127)).mean() < SAME_SHAPE:
        return None
    p, a, b = phone.astype(np.int32), android_same.astype(np.int32), android.astype(np.int32)
    seen = p[..., 3] > 0
    valid = seen & (a[..., 3] > 127) & (b[..., 3] > 127)
    if not valid.any():
        return None
    rest = np.median((b - a)[valid][:, :3], axis=0)
    out, code = p.copy(), p[..., 0] << 16 | p[..., 1] << 8 | p[..., 2]
    for c in np.unique(code[seen]):
        here, colour = seen & (code == c), np.array([c >> 16, c >> 8 & 255, c & 255])
        at = here & valid
        if at.sum() < 16:
            out[here, :3] = colour + np.rint(rest).astype(int)
            continue
        old, new = a[at][:, :3], b[at][:, :3]
        far = np.abs(old - colour).sum(1)
        near = far <= np.quantile(far, 0.25)
        moved = colour + np.median(new[near] - old[near], axis=0)
        if tiles:                                                  # a night: a share of the light, not a step down
            before, after = np.median(old[near], axis=0), np.median(new[near], axis=0)
            moved = np.where(after < before, colour * (after + 8) / (before + 8), moved)
        out[here, :3] = np.rint(moved).astype(int)
    return out.clip(0, 255).astype(np.uint8)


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
        others = [(lambda n=n: read(phone[n]()), lambda n=n: read(android(n))) for n in sorted(family[model])]
        got, how = one(kind, read(android(stem)), others)
        if got is not None:
            out[stem] = (Image.fromarray(got), how)
    log(f"{len(out)} textures in the phone's style: {sum(h == 'recoloured' for _i, h in out.values())} recoloured, {sum(h == 'reduced' for _i, h in out.values())} reduced")
    return out


def one(kind: str, wanted: np.ndarray, others: Sequence[Tuple[Callable[[], np.ndarray], Callable[[], np.ndarray]]] = ()) -> Tuple[Optional[np.ndarray], str]:
    """``others``: the same picture in other colours, (the phone's on Android's canvas, Android's)."""
    if kind in ("mon", "btlbg", "fldchr"):
        known = [(own, a) for own, a in ((own, same()) for own, same in others) if a.shape == wanted.shape]
        for own, same in sorted(known, key=lambda q: np.abs(q[1].astype(int) - wanted).mean()):                # the nearest colours first
            got = retoned(own(), wanted) if kind == "btlbg" else recoloured(own(), same, wanted)
            if got is not None:
                return got, "recoloured"
    return reduced(wanted, COLOURS[kind]), "reduced"
