"""Fast pictures and canvases for FFSentinel's ``ffrk_media``: decoded with Pillow, drawn with numpy. The rules of drawing stay there."""
from __future__ import annotations

import io
import json
import math
import threading
import zlib
from collections import OrderedDict

import numpy as np
from PIL import Image

from ..ffsentinel import tool

M = tool("ffrk_media")
SOFT_LIMIT = 4096                          # no picture is drawn wider or higher


class Picture(M.Picture):
    """A picture of the reader that also keeps its pixels as an array (height, width, 4), 0 to 255."""

    def __init__(self, w, h, data=None, pixels=None):
        self.w, self.h = w, h
        self.pixels = pixels if pixels is not None else np.frombuffer(bytes(data if data is not None else w * h * 4), np.uint8).reshape(h, w, 4)

    @property
    def data(self):
        return self.pixels.tobytes()

    def part(self, x, y, w, h):
        out = np.zeros((h, w, 4), np.uint8)
        x0, y0, x1, y1 = max(0, x), max(0, y), min(self.w, x + w), min(self.h, y + h)
        if x1 > x0 and y1 > y0:
            out[y0 - y:y1 - y, x0 - x:x1 - x] = self.pixels[y0:y1, x0:x1]
        return Picture(w, h, pixels=out)

    def put(self, other, x, y):
        x0, y0, x1, y1 = max(0, x), max(0, y), min(self.w, x + other.w), min(self.h, y + other.h)
        if x1 > x0 and y1 > y0:
            if not self.pixels.flags.writeable:
                self.pixels = self.pixels.copy()
            self.pixels[y0:y1, x0:x1] = other.pixels[y0 - y:y1 - y, x0 - x:x1 - x]

    def cut(self, ux, uy, uw, uh):
        """(the part as a Pillow picture, how far its corner lies from the asked one across and down), or ``None``. Kept, since particles ask again and again."""
        kept = self.__dict__.setdefault("_cuts", {})
        key = (ux, uy, uw, uh)
        if key not in kept:
            x0, y0, x1, y1 = max(0, math.floor(ux)), max(0, math.floor(uy)), min(self.w, math.ceil(ux + uw)), min(self.h, math.ceil(uy + uh))
            if len(kept) > 40:
                kept.clear()
            kept[key] = (Image.fromarray(np.ascontiguousarray(self.pixels[y0:y1, x0:x1])), x0 - ux, y0 - uy) if x1 > x0 and y1 > y0 else None
        return kept[key]

    def turned(self):
        return Picture(self.h, self.w, pixels=np.ascontiguousarray(np.rot90(self.pixels)))

    def image(self) -> Image.Image:
        return Image.fromarray(np.ascontiguousarray(self.pixels), "RGBA")


def decode(blob: bytes) -> Picture:
    """A PNG (one file of the app is a GIF under that name)."""
    try:
        image = Image.open(io.BytesIO(blob)).convert("RGBA")
    except (OSError, SyntaxError, ValueError, zlib.error) as exc:
        raise ValueError(str(exc)) from None
    return Picture(*image.size, pixels=np.asarray(image))


class Canvas(M.Canvas):
    """Colours multiplied by alpha, as numbers, so that light adds up as in the game. Hard pixels, like the reader's own canvas."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.p = np.zeros((h, w, 4), np.float32)

    def draw(self, q, m, w, h, ax, ay, uv=None, colour=(1, 1, 1), alpha=1.0, add=False, wrap=False):
        a, b, c, d, x, y = m
        det = a * d - b * c
        if abs(det) < 1e-9 or not w or not h or alpha <= 0:
            return
        ux, uy, uw, uh = uv or (0, 0, q.w, q.h)
        xs, ys = (-ax * w, (1 - ax) * w), (-ay * h, (1 - ay) * h)
        px, py = [a * i + c * j + x for i in xs for j in ys], [b * i + d * j + y for i in xs for j in ys]
        x0, x1 = max(0, math.floor(min(px))), min(self.w, math.ceil(max(px)))
        y0, y1 = max(0, math.floor(min(py))), min(self.h, math.ceil(max(py)))
        if x1 <= x0 or y1 <= y0:
            return
        dx, dy = np.arange(x0, x1, dtype=np.float64) + .5 - x, (np.arange(y0, y1, dtype=np.float64) + .5 - y)
        if not b and not c:                                 # nothing is turned: rows and columns can be picked apart
            u, v = d / det * uw / w * dx + ax * uw, a / det * uh / h * dy + ay * uh
            iu, iv = (u >= 0) & (u < uw), (v >= 0) & (v < uh)
            s, t = (ux + u[iu]).astype(np.intp), (uy + v[iv]).astype(np.intp)
            if wrap:
                s, t = s % q.w, t % q.h
            else:
                ks, kt = (s >= 0) & (s < q.w), (t >= 0) & (t < q.h)
                iu[np.flatnonzero(iu)[~ks]] = False
                iv[np.flatnonzero(iv)[~kt]] = False
                s, t = s[ks], t[kt]
            if not len(s) or not len(t):
                return
            left, top = x0 + int(np.argmax(iu)), y0 + int(np.argmax(iv))
            self._lay(self.p[top:top + len(t), left:left + len(s)], q.pixels[t[:, None], s[None]], colour, alpha, add)
            return
        if not wrap:                                        # turned: Pillow picks the dots, by the same rule of hard pixels
            part = q.cut(ux, uy, uw, uh)
            if part is None:
                return
            ka, kb, kc, kd = d / det * uw / w, -c / det * uw / w, -b / det * uh / h, a / det * uh / h
            found = part[0].transform((x1 - x0, y1 - y0), Image.Transform.AFFINE,
                                      (ka, kb, ka * (x0 - x) + kb * (y0 - y) + ax * uw - part[1], kc, kd, kc * (x0 - x) + kd * (y0 - y) + ay * uh - part[2]), Image.Resampling.NEAREST)
            box = found.getchannel("A").getbbox()
            if box:
                self._lay(self.p[y0 + box[1]:y0 + box[3], x0 + box[0]:x0 + box[2]], np.asarray(found.crop(box)), colour, alpha, add)
            return
        dy = dy[:, None]
        u = (d * dx - c * dy) / det * uw / w + ax * uw
        v = (a * dy - b * dx) / det * uh / h + ay * uh
        inside = (u >= 0) & (u < uw) & (v >= 0) & (v < uh)
        s, t = (ux + u).astype(np.intp), (uy + v).astype(np.intp)
        s, t = s % q.w, t % q.h
        if not inside.any():
            return
        rows, columns = np.nonzero(inside)
        view = self.p[y0:y1, x0:x1]
        some = view[rows, columns]
        self._lay(some, q.pixels[t[rows, columns], s[rows, columns]], colour, alpha, add)
        view[rows, columns] = some

    @staticmethod
    def _lay(under, over, colour, alpha, add):
        over = over.astype(np.float32) / 255
        strength = over[..., 3:] * np.float32(min(alpha, 1.0) if not add else alpha)
        light = over[..., :3] * strength * np.asarray(colour, np.float32)
        if add:
            under[..., :3] += light
        else:
            under *= 1 - strength
            under[..., :3] += light
            under[..., 3:] += strength

    def picture(self, ground=None) -> Picture:
        p = self.p
        if ground is not None:
            rgb, alpha = p[..., :3] + np.asarray(ground, np.float32) * (1 - p[..., 3:]), np.ones(p.shape[:2] + (1,), np.float32)
        else:
            alpha = np.maximum(p[..., 3:], np.clip(p[..., :3].max(axis=2, keepdims=True), 0, 1))    # light that was added to nothing
            rgb = np.divide(p[..., :3], alpha, out=np.zeros_like(p[..., :3]), where=alpha > 0)
        out = np.rint(np.clip(np.concatenate((rgb, alpha), axis=2), 0, 1) * 255).astype(np.uint8)
        return Picture(self.w, self.h, pixels=out)

    def image(self, ground=None) -> Image.Image:
        return self.picture(ground).image()


class Store(M.Store):
    """The reader's store of files with the fast pictures. What it keeps in memory is bounded, since the app has 26,601 scenes."""
    KEEP = {"_png": 96, "_parts": 600, "_json": 400, "_sheet": 1500}

    def __init__(self, dump):
        super().__init__(dump)
        self._json, self._sheet, self._parts = OrderedDict(), OrderedDict(), OrderedDict()
        self._lock = threading.RLock()                      # frames are drawn ahead beside the window

    def _keep(self, which, key, make):
        with self._lock:
            kept = getattr(self, which)
            if key not in kept:
                kept[key] = make()
                while len(kept) > self.KEEP[which]:
                    kept.popitem(last=False)
            return kept[key]

    def json(self, address):
        name = self.plain(address)
        return self._keep("_json", name, lambda: json.loads(self.dump.read(self.by[name])))

    def picture(self, address):
        name = self.plain(address)
        return self._keep("_png", name, lambda: decode(self.dump.read(self.by[name])))

    def sheet(self, picture):
        with self._lock:
            return super().sheet(picture)

    def part(self, picture, name):
        def make():
            f = self.sheet(picture)[name]
            r, place, whole = f["frame"], f["spriteSourceSize"], f["sourceSize"]
            turned = f.get("rotated")
            cut = self.picture(picture).part(r["x"], r["y"], *((r["h"], r["w"]) if turned else (r["w"], r["h"])))
            out = Picture(whole["w"], whole["h"])
            out.put(cut.turned() if turned else cut, place["x"], place["y"])
            return out
        return self._keep("_parts", (self.plain(picture), name), make)

    def forget(self, most=300):
        """Drop scenes, figures and particle files that were read, once they are many."""
        with self._lock:
            mine = [k for k in M._made if k[1] == id(self)]
            if len(mine) > most:
                for k in mine:
                    del M._made[k]


def layers_picture(store: Store, layers) -> Picture:
    """The layers of a figure's frame as one picture; the middle of the picture is the middle of the figure."""
    parts = [(store.part(i, p), x, y) for i, p, x, y in layers if store.has(i) and p in store.sheet(i)]
    if not parts:
        return Picture(1, 1)
    if len(parts) == 1 and not parts[0][1] and not parts[0][2]:
        return parts[0][0]
    canvas = Canvas(int(max(q.w + 2 * abs(x) for q, x, _y in parts)), int(max(q.h + 2 * abs(y) for q, _x, y in parts)))
    for q, x, y in parts:
        canvas.draw(q, (1, 0, 0, 1, canvas.w / 2 + x, canvas.h / 2 + y), q.w, q.h, .5, .5)
    return canvas.picture()


def cropped(image: Image.Image, edge=0) -> Image.Image:
    """Without the clear border."""
    box = image.getchannel("A").getbbox()
    if not box:
        return image.crop((0, 0, 1, 1))
    return image.crop((max(0, box[0] - edge), max(0, box[1] - edge), min(image.width, box[2] + edge), min(image.height, box[3] + edge)))
