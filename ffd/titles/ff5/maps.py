"""Draws Final Fantasy V Android maps the way ``FieldClass2::DrawMapChips`` does, plus data overlays.

For each layer: chips, then water chips at half opacity, then the shadow plane at half opacity
(``SetMapChipsPrimitive`` 152957, ``DrawMapChips`` 153667; HIGH). This is a still picture: it shows the
first frame of animated and waving chips and leaves out scrolling, the far layer and the moving
background. Scales are whole numbers, nearest pixel.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Iterable, Optional

import numpy as np
from PIL import Image, ImageDraw

CHIP = 32
MAX_SIDE = 4096                             # larger maps are drawn at 1:2 or 1:4

#: floor plane byte -> (meaning, colour); CheckMovePass 141660
FLOORS = {1: ("wall", (220, 40, 40)), 2: ("always passable", (60, 200, 90)),
          3: ("layer change", (240, 200, 40)), 4: ("layer change", (240, 200, 40)),
          16: ("layer change", (240, 200, 40)), 19: ("layer change", (240, 200, 40)),
          7: ("damage floor", (240, 120, 20)), 8: ("counter", (60, 140, 240)),
          9: ("half hidden", (150, 90, 220)), 10: ("hidden", (110, 50, 190)), 11: ("player only", (240, 90, 180)),
          20: ("forced move", (40, 210, 210)), 21: ("forced move", (40, 210, 210)),
          22: ("forced move", (40, 210, 210)), 23: ("forced move", (40, 210, 210)),
          32: ("hidden passage", (250, 250, 250))}


def scale_for(info) -> int:
    """1, 2 or 4: how many source pixels one drawn pixel stands for."""
    side = max(info["width"], info["height"]) * CHIP
    return next((s for s in (1, 2, 4) if side // s <= MAX_SIDE), 8)


@lru_cache(maxsize=16)
def _sheet(files, stem, step) -> Optional[np.ndarray]:
    """A chip sheet as 256 pictures: (256, size, size, 4)."""
    image = files.image(stem)
    if image is None:
        return None
    side = 16 * CHIP
    if image.width % CHIP or image.height % CHIP or max(image.size) > side:
        raise ValueError(f"{stem}: a chip sheet cannot be {image.width}x{image.height}")
    # A chip number is always column + 16 * row, also on the smaller water and shadow sheets.
    size, full = CHIP // step, np.zeros((side, side, 4), np.uint8)
    full[:image.height, :image.width] = np.asarray(image)
    return full[::step, ::step].reshape(16, size, 16, size, 4).swapaxes(1, 2).reshape(256, size, size, 4)


class _Files:
    """Makes the loaded files usable as a cache key."""

    def __init__(self, files):
        self.image = files.image


def layer_words(game_map, index) -> Optional[np.ndarray]:
    """Chip words of a layer, rows by columns: chip in the high byte, sheet slot (0 or 1) in the low byte."""
    info, layer = game_map.info, game_map.info["layers"][index]
    if not layer["tile_bytes"]:
        return None
    return np.frombuffer(game_map.chunk, ">u2", info["width"] * info["height"],
                         layer["tile_at"]).reshape(info["height"], info["width"])


def _plane(game_map, index, kind) -> Optional[np.ndarray]:
    info, layer = game_map.info, game_map.info["layers"][index]
    if not layer[kind + "_bytes"]:
        return None
    return np.frombuffer(game_map.chunk, np.uint8, info["width"] * info["height"],
                         layer[kind + "_at"]).reshape(info["height"], info["width"])


def floor_plane(game_map, index) -> Optional[np.ndarray]:
    return _plane(game_map, index, "floor")


def shadow_plane(game_map, index) -> Optional[np.ndarray]:
    return _plane(game_map, index, "shadow")


def _faded(sheet) -> Optional[np.ndarray]:
    """Half opacity, as the engine draws water and shadow chips."""
    if sheet is None:
        return None
    out = sheet.copy()
    out[..., 3] //= 2
    return out


def _blend(canvas, tiles, rows, cols, size):
    """Draw ``tiles[n]`` at chip (rows[n], cols[n]); skips transparent chips, copies opaque ones."""
    alpha = tiles[..., 3]
    low, high = alpha.min(axis=(1, 2)), alpha.max(axis=(1, 2))
    grid = canvas.reshape(canvas.shape[0] // size, size, canvas.shape[1] // size, size, 4).swapaxes(1, 2)
    solid = low == 255
    grid[rows[solid], cols[solid]] = tiles[solid]
    part = ~solid & (high > 0)
    if part.any():
        r, c, t = rows[part], cols[part], tiles[part]
        a = t[..., 3:4].astype(np.uint16)
        under = grid[r, c]
        mixed = (t * a + under * (255 - a) + 127) // 255
        mixed[..., 3] = np.maximum(t[..., 3], under[..., 3])
        grid[r, c] = mixed.astype(np.uint8)


def render(game, game_map, layers: Optional[Iterable[int]] = None, water=True, shadows=True):
    """``(image, step)``; ``step`` source pixels per drawn pixel."""
    info = game_map.info
    step = scale_for(info)
    size, files = CHIP // step, _wrap(game.files)
    canvas = np.zeros((info["height"] * size, info["width"] * size, 4), np.uint8)
    slots = info["chip_slots"]
    records = [np.frombuffer(game.chips[s["mc"]].records, np.uint8).reshape(-1, 23)
               if 0 <= s["mc"] < len(game.chips) else None for s in slots]
    # one water sheet per map, from the first chip sheet that has water; always variant 0
    wet = next((game.chips[s["mc"]].water for s in slots if 0 <= s["mc"] < len(game.chips)
                and game.chips[s["mc"]].water is not None), None)
    water_sheet = _faded(_sheet(files, f"mcw{wet}_0", step)) if water and wet is not None else None
    shadow_sheet = (_faded(_sheet(files, f"mcs{info['shadow_sheet']}_0", step))
                    if shadows and info["shadow_planes"] else None)
    for index in range(len(info["layers"])) if layers is None else sorted(layers):
        words = layer_words(game_map, index)
        if words is not None:
            for slot, sheet in enumerate(slots):
                # chip 0 of the first sheet means "nothing here" on every layer
                rows, cols = np.nonzero((words & 255 == slot) & (words != 0))
                pictures = _sheet(files, f"mc{sheet['mc']}_{sheet['variant']}", step) if len(rows) else None
                if pictures is None:
                    continue
                chips = words[rows, cols] >> 8
                _blend(canvas, pictures[chips], rows, cols, size)
                if water_sheet is not None and records[slot] is not None:
                    place = records[slot][np.minimum(chips, len(records[slot]) - 1)][:, 11:13]
                    has = place.any(axis=1) & (chips < len(records[slot]))
                    if has.any():
                        _blend(canvas, water_sheet[(place[has, 0] & 15) + 16 * (place[has, 1] & 15)],
                               rows[has], cols[has], size)
        plane = shadow_plane(game_map, index) if shadow_sheet is not None else None
        if plane is not None:
            rows, cols = np.nonzero(plane)
            if len(rows):
                _blend(canvas, shadow_sheet[plane[rows, cols]], rows, cols, size)
    return Image.fromarray(canvas, "RGBA"), step


_WRAPPED = {}


def _wrap(files):
    if _WRAPPED.get("of") is not files:
        _WRAPPED.clear()
        _WRAPPED.update(of=files, it=_Files(files))
        _sheet.cache_clear()
    return _WRAPPED["it"]


def draw_overlays(image, game_map, step, floor: Optional[int] = None, events=False, areas=False):
    """A copy of ``image`` with the floor plane of a layer, event boxes and encounter areas."""
    out = image.copy()
    size, info = CHIP // step, game_map.info
    if floor is not None and (plane := floor_plane(game_map, floor)) is not None:
        colours = np.zeros((256, 4), np.uint8)
        colours[1:] = (200, 200, 200, 120)
        for value, (_name, rgb) in FLOORS.items():
            colours[value] = (*rgb, 120)
        tint = Image.fromarray(colours[plane], "RGBA").resize(out.size, Image.Resampling.NEAREST)
        out.alpha_composite(tint)
    draw = ImageDraw.Draw(out)
    if areas:
        for area in game_map.encounters["areas"]:
            whole = area["w"] <= 0 or area["h"] <= 0
            x, y = (0, 0) if whole else (area["x"], area["y"])
            w, h = (info["width"], info["height"]) if whole else (area["w"], area["h"])
            draw.rectangle((x * size, y * size, (x + w) * size - 1, (y + h) * size - 1), outline=(255, 80, 80, 255), width=2)
            draw.text((x * size + 4, y * size + 3), f"group {area['group']} terrain {area['terrain']}", fill=(255, 220, 220, 255))
    if events:
        for ev in game_map.events:
            rec = ev["record"]
            x, y, w, h = rec[2], rec[3], max(rec[4], 1), max(rec[5], 1)
            colour = (90, 200, 255, 255) if rec[9] else (255, 210, 60, 255)
            draw.rectangle((x * size, y * size, (x + w) * size - 1, (y + h) * size - 1), outline=colour, width=2)
            if step == 1:
                draw.text((x * size + 3, y * size + 2), str(ev["id"]), fill=colour)
    return out
