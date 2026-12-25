"""The user's own files for the bridge: dumps, the Android archive, the recovered Finale, approved pictures."""
from __future__ import annotations

import hashlib
import json
import struct
import zipfile
from pathlib import Path
from typing import Callable, Dict, Mapping, Optional, Tuple

from PIL import Image

from . import packs
from .chapter import DUMPED, Sources

DATA = Path(__file__).resolve().parents[2] / "data"


DUMP_SIZE = 800_064                         # a phone's scratchpad in its container; rebuilt chapters are larger


def find_dumps(where) -> Dict[object, Path]:
    """{scenario: path} of the chapter dumps in a folder (or among files), whatever they are called: the header names the chapter.
    ``"online"``: the Prologue of an older version, whose directory is another."""
    where = Path(where) if isinstance(where, (str, Path)) else where
    paths = sorted(where.glob("*.sp")) if isinstance(where, Path) and where.is_dir() else [where] if isinstance(where, Path) else [Path(p) for p in where]
    out: Dict[object, Path] = {}
    known = {f"{name}.sp".lower(): scenario for scenario, name in {**DUMPED, "online": "ChapterOnline"}.items()}
    for path in sorted(paths, key=lambda p: p.name.lower() not in known):                          # the usual names first
        if not path.is_file() or path.stat().st_size != DUMP_SIZE:
            continue
        raw = path.read_bytes()
        scenario = raw[packs.DUMP + 8]
        if scenario != raw[packs.DUMP + 9] or scenario not in DUMPED:
            continue
        try:
            packs.read_scratchpad(raw)
        except (ValueError, KeyError, IndexError, struct.error, zipfile.BadZipFile, UnicodeDecodeError):
            scenario = "online" if scenario == 0 else None
        if scenario is not None:
            out.setdefault(scenario, path)
    return out


def load_dumps(folder) -> Dict[int, Tuple[bytes, Mapping[str, bytes]]]:
    """{scenario: (bytes before the directory, files)} of the dumps in ``folder`` that hold a chapter of the phone's last versions."""
    found = find_dumps(folder)
    out = {g: packs.read_scratchpad(found[g].read_bytes()) for g in DUMPED if g in found}
    if not out:
        raise FileNotFoundError(f"no chapter dump ({', '.join(DUMPED.values())}) in {folder}")
    return out


def recipes(dumps, android: Mapping[str, bytes], jar=None, sp_dir=None, catalog: str = "approved_ports.json") -> Callable[[str, int, int], Optional[Image.Image]]:
    """Pictures of the port recipes in ``data``, made from the dumps when asked for, in Android's size: the approved ones, or with
    ``palette_shape_candidates.json`` the drafts (the phone's shapes in colours found by comparison) that nobody has approved yet."""
    from ..maps.mc_overrides import load_custom_palettes
    from ..ports.android import AndroidBase
    from ..ports.convert import convert_item
    from ..ports.model import load_portset, target_stem
    from ..ports.sources import MobileSources, jar_files
    drafts = catalog != "approved_ports.json"
    items = {}
    for item in load_portset(DATA / catalog).items:
        if (item.enabled or drafts) and item.kind in ("character", "monster", "tileset"):
            item.enabled = True
            spec = item.options.get("spec")
            if spec and "/" in spec:
                item.options["spec"] = str(DATA / spec)
            items[target_stem(item)] = item
    labels = {}
    for g in dumps:                                                                            # the catalog names chapters in both ways
        labels[DUMPED[g]] = labels[DUMPED[g].replace("Chapter", "Chapter ", 1)] = dumps[g][1]
    online = find_dumps(sp_dir).get("online") if sp_dir else None
    if online is not None:                                                                     # the Prologue of another version; 101 recipes start from it
        from ..containers.sp import parse_sp
        labels["ChapterOnline"] = labels["Chapter Online"] = parse_sp(str(online))
    base = AndroidBase(raw=android)
    try:
        ui = jar_files(jar)
    except (OSError, ValueError):
        ui = None
    sources = MobileSources(labels, android, ui)
    palettes = DATA / "custom_palettes.json"
    context = {"tileset_builds": load_custom_palettes(palettes) if palettes.exists() else None}
    made: Dict[str, Optional[Image.Image]] = {}

    def get(family: str, number: int, palette: int) -> Optional[Image.Image]:
        stem = f"{family}{number}_{palette}"
        if stem not in made:
            made[stem] = None
            if stem in items:
                try:
                    c = convert_item(items[stem], sources, base, context, stem=stem)
                    made[stem] = c.image.convert("RGBA").crop((0, 0, *c.logical)) if family == "mon" else c.image.convert("RGBA")
                except Exception as e:                                                        # a recipe that needs a file that is not there
                    get.failed[stem] = str(e)
        return made[stem]
    get.failed = {}
    return get


def accepted_references(remaster, pictures) -> Dict[Tuple[str, int, int], Image.Image]:
    """Phone-size sheets that the reviewer accepted in the Character review (``local/recreation/remaster``): the last decision on the
    exact file (SHA-256) counts. ``pictures``: the folder that was reviewed."""
    remaster, pictures = Path(remaster), Path(pictures)
    rows = {r["path"]: r for r in json.loads((remaster / "characters.json").read_text(encoding="utf-8"))["rows"]}
    out = {}
    for path in sorted((remaster / "reviews").glob("*.json"), key=lambda p: p.stat().st_mtime):
        review = json.loads(path.read_text(encoding="utf-8"))
        target = review["target"]
        if not target.startswith("fldchr"):
            continue
        number, palette = map(int, target[6:].split("_"))
        if review["decision"] != "accept-reference":
            continue
        row, file = rows.get(review["path"]), pictures / review["path"]
        if row and file.is_file() and hashlib.sha256(file.read_bytes()).hexdigest() == row["sha256"]:
            out["fldchr", number, palette] = Image.open(file).convert("RGBA")
    return out


def titles() -> Dict[int, Image.Image]:
    """Strips with the names of the five chapters whose title picture no dump has (``data/bridge_titles.json``: rows of dots, set in
    PixelMplus12). They stand in for the lost drawings."""
    out = {}
    path = DATA / "bridge_titles.json"
    if not path.is_file():
        return out
    for number, row in json.loads(path.read_text(encoding="utf-8"))["strips"].items():
        dots, dark = row["rows"], row["dark"]
        w, h = len(dots[0]), len(dots)
        im = Image.new("RGBA", (w + 4, h + 4), (0, 0, 0, 0))
        px = im.load()
        rim, ink = ((96, 24, 84, 255), (255, 214, 245, 255)) if dark else ((255, 190, 238, 255), (40, 16, 48, 255))
        on = [(x + 2, y + 2) for y in range(h) for x in range(w) if dots[y][x] == "#"]
        for x, y in on:
            for i in range(-2, 3):
                for j in range(-2, 3):
                    if abs(i) + abs(j) < 4:
                        px[x + i, y + j] = rim
        for x, y in on:
            px[x, y] = ink
        out[int(number)] = im
    return out


def load(sp_dir, obb, jar=None, with_recipes: bool = True, remaster=None, remaster_pictures=None, songs=None, recovered: bool = True, missing: str = "stand-in", drafts: bool = True) -> Sources:
    from ..containers.obb import load_obb_as_dict
    dumps, android = load_dumps(sp_dir), load_obb_as_dict(str(obb), mode="raw")
    found = {}
    if recovered and 15 in dumps:
        try:
            from ..mobile.recovered import recover
            files = recover(str(find_dumps(sp_dir)[15]), android, {str(g): f for g, (_b, f) in dumps.items()})
            if files:
                found[11] = files
        except (ImportError, OSError, ValueError, struct.error):
            pass
    made = Sources(dumps, android, recipes(dumps, android, jar, sp_dir) if with_recipes else None, found, songs, titles(),
                   accepted_references(remaster, remaster_pictures) if remaster else None, missing)
    if with_recipes and drafts:
        made.draft = recipes(dumps, android, jar, sp_dir, "palette_shape_candidates.json")
    return made
