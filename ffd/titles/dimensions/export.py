"""Named export of Final Fantasy Dimensions (Android) and Legends (i-mode): everything that is loaded, with the names of
the pages in the file names. Android goes to ``android/``, a chapter to a folder of its own."""
from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Iterable

from ...services.names import LANGUAGES, imode_names
from ..parts import Part, write_parts
from .tables import dimensions_tables, legends_tables

KINDS = ("characters", "monsters", "tilesets", "backgrounds", "effects")


def safe(name, limit=60) -> str:
    """A name as part of a file name."""
    return re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", name)).strip(" .")[:limit].strip()


def _named(stem, name) -> str:
    return f"{stem} {safe(name)}".strip()


def _chapters(data):
    """(folder, files) of the loaded chapters."""
    for slot, files in (getattr(data, "sp_slots", None) or {}).items():
        if files and files.get("boot_data.dat"):
            yield f"i-mode/{safe(slot)}", files


def _contexts(data):
    """(folder, tables) of the archive and the chapters."""
    from ...services.mobile import MobileAssets
    android = dimensions_tables(data)
    if android.available():
        yield "android", android
    for folder, files in _chapters(data):
        yield folder, legends_tables(MobileAssets(files=files), android)


def _tables(data):
    for folder, tables in _contexts(data):
        for key in tables.specs:
            try:
                if not tables.rows(key):
                    continue
            except FileNotFoundError:
                continue
            for fmt in ("json", "csv"):
                yield f"{folder}/tables/{key}.{fmt}", lambda p, t=tables, k=key, f=fmt: p.write_text(t.export(k, f), encoding="utf-8", newline="")


def _write_text(path, records):
    used = [k for k in range(len(LANGUAGES)) if any(any(r[k]) for r in records if k < len(r))]
    per = max((len(r[k]) for r in records for k in used), default=1)
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["number"] + [LANGUAGES[k] + (f" {i + 1}" if per > 1 else "") for k in used for i in range(per)])
        for number, record in enumerate(records):
            if any(any(x) for x in record):
                writer.writerow([number] + [s for k in used for s in (*record[k], *[""] * (per - len(record[k])))])


def _text(data):
    from .texts import android_sources, imode_sources
    for folder, found in (("android", android_sources(data)), ("i-mode", imode_sources(data))):
        for label, make in found.items():
            yield f"{folder}/text/{safe(label)}.csv", lambda p, m=make: _write_text(p, m())


def _write_events(path, service, group, number):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(f"# {service.group_label(group)}: map {service.map_label(group, 0, number)}\n")
        for ev in service.events(group, number).get("events") or []:
            fh.write(f"\nevent {ev['event_id']}: {ev['summary']}\n")
            for p in service.packets(ev["scripts"]):
                fh.write(f"  {p.index:4}  {f'{p.op:02x}' if p.op >= 0 else '  '}  {p.text}\n")


def _write_battle(path, service, bank):
    with open(path, "w", encoding="utf-8") as fh:
        for slot, label, empty in service.scripts(bank):
            if not empty:
                fh.write(f"\n== {slot} {label}\n")
                for line in service.listing(bank, slot)[1]:
                    fh.write(f"{line.label:>8}  {line.text}\n")


def _scripts(data):
    from ...services.mobile import MobileBscService
    from ...services.scripts import BscService
    from .scripts import DimensionsEvents, LegendsEvents
    names = None
    for folder, tables in _contexts(data):
        if folder == "android":
            names = tables.names
            events, battle = DimensionsEvents(tables.assets, tables), lambda t=tables: BscService(t.assets, t.records)
        else:
            events, battle = LegendsEvents(tables.assets, tables, names), lambda t=tables: MobileBscService(t.assets, t)
        for group, _pack, number in events.maps():
            title = re.sub(r"^\d+\s*", "", events.map_label(group, 0, number))
            below = f"{safe(events.group_label(group))}/" if folder == "android" else ""
            yield (f"{folder}/events/{below}{_named(f'map{number:05d}', title)}.txt",
                   lambda p, s=events, g=group, n=number: _write_events(p, s, g, n))
        try:
            service = battle()
        except FileNotFoundError:
            continue
        for bank, name in enumerate(("monsters", "actions")):
            yield f"{folder}/battle scripts/{name}.txt", lambda p, s=service, b=bank: _write_battle(p, s, b)


def _pictures(data):
    from ...services.graphics import GraphicsCatalog
    for platform in ("android", "mobile"):
        for kind in KINDS:
            catalog = GraphicsCatalog(data)
            for key, asset in catalog.build(kind, platform).items():
                meta = asset.metadata
                if platform == "android":
                    folder, stem = "android", Path(meta["file"]).stem
                else:
                    folder = f"i-mode/{safe(asset.source)}"
                    group = f"{meta['pack'].split('#')[-1]}_" if "#" in str(meta.get("pack")) else ""
                    stem = f"{group}{meta['entry']:03d}_{meta['palette']}" if "entry" in meta else meta["file"] + "_repaired" * meta["reconstruction"]
                yield (f"{folder}/pictures/{kind}/{_named(stem, meta.get('identity') or '')}.png",
                       lambda p, c=catalog, k=key: c.image(k).save(p))


def _music(data):
    from ...music.parser import parse_snd
    from ...music.tab import MusicTab, _GAME_SOUND
    android = dimensions_tables(data)
    if android.available():
        for name, raw in data.list_obb_all():
            m = _GAME_SOUND.fullmatch(name.rsplit("/", 1)[-1])
            if m and raw:
                made = MusicTab._game_sound(android.names, int(m[2]), int(m[3]), m[1].lower(), name, raw)
                yield f"android/music/{safe(made['fname'], 90)}", lambda p, b=made["data"]: p.write_bytes(b)
    for folder, files in _chapters(data):
        try:
            tracks = parse_snd(files["snd.dat"]) if files.get("snd.dat") else []
        except (ValueError, IndexError):
            tracks = []
        for made in MusicTab._snd_entries(tracks, folder.split("/")[-1], imode_names(files)):
            yield f"{folder}/music/{safe(made['fname'], 90)}", lambda p, b=made["data"]: p.write_bytes(b)


PARTS = {"tables": Part("Data tables, maps, songs, effects (JSON and CSV)", True, _tables),
         "text": Part("Dialogue and all other texts (CSV)", True, _text),
         "scripts": Part("Event and battle scripts in words (text)", True, _scripts),
         "pictures": Part("Pictures with names (PNG)", True, _pictures),
         "music": Part("Music and sounds with names (Ogg, MLD)", False, _music)}


def export(data, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, data, folder, parts, log, stopped)
