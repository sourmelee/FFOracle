"""Exports Final Fantasy V, Android to a folder: raw files, tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from ...services.assets import decode_image_bytes
from ..ffsentinel.tools import msd
from . import maps
from .data import Ff5Android, Ff5BscService, Ff5EventService, tracks


@dataclass(frozen=True)
class Part:
    label: str
    default: bool
    files: Callable                        # game -> iterable of (relative path, writer(path))


def write_text(path, records) -> None:
    """All languages of a message table as one CSV; a record with two strings gives two columns each."""
    per = max((len(strings) for record in records for strings in record), default=1)
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["number"] + [lang + (f" {k + 1}" if per > 1 else "") for lang in msd.LANGS for k in range(per)])
        for i, record in enumerate(records):
            writer.writerow([i] + [s for strings in record for s in (*strings, *[""] * (per - len(strings)))])


def _raw(game):
    for name, data in game.files.items():
        yield f"raw/{name}", lambda p, d=data: p.write_bytes(d)


def _tables(game):
    for key in game.tables.specs:
        for fmt in ("json", "csv"):
            yield f"tables/{key}.{fmt}", lambda p, k=key, f=fmt: p.write_text(
                game.tables.export(k, f), encoding="utf-8", newline="")


def _text(game):
    yield "text/story.csv", lambda p: write_text(p, game.story)
    yield "text/story_tv.csv", lambda p: write_text(p, msd.load(game.files["msg_tv0.dat"])[0]["data"])
    for section in game.system:
        rows = section["data"]
        if rows and isinstance(rows[0][0], list):          # 13 and 18 hold number pairs, not text
            yield f"text/system_{section['section']:02d}.csv", lambda p, r=rows: write_text(p, r)


def _scripts(game):
    service = Ff5EventService(game)

    def write_map(path, bank, number):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f"# {service.map_label(bank, 0, number)}\n")
            for ev in service.events(bank, number)["events"]:
                fh.write(f"\nevent {ev['event_id']}: {ev['summary']}\n")
                for p in service.packets(ev["scripts"]):
                    fh.write(f"  {p.index:4}  {p.op:02x}  {p.text}\n")

    for bank, _pack, number in service.maps():
        yield f"events/world{bank + 1}/map{number}.txt", lambda p, b=bank, n=number: write_map(p, b, n)

    battle = Ff5BscService(game)

    def write_bank(path, bank):
        with open(path, "w", encoding="utf-8") as fh:
            for slot, label, empty in battle.scripts(bank):
                if not empty:
                    fh.write(f"\n== {slot} {label}\n")
                    for line in battle.listing(bank, slot)[1]:
                        fh.write(f"{line.label:>8}  {line.text}\n")

    for bank, name in enumerate(("monsters", "actions")):
        yield f"battle_scripts/{name}.txt", lambda p, b=bank: write_bank(p, b)


def _pictures(game):
    for name, data in game.files.items():
        if data[:3] in (b"ICP", b"INP") or data[:4] == b"\x89PNG":
            yield f"pictures/{name.rsplit('.', 1)[0]}.png", lambda p, d=data: decode_image_bytes(d).save(p)


def _maps(game):
    for bank, number in game.map_refs:
        yield (f"maps/world{bank + 1}/map{number}.png",
               lambda p, b=bank, n=number: maps.render(game, game.map(b, n))[0].save(p))


def _music(game):
    for t in tracks(game):
        title = "".join(c for c in t["title"] if c.isalnum() or c in " -_'").strip()
        name = t["file"].rsplit(".", 1)[0] + (f" {title}" if title else "")
        yield f"music/{name}.ogg", lambda p, d=t["data"]: p.write_bytes(d)


PARTS = {"tables": Part("Data tables (JSON and CSV)", True, _tables),
         "text": Part("Text in 12 languages (CSV)", True, _text),
         "scripts": Part("Event and battle scripts (text)", True, _scripts),
         "pictures": Part("Pictures (PNG)", True, _pictures),
         "maps": Part("Maps (PNG; world maps at half size)", False, _maps),
         "music": Part("Music and sounds (Ogg)", False, _music),
         "raw": Part("Raw files of the archive", False, _raw)}


def export(game: Ff5Android, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    total = 0
    for key in parts:
        done = 0
        for name, write in PARTS[key].files(game):
            if stopped():
                return total
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            write(path)
            done += 1
            total += 1
        log(f"{PARTS[key].label}: {done} files")
    return total
