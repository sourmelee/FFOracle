"""Export parts that every cartridge and disc edition offers. Each function takes the loaded game and
yields ``(relative path, writer(path))``."""
from __future__ import annotations

import json

from .parts import Part
from .rom_common import is_world
from .saved_games import as_json


def tables(game):
    for key in game.tables.specs:
        for fmt in ("json", "csv"):
            yield f"tables/{key}.{fmt}", lambda p, k=key, f=fmt: p.write_text(game.tables.export(k, f), encoding="utf-8", newline="")


def events(service, name, number="d"):
    """Event scripts as text; ``name(group, number)`` gives the file name without extension."""
    def write(path, group, n):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f"# {service.map_label(group, 0, n)}\n")
            for ev in service.events(group, n)["events"]:
                fh.write(f"\nevent {ev['event_id']:{number}}: {ev['summary']}\n")
                for p in service.packets(ev["scripts"]):
                    fh.write(f"  {p.index:4}  {f'{p.op:02x}' if p.op >= 0 else '  '}  {p.text}\n")

    for group, _pack, n in service.maps():
        yield f"events/{name(group, n)}.txt", lambda p, g=group, k=n: write(p, g, k)


def monster_scripts(ai):
    def write(path):
        with open(path, "w", encoding="utf-8") as fh:
            for slot, label, empty in ai.scripts(0):
                if not empty:
                    fh.write(f"\n== {slot} {label}\n")
                    for line in ai.listing(0, slot)[1]:
                        fh.write(f"{line.label:>8}  {line.text}\n")
    yield "monster_scripts.txt", write


def maps(game):
    def objects(path):
        clean = lambda item: {k: v.hex() if isinstance(v, bytes) else v for k, v in item.items()}
        path.write_text(json.dumps([{"map": n, "place": game.place(n), **{k: list(map(clean, v)) for k, v in game.objects(n).items()}}
                                    for n in game.map_numbers], ensure_ascii=False, indent=1), encoding="utf-8")
    yield "maps/objects.json", objects
    for number in game.map_numbers:
        name = f"world{number}" if is_world(game, number) else f"map{number:03d}"
        yield f"maps/{name}.png", lambda p, n=number: game.map_image(n)[0].save(p)


def pictures(game):
    for kind in ("characters", "monsters", "tilesets", "backgrounds", "effects"):
        for p in game.pictures(kind):
            yield f"pictures/{kind}/{p.key}.png", lambda path, make=p.make: make().save(path)


def music(game):
    for song in game.songs:
        yield f"music/{song['name']}{song.get('ext', '.mid')}", lambda p, make=song["make"]: p.write_bytes(make())


def samples(game):
    for sample in game.samples:
        yield f"samples/{sample['name']}{sample.get('ext', '.wav')}", lambda p, make=sample["make"]: p.write_bytes(make())


def saves(game):
    if game.saves:
        yield "saves.json", lambda path: path.write_text(as_json(game.saves), encoding="utf-8")


def parts(text, scripts, saved: bool = False) -> dict:
    """The offer of a game; ``text`` and ``scripts`` are its own functions. ``saved``: its files may hold saved games."""
    return {**({"saves": Part("Saved games (JSON)", True, saves)} if saved else {}),
            "tables": Part("Data tables (JSON and CSV)", True, tables),
            "text": Part("Text and names (CSV)", True, text),
            "scripts": Part("Event and monster scripts (text)", True, scripts),
            "pictures": Part("Pictures (PNG)", True, pictures),
            "maps": Part("Maps (PNG; world maps smaller) and their objects (JSON)", False, maps),
            "music": Part("Music (MIDI, or the recordings of the edition)", True, music),
            "samples": Part("Instrument and sound samples (WAV)", False, samples)}
