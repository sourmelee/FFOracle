#!/usr/bin/env python3
"""Build a local visual review queue from disabled tileset recipes."""

import argparse
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ffd.maps.tileset_review_queue import ChipAnimations, excerpt_draws, indexed_maps, select_excerpts
from ffd.ports.android import AndroidBase
from ffd.ports.approved import REVIEW_CATALOG, approved_catalog, bind_source
from ffd.ports.convert import convert_item
from ffd.ports.model import load_portset, target_stem
from ffd.ports.sources import MobileSources
from ffd.tilesets.provenance import TileProvenance
from ffd.tilesets.recipe_materials import cell
from ffd.tilesets.reconstruction import fingerprint
from tools.tileset_conversion_audit import capture_android_maps, cell_coverage

TEMPLATE = Path(__file__).with_suffix("")
OUT = ROOT / "local/tileset_review_queue"

# These cell choices come from reviewed layouts and geometry rules. The
# enabled catalog still controls whether each example is shown.
EXAMPLES = (
    {
        "title": "Forest grass colors",
        "note": "The tall-grass joins stay in cells 66 and 83. The three approved native forest palettes keep their own colors.",
        "families": [13, 24, 26, 28, 37, 58, 70, 74, 75],
        "samples": [("mc24_0", "Native palette 0", [66, 83]), ("mc24_1", "Native palette 1", [66, 83]),
                    ("mc24_2", "Native palette 2", [66, 83])],
    },
    {
        "title": "Day and sunset terrain",
        "note": "Compare the same grass edges and the wall beside the roof. The approved sunset treatment keeps the terrain layout.",
        "families": [13, 70],
        "samples": [("mc13_0", "Native terrain", [66, 83, 186]), ("mc13_3", "Fitted sunset", [66, 83, 186])],
    },
    {
        "title": "Shoreline shadow and water frames",
        "note": "Check the three frames in order. The approved shoreline keeps the shadow aligned through the cycle.",
        "families": [14, 25, 27, 36, 39, 50, 71, 72],
        "samples": [("mc25_3", "Shoreline frames", [51, 52, 53]), ("mc36_0", "Native water frames", [3, 4, 5])],
    },
    {
        "title": "Stone and stair landing",
        "note": "The dark Mobile landing sits at the reviewed Android stair position. The cave wall uses a contiguous Mobile rock run.",
        "families": [17, 19, 32, 35, 54],
        "samples": [("mc19_0", "Reviewed landing", [142]), ("mc32_1", "Cave wall run", [192, 208, 224])],
    },
    {
        "title": "World-map settlements",
        "note": "Cells 59 and 60 intentionally retain Android art. The verified Mobile snow settlements sit at cells 220 and 221.",
        "families": [0, 1, 76],
        "samples": [("mc0_2", "Retained Android", [59, 60]), ("mc0_2", "Mobile snow settlements", [220, 221])],
    },
)


def atomic_write(path, write):
    with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as handle:
        temp = Path(handle.name)
    try:
        write(temp)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


class Atlases:
    def __init__(self, base, out):
        self.base = base
        self.folder = out / "atlases"
        self.folder.mkdir(parents=True, exist_ok=True)

    def save(self, image):
        size = "" if image.size == (512, 512) else f"-{image.width}x{image.height}"
        name = f"{fingerprint(image)}{size}.png"
        path = self.folder / name
        if not path.is_file():
            atomic_write(path, lambda temp: image.save(temp, format="PNG", compress_level=2))
        return f"atlases/{name}"

    @lru_cache(maxsize=256)
    def original(self, stem):
        image = self.base.original_image(stem)
        return self.save(image) if image is not None and image.size == (512, 512) else None


def recipe_evidence(item):
    evidence = item.to_json()
    if path := evidence["options"].get("tileset_layout"):
        layout = Path(path)
        evidence["options"]["tileset_layout"] = hashlib.sha256(layout.read_bytes()).hexdigest()
    return evidence


def build_queue(base, sources, context, out):
    catalog = load_portset(REVIEW_CATALOG)
    approved = {target_stem(i): i for i in approved_catalog().items if i.kind == "tileset" and i.enabled}
    targets = [target_stem(i) for i in catalog.items]
    if (len(set(targets)) != len(targets) or approved.keys() & set(targets)
            or any(i.kind != "tileset" or i.enabled or i.target.get("mode") != "replace" for i in catalog.items)):
        raise ValueError("The review catalog must contain only unique disabled, unapproved tileset replacements.")
    records = capture_android_maps(base.proper)
    maps = indexed_maps(records.map_data.values())
    animation = ChipAnimations(base.proper.get("capk.dat"), base.proper.get("field_constant.dat", b""))
    atlases = Atlases(base, out)
    rows = []
    for default, stem in zip(catalog.items, targets, strict=True):
        row = {"id": default.id, "target": stem, "note": default.note, "source": default.source}
        try:
            row.update(build_entry(default, stem, base, sources, context, atlases, maps, animation))
        except (ValueError, KeyError, LookupError, OSError) as exc:
            row["error"] = str(exc)
        rows.append(row)
    # Approved recipes may use authored palette indices also used by FFSeraph.
    # Keep the draft render inputs identical so existing review receipts survive.
    palettes = ROOT / "data/custom_palettes.json"
    approved_context = dict(context)
    if "tileset_builds" not in approved_context and palettes.is_file():
        approved_context["tileset_builds"] = json.loads(palettes.read_text(encoding="utf-8"))
    comparison = approved_comparisons(approved, {i.target["id"] for i in catalog.items},
                                     base, sources, approved_context, atlases)
    return {"schema": 1, "map_count": len(records.map_data), "warnings": len(records.warnings),
            "rows": rows, **comparison}


def example_strip(image, cells):
    crops = [cell(image, index, 32).convert("RGBA") for index in cells]
    if any(not tile.getchannel("A").getbbox() for tile in crops):
        raise ValueError("An example cell has no visible pixels.")
    strip = Image.new("RGBA", (32 * len(crops), 32))
    for index, tile in enumerate(crops):
        strip.paste(tile, (index * 32, 0))
    return strip


def approved_comparisons(approved, families, base, sources, context, atlases):
    @lru_cache(maxsize=None)
    def render(stem):
        item = bind_source(approved[stem], sources, context)
        return convert_item(item, sources, base, context, encode_files=False).image

    variants, examples, unavailable = [], [], set()
    errors = (ValueError, KeyError, LookupError, OSError)
    for stem, item in approved.items():
        if item.target["id"] in families:
            try:
                variants.append({"target": stem, "source": item.source, "image": atlases.save(render(stem))})
            except errors:
                unavailable.add(stem)
    for example in EXAMPLES:
        samples = []
        for stem, label, cells in example["samples"]:
            try:
                strip = example_strip(render(stem), cells)
                samples.append({"target": stem, "label": label, "cells": cells, "image": atlases.save(strip)})
            except errors:
                unavailable.add(stem)
        if samples:
            examples.append({**example, "samples": samples})
    return {"approved_variants": variants, "examples": examples, "unavailable_references": sorted(unavailable)}


def build_entry(default, stem, base, sources, context, atlases, maps, animation):
    original = base.original_image(stem)
    if original is None:
        raise ValueError("The Android reference sheet is unavailable.")
    item = bind_source(default, sources, context)
    item.options["fill_from_android"] = False
    trace = TileProvenance()
    draft = convert_item(item, sources, base, context, encode_files=False, tile_trace=trace).image
    coverage = cell_coverage(original, draft)
    fallback = set(coverage["missing_mobile_cells"])
    retained = {y * 16 + x for (x, y), cell in trace.cells.items()
                if any(step["source"].get("platform") == "android" for step in cell["contributors"])}
    selections, usage = select_excerpts(maps.get(stem, ()), stem, fallback, retained, animation)
    views = [{"map": record.id, "map_sha256": record.raw_sha256, "rect": rect,
              "focus": focus, "draws": excerpt_draws(record, rect, stem, animation, atlases.original)}
             for record, rect, focus in selections]
    evidence = {"original": atlases.original(stem), "draft": atlases.save(draft),
                "fallback": sorted(fallback), "retained": sorted(retained), "contexts": views, "usage": usage}
    identity = {"schema": 1, "recipe": recipe_evidence(default), "evidence": evidence}
    revision = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dict(evidence, revision=revision)


def html(payload):
    def read(name):
        return (TEMPLATE / name).read_text(encoding="utf-8")

    # Keep data in a script element so the gallery can be opened as a local file.
    data = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
    markup = read("page.html").replace("/* STYLES */", read("page.css")).replace("/* SCRIPT */", read("page.js"))
    return markup.replace("{{REVIEW_DATA}}", data)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sp", type=Path, nargs="+", required=True, help="Original Mobile scratchpads")
    parser.add_argument("--proper", type=Path, required=True, help="Decoded Android assets and map records")
    parser.add_argument("--raw", type=Path, help="Optional matching raw Android extraction")
    parser.add_argument("--out", type=Path, default=OUT, help="Local output directory")
    args = parser.parse_args(argv)
    paths = {path.stem: str(path) for path in args.sp}
    if len(paths) != len(args.sp):
        parser.error("Use a single scratchpad for each chapter.")
    args.out.mkdir(parents=True, exist_ok=True)
    payload = build_queue(AndroidBase.from_folders(args.raw, args.proper), MobileSources.from_paths(paths),
                          {"sp_paths": paths}, args.out)
    path = args.out / "index.html"
    atomic_write(path, lambda temp: temp.write_text(html(payload), encoding="utf-8"))
    rows = payload["rows"]
    print(f"{len(rows)} recipes, {sum('draft' in row for row in rows)} previews, "
          f"{sum(bool(row.get('contexts')) for row in rows)} with map excerpts, "
          f"{sum(bool(row.get('usage', {}).get('animated')) for row in rows)} with animated placements")
    print(path)


if __name__ == "__main__":
    main()
