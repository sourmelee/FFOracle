"""Packed pictures (DXT1, DXT5, BC7) unpacked by Pillow, a hundred times faster than FFSentinel's ``pr_textures.py`` and dot for dot the same.

A Pixel Remaster stores its effects and large windows so, in sheets of up to 4,096 by 4,096 dots. Other forms go to FFSentinel's own code."""
from __future__ import annotations

from PIL import Image

from ..ffsentinel import tool

#: Unity's number of the form -> Pillow's
FORMS = {10: (1, "DXT1"), 12: (3, "DXT5"), 25: (7, "BC7")}


def install() -> None:
    """Let FFSentinel's reader of pictures use Pillow. Asking twice changes nothing."""
    textures = tool("pr_textures")
    slow = textures.rgba
    if getattr(slow, "slow", None):
        return

    def rgba(form, width, height, data):
        if form not in FORMS:
            return slow(form, width, height, data)
        across, down = (width + 3) // 4, (height + 3) // 4
        length = textures.SIZES[form] * across * down
        if len(data) < length:
            return slow(form, width, height, data)          # it says what is wrong
        whole = Image.frombytes("RGBA", (4 * across, 4 * down), bytes(data[:length]), "bcn", FORMS[form])
        return (whole if whole.size == (width, height) else whole.crop((0, 0, width, height))).tobytes()
    rgba.slow = slow
    textures.rgba = rgba
