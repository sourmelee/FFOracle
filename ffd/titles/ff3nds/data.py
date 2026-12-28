"""Final Fantasy III for Nintendo DS (USA), read from its cartridge.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff3-nds.md``, ``ff3-nds-rules.md``, ``ff3-nds-maps.md`` and
``ff3-nds-media.md``, ``ff3-nds-effects.md`` and ``ff3-nds-save.md``. The tables, texts, rules of battle, event scripts, the maps' ground, figures and
parameters, 2D pictures, menus, sound, effects, textures and saves are read; models are not, so figures, monsters and maps have no pictures of their own yet. No Tk.
"""
from __future__ import annotations

from functools import cached_property
from typing import Dict, List, Optional

from ..ffsentinel import tool
from .maps import WHO, WORLDS, Plans

KEY, SAVED = "ff3-nds", "ff3-nds-save"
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

    #: said on the Saves page when no save is loaded
    saves_note = "Load the save of the cartridge or of an emulator (.sav, .dsv) in Project > Sources to read its saved games."

    def __init__(self, path, version: str = "USA", saved=None):
        self.path, self.version, self.saved = str(path), f"Nintendo DS, {version}", saved
        self.reader = tool("ff3_nds").Game(self.path)
        #: the PSP disc beside it, whose gallery has titles for the same songs under the same numbers
        self.disc: Optional[str] = None

    def beside(self, saved, disc) -> "Ff3NdsGame":
        """The same game with other files beside it; what was read of the cartridge stays."""
        for name, value, made in (("saved", saved, "saves"), ("disc", disc, "songs")):
            if getattr(self, name) != value:
                setattr(self, name, value)
                self.__dict__.pop(made, None)
        return self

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

    def picture_of(self, table: str, row):
        """(gallery page, key) for the Data Browser: Luneth's head in the job, the largest film of a spell. Things have no picture in the 2D files, monsters are models."""
        if table in ("player_initialize_paramter", "player_job_status_table"):
            return "characters", f"pc1_{row.id + 1:02d}"
        if table in ("magic", "set_player_normal_magic") and row.id in self.effect_of:
            from .pictures import largest_film
            return largest_film(self, self.effect_of[row.id][0])
        return None

    # -------------------------------------------------------------- maps
    world_scale = "a third of a map's"
    worlds = 4
    map_layers = Plans.layers

    @cached_property
    def map_reader(self):
        return tool("ff3_nds_maps").Maps(self.reader)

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
        percent, haunts = plans.reader.smith()
        if name in haunts:
            out += ["", f"The Legendary Smith is here {percent} times in 100 (flag 981), drawn when one comes in; not twice in a row on the same map."]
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
        found = self.plans.spots(self.plans.numbers[name])
        if found:
            out += ["", "Places the parchment map shows once they are found (flag of bank 1): " + "; ".join(f"{said or 'no name'} {flag}" for flag, said, _x, _z in found) + "."]
        out += ["", "Exits carry the square they are on: column and row, hexadecimal. Edges: blue stops people on foot, orange and yellow all on the ground and at sea, red "
                "airships too; where green lies the Invincible hops over the mountains. The dark sea has no files of its own.", "", "Battles met by chance, by square and zone:"]
        for text, squares in seen.items():
            out += [f"Square{'s' if len(squares) > 1 else ''} {', '.join(squares)}", text]
        return out

    @cached_property
    def saves(self):
        from .saves import saves
        return saves(self)

    # ------------------------------------------------- pictures and sound
    @cached_property
    def effects(self):
        """The files of effects with the makers' names."""
        return tool("ff3_nds_effects").Effects(self.reader)

    @cached_property
    def effect_of(self) -> Dict[int, tuple]:
        """Spell, thing or attack of a monster -> (effect file, part) that it starts."""
        return {r["number"]: (r["effect"], r["effect_part"]) for t in ("monster_effects_info", "set_player_normal_magic") for r in self.reader.table(t) if r["effect"] > 0}

    def effect_name(self, number: int, part: int) -> str:
        """What the makers called a part of an effect, or nothing."""
        names = self.effects.names.get(number, ())
        return names[part] if 0 <= part < len(names) else ""

    def sound_name(self, bank: int, number: int) -> str:
        """What the makers called a short sound, or nothing."""
        if bank not in self._shorts:
            self._shorts[bank] = {row[0]: row[1] for row in self.archive.shorts(bank)[0]} if bank in self.archive.there("sequences") else {}
        return self._shorts[bank].get(number) or ""

    @cached_property
    def _shorts(self) -> Dict[int, dict]:
        return {}

    @cached_property
    def menus(self):
        return tool("ff3_nds_menus").Menus(self.reader)

    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @cached_property
    def archive(self):
        """The cartridge's sound archive."""
        reader = tool("nds_sound")
        return reader.Archive(self.reader.rom.file("sound_data.sdat"))

    @cached_property
    def _songs_at(self) -> Dict[int, list]:
        return self.plans.reader.songs()

    def _heard(self, song: int) -> List[str]:
        """Where a song plays: names of places, then what only scripts start."""
        out = []
        for where in self._songs_at.get(song, ()):
            name = where.strip("()")
            place = " ".join((self.plans.reader.place(name)[0] or "").split()) if name[0] != "f" else WORLDS[f"{name[:3]}_01"]
            text = f"{place or name}{' (a scene)' if where.startswith('(') else ''}"
            if text not in out:
                out.append(text)
        return out

    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, title, where, make}``; ``make()`` returns a MIDI file."""
        reader, archive, out = tool("nds_sound"), self.archive, []
        titles = self._lent_titles()

        def make(i):
            sequence, _bank, volume = archive.sequence(i)
            return reader.midi(sequence, volume, archive.name("sequence", i))
        for i in archive.there("sequence"):
            out.append({"number": i, "name": archive.name("sequence", i), "title": titles.get(i, ""), "where": self._heard(i), "make": lambda i=i: make(i)})
        return out

    def _lent_titles(self) -> Dict[int, str]:
        """The titles of the songs from the PSP disc beside the cartridge, which has none itself."""
        if not self.disc:
            return {}
        media = tool("ff3_psp_media").Media(self.disc)
        try:
            return {n: f"{title} (title from the PSP disc)" for n, title, _files in media.songs()}
        finally:
            media.rom.chd.close()

    @cached_property
    def samples(self) -> List[dict]:
        """Every recording as WAV, by the archive it lies in, then the sounds, which are short sequences, as MIDI."""
        reader, archive, out = tool("nds_sound"), self.archive, []
        for i in archive.there("waves"):
            name = archive.name("waves", i).lower()
            out += [{"name": f"{name}_{k:03d}", "make": lambda i=i, k=k: archive.waves(i).wav(k)} for k in range(len(archive.waves(i).all))]
        for i in archive.there("sequences"):
            shorts, code = archive.shorts(i)
            for k, name, at, _bank, volume in shorts:
                title = name or f"{archive.name('sequences', i)}_{k:02d}"
                out.append({"name": title.lower(), "ext": ".mid", "make": lambda c=code, a=at, v=volume, t=title: reader.midi(reader.Sequence(code=c, start=a), v, t, 1)})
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
    beside = [getattr(data.titles.get(k), "path", None) for k in (SAVED, "ff3-psp")]
    return files.game.beside(*(str(p) if p else None for p in beside))
