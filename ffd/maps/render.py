"""Pictures of FFD / FFL maps from their tile planes and tile sheets. No Tk; the Maps, Export and Compare pages use this."""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image


def mobile_map(parsed, sheets, visible=None):
    """An i-mode map (``parse_mobile_map_chunk``) with its two tile sheets, 16 pixels a tile.

    Three bytes a cell hold two layers of 12 bits, two bytes one layer; bits 8-11 choose the sheet. One byte is a tile of the
    only sheet. ``visible``: which layers to draw.
    """
    w, h, bpt, td = parsed["w"], parsed["h"], parsed["bpt"], parsed["tile_data"]
    if w <= 0 or h <= 0:
        return None
    TILE = 16
    canvas = Image.new("RGBA", (w * TILE, h * TILE), (0, 0, 0, 255))

    def place(t_id: int, px: int, py: int) -> None:
        ts_sel   = (t_id >> 8) & 0xF
        tile_num = t_id & 0xFF
        if 0 <= ts_sel < 2 and sheets[ts_sel] is not None:
            ts = sheets[ts_sel]
            tx = (tile_num % 16) * TILE
            ty = (tile_num // 16) * TILE
            if tx + TILE > ts.width or ty + TILE > ts.height:
                return
            tile = ts.crop((tx, ty, tx + TILE, ty + TILE))
            canvas.paste(tile, (px, py), tile)

    single_layer = 0 if parsed.get("layer0", True) else 1
    if bpt != 3 and visible is not None and not visible[single_layer]:
        return canvas
    if bpt == 3:
        for y in range(h):
            for x in range(w):
                p = (y * w + x) * 3
                if p + 3 > len(td):
                    continue
                v = (td[p] << 16) | (td[p+1] << 8) | td[p+2]
                if visible is None or visible[0]:
                    place(v & 0xFFF, x * TILE, y * TILE)
                if visible is None or visible[1]:
                    place((v >> 12) & 0xFFF, x * TILE, y * TILE)
    elif bpt == 2:
        for y in range(h):
            for x in range(w):
                p = (y * w + x) * 2
                if p + 2 > len(td):
                    continue
                v = (td[p] << 8) | td[p+1]
                place(v, x * TILE, y * TILE)
    else:
        ts_sel = 0 if sheets[0] is not None else 1
        for y in range(h):
            for x in range(w):
                p = y * w + x
                if p >= len(td):
                    continue
                place((ts_sel << 8) | td[p], x * TILE, y * TILE)

    # Composite onto opaque black so saved PNGs aren't transparent
    out = Image.new("RGBA", canvas.size, (0, 0, 0, 255))
    out.alpha_composite(canvas)
    return out


def android_map(parsed, ts_cache, primary_mc_id=None, primary_variant=None, slot1_mc_id=None, slot1_variant=None, context=None):
    """An Android map. A tile word is a slot (high byte) and a tile of that slot's sheet (low byte).

    ``LoadChipImage(slot, mc_id, variant)`` runs twice when the program loads a map, with the values of the map header
    (``parse_android_map_engine``). A slot may be ``None`` or -1: its cells then use the other. ``ts_cache``: a function
    ``(mc_id, variant) -> picture``, or a dict of pictures by ``mc_id``. ``context`` gets how cells were read, for inspectors.
    """
    w, h = parsed["w"], parsed["h"]

    if callable(ts_cache):
        def get_ts(mc_type, variant):
            return ts_cache(mc_type, variant)
    else:
        def get_ts(mc_type, variant):
            return ts_cache.get(mc_type)

    img_cache = {}  # (mc_id, variant) -> Image or None

    def get_cached(mc_id, variant):
        key = (mc_id, variant)
        if key not in img_cache:
            img_cache[key] = get_ts(mc_id, variant)
        return img_cache[key]

    # Normalise -1 (engine "no tileset for this slot") to None
    s0_id = primary_mc_id if (primary_mc_id is not None and primary_mc_id >= 0) else None
    s0_v  = primary_variant if primary_variant is not None else 0
    s1_id = slot1_mc_id   if (slot1_mc_id   is not None and slot1_mc_id   >= 0) else None
    s1_v  = slot1_variant if slot1_variant is not None else 0

    def resolve_cell(mc_type, cell_high_byte):
        """Pick the (mc_id, variant) for a cell. The parser stored the
        high_byte in the `variant` slot of the cell tuple; that high_byte
        is the slot selector. Dispatch to slot 0 or slot 1 accordingly,
        falling back to slot 0 when slot 1 is unset."""
        # If neither slot is configured, use the parser's raw values
        # (legacy behaviour — renders mc0_0 for everything).
        if s0_id is None and s1_id is None:
            return mc_type, cell_high_byte
        if cell_high_byte == 1 and s1_id is not None:
            return s1_id, s1_v
        # high_byte == 0 (or slot 1 unavailable): use slot 0
        if s0_id is not None:
            return s0_id, s0_v
        # slot 0 is None but slot 1 is set — borrow slot 1
        return s1_id, s1_v

    # Detect tile size (32px for 512×512, 16px for 256×256)
    TS = None
    for layer in parsed["layers"]:
        for cell in layer:
            mc_type, variant, _ = cell
            rmc, rv = resolve_cell(mc_type, variant)
            img = get_cached(rmc, rv)
            if img is not None:
                TS = 32 if img.width >= 512 else 16
                break
        if TS is not None:
            break
    if TS is None:
        TS = 32

    if context is not None:
        context.update(resolve_cell=resolve_cell, tile_size=TS)

    out = Image.new("RGBA", (w * TS, h * TS), (0, 0, 0, 255))

    for layer_idx, layer in enumerate(parsed["layers"]):
        for i, (mc_type, variant, tile_num) in enumerate(layer):
            # The engine skips any cell whose raw tile-word is 0x0000
            # (high_byte == 0 AND low_byte == 0). See DrawMapChips around
            # line 109856 in libjniproxy_c.c — the loop only stores a
            # slot id when `(uVar8 & 0xff) != 0 || uVar8 >> 8 != 0`.
            # This applies on every layer, base + overlays, since real
            # maps never store a legitimate tile-word of zero.
            if tile_num == 0 and variant == 0:
                continue
            rmc, rv = resolve_cell(mc_type, variant)
            ts = get_cached(rmc, rv)
            if ts is None:
                continue
            cx = (i % w) * TS
            cy = (i // w) * TS
            tcols = ts.width // TS
            if tcols == 0:
                continue
            tx = (tile_num % tcols) * TS
            ty = (tile_num // tcols) * TS
            if tx + TS > ts.width or ty + TS > ts.height:
                continue
            out.alpha_composite(ts.crop((tx, ty, tx + TS, ty + TS)), (cx, cy))
    return out


def android_sheets(files):
    """``(mc_id, variant) -> picture or None`` over the ``mc*.png`` of an archive; variant 0 stands in for a missing one."""
    by_name, kept = {Path(str(k)).name: k for k in files or ()}, {}

    def get(mc_id, variant=0):
        key = (mc_id, variant)
        if key not in kept:
            kept[key] = None
            for v in (variant, 0):
                name = by_name.get(f"mc{mc_id}_{v}.png")
                if name is not None:
                    try:
                        kept[key] = Image.open(io.BytesIO(files[name])).convert("RGBA")
                        break
                    except OSError:
                        continue
        return kept[key]
    return get
