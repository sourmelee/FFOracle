"""Final Fantasy IV for Nintendo DS (USA), read from its cartridge.

It runs on the program of Final Fantasy III for Nintendo DS, one version on, so much here is that game's (``ff3nds``). The readers are FFSentinel's; formats and
evidence are in its ``docs/games/ff4-nds.md``, ``ff4-nds-maps.md``, ``ff4-nds-media.md``, ``ff4-nds-rules.md`` and ``ff4-nds-save.md``. The tables, texts, event
scripts, drawn maps, walking grounds, 2D pictures, menus, sound, effects, textures, rules of battle and saves are read; models, spoken lines and films are not. No Tk.
"""
from __future__ import annotations

import re
from functools import cached_property
from typing import Dict, List, Optional

from ..ff3nds.data import JAPANESE, Ff3NdsGame, Line
from ..ffsentinel import tool
from .maps import WORLDS, Plans

KEY, SAVED = "ff4-nds", "ff4-nds-save"
LABELS = {KEY: "Nintendo DS"}
CODE = b"YF4E"                              # the cartridge's own code at 0Ch of its header: the American release
#: the lists of messages that serve the whole game, with what they hold
LISTS = {"ability": "abilities, spells and their descriptions", "battle": "battle", "common": "words used everywhere", "item": "things and their descriptions", "menu": "menus",
         "minigame": "the small games of Whyt", "monster_ref": "the list of monsters", "music": "the music player", "scenario": "an unfinished draft of Mognet", "sightoro": "names of places in the guide",
         "theater": "the Event Theater"}
LANGUAGES = {"F": "French", "S": "Spanish"}
KANA = re.compile("[\u3040-\u30ff\u4e00-\u9fff]")


class Ff4NdsGame(Ff3NdsGame):
    key = KEY

    def __init__(self, path, version: str = "USA", saved=None):
        self.path, self.version, self.saved, self.disc = str(path), f"Nintendo DS, {version}", saved, None
        self.reader = tool("ff4_nds").Game(self.path)

    @property
    def fingerprint(self) -> str:
        return f"ff4nds-1:{self.reader.rom.code}"

    @cached_property
    def tables(self):
        from .tables import Ff4NdsTables
        return Ff4NdsTables(self)

    @cached_property
    def rules(self):
        from .battle import Rules
        return Rules(self)

    @cached_property
    def scenes(self):
        """The scenes that run inside battles."""
        return tool("ff4_nds_scenes").Scenes(self.reader)

    @cached_property
    def parties(self) -> Dict[int, list]:
        """Battle -> the numbers of its monsters."""
        return {number: monsters for number, monsters, _row in self.reader.parties()}

    def picture_of(self, table: str, row):
        """(gallery page, key) for the Data Browser: a monster's skin, the largest film of what a spell or an ability starts."""
        if table == "monster_parameter":
            from .pictures import skin_picture
            return skin_picture(self, self.reader.table(table)[row.id])
        number = row.id if table in ("magic_parameter", "ability", "cast_look", "monster_effect") else None
        if number in self.effect_of:
            from ..ff3nds.pictures import largest_film
            return largest_film(self, self.effect_of[number][0])
        return None

    # -------------------------------------------------------------- maps
    world_scale = "its drawing's"
    worlds = 3
    map_layers = Plans.layers

    @cached_property
    def map_reader(self):
        return tool("ff4_nds_maps").Maps(self.reader)

    @cached_property
    def drawn(self):
        """The maps of the touch screen."""
        return tool("ff4_nds_media").DrawnMaps(self.map_reader, self.files_2d)

    @cached_property
    def plans(self) -> Plans:
        return Plans(self)

    @cached_property
    def world_numbers(self) -> tuple:
        return tuple(n for n, name in self.plans.names.items() if name in WORLDS)

    def line(self, kind: str, item: dict) -> str:
        """An object of a map in words."""
        if kind == "exits":
            to = f"to {self.map_label(item['map'])}" if "map" in item else "back to where the ship came from" if item["to"].startswith("back_") else f"to {item['to']}, which is not a map"
            return f"way {item['way']} {to}, one stands at {item['at'][0]} {item['at'][1]} there{'; closed until a script opens it' if item['closed'] else ''}"
        if kind == "chests":
            what = f"{item['gil']} gil" if "gil" in item else self.thing_name(item["number"])
            guard = f"; guarded: {self.plans.reader.battle(item['battle'])}" if item["battle"] else ""
            return f"{what} (script {item['who']}, box {item['flag']}){guard}"
        return super().line(kind, item)

    @cached_property
    def rewards(self) -> Dict[str, tuple]:
        """Map -> (thing or gil, how many) for walking all of its squares."""
        return {name: (thing, count) for name, _flag, thing, count in self.drawn.rewards()}

    @cached_property
    def called(self) -> Dict[str, tuple]:
        """Scene -> (who plays it, what follows)."""
        return {scene: (callers, after) for scene, callers, _said, _spoken, after in self.plans.reader.scenes()}

    def notes(self, number: int) -> List[str]:
        plans, name = self.plans, self.plans.names[number]
        reader = plans.reader
        out = [f"file {name}: {len(reader.script(name).entries)} scripts, {len(reader.figures(name))} figures"]
        songs = [self._titles.get(n) or f"song {n}" for n, places in sorted(self._songs_at.items()) if name in places and n in self._titles]
        if songs:
            out.append(f"its scripts start: {', '.join(songs)}")
        if name[0] == "e":
            callers, after = self.called.get(name, ((), ()))
            label = lambda n: plans.place(plans.numbers[n]) if n in plans.numbers else n
            out += [f"played by {', '.join(map(label, callers)) or 'nothing found'}" + (f"; then {', '.join(map(label, after))}" if after else "")]
        if name in WORLDS:
            return out + self._battles_of_the_world(name) + self._how(number)
        p = reader.parameters(name)
        if p is None:
            return out + ["", "It has no parameters: no battles of its own."] + self._how(number)
        met = self._met(p, range(5))
        if met:
            out += ["", f"Battles met by chance; the party's level is weighed against {p['level']}, and a draw is made after {', '.join(f'{x:g}' for x in p['steps'])} frames of walking:", *met]
        if p["rare"] != -1:
            out.append(f"  5 in 100, and always after a Siren: {reader.battle(p['rare'])}")
        if met:
            out.append("Each of a zone's parties is as likely; in 51 of 100 the program draws again until it is not the last one met.")
        grounds = sorted({p["grounds"][s["kind"]] for s in self._said(number) if s["floor"] and s["kind"] is not None})
        if met and grounds:
            out.append(f"Ground of battle: {', '.join(map(str, grounds))}")
        if name in self.rewards:
            thing, many = self.rewards[name]
            out += ["", f"When all of its squares were walked: {f'{many} gil' if thing is None else f'{many} x {self.thing_name(thing)}'}, once."]
        return out + self._how(number)

    def _said(self, number):
        for _square, _x, _z, ground in self.plans.squares(number):
            yield from map(ground.says, ground.kinds)

    def _how(self, number) -> List[str]:
        if self.plans._drawing(number):
            return ["", "The picture is the game's own map of the touch screen. It shows floors at a slant, so the walking ground, which is seen from straight above, reaches a little "
                        "higher than the drawn one. Red edges stop whoever walks. Zones of battle: green 0, blue 1, orange 2, red 3, violet 4."]
        return ["", "The game has no drawing of this map: a plan from above, painted from the walking ground. The higher a floor, the lighter."]

    def _met(self, p, used) -> List[str]:
        """The battles of the zones; zones with the same battles in one line."""
        battle, same = self.plans.reader.battle, {}
        for i in used:
            zone = [b for b in p["battles"][i] if b != -1]
            if zone:
                same.setdefault("; ".join(dict.fromkeys(f"{battle(b)}" for b in zone)), []).append(str(i))
        return [f"  zone{'s' if len(zones) > 1 else ''} {', '.join(zones)}: {text}" for text, zones in same.items()]

    def _battles_of_the_world(self, name) -> List[str]:
        seen = {}
        for square, _x, _z, ground in self.plans.squares(self.plans.numbers[name]):
            p = self.plans.reader.parameters(square)
            used = {s["zone"] for s in map(ground.says, ground.kinds) if s["floor"]}
            met = self._met(p, sorted(used))
            if met:
                seen.setdefault("\n".join(met), []).append(square[4:])
        out = ["", "Battles met by chance, by square (column and row, hexadecimal; 216 by 192 units each) and zone:"]
        for text, squares in seen.items():
            out += [f"Square{'s' if len(squares) > 1 else ''} {', '.join(squares)}", text]
        return out

    # ------------------------------------------------- pictures and sound
    @cached_property
    def files_2d(self):
        return tool("nds_2d").Pictures(self.reader.rom)

    @cached_property
    def effects(self):
        return tool("ff4_nds_media").Effects(self.reader)

    @cached_property
    def effect_of(self) -> Dict[int, tuple]:
        """Spell or ability -> (effect file, part) that it starts."""
        return {r["number"]: (r["effect"], r["show"]) for t in ("monster_effect", "cast_look") for r in self.reader.table(t) if r["effect"] > 0}

    def effect_name(self, number: int, part: int) -> str:
        name = self.effects.name(number, part)
        return "" if name == "?" else name

    @cached_property
    def sounds(self):
        return tool("ff4_nds_media").Sounds(self.reader)

    @property
    def archive(self):
        """The archive of the short sounds."""
        return self.sounds.archives["SE"]

    @cached_property
    def menus(self):
        return tool("ff4_nds_media").Menus(self.reader, self.files_2d)

    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @cached_property
    def _titles(self) -> Dict[int, str]:
        return {number: title for number, _name, title in self.sounds.songs()}

    def _heard(self, song: int) -> List[str]:
        out = []
        for where in self._songs_at.get(song, ()):
            text = "battles" if where == "battle" else WORLDS.get(where) or self.plans.reader.place(where)[0] or where
            if text not in out:
                out.append(text)
        return out

    @cached_property
    def songs(self) -> List[dict]:
        reader, archive = tool("nds_sound"), self.sounds.archives["BGM"]

        def make(i):
            sequence, _bank, volume = archive.sequence(i)
            return reader.midi(sequence, volume, archive.name("sequence", i))
        return [{"number": i, "name": name, "title": title, "where": self._heard(i), "make": lambda i=i: make(i)} for i, name, title in self.sounds.songs()]

    @cached_property
    def samples(self) -> List[dict]:
        """The recordings of the instruments, those of the sounds, then the sounds themselves as MIDI."""
        archive, out = self.sounds.archives["BGM"], []
        for i in archive.there("waves"):
            name = archive.name("waves", i).lower()
            out += [{"name": f"{name}_{k:03d}", "make": lambda i=i, k=k: archive.waves(i).wav(k)} for k in range(len(archive.waves(i).all))]
        return out + Ff3NdsGame.samples.func(self)

    # ------------------------------------------------------------- texts
    def messages(self, file: str) -> List[Line]:
        return [Line(number, text) for number, _a, _b, text in self.reader.messages(file) if number is not None]

    def japanese(self) -> List[Line]:
        """Every message that the American cartridge still holds in Japanese, each with its file before the text; those that no number names have 0."""
        return [Line(number or 0, f"[{file}] {text}") for file in self.reader.message_files() for number, _a, _b, text in self.reader.messages(file) if KANA.search(text)]

    @cached_property
    def text_files(self) -> Dict[str, tuple]:
        """Label -> (file, language, folder for Export): the lists of the whole game in English, thoughts, maps by place, then the same in French and Spanish."""
        out, place = {}, self.plans.reader.place
        for language in ("N", *LANGUAGES):
            files = sorted(self.reader.message_files(language), key=lambda f: (not f.startswith(f"{language}/babil_"), "SPECULATION" not in f, f.removesuffix(".lz"), not f.endswith(".lz")))
            for file in files:
                short, folder = file.rpartition("/")[2].partition(".")[0], ""
                said = LISTS.get(short.removeprefix("babil_"), "")
                if "SPECULATION" in file:
                    said, folder = f"thoughts of {self.reader.schema['characters'][int(short[-2:])]} in the menu", "thoughts/"
                elif not short.startswith("babil_"):
                    said, folder = (place(short)[0] if short in self.plans.reader.files else ""), "maps/"
                label = "".join((f"{LANGUAGES[language]}, " if language in LANGUAGES else "", short, f": {said}" if said else ""))
                out[label if label not in out else f"{label} (a second file)"] = (file, LANGUAGES.get(language, "English").lower(), folder)
        return out

    def texts(self) -> Dict[str, object]:
        """Label -> function that gives the messages (``Line``)."""
        out = {label: (lambda f=file: self.messages(f)) for label, (file, _language, _folder) in self.text_files.items()}
        first = [label for label, (_f, language, folder) in self.text_files.items() if language == "english" and not folder]
        return {**{label: out[label] for label in first}, JAPANESE: self.japanese, **{label: make for label, make in out.items() if label not in first}}

    # ------------------------------------------------------------- saves
    @cached_property
    def saves(self):
        from .saves import saves
        return saves(self)


def game_of(data, key: str) -> Optional[Ff4NdsGame]:
    """The loaded game of the edition, shared by every view, or ``None``."""
    files = data.titles.get(key)
    if files is None:
        return None
    if getattr(files, "game", None) is None:
        files.game = Ff4NdsGame(files.path, files.version or "USA")
    saved = getattr(data.titles.get(SAVED), "path", None)
    return files.game.beside(str(saved) if saved else None, None)
