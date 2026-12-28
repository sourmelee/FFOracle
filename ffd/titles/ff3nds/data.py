"""Final Fantasy III for Nintendo DS (USA), read from its cartridge.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff3-nds.md``, ``ff3-nds-rules.md`` and ``ff3-nds-maps.md``. So far
the tables, the texts, the rules of battle, the event scripts and the maps' ground, figures and parameters are read; models, pictures and sound
are not, and the edition has no pages for them. No Tk.
"""
from __future__ import annotations

from functools import cached_property
from typing import Dict, List, Optional

from ..ffsentinel import tool
from .maps import WHO, WORLDS, Plans

KEY = "ff3-nds"
LABELS = {KEY: "Nintendo DS"}
CODE = b"AFFE"                              # the cartridge's own code at 0Ch of its header: the American release
#: the files of messages that stay loaded, with what they hold
PERMANENT = {"eureka_battle.msd": "battle", "eureka_item.msd": "things, magic and their descriptions", "eureka_menu.msd": "menus",
             "eureka_mognet.msd": "Mognet", "eureka_permanent.msd": "names and words used everywhere", "eureka_prologue.msd": "the prologue",
             "eureka_special.msd": "special"}
JAPANESE = "Still in Japanese"


class Line(list):
    """The strings of one message, with the number the game knows it by."""

    def __init__(self, number, text):
        super().__init__([[text]])
        self.number = number


class Ff3NdsGame:
    key = KEY

    def __init__(self, path, version: str = "USA"):
        self.path, self.version = str(path), f"Nintendo DS, {version}"
        self.reader = tool("ff3_nds").Game(self.path)

    @property
    def fingerprint(self) -> str:
        return f"ff3nds-1:{self.reader.rom.code}"

    @cached_property
    def tables(self):
        from .tables import Ff3NdsTables
        return Ff3NdsTables(self)

    @cached_property
    def rules(self):
        from .battle import Rules
        return Rules(self)

    def picture_of(self, _table, _row):
        return None                         # pictures are not read yet

    # -------------------------------------------------------------- maps
    world_scale = "a third of a map's"
    worlds = 4
    map_layers = Plans.layers

    @cached_property
    def plans(self) -> Plans:
        return Plans(self)

    @cached_property
    def map_numbers(self) -> tuple:
        return tuple(self.plans.names)

    @cached_property
    def world_numbers(self) -> tuple:
        return tuple(n for n, name in self.plans.names.items() if name in WORLDS)

    def place(self, number: int) -> str:
        return self.plans.place(number)

    map_label = place

    def objects(self, number: int) -> dict:
        return self.plans.objects(number)

    def map_image(self, number: int, layers=()):
        return self.plans.image(number, layers)

    def thing_name(self, number: int) -> str:
        found = self.tables.thing(number)
        return found[1] if found and found[1] else f"thing {number}"

    def line(self, kind: str, item: dict) -> str:
        """An object of a map in words."""
        if kind == "exits":
            shop = item["to"].partition("#")[2]
            to = "to the place one came from" if item["to"].startswith("back_") else f"to {self.map_label(item['map'])}{f', shop {int(shop)}' if shop.isdigit() else ''}" if "map" in item else f"to {item['to']}, which is not a map" if item["to"] else "to nowhere"
            world = item.get("map") in self.world_numbers
            more = [f"{item['square']}, " if item["square"] else "", f"exit {item['exit']} ", to, f" ({item['to']})" if world else "", f", at its exit {item['at']}" if item["to"] else ""]
            if WHO.get(item["who"], str(item["who"])):
                more.append(f"; {WHO.get(item['who'], item['who'])}")
            if item["lock"] >= 800:
                more.append(f"; locked, flag {item['lock']}")
            if item.get("scripts"):
                more.append("; not on the ground, shown where one comes in")
            return "".join(more)
        if kind == "triggers":
            return f"script {item['who']}" + (" asks whether somebody is inside {:g} {:g} to {:g} {:g}".format(*(round(v, 1) for v in item["area"])) if "area" in item else ", nobody's")
        if kind == "people":
            return f"script {item['who']}, model {item['model']}" + (", placed by scripts" if item.get("nowhere") else "")
        what = f"{item['gil']} gil" if "gil" in item else self.thing_name(item["number"])
        guard = f"; guarded: {self.plans.reader.battle(item['battle'], True)}" if item["battle"] else ""
        return f"{what} (script {item['who']}, box {item['flag']}){guard}"

    @staticmethod
    def starts(item: dict, summary: str) -> bool:
        """Whether the event with this title belongs to an object of a map, for the jump to Script Tools."""
        return summary.startswith(f"script {item['who']} ")

    def notes(self, number: int) -> List[str]:
        plans, name = self.plans, self.plans.names[number]
        script = plans.reader.script(name)
        out = [f"file {name}: {len(script.entries)} scripts, {len(plans.reader.figures(name))} figures"]
        if name in WORLDS:
            return out + self._world_notes(name)
        p = plans.reader.parameters(name) if name[0] in "dt" else None
        if p is None:
            return out + ["", "It has no parameters: no exits, battles or song of its own."]
        out.append(f"song {p['song']}" + (f", song {p['song_then']} once flag {p['song_flag']} is set" if p["song_flag"] >= 0 else ""))
        ground = plans.reader.ground(name)
        said = [ground.says(k) for k in ground.kinds] if ground else []
        met = self._met(p, {x["battles"] for x in said})
        if met:
            out += ["", f"Battles met by chance; the party's level is weighed against {p['level']}, and a draw is made after "
                    f"{', '.join(f'{x:g}' for x in p['steps'])} steps below it, about it and above it:", *met]
        rare = plans.reader.rare(name)
        if rare:
            out += ["", f"A rare battle comes first with {rare[1]} in 100: {plans.reader.battle(rare[0], False)}"]
        zones = {x["zone"] for x in said} - {None}
        hurts = [z for z in sorted(zones) if p["floors"][z - 1] & 0x10]
        if hurts:
            out.append(f"The floor hurts in zone{'s' if len(hurts) > 1 else ''} {', '.join(map(str, hurts))}.")
        if zones:
            out.append("Ground of battle: " + ", ".join(f"{p['grounds'][z - 1]}{f' (zone {z})' if len(zones) > 1 else ''}" for z in sorted(zones)))
        return out + ["", "A plan from above, painted from the walking ground: the higher a floor, the lighter; dark is what cannot be reached from the exits "
                      "(floors above each other count as one). Edges: grey stops people, violet the camera; blue is an exit. Triggers are the places scripts ask about."]

    def _met(self, p, used) -> List[str]:
        """The battles of the zones that the ground has; zones with the same battles in one line."""
        battle, same = self.plans.reader.battle, {}
        for i, zone in enumerate(p["battles"], 1):
            if i in used and any(zone):
                same.setdefault("; ".join(dict.fromkeys(f"{battle(b, False)}" for b in zone if b)), []).append(str(i))
        return [f"  zone{'s' if len(zones) > 1 else ''} {', '.join(zones)}: {text}" for text, zones in same.items()]

    def _world_notes(self, name) -> List[str]:
        out, seen = [], {}
        for square, _x, _z, ground in self.plans.squares(self.plans.numbers[name]):
            p = self.plans.reader.parameters(square)
            met = self._met(p, {ground.says(k)["battles"] for k in ground.kinds})
            if met:
                seen.setdefault("\n".join(met), []).append(square[4:])
        out += ["", "Exits carry the square they are on: column and row, hexadecimal. Edges: blue stops people on foot, orange and yellow all on the ground and at sea, red "
                "airships too; where green lies the Invincible hops over the mountains. The dark sea has no files of its own.", "", "Battles met by chance, by square and zone:"]
        for text, squares in seen.items():
            out += [f"Square{'s' if len(squares) > 1 else ''} {', '.join(squares)}", text]
        return out

    # ------------------------------------------------------------- texts
    def messages(self, file: str) -> List[Line]:
        """The numbered messages of one file, in the file's order."""
        read = tool("ff3_nds").messages
        return [Line(number, text) for number, _a, _b, text in read(self.reader.rom.file(file)) if number is not None]

    def japanese(self) -> List[Line]:
        """Every message that the American cartridge still holds in Japanese, each with its file before the text."""
        module = tool("ff3_nds")
        return [Line(number, f"[{file}] {text}") for file in self.reader.message_files()
                for number, _a, _b, text in module.messages(self.reader.rom.file(file)) if number is not None and module.japanese(text)]

    def texts(self) -> Dict[str, object]:
        """Label -> function that gives the messages (``Line``), the files that stay loaded first, then those of the maps."""
        files = self.reader.message_files()
        out = {f"{name}: {what}": (lambda name=name: self.messages(name)) for name, what in PERMANENT.items() if name in files}
        out[JAPANESE] = self.japanese
        out.update({name: (lambda name=name: self.messages(name)) for name in files if name not in PERMANENT})
        return out


def game_of(data, key: str) -> Optional[Ff3NdsGame]:
    """The loaded game of the edition, shared by every view, or ``None``."""
    files = data.titles.get(key)
    if files is None:
        return None
    if getattr(files, "game", None) is None:
        files.game = Ff3NdsGame(files.path, files.version or "USA")
    return files.game
