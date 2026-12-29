"""The six Pixel Remasters (Final Fantasy to Final Fantasy VI, one engine), read with FFSentinel's readers.

One package serves six editions, each under its own title. ``open_folder`` knows a game's folder; ``data`` holds the game object."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional

ROMAN = ("", "I", "II", "III", "IV", "V", "VI")
NUMBERS = range(1, 7)
TITLES = {n: "Final Fantasy" + (f" {ROMAN[n]}" if n > 1 else "") for n in NUMBERS}
#: the edition of each game, read from its Steam folder, and the field beside it for the Android version
STEAM = {n: f"ff{n}-pr" for n in NUMBERS}
ANDROID = {n: f"ff{n}-pr-android" for n in NUMBERS}
NUMBER_OF = {key: n for keys in (STEAM, ANDROID) for n, key in keys.items()}
#: the field for its saved games
SAVED = {n: f"ff{n}-pr-save" for n in NUMBERS}
#: the folder Steam gives a game, without what follows the title
STEAM_DATA = {("FINAL FANTASY" + (f" {ROMAN[n]}" if n > 1 else "") + "_Data").lower(): n for n in NUMBERS}
PACKAGE = re.compile(rb"android_googleplay\.FFPR([2-6]?)")


def open_folder(path):
    """The folder of a Pixel Remaster as a ``TitleImage``: the Steam folder (or its ``.exe`` or ``GameAssembly.dll``), or an unpacked
    Android package (or its ``AndroidManifest.xml``). ``None`` for anything else. Only names are looked at; the game is read later."""
    from .. import TitleImage
    path = Path(path)
    if path.is_file():
        if path.suffix.lower() not in (".exe", ".dll") and path.name != "AndroidManifest.xml":
            return None
        path = path.parent
    try:
        found = _steam(path) or _android(path)
    except OSError:
        return None
    if found is None:
        return None
    key, platform, bundles = found
    try:
        with os.scandir(bundles) as entries:
            files = {e.name: e.stat().st_size for e in entries if e.name.endswith(".bundle")}
    except OSError:
        return None
    return TitleImage(key, path, files, platform) if len(files) > 1 else None


def open_saved(path):
    """A saved game of a Pixel Remaster, or a folder of them, as a ``TitleImage``; ``None`` for anything else. All six games write the same kind of
    file under the same names: ``sure`` says whether a folder above it names the game."""
    from .. import TitleImage
    from .saves import files, number_of
    path = Path(path)
    if path.is_file() and path.suffix.lower() != ".sav" and not re.fullmatch(r"[A-Za-z0-9+=]{44}", path.name):
        return None
    try:
        found = files(path)
    except OSError:
        return None
    if not found:
        return None
    number = number_of(path)
    title = TitleImage(SAVED[number or 1], path, {p.name: p.stat().st_size for p in found}, "saved game")
    title.sure = number is not None
    return title


def _steam(folder: Path) -> Optional[tuple]:
    with os.scandir(folder) as entries:
        named = [(STEAM_DATA.get(e.name.lower()), Path(e.path) / "StreamingAssets" / "aa") for e in entries]
    return next(((STEAM[number], "Steam", aa / "StandaloneWindows64") for number, aa in named if number and (aa / "catalog.json").is_file()), None)


def _android(folder: Path) -> Optional[tuple]:
    if not ((folder / "assets" / "aa" / "catalog.json").is_file() and (folder / "AndroidManifest.xml").is_file()):
        return None
    with open(folder / "AndroidManifest.xml", "rb") as fh:
        found = PACKAGE.search(fh.read(1 << 22).replace(b"\0", b""))     # the packed form stores two bytes a letter
    return (ANDROID[int(found.group(1) or 1)], "Android", folder / "assets" / "assetpack") if found else None
