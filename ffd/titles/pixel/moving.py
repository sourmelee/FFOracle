"""The maps of a Pixel Remaster as the game shows them, at any moment: squares that change, colours that run, water, the sea of a world, far and near grounds.

What moves where, and the two picture programs of the game, come from FFSentinel (``pr_moving.py``: evidence in ``docs/games/pr-moving.md``). ``LivingFloor`` does with numpy what
the reader's own ``Moving.picture`` does dot by dot; a test holds both against each other. A ``View`` is a picture of a floor at one moment that is painted only where it is looked at. No Tk."""
from __future__ import annotations

import math
import time
from functools import cached_property

import numpy as np
from PIL import Image

from ..ffsentinel import tool

BAND = 192                                 # rows of a large floor painted at once
KEEP = 6_000_000                           # bytes of a picture up to which what does not move is kept for the next one
F = np.float32


class Look:
    """A picture of the reader (``pr_moving.Look``) for many places at once."""

    def __init__(self, look):
        self.width, self.height, self.wrap, self.smooth = look.width, look.height, look.wrap, look.smooth
        self.dots = (np.frombuffer(b"".join(look.rows), np.uint8).reshape(look.height, look.width, 4) / 255).astype(F)

    def _edge(self, k, n):
        return k % n if self.wrap else np.clip(k, 0, n - 1)

    def at(self, u, v, part=slice(None)):
        """The dots at places u, v (v from the lowest row up); ``part``: which of the four numbers."""
        x, y, w, h, dots = u * self.width, v * self.height, self.width, self.height, self.dots[..., part]
        if not self.smooth:
            return dots[self._edge(np.floor(y).astype(np.int64), h), self._edge(np.floor(x).astype(np.int64), w)]
        x, y = x - .5, y - .5
        i, j = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
        fx, fy = (x - i).astype(F), (y - j).astype(F)
        if dots.ndim == 3:
            fx, fy = fx[..., None], fy[..., None]
        left, right, low, high = self._edge(i, w), self._edge(i + 1, w), self._edge(j, h), self._edge(j + 1, h)
        below = dots[low, left] * (1 - fx) + dots[low, right] * fx
        return below + (dots[high, left] * (1 - fx) + dots[high, right] * fx - below) * fy


def keys(p):
    """``pr_moving.key`` of many dots."""
    weight = np.array((4, 2, 1))
    full, half = ((p[..., :3] > 2 / 3) * weight).sum(-1), ((np.abs(p[..., :3] - .5) <= 1 / 6) * weight).sum(-1)
    return np.where(full > 0, 8, 0) + full + half


def runs(p, runs_of, u):
    """``pr_moving.run`` of many dots: those with alpha 0 take the colour of their run."""
    clear = p[:, 3] <= 0
    if clear.any():
        p = p.copy()
        if u is None or runs_of is None:
            p[clear] = 0
        else:
            k = keys(p[clear])
            q = runs_of.at(np.full(len(k), u), 1 - (8 * k + 4) / 128)
            q[:, 3] *= np.minimum(1, k)
            p[clear] = q
    return p


def _mix(a, b, t):
    return a + (b - a) * (t[:, None] if isinstance(t, np.ndarray) else t)


def between(ask, x, y, lo=None):
    """Dots between four, each no farther than the edge of its square of 16 (``lo``: its first dot). ``x``, ``y`` in dots."""
    if lo is not None:
        x, y = np.clip(x, lo[0], lo[0] + 15), np.clip(y, lo[1], lo[1] + 15)
    i, j, out = np.floor(x + .5), np.floor(y + .5), 0
    for a in (i - .5, i + .5):
        for b in (j - .5, j + .5):
            u, v = (a, b) if lo is None else (np.clip(a, lo[0], lo[0] + 15), np.clip(b, lo[1], lo[1] + 15))
            out = out + (np.abs(x - (2 * i - a)) * np.abs(y - (2 * j - b)))[:, None].astype(F) * ask(u, v)
    return out


def water(n, c, common, ground, mask, runs_of, u, at, under, place, clock, sheet, corner):
    """``pr_moving.water`` of many dots that are not clear: their colours. ``ground(x, y, who)`` a dot of each one's own square, ``mask(x, y)`` of the floor's masks (y downward), ``at`` places in the square,
    ``under`` on the floor, ``place`` on the noise, ``sheet`` the size of the sheet of squares in dots, ``corner`` where on it each one's square begins."""
    (x, y), everyone = at, slice(None)
    base = ground(x, y, everyone)[:, :3]
    w = runs(mask(*under), runs_of, u)
    deep, now, big = w[:, 3], 3 * clock, n["_FluctuationMagnification"]
    fx, fy = place[0] + now * n["_ScrollSpeedX"], place[1] + now * n["_ScrollSpeedY"]
    noise = lambda a, b: common["_NoiseTex"].at(a, b, 0) - F(.5)
    drift = now * n["_FluctuationSpeedScale"] * deep
    wide = n["_FluctuationAspectRatio"] * drift
    sx, sy = noise(fx + wide, fy + drift) * big, noise(fx - wide, fy - drift) * big              # in dots of the sheet
    ox, oy, own, blend = sx / sheet[0], sy / sheet[1], n["_UseCustomWaterColor"], n["_WaterBlendRatio"]
    nx, ny, px, py = n["_NormalSpeedX"] * now, n["_NormalSpeedY"] * now, fx + ox, fy + oy
    large, small = common["_NormalLargeTex"], common["_NormalSmallTex"]
    far = large.at(2 * (px - nx * n["_NormalSpeedScaleL"]), 2 * (py - ny * n["_NormalSpeedScaleL"]), slice(3))
    wide, tall = mask.size
    shine = mask(under[0] + 1.5 * ox * wide, under[1] - np.maximum(3 * oy, 0) * tall)
    shine = np.maximum(0, (shine if u is None else runs(shine, runs_of, u))[:, 2] - F(.75))
    bend, scale = big * n["_CondensingPatternSpeed"], n["_CondensingPatternScale"]
    pattern = common["_CondensingPatternTex"].at((ox * bend + fx) * scale, (oy * bend + fy) * scale)
    tint, foams = np.array(c["_WaterColor"], F), np.array(c["_CondensingPatternColor"][:3], F)
    low = between(lambda a, b: ground(a, b, everyone), x + 3 * sx, y + sy, (0, 0))[:, :3]
    grey = low.mean(1, keepdims=True)
    low = (grey + (low - grey) * n.get("_BaseColorSaturation", 1.0)) * n.get("_BaseColorBrightness", 1.0)
    out = _mix(low, _mix(pattern[:, :3], tint[:3], own), deep * blend)
    grain = np.maximum(noise(fx, fy), 0) * 2
    out = out + (grain * pattern[:, 3] * n["_CondensingPatternIntensity"])[:, None] * foams + (shine * n["_ReflectionIntensity"] * far[:, 1] * 3.2)[:, None]
    second = runs(between(mask, under[0], under[1] - 3 * oy * tall), runs_of, u)
    slopes = large.at((px + nx + .5) / 2, (py + ny + .5) / 2, slice(3)) + far + small.at(8 * (px + nx), 8 * (py + ny), slice(3))
    out = out + (np.clip(.192450091 * slopes.sum(1) - n["_HighlightCutoffThreshold"], 0, 1) * second[:, 2] * n["_HighlightIntensity"])[:, None]
    dry = (1 - second[:, 0]) * (w[:, 0] <= 0) * (deep > 0) * (tint[3] if "_WaterOffsetX" in n else 1)
    who = np.nonzero(w[:, 1] > 0)[0]
    if len(who):                              # water that falls
        fx, fy, x, y, f = fx[who], fy[who], x[who], y[who], now * n["_FallFluctuationSpeed"]
        y = np.clip(y + 2 * noise(32 * fx, 32 * (fy + f)) * n["_FallFluctuationHeight"], 0, 15)
        drops = common["_NoiseTex"].at(8 * (fx + 2 * noise(fx + f, fy) / sheet[0]), 8 * (now * n["_FallSpeed"] + fy * n["_FallLength"]), slice(3))
        p = common["_CondensingPatternTex"].at((corner[0][who] + x) / sheet[0], (corner[1][who] + y) / sheet[1])
        p = _mix(np.concatenate([p[:, :3], (grain[who] * p[:, 3] * n["_CondensingPatternIntensity"])[:, None]], 1), tint, own)
        k, e = (blend + own * (blend * tint[3] - blend)) * p[:, 3], np.maximum(drops - F(.6), 0)
        still = _mix(ground(x, y, who)[:, :3], p[:, :3], k)
        plain = _mix(still, p[:, :3], .2) + np.minimum(e, 1) * 2
        tinted = np.maximum((8 * k * e[:, 0])[:, None] * foams + drops - F(.6), 0) + still
        out[who] = _mix(out[who], _mix(plain, tinted, own), w[who, 1])
    return _mix(base, out, dry)


# ------------------------------------------------------------------ a floor
class LivingFloor:
    """A floor at any moment. ``living``: a ``pr_moving.Moving``."""

    def __init__(self, living):
        self.floor, self.living, self.size = living.F, living, living.size
        self.width, self.height = living.wide, living.tall
        self.squares, self.first, self.number = [np.zeros((16, 16, 4), np.uint8)], {}, {0: 0}
        self.origin = [(0, 0, 1, 1)]          # where a square begins in its sheet, and the size of the sheet
        self.pal = [None]
        shape = living.F.height, living.F.width
        self.layers = [(layer.name, self._grid(layer.squares).reshape(shape), layer.opacity) for layer in living.layers if any(layer.squares)]
        self.masks = {name: (self._grid(d).reshape(shape), n, c) for name, (d, n, c) in living.water.items()}
        self.times = self._times(shape)
        self.squares = np.array(self.squares)
        self.origin = np.array(self.origin)
        self.coloured = [k for k, pal in enumerate(self.pal) if pal is not None]
        self.looks = {}
        self._place, self._kept = None, {}    # what stays the same from one moment to the next where the same part is looked at

    def _grid(self, squares):
        return np.array([self._of(g) for g in squares], np.int32)

    def _of(self, g):
        """The place of a square in ``squares``, where it is laid when first asked for; one that no sheet holds is clear."""
        if g not in self.number:
            try:
                rows = self.living.S.square(g)
                sheet, lines, wide = next(s for s in self.living.S.sets if s[0]["firstgid"] <= g & 0x1FFFFFFF)
                row, column = divmod((g & 0x1FFFFFFF) - sheet["firstgid"], wide)
                self.squares.append(np.frombuffer(b"".join(rows), np.uint8).reshape(16, 16, 4))
                self.origin.append((16 * column, 16 * row, len(lines[0]) // 4, len(lines)))
                self.pal.append(self.living.coloured(g))
                self.number[g] = len(self.squares) - 1
            except (StopIteration, IndexError, ValueError):
                self.number[g] = 0
        return self.number[g]

    def _times(self, shape):
        """{layer: [(places of its squares that change alike, the square)]}."""
        out = {}
        for layer in self.living.layers:
            alike = {}
            for i, g in enumerate(layer.squares):
                if g & 0x1FFFFFFF in self.living.shows:
                    at = i % shape[1], i // shape[1]
                    turned = self.living.regions.get((None, *at), self.living.regions.get((layer.name.split("/")[1], *at)))
                    alike.setdefault((g, turned), []).append(i)
                    for _time, other in self.living.shows[g & 0x1FFFFFFF]:
                        self._of(g & ~0x1FFFFFFF | other)
            out[layer.name] = [(np.array(places), g, places[0] % shape[1], places[0] // shape[1]) for (g, _turned), places in alike.items()]
        return out

    def _now(self, name, grid, clock):
        changing = self.times.get(name)
        if not changing:
            return grid
        out = grid.copy().reshape(-1)
        for places, g, x, y in changing:
            out[places] = self._of(self.living.of(g, clock, (x, y), name.split("/")[1]))
        return out.reshape(grid.shape)

    def _look(self, reader_look):
        if id(reader_look) not in self.looks:
            self.looks[id(reader_look)] = Look(reader_look)
        return self.looks[id(reader_look)]

    @cached_property
    def common(self):
        """The four pictures that all water shares."""
        moving = tool("pr_moving")
        return {name: self._look(self.living.look(moving.COMMON % file)) for name, file in moving.PICTURES.items()}

    def _colours(self, clock, speed):
        """The squares, those with colours that run as they are now."""
        if not self.coloured:
            return self.squares
        out = self.squares.copy()
        for k in self.coloured:
            flat = out[k].reshape(-1, 4)
            clear = np.nonzero(flat[:, 3] == 0)[0]
            q = runs(flat[clear].astype(F) / 255, self._look(self.pal[k]), speed * clock)
            q = np.clip(np.rint(q * 255), 0, 255).astype(np.uint8)
            q[q[:, 3] < 254] = 0
            flat[clear] = q
        return out

    # -------------------------------------------------------- the picture
    def paint(self, clock=0.0, xs=None, ys=None):
        """The dots of columns ``xs`` and rows ``ys`` (all of them if left out) at a time in seconds: rows of (red, green, blue)."""
        xs, ys = np.arange(self.width) if xs is None else np.asarray(xs), np.arange(self.height) if ys is None else np.asarray(ys)
        out = np.empty((len(ys), len(xs), 3), np.uint8)
        place = (int(xs[0]), int(xs[-1]), len(xs), int(ys[0]), int(ys[-1]), len(ys))
        if place != self._place:
            self._place, self._kept = place, {}
        for top in range(0, len(ys), BAND):
            self._band(out[top:top + BAND], clock, xs, ys[top:top + BAND], self._kept.setdefault(top, {}) if out.size <= KEEP else {})
        return out

    def _band(self, out, clock, xs, ys, kept):
        living = self.living
        out[:] = np.clip(np.rint(np.array(living.back[:3]) * 255), 0, 255)
        cells = np.ix_(ys // 16, xs // 16)
        seen = kept.setdefault("seen", {})
        for name, grid, _opacity in self.layers:
            if name not in seen or self.times.get(name):
                seen[name] = self._now(name, grid, clock)[cells]
        for ground in living.far:
            if ground.sea:
                self._sea(out, ground, clock, xs, ys, seen, kept)
            else:
                self._ground(out, ground, clock, xs, ys)
        inner = (ys % 16)[:, None], (xs % 16)[None, :]
        for name, _grid, opacity in self.layers:
            still = not self.times.get(name) and name not in self.masks and not self.coloured
            if still and name in kept:
                self._lay(out, kept[name])
                continue
            squares = self._colours(clock, living.speed[name])
            top = squares[(seen[name], *inner)]
            if name in self.masks:
                top = self._wet(top, squares, name, seen[name], clock, xs, ys)
            top = self._ready(top, opacity)
            self._lay(out, top)
            if still:
                kept[name] = top
        for ground in living.near:
            self._ground(out, ground, clock, xs, ys)

    @staticmethod
    def _ready(top, opacity=1):
        """A layer sorted into dots that cover and dots that let something through: (which, colours, which, colours, alpha)."""
        alpha = top[..., 3]
        whole = np.nonzero(alpha == 255) if opacity == 1 else (np.zeros(0, np.int64),) * 2
        part = np.nonzero((alpha > 0) & (alpha < 255) if opacity == 1 else alpha > 0)
        thin = top[part]
        return whole, top[whole][:, :3], part, thin[:, :3].astype(F), thin[:, 3:].astype(F) * F(opacity / 255)

    @staticmethod
    def _lay(out, ready):
        whole, cover, part, thin, alpha = ready
        out[whole] = cover
        if len(part[0]):
            below = out[part].astype(F)
            out[part] = np.rint(below + (thin - below) * alpha).astype(np.uint8)

    def _ground(self, out, ground, clock, xs, ys):
        look, screen, corner = self.living.look(ground.path), tool("pr_moving").SCREEN, self.living.corner
        if not hasattr(look, "array"):
            look.array = np.frombuffer(b"".join(look.rows), np.uint8).reshape(look.height, look.width, 4)[::-1]
        across, down = ground.line("h", screen[0], corner[0], clock), ground.line("v", screen[1], corner[1], clock)
        places = []
        for line, dots, size in ((down, ys, look.height), (across, xs, look.width)):
            found = [line(int(d)) for d in dots]
            on = np.array([v is not None and 0 <= v < size for v in found], bool)
            places.append((np.nonzero(on)[0], np.array([int(v) for v, k in zip(found, on) if k], np.int64)))
        (rows, v), (columns, u) = places
        if not len(rows) or not len(columns):
            return
        top, at = look.array[np.ix_(v, u)], np.ix_(rows, columns)
        if ground.mix == "over":
            below = out[at]
            self._lay(below, self._ready(top))
            out[at] = below
            return
        a, below = top[..., 3:].astype(F) / 255, out[at].astype(F)
        colour = top[..., :3].astype(F)
        out[at] = np.minimum(255, np.rint(colour * a + below if ground.mix == "add" else below * (1 - a + a * colour / 255))).astype(np.uint8)

    def _sea(self, out, ground, clock, xs, ys, seen, kept):
        """``pr_moving.sea``, where no square lies over it. Its small pictures repeat every 128 dots, or every 512 with the noise, so they are worked out once for a stretch of that size."""
        n, c, tex = self.living.seas[ground.name]
        plan, salt, fresh, noise = (self._look(tex[k]) for k in ("_MainTex", "_OceanTex", "_FreshTex", "_NoiseTex"))
        sun = 1 - ((.5 - n["_SubSolarX"]) ** 2 + (.5 - n["_SubSolarY"]) ** 2) / n["_SubSolarRadius"]
        if "sea" not in kept:
            free = np.ones(out.shape[:2], bool)
            for name, _grid, opacity in self.layers:
                if opacity == 1:
                    free &= ~self._solid[seen[name]]
            at_y, at_x = np.nonzero(free)
            x, y = xs[at_x] + 8, self.height - ys[at_y] - 8
            pu, pv = (x - 8) / 4096, (y + 8) / 4096
            p = plan.at(pu, pv)
            phase = pu * math.cos(n["_WaveDirection"]) + pv * math.sin(n["_WaveDirection"])
            k = ((p[:, 1] + (p[:, 0] - p[:, 1]) * n.get("_WaterControllerChannel", 0)) * n["_OceanRiverBlendRatio"]).astype(F)
            river = np.nonzero(k > 0)[0]
            kept["sea"] = at_y, at_x, phase, (1.25 - 1.25 * p[:, 3]).astype(F), k[river], river, x[river] / 128, y[river] / 128, y % 128 * 128 + x % 128
        at_y, at_x, phase, calm, k, river, rx, ry, small = kept["sea"]
        if not len(at_y):
            return
        tide = 16 * math.sin(n["_OceanScrollSpeed"] * clock)
        d = np.arange(128)
        u, v = np.meshgrid((d + tide) / 128, (d + tide) / 128)
        q = (noise.at(clock * n["_OceanDisplacementSpeed"] + u, clock * n["_OceanDisplacementSpeed"] + v, 0) - .5) / n["_OceanDisplacementScaleFactor"]
        q = salt.at(u - q * n["_OceanHorizontalDisplacementScale"], v - q * n["_OceanVerticalDisplacementScale"])
        q = (q[..., :3] * q[..., 3:]).astype(F) * F(n["_OceanAlphaIntensity"]) + np.array(c["_OceanAddColor"][:3], F) * F(n["_OceanBaseIntensity"])
        wave = ((.5 + .5 * np.sin((clock * n["_WaveSpeed"] + phase) / n["_WaveLength"])) * calm + sun).astype(F)
        colour = np.clip(q.reshape(-1, 3)[small] * wave[:, None] + np.array(c["_OceanBaseColor"][:3], F), 0, 1)
        if len(river):
            t = clock / 20
            foam = np.maximum(0, noise.at((rx - 2 * t) / 4, (ry + 2 * t) / 4, 0) * noise.at(2 * (rx + t / 4), 2 * (ry - t / 4), 0) - .25) * 4
            grey = fresh.at(rx, ry, slice(3)).mean(1)
            foam = (foam * (grey * foam - grey / 2) + grey / 2) * n["_FreshAlphaIntensity"] * 4 * sun
            sweet = np.clip(foam[:, None] + np.array(c["_FreshBaseColor"][:3]) / 2 + 4 * sun * np.array(c["_FreshAddColor"][:3]) * n["_FreshBaseIntensity"], 0, 1)
            colour[river] = _mix(colour[river], sweet, k)
        out[at_y, at_x] = np.rint(np.clip(colour, 0, 1) * 255).astype(np.uint8)

    @cached_property
    def _solid(self):
        return (self.squares[..., 3] == 255).all((1, 2))

    def _wet(self, top, squares, name, seen, clock, xs, ys):
        grid, n, c = self.masks[name]
        where = (grid[np.ix_(ys // 16, xs // 16)] > 0) & (top[..., 3] >= 254)
        if not where.any():
            return top
        row, column = np.nonzero(where)
        x, y, mine, W, H = xs[column], ys[row], seen[row, column], self.width, self.height

        def mask(a, b):
            """The picture of all masks; the program asks from the lowest line up, so a place between two dots falls to the lower one here."""
            a, b = np.clip(np.floor(a), 0, W - 1).astype(np.int64), np.clip(np.ceil(b) - 1, 0, H - 1).astype(np.int64)
            return self.squares[grid[b // 16, a // 16], b % 16, a % 16].astype(F) / 255

        mask.size = W, H
        dx, dy = n.get("_WaterOffsetX", 0) * W, n.get("_WaterOffsetY", 0) * H
        runs_of, u = next((self._look(p) for p in self.living.pal if p), None), tool("pr_moving").along(n, clock)
        sheets, which = np.unique(self.origin[mine][:, 2:], axis=0, return_inverse=True)
        out = top.copy()
        for k, sheet in enumerate(sheets.tolist()):             # how far a place shifts depends on the size of the sheet
            part = np.nonzero(which.reshape(-1) == k)[0]
            a, b, chosen = x[part], y[part], mine[part]

            def ground(p, q, who, chosen=chosen):
                return squares[chosen[who], np.clip(np.floor(q), 0, 15).astype(np.int64), np.clip(np.floor(p), 0, 15).astype(np.int64)].astype(F) / 255

            got = water(n, c, self.common, ground, mask, runs_of, u, (a % 16 + .5, b % 16 + .5), (a + .5 + dx, b + .5 - dy), ((a + .5) / 128, (H - b - .5) / 128), clock, sheet, (self.origin[chosen, 0], self.origin[chosen, 1]))
            out[row[part], column[part], :3] = np.rint(np.clip(got, 0, 1) * 255).astype(np.uint8)
        return out


class View:
    """A floor at one moment as a picture that is painted only where it is looked at (``ImagePanel`` asks ``seen``). ``marks``: a place where the boxes of the page are kept from one moment to the next."""

    mode = "RGB"

    def __init__(self, floor: LivingFloor, clock: float, marks: dict):
        self.floor, self.clock, self.marks, self.marked = floor, clock, marks, False
        self.size = self.width, self.height = floor.width, floor.height

    def overlay(self, draw) -> "View":
        """This picture with boxes over it, which ``draw`` puts on a clear picture of the same size."""
        if "boxes" not in self.marks:
            self.marks["boxes"] = draw(Image.new("RGBA", self.size))
        self.marked = True
        return self

    def seen(self, box, step=1) -> Image.Image:
        (x0, y0, x1, y1), began = box, time.perf_counter()
        image = Image.fromarray(self.floor.paint(self.clock, np.arange(x0, x1, step), np.arange(y0, y1, step)))
        if self.marked:
            boxes = self.marks["boxes"].crop(box)
            boxes = boxes if step == 1 else boxes.crop((0, 0, image.width * step, image.height * step)).resize(image.size, Image.Resampling.NEAREST)
            image.paste(boxes, (0, 0), boxes)
        self.marks["took"] = time.perf_counter() - began
        return image

    @property
    def took(self) -> float:
        """Seconds that the last of these pictures took, so that the page can leave the window time for other things."""
        return self.marks.get("took", 0.0)

    def crop(self, box) -> Image.Image:
        return self.seen(box)

    def save(self, path, *more, **how):
        self.seen((0, 0, *self.size)).save(path, *more, **how)
