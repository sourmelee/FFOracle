"""Exports a console edition of Final Fantasy V to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

from ..parts import Part, write_parts
from .data import WORLDS, RomGame
from .pictures import KINDS, pictures
from .scripts import RomAiService, RomEventService

NAMES = ("places", "items", "monsters", "spells", "jobs", "commands", "passives", "actions")


def names(game: RomGame, kind: str) -> list:
    """Every name of a kind; empty when the edition keeps none."""
    try:
        return game.rom.names(kind)
    except KeyError:
        return []


def _tables(game):
    for key in game.tables.specs:
        for fmt in ("json", "csv"):
            yield f"tables/{key}.{fmt}", lambda p, k=key, f=fmt: p.write_text(game.tables.export(k, f), encoding="utf-8", newline="")


def _csv(path, lines):
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["number", "text"])
        writer.writerows(enumerate(lines))


def _text(game):
    yield "text/dialogue.csv", lambda p: _csv(p, map(game.dialogue, range(game.dialogues)))
    for kind in NAMES:
        if names(game, kind):
            yield f"text/{kind}.csv", lambda p, k=kind: _csv(p, names(game, k))


def _scripts(game):
    service, ai = RomEventService(game), RomAiService(game)

    def write_events(path, group, number):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f"# {service.map_label(group, 0, number)}\n")
            for ev in service.events(group, number)["events"]:
                fh.write(f"\nevent {ev['event_id']}: {ev['summary']}\n")
                for p in service.packets(ev["scripts"]):
                    fh.write(f"  {p.index:4}  {f'{p.op:02x}' if p.op >= 0 else '  '}  {p.text}\n")

    for group, _pack, number in service.maps():
        folder, name = ("maps", f"map{number:03d}") if group == 0 else ("all", f"events{number * 50:04d}")
        yield f"events/{folder}/{name}.txt", lambda p, g=group, n=number: write_events(p, g, n)

    def write_ai(path):
        with open(path, "w", encoding="utf-8") as fh:
            for slot, label, empty in ai.scripts(0):
                if not empty:
                    fh.write(f"\n== {slot} {label}\n")
                    for line in ai.listing(0, slot)[1]:
                        fh.write(f"{line.label:>8}  {line.text}\n")

    yield "monster_scripts.txt", write_ai


def _objects(game):
    def write(path):
        clean = lambda item: {k: v.hex() if isinstance(v, bytes) else v for k, v in item.items()}
        path.write_text(json.dumps([{"map": n, "place": game.place(n), **{k: list(map(clean, v)) for k, v in game.objects(n).items()}}
                                    for n in game.map_numbers], ensure_ascii=False, indent=1), encoding="utf-8")
    yield "maps/objects.json", write


def _pictures(game):
    for kind in KINDS:
        for p in pictures(game, kind):
            yield f"pictures/{kind}/{p.key}.png", lambda path, make=p.make: make().save(path)


def _maps(game):
    yield from _objects(game)
    for number in game.map_numbers:
        name = f"world{number}" if number < WORLDS else f"map{number:03d}"
        yield f"maps/{name}.png", lambda p, n=number: game.map_image(n)[0].save(p)


def _music(game):
    for song in game.songs:
        yield f"music/{song['name']}.mid", lambda p, make=song["make"]: p.write_bytes(make())


def _samples(game):
    for sample in game.samples:
        yield f"samples/{sample['name']}.wav", lambda p, make=sample["make"]: p.write_bytes(make())


PARTS = {"tables": Part("Data tables (JSON and CSV)", True, _tables),
         "text": Part("Text and names (CSV)", True, _text),
         "scripts": Part("Event and monster scripts (text)", True, _scripts),
         "pictures": Part("Pictures (PNG)", True, _pictures),
         "maps": Part("Maps (PNG; world maps at half size) and their objects (JSON)", False, _maps),
         "music": Part("Music (MIDI)", True, _music),
         "samples": Part("Instrument and sound samples (WAV)", False, _samples)}


def export(game: RomGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
