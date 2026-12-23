"""The picture of a record for the head of the Data Browser: monster, job, weapon, background, tileset."""
from __future__ import annotations

import re
from typing import Optional

from PIL import Image


def _first(files, *names) -> Optional[Image.Image]:
    from ..services.assets import decode_image_bytes
    for name in names:
        for ending in (".dat", ".png"):
            raw = files.get(name + ending)
            if raw is not None:
                return decode_image_bytes(raw)
    return None


def dimensions(files, table, row) -> Optional[Image.Image]:
    """Final Fantasy Dimensions, Android: ``mon``, ``fldchr``, ``efcimg0``, ``btlbg`` and ``mc`` by the numbers in the record."""
    f = row.fields
    if table == "monsters":
        return _first(files, f"mon{f['model_id']}_{f['model_variant']}")
    if table == "jobs":
        sheet = _first(files, *(f"fldchr{int(f['model'])}_{who}{end}" for end in ("_1", "") for who in range(8)))
        return sheet.crop((0, 0, sheet.height, sheet.height)) if sheet is not None and sheet.width > sheet.height else sheet
    if table == "items" and 0 < f["item_type"] < 16:
        return _first(files, f"efcimg0_{f['weapon_sheet']}_{f['weapon_palette']}")
    if table == "backgrounds":
        return _first(files, *_stems("btlbg", f.get("picture", "")))
    if table == "tilesets":
        return _first(files, f"mc{row.id}_0")
    return None


def ff5_android(files, table, row) -> Optional[Image.Image]:
    """Final Fantasy V, Android; sprites from 0x200 on are people of the maps."""
    f = row.fields
    if table == "monsters" and f["sprite"]:
        return _first(files, f"mon{f['sprite']}_{f['sprite_variant']}") if f["sprite"] < 0x200 else None
    if table == "jobs" and row.id:
        return _first(files, f"svchr{f['figure'] or 10}_0_1")
    if table == "items" and f["attack_effect"]:
        return _first(files, f"efcimg0_{f['attack_effect']}_{f['attack_variant']}")
    return None


#: cartridge and disc games: table -> (gallery page, key of the picture of a record)
OF_RECORDS = {
    "monsters": ("monsters", lambda i: f"monster{i:03d}"),
    "rage": ("monsters", lambda i: f"monster{i:03d}"),
    "espers": ("monsters", lambda i: f"monster{384 + i:03d}"),
    "jobs": ("characters", lambda i: f"party0_{i:02d}"),
    "characters": ("characters", lambda i: f"sprite{i:03d}"),
}


def of_game(game, table, row) -> Optional[Image.Image]:
    """A game read from a cartridge or disc; of a figure, the first pose. A game whose pictures have other keys has a ``picture_of``."""
    if hasattr(game, "picture_of"):
        page, wanted = game.picture_of(table, row) or (None, None)
    else:
        page, key = OF_RECORDS.get(table, (None, None))
        wanted = key and key(row.id)
    if page is None:
        return None
    shown = next((p for p in game.pictures(page) if p.key == wanted), None)
    if shown is None:
        return None
    image = shown.make()
    if hasattr(game, "picture_of"):
        return image.crop((0, 0, *shown.cell)) if shown.cell else image
    if page != "characters":
        return image
    pose = image.height // 4 if image.width // 16 == 16 and image.height % 24 else 24
    return image.crop((0, 0, pose * 2 // 3, pose))


def _stems(prefix, text):
    return re.findall(prefix + r"\d+_\d+", str(text))


def legends(assets, table, row) -> Optional[Image.Image]:
    """Final Fantasy Legends, a chapter: ``ene.dat``, ``chpk.dat`` and the first group of ``bip.dat``."""
    from ..mobile.images import bip_groups, entry_image
    f = row.fields
    if table == "monsters" and assets.get("ene.dat"):
        return entry_image(assets.get("ene.dat"), f["model_id"], f["model_variant"])
    if table == "jobs" and assets.get("chpk.dat"):
        sheet = entry_image(assets.get("chpk.dat"), int(f["model"]), 0)
        return sheet.crop((0, 0, 16, 24)) if sheet is not None else None
    if table == "items" and 0 < f["item_type"] < 16 and assets.get("bip.dat"):
        return entry_image(bip_groups(assets.get("bip.dat"))[0], f["weapon_sheet"], f["weapon_palette"])
    return None
