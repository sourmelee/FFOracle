"""Effects of a Pixel Remaster at play: FFSentinel's player (``pr_effect_play.py``) moves them, here they are painted quickly and set among figures.

``Painter`` does with numpy what the player's own ``Canvas`` does dot by dot; a test holds both against each other. ``PixelShows`` lists what a game can show, by what names it,
and a ``PixelReel`` paints a show in the background. No Tk."""
from __future__ import annotations

import math
import os
import threading
import zlib
from dataclasses import dataclass
from functools import cached_property
from typing import Dict, List, Optional

import numpy as np
from PIL import Image

from ...effects.shows import Entry, Reel
from ..ffsentinel import tool
from . import pictures

SIZE = 400, 225                            # dots: 320 by 180 units, the part of the screen that a fight fills, 1.25 dots a unit as in the game
EVERY = 2                                  # a picture for every second step of a sixtieth of a second
MOST = 600                                 # pictures after which an effect without an end is left alone
POSES = 8                                  # pictures a second of a pose that has several (LOW: the game's own pace was not read)
NOBODY, DARK = "nobody", "nothing (dark)"
BACK = 0.045, 0.045, 0.07


# ------------------------------------------------------------------ paint
def _dots(picture):
    if not hasattr(picture, "array"):
        picture.array = np.frombuffer(picture.data, np.uint8).reshape(picture.height, picture.width, 4).astype(np.float32) / 255
    return picture.array


def _edge(k, n, how):
    if how == 1:
        return np.clip(k, 0, n - 1)
    if how == 2:
        k = k % (2 * n)
        return np.where(k < n, k, 2 * n - 1 - k)
    return k % n


def take(picture, u, v):
    """The dots of a picture at places u, v; white where there is none."""
    if picture is None:
        return np.ones((len(u), 4), np.float32)
    dots, (w, h), wrap = _dots(picture), (picture.width, picture.height), picture.wrap
    x, y = u * w, v * h
    if not picture.smooth:
        return dots[_edge(np.floor(y).astype(np.int64), h, wrap[1]), _edge(np.floor(x).astype(np.int64), w, wrap[0])]
    x, y = x - .5, y - .5
    i, j = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = (x - i)[:, None].astype(np.float32), (y - j)[:, None].astype(np.float32)
    left, right, low, high = _edge(i, w, wrap[0]), _edge(i + 1, w, wrap[0]), _edge(j, h, wrap[1]), _edge(j + 1, h, wrap[1])
    return (dots[low, left] * (1 - fx) + dots[low, right] * fx) * (1 - fy) + (dots[high, left] * (1 - fx) + dots[high, right] * fx) * fy


def _smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def dots(k, n, c, tex, u, v, tint, clock):
    """The game's picture program on many dots at once: (colours, alpha, which are drawn). The same as ``pr_effect_play.dot``."""
    r, g, b, a = tint
    fract = lambda x: x - math.floor(x)
    now = clock if n.get("_BuiltInTime", 1) else n.get("_ElapsedSec", 0)
    if n.get("_FlipX"):                       # FF6 alone
        u = u + (1 - 2 * u) * n["_FlipX"]
    if "PIXELATE_ON" in k:
        s = int(n["_PixelScale"])
        u, v = np.floor(s * u) / s, np.floor(s * v) / s
    if "NOISE_ON" in k:
        x = take(tex.get("_NoiseTex"), (u + n["_NOffsetX"]) * n["_NTileX"] + fract(now * n["_NoiseScrollX"]), (v + n["_NOffsetX"]) * n["_NTileY"] + fract(now * n["_NoiseScrollY"]))
        s = n["_NoiseScale"] * ((1 - a) if "SCALE_WITH_ALPHA_ON" in k else 1)
        u, v = u + (x[:, 0] - .5) * s, v + (x[:, 1] - .5) * s
    mu, mv = u, v
    if "POLAR_ON" in k:
        x, y = 2 * (u - .5), 2 * (v - .5)
        u, v = np.arctan2(y, x) * .159154937 + .5, np.sqrt(x * x + y * y)
    bu, bv = u + n["_BaseOffsetX"], v + n["_BaseOffsetY"]
    if "SCROLL_ON" in k:
        bu, bv = bu + fract(now * n["_BaseScrollX"]), bv + fract(now * n["_BaseScrollY"])
    p = take(tex.get("_MainTex"), bu * n["_TileX"], bv * n["_TileY"])
    al = p[:, :3].mean(1) if "BASE_TO_ALPHA_ON" in k else np.ones_like(p[:, 3]) if "GRADIENT_TEX_ON" in k else p[:, 3]
    if "MASK_ON" in k:
        mu, mv = mu + n["_MOffsetX"], mv + n["_MOffsetY"]
        if "MASK_SCROLL_ON" in k:
            mu, mv = mu + fract(now * n["_MaskScrollX"]), mv + fract(now * n["_MaskScrollY"])
        al = al * take(tex.get("_MaskTex"), mu * n["_MTileX"], mv * n["_MTileY"])[:, 0]
    al = al * (1 + n["_AEmission"])
    if "DISSOLVE_ON" in k:
        edge = a * n["_Edge"]
        al = _smooth((al - (1 - a)) / np.where(edge == 0, 1, edge)) * np.where(edge == 0, 0, 1) * n["_DissolveOffset"]
    elif "SUBTRACT_ON" in k:
        al = np.clip(al - (1 - a), 0, 1)
    else:
        al = al * a
    full = al                                 # the edge is found before the steps
    if "ALPHA_REDUCTION_ON" in k:
        s = int(n["_AlphaReductionLevel"])
        al = np.floor(al * s) / s
    drawn = al >= n["_CutOffThreshold"] if "CUTOFF_ON" in k else None
    x = p[:, :3]
    if "GRDIENT_ON" in k:
        dark, light = (np.array(c[q][:3], np.float32) for q in ("_GradientBlackColor", "_GradientWhiteColor"))
        x = dark + (light - dark) * p[:, :1]
    if "GRADIENT_TEX_ON" in k:
        q, base = take(tex.get("_GradientTex"), p[:, 0] + n["_GradientTexSpeed"] * now / 20, np.full(len(p), .5))[:, :3], np.array(c["_GradientTexBase"][:3], np.float32)
        x = base + n["_GradientTexBlend"] * (q - base)
    if "RAMP_ON" in k:
        x = take(tex.get("_RampTex"), p[:, 0] + n.get("_Rspeed", 0) * now / 20, np.full(len(p), .5))[:, :3]
    if "ALPHA_EDGE_ON" in k:
        s = n["_AlphaEdgeMax"] - n["_AlphaEdgeMin"]
        s = _smooth((full - n["_AlphaEdgeMin"]) / s) if s else np.zeros_like(al)
        e = np.array(c["_AlphaEdgeColor"][:3], np.float32)
        x = e + (x - e) * s[:, None]
    x = x * (1 + n["_Emission"]) * (np.stack([r, g, b], 1) if isinstance(r, np.ndarray) else np.array([r, g, b], np.float32))
    if "COLOR_REDUCTION_ON" in k:
        s = int(n["_ColorReductionLevel"])
        x = np.floor(x * s) / s
    if "PREMULTIPLYALPHA_ON" in k:
        x = x * al[:, None]
    return x, al, drawn


def _factor(kind, s, d):
    """What a side of the mix is multiplied by, for all four parts of a dot."""
    if kind in (0, 1):
        return float(kind)
    if kind in (2, 3):
        return d if kind == 2 else s
    if kind in (4, 6):
        return 1 - (d if kind == 4 else s)
    if kind == 9:
        f = np.repeat(np.minimum(s[:, 3:], 1 - d[:, 3:]), 4, 1)
        f[:, 3] = 1
        return f
    if kind in (5, 10):
        return s[:, 3:] if kind == 5 else 1 - s[:, 3:]
    return d[:, 3:] if kind == 7 else 1 - d[:, 3:] if kind == 8 else 1.0


class Painter:
    """The player's ``Canvas`` with numpy."""

    def __init__(self, size=SIZE, scale=1.25, back=(*BACK, 1), middle=None):
        self.w, self.h = size
        self.scale, self.mid = scale, middle or (self.w / 2, self.h / 2)
        self.d = np.empty((self.h, self.w, 4), np.float32)
        self.d[:] = back

    def clear(self):
        return Painter((self.w, self.h), self.scale, (0, 0, 0, 0), self.mid)

    def lay(self, other):
        self.d = np.minimum(1, other.d + self.d * (1 - other.d[:, :, 3:]))

    def spots(self, corners, uv, tint=None):
        """The dots that lie in a corner, a leaning rectangle or a triangle: (rows, columns, u, v, colour)."""
        s = self.scale
        pts = [(self.mid[0] + x * s, self.mid[1] - y * s) for x, y in corners]
        if not all(math.isfinite(c) for p in pts for c in p):
            return None
        four = len(pts) == 4
        (ax, ay), (bx, by), (cx, cy) = pts[0], pts[1], pts[3 if four else 2]
        det = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if abs(det) < 1e-9:
            return None
        left, right = max(0, math.floor(min(p[0] for p in pts))), min(self.w, math.ceil(max(p[0] for p in pts)))
        top, low = max(0, math.floor(min(p[1] for p in pts))), min(self.h, math.ceil(max(p[1] for p in pts)))
        if left >= right or top >= low:
            return None
        dx, dy = np.arange(left, right) + .5 - ax, (np.arange(top, low) + .5 - ay)[:, None]
        i, j = (dx * (cy - ay) - (cx - ax) * dy) / det, ((bx - ax) * dy - dx * (by - ay)) / det
        inside = (i >= 0) & (j >= 0) & ((i < 1) & (j < 1) if four else i + j < 1)
        ys, xs = np.nonzero(inside)
        if not len(ys):
            return None
        i, j = i[ys, xs], j[ys, xs]
        (u0, v0), (u1, v1), (u2, v2) = uv[0], uv[1], uv[3 if four else 2]
        if isinstance(tint, list):
            tint = tuple(a + (b - a) * i + (c - a) * j for a, b, c in zip(*tint))
        return ys + top, xs + left, u0 + (u1 - u0) * i + (u2 - u0) * j, v0 + (v1 - v0) * i + (v2 - v0) * j, tint

    def run(self, faces, tex, clock):
        """Paints faces that share a material: their dots go through the picture program together, and meet the ground one face after the other (or together, where light is only added)."""
        found = [at for f in faces if (at := self.spots(f.p, f.uv, f.tint)) is not None]
        if not found:
            return
        q, many = faces[0].paint, [len(at[0]) for at in found]
        whole = [np.concatenate([at[k] for at in found]) for k in range(4)] if len(found) > 1 else list(found[0][:4])
        tint = found[0][4] if len(found) == 1 else tuple(np.concatenate([np.broadcast_to(np.float32(at[4][k]), n) for at, n in zip(found, many)]) for k in range(4))
        colour, alpha, drawn = dots(q.keys, q.n, q.c, tex, whole[2], whole[3], tint, clock)
        src = np.clip(np.concatenate([colour, alpha[:, None]], 1), 0, 1).astype(np.float32)
        if drawn is not None:
            src[~drawn] = 0
        parts = 4 if int(q.n.get("_AlphaMask", 15)) & 1 else 3
        place = whole[0] * self.w + whole[1]
        flat = self.d.reshape(-1, 4)
        if q.mix[1] == 1 and q.mix[0] in (0, 1, 3, 5, 6, 10) and len(found) > 1:
            light = src * _factor(q.mix[0], src, None)
            if len(place) > len(flat) // 8:
                for k in range(parts):
                    flat[:, k] += np.bincount(place, light[:, k], len(flat)).astype(np.float32)
                np.minimum(flat, 1, out=flat)
            else:
                np.add.at(flat[:, :parts], place, light[:, :parts])
                flat[place] = np.minimum(flat[place], 1)
            return
        start = 0
        for n in many:
            at, s = place[start:start + n], src[start:start + n]
            if drawn is not None:
                keep = drawn[start:start + n]
                at, s = at[keep], s[keep]
            start += n
            dst = flat[at]
            out = np.clip(s * _factor(q.mix[0], s, dst) + dst * _factor(q.mix[1], s, dst), 0, 1)
            flat[at, :parts] = out[:, :parts]

    def paint(self, face, tex, clock):
        self.run([face], tex, clock)

    # ---- figures and the ground
    def stand(self, picture, x, y, look=None, clock=0.0):
        """A figure with its middle at x, y (units); ``look`` as ``Show.looks`` gives it."""
        w, h = picture.width, picture.height
        at = self.spots([(x - w / 2, y - h / 2), (x + w / 2, y - h / 2), (x + w / 2, y + h / 2), (x - w / 2, y + h / 2)], [(0, 0), (1, 0), (1, 1), (0, 1)])
        if at is None:
            return
        ys, xs, u, v, _t = at
        dots_ = take(picture, u, v)
        some = dots_[:, 3] > 0
        ys, xs, dots_, v = ys[some], xs[some], dots_[some], v[some]
        dots_ = tinted(dots_, v, look, clock)
        a = dots_[:, 3:]
        self.d[ys, xs, :3] = dots_[:, :3] * a + self.d[ys, xs, :3] * (1 - a)

    def image(self, shift=(0.0, 0.0)) -> Image.Image:
        d = self.d[:, :, :3]
        if any(shift):
            d = np.roll(d, (round(-shift[1] * self.scale), round(shift[0] * self.scale)), (0, 1))
        return Image.fromarray((d * 255 + .5).astype(np.uint8), "RGB")


def tinted(p, v, look, clock):
    """``pr_effect_play.figure`` on many dots, without the coarse ones and the hollow ones."""
    if look is None:
        return p
    add, n, c = look
    x = p[:, :3]
    if n["_ColorWeight"]:
        k = clock * n["_ColorSpeed"] + x @ np.array([.22, .707, .071], np.float32)
        one, two = (np.array(c[q][:3], np.float32) for q in ("_Color1", "_Color2"))
        x = x + (n["_ColorWeight"] * (v <= n["_ColorStepVertical"]))[:, None] * (one + (two - one) * (k - np.floor(k))[:, None] - x)
    x = np.abs(n["_NegaposiWeight"] - np.clip(x, 0, 1))
    k, t = n["_TintColorWeight"], np.array(c.get("_TintColor", (1, 1, 1, 1)), np.float32)
    x = np.concatenate([x, p[:, 3:]], 1)
    return np.clip(x + k * t if add else x * (1 - k + k * t), 0, 1)


# ------------------------------------------------------------------ what there is to show
@dataclass(frozen=True)
class Shown:
    """An effect by its name, and what names it."""
    effect: str
    users: str = ""


GROUPS = (("ability", "Abilities"), ("weapon", "Weapons"), ("item", "Items"), ("condition", "Conditions"), ("command", "Commands"), ("monster", "Monsters"))
OTHERS = {"battle": "Others of battles", "event": "Of scenes", "map": "On maps"}


class PixelShows:
    """Every effect of a loaded game, under what names it. ``game``: a ``PixelGame``."""

    def __init__(self, game):
        self.game, self.tools = game, tool("pr_effect_play")
        self.effects = tool("pr_effects").Effects(game.files)
        self._posed: Dict[tuple, object] = {}
        self.busy = threading.Lock()                       # the reader keeps open bundles: one show at a time

    @cached_property
    def groups(self) -> Dict[str, List[Entry]]:
        E, G, plain, out, used = self.effects, self.game.files, self.game.reader.plain, {}, set()
        row_name = {i: name for name, rows in E.rows.items() for i in rows if name in E.names}
        for table, group in GROUPS:
            found = {}
            for row, name in row_name.items():
                for t, i in E.users.get(row, ()):
                    if t == table:
                        found.setdefault(i, name)
            for i, name in sorted(found.items()):
                title, old = plain(G.title(table, i)), self.game.older.row(table, i) if self.game.older else None
                used.add(name)
                out.setdefault(group, []).append(Entry(group, i, title or name, Shown(name, f"in the first version number {old}" if old is not None else "")))
        for name, paths in E.names.items():
            if name not in used:
                group = OTHERS.get(paths[0].split("/")[-4].lower(), "Others of battles")
                out.setdefault(group, []).append(Entry(group, len(out.get(group, ())) + 1, name.removeprefix("ef_"), Shown(name)))
        return out

    # ---- who stands there
    def _figure(self, make):
        image = make().convert("RGBA")
        return self.tools.F.Picture("", image.width, image.height, image.transpose(Image.FLIP_TOP_BOTTOM).tobytes(), False, (1, 1))

    @cached_property
    def monsters(self) -> Dict[str, object]:
        """"name (picture)" -> what makes the picture."""
        return {f"{p.name.split(',')[0]} ({p.key})": p.make for p in self.game.pictures("monsters") if p.name and p.name != "shadow"}

    @cached_property
    def members(self) -> Dict[str, Dict[str, str]]:
        """Characters in battle: label -> {pose: path of its picture}."""
        names = {p.key: p.name for p in self.game.pictures("characters") if p.group == "In battle"}
        out = {}
        for folder, paths in pictures._folders(self.game, "Chara/Battle/").items():
            key, poses = os.path.basename(folder).lower(), {os.path.basename(p)[:-4].lower(): p for p in paths}
            if "default_00" in poses:
                out[f"{names[key]} ({key})" if names.get(key) else key] = poses
        return out

    @cached_property
    def poses(self) -> Dict[int, List[str]]:
        """Number of a pose (the game's ``MotionType``) -> the pictures it goes through: from the game's own list, else by its name."""
        try:
            known = {row["key"].lower(): [n.lower() for n in row["names"]] for row in self.game.files.special().get("battle_anim_alias_table") or ()}
        except (KeyError, FileNotFoundError):
            known = {}
        out = {}
        for number, name in self.game.files.enum("Last.Battle.MotionType").items():
            name = name.lower()
            out[number] = known.get(name) or known.get(name.removesuffix("00")) or [f"{name[:-2]}_{name[-2:]}"]
        return out

    @cached_property
    def grounds(self) -> Dict[str, object]:
        return {os.path.basename(folder).lower(): (lambda paths=paths: pictures._one(self.game, paths[0])) for folder, paths in pictures._folders(self.game, "Battle/Background/").items()}

    def monster(self, name):
        """A monster by its label, ready to be painted; None for nobody."""
        make = self.monsters.get(name)
        return None if make is None else self._figure(make)

    def member(self, name, pose="default_00"):
        """A character by its label in a pose; standing where it has no such pose, None for nobody."""
        key = name, pose
        if key not in self._posed:
            poses = self.members.get(name)
            self._posed[key] = None if poses is None else self._figure(lambda: pictures._one(self.game, poses.get(pose) or poses["default_00"]))
        return self._posed[key]

    def play(self, entry: Entry, target: str = "", actor: str = "", ground: str = "") -> "PixelReel":
        return PixelReel(self, entry, target, actor, ground)


class PixelReel(Reel):
    """One effect, painted in the background; pictures come one after the other."""
    rate = 60 / EVERY

    def __init__(self, shows: PixelShows, entry: Entry, target: str, actor: str, ground: str):
        super().__init__(shows, entry, "", 0, 0)
        self.scene = target, actor, ground

    def _run(self) -> None:
        shows, play, (target, actor, ground) = self.shows, self.shows.tools, self.scene
        effect = shows.effects.read(entry_effect(self.entry))
        aim, doer = shows.monster(target), shows.member(actor)
        show = play.Show(effect)
        size = lambda p, usual: (p.width, p.height) if p is not None else usual
        apart = play.Stage() if doer is not None else show.stage         # somebody acts: the two stand apart, as in a fight
        stage = play.Stage(apart.actor, apart.target, size(doer, (32, 40)), size(aim, (48, 48)))
        show = play.Show(effect, stage=stage)
        reaction = tool("pr_effects").reaction
        self.steps = sorted((round(t * self.rate), None, reaction(effect, n, v, shows.game.files).partition(", for ")[2]) for t, n, v in show.events)
        back = None
        if ground in shows.grounds:
            image = shows.grounds[ground]().convert("RGB")
            back = play.F.Picture("", image.width, image.height, image.convert("RGBA").transpose(Image.FLIP_TOP_BOTTOM).tobytes(), False, (1, 1))

        def figures(canvas):
            if aim is not None:
                canvas.stand(aim, *show.standing(0)[0], show.looks(0), show.clock)
            if doer is not None:
                at, pose = show.standing(3)
                pose = show.standing(0)[1] if pose is None else pose               # an effect that a character plays on himself, as in the scenes of VI
                row = shows.poses.get(pose, ["default_00"]) if pose is not None else ["default_00"]
                canvas.stand(shows.member(actor, row[int(show.clock * POSES) % len(row)]), *at, show.looks(3), show.clock)
        while not self._stop:
            for _ in range(EVERY):
                show.step()
            canvas = Painter()
            if back is not None:
                canvas.stand(back, 0, 0, show.looks(1), show.clock)
            play.draw(show, canvas, figures)
            self.frames.append(zlib.compress(canvas.image(show.shake()).tobytes(), 1))
            if show.over_yet():
                return
            if len(self.frames) >= MOST:
                self.endless = True
                return

    def frame(self, index: int, without=()) -> Image.Image:
        return Image.frombytes("RGB", SIZE, zlib.decompress(self.frames[index]))

    def save(self, path, scale: int = 1, without=(), every: int = 1, log=lambda done, all_: None) -> int:
        return super().save(path, scale, without, every, log)


def entry_effect(entry: Entry) -> str:
    return entry.show.effect


def words(shows: PixelShows, entry: Entry) -> Optional[List[str]]:
    """The effect in words, line by line."""
    with shows.busy:
        return tool("pr_effects").told(shows.effects.read(entry_effect(entry)), shows.game.files)
